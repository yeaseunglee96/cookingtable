"""Compare saved quality operating points; predictor identity is a treatment.

No inference or fitting. This producer contract is separate from the service's
legacy whole-group flag until service/OPS explicitly adopt a metric-level gate.
"""
import copy
from datetime import datetime,timezone
import hashlib
import itertools
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
OUT=HERE/'runs/metric-conditions1'
AXES=('inputsethash','truthversion','split','evaluatorversion','tolerance','unit','denominator','scope')


def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def compare(left,right):
    blocked=[]
    for key in AXES:
        a=left['invariants'].get(key);b=right['invariants'].get(key)
        if a is None or b is None:blocked.append('unknown:'+key)
        elif canonical(a)!=canonical(b):blocked.append('different:'+key)
    for side,row in [('left',left),('right',right)]:
        value=row.get('value')
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value):
            blocked.append('unknown_or_invalid_value:'+side)
    return {'metric_comparable':not blocked,'blocked_reasons':blocked,
            'right_minus_left':right['value']-left['value'] if not blocked else None,
            'interpretation':'Descriptive saved-output boundary F1 comparison only; no causal prompt/model ablation or generalization claim.',
            'provider_identity_required_for_this_score':False,
            'provider_identity_reproduction':'Separate treatment/provenance limitation; unknown stays unknown, not a failed truth/evaluator match.'}


def main():
    assert not OUT.exists(),'Preserve completed diagnostic; do not overwrite.'
    raw=(HERE/'runs/dev107-fixed-v1/result.json').read_bytes();source=json.loads(raw)
    protocol=json.loads((HERE/'runs/dev107-fixed-v1/protocol.json').read_text(encoding='utf-8'))
    refs=source['references_s'];assert len(refs)==19
    invariant={'inputsethash':sha(canonical([protocol['source_sha256']])),
       'truthversion':{'frozen_result_sha256':protocol['input_sha256']['human_saved_results'],
                       'exact_reference_subset_sha256':sha(canonical(refs))},
       'split':'already-exposed-personal-human-development107',
       'evaluatorversion':protocol['input_sha256']['frozen_evaluator'],
       'tolerance':{'value':3,'unit':'seconds'},'unit':'fraction',
       'denominator':{'truth_boundary_count':19,'aggregation':'single-source','rule':'F1=2TP/(2TP+FP+FN); prediction count is an outcome, not an equal-count prerequisite'},
       'scope':'Boundary-location agreement of supplied saved predictions against the exact19reference edges, earliest-feasible maximum-cardinality one-to-one matching. No new truth filter or weighting; not semantic event/ingredient accuracy.'}
    treatments=[]
    for row in source['runs']:
        metrics=row['metrics']['3']
        treatments.append({'method':row['method'],'value':metrics['f1'],'invariants':copy.deepcopy(invariant),
          'treatment':{'method':row['method'],'config':'Pinned historical protocol/prediction policy; different output budgets/preprocessing are reported operating points.',
                       'model':None if row['method']=='contextual_exact_label_grid' else 'historical saved predictor' if row['method'] in ('baseline','mobile') else 'none',
                       'implementationcode':'Prediction implementation differs by method; evaluator code alone is invariant.',
                       'candidate_count':row['candidate_count'],'prediction_sha256':sha(canonical(row['predictions_s']))},
          'counts':{k:metrics[k] for k in ['tp','fp','fn']},'source_result_sha256':sha(raw),
          'actual_provider_model':None,'inference_rerun_reproducibility':None,
          'score_reproducible_from_saved_predictions':True,'latency_comparable':False,'cost_comparable':False})
    pairs=[]
    for left,right in itertools.combinations(treatments,2):
        answer=compare(left,right);assert answer['metric_comparable']
        pairs.append({'left':left['method'],'right':right['method'],**answer})
    checks=[]
    base=treatments[0]
    for axis in AXES:
        changed=copy.deepcopy(base);changed['invariants'][axis]='deliberate different invariant'
        assert not compare(base,changed)['metric_comparable'];checks.append('reject_different_'+axis)
        changed['invariants'][axis]=None
        assert not compare(base,changed)['metric_comparable'];checks.append('reject_unknown_'+axis)
    for key in ['method','config','model','implementationcode']:
        changed=copy.deepcopy(base);changed['treatment'][key]='different treatment'
        assert compare(base,changed)['metric_comparable'];checks.append('allow_different_treatment_'+key)
    changed=copy.deepcopy(base);changed['actual_provider_model']=None
    assert compare(base,changed)['metric_comparable'];checks.append('unknown_provider_does_not_block_saved_quality')
    changed['value']=None
    assert not compare(base,changed)['metric_comparable'];checks.append('unknown_metric_blocks_delta')
    result={'schema_version':'robotable.metric-comparison-contract.v1','created_at':datetime.now(timezone.utc).isoformat(),
      'source_code_sha256':sha(Path(__file__).read_bytes()),'source_protocol_sha256':sha((HERE/'runs/dev107-fixed-v1/protocol.json').read_bytes()),
      'invariant_axes':list(AXES),'treatment_axes':['method','config','model','implementationcode'],
      'metric':'boundary_f1_3s','invariants':invariant,'treatments':treatments,'pairwise_comparisons':pairs,
      'positive_actual_pairs':len(pairs),'contract_checks':checks,'contract_check_count':len(checks),
      'denominator_note':'Equal denominator means common truth population, aggregation and metric normalization rule. Do not require equal TP+FP or F1 denominator numeric outcomes across methods; that would prohibit legitimate precision/F1 operating-point comparisons.',
      'latency_cost_gate':'Different/unknown clock endpoints, measured work, hardware/resource policy, billing unit/currency or coverage block those respective deltas. A valid quality comparison never enables latency/cost automatically.',
      'legacy_service_flag':'Existing comparison_eligible is retained false until service/OPS agree per-metric semantics; this result establishes saved-quality comparability, not a silent API implementation claim.',
      'new_model_calls':0,'new_fits':0,'source_artifacts_modified':False,'adopted_model':False}
    OUT.mkdir();(OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({'actual_quality_pairs':len(pairs),'contract_checks':len(checks),'metric':'boundary_f1_3s','source_refs':19,'new_model_calls':0}))


if __name__=='__main__':main()
