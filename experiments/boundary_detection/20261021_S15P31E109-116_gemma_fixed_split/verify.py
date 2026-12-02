"""Independent fixed-split checks, model replay, rankings, graph matching and S2 policy."""
import argparse
import hashlib
import math
import numpy as np
import networkx as nx
import torch
import core_snapshot as c
import run as run_fixed


def graph_counts(pred,bounds,tol):
    graph=nx.Graph();graph.add_edges_from((('p',j),('b',k)) for j,t in enumerate(pred) for k,b in enumerate(bounds) if abs(t-b)<=tol+1e-9)
    tp=len(nx.max_weight_matching(graph,maxcardinality=True));return tp,len(pred)-tp,len(bounds)-tp


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    out=run_fixed.HERE/'runs'/args.run;p=c.read(out/'protocol.json');cfg=p['config'];training,split,receipts,audit=run_fixed.inputs(cfg)
    assert c.sha(run_fixed.HERE/'run.py')==p['source_sha256'] and c.sha(run_fixed.HERE/'core_snapshot.py')==p['core_sha256']
    assert c.sha(run_fixed.HERE/'config.yaml')==p['config_sha256'] and c.sha(run_fixed.ROOT/cfg['split_source'])==p['split_source_sha256']
    assert c.sha(out/'split_manifest.json')==p['split_manifest_sha256'] and receipts==p['input_receipts'] and audit==p['input_audit']
    freeze=c.read(out/'selection_freeze.json');assert freeze['test_forward_count_before_freeze']==0 and freeze['protocol_sha256']==c.sha(out/'protocol.json')
    assert len(freeze['selections'])==5
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    with np.load(out/'test_scores.npz') as z:scores={k:z[k].copy() for k in z.files}
    train_ids=[i['id'] for i in split['train']];val_ids=[i['id'] for i in split['validation']];test_ids=[i['id'] for i in split['test']]
    groups={s:{i['group'] for i in v} for s,v in split.items()};assert not any(groups[a]&groups[b] for a,b in [('train','validation'),('train','test'),('validation','test')])
    replayed=0
    for seed in cfg['seeds']:
        folder=out/'models'/f'seed{seed}';rec=c.read(folder/'receipt.json');ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False)
        frozen=next(s for s in freeze['selections'] if s['seed']==seed)
        assert frozen['checkpoint_sha256']==rec['checkpoint_sha256']==c.sha(folder/'best.pt')
        assert frozen['receipt_sha256']==c.sha(folder/'receipt.json')
        assert rec['train_ids']==train_ids and rec['validation_ids']==val_ids and rec['steps']==400
        assert set(train_ids+val_ids).isdisjoint(test_ids)
        joined=np.concatenate([i['x']['gemma'][i['mask']] for i in split['train']])
        np.testing.assert_array_equal(ck['mean'],joined.mean(axis=0));np.testing.assert_array_equal(ck['std'],np.maximum(joined.std(axis=0),.01))
        positive=sum(float(i['y'][i['mask']].sum()) for i in split['train']);negative=sum(int(i['mask'].sum()) for i in split['train'])-positive
        assert rec['positive_weight']==min(30.,negative/max(positive,1))
        best=min(rec['history'],key=lambda h:(h['validation_bce'],h['step']));assert best['step']==frozen['best_step']==rec['best_step']
        assert best['validation_bce']==frozen['best_validation_bce']==rec['best_validation_bce']
        rng=np.random.default_rng(seed);order=hashlib.sha256()
        for _ in range(400*training['batch']):
            n=int(rng.integers(len(split['train'])));item=split['train'][n];begin=int(rng.integers(max(1,len(item['times'])-training['crop_samples']+1)));order.update(f'{n}:{begin};'.encode())
        assert order.hexdigest()==rec['sample_order_sha256']
        model=c.Head(len(ck['mean']),training).cuda();model.load_state_dict(ck['state_dict']);pred=c.predict(model,split['test'],'gemma',ck['mean'],ck['std'],'cuda')
        with np.load(folder/'test_scores.npz') as stored:
            for vid,a in pred.items():np.testing.assert_array_equal(a,stored[vid]);np.testing.assert_array_equal(a,scores[f'gemma_seed{seed}__{vid}']);replayed+=1
    for item in split['test']:
        vid=item['id']
        for n,seeds in [(2,cfg['seeds'][:2]),(5,cfg['seeds'])]:np.testing.assert_array_equal(scores[f'gemma_{n}seed__{vid}'],np.mean([scores[f'gemma_seed{s}__{vid}'] for s in seeds],axis=0))
    byid={i['id']:i for i in split['test']};rows={(r['method'],r['video_id'],r['rate'],r['tolerance']):r for r in c.read(out/'per_video.json')};totals={};checks=0
    predictions=c.read(out/'predictions.json')
    for rec in predictions:
        item=byid[rec['video_id']];ts=item['times'];s=scores[rec['method']+'__'+item['id']]
        valid=[j for j in range(1,len(ts)-1) if 0<ts[j]<item['duration_s']];peaks=[j for j in valid if s[j]>=s[j-1] and s[j]>s[j+1]];peakset=set(peaks)
        rank=lambda j:(-float(s[j]),float(ts[j]));order=sorted(peaks,key=rank)+sorted((j for j in valid if j not in peakset),key=rank)
        expected=sorted(float(ts[j]) for j in order[:round(rec['rate']*item['duration_s']/60)]);assert expected==rec['times']
        for tol in training['tolerances_s']:
            tp,fp,fn=graph_counts(expected,item['bounds'],tol);r=rows[rec['method'],item['id'],rec['rate'],tol];assert(tp,fp,fn)==(r['tp'],r['fp'],r['fn'])
            k=rec['method'],rec['rate'],tol;totals[k]=[a+b for a,b in zip(totals.get(k,[0,0,0]),[tp,fp,fn])];checks+=1
    for r in c.read(out/'summary.json'):
        tp,fp,fn=totals[r['method'],r['rate'],r['tolerance']];assert(tp,fp,fn)==(r['tp'],r['fp'],r['fn']);assert abs(r['f1']-2*tp/max(1,2*tp+fp+fn))<1e-15
    secondary_rows={(r['method'],r['video_id'],r['tolerance']):r for r in c.read(out/'fixed_threshold_per_video.json')};secondary_totals={};secondary_checks=0
    for rec in c.read(out/'fixed_threshold_predictions.json'):
        item=byid[rec['video_id']];ts=item['times'];s=scores[rec['method']+'__'+item['id']];spec=cfg['secondary_teacher_student_policy']
        # Separate list-based policy reconstruction: same explicitly frozen inclusive rules.
        events=[]
        for j in range(len(ts)):
            if float(s[j])>=spec['threshold'] and (not events or float(ts[j])-events[-1]>=spec['refractory_s']):events.append(float(ts[j]))
        assert events==rec['events']
        selected=[];next_base=0
        for t in ts:
            due=t>=next_base
            if due:next_base=t+spec['base_interval_s']
            if due or any(e<=t<=e+spec['burst_s'] for e in events):selected.append(float(t))
        assert selected==rec['selected_times'];selected_set=set(selected)
        hits=sum(math.ceil(float(b)) in selected_set and math.ceil(float(b))-1 in selected_set for b in item['bounds']);assert hits==rec['s2_hits']
        for tol in spec['tolerances_s']:
            tp,fp,fn=graph_counts(events,item['bounds'],tol);r=secondary_rows[rec['method'],item['id'],tol];assert(tp,fp,fn)==(r['tp'],r['fp'],r['fn'])
            assert (r['s2_hits'],r['selected_frames'],r['available_frames'])==(hits,len(selected),len(ts))
            k=rec['method'],tol;secondary_totals[k]=[a+b for a,b in zip(secondary_totals.get(k,[0]*6),[tp,fp,fn,hits,len(selected),len(ts)])];secondary_checks+=1
    for r in c.read(out/'fixed_threshold_summary.json'):
        tp,fp,fn,hits,n,full=secondary_totals[r['method'],r['tolerance']];assert(tp,fp,fn,hits,n,full)==(r['tp'],r['fp'],r['fn'],r['s2_hits'],r['selected_frames'],r['available_frames'])
        assert abs(r['f1']-2*tp/max(1,2*tp+fp+fn))<1e-15
    result=dict(status='passed',at_utc=c.now(),split_counts={s:len(v) for s,v in split.items()},boundary_counts={s:sum(len(i['bounds']) for i in v) for s,v in split.items()},source_groups_nonoverlapping=True,
                checkpoint_models_replayed=5,test_prediction_arrays_bitwise_exact=replayed,ensemble_arrays_checked=12,
                independent_budgeted_graph_matching_rows=checks,candidate_rankings_rebuilt=len(predictions),independent_threshold_graph_matching_rows=secondary_checks,
                secondary_policy_and_s2_reconstruction='passed',normalization_classweight_checkpoint_sampling_split_checks='passed',selection_freeze_sha256=c.sha(out/'selection_freeze.json'),
                verifier_sha256=c.sha(__file__),paid_calls=0,scope='Frozen fixed-split development test, not new independent final data.')
    c.dump(out/'verification.json',result);c.dump(out/'result_status.json',dict(status='completed_locally_verified',jira=cfg['task'],uncommitted=True,remote_shared=False))
    c.dump(out/'artifact_hashes.json',{p.relative_to(out).as_posix():c.sha(p) for p in out.rglob('*') if p.is_file() and p.name!='artifact_hashes.json'});print(result)


if __name__=='__main__':main()
