"""Verify frozen 2seed replay, 5seed arithmetic, all model replays and graph metrics."""
import argparse
import hashlib
import pathlib
import numpy as np
import networkx as nx
import torch
import core_snapshot as c
import run as extension


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
    out=extension.HERE/'runs'/a.run
    protocol=c.read(out/'protocol.json');cfg=protocol['config'];training=protocol['training_config'];base=extension.ROOT/cfg['base_run']
    extension.check_base(base)
    assert c.sha(extension.HERE/'run.py')==protocol['source_sha256']
    assert c.sha(extension.HERE/'config.yaml')==protocol['config_sha256']
    assert c.sha(extension.HERE/'core_snapshot.py')==protocol['core_sha256']
    items,inputs,folds,audit=c.load_inputs(training);byid={i['id']:i for i in items}
    assert inputs==protocol['inputs'] and folds==protocol['group_folds'] and audit==protocol['input_audit']
    assert cfg['all_seeds']==[104,205,306,407,508]
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    with np.load(out/'oof_scores.npz') as z: scores={k:z[k].copy() for k in z.files}
    models=c.read(out/'model_manifest.json');assert len(models)==20
    replayed=0
    for entry in models:
        folder=extension.ROOT/entry['directory'];rec=c.read(folder/'receipt.json')
        assert c.sha(folder/'receipt.json')==entry['receipt_sha256']
        assert c.sha(folder/'best.pt')==entry['checkpoint_sha256']
        assert c.sha(folder/'test_scores.npz')==entry['scores_sha256']
        assert entry['seed']==rec['seed'] and entry['fold']==rec['fold']
        assert rec['arm']=='gemma' and rec['steps']==400
        assert entry['origin']==('reused' if rec['seed'] in cfg['reused_seeds'] else 'new')
        groups=[{byid[k]['group'] for k in rec[name]} for name in ['train_ids','validation_ids','test_ids']]
        assert not any(groups[x]&groups[y] for x,y in [(0,1),(0,2),(1,2)])
        assert set.union(*groups)==set(folds)
        assert {folds[g] for g in groups[2]}=={rec['fold']}
        assert {folds[g] for g in groups[1]}=={(rec['fold']+1)%4}
        ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False)
        joined=np.concatenate([byid[k]['x']['gemma'][byid[k]['mask']] for k in rec['train_ids']])
        np.testing.assert_array_equal(ck['mean'],joined.mean(axis=0))
        np.testing.assert_array_equal(ck['std'],np.maximum(joined.std(axis=0),.01))
        best=min(rec['history'],key=lambda v:(v['validation_bce'],v['step']))
        assert best['step']==rec['best_step'] and best['validation_bce']==rec['best_validation_bce']
        # Reconstruct the label-blind random clip sampling from the frozen seed.
        rng=np.random.default_rng(rec['seed']);order=hashlib.sha256()
        for _ in range(400*training['batch']):
            number=int(rng.integers(len(rec['train_ids'])));item=byid[rec['train_ids'][number]]
            begin=int(rng.integers(max(1,len(item['times'])-training['crop_samples']+1)))
            order.update(f'{number}:{begin};'.encode())
        assert order.hexdigest()==rec['sample_order_sha256']
        model=c.Head(len(ck['mean']),training).to(protocol['device']);model.load_state_dict(ck['state_dict'])
        prediction=c.predict(model,[byid[k] for k in rec['test_ids']],'gemma',ck['mean'],ck['std'],protocol['device'])
        with np.load(folder/'test_scores.npz') as stored:
            for vid,v in prediction.items():
                np.testing.assert_array_equal(v,stored[vid]);np.testing.assert_array_equal(v,scores[f"gemma_seed{rec['seed']}__{vid}"]);replayed+=1
    for vid in byid:
        for n,seeds in [(2,cfg['reused_seeds']),(5,cfg['all_seeds'])]:
            np.testing.assert_array_equal(scores[f'gemma_{n}seed__{vid}'],np.mean([scores[f'gemma_seed{s}__{vid}'] for s in seeds],axis=0))
    with np.load(base/'oof_scores.npz') as old:
        for vid in byid:np.testing.assert_array_equal(scores[f'gemma_2seed__{vid}'],old['gemma__'+vid])
    rows={(r['method'],r['video_id'],r['rate'],r['tolerance']):r for r in c.read(out/'per_video.json')}
    totals={};checked=0;predictions=c.read(out/'predictions.json')
    for pred in predictions:
        item=byid[pred['video_id']];ts=item['times'];s=scores[pred['method']+'__'+item['id']]
        valid=[j for j in range(1,len(ts)-1) if 0<ts[j]<item['duration_s']]
        peaks=[j for j in valid if s[j]>=s[j-1] and s[j]>s[j+1]];peakset=set(peaks)
        key=lambda j:(-float(s[j]),float(ts[j]))
        ordered=sorted(peaks,key=key)+sorted((j for j in valid if j not in peakset),key=key)
        expected=sorted(float(ts[j]) for j in ordered[:round(pred['rate']*item['duration_s']/60)])
        assert expected==pred['times']
        for tol in training['tolerances_s']:
            graph=nx.Graph();graph.add_edges_from((('p',j),('g',k)) for j,t in enumerate(expected) for k,b in enumerate(item['bounds']) if abs(t-b)<=tol+1e-9)
            tp=len(nx.max_weight_matching(graph,maxcardinality=True));fp=len(expected)-tp;fn=len(item['bounds'])-tp
            row=rows[pred['method'],item['id'],pred['rate'],tol];assert(tp,fp,fn)==(row['tp'],row['fp'],row['fn'])
            k=pred['method'],pred['rate'],tol;totals[k]=[a+b for a,b in zip(totals.get(k,[0,0,0]),[tp,fp,fn])];checked+=1
    summary=c.read(out/'summary.json');oldsummary=c.read(base/'summary.json')
    for r in summary:
        tp,fp,fn=totals[r['method'],r['rate'],r['tolerance']];assert(tp,fp,fn)==(r['tp'],r['fp'],r['fn'])
        assert abs(r['f1']-2*tp/max(1,2*tp+fp+fn))<1e-15
        if r['method']=='gemma_2seed':
            old=next(v for v in oldsummary if v['method']=='gemma' and v['rate']==r['rate'] and v['tolerance']==r['tolerance'])
            assert {k:v for k,v in r.items() if k!='method'}=={k:v for k,v in old.items() if k!='method'}
    paired=c.read(out/'paired_per_video.json')
    for v in paired:
        for name,k in [('two','gemma_2seed'),('five','gemma_5seed')]:assert v[name]==rows[k,v['video_id'],4,1]
        assert v['f1_difference']==v['five']['f1']-v['two']['f1']
    extension.check_base(base)
    result=dict(status='passed',at_utc=c.now(),base_2seed_prediction_arrays_exact=32,base_2seed_summary_rows_exact=12,
                models_replayed=20,heldout_prediction_arrays_bitwise_exact=replayed,new_models=12,new_updates=4800,
                independent_graph_matching_rows=checked,candidate_rankings_rebuilt=len(predictions),
                all_seed_mean_arrays_exact=64,normalization_split_selection_sampling_checks='passed',
                base_artifacts_unchanged=True,verifier_sha256=c.sha(__file__),source_sha256=protocol['source_sha256'],paid_calls=0,
                scope='Frozen-cache development OOF and exact replay. Not an independent final generalization or significance test.')
    c.dump(out/'verification.json',result)
    c.dump(out/'result_status.json',dict(status='completed_locally_verified',jira=cfg['task'],uncommitted=True,remote_shared=False))
    c.dump(out/'artifact_hashes.json',{p.relative_to(out).as_posix():c.sha(p) for p in out.rglob('*') if p.is_file() and p.name!='artifact_hashes.json'})
    print(result)


if __name__=='__main__':main()
