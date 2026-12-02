"""Independent graph matching, selection reconstruction, and selected model replay."""
import pathlib,copy
import networkx as nx
import numpy as np
import torch
from cache_scores import HERE,OLD,core,fixed
from train import RegularHead,transform
from decode import evaluate,decode

def matched(pred,gt,tol):
    g=nx.Graph();g.add_edges_from((('p',j),('g',k)) for j,p in enumerate(pred) for k,t in enumerate(gt) if abs(p-t)<=tol+1e-9)
    pairs=nx.max_weight_matching(g,maxcardinality=True)
    return len(pairs),len(pred)-len(pairs),len(gt)-len(pairs)

def main():
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));checked=0
    baseline_receipt=core.read(HERE/'runs/baseline_audit/input_receipt.json')
    assert core.sha(OLD/'runs/fixed_v1/predictions.json')==baseline_receipt['baseline_predictions_sha256']
    assert core.sha(OLD/'runs/fixed_v1/test_scores.npz')==baseline_receipt['baseline_scores_sha256']
    obs=core.read(HERE/'runs/baseline_audit/visual_observations.json');assert len(obs['records'])==89
    for r in obs['records']:assert core.sha(r['evidence'])==r['evidence_sha256']
    trainout=HERE/'runs/train_v1';p=core.read(trainout/'protocol.json');selection=core.read(trainout/'selection_freeze.json');selected=selection['selected']
    assert core.sha(HERE/'train.py')==p['source_sha256'] and core.sha(HERE/'decode.py')==p['decoder_sha256']
    assert core.sha(trainout/'protocol.json')==selection['protocol_sha256']
    assert core.sha(trainout/'validation_grid.json')==selection['validation_grid_sha256']
    rows=core.read(trainout/'validation_grid.json');chosen=min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']));assert chosen==selected
    with np.load(trainout/'validation_scores.npz') as z:
        for r in rows:
            curves={'mean__'+i['id']:z[r['variant']+'__mean__'+i['id']] for i in split['validation']}
            met,_=evaluate(split['validation'],curves,r['config'])
            assert all(met[k]==r[k] for k in met)
    graphrows=0
    for folder,methods in [(HERE/'runs/decode_v1',['baseline','primary','secondary']),(trainout,[''])]:
        for method in methods:
            for name,items in split.items():
                path=folder/(f'{method}_{name}_predictions.json' if method else f'{name}_predictions.json');preds=core.read(path)
                for i in items:
                    r=next(r for r in preds if r['video_id']==i['id'])
                    for tol in [1,3,5]:
                        assert matched(r['times'],i['bounds'],tol)==core.counts(np.asarray(r['times']),i['bounds'],tol);graphrows+=1
    v=next(v for v in p['variants'] if v['name']==selected['variant']);sp=transform(split,v)
    cfg=dict(training,**{k:v[k] for k in ['width','dropout','weight_decay']},steps=200,validation_every=5)
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    joined=np.concatenate([i['x']['gemma'][i['mask']] for i in sp['train']]);mean=joined.mean(0);std=np.maximum(joined.std(0),.01)
    allitems=[i for items in sp.values() for i in items];replays=[]
    with np.load(trainout/'selected_scores.npz') as z:
        for seed in p['seeds']:
            folder=trainout/v['name']/f'seed{seed}';rec=core.read(folder/'receipt.json');assert core.sha(folder/'best.pt')==rec['checkpoint_sha256']
            ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False)
            np.testing.assert_array_equal(mean,ck['mean']);np.testing.assert_array_equal(std,ck['std'])
            assert rec['train_ids']==[i['id'] for i in sp['train']] and rec['validation_ids']==[i['id'] for i in sp['validation']]
            best=min(rec['history'],key=lambda r:r['validation_bce']);assert best['step']==rec['best_step']
            model=RegularHead(len(mean),cfg).cuda();model.load_state_dict(ck['state_dict']);scores=core.predict(model,allitems,'gemma',mean,std,'cuda');replays.append(scores)
            for i in allitems:np.testing.assert_array_equal(scores[i['id']],z[f'seed{seed}__'+i['id']]);checked+=1
        for i in allitems:np.testing.assert_array_equal(np.mean([s[i['id']] for s in replays],axis=0),z['mean__'+i['id']]);checked+=1
        results=core.read(trainout/'results.json')
        for name,items in sp.items():
            for tol in [1,3,5]:
                met,_=evaluate(items,z,selected['config'],tol);assert met==results[name][str(tol)]
    core.dump(HERE/'verification.json',dict(status='passed',at=core.now(),validation_rows_recomputed=len(rows),independent_graph_rows=graphrows,
        selected_checkpoint_count=5,score_arrays_bitwise=checked,original89_evidence_hashes_verified=True,train_normalization_exact=True,
        baseline_unchanged=True,source_sha256=core.sha(__file__),selected=selected,paid_calls=0))
    print('PASS',len(rows),graphrows,checked,flush=True)

if __name__=='__main__':main()
