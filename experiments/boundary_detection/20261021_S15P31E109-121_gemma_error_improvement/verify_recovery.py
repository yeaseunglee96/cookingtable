"""Independent graph audits of retention, selection, regression cases and label-free replay."""
import json
import numpy as np
import networkx as nx
import torch
from cache_scores import HERE,ROOT,OLD,core,fixed
import recover
import recover_dense
import recover_compact
from lost_audit import matching,possible
from predict_recovery import infer

def graph_counts(pred,gt,tol):
    g=nx.Graph();g.add_edges_from((('p',j),('g',k)) for j,t in enumerate(pred) for k,b in enumerate(gt) if abs(t-b)<=tol+1e-9)
    tp=len(nx.max_weight_matching(g,maxcardinality=True));return tp,len(pred)-tp,len(gt)-tp

def main():
    _,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));refs={r['id']:r for r in receipts};out=recover_compact.OUT
    p=core.read(out/'protocol.json');f=core.read(out/'selection_freeze.json');sel=f['selected'];rows=core.read(out/'validation_grid.json')
    assert core.sha(HERE/'recover_compact.py')==p['source_sha256'] and core.sha(out/'protocol.json')==f['protocol_sha256'] and core.sha(out/'validation_grid.json')==f['validation_grid_sha256']
    assert min([r for r in rows if r['old_hits_retained']==42],key=lambda r:(r['fp'],-r['tp'],r['id']))==sel
    old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz')
    basereceipt=core.read(HERE/'runs/baseline_audit/input_receipt.json');assert core.sha(OLD/'runs/fixed_v1/predictions.json')==basereceipt['baseline_predictions_sha256'];assert core.sha(OLD/'runs/fixed_v1/test_scores.npz')==basereceipt['baseline_scores_sha256']
    hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in split['validation']}
    graphrows=0;gridchecks=0
    families=[('recovery_v1',recover),('recovery_dense_v2',recover_dense),('recovery_preserve_v3',recover_dense),('recovery_compact_v4',recover_compact)]
    for name,module in families:
        folder=HERE/'runs'/name;sf=core.read(folder/'selection_freeze.json');cfg=sf['selected']['config'];result=core.read(folder/'results.json')
        if name!='recovery_preserve_v3':
            rr=core.read(folder/'validation_grid.json');rng=np.random.default_rng(121)
            selected_indices=np.unique(np.r_[sf['selected']['id'],rng.choice(len(rr),min(64,len(rr)),replace=False)])
            for idx in selected_indices:
                r=rr[int(idx)];met,preds=module.evaluate(split['validation'],z,old,r['config'],oldhits=hits)
                assert all(met[k]==r[k] for k in met)
                for i,pr in zip(split['validation'],preds):assert graph_counts(pr['times'],i['bounds'],1)==core.counts(np.array(pr['times']),i['bounds'],1);gridchecks+=1
        for s,items in split.items():
            preds=core.read(folder/f'{s}_predictions.json');oldhits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items}
            for tol in [1,3,5]:
                met,expected=module.evaluate(items,z,old,cfg,tol,oldhits if tol==1 else None);assert met==result[s][str(tol)]
                for i,r,e in zip(items,preds,expected):
                    assert r['times']==e['times'];assert graph_counts(r['times'],i['bounds'],tol)==core.counts(np.array(r['times']),i['bounds'],tol);graphrows+=1
    # Recheck the nine observed regressions and hash evidence.
    lost=core.read(HERE/'runs/lost_audit_v1/cases.json');assert len(lost)==9
    for c in lost:assert core.sha(c['image'])==c['image_sha256']
    oldtp=29;shared=core.read(HERE/'runs/lost_audit_v1/summary.json')['shared'];assert len(shared)==20
    originals=core.read(OLD/'runs/fixed_v1/protocol.json');stagebundle=core.read(HERE/'runs/stage_decode_v2/model_bundle.json')
    bundle=dict(old=[],stage=stagebundle['default']['checkpoints'],decoder=sel['config'],old_training_config=originals['training_config'],source_hashes={},no_fixed_count=True)
    bundle['stage']=[dict(path=(HERE/r['path']).relative_to(ROOT).as_posix(),sha256=r['sha256'],seed=r['seed']) for r in bundle['stage']]
    for seed in [104,205,306,407,508]:
        checkpoint=OLD/'runs/fixed_v1/models'/f'seed{seed}'/'best.pt';r=core.read(checkpoint.parent/'receipt.json');assert core.sha(checkpoint)==r['checkpoint_sha256'];bundle['old'].append(dict(path=checkpoint.relative_to(ROOT).as_posix(),sha256=r['checkpoint_sha256'],seed=seed))
    for source in [HERE/'recover_compact.py',HERE/'stage.py',OLD/'core_snapshot.py']:bundle['source_hashes'][source.relative_to(ROOT).as_posix()]=core.sha(source)
    core.dump(out/'model_bundle.json',bundle)
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    for i in split['test']:
        result=infer(ROOT/refs[i['id']]['gemma_path'],i['duration_s']);saved=next(r for r in core.read(out/'test_predictions.json') if r['video_id']==i['id']);np.testing.assert_array_equal(result['boundaries_s'],saved['times'])
    toy=dict(id='toy',times=np.arange(20),duration_s=20);a=np.zeros(20);cfg=sel['config'];assert len(recover_compact.decode(toy,a,a,a,cfg))==0
    b=a.copy();b[10]=1;assert recover_compact.decode(toy,b,a,a,cfg).tolist()==[10];toy['duration_s']=2000;assert recover_compact.decode(toy,b,a,a,cfg).tolist()==[10]
    core.dump(out/'verification.json',dict(status='passed',at=core.now(),independent_graph_rows=graphrows,validation_sample_graph_checks=gridchecks,
        final_validation_rows_selection_checked=len(rows),label_free_inference_replays=6,no_quota_checks=3,original_baseline_unchanged=True,
        observed_lost_cases=9,case_evidence_hashes_checked=True,old_checkpoints=5,stage_checkpoints=5,new_models=0,source_sha256=core.sha(__file__),paid_calls=0))
    print('RECOVERY PASS',graphrows,gridchecks,len(rows),flush=True)

if __name__=='__main__':main()
