"""Independent validation for paper-inspired and rescue predictions."""
import json
import hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
H=Path(__file__).resolve().parent
def read(p): return json.loads(p.read_text('utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
original=read(H/'runs/diagnostic_v3/baseline_replay.json')['mobile']
base={i['id']:set(i['predictions_s']) for i in original['per_clip']}
sources=[H/'runs/paper_rtp_v1/results.json',H/'runs/paper_rescue_v1/results.json']
results=read(sources[0]);results['mobile_rescue']=read(sources[1])
inputs={i['id']:i['group'] for i in read(H/'runs/paper_rtp_v1/input_checks.json')}
for name,result in results.items():
    assert len(result['per_clip'])==16
    for tolerance in (1,3,5):
        nums=np.zeros(3,dtype=int)
        for row in result['per_clip']:
            a=np.asarray(row['predictions_s']);b=np.asarray(row['references_s'])
            assert len(b)==len(next(x for x in original['per_clip'] if x['id']==row['id'])['references_s'])
            if len(a) and len(b):
                ok=np.abs(a[:,None]-b[None,:])<=tolerance;r,c=linear_sum_assignment(np.where(ok,0,1000000)); tp=int(ok[r,c].sum())
            else: tp=0
            n=[tp,len(a)-tp,len(b)-tp];nums+=n
            assert n==[row['metrics'][str(tolerance)][k] for k in ('tp','fp','fn')]
            if name=='mobile_rescue': assert base[row['id']].issubset(set(a))
        assert nums.tolist()==[result['micro'][str(tolerance)][k] for k in ('tp','fp','fn')]
        assert int(nums[0]+nums[2])==286
    for f in result['folds']:
        fit=set(f['fit_ids']);held=set(f['held_ids'])
        assert not fit&held
        assert {inputs[i] for i in fit}.isdisjoint({inputs[i] for i in held})
        if name=='mobile_rescue':
            a=f['selected_fit_metric'];b=f['baseline_fit_metric']
            assert a['precision']>=b['precision'] and a['recall']>=b['recall']
v={'status':'PASS','source_sha256':sha(Path(__file__)),'matching':'independent scipy Hungarian cardinality for3methods x3tolerances x16clips',
   'source_artifacts':{str(p.relative_to(H)):sha(p) for p in sources},'reference_denominator':286,
   'checks':['all prediction counts and group splits','mobile rescue preserves every original baseline prediction','fit-only rescue selection does not decrease fit P/R'],
   'scope':'saved predictions and split/selection consistency; does not prove independent generalization or fresh video decode'}
(H/'verification_paper.json').write_text(json.dumps(v,indent=2),encoding='utf-8');print(json.dumps(v,indent=2))
