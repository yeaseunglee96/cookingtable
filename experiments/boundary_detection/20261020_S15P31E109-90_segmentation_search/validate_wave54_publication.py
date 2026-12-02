"""Publish W54 only after numeric evidence,actual frame notes and immutable logs."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump
from compare_runs import read_run


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    run='20261020_wave54_score_cases32';root=HERE/'runs'/run;target=root/'publication_validation.json';assert not target.exists()
    protocol=read(root/'protocol.json');cfg=protocol['config'];validation=read(root/'validation.json')
    assert validation['status']=='passed' and (validation['configurations'],validation['conditions'],validation['outer_query_evaluations'],validation['case_score_arrays'])==(1394,44608,178432,1024)
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert sha(HERE/'score_case_search.py')==protocol['execution_source_sha256'] and sha(HERE/protocol['config_file'])==protocol['config_sha256']
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    items=protocol['inputs'];assert (len(items),len({r['source_group'] for r in items}),sum(len(r['segments']) for r in items),sum(len(r['boundaries']) for r in items))==(32,22,451,419)
    assert all(sha(ROOT/r['label'])==r['label_sha256'] and sha(ROOT/r['video'])==r['video_sha256'] for r in items)
    assert all(cfg[k] is False for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    prep=HERE/'diagnostics'/cfg['preparation']/'receipt.json';adapter=HERE/'diagnostics/20261020_score_case_adapter_v1/receipt.json'
    assert read(prep)['status']=='passed_preparation_only' and sha(prep)==protocol['preflight_sha256']
    assert read(adapter)['status']=='passed' and read(adapter)['control_arrays_exact']==64 and sha(adapter)==protocol['adapter_sha256']
    for proof in [read(prep),read(adapter)]:assert all(sha(HERE/n)==h for n,h in proof['source_hashes'].items())
    source=HERE/'runs'/cfg['source_run'];assert read(source/'publication_validation.json')['status']=='passed'
    case_inputs=protocol['content_features']['case_inputs'];assert sha(source/'publication_validation.json')==case_inputs['source_publication_sha256'] and sha(source/'reciprocal_score_curves.jsonl.gz')==case_inputs['source_curves_sha256']
    producer_path=HERE/'pipeline_receipts'/(run+'_search.json');producer=read(producer_path)
    numeric_path=HERE/'pipeline_receipts'/(run+'_checks.json');numeric=read(numeric_path)
    post_path=HERE/'pipeline_receipts'/(run+'_post.json');post=read(post_path)
    assert producer['status']=='producer_complete_independent_checks_and_original_review_pending'
    assert numeric['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending' and numeric['producer_receipt_sha256']==sha(producer_path)
    assert post['status']=='automatic_postprocess_complete_agent_frame_review_pending' and post['checked_pipeline_sha256']==sha(numeric_path)
    for state,steps in [(producer,producer['steps']),(numeric,numeric['completed_steps']),(post,post['completed_steps'])]:
        assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
        for step in steps:
            assert step['exit_code']==0
            for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert len(producer['steps'])==3 and len(numeric['completed_steps'])==4 and len(post['completed_steps'])==post['planned_steps']==21
    curves=read(root/'score_case_curve_validation.json');assert curves['status']=='passed'
    assert (curves['curves_checked'],curves['heldout_curves_fully_recomputed'],curves['heldout_candidate_rows_recomputed'],curves['training_candidate_rows_sampled'])==(1024,256,54456,2304)
    assert curves['maximum_numeric_error']<=2e-11
    predictions=read(root/'score_case_prediction_validation.json');assert predictions['status']=='passed'
    assert (predictions['predictions_checked'],predictions['selected_boundary_rows_checked'],predictions['family_boundary_rows_checked'])==(44608,640,576)
    assert predictions['control_arrays_exact']==predictions['control_metric_rows_exact']==64 and predictions['maximum_utility_gap']<=1e-9
    ranks=read(root/'selection_consistency_validation.json');assert ranks['status']=='passed'
    assert (ranks['training_ranking_rows_checked'],ranks['selected_choices_checked'],ranks['selected_summary_rows_checked'])==(11152,80,20)
    for proof in [curves,predictions,ranks]:assert all(sha(root/n)==h for n,h in proof['input_hashes'].items())
    assert all(sha(HERE/n)==h for n,h in curves['source_hashes'].items())
    fixed=read(root/'fixed_tolerance_validation.json');assert fixed['status']=='passed'
    assert (fixed['per_video_rows_checked'],fixed['original1s_rows_exact'],fixed['summary_rows'],fixed['selection_repeated'])==(1408,704,44,False)
    assert all(sha(root/n)==h for n,h in fixed['output_hashes'].items())
    for short,count in [('',64),('family_conditions',576),('c',64),('b',64)]:
        proof=read(root/short/'independent_interval_validation.json');assert proof['status']=='passed' and proof['rows_checked']==count
        assert proof['prediction_sha256']==sha(root/short/'predictions.jsonl.gz') and proof['score_sha256']==sha(root/short/'crossfit_per_video_scores.csv')
    for short in ['', 'c','b']:
        assert read(root/short/'independent_validation.json')['status']=='passed'
        dom=read(root/short/'viewer_dom_validation.json');assert dom['status']=='passed' and (dom['videos'],dom['windows'])==(32,96)
    strata=read(root/'strata/receipt.json');assert strata['status']=='passed'
    assert (strata['selected_metric_rows_checked'],strata['density_rows'],strata['frequency_per_video_rows'],strata['frequency_summary_rows'])==(704,66,2112,66)
    assert all(sha(HERE/n)==h for n,h in strata['source_hashes'].items()) and all(sha(root/'strata'/n)==h for n,h in strata['outputs'].items())
    report=read(root/'family_conditions/report_consistency_validation.json');assert report['status']=='passed' and report['summary_rows']==18
    assert report['report_sha256']==sha(root/'family_conditions/report.md')
    review=read(root/'standard_frame_review_validation.json');assert review['status']=='passed' and review['sheets']==24
    assert review['direct_observations_sha256']==sha(root/'direct_frame_observations.json') and review['inventory_sha256']==sha(root/'review_reuse_candidate_inventory.json')
    observations=read(root/'direct_frame_observations.json');direct={r['image']:r for r in observations};assert len(direct)==len(observations)==17
    sheets=new=reused=0
    for proof in review['markers']:
        path=root/proof['marker'];assert sha(path)==proof['sha256'];marker=read(path);base=path.parent
        assert marker['status']=='agent_sampled_frame_review_complete' and marker['cases']==4 and not marker['human_review'] and not marker['full_video_playback']
        case_name='cases.json' if base.name=='false_positive_review' else 'visual_cases.json';doc='review.md' if base.name=='false_positive_review' else 'visual_review.md'
        assert sha(base/case_name)==marker['case_source_sha256'] and sha(base/doc)==marker['review_sha256']
        reuse={r['image']:r for r in marker['verified_identical_reused_cases']}
        for case in read(base/case_name):
            image=base/case['image'];digest=sha(image);assert digest==case['image_sha256']==marker['image_hashes'][case['image']]
            key=image.relative_to(root).as_posix()
            if key in direct:assert direct[key]['image_sha256']==digest;new+=1
            else:
                record=reuse[case['image']]
                for field in ['source_image','source_marker','source_review','source_publication']:assert sha(HERE/record[field])==record[field+'_sha256']
                assert read(HERE/record['source_publication'])['status']=='passed';reused+=1
            sheets+=1
    assert (sheets,new,reused)==(24,17,7)
    plot=read(root/'plot_review_complete.json');assert plot['status']=='passed' and plot['agent_visual_inspection']
    for short,files in plot['plots'].items():
        base=root/short if short!='main' else root
        for name,h in files.items():assert sha(base/name)==h
    failure=read(root/'frame_finalize_failure.json');assert failure['status']=='failed_before_any_review_document_or_marker_write' and not failure['detector_restarted']
    finish=read(HERE/'pipeline_receipts/20261020_w54_frame_finish.json');assert finish['status']=='passed' and finish['exit_code']==0 and finish['source_sha256']==sha(HERE/'finalize_score_case_review.py')
    for field in ['stdout','stderr']:assert sha(HERE/finish[field])==finish[field+'_sha256']
    _,old_items,old_rows,old_pred=read_run(HERE/'runs'/cfg['frozen_policy_run']);_,current_items,current_rows,current_pred=read_run(root);assert old_items==current_items
    lookup={(r['objective'],r['video_id']):r for r in old_rows};identity={}
    for objective in cfg['base_objectives']:
        identity[objective]=sum(np.array_equal(current_pred[r['config_id'],r['video_id']],old_pred[lookup[objective,r['video_id']]['config_id'],r['video_id']]) for r in current_rows if r['objective']==objective)
    assert identity['boundary_f1']==32
    dump(root/'main_endpoint_identity.json',dict(status='passed',arrays_compared_per_objective=32,arrays_exact=identity,scope='Main F1 exactly reproduces32old outputs;IoU policy may differ. Frozen controls separately exact64.'))
    artifacts={p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file() and p.suffix.lower() not in ['.png','.npz','.mp4']}
    proof=dict(status='passed',completed_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),validator_sha256=sha(Path(__file__)),artifact_hashes=artifacts,producer_receipt_sha256=sha(producer_path),numeric_receipt_sha256=sha(numeric_path),post_receipt_sha256=sha(post_path),review_sheets=24,direct_case_inspections=17,exact_published_image_reuses=7,old_main_F1_arrays_exact=32,
        scope='Complete W54 saved-output,numerical,descriptive-strata and sampled-agent-frame evidence. Primary F1 unchanged52.37%,85%unmet. Development-exposed cohort;training-label feature reuse caveat;not independent confirmation or human GT review.',paid_calls=0,new_encoder_inference=0,new_trainable_heads=0)
    dump(target,proof);print(json.dumps(dict(status='passed',artifacts=len(artifacts),review_sheets=24,direct=17,reused=7,main_endpoint_identity=identity)),flush=True)


if __name__=='__main__':main()
