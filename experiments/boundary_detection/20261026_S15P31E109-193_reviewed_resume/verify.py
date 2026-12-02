"""Independent Hungarian cardinality checks and source-group leakage audit."""
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment

H=Path(__file__).resolve().parent
def read(p): return json.loads(p.read_text('utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
checked=[]
def check(name,result):
    for tolerance in (1,3,5):
        total=np.zeros(3,dtype=int)
        for row in result['per_clip']:
            a=np.asarray(row['predictions_s']); b=np.asarray(row['references_s'])
            if len(a) and len(b):
                admissible=np.abs(a[:,None]-b[None,:])<=tolerance
                r,c=linear_sum_assignment(np.where(admissible,0,1000000))
                tp=int(admissible[r,c].sum())
            else: tp=0
            nums=[tp,len(a)-tp,len(b)-tp]
            assert nums==[row['metrics'][str(tolerance)][k] for k in ('tp','fp','fn')]
            total+=nums
        assert total.tolist()==[result['micro'][str(tolerance)][k] for k in ('tp','fp','fn')]
    checked.append(name)

base=read(H/'runs/diagnostic_v3/baseline_replay.json')
for name,m in base.items(): check('frozen_'+name,m)
cv=read(H/'runs/calibration_v2/group_cv.json'); check('calibration_LOGO',cv)
for fold in cv['folds']:
    assert not set(fold['fit_ids'])&set(fold['held_ids'])
inputs=read(H/'runs/trained_v1/input_checks.json'); group={i['id']:i['group'] for i in inputs}
trained=read(H/'runs/trained_v1/trained_comparison.json')
fold_checks=[]
for sigma,res in trained.items():
    check('trained_sigma'+sigma,res)
    assert len({r['id'] for r in res['per_clip']})==16
    for p in sorted((H/'runs/trained_v1'/('sigma'+sigma)).glob('fold*/receipt.json')):
        x=read(p); fit=set(x['fit_ids']); held=set(x['held_ids'])
        assert fit.isdisjoint(held) and len(fit|held)==16
        assert {group[i] for i in fit}.isdisjoint({group[i] for i in held})
        assert sha(p.parent/'checkpoint.pt')==x['checkpoint_sha256']
        assert sha(p.parent/'scores.npz')==x['scores_sha256']
        assert x['normalization_fit_only'] and x['steps']==300
        fold_checks.append(str(p.relative_to(H)))

v={'status':'PASS','independent_matching':'scipy Hungarian with invalid-pair penalty; maximum admissible cardinality','checked':checked,
   'tolerances_s':[1,3,5],'trained_fold_hash_and_group_checks':fold_checks,
   'reference_count_each':286,'source_hash':sha(Path(__file__)),'scope':'saved prediction metrics, clip/group split and checkpoint/scores identity; no checkpoint recovery or fresh decode validation'}
(H/'verification.json').write_text(json.dumps(v,indent=2),encoding='utf-8')
print(json.dumps(v,indent=2))
