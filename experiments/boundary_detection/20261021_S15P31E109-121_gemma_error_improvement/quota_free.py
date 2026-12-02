"""Matched decoder control: original frozen TCN with no fixed rate or count."""
import itertools,json,pathlib
import numpy as np
from cache_scores import HERE,OLD,core,fixed
from stage import evaluate

def main():
    out=HERE/'runs/quota_free_v1';out.mkdir(parents=True,exist_ok=False)
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));z=np.load(HERE/'runs/score_preparation/scores.npz')
    grid=[dict(threshold=t,sigma=s,spacing=d,pair_fusion=0) for t,s,d in itertools.product([.05,.1,.15,.2,.3,.4,.5,.6,.7,.8,.9],[0,.5],[1,2,3])]
    core.dump(out/'protocol.json',dict(at=core.now(),grid=grid,selection='validation FP<46 max TP then min FP then stable id',source_sha256=core.sha(__file__),decoder_sha256=core.sha(HERE/'stage.py'),test_exposed=True,no_fixed_count=True))
    curves={k+i['id']:z['mean__'+i['id']] for items in split.values() for i in items for k in ['score__','pair__']};rows=[]
    for n,c in enumerate(grid):
        met,_=evaluate(split['validation'],curves,c);rows.append(dict(id=n,config=c,**met))
    core.dump(out/'validation_grid.json',rows);selected=min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    core.dump(out/'selection_freeze.json',dict(at=core.now(),selected=selected,validation_grid_sha256=core.sha(out/'validation_grid.json'),protocol_sha256=core.sha(out/'protocol.json'),test_metrics_computed=False))
    results={}
    for name,items in split.items():
        results[name]={}
        for tol in [1,3,5]:
            met,pred=evaluate(items,curves,selected['config'],tol);results[name][str(tol)]=met
            if tol==1:core.dump(out/f'{name}_predictions.json',pred)
    core.dump(out/'results.json',results);print(json.dumps(dict(selected=selected,test=results['test'])),flush=True)

if __name__=='__main__':main()
