"""Bind completed W53 numerical,posthoc-transfer and32sheet original-review evidence."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump
from compare_runs import read_run


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    run='20261020_wave53_reciprocal_profiles32';folder=HERE/'runs'/run;target=folder/'publication_validation.json';assert not target.exists()
    protocol=read(folder/'protocol.json');cfg=protocol['config'];validation=read(folder/'validation.json')
    assert validation['status']=='passed' and validation['conditions']==87616 and validation['configurations']==2738
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert sha(HERE/'reciprocal_profile_search.py')==protocol['execution_source_sha256'] and sha(HERE/protocol['config_file'])==protocol['config_sha256']
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    items=protocol['inputs'];assert len(items)==32 and len({r['source_group'] for r in items})==22
    assert sum(len(r['segments']) for r in items)==451 and sum(len(r['boundaries']) for r in items)==419
    assert all(sha(ROOT/r['label'])==r['label_sha256'] and sha(ROOT/r['video'])==r['video_sha256'] for r in items)
    assert all(cfg[k] is False for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    pilot_path=HERE/'diagnostics'/cfg['reciprocal_pilot']/'receipt.json';pilot=read(pilot_path)
    adapter_path=HERE/'diagnostics/20261020_reciprocal_adapter_v1/receipt.json';adapter=read(adapter_path)
    assert pilot['status']=='passed' and adapter['status']=='passed'
    assert sha(pilot_path)==protocol['preflight_sha256'] and sha(adapter_path)==protocol['adapter_validation_sha256']
    assert adapter['adapter_inputs']==protocol['content_features'] and adapter['frozen_control_arrays_exact']==64
    assert all(sha(HERE/n)==h for n,h in pilot['source_hashes'].items())
    assert all(sha(HERE/n)==h for n,h in adapter['source_hashes'].items())
    for kind in ['records','legacy_records']:
        assert all(sha(ROOT/r['source'])==r['sha256'] for r in protocol['content_features']['source_features'][kind].values())
    producer_path=HERE/'pipeline_receipts'/(run+'_search.json');producer=read(producer_path)
    assert producer['status']=='producer_complete_independent_checks_and_original_review_pending' and producer['exit_code']==0
    assert all(sha(HERE/n)==h for n,h in producer['source_hashes'].items())
    assert sha(HERE/producer['stdout'])==producer['stdout_sha256'] and sha(HERE/producer['stderr'])==producer['stderr_sha256']
    numeric_path=HERE/'pipeline_receipts'/(run+'_checks.json');numeric=read(numeric_path)
    post_path=HERE/'pipeline_receipts'/(run+'_post.json');post=read(post_path)
    assert numeric['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending'
    assert post['status']=='automatic_postprocess_complete_agent_frame_review_pending'
    assert numeric['producer_receipt_sha256']==sha(producer_path) and post['checked_pipeline_sha256']==sha(numeric_path)
    assert len(numeric['completed_steps'])==4 and len(post['completed_steps'])==post['planned_steps']==29
    assert post['extra_reverse1_review'].startswith('Posthoc')
    for state in [numeric,post]:
        assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
        for step in state['completed_steps']:
            assert step['exit_code']==0 and sha(HERE/step['stdout'])==step['stdout_sha256'] and sha(HERE/step['stderr'])==step['stderr_sha256']
    curves=read(folder/'reciprocal_curve_validation.json')
    assert curves['status']=='passed' and curves['curves_checked']==2048 and curves['one_way_arrays_exact']==512
    assert curves['candidate_values_checked']==440208 and curves['heldout_native_support_rows_checked']==426288
    assert curves['heldout_reverse_curves_checked']==384 and curves['nonzero_score_samples_checked']==1152 and curves['unsupported_score_samples_checked']==384
    assert curves['maximum_reverse_sample_error']<=2e-9 and curves['maximum_interpolation_error']<=2e-12
    assert all(sha(folder/n)==h for n,h in curves['input_hashes'].items()) and all(sha(HERE/n)==h for n,h in curves['source_hashes'].items())
    assert sha(folder/'reciprocal_curve_sample_checks.json')==curves['sample_checks_sha256']
    predictions=read(folder/'reciprocal_prediction_validation.json')
    assert predictions['status']=='passed' and (predictions['predictions_checked'],predictions['selected_boundary_rows_checked'],predictions['family_boundary_rows_checked'])==(87616,384,320)
    assert predictions['control_arrays_exact']==predictions['control_metric_rows_exact']==64 and predictions['maximum_utility_gap']<=1e-9
    assert all(sha(folder/n)==h for n,h in predictions['input_hashes'].items())
    ranks=read(folder/'selection_consistency_validation.json')
    assert ranks['status']=='passed' and (ranks['training_ranking_rows_checked'],ranks['selected_choices_checked'],ranks['selected_summary_rows_checked'])==(21904,48,12)
    assert all(sha(folder/n)==h for n,h in ranks['input_hashes'].items())
    fixed=read(folder/'fixed_tolerance_validation.json')
    assert fixed['status']=='passed' and (fixed['per_video_rows_checked'],fixed['original1s_rows_exact'],fixed['summary_rows'],fixed['selection_repeated'])==(896,448,28,False)
    assert all(sha(folder/n)==h for n,h in fixed['output_hashes'].items())
    for short,count in [('',64),('family_conditions',320),('c',64),('b',64),('r',64)]:
        proof=read(folder/short/'independent_interval_validation.json');assert proof['status']=='passed' and proof['rows_checked']==count
    for short in ['', 'c','b','r']:
        assert read(folder/short/'independent_validation.json')['status']=='passed'
        dom=read(folder/short/'viewer_dom_validation.json');assert dom['status']=='passed' and dom['videos']==32 and dom['windows']==96
    report=read(folder/'family_conditions/report_consistency_validation.json');assert report['status']=='passed' and report['summary_rows']==10
    assert report['report_sha256']==sha(folder/'family_conditions/report.md') and report['summary_sha256']==sha(folder/'family_conditions/summary.json')
    strata=read(folder/'strata/receipt.json')
    assert strata['status']=='passed' and (strata['selected_metric_rows_checked'],strata['density_rows'],strata['frequency_per_video_rows'],strata['frequency_summary_rows'])==(448,42,1344,42)
    assert all(sha(HERE/n)==h for n,h in strata['source_hashes'].items()) and all(sha(folder/'strata'/n)==h for n,h in strata['outputs'].items())
    for policy,files in strata['input_hashes'].items():
        base=folder if policy=='automatic' else HERE/'runs'/cfg['frozen_policy_run'] if policy=='frozen_joint75' else folder/'family_conditions'
        assert all(sha(base/n)==h for n,h in files.items())
    # Auxiliary posthoc transfer:preserve failed export and audit a keyed copy.
    transfer=folder/'matched_transfer';receipt=read(transfer/'receipt.json');failure=read(transfer/'failure.json')
    assert receipt['status']=='passed' and receipt['posthoc'] and receipt['new_detector_predictions']==0
    assert receipt['selected_boundary_rows_checked']==receipt['selected_interval_rows_checked']==192 and receipt['policies']==6
    assert receipt['original_numeric_bytes_unchanged'] and receipt['original_failure_sha256']==sha(transfer/'failure.json')
    assert receipt['original_partial_hashes']==failure['preserved_partial_hashes']
    assert all(sha(transfer/n)==h for n,h in receipt['original_partial_hashes'].items())
    assert all(sha(transfer/n)==h for n,h in receipt['outputs'].items()) and all(sha(HERE/n)==h for n,h in receipt['source_hashes'].items())
    assert failure['execution_source_sha256']==sha(HERE/'report_reciprocal_transfer.py')
    assert failure['wrapper_receipt_sha256']==sha(HERE/'pipeline_receipts/20261020_reciprocal_transfer.json')
    assert failure['stderr_sha256']==sha(HERE/'pipeline_receipts/20261020_reciprocal_transfer_stderr.txt')
    assert read(transfer/'interval_audit/independent_interval_validation.json')['rows_checked']==192
    # Actual main F1 endpoints remain old;the distinct main IoU policy can differ.
    _,old_items,old_rows,old_pred=read_run(HERE/'runs'/cfg['frozen_policy_run'])
    _,new_items,new_rows,new_pred=read_run(folder);assert old_items==new_items
    lookup={(r['objective'],r['video_id']):r for r in old_rows};identity={}
    for objective in ['boundary_f1','interval_iou']:
        equal=0
        for row in [r for r in new_rows if r['objective']==objective]:
            old=lookup[objective,row['video_id']]
            equal+=int(np.array_equal(new_pred[row['config_id'],row['video_id']],old_pred[old['config_id'],row['video_id']]))
        identity[objective]=equal
    assert identity['boundary_f1']==32
    dump(folder/'main_endpoint_identity.json',dict(status='passed',arrays_compared_per_objective=32,arrays_exact=identity,
        source_prediction_sha256=sha(HERE/'runs'/cfg['frozen_policy_run']/'predictions.jsonl.gz'),current_prediction_sha256=sha(folder/'predictions.jsonl.gz'),
        scope='Main F1 arrays exactly old32;main IoU policy is distinct and changed. Old frozen controls separately exact64.'))
    inventory=read(folder/'review_reuse_candidate_inventory.json');observed=read(folder/'direct_frame_observations.json');direct={r['image']:r for r in observed}
    assert len(inventory)==32 and len(direct)==len(observed)==22 and len({r['image_sha256'] for r in observed})==20
    for entry in inventory:
        assert sha(HERE/entry['image'])==entry['sha256']
        if entry['reuse'] is None:assert direct[(HERE/entry['image']).relative_to(folder).as_posix()]['image_sha256']==entry['sha256']
    direct_count=reuse_count=0
    for short in ['', 'c','b','r']:
        for sub,casefile,docname in [('', 'visual_cases.json','visual_review.md'),('false_positive_review','cases.json','review.md')]:
            base=folder/short/sub;marker=read(base/'agent_review_complete.json');cases=read(base/casefile)
            assert marker['status']=='agent_sampled_frame_review_complete' and marker['cases']==len(cases)==4
            assert marker['human_review'] is False and marker['full_video_playback'] is False
            assert marker['case_source_sha256']==sha(base/casefile) and marker['review_sha256']==sha(base/docname)
            assert marker['image_hashes']=={r['image']:sha(base/r['image']) for r in cases}
            assert all(r['image_sha256']==marker['image_hashes'][r['image']] for r in cases)
            reused=marker['verified_identical_reused_cases'];assert marker['newly_inspected_cases']+len(reused)==4
            for prior in reused:
                assert sha(HERE/prior['source_image'])==prior['source_image_sha256']==marker['image_hashes'][prior['image']]
                for key in ['source_marker','source_review','source_publication']:assert sha(HERE/prior[key])==prior[key+'_sha256']
                pub=read(HERE/prior['source_publication']);assert pub['status']=='passed'
                for key in ['source_image','source_marker','source_review']:
                    source=HERE/prior[key];assert pub['artifact_hashes'][source.relative_to((HERE/prior['source_publication']).parent).as_posix()]==sha(source)
            direct_count+=marker['newly_inspected_cases'];reuse_count+=len(reused)
    assert (direct_count,reuse_count)==(22,10)
    frame=read(folder/'standard_frame_review_validation.json');assert frame['status']=='passed' and frame['standard_sheets']==32
    assert frame['inventory_sha256']==sha(folder/'review_reuse_candidate_inventory.json') and frame['direct_observations_sha256']==sha(folder/'direct_frame_observations.json')
    plots=read(folder/'plot_review_complete.json');assert plots['status']=='passed' and plots['agent_visual_inspection']
    for short,files in plots['plots'].items():
        base=folder if short=='main' else folder/short;assert all(sha(base/n)==h for n,h in files.items())
    for name,variant in [('comparison_one_way','one_way'),('comparison_prior_best','center75')]:
        paired=read(folder/'r'/name/'paired_uncertainty.json');assert paired['before_variant']==variant and paired['videos']==32 and paired['source_groups']==22
        assert all(sha(Path(n))==h for n,h in paired['inputs'].items())
        assert paired['execution_source_sha256']==sha(HERE/'compare_runs.py')
    best=max(read(folder/'family_conditions/summary.json'),key=lambda r:r['gt_matched_miou_macro_video'])
    assert best['policy']=='reverse1/interval_iou'
    artifacts={p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file() and p.suffix.lower()!='.png'}
    dump(target,dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),verifier_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        verifier_sha256=sha(Path(__file__)),execution_code_commit=protocol['execution_code_commit'],raw_prediction_records=87616,configurations=2738,
        selected_boundary_rows=384,independent_utility_optima=predictions['selected_unique_utility_optima_checked'],maximum_utility_gap=predictions['maximum_utility_gap'],
        native_curves_checked=2048,exact_old_one_way_arrays=512,heldout_support_rows_checked=426288,nonzero_score_samples_checked=1152,
        main_endpoint_identity=identity,frame_review=dict(standard_direct_cases=22,distinct_direct_images=20,standard_reused=10),
        best_within_run_interval_policy=best['policy'],best_within_run_interval_iou=best['gt_matched_miou_macro_video'],same_policy_boundary_f1=best['f1'],
        numerical_steps=4,postprocess_steps=29,transfer_boundary_and_interval_rows_checked=192,
        producer_receipt_sha256=sha(producer_path),numeric_receipt_sha256=sha(numeric_path),postprocess_receipt_sha256=sha(post_path),artifact_hashes=artifacts,
        paid_calls=0,model_calls=0,scope='Completed W53 numerical checks and32sheet agent review,with posthoc reverse1IoU inspection and preserved transfer-schema failure/recovery. Supported score values sampled,not all native distances replayed. Same development-exposed cohort;1sF1target85pct unmet.'))
    print(json.dumps(dict(status='passed',artifacts=len(artifacts),frame_cases=32,direct=22,reused=10,best_interval_iou=best['gt_matched_miou_macro_video'])))


if __name__=='__main__':main()
