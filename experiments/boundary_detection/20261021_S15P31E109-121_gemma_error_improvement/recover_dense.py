"""Preserve old localization, including thresholded non-peak shoulders for dense transitions."""
import itertools,json,pathlib
import numpy as np
from scipy.ndimage import maximum_filter1d
from cache_scores import HERE,OLD,core,fixed
from lost_audit import matching
from recover import peaks

OUT=HERE/'runs/recovery_dense_v2'
def candidates(y,threshold,mode):
    active=np.arange(1,len(y)-1);active=active[y[active]>=threshold]
    p=active[(y[active]>=y[active-1])&(y[active]>y[active+1])]
    if mode=='peaks':return p
    if mode=='all':return active
    groups=np.split(active,np.flatnonzero(np.diff(active)>1)+1);e=np.unique([j for g in groups if len(g) for j in [g[0],g[-1]]]).astype(int)
    return np.union1d(p,e) if mode=='peaks_edges' else e

def decode(i,old,new,pair,c):
    stage=.75*new+.25*pair;support=maximum_filter1d(stage,size=3,mode='nearest')
    op=candidates(old,c['old_threshold'],c['old_mode']);op=op[(support[op]>=c['support'])|(old[op]>=c['bypass'])]
    chosen=[]
    for y,active in [(old,op),(stage,candidates(stage,c['new_threshold'],c['new_mode']))]:
        for j in sorted(active,key=lambda j:(-float(y[j]),int(j))):
            t=float(i['times'][j])
            if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    return np.sort(chosen)

def evaluate(items,z,old,c,tol=1,oldhits=None):
    total=np.zeros(3,dtype=int);retained=0;preds=[]
    for i in items:
        vid=i['id'];pred=decode(i,old['mean__'+vid],z['score__'+vid],z['pair__'+vid],c);m=core.counts(pred,i['bounds'],tol);total+=m
        if oldhits is not None:retained+=len({k for j,k in matching(pred,i['bounds'])}&oldhits[vid])
        preds.append(dict(video_id=vid,times=pred.tolist(),**core.metric(*m)))
    return dict(**core.metric(*map(int,total)),old_hits_retained=retained),preds

def main():
    OUT.mkdir(parents=True,exist_ok=False);_,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'))
    old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz')
    grid=[dict(old_threshold=o,new_threshold=n,support=g,bypass=b,spacing=d,old_mode=m,new_mode=k) for o,n,g,b,d,m,k in itertools.product(
        [.05,.1,.2,.4,.6,.8,.9,.95],[.2,.4,.6,.8,1.01],[0,.1,.2],[.9,1.01],[1,2],['peaks','all','episode_edges','peaks_edges'],['peaks','episode_edges'])]
    oldhits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in split['validation']}
    core.dump(OUT/'protocol.json',dict(at=core.now(),grid=grid,source_sha256=core.sha(__file__),input_receipts=receipts,
        reason='Peak-only recovery could not reach old validation TP42 at FP<46. Dense transitions require non-peak shoulders and episode candidates; candidate family changed, no test-based setting selection.',
        selection='val TP>=42 FP<46: maximize retained old val hits then TP then min FP then stable id; fallback FP<46 max TP then retained then min FP',
        old_scores_sha256=core.sha(HERE/'runs/score_preparation/scores.npz'),new_scores_sha256=core.sha(HERE/'runs/stage_decode_v2/stage_scores.npz'),test_development_exposed=True,test_selection=False,no_fixed_count=True,paid_calls=0))
    (OUT/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes());rows=[]
    for n,c in enumerate(grid):
        met,_=evaluate(split['validation'],z,old,c,oldhits=oldhits);rows.append(dict(id=n,config=c,**met))
    core.dump(OUT/'validation_grid.json',rows);feasible=[r for r in rows if r['fp']<46 and r['tp']>=42]
    selected=min(feasible,key=lambda r:(-r['old_hits_retained'],-r['tp'],r['fp'],r['id'])) if feasible else min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],-r['old_hits_retained'],r['fp'],r['id']))
    core.dump(OUT/'selection_freeze.json',dict(at=core.now(),selected=selected,feasible=len(feasible),protocol_sha256=core.sha(OUT/'protocol.json'),validation_grid_sha256=core.sha(OUT/'validation_grid.json'),test_metrics_computed=False))
    result={}
    for name,items in split.items():
        hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items};result[name]={}
        for tol in [1,3,5]:
            met,pred=evaluate(items,z,old,selected['config'],tol,hits if tol==1 else None);result[name][str(tol)]=met
            if tol==1:core.dump(OUT/f'{name}_predictions.json',pred)
    core.dump(OUT/'results.json',result);print(json.dumps(dict(selected=selected,feasible=len(feasible),results=result)),flush=True)

if __name__=='__main__':main()
