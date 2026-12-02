"""Recompute frozen116 train/val/test curves without fitting or choosing settings."""
import pathlib,sys,json,hashlib,importlib.util
import numpy as np
import torch

HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parents[2]
OLD=ROOT/'experiments/boundary_detection/20261021_S15P31E109-116_gemma_fixed_split'
sys.path.insert(0,str(OLD))
import core_snapshot as core
spec=importlib.util.spec_from_file_location('fixed116',OLD/'run.py');fixed=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixed)


def main():
    out=HERE/'runs/score_preparation';out.mkdir(parents=True,exist_ok=False)
    old=OLD/'runs/fixed_v1';p=core.read(old/'protocol.json');cfg=p['config'];training,split,receipts,audit=fixed.inputs(cfg)
    assert core.sha(OLD/'run.py')==p['source_sha256'] and core.sha(OLD/'core_snapshot.py')==p['core_sha256']
    assert receipts==p['input_receipts'] and audit==p['input_audit']
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    allitems=[i for s in ['train','validation','test'] for i in split[s]];curves={};models=[]
    for seed in cfg['seeds']:
        folder=old/'models'/f'seed{seed}';rec=core.read(folder/'receipt.json');assert core.sha(folder/'best.pt')==rec['checkpoint_sha256']
        ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False);model=core.Head(len(ck['mean']),training).cuda();model.load_state_dict(ck['state_dict'])
        scores=core.predict(model,allitems,'gemma',ck['mean'],ck['std'],'cuda')
        for vid,a in scores.items():curves[f'seed{seed}__{vid}']=a
        models.append(dict(seed=seed,checkpoint_sha256=rec['checkpoint_sha256']))
    for i in allitems:curves['mean__'+i['id']]=np.mean([curves[f'seed{s}__{i["id"]}'] for s in cfg['seeds']],axis=0)
    with np.load(old/'test_scores.npz') as z:
        for i in split['test']:
            np.testing.assert_array_equal(curves['mean__'+i['id']],z['gemma_5seed__'+i['id']])
            for s in cfg['seeds']:np.testing.assert_array_equal(curves[f'seed{s}__{i["id"]}'],z[f'gemma_seed{s}__{i["id"]}'])
    np.savez_compressed(out/'scores.npz',**curves)
    baseline={}
    for name,items in split.items():
        total=[0,0,0]
        for i in items:
            pred=core.candidates(i['times'],curves['mean__'+i['id']],i['duration_s'],4);total=[a+b for a,b in zip(total,core.counts(pred,i['bounds'],1))]
        baseline[name]=core.metric(*total)
    receipt=dict(status='passed_fixed_scores_no_new_training',models=models,old_protocol_sha256=core.sha(old/'protocol.json'),
                 scores_sha256=core.sha(out/'scores.npz'),source_sha256=core.sha(__file__),input_receipts=receipts,split_ids={s:[i['id'] for i in v] for s,v in split.items()},
                 baseline_fixed4_matching=baseline,test_arrays_exact=36,paid_calls=0,new_encoder_forwards=0,
                 scope='Repeated existing fixed116 inference. train curves are in-sample; validation may select settings; test already development-exposed.')
    core.dump(out/'receipt.json',receipt);print(json.dumps(baseline),flush=True)


if __name__=='__main__':main()
