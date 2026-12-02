"""Inference from numerical feature caches only; never open labels or dataset JSON."""
import argparse,pathlib
import numpy as np,torch
import temporal as c,ai50_model as am,ai50_evaluate as ev
from signals import kts_signals


def infer(run,gemma_file,difference_file,duration,device='cpu'):
 run=pathlib.Path(run);cfg=c.read(run/'protocol.json')['config'];freeze=c.read(run/'selection_freeze.json')
 for name,h in freeze['checkpoint_hashes'].items():
  if name.startswith(('base_full/','meta/')):assert c.sha(run/name)==h
 with np.load(gemma_file,allow_pickle=False) as z:
  e=z['frames'].astype(np.float32);times=z['timestamps'].astype(np.float64)
  assert str(z['revision'].item())==cfg['encoder_revision']
 with np.load(difference_file,allow_pickle=False) as z:
  delta=z['difference'].astype(np.float32);valid=z['difference_valid'].copy()
  np.testing.assert_array_equal(times,z['timestamps_s'])
 assert e.shape==(len(times),768) and delta.shape==(len(times),45) and valid.dtype==bool
 assert np.isfinite(e).all() and np.isfinite(delta[valid]).all() and np.all(np.diff(times)>0)
 assert times[0]>=0 and times[-1]<=duration
 e=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-6)
 x=np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(e[1:]-e[:-1])]])
 item=dict(id='input',x={'gemma':x});base={'gemma':[],'difference':[]}
 for seed in cfg['seeds']:
  ck=torch.load(run/'base_full/gemma'/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
  model=c.Head(len(ck['mean']),cfg).to(device);model.load_state_dict(ck['state_dict'])
  base['gemma'].append(c.predict(model,[item],'gemma',ck['mean'],ck['std'],device)['input'])
  model,ck=am.restore_checkpoint(run/'base_full/difference'/f'seed{seed}'/'checkpoint.pt',device)
  n=ck['normalization']['difference'];normalized=(delta-np.asarray(n['mean'],np.float32))/np.asarray(n['std'],np.float32)
  normalized=np.where(valid[:,None],normalized,0)
  inputs={'difference':torch.as_tensor(np.column_stack([normalized,valid]).T[None],dtype=torch.float32,device=device)}
  with torch.inference_mode():base['difference'].append(torch.sigmoid(model(inputs)).cpu().numpy())
 g=np.mean(base['gemma'],axis=0);d=np.mean(base['difference'],axis=0)
 k,kb,cuts=kts_signals(e,times,duration,cfg);scores={'gemma_tcn':g,'ai50_difference':d,'kts_curve':kb}
 for arm in cfg['arms']:
  item['x'][arm]=g[:,None] if arm=='gemma_context' else np.column_stack([g,k] if arm=='fusion6_context' else [g,k,d])
  preds=[]
  for seed in cfg['seeds']:
   ck=torch.load(run/'meta'/arm/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
   tc=dict(cfg,dilations=[] if arm=='fusion7_point' else cfg['dilations']);model=c.Head(len(ck['mean']),tc).to(device);model.load_state_dict(ck['state_dict'])
   preds.append(c.predict(model,[item],arm,ck['mean'],ck['std'],device)['input'])
  scores[arm]=np.mean(preds,axis=0)
 # No label-derived unknown mask is available in this deployment entry point.
 events={m:ev.peaks(times,s,np.ones(len(times),bool),freeze['thresholds'][m],cfg['nms_s']) for m,s in scores.items()}
 return times,scores,events,cuts


if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--gemma-features',required=True);p.add_argument('--difference-features',required=True)
 p.add_argument('--duration',type=float,required=True);p.add_argument('--output',required=True);a=p.parse_args();out=pathlib.Path(a.output)
 if out.exists():raise FileExistsError(out)
 torch.set_num_threads(4);t,ss,events,cuts=infer(a.run,a.gemma_features,a.difference_features,a.duration)
 c.dump(out,dict(timestamps_s=t.tolist(),scores={m:s.tolist() for m,s in ss.items()},events=events,kts_cuts=cuts,
  labels_read=False,label_unknown_mask_applied=False,feature_hashes=[c.sha(a.gemma_features),c.sha(a.difference_features)],
  note='Unmasked deployment predictions. The experiment evaluation separately excludes frozen AI-label unknown intervals.'))
