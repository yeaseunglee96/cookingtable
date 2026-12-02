"""Validation-only recall preservation constraint, then minimum false positives."""
import json,pathlib
import numpy as np
from cache_scores import HERE,OLD,core,fixed
from recover_dense import evaluate
from lost_audit import matching

OUT=HERE/'runs/recovery_preserve_v3'
def main():
    OUT.mkdir(parents=True,exist_ok=False);_,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'))
    source=HERE/'runs/recovery_dense_v2';rows=core.read(source/'validation_grid.json')
    protocol=dict(at=core.now(),source_sha256=core.sha(__file__),decoder_sha256=core.sha(HERE/'recover_dense.py'),validation_grid_sha256=core.sha(source/'validation_grid.json'),
        selection='Require all42 old validation matched boundaries retained. Among these minimum FP then maximum TP then stable id. No validation FP upper constraint.',
        reason='v2 could not preserve all42 old validation hits at FP<46. Recall-preservation is the primary user requirement; false positives minimized under that hard constraint.',
        input_receipts=receipts,no_fixed_count=True,test_exposed=True,test_selection=False,new_models=0,paid_calls=0)
    core.dump(OUT/'protocol.json',protocol);(OUT/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    feasible=[r for r in rows if r['old_hits_retained']==42];assert feasible
    selected=min(feasible,key=lambda r:(r['fp'],-r['tp'],r['id']))
    core.dump(OUT/'selection_freeze.json',dict(at=core.now(),selected=selected,feasible=len(feasible),protocol_sha256=core.sha(OUT/'protocol.json'),test_metrics_computed=False))
    old=np.load(HERE/'runs/score_preparation/scores.npz');z=np.load(HERE/'runs/stage_decode_v2/stage_scores.npz');result={}
    for name,items in split.items():
        hits={i['id']:{k for j,k in matching(core.candidates(i['times'],old['mean__'+i['id']],i['duration_s'],4),i['bounds'])} for i in items};result[name]={}
        for tol in [1,3,5]:
            met,pred=evaluate(items,z,old,selected['config'],tol,hits if tol==1 else None);result[name][str(tol)]=met
            if tol==1:core.dump(OUT/f'{name}_predictions.json',pred)
    core.dump(OUT/'results.json',result);print(json.dumps(dict(selected=selected,results=result)),flush=True)

if __name__=='__main__':main()
