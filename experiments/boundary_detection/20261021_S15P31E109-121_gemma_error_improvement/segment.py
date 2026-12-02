"""Global feature-stable segmentation with optional frozen TCN boundary support."""
import itertools,json,pathlib
import numpy as np
from cache_scores import HERE,OLD,core,fixed

def costs(e,kernel,scale):
    k=e@e.T
    if kernel=='rbf':
        distance=np.maximum(0,np.diag(k)[:,None]+np.diag(k)[None,:]-2*k)
        k=np.exp(-distance/scale)
    prefix=np.pad(k.cumsum(0).cumsum(1),((1,0),(1,0)))
    diag=np.r_[0,np.cumsum(np.diag(k))];n=len(e);result=np.full((n+1,n+1),np.inf)
    for end in range(1,n+1):
        begin=np.arange(end);total=prefix[end,end]-prefix[begin,end]-prefix[end,begin]+prefix[begin,begin]
        result[begin,end]=np.maximum(0,diag[end]-diag[begin]-total/(end-begin))
    return result

def partition(cost,score,penalty,alpha,mindur):
    n=len(score);dp=np.full(n+1,np.inf);dp[0]=0;back=np.zeros(n+1,dtype=int)
    for end in range(mindur,n+1):
        begin=np.r_[0,np.arange(mindur,end-mindur+1)] if end>=2*mindur else np.array([0])
        price=penalty*(1-alpha*score[begin]);price[begin==0]=0
        values=dp[begin]+cost[begin,end]+price;j=int(np.argmin(values));dp[end]=values[j];back[end]=begin[j]
    cuts=[];end=n
    while back[end]>0:cuts.append(int(back[end]));end=back[end]
    return np.array(sorted(cuts),dtype=int),float(dp[n])

def predictions(item,cost,score,cfg):
    idx,obj=partition(cost,score,cfg['penalty'],cfg['alpha'],cfg['mindur'])
    t=item['times'][idx]+cfg['shift'];return t[(t>0)&(t<item['duration_s'])]

def main():
    out=HERE/'runs/segment_v1';out.mkdir(parents=True,exist_ok=False)
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));z=np.load(HERE/'runs/score_preparation/scores.npz')
    rng=np.random.default_rng(121);joined=np.concatenate([i['x']['gemma'][i['mask'],:768] for i in split['train']]);sample=joined[rng.choice(len(joined),min(1000,len(joined)),replace=False)]
    distance=np.maximum(0,2-2*(sample@sample.T));scale=float(np.median(distance[np.triu_indices(len(sample),1)]))
    kernels=[('linear',1),('rbf',scale*.5),('rbf',scale),('rbf',scale*2)]
    grid=[dict(kernel=k,scale=s,penalty=p,alpha=a,mindur=d,shift=h) for (k,s),p,a,d,h in itertools.product(kernels,
        [.002,.005,.01,.02,.04,.08,.12,.2,.3,.5,.8,1.2,2,3,5],[0,.25,.5,.75],[1,2,3],[-1,0,1])]
    protocol=dict(at=core.now(),grid=grid,train_only_rbf_median_distance=scale,selection='validation FP<46 max TP then min FP then stable id',
        source_sha256=core.sha(__file__),input_receipts=receipts,scores_sha256=core.sha(HERE/'runs/score_preparation/scores.npz'),
        description='Minimum within-segment kernel scatter plus positive cut penalty discounted by frozen TCN score; dynamic programming; variable cut count',
        test_exposed=True,test_selection=False,paid_calls=0,new_models=0)
    core.dump(out/'protocol.json',protocol);(out/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    cached={};rows=[];pathcache={}
    for n,c in enumerate(grid):
        total=np.zeros(3,dtype=int)
        for i in split['validation']:
            key=(i['id'],c['kernel'],c['scale']);score=z['mean__'+i['id']]
            if key not in cached:cached[key]=costs(i['x']['gemma'][:,:768],c['kernel'],c['scale'])
            pk=key+(c['penalty'],c['alpha'],c['mindur'])
            if pk not in pathcache:pathcache[pk]=partition(cached[key],score,c['penalty'],c['alpha'],c['mindur'])[0]
            pred=i['times'][pathcache[pk]]+c['shift'];pred=pred[(pred>0)&(pred<i['duration_s'])]
            total+=core.counts(pred,i['bounds'],1)
        rows.append(dict(id=n,config=c,**core.metric(*map(int,total))))
    core.dump(out/'validation_grid.json',rows);selected=min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    core.dump(out/'selection_freeze.json',dict(at=core.now(),selected=selected,protocol_sha256=core.sha(out/'protocol.json'),validation_grid_sha256=core.sha(out/'validation_grid.json'),test_metrics_computed=False))
    result={};c=selected['config']
    for name,items in split.items():
        result[name]={};preds=[]
        for i in items:
            cost=costs(i['x']['gemma'][:,:768],c['kernel'],c['scale']);pred=predictions(i,cost,z['mean__'+i['id']],c)
            preds.append(dict(video_id=i['id'],times=pred.tolist(),**core.metric(*core.counts(pred,i['bounds'],1))))
        core.dump(out/f'{name}_predictions.json',preds)
        for tol in [1,3,5]:
            total=np.zeros(3,dtype=int)
            for i,r in zip(items,preds):total+=core.counts(np.asarray(r['times']),i['bounds'],tol)
            result[name][str(tol)]=core.metric(*map(int,total))
    core.dump(out/'results.json',result);print(json.dumps(dict(selected=selected,results=result)),flush=True)

if __name__=='__main__':main()
