"""Train-only low-dimensional between/within-segment contrast gate over recall-preserving proposals."""
import itertools,json,pathlib,time
import numpy as np
import joblib
from sklearn.ensemble import ExtraTreesClassifier
from cache_scores import HERE,OLD,core,fixed
from recover_dense import decode
from lost_audit import matching

OUT=HERE/'runs/context_gate_v5'
def features(i,cuts,old,new,pair,confidence):
    e=i['x']['gemma'][:,:768];n=len(e);motion=np.r_[0,np.linalg.norm(e[1:]-e[:-1],axis=1)];rows=[]
    for t in cuts:
        j=int(np.argmin(abs(i['times']-t)));row=[]
        for r in [1,2,4,8,16]:
            left=e[max(0,j-r):max(1,j)];right=e[j:min(n,j+r)];a=left.mean(0);b=right.mean(0)
            between=float(np.linalg.norm(a-b));within=float(np.mean(np.linalg.norm(left-a,axis=1))+np.mean(np.linalg.norm(right-b,axis=1)))
            ll=motion[max(0,j-r):j+1];rr=motion[j:min(n,j+r)]
            row.extend([between,within,between/(within+.001),float(np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b)+1e-6)),float(ll.mean()),float(rr.mean()),float(ll.max()),float(rr.max())])
        if confidence:row.extend([float(old[j]),float(new[j]),float(pair[j]),float(old[max(0,j-1):min(n,j+2)].max()),float(new[max(0,j-1):min(n,j+2)].max())])
        rows.append(row)
    return np.asarray(rows,dtype=np.float32).reshape(len(cuts),45 if confidence else 40)

def evaluate(items,proposals,prob,threshold,tol=1,oldhits=None):
    total=np.zeros(3,dtype=int);retained=0;rows=[]
    for i in items:
        vid=i['id'];pred=proposals[vid][prob[vid]>=threshold];m=core.counts(pred,i['bounds'],tol);total+=m
        if oldhits is not None:retained+=len({k for j,k in matching(pred,i['bounds'])}&oldhits[vid])
        rows.append(dict(video_id=vid,times=pred.tolist(),**core.metric(*m)))
    return dict(**core.metric(*map(int,total)),old_hits_retained=retained),rows

def main():
    OUT.mkdir(parents=True,exist_ok=False);_,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));allitems=[i for v in split.values() for i in v]
    old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz');base=core.read(HERE/'runs/recovery_preserve_v3/selection_freeze.json')['selected']['config']
    specs=[dict(id=n,leaf=l,depth=d,confidence=c) for n,(l,d,c) in enumerate(itertools.product([4,12,32],[4,None],[False,True]))];seeds=[104,205,306,407,508];thresholds=[0,.01,.025,.05,.075,.1,.125,.15,.175,.2,.25,.3,.35,.4,.45,.5,.6,.7]
    core.dump(OUT/'protocol.json',dict(at=core.now(),source_sha256=core.sha(__file__),base_config=base,base_selection_sha256=core.sha(HERE/'runs/recovery_preserve_v3/selection_freeze.json'),
        specs=specs,seeds=seeds,thresholds=thresholds,trees=128,features='40 between/within context contrasts at radii1,2,4,8,16; optional5 frozen model confidence features',
        target='proposal within1s of reviewed boundary, using train22 only; candidate-wise weighted classifier, not label name classification',
        selection='val preserve all42 old matched boundaries; min FP then max TP then stable id',input_receipts=receipts,
        test_exposed=True,test_selection=False,no_fixed_count=True,paid_calls=0))
    (OUT/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    proposals={i['id']:decode(i,old['mean__'+i['id']],z['score__'+i['id']],z['pair__'+i['id']],base) for i in allitems}
    xs={confidence:{i['id']:features(i,proposals[i['id']],old['mean__'+i['id']],z['score__'+i['id']],z['pair__'+i['id']],confidence) for i in allitems} for confidence in [False,True]}
    hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in split['validation']};rows=[];validation_prob={};modelreceipts=[]
    for spec in specs:
        X=np.concatenate([xs[spec['confidence']][i['id']] for i in split['train']]);y=np.concatenate([(np.min(abs(proposals[i['id']][:,None]-i['bounds'][None,:]),axis=1)<=1+1e-9).astype(int) for i in split['train']]);prob=[]
        directory=OUT/f"model{spec['id']}";directory.mkdir()
        for seed in seeds:
            model=ExtraTreesClassifier(n_estimators=128,min_samples_leaf=spec['leaf'],max_depth=spec['depth'],class_weight='balanced',max_features=1.,random_state=seed,n_jobs=4)
            model.fit(X,y);path=directory/f'seed{seed}.joblib';joblib.dump(model,path);prob.append({i['id']:model.predict_proba(xs[spec['confidence']][i['id']])[:,1] for i in split['validation']})
            modelreceipts.append(dict(spec=spec,seed=seed,path=path.relative_to(HERE).as_posix(),sha256=core.sha(path),train_ids=[i['id'] for i in split['train']],train_samples=len(y),positive_samples=int(y.sum())))
        average={i['id']:np.mean([p[i['id']] for p in prob],axis=0) for i in split['validation']};validation_prob.update({f"model{spec['id']}__"+vid:a for vid,a in average.items()})
        for threshold in thresholds:
            met,_=evaluate(split['validation'],proposals,average,threshold,oldhits=hits);rows.append(dict(id=len(rows),spec=spec,threshold=threshold,**met))
        print('trained',spec['id'],flush=True)
    core.dump(OUT/'model_receipts.json',modelreceipts);core.dump(OUT/'validation_grid.json',rows);np.savez_compressed(OUT/'validation_prob.npz',**validation_prob)
    selected=min([r for r in rows if r['old_hits_retained']==42],key=lambda r:(r['fp'],-r['tp'],r['id']))
    core.dump(OUT/'selection_freeze.json',dict(at=core.now(),selected=selected,protocol_sha256=core.sha(OUT/'protocol.json'),validation_grid_sha256=core.sha(OUT/'validation_grid.json'),test_predict_count=0))
    spec=selected['spec'];prob=[]
    for seed in seeds:
        path=OUT/f"model{spec['id']}"/f'seed{seed}.joblib';model=joblib.load(path);prob.append({i['id']:model.predict_proba(xs[spec['confidence']][i['id']])[:,1] for i in allitems})
    average={i['id']:np.mean([p[i['id']] for p in prob],axis=0) for i in allitems};np.savez_compressed(OUT/'selected_prob.npz',**average,**{f'seed{s}__'+vid:a for s,p in zip(seeds,prob) for vid,a in p.items()});core.dump(OUT/'proposals.json',{k:v.tolist() for k,v in proposals.items()});result={}
    for name,items in split.items():
        h={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items};result[name]={}
        for tol in [1,3,5]:
            met,pred=evaluate(items,proposals,average,selected['threshold'],tol,h if tol==1 else None);result[name][str(tol)]=met
            if tol==1:core.dump(OUT/f'{name}_predictions.json',pred)
    core.dump(OUT/'results.json',result);print(json.dumps(dict(selected=selected,results=result)),flush=True)

if __name__=='__main__':main()
