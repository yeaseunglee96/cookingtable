"""Independent stage experiment checks and label-free inference replay."""
import csv,json
import numpy as np
import networkx as nx
import torch
from cache_scores import HERE,ROOT,OLD,core,fixed
from stage import StageNet,labels,predict
from stage_decode import OUT,decode,evaluate
from predict_stage import infer

def counts(pred,gt,tol):
    g=nx.Graph();g.add_edges_from((('p',j),('g',k)) for j,t in enumerate(pred) for k,b in enumerate(gt) if abs(t-b)<=tol+1e-9)
    tp=len(nx.max_weight_matching(g,maxcardinality=True));return tp,len(pred)-tp,len(gt)-tp

def main():
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));items=[i for v in split.values() for i in v];lab=labels(items,receipts)
    mp=core.read(HERE/'runs/stage_v1/protocol.json');p=core.read(OUT/'protocol.json');freeze=core.read(OUT/'selection_freeze.json')
    assert core.sha(HERE/'stage.py')==mp['source_sha256']==p['model_source_sha256'] and core.sha(HERE/'stage_decode.py')==p['source_sha256']
    assert not p['stage_results_exist'] and core.sha(OUT/'protocol.json')==freeze['protocol_sha256'] and core.sha(OUT/'validation_grid.json')==freeze['validation_grid_sha256']
    refs={r['id']:r for r in receipts};auxchecks=0
    for i in items:
        rows=list(csv.DictReader((ROOT/refs[i['id']]['csv_path']).open(encoding='utf-8-sig',newline='')))
        ids=np.array([next((n for n,r in enumerate(rows) if float(r['start_s'])<=t<float(r['end_s'])),-1) for t in i['times']])
        np.testing.assert_array_equal(ids,lab[i['id']]['stage'])
        for k,radius in enumerate([1,4,8]):
            for t in np.flatnonzero(lab[i['id']]['pairmask'][k]):assert lab[i['id']]['pair'][k,t]==(ids[t-radius]!=ids[t+radius]);auxchecks+=1
        hard=lab[i['id']]['hard'];assert not np.any(i['y'][hard]);assert np.all(np.min(abs(i['times'][hard,None]-i['bounds'][None,:]),axis=1)>2)
    joined=np.concatenate([i['x']['gemma'][i['mask']] for i in split['train']]);mean=joined.mean(0);std=np.maximum(joined.std(0),.01)
    allreceipts=list((HERE/'runs/stage_v1').glob('*/seed*/receipt.json'));assert len(allreceipts)==15
    for path in allreceipts:
        r=core.read(path);assert r['steps']==400 and core.sha(path.parent/'best.pt')==r['checkpoint_sha256']
        assert r['train_ids']==[i['id'] for i in split['train']] and r['validation_ids']==[i['id'] for i in split['validation']]
        assert min(r['history'],key=lambda h:h['validation_loss'])['step']==r['best_step']
    rows=core.read(OUT/'validation_grid.json');curves=np.load(HERE/'runs/stage_v1/validation_scores.npz');graphs=0
    for r in rows:
        z={k:curves[r['spec']+'__'+k] for i in split['validation'] for k in ['score__'+i['id'],'pair__'+i['id']]}
        met,_=evaluate(split['validation'],z,r['config']);assert all(met[k]==r[k] for k in met)
    choose=lambda rr:min([r for r in rr if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    assert choose([r for r in rows if r['spec']!='boundary_only'])==freeze['selected'];assert choose([r for r in rows if r['spec']=='boundary_only'])==freeze['ablation']
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    arrays=0;results=core.read(OUT/'results.json')
    for method,key in [('stage','selected'),('ablation','ablation')]:
        sel=freeze[key];replays=[]
        with np.load(OUT/f'{method}_scores.npz') as z:
            for seed in mp['seeds']:
                ck=torch.load(HERE/'runs/stage_v1'/sel['spec']/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
                np.testing.assert_array_equal(mean,ck['mean']);np.testing.assert_array_equal(std,ck['std'])
                model=StageNet(len(mean)).cuda();model.load_state_dict(ck['state_dict']);ss=predict(model,items,mean,std);replays.append(ss)
                for k,a in ss.items():np.testing.assert_array_equal(a,z[f'seed{seed}__'+k]);arrays+=1
            for k in replays[0]:np.testing.assert_array_equal(np.mean([s[k] for s in replays],axis=0),z[k]);arrays+=1
            for name,videos in split.items():
                for tol in [1,3,5]:
                    met,pred=evaluate(videos,z,sel['config'],tol);assert met==results[method][name][str(tol)]
                    for i,r in zip(videos,pred):assert counts(r['times'],i['bounds'],tol)==core.counts(np.asarray(r['times']),i['bounds'],tol);graphs+=1
    # Count-free contract: duration does not allocate cuts; no eligible point means zero.
    c=dict(threshold=.5,sigma=0,spacing=1,pair_fusion=0,mode='all');i=dict(id='toy',times=np.arange(20),duration_s=20)
    z=dict(score__toy=np.zeros(20),pair__toy=np.zeros(20));assert len(decode(i,z,c))==0
    z['score__toy'][10]=1;assert decode(i,z,c).tolist()==[10];i['duration_s']=2000;assert decode(i,z,c).tolist()==[10]
    for i in split['test']:
        r=refs[i['id']];result=infer(ROOT/r['gemma_path'],i['duration_s']);saved=next(r for r in core.read(OUT/'stage_test_predictions.json') if r['video_id']==i['id'])
        np.testing.assert_array_equal(result['boundaries_s'],saved['times'])
    core.dump(OUT/'verification.json',dict(status='passed',at=core.now(),models=15,updates=6000,arrays_bitwise=arrays,independent_graph_rows=graphs,
        validation_rows_recomputed=len(rows),pair_targets_independently_checked=auxchecks,train_only_normalization_exact=True,label_free_cli_replays=6,
        no_quota_contract_checks=3,source_sha256=core.sha(__file__),paid_calls=0))
    print('STAGE PASS',arrays,graphs,len(rows),auxchecks,flush=True)

if __name__=='__main__':main()
