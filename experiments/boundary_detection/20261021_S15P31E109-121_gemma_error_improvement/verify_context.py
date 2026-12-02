import numpy as np
import joblib,torch
import networkx as nx
from sklearn.ensemble import ExtraTreesClassifier
from cache_scores import HERE,ROOT,OLD,core,fixed
from context_gate import OUT,features,evaluate
from recover_dense import decode
from lost_audit import matching

def graph_counts(pred,gt,tol):
    g=nx.Graph();g.add_edges_from((('p',j),('g',k)) for j,t in enumerate(pred) for k,b in enumerate(gt) if abs(t-b)<=tol+1e-9)
    tp=len(nx.max_weight_matching(g,maxcardinality=True));return tp,len(pred)-tp,len(gt)-tp

def main():
    _,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));allitems=[i for v in split.values() for i in v];p=core.read(OUT/'protocol.json');f=core.read(OUT/'selection_freeze.json');sel=f['selected'];spec=sel['spec']
    assert core.sha(HERE/'context_gate.py')==p['source_sha256'];assert core.sha(OUT/'protocol.json')==f['protocol_sha256'] and core.sha(OUT/'validation_grid.json')==f['validation_grid_sha256']
    rows=core.read(OUT/'validation_grid.json');assert min([r for r in rows if r['old_hits_retained']==42],key=lambda r:(r['fp'],-r['tp'],r['id']))==sel
    old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz');base=p['base_config'];props={i['id']:decode(i,old['mean__'+i['id']],z['score__'+i['id']],z['pair__'+i['id']],base) for i in allitems}
    x={i['id']:features(i,props[i['id']],old['mean__'+i['id']],z['score__'+i['id']],z['pair__'+i['id']],spec['confidence']) for i in allitems}
    trainX=np.concatenate([x[i['id']] for i in split['train']]);trainY=np.concatenate([(np.min(abs(props[i['id']][:,None]-i['bounds'][None,:]),axis=1)<=1+1e-9).astype(int) for i in split['train']])
    rr=core.read(OUT/'model_receipts.json');assert len(rr)==60
    for r in rr:assert core.sha(HERE/r['path'])==r['sha256'] and r['train_ids']==[i['id'] for i in split['train']]
    checked=0;probs=[]
    with np.load(OUT/'selected_prob.npz') as saved:
        for seed in p['seeds']:
            model=joblib.load(OUT/f"model{spec['id']}"/f'seed{seed}.joblib');refit=ExtraTreesClassifier(n_estimators=128,min_samples_leaf=spec['leaf'],max_depth=spec['depth'],class_weight='balanced',max_features=1.,random_state=seed,n_jobs=4);refit.fit(trainX,trainY)
            probabilities={}
            for i in allitems:
                a=model.predict_proba(x[i['id']])[:,1];b=refit.predict_proba(x[i['id']])[:,1];np.testing.assert_allclose(a,b,atol=1e-15,rtol=0)
                np.testing.assert_allclose(a,saved[f'seed{seed}__'+i['id']],atol=1e-15,rtol=0);probabilities[i['id']]=a;checked+=1
            probs.append(probabilities)
        average={i['id']:np.mean([a[i['id']] for a in probs],axis=0) for i in allitems}
        for i in allitems:np.testing.assert_allclose(average[i['id']],saved[i['id']],atol=1e-15,rtol=0);checked+=1
    hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in split['validation']}
    with np.load(OUT/'validation_prob.npz') as vals:
        for r in rows:
            vprob={i['id']:vals[f"model{r['spec']['id']}__"+i['id']] for i in split['validation']};met,_=evaluate(split['validation'],props,vprob,r['threshold'],oldhits=hits);assert all(met[k]==r[k] for k in met)
    graphrows=0;result=core.read(OUT/'results.json')
    for name,items in split.items():
        h={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items}
        for tol in [1,3,5]:
            met,pred=evaluate(items,props,average,sel['threshold'],tol,h if tol==1 else None);assert met==result[name][str(tol)]
            for i,r in zip(items,pred):assert graph_counts(r['times'],i['bounds'],tol)==core.counts(np.array(r['times']),i['bounds'],tol);graphrows+=1
    assert result['test']['1']['tp']>=29 and result['test']['1']['fp']<72
    models=[r for r in rr if r['spec']==spec];hashes={s:core.sha(HERE/s) for s in ['predict_recovery.py','predict_context.py','recover_dense.py','context_gate.py']}
    core.dump(OUT/'model_bundle.json',dict(base_config=base,spec=spec,threshold=sel['threshold'],gate_models=models,source_hashes=hashes,no_fixed_count=True))
    from predict_context import infer
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    refs={r['id']:r for r in receipts}
    for i in split['test']:
        result=infer(ROOT/refs[i['id']]['gemma_path'],i['duration_s']);saved=next(r for r in core.read(OUT/'test_predictions.json') if r['video_id']==i['id']);np.testing.assert_array_equal(result['boundaries_s'],saved['times'])
    core.dump(OUT/'verification.json',dict(status='passed',at=core.now(),models=60,selected_refits=5,probability_arrays_verified_atol1e15=checked,independent_graph_rows=graphrows,
        validation_rows_recomputed=len(rows),train_only_gate=True,label_free_inference_replays=6,target_attained_on_exposed_test=True,source_sha256=core.sha(__file__),paid_calls=0))
    print('CONTEXT PASS',checked,graphrows,len(rows),flush=True)

if __name__=='__main__':main()
