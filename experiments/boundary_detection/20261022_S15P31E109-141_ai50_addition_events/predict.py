"""Label-free event inference from numerical caches. Never open dataset/annotations."""
import argparse
import numpy as np,torch
from common import H,read,sha,dump
from experiment import EventTCN,ensemble,decode
def infer(run,gemma,dense,duration,device='cpu'):
 cfg=read(run/'protocol.json');fr=read(run/'selection_freeze.json');arm=fr['selected']
 with np.load(gemma,allow_pickle=False) as z:g=z['frames'].astype(np.float32);gt=z['timestamps'].astype(np.float64)
 assert g.shape==(len(gt),768) and np.isfinite(g).all() and np.all(np.diff(gt)>0)
 g/=np.maximum(np.linalg.norm(g,axis=1,keepdims=True),1e-6);gd=np.r_[np.zeros_like(g[:1]),abs(g[1:]-g[:-1])]
 if arm.startswith('spatial5'):
  assert dense is not None
  with np.load(dense,allow_pickle=False) as z:t=z['timestamps_s'].copy();sp=z['spatial'].astype(np.float32);motion=z['motion'].astype(np.float32)
  ix=np.clip(np.searchsorted(gt,t,side='right')-1,0,len(gt)-1);assert np.all(gt[ix]<=t+1e-5);x=np.column_stack([g[ix],gd[ix],sp,motion]);assert x.shape==(len(t),3912)
 else:t=gt;x=np.column_stack([g,gd])
 assert np.all(np.diff(t)>0) and np.isfinite(x).all() and t[0]>=0 and t[-1]<=duration
 torch.set_num_threads(4);raw=[]
 for seed in cfg['seeds']:
  p=run/'models'/arm/f'seed{seed}'/'best.pt';assert sha(p)==fr['checkpoint_hashes'][str(p.relative_to(run))];ck=torch.load(p,map_location='cpu',weights_only=False);model=EventTCN(len(ck['mean']),cfg['arms'][arm],cfg['width']).to(device).eval();model.load_state_dict(ck['state_dict']);xx=np.clip((x-ck['mean'])/ck['std'],-10,10).astype(np.float32)
  with torch.inference_mode():raw.append(model(torch.from_numpy(xx.T.copy())[None].to(device))[0].T.cpu().numpy())
 scores=ensemble(raw);pred=decode(t,scores,duration,fr['threshold'])
 return dict(arm=arm,threshold=fr['threshold'],duration_s=duration,predictions=pred,note='Label-free deployment predictions; do not apply evaluation unknown/ignored masks'),t,scores
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--gemma',required=True);p.add_argument('--dense');p.add_argument('--duration',type=float,required=True);p.add_argument('--output',required=True);a=p.parse_args()
 from pathlib import Path
 info,t,score=infer(Path(a.run),a.gemma,a.dense,a.duration);out=Path(a.output);dump(out,info);np.savez_compressed(out.with_suffix('.npz'),timestamps_s=t,scores=score);print(info)
if __name__=='__main__':main()
