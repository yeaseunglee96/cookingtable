"""Audio phase changes and visual fusion as numerical segmentation candidates."""
import argparse
import json
import time
import numpy as np
from scipy.ndimage import gaussian_filter1d
from search import HERE,ROOT,SNAPSHOT,base,sha
from spatial_search import shifts
from numeric_sweep import run_sweep


def build(features,item,cfg):
    available=bool(features['available']);scores={}
    for source in ['rms','flux']:
        for smoothing in [.25,.75]:
            x=gaussian_filter1d(features[source],sigma=smoothing*4);delta=np.r_[0,np.diff(x)]*4
            for mode,v in [('level',x),('onset',np.maximum(delta,0)),('offset',np.maximum(-delta,0)),('both',np.abs(delta))]:scores[f'{source}_s{smoothing}_{mode}']=v if available else np.zeros_like(v)
    for window in [.5,1,2,4]:scores[f'band_change_w{window}']=shifts(features['bands'][:,None,:],window,4).ravel() if available else np.zeros(len(features['times']))
    r=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))[item['id']];assert sha(ROOT/r['source'])==r['sha256'];hsv=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full']
    visual=np.interp(features['times'],np.arange(len(hsv))/2,hsv);scores['historical_hsv_interpolated']=visual
    for key in ['rms_s0.25_onset','rms_s0.25_offset','flux_s0.25_level','band_change_w0.5','band_change_w1']:
        a,b=base.rank(visual),base.rank(scores[key]);scores['hsv_mean_'+key]=(a+b)/2 if available else visual.copy();scores['hsv_geometric_'+key]=np.sqrt(a*b) if available else visual.copy()
    return scores


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--wait-for-features',action='store_true');a=p.parse_args();last=0
    cfg=json.loads((HERE/'config_audio.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set']
    while a.wait_for_features and not (fs/'validation.json').exists():
        if time.monotonic()-last>60:print(json.dumps(dict(event='waiting_for_audio_features')),flush=True);last=time.monotonic()
        time.sleep(5)
    run_sweep(a.run_id,'config_audio.json',build)
