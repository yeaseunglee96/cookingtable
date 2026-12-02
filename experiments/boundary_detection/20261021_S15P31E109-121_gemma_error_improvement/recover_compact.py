"""Anchor-aware event deduplication: do not emit both stage edges for an anchored short event."""
import itertools,json,pathlib
import numpy as np
from scipy.ndimage import maximum_filter1d
from cache_scores import HERE,OLD,core,fixed
from lost_audit import matching
from recover_dense import candidates

OUT=HERE/'runs/recovery_compact_v4'
def decode(i,old,new,pair,c):
    stage=.75*new+.25*pair;support=maximum_filter1d(stage,size=3,mode='nearest');chosen=[]
    active=candidates(old,c['old_threshold'],c['old_mode']);active=active[(support[active]>=c['support'])|(old[active]>=c['bypass'])]
    for j in sorted(active,key=lambda j:(-float(old[j]),int(j))):
        t=float(i['times'][j])
        if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    anchors=list(chosen);active=np.arange(1,len(stage)-1);active=active[stage[active]>=c['new_threshold']];groups=np.split(active,np.flatnonzero(np.diff(active)>1)+1);newpoints=[]
    for g in groups:
        if not len(g):continue
        left,right=float(i['times'][g[0]]),float(i['times'][g[-1]])
        anchored=any(left-c['anchor_pad']<=t<=right+c['anchor_pad'] for t in anchors)
        if anchored and right-left<=c['compact_width']:continue
        if c['new_mode']=='peaks':newpoints.extend([j for j in g if stage[j]>=stage[j-1] and stage[j]>stage[j+1]])
        else:newpoints.extend([int(g[0]),int(g[-1])])
    for j in sorted(set(newpoints),key=lambda j:(-float(stage[j]),int(j))):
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
    source=HERE/'runs/recovery_dense_v2/validation_grid.json';base=[r for r in core.read(source) if r['old_hits_retained']==42]
    grid=[dict(r['config'],compact_width=w,anchor_pad=p) for r,w,p in itertools.product(base,[2,4,8,999],[0,1])]
    core.dump(OUT/'protocol.json',dict(at=core.now(),grid=grid,base_validation_sha256=core.sha(source),source_sha256=core.sha(__file__),input_receipts=receipts,
        reason='Recall-preserving v3 attained testTP31/FP72, failing strict FP decrease. Compact duplicate stage edges only when an old anchor already represents the short score episode.',
        selection='Preserve all42 old val matches, minimum FP then maximum TP then stable id; if none do not select or evaluate test.',no_fixed_count=True,test_exposed=True,test_selection=False,new_models=0,paid_calls=0))
    (OUT/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes());old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz')
    oldhits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in split['validation']};rows=[]
    for n,c in enumerate(grid):
        met,_=evaluate(split['validation'],z,old,c,oldhits=oldhits);rows.append(dict(id=n,config=c,**met))
    core.dump(OUT/'validation_grid.json',rows);feasible=[r for r in rows if r['old_hits_retained']==42]
    if not feasible:core.dump(OUT/'failure.json',dict(reason='No full validation retention candidate'));return
    sel=min(feasible,key=lambda r:(r['fp'],-r['tp'],r['id']))
    core.dump(OUT/'selection_freeze.json',dict(at=core.now(),selected=sel,feasible=len(feasible),protocol_sha256=core.sha(OUT/'protocol.json'),validation_grid_sha256=core.sha(OUT/'validation_grid.json'),test_metrics_computed=False))
    result={}
    for name,items in split.items():
        hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items};result[name]={}
        for tol in [1,3,5]:
            met,pred=evaluate(items,z,old,sel['config'],tol,hits if tol==1 else None);result[name][str(tol)]=met
            if tol==1:core.dump(OUT/f'{name}_predictions.json',pred)
    core.dump(OUT/'results.json',result);print(json.dumps(dict(selected=sel,results=result)),flush=True)

if __name__=='__main__':main()
