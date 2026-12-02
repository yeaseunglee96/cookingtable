"""Post-hoc plots of two previously documented misses; no model/API inference."""
import json
from pathlib import Path
import subprocess
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from search import HERE,ROOT,SNAPSHOT,sha,dump,table,base
from spatial_dino_search import spatial_signals,normalize,window_change


def main():
    out=HERE/'diagnostics/20261020_spatial_dino_existing_misses_v1';out.mkdir(parents=True,exist_ok=False)
    feature_set=HERE/'feature_sets/20261020_dino_spatial_tiles_2fps_v1';vid='07562391322b'
    er=json.loads((feature_set/'receipts.json').read_text(encoding='utf-8'))[vid]
    path=ROOT/er['source'];assert sha(path)==er['sha256']
    with np.load(path) as loaded:f={k:loaded[k] for k in ['times','dino_tiles','dino_mean']}
    cr=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))[vid]
    path=ROOT/cr['source'];assert sha(path)==cr['sha256']
    with np.load(path) as loaded:classic=base.signals({k:loaded[k] for k in loaded.files})
    cfg=json.loads((HERE/'config_spatial_dino.json').read_text(encoding='utf-8'))
    scores=spatial_signals(f,classic['hsv_full'],cfg);times=f['times']
    chosen=['global_w1','tile_w1_max','tile_w1_top3','classic_hsv']
    ranks={k:base.rank(scores[k]) for k in chosen}
    protocol=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))
    item=next(i for i in protocol['inputs'] if i['id']==vid)
    assert sha(ROOT/item['label'])==item['label_sha256']
    local=window_change(normalize(f['dino_tiles'].astype(float)),1)
    scale=max(float(np.quantile(local,.99)),1e-12)
    cases=[]
    plt.rcParams.update({'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False})
    for target in [79.061,182.016]:
        ref=next(b for b in item['boundaries'] if abs(b['time_s']-target)<1e-6)
        mask=(times>=target-8)&(times<=target+8);t=times[mask]
        fig,(ax,heat)=plt.subplots(2,1,figsize=(10,6),sharex=True,gridspec_kw={'height_ratios':[2,1]})
        for name in chosen:ax.plot(t,ranks[name][mask],label=name)
        ax.axvspan(target-1,target+1,color='gray',alpha=.12,label='GT +/-1s')
        ax.axvline(target,color='black',ls='--',lw=1)
        ax.set(ylim=(-.03,1.03),ylabel='Within-video score rank (not probability)',title=f'{vid} | GT {target:.3f}s | {ref["raw_label"]}')
        ax.legend(fontsize=8,ncol=3,loc='lower left')
        heat.imshow(local[mask].T,aspect='auto',origin='lower',extent=[t[0]-.25,t[-1]+.25,-.5,15.5],vmin=0,vmax=scale,cmap='viridis')
        heat.axvline(target,color='white',ls='--',lw=1);heat.set(xlabel='Video time (seconds)',ylabel='Tile index (4x4 row-major)')
        fig.tight_layout();stem=f'case_{target:.3f}'.replace('.','_');fig.savefig(out/(stem+'.svg'),metadata={'Date':None});fig.savefig(out/(stem+'.png'),dpi=140);plt.close(fig)
        data=[]
        for index in np.flatnonzero(mask):
            row=dict(time_s=float(times[index]))
            row.update({k:float(scores[k][index]) for k in chosen})
            row.update({k+'_rank':float(ranks[k][index]) for k in chosen});data.append(row)
        table(out/(stem+'.csv'),data)
        cases.append(dict(time_s=target,label=ref['raw_label'],figure=stem+'.svg',heatmap_upper_limit_p99=scale))
    dump(out/'receipt.json',dict(status='plots_generated_agent_review_pending',video_id=vid,cases=cases,
         code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),code_sha256=sha(Path(__file__)),
         signal_code_sha256=sha(HERE/'spatial_dino_search.py'),config_sha256=sha(HERE/'config_spatial_dino.json'),
         feature_receipt=er,classic_feature_receipt=cr,label_sha256=item['label_sha256'],model_calls=0,paid_calls=0,
         case_selection='Previously documented quiet-state false negatives at 79.061 and 182.016 seconds; not selected by new detector performance.',
         limitations=['Single-video post-hoc feature inspection, not a benchmark result or independent test.',
                      'Ranks are within-video relative scores, not calibrated probabilities. Heatmap shared scale is full-video p99 across tiles.',
                      'Tile locations are in the official DINO center-cropped input, not verified hands or pans.',
                      'Only this per-video feature cache is required and SHA-checked. Full feature extraction may still be running.']))
    print(json.dumps(dict(video_id=vid,cases=cases)),flush=True)


if __name__=='__main__':main()
