"""Label-free inference from an existing 1fps Gemma feature NPZ. No count quota."""
import argparse,pathlib
import numpy as np
import torch
from cache_scores import HERE,core
from stage import StageNet,predict
from stage_decode import decode,OUT

def infer(feature_path,duration_s,device='cuda'):
    bundle=core.read(OUT/'model_bundle.json');assert core.sha(HERE/'stage.py')==bundle['model_source_sha256'];assert core.sha(HERE/'stage_decode.py')==bundle['decoder_sha256']
    with np.load(feature_path,allow_pickle=False) as z:e=z['frames'].astype(np.float32);times=z['timestamps'].astype(float)
    assert e.ndim==2 and e.shape==(len(times),768) and len(times)>2 and np.isfinite(e).all() and np.isfinite(times).all()
    assert np.allclose(np.diff(times),1,atol=1e-5) and 0<=times[0] and times[-1]<=duration_s
    e=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-6);diff=np.concatenate([np.zeros_like(e[:1]),abs(e[1:]-e[:-1])])
    i=dict(id='input',times=times,duration_s=duration_s,x={'gemma':np.concatenate([e,diff],axis=1)})
    scores=[]
    for r in bundle['default']['checkpoints']:
        p=HERE/r['path'];assert core.sha(p)==r['sha256'];ck=torch.load(p,map_location='cpu',weights_only=False)
        model=StageNet(len(ck['mean'])).to(device);model.load_state_dict(ck['state_dict']);model.eval()
        with torch.inference_mode():
            logits,pair,_=model(torch.from_numpy(core.normalize(i,'gemma',ck['mean'],ck['std']).T.copy()).unsqueeze(0).to(device))
        scores.append(dict(score__input=torch.sigmoid(logits)[0].cpu().numpy(),pair__input=torch.sigmoid(pair)[0,0].cpu().numpy()))
    z={k:np.mean([s[k] for s in scores],axis=0) for k in scores[0]};cuts=decode(i,z,bundle['default']['decoder'])
    return dict(boundaries_s=cuts.tolist(),count=len(cuts),duration_s=duration_s,decoder=bundle['default']['decoder'],no_fixed_count=True,
        feature_sha256=core.sha(feature_path),model_bundle_sha256=core.sha(OUT/'model_bundle.json'),labels_used=False)

def main():
    p=argparse.ArgumentParser();p.add_argument('--features',required=True);p.add_argument('--duration',type=float,required=True);p.add_argument('--output',required=True);p.add_argument('--device',default='cuda',choices=['cuda','cpu']);a=p.parse_args()
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    output=pathlib.Path(a.output);assert not output.exists();core.dump(output,infer(a.features,a.duration,a.device));print(str(output),flush=True)

if __name__=='__main__':main()
