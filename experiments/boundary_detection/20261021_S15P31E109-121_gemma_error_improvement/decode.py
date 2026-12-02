"""Validation-only finite decoder search; test evaluated only after selection freeze."""
import itertools,json,pathlib
import numpy as np
from scipy.ndimage import gaussian_filter1d
from cache_scores import HERE,OLD,core,fixed

def decode(item,score,cfg):
    y=gaussian_filter1d(score,cfg['sigma']) if cfg['sigma'] else score
    active=np.flatnonzero((y>=cfg['floor']) & (item['times']>0) & (item['times']<item['duration_s']))
    if cfg['mode']=='peaks':
        active=active[(active>0)&(active<len(y)-1)]
        active=active[(y[active]>=y[active-1])&(y[active]>y[active+1])]
    elif cfg['mode'].startswith('episode'):
        groups=np.split(active,np.flatnonzero(np.diff(active)>1)+1)
        selected=[]
        for g in groups:
            if not len(g):continue
            if cfg['mode']=='episode_peak':selected.append(g[np.argmax(y[g])])
            else:selected.extend([g[0],g[-1]])
        active=np.unique(selected).astype(int)
    chosen=[]
    for j in sorted(active,key=lambda j:(-float(y[j]),int(j))):
        t=float(item['times'][j])+cfg['shift']
        if 0<t<item['duration_s'] and all(abs(t-v)>=cfg['spacing']-1e-9 for v in chosen):chosen.append(t)
    return np.sort(chosen)

def evaluate(items,z,cfg,tol=1,baseline=False):
    total=np.zeros(3,dtype=int);rows=[]
    for i in items:
        score=z['mean__'+i['id']]
        pred=core.candidates(i['times'],score,i['duration_s'],4) if baseline else decode(i,score,cfg)
        m=core.counts(pred,i['bounds'],tol);total+=m
        rows.append(dict(video_id=i['id'],times=pred.tolist(),**core.metric(*m)))
    return core.metric(*map(int,total)),rows

def main():
    out=HERE/'runs/decode_v1';out.mkdir(parents=True,exist_ok=False)
    cfg=core.read(OLD/'config.yaml');training,split,receipts,audit=fixed.inputs(cfg)
    z=np.load(HERE/'runs/score_preparation/scores.npz')
    grid=[dict(mode=m,floor=f,sigma=s,spacing=d,shift=h) for m,f,s,d,h in itertools.product(
        ['peaks','all','episode_peak','episode_edges'],[.01,.025,.05,.075,.1,.15,.2,.3,.4,.5,.6,.7,.8,.9],
        [0,.5,1],[1,2,3,4],[-2,-1,0,1,2])]
    protocol=dict(at=core.now(),status='frozen_before_search_and_improved_test',grid=grid,
        rule='validation recall-first with FP strictly below baseline46, maximize TP then minimize FP then stable grid id; secondary TP>=42 minimize FP then maximize TP',
        exposed_test=True,test_selection=False,source_sha256=core.sha(__file__),scores_sha256=core.sha(HERE/'runs/score_preparation/scores.npz'))
    core.dump(out/'protocol.json',protocol);(out/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    baseline,_=evaluate(split['validation'],z,None,baseline=True);assert (baseline['tp'],baseline['fp'])==(42,46)
    rows=[]
    for n,c in enumerate(grid):
        met,_=evaluate(split['validation'],z,c);rows.append(dict(id=n,config=c,**met))
    core.dump(out/'validation_grid.json',rows)
    eligible=[r for r in rows if r['fp']<baseline['fp']]
    primary=min(eligible,key=lambda r:(-r['tp'],r['fp'],r['id']))
    secondary=min([r for r in rows if r['tp']>=baseline['tp']],key=lambda r:(r['fp'],-r['tp'],r['id']))
    core.dump(out/'selection_freeze.json',dict(at=core.now(),primary=primary,secondary=secondary,validation_baseline=baseline,
        protocol_sha256=core.sha(out/'protocol.json'),validation_grid_sha256=core.sha(out/'validation_grid.json'),test_metrics_computed=False))
    results={}
    for name,c in [('baseline',None),('primary',primary['config']),('secondary',secondary['config'])]:
        results[name]={}
        for splitname in ['train','validation','test']:
            results[name][splitname]={}
            for tol in [1,3,5]:
                met,pred=evaluate(split[splitname],z,c,tol,baseline=name=='baseline')
                results[name][splitname][str(tol)]=met
                if tol==1:core.dump(out/f'{name}_{splitname}_predictions.json',pred)
    core.dump(out/'results.json',results)
    print(json.dumps(dict(selection=primary,secondary=secondary,test={n:r['test']['1'] for n,r in results.items()})),flush=True)

if __name__=='__main__':main()
