import itertools,json
import numpy as np
import torch
from cache_scores import HERE,OLD,core,fixed
from train import transform
import localize
import segment
import networkx as nx

def matched(pred,gt,tol):
    g=nx.Graph();g.add_edges_from((('p',j),('g',k)) for j,p in enumerate(pred) for k,t in enumerate(gt) if abs(p-t)<=tol+1e-9)
    tp=len(nx.max_weight_matching(g,maxcardinality=True))
    return tp,len(pred)-tp,len(gt)-tp

def main():
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));graphs=0;arrays=0
    out=HERE/'runs/localize_v1';p=core.read(out/'protocol.json');f=core.read(out/'selection_freeze.json');sel=f['selected']
    assert core.sha(HERE/'localize.py')==p['source_sha256'] and core.sha(HERE/'train.py')==p['features_source_sha256']
    assert core.sha(out/'protocol.json')==f['protocol_sha256'] and core.sha(out/'validation_grid.json')==f['validation_grid_sha256']
    rows=core.read(out/'validation_grid.json');assert min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))==sel
    with np.load(out/'validation_scores.npz') as z:
        for r in rows:
            curves={k:z[r['variant']+'__'+k] for i in split['validation'] for k in ['score__'+i['id'],'offset__'+i['id']]}
            met,_=localize.evaluate(split['validation'],curves,r['config']);assert all(met[k]==r[k] for k in met)
    v=next(v for v in p['variants'] if v['name']==sel['variant']);sp=transform(split,v);allitems=[i for items in sp.values() for i in items]
    joined=np.concatenate([i['x']['gemma'][i['mask']] for i in sp['train']]);mean=joined.mean(0);std=np.maximum(joined.std(0),.01)
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    replays=[]
    with np.load(out/'selected_scores.npz') as z:
        for seed in p['seeds']:
            folder=out/v['name']/f'seed{seed}';r=core.read(folder/'receipt.json');assert core.sha(folder/'best.pt')==r['checkpoint_sha256']
            ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False);np.testing.assert_array_equal(mean,ck['mean']);np.testing.assert_array_equal(std,ck['std'])
            assert min(r['history'],key=lambda h:h['validation_loss'])['step']==r['best_step']
            assert r['train_ids']==[i['id'] for i in sp['train']] and r['validation_ids']==[i['id'] for i in sp['validation']]
            model=localize.Localizer(len(mean),dict(training,width=16,dropout=.2)).cuda();model.load_state_dict(ck['state_dict']);curves=localize.predict(model,allitems,mean,std);replays.append(curves)
            for k,a in curves.items():np.testing.assert_array_equal(a,z[f'seed{seed}__'+k]);arrays+=1
        for k in replays[0]:np.testing.assert_array_equal(np.mean([r[k] for r in replays],axis=0),z[k]);arrays+=1
        result=core.read(out/'results.json')
        for name,items in sp.items():
            for tol in [1,3,5]:
                met,pred=localize.evaluate(items,z,sel['config'],tol);assert met==result[name][str(tol)]
                for i,r in zip(items,pred):assert matched(r['times'],i['bounds'],tol)==core.counts(np.asarray(r['times']),i['bounds'],tol);graphs+=1
    # Check global optimizer against exhaustive enumeration of all short partitions.
    rng=np.random.default_rng(913);e=rng.normal(size=(8,4));e/=np.linalg.norm(e,axis=1)[:,None];cost=segment.costs(e,'linear',1);s=rng.random(8)
    for mindur in [1,2,3]:
        cuts,obj=segment.partition(cost,s,.2,.5,mindur);options=[]
        for mask in range(1<<7):
            q=[0]+[j+1 for j in range(7) if mask&(1<<j)]+[8]
            if min(np.diff(q))<mindur:continue
            value=sum(cost[a,b] for a,b in zip(q,q[1:]))+sum(.2*(1-.5*s[j]) for j in q[1:-1]);options.append(value)
        np.testing.assert_allclose(obj,min(options),atol=1e-12)
    out=HERE/'runs/segment_v1';p=core.read(out/'protocol.json');f=core.read(out/'selection_freeze.json');sel=f['selected'];rows=core.read(out/'validation_grid.json')
    assert core.sha(HERE/'segment.py')==p['source_sha256'] and core.sha(out/'protocol.json')==f['protocol_sha256'] and core.sha(out/'validation_grid.json')==f['validation_grid_sha256']
    assert min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))==sel
    z=np.load(HERE/'runs/score_preparation/scores.npz');cached={};paths={}
    for r in rows:
        c=r['config'];total=np.zeros(3,dtype=int)
        for i in split['validation']:
            key=(i['id'],c['kernel'],c['scale']);pk=key+(c['penalty'],c['alpha'],c['mindur'])
            if key not in cached:cached[key]=segment.costs(i['x']['gemma'][:,:768],c['kernel'],c['scale'])
            if pk not in paths:paths[pk]=segment.partition(cached[key],z['mean__'+i['id']],c['penalty'],c['alpha'],c['mindur'])[0]
            pred=i['times'][paths[pk]]+c['shift'];pred=pred[(pred>0)&(pred<i['duration_s'])];total+=matched(pred,i['bounds'],1)
        assert core.metric(*map(int,total))=={k:r[k] for k in core.metric(*map(int,total))}
    result=core.read(out/'results.json');c=sel['config']
    for name,items in split.items():
        preds=core.read(out/f'{name}_predictions.json')
        for tol in [1,3,5]:
            total=np.zeros(3,dtype=int)
            for i,r in zip(items,preds):
                expected=segment.predictions(i,segment.costs(i['x']['gemma'][:,:768],c['kernel'],c['scale']),z['mean__'+i['id']],c)
                np.testing.assert_array_equal(expected,r['times']);total+=matched(r['times'],i['bounds'],tol);graphs+=1
            assert core.metric(*map(int,total))==result[name][str(tol)]
    core.dump(HERE/'followup_verification.json',dict(status='passed',at=core.now(),localizer_arrays_bitwise=arrays,localizer_validation_rows=720,
        global_segmentation_validation_rows=len(rows),independent_graph_rows=graphs,global_optimizer_bruteforce_checks=3,source_sha256=core.sha(__file__)))
    print('FOLLOWUP PASS',arrays,graphs,len(rows),flush=True)

if __name__=='__main__':main()
