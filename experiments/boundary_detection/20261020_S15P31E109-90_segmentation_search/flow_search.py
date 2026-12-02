"""Flow episode starts/ends, direction changes and color fusion; no learned model."""
import argparse
import json
import time
import numpy as np
from scipy.ndimage import gaussian_filter1d
from search import HERE,ROOT,SNAPSHOT,base,sha
from spatial_search import pool,shifts
from numeric_sweep import run_sweep


def build(features,item,cfg):
    x=features['flow'];scores={}
    for channel in cfg['channels']:
        for pooling in cfg['pooling']:
            raw=pool(x[:,:,channel],pooling)
            for smooth in cfg['smoothing_s']:
                level=gaussian_filter1d(raw,sigma=smooth*cfg['fps']);delta=np.r_[0,np.diff(level)]*cfg['fps'];onset=np.maximum(delta,0);offset=np.maximum(-delta,0)
                for mode,score in [('level',level),('onset',onset),('offset',offset),('both',onset+offset)]:scores[f'c{channel}_{pooling}_s{smooth}_{mode}']=score
    for window in cfg['windows_s']:
        change=shifts(x,window,cfg['fps'])
        for pooling in cfg['pooling']:scores[f'change_w{window}_{pooling}']=pool(change,pooling)
    r=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))[item['id']];assert sha(ROOT/r['source'])==r['sha256']
    classic=base.signals(dict(np.load(ROOT/r['source'])))['hsv_full'];hsv=np.interp(features['times'],np.arange(len(classic))/2,classic);scores['historical_hsv_interpolated']=hsv
    for key in ['c0_top4_s0.25_onset','c0_top4_s0.25_offset','c4_top4_s0.25_level','change_w1_top4']:
        a,b=base.rank(hsv),base.rank(scores[key]);scores['hsv_mean_'+key]=(a+b)/2;scores['hsv_geometric_'+key]=np.sqrt(a*b)
    return scores


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--wait-for-features',action='store_true');a=p.parse_args()
    cfg=json.loads((HERE/'config_flow.json').read_text(encoding='utf-8'));fs=HERE/'feature_sets'/cfg['feature_set'];last=0
    while a.wait_for_features and not (fs/'validation.json').exists():
        if time.monotonic()-last>60:print(json.dumps(dict(event='waiting_for_complete_flow_features')),flush=True);last=time.monotonic()
        time.sleep(5)
    run_sweep(a.run_id,'config_flow.json',build)
