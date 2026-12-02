"""Quota-free old-anchor recovery with stage support and independent new proposals."""
import itertools,json,pathlib
import numpy as np
from scipy.ndimage import maximum_filter1d
from cache_scores import HERE,OLD,core,fixed
from lost_audit import matching

OUT=HERE/'runs/recovery_v1'
def peaks(y):
    j=np.arange(1,len(y)-1);return j[(y[j]>=y[j-1])&(y[j]>y[j+1])]

def decode(i,old,new,pair,c):
    stage=.75*new+.25*pair;support=maximum_filter1d(stage,size=3,mode='nearest')
    op=peaks(old);op=op[(old[op]>=c['old_threshold'])&((support[op]>=c['support'])|(old[op]>=c['bypass']))]
    chosen=[]
    # Old peaks are localization anchors: a nearby stage peak cannot overwrite them.
    for j in sorted(op,key=lambda j:(-float(old[j]),int(j))):
        t=float(i['times'][j])
        if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    npk=peaks(stage);npk=npk[stage[npk]>=c['new_threshold']]
    for j in sorted(npk,key=lambda j:(-float(stage[j]),int(j))):
        t=float(i['times'][j])
        if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    return np.sort(chosen)

def evaluate(items,z,old,c,tol=1,oldhits=None):
    total=np.zeros(3,dtype=int);retained=0;preds=[]
    for i in items:
        vid=i['id'];pred=decode(i,old['mean__'+vid],z['score__'+vid],z['pair__'+vid],c);pairs=matching(pred,i['bounds']) if tol==1 else None
        m=core.counts(pred,i['bounds'],tol);total+=m
        if oldhits is not None:retained+=len({k for j,k in pairs}&oldhits[vid])
        preds.append(dict(video_id=vid,times=pred.tolist(),**core.metric(*m)))
    return dict(**core.metric(*map(int,total)),old_hits_retained=retained),preds

def main():
    OUT.mkdir(parents=True,exist_ok=False);_,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'))
    old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz')
    grid=[dict(old_threshold=o,new_threshold=n,support=g,bypass=b,spacing=d) for o,n,g,b,d in itertools.product(
        [.025,.05,.1,.2,.3,.4,.5,.6,.7,.8,.9,.95],[.2,.3,.4,.5,.6,.7,.8,.9,1.01],[0,.05,.1,.2,.3],[.8,.9,1.01],[1,2])]
    oldhits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in split['validation']}
    totalhits=sum(len(s) for s in oldhits.values());assert totalhits==42
    protocol=dict(at=core.now(),grid=grid,source_sha256=core.sha(__file__),old_scores_sha256=core.sha(HERE/'runs/score_preparation/scores.npz'),new_scores_sha256=core.sha(HERE/'runs/stage_decode_v2/stage_scores.npz'),
        input_receipts=receipts,selection='Require val FP<46 and TP>=42. First preserve all42 old val matched boundaries if feasible; otherwise max old-retained then TP then min FP then stable id. If no such config, FP<46 max TP then max retained then min FP.',
        test_exposed=True,test_selection=False,no_fixed_count=True,training=False,new_models=0,paid_calls=0,
        mechanism='Old local peaks preserved as anchors with stage-support or high-score bypass; add independent stage peaks; no episode-interior deletion; spacing only1or2.')
    core.dump(OUT/'protocol.json',protocol);(OUT/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes());rows=[]
    for n,c in enumerate(grid):
        met,_=evaluate(split['validation'],z,old,c,oldhits=oldhits);rows.append(dict(id=n,config=c,**met))
    core.dump(OUT/'validation_grid.json',rows);feasible=[r for r in rows if r['fp']<46 and r['tp']>=42];complete=[r for r in feasible if r['old_hits_retained']==42]
    if complete:selected=min(complete,key=lambda r:(-r['tp'],r['fp'],r['id']));tier='all_old_validation_hits_preserved'
    elif feasible:selected=min(feasible,key=lambda r:(-r['old_hits_retained'],-r['tp'],r['fp'],r['id']));tier='max_old_validation_retention'
    else:selected=min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],-r['old_hits_retained'],r['fp'],r['id']));tier='no_recall_feasible_config'
    core.dump(OUT/'selection_freeze.json',dict(at=core.now(),selected=selected,tier=tier,protocol_sha256=core.sha(OUT/'protocol.json'),validation_grid_sha256=core.sha(OUT/'validation_grid.json'),test_metrics_computed=False))
    results={}
    for name,items in split.items():
        results[name]={}
        hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items}
        for tol in [1,3,5]:
            met,pred=evaluate(items,z,old,selected['config'],tol,oldhits=hits if tol==1 else None);results[name][str(tol)]=met
            if tol==1:core.dump(OUT/f'{name}_predictions.json',pred)
    core.dump(OUT/'results.json',results);print(json.dumps(dict(selected=selected,tier=tier,results=results)),flush=True)

if __name__=='__main__':main()
