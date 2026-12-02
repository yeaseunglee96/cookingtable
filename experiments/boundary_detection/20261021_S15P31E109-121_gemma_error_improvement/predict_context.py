"""Final label-free inference: recall-preserving proposals, then train-only context gate."""
import argparse,pathlib
import numpy as np
import joblib
import torch
from cache_scores import HERE,core
from predict_recovery import infer as raw_infer
from recover_dense import decode
from context_gate import OUT,features

def infer(feature_path,duration_s,device='cuda'):
    bundle=core.read(OUT/'model_bundle.json')
    for path,sha in bundle['source_hashes'].items():assert core.sha(HERE/path)==sha
    i,curves=raw_infer(feature_path,duration_s,device,return_curves=True)
    cuts=decode(i,curves['old'],curves['stage'],curves['pair'],bundle['base_config'])
    x=features(i,cuts,curves['old'],curves['stage'],curves['pair'],bundle['spec']['confidence']);prob=[]
    for r in bundle['gate_models']:
        path=HERE/r['path'];assert core.sha(path)==r['sha256'];model=joblib.load(path)
        prob.append(model.predict_proba(x)[:,1] if len(x) else np.empty(0))
    mean=np.mean(prob,axis=0);chosen=cuts[mean>=bundle['threshold']]
    return dict(boundaries_s=chosen.tolist(),count=len(chosen),duration_s=duration_s,proposed_count=len(cuts),no_fixed_count=True,labels_used=False,
        feature_sha256=core.sha(feature_path),model_bundle_sha256=core.sha(OUT/'model_bundle.json'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--features',required=True);p.add_argument('--duration',required=True,type=float);p.add_argument('--output',required=True);p.add_argument('--device',choices=['cpu','cuda'],default='cuda');a=p.parse_args()
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    output=pathlib.Path(a.output);assert not output.exists();core.dump(output,infer(a.features,a.duration,a.device));print(str(output),flush=True)

if __name__=='__main__':main()
