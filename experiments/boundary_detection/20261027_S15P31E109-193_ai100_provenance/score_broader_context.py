"""Read-only completed contextual draft scoring against the same frozen dev truth."""
import argparse
import ast
import csv
import io
import time
from datetime import datetime, timezone
from pathlib import Path
from evaluate_broader_controls import HERE, FROZEN, REPO, read, write, sha
from audit_candidate_support import counts


def main(root):
    root=Path(root).resolve()
    assert root.parent==(HERE/'runs').resolve()
    assert root.name.startswith('broader-context')
    protocol=read(HERE/'runs/broader-dev14-controls1/protocol.json')
    draft=read(root/'contextual-label-draft.json');audit=read(root/'audit-final.json')
    assert draft['status']=='complete' and audit['status']=='PASS'
    assert audit['draft_sha256']==sha(root/'contextual-label-draft.json')
    item=next(x for x in protocol['inventory'] if x['video_sha256']==draft['source']['video_sha256'])
    evaluator=FROZEN/'source/05_ai50_evaluate.py'
    assert sha(evaluator)==protocol['evaluator_sha256']
    source=read(FROZEN/'results.json');assert sha(FROZEN/'results.json')==protocol['source_results_sha256']
    write(root/'boundary-score-policy.json',{
        'created_at':datetime.now(timezone.utc).isoformat(),'code_sha256':sha(Path(__file__)),
        'selection':'Completed predeclared source; exact adjacent-label string changes, no semantic synonym grouping or threshold fitting.',
        'primary_tolerance_s':3,'secondary_tolerances_s':[1,5],
        'evaluator_sha256':sha(evaluator),'draft_sha256':sha(root/'contextual-label-draft.json'),
        'short_policy':'Frozen eligible reference endpoints adjacent to original <=3s segments; earliest feasible maximum-cardinality matching.',
        'scope':'AI drafts vs exposed personal-human boundary references; not semantic truth or independent final accuracy.',
        'new_model_calls':0,'new_decodes':0})
    start=time.perf_counter();tree=ast.parse(evaluator.read_text('utf-8-sig'));ns={}
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('match_boundaries','counts_metric')],type_ignores=[]),'frozen_evaluator','exec'),ns)
    refs=next(r['references_s'] for r in source['mobile']['per_clip'] if r['id']==item['id'])
    annotation=REPO/item['annotation_relative_path'];assert sha(annotation)==item['annotation_sha256']
    segments=list(csv.DictReader(io.StringIO(annotation.read_text('utf-8-sig'))))
    edges={float(r[k]) for r in segments if float(r['end_s'])-float(r['start_s'])<=3 for k in ('start_s','end_s')}
    short=[r for r in refs if any(abs(r-e)<1e-7 for e in edges)]
    predictions={m:next(r['predictions_s'] for r in source[m]['per_clip'] if r['id']==item['id']) for m in ('baseline','mobile')}
    predictions['contextual']=[s['start_s'] for s in draft['segments'][1:]]
    result={}
    for method,pred in predictions.items():
        scores={}
        for t in (1,3,5):
            c=counts(pred,refs,t);pairs=ns['match_boundaries'](pred,refs,t);assert c['tp']==len(pairs)
            matched_p={p for p,_ in pairs};matched_r={r for _,r in pairs}
            scores[str(t)]={**ns['counts_metric'](**c),'false_positive_s':[p for p in pred if p not in matched_p],
                            'missed_reference_s':[r for r in refs if r not in matched_r],
                            'short_missed_s':[r for r in short if r not in matched_r],
                            'short_omission_rate':sum(r not in matched_r for r in short)/len(short) if short else None}
        result[method]={'predictions_s':pred,'metrics':scores}
    write(root/'boundary-results.json',{'created_at':datetime.now(timezone.utc).isoformat(),'video_id':item['id'],
        'source_sha256':item['video_sha256'],'reference_count':len(refs),'short_reference_count':len(short),
        'policy_sha256':sha(root/'boundary-score-policy.json'),'methods':result,'wall_s':time.perf_counter()-start,
        'timing_scope':'Completed draft/annotation cached scoring only; no AGY/decode E2E cost comparison.',
        'usage':None,'provider_reproducibility':None,'new_model_calls':0,'independent_matching_checks':9,
        'limitation':'Unequal prediction counts are explicit, provider billing/model identity unknown; exposed source only, no new human verification or semantic quality conclusion.'})
    print({m:r['metrics']['3'] for m,r in result.items()})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('root');main(parser.parse_args().root)
