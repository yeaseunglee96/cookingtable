"""Bind W52 metrics, preserved recovery and actual/reused frame-review evidence."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump
from compare_runs import read_run


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    run='20261020_wave52_occupancy_motifs32';folder=HERE/'runs'/run
    target=folder/'publication_validation.json';assert not target.exists()
    protocol=read(folder/'protocol.json');validation=read(folder/'validation.json');cfg=protocol['config']
    assert validation['status']=='passed' and validation['conditions']==66112 and validation['configurations']==2066
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert sha(HERE/'occupancy_motif_search.py')==protocol['execution_source_sha256']
    assert sha(HERE/protocol['config_file'])==protocol['config_sha256']
    assert all(sha(HERE/n)==h for n,h in protocol['dependencies'].items())
    items=protocol['inputs'];assert len(items)==32 and len({r['source_group'] for r in items})==22
    assert sum(len(r['boundaries']) for r in items)==419 and sum(len(r['segments']) for r in items)==451
    assert all(sha(ROOT/r['label'])==r['label_sha256'] and sha(ROOT/r['video'])==r['video_sha256'] for r in items)
    assert all(cfg[k] is False for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    numerical_path=HERE/'pipeline_receipts'/(run+'_pipeline.json');numerical=read(numerical_path)
    assert numerical['status']=='numerical_checks_complete_analysis_and_original_frame_review_pending'
    assert len(numerical['completed_steps'])==4
    post_path=HERE/'pipeline_receipts'/(run+'_postprocess.json');post=read(post_path)
    assert post['status']=='failed_preserve_partial_outputs_no_restart' and post['exception_type']=='FileNotFoundError'
    assert len(post['completed_steps'])==18 and '19_background_signed_false_positive_frames.stdout.txt' in post['message']
    recovery_path=HERE/'pipeline_receipts'/(run+'_post_recovery.json');recovery=read(recovery_path)
    assert recovery['status']=='passed_remaining_steps_only_agent_review_pending' and len(recovery['completed_steps'])==2
    assert recovery['original_failure_sha256']==sha(post_path)
    assert recovery['source_sha256']==sha(HERE/'recover_occupancy_postprocess.py')
    for state,logdir in [(numerical,run+'_output'),(post,run+'_postprocess_output')]:
        assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
        for step in state['completed_steps']:
            assert step['exit_code']==0
            logs=HERE/'pipeline_receipts'/logdir
            assert sha(logs/(step['name']+'.stdout.txt'))==step['stdout_sha256']
            assert sha(logs/(step['name']+'.stderr.txt'))==step['stderr_sha256']
    for step in recovery['completed_steps']:
        assert step['exit_code']==0 and step['number'] in [19,20]
        assert sha(HERE/step['stdout'])==step['stdout_sha256'] and sha(HERE/step['stderr'])==step['stderr_sha256']
    completion=read(folder/'postprocess_completion_validation.json')
    assert completion['status']=='passed' and completion['total_steps']==20
    assert completion['original_failure_sha256']==sha(post_path) and completion['recovery_receipt_sha256']==sha(recovery_path)
    checks=['occupancy_motif_prediction_validation.json','selection_consistency_validation.json','inherited_control_validation.json',
        'fixed_tolerance_validation.json','standard_frame_review_validation.json','plot_review_complete.json',
        'family_conditions/independent_interval_validation.json','family_conditions/report_consistency_validation.json','strata/receipt.json']
    for short in ['', 'c', 'b']:
        checks += [(short+'/' if short else '')+n for n in ['independent_validation.json','independent_interval_validation.json','viewer_dom_validation.json']]
        dom=read(folder/short/'viewer_dom_validation.json');assert dom['videos']==32 and dom['windows']==96
    assert all(read(folder/n)['status']=='passed' for n in checks)
    predictions=read(folder/'occupancy_motif_prediction_validation.json')
    assert (predictions['predictions_checked'],predictions['selected_boundary_rows_checked'],predictions['family_boundary_rows_checked'])==(66112,512,448)
    assert predictions['maximum_utility_gap']<=1e-9 and predictions['control_arrays_exact']==predictions['control_metric_rows_exact']==64
    assert all(sha(folder/n)==h for n,h in predictions['input_hashes'].items())
    ranks=read(folder/'selection_consistency_validation.json')
    assert (ranks['training_ranking_rows_checked'],ranks['selected_choices_checked'],ranks['selected_summary_rows_checked'])==(16528,64,16)
    assert all(sha(folder/n)==h for n,h in ranks['input_hashes'].items())
    fixed=read(folder/'fixed_tolerance_validation.json')
    assert (fixed['per_video_rows_checked'],fixed['original1s_rows_exact'],fixed['summary_rows'],fixed['selection_repeated'])==(1152,576,36,False)
    assert all(sha(folder/n)==h for n,h in fixed['output_hashes'].items())
    for short,count in [('',64),('family_conditions',448),('c',64),('b',64)]:
        assert read(folder/short/'independent_interval_validation.json')['rows_checked']==count
    preflight_path=HERE/'diagnostics'/cfg['occupancy_score_preflight']/'receipt.json';preflight=read(preflight_path)
    assert preflight['status']=='passed' and sha(preflight_path)==protocol['preflight_sha256']
    assert preflight['native_curves']==1536 and preflight['independently_checked_native_samples']==4608
    assert preflight['independently_checked_candidate_values']==330156 and preflight['independently_checked_mixture_values']==3301560
    assert all(sha(HERE/n)==h for n,h in preflight['source_hashes'].items())
    assert all(sha(preflight_path.parent/n)==h for n,h in preflight['outputs'].items())
    assert protocol['content_features']['motif_preflight_sha256']==sha(preflight_path)
    strata=read(folder/'strata/receipt.json')
    assert (strata['selected_metric_rows_checked'],strata['density_rows'],strata['frequency_per_video_rows'],strata['frequency_summary_rows'])==(576,54,1728,54)
    assert all(sha(HERE/n)==h for n,h in strata['source_hashes'].items())
    assert all(sha(folder/'strata'/n)==h for n,h in strata['outputs'].items())
    for policy,files in strata['input_hashes'].items():
        base=folder if policy=='automatic' else HERE/'runs'/cfg['frozen_policy_run'] if policy=='frozen_joint75' else folder/'family_conditions'
        assert all(sha(base/n)==h for n,h in files.items())
    # Independent replay of the actual main endpoints,not only aggregate equality.
    _,old_items,old_rows,old_pred=read_run(HERE/'runs'/cfg['frozen_policy_run'])
    _,new_items,new_rows,new_pred=read_run(folder);assert new_items==old_items
    old_lookup={(r['objective'],r['video_id']):r for r in old_rows};arrays=0
    for row in new_rows:
        previous=old_lookup[row['objective'],row['video_id']]
        np.testing.assert_array_equal(new_pred[row['config_id'],row['video_id']],old_pred[previous['config_id'],row['video_id']]);arrays+=1
    assert arrays==64
    dump(folder/'main_endpoint_identity.json',dict(status='passed',arrays_exact=64,source_run=cfg['frozen_policy_run'],
        source_prediction_sha256=sha(HERE/'runs'/cfg['frozen_policy_run']/'predictions.jsonl.gz'),current_prediction_sha256=sha(folder/'predictions.jsonl.gz'),
        scope='Both actual main objective policies reproduce all64 original selected timestamp arrays.'))
    inventory=read(folder/'review_reuse_candidate_inventory.json');observed=read(folder/'direct_frame_observations.json')
    direct={r['image']:r for r in observed};assert len(direct)==len(observed)==12
    assert len(inventory)==24 and sum(r['reuse'] is not None for r in inventory)==12
    for entry in inventory:
        assert sha(HERE/entry['image'])==entry['sha256']
        if entry['reuse'] is None:
            rel=(HERE/entry['image']).relative_to(folder).as_posix();assert direct[rel]['image_sha256']==entry['sha256']
    direct_count=reused_count=0
    for short in ['', 'c', 'b']:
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
                assert sha(HERE/prior['source_marker'])==prior['source_marker_sha256']
                assert sha(HERE/prior['source_review'])==prior['source_review_sha256']
                assert sha(HERE/prior['source_publication'])==prior['source_publication_sha256']
                pub=read(HERE/prior['source_publication']);assert pub['status']=='passed'
                for key in ['source_image','source_marker','source_review']:
                    source=HERE/prior[key];relative=source.relative_to((HERE/prior['source_publication']).parent).as_posix()
                    assert pub['artifact_hashes'][relative]==sha(source)
            direct_count+=marker['newly_inspected_cases'];reused_count+=len(reused)
    assert direct_count==reused_count==12
    plot=read(folder/'plot_review_complete.json');assert plot['agent_visual_inspection'] is True
    for short,files in plot['plots'].items():
        base=folder if short=='main' else folder/short
        assert all(sha(base/n)==h for n,h in files.items())
    artifacts={p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file() and p.suffix.lower()!='.png'}
    dump(target,dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),
        verifier_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),verifier_sha256=sha(Path(__file__)),
        execution_code_commit=protocol['execution_code_commit'],raw_prediction_records=66112,configurations=2066,
        selected_boundary_rows=512,independent_utility_optima=predictions['selected_unique_utility_optima_checked'],maximum_utility_gap=predictions['maximum_utility_gap'],
        score_preflight_sha256=sha(preflight_path),score_distance_samples_checked=4608,score_candidate_values_checked=330156,
        main_endpoint_arrays_exact=64,frame_review=dict(standard_direct=12,standard_reused=12),
        numerical_pipeline_sha256=sha(numerical_path),original_failed_postprocess_sha256=sha(post_path),recovery_sha256=sha(recovery_path),
        numerical_steps=4,postprocess_steps=20,strata_selected_rows=576,artifact_hashes=artifacts,
        model_calls=0,paid_calls=0,scope='W52 completed numerical work,24 original-frame sheet reviews and preserved18+2 postprocess recovery. Native distances independently sampled,not all replayed. Development-exposed cohort;85pct goal unmet.'))
    print(json.dumps(dict(status='passed',artifact_files=len(artifacts),selected_rows=512,direct_frame_sheets=12,reused_frame_sheets=12)))


if __name__=='__main__':main()
