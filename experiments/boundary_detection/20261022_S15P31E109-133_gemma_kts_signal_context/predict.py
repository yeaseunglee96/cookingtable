"""Label-free prediction from the same frozen Gemma frame feature cache schema."""
import argparse
import pathlib
import numpy as np
import torch
import core_snapshot as c
from signals import kts_signals, feature_channels, threshold_events


def infer(run, feature_path, duration_s, device='cpu'):
    run=pathlib.Path(run);p=c.read(run/'protocol.json');cfg=p['config'];training=p['training_config']
    frozen=c.read(run/'selection_freeze.json')
    for name,h in frozen['checkpoints'].items():
        if name.startswith(('base_full/','meta/')):assert c.sha(run/name)==h
    with np.load(feature_path,allow_pickle=False) as z:
        raw=z['frames'].astype(np.float32);times=z['timestamps'].astype(np.float64)
        assert raw.shape==(len(times),768) and np.isfinite(raw).all() and np.all(np.diff(times)>0)
        # Preserve the historical shared-prefix choice, explicitly supplied by duration.
        assert len(times)>1 and times[-1]<duration_s+1e-6
    e=raw/np.maximum(np.linalg.norm(raw,axis=1,keepdims=True),1e-6)
    x=np.concatenate([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]],axis=1)
    item=dict(id='input',times=times,duration_s=duration_s,x={'gemma':x})
    base=[]
    for seed in cfg['seeds']:
        ck=torch.load(run/'base_full'/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
        model=c.Head(len(ck['mean']),training).to(device);model.load_state_dict(ck['state_dict'])
        base.append(c.predict(model,[item],'gemma',ck['mean'],ck['std'],device)['input'])
    base=np.mean(base,axis=0);ks,kbase,cuts=kts_signals(e,times,duration_s,cfg)
    scores={'tcn_base':base,'kts_curve':kbase}
    for arm in cfg['arms']:
        item['x'][arm]=feature_channels(base,ks,arm);pred=[]
        for seed in cfg['seeds']:
            ck=torch.load(run/'meta'/arm/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
            mc=dict(training,dilations=[] if arm=='fusion_point' else cfg['dilations'])
            model=c.Head(len(ck['mean']),mc).to(device);model.load_state_dict(ck['state_dict'])
            pred.append(c.predict(model,[item],arm,ck['mean'],ck['std'],device)['input'])
        scores[arm]=np.mean(pred,axis=0)
    events={m:threshold_events(times,s,duration_s,frozen['thresholds'][m],cfg['nms_s']).tolist() for m,s in scores.items()}
    return times,scores,events,cuts


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--features',required=True)
    p.add_argument('--duration',type=float,required=True);p.add_argument('--output',required=True);a=p.parse_args()
    torch.set_num_threads(4)
    times,scores,events,cuts=infer(a.run,a.features,a.duration)
    out=pathlib.Path(a.output)
    if out.exists():raise FileExistsError(out)
    c.dump(out,dict(feature_sha256=c.sha(a.features),duration_s=a.duration,times=times.tolist(),
                   scores={k:v.tolist() for k,v in scores.items()},events=events,kts_cuts=cuts,
                   reference_labels_read=False,encoder_forward=False))


if __name__=='__main__':main()
