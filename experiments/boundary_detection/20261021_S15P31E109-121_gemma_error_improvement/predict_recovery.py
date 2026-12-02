"""Label-free dual-family recovery inference, with no rate or output-count quota."""
import argparse,pathlib
import numpy as np
import torch
from cache_scores import HERE,ROOT,core
from stage import StageNet
from recover_compact import OUT,decode

def infer(feature_path,duration_s,device='cuda',return_curves=False):
    bundle=core.read(OUT/'model_bundle.json')
    for path,sha in bundle['source_hashes'].items():assert core.sha(ROOT/path)==sha
    with np.load(feature_path,allow_pickle=False) as z:raw=z['frames'].astype(np.float32);times=z['timestamps'].astype(float)
    assert raw.shape==(len(times),768) and len(times)>2 and np.isfinite(raw).all() and np.isfinite(times).all()
    assert np.allclose(np.diff(times),1,atol=1e-5) and 0<=times[0] and times[-1]<=duration_s
    e=raw/np.maximum(np.linalg.norm(raw,axis=1,keepdims=True),1e-6);d=np.concatenate([np.zeros_like(e[:1]),abs(e[1:]-e[:-1])]);i=dict(id='input',times=times,duration_s=duration_s,x={'gemma':np.concatenate([e,d],1)})
    curves={}
    for family in ['old','stage']:
        scores=[];pairs=[]
        for checkpoint in bundle[family]:
            p=ROOT/checkpoint['path'];assert core.sha(p)==checkpoint['sha256'];ck=torch.load(p,map_location='cpu',weights_only=False)
            model=(core.Head(len(ck['mean']),bundle['old_training_config']) if family=='old' else StageNet(len(ck['mean']))).to(device);model.load_state_dict(ck['state_dict']);model.eval()
            with torch.inference_mode():
                output=model(torch.from_numpy(core.normalize(i,'gemma',ck['mean'],ck['std']).T.copy()).unsqueeze(0).to(device))
                if family=='old':scores.append(torch.sigmoid(output)[0].cpu().numpy())
                else:scores.append(torch.sigmoid(output[0])[0].cpu().numpy());pairs.append(torch.sigmoid(output[1])[0,0].cpu().numpy())
        curves[family]=np.mean(scores,axis=0)
        if family=='stage':curves['pair']=np.mean(pairs,axis=0)
    if return_curves:return i,curves
    cuts=decode(i,curves['old'],curves['stage'],curves['pair'],bundle['decoder'])
    return dict(boundaries_s=cuts.tolist(),count=len(cuts),duration_s=duration_s,no_fixed_count=True,labels_used=False,
        feature_sha256=core.sha(feature_path),bundle_sha256=core.sha(OUT/'model_bundle.json'))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--features',required=True);parser.add_argument('--duration',required=True,type=float);parser.add_argument('--output',required=True);parser.add_argument('--device',choices=['cuda','cpu'],default='cuda');a=parser.parse_args()
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    output=pathlib.Path(a.output);assert not output.exists();core.dump(output,infer(a.features,a.duration,a.device));print(str(output),flush=True)

if __name__=='__main__':main()
