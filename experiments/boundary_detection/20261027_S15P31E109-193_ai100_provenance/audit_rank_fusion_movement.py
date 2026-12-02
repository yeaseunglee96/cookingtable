"""Assignment-specific changes in fixed3s reference matches; no label tuning."""
import ast
from datetime import datetime,timezone
from pathlib import Path
from audit_candidate_support import HERE,VIDEOS,counts,digest,dump,read
from compare_cached_embedding import FROZEN


def main():
    out=HERE/'runs/rank-fusion1/movement-audit.json'
    assert not out.exists(),'Preserve existing audit.'
    evaluator=FROZEN/'source/05_ai50_evaluate.py'
    assert digest(evaluator)==read(HERE/'runs/hsv3-fixed-v1/protocol.json')['evaluator_sha256']
    tree=ast.parse(evaluator.read_text(encoding='utf-8'))
    function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='match_boundaries')
    namespace={};exec(compile(ast.Module(body=[function],type_ignores=[]),'<pinned-original-matcher>','exec'),namespace)
    match=namespace['match_boundaries'];rows=[];gained=lost=shared=0
    for v in VIDEOS:
        source=read(HERE/'runs/hsv3-fixed-v1'/(v+'.json'))
        fusion=read(HERE/'runs/rank-fusion1'/(v+'.json'))
        refs=source['references_s'];assert refs==fusion['references_s']
        mobile=source['methods']['mobile']['predictions_s'];new=fusion['predictions_s']
        old_pairs=match(mobile,refs,3);new_pairs=match(new,refs,3)
        assert len(old_pairs)==counts(mobile,refs,3)['tp']
        assert len(new_pairs)==counts(new,refs,3)['tp']
        old_set={p[1] for p in old_pairs};new_set={p[1] for p in new_pairs}
        gain=sorted(new_set-old_set);loss=sorted(old_set-new_set);common=sorted(new_set&old_set)
        gained+=len(gain);lost+=len(loss);shared+=len(common)
        rows.append({'video_id':v,'source_sha256':source['source_sha256'],'reference_count':len(refs),
                     'mobile_TP':len(old_pairs),'fusion_TP':len(new_pairs),
                     'newly_matched_reference_s':gain,'no_longer_matched_reference_s':loss,
                     'shared_matched_reference_s':common,'mobile_pairs':old_pairs,'fusion_pairs':new_pairs,
                     'fusion_row_sha256':digest(HERE/'runs/rank-fusion1'/(v+'.json'))})
    assert shared+gained==17 and shared+lost==18 and gained-lost==-1
    result={'created_at':datetime.now(timezone.utc).isoformat(),'code_sha256':digest(Path(__file__)),
       'evaluator_sha256':digest(evaluator),'tolerance_s':3,'rows':rows,
       'newly_matched':gained,'no_longer_matched':lost,'shared_matched':shared,'net_TP_difference':gained-lost,
       'interpretation':'Deterministic earliest-feasible maximum-cardinality assignment membership changes. Not minimum-cost matching, proof of visible-action recovery, semantic truth, causal effect or a reason to edit references.',
       'source_scope':'Same exposed3inputs/32references,52candidate cap. No threshold, weight, NMS, tolerance, reference or output-budget retuning.',
       'next':'Do not sweep fusion weights against these known references; preserve negativeprimaryresult and audit source/event granularity separately.',
       'new_model_calls':0,'new_decodes':0,'reference_or_source_edits':False}
    dump(out,result)
    print({k:result[k] for k in ['newly_matched','no_longer_matched','shared_matched','net_TP_difference','new_model_calls']})


if __name__=='__main__':main()
