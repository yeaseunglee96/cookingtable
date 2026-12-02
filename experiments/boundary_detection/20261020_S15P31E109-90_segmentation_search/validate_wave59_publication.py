"""Gate W59 publication on independent heldout gated-appearance scores,utility optima and scenes."""
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump,aggregate
from compare_runs import read_run


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def hashed(base,values):assert all(sha(base/name)==value for name,value in values.items())


def verify_preparation(protocol):
    cfg=protocol['config']
    prep=HERE/'diagnostics'/cfg['preparation']/'preparation_publication_validation.json';adapter=HERE/'diagnostics/20261021_gated_appearance_adapter_v1/receipt.json'
    assert read(prep)['status']=='passed_preparation_only' and sha(prep)==protocol['preflight_sha256']
    assert read(adapter)['status']=='passed' and sha(adapter)==protocol['adapter_sha256']
    assert read(adapter)['inputs']==protocol['content_features'] and (read(adapter)['control_arrays_exact'],read(adapter)['full_candidate_mean_arrays_checked'],read(adapter)['full_candidate_score_arrays_checked'],read(adapter)['independent_decoder_optima_checked'])==(64,384,384,768)
    hashed(HERE,read(adapter)['source_hashes'])
    assert read(adapter)['maximum_mean_error']<=1e-9 and read(adapter)['maximum_score_error']<=2e-7 and read(adapter)['maximum_decoder_utility_gap']<=1e-9
    assert not read(adapter)['detector_metrics_computed'] and read(adapter)['paid_calls']==0
    features=protocol['content_features']['gated_inputs']
    cache=HERE/'feature_sets'/features['feature_set'];native_path=cache/'publication_validation.json';native=read(native_path)
    assert sha(native_path)==features['feature_publication_sha256'] and native['status']=='passed_preparation_only'
    assert not native['completed_detector_benchmark'] and not native['detector_metrics_computed']
    assert native['native_frames']==35524 and native['saved_coordinates_independently_replayed']==90941440
    assert native['label_inputs']==native['new_encoder_forwards']==native['new_trainable_heads']==native['paid_calls']==0
    assert features['feature_metadata_hashes']==native['hashes']
    hashed(cache,features['feature_metadata_hashes']);hashed(HERE,features['adapter_source_hashes'])
    assert len(features['feature_records'])==len(native['local_cache_manifest'])==32
    assert features['feature_records']==native['local_cache_manifest']
    for record in features['feature_records'].values():assert sha(ROOT/record['source'])==record['sha256']
    preparation=read(prep);assert preparation['input_receipt']==features
    hashed(prep.parent,preparation['hashes'])
    assert (preparation['outer_training_banks'],preparation['reference_pools'],preparation['query_descriptor_tables'],preparation['training_bank_descriptor_tables'],preparation['independent_distance_panels'])==(96,128,3072,2304,384)
    assert preparation['descriptor_coordinates_independently_checked']==2495001600
    pilot=HERE/'diagnostics/20261021_gated_temporal_synthetic_v1/receipt.json'
    assert sha(pilot)==features['synthetic_math_receipt_sha256'] and read(pilot)['status']=='passed_synthetic_math_only'
    assert read(pilot)['full_arrays_compared']==24 and read(pilot)['coordinates_compared']==230400
    hashed(HERE,read(pilot)['source_hashes']);hashed(pilot.parent,read(pilot)['outputs'])
    return prep


def main():
    run='20261021_wave59_gated_appearance32';folder=HERE/'runs'/run;target=folder/'publication_validation.json';assert not target.exists()
    protocol=read(folder/'protocol.json');cfg=protocol['config'];validation=read(folder/'validation.json')
    assert validation['status']=='passed' and (validation['configurations'],validation['conditions'],validation['outer_query_evaluations'],validation['case_score_arrays'])==(6068,194176,776704,12288)
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert validation['model_calls']==validation['new_model_forwards']==validation['paid_calls']==0
    assert sha(HERE/'gated_appearance_search.py')==protocol['execution_source_sha256'] and sha(HERE/protocol['config_file'])==protocol['config_sha256'];hashed(HERE,protocol['dependencies'])
    items=protocol['inputs'];assert (len(items),len({r['source_group'] for r in items}),sum(len(r['segments']) for r in items),sum(len(r['boundaries']) for r in items))==(32,22,451,419)
    assert all(sha(ROOT/r['label'])==r['label_sha256'] and sha(ROOT/r['video'])==r['video_sha256'] for r in items)
    assert all(cfg[k] is False for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head']) and cfg['new_policy_cap'] is None
    prep=verify_preparation(protocol)
    producer_path=HERE/'pipeline_receipts'/(run+'_search.json');numeric_path=HERE/'pipeline_receipts'/(run+'_checks.json');post_path=HERE/'pipeline_receipts'/(run+'_post.json')
    producer,numeric,post=[read(p) for p in [producer_path,numeric_path,post_path]]
    assert producer['status']=='producer_complete_independent_checks_and_original_review_pending'
    assert numeric['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending' and numeric['producer_receipt_sha256']==sha(producer_path)
    assert post['status']=='automatic_postprocess_complete_agent_frame_review_pending' and post['checked_pipeline_sha256']==sha(numeric_path)
    for state,steps in [(producer,producer['steps']),(numeric,numeric['completed_steps']),(post,post['completed_steps'])]:
        hashed(HERE,state['source_hashes'])
        for step in steps:
            assert step['exit_code']==0
            for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert len(producer['steps'])==2 and len(numeric['completed_steps'])==4 and len(post['completed_steps'])==post['planned_steps']==27
    curves=read(folder/'gated_appearance_curve_validation.json');assert curves['status']=='passed'
    assert (curves['curves_checked'],curves['heldout_curves_fully_recomputed'],curves['training_curves_fully_recomputed'],curves['training_curves_sampled'],curves['mean_arrays_checked'],curves['score_arrays_checked'])==(3072,768,96,2208,12288,12288)
    assert curves['maximum_mean_error']<=1e-9 and curves['maximum_score_error']<=2e-7
    hashed(folder,curves['input_hashes']);hashed(HERE,curves['source_hashes'])
    assert curves['preparation_publication_sha256']==sha(prep)
    predictions=read(folder/'gated_appearance_prediction_validation.json');assert predictions['status']=='passed'
    assert (predictions['predictions_checked'],predictions['selected_boundary_rows_checked'],predictions['family_boundary_rows_checked'])==(194176,2176,2112)
    assert 0<predictions['selected_unique_utility_optima_checked']<=2176
    assert predictions['maximum_utility_gap']<=1e-9 and predictions['control_arrays_exact']==predictions['control_metric_rows_exact']==64;hashed(folder,predictions['input_hashes'])
    ranks=read(folder/'selection_consistency_validation.json');assert ranks['status']=='passed' and (ranks['training_ranking_rows_checked'],ranks['selected_choices_checked'],ranks['selected_summary_rows_checked'])==(48544,272,68);hashed(folder,ranks['input_hashes'])
    fixed=read(folder/'fixed_tolerance_validation.json');assert fixed['status']=='passed' and (fixed['per_video_rows_checked'],fixed['original1s_rows_exact'],fixed['summary_rows'],fixed['selection_repeated'])==(4480,2240,140,False);hashed(folder,fixed['output_hashes'])
    for short,count in [('',64),('family_conditions',2112),('p',64),('s',64)]:
        proof=read(folder/short/'independent_interval_validation.json');assert proof['status']=='passed' and proof['rows_checked']==count
        assert proof['prediction_sha256']==sha(folder/short/'predictions.jsonl.gz') and proof['score_sha256']==sha(folder/short/'crossfit_per_video_scores.csv')
    for short in ['', 'p','s']:
        assert read(folder/short/'independent_validation.json')['status']=='passed'
        dom=read(folder/short/'viewer_dom_validation.json');assert dom['status']=='passed' and (dom['videos'],dom['windows'])==(32,96)
    strata=read(folder/'strata/receipt.json');assert strata['status']=='passed' and (strata['selected_metric_rows_checked'],strata['density_rows'],strata['frequency_per_video_rows'],strata['frequency_summary_rows'])==(2240,210,6720,210)
    hashed(HERE,strata['source_hashes']);hashed(folder/'strata',strata['outputs'])
    report=read(folder/'family_conditions/report_consistency_validation.json');assert report['status']=='passed' and report['summary_rows']==66 and report['report_sha256']==sha(folder/'family_conditions/report.md')
    review=read(folder/'standard_frame_review_validation.json');assert review['status']=='passed' and review['sheets']==24 and not review['human_review'] and not review['full_video_playback']
    assert review['direct_observations_sha256']==sha(folder/'direct_frame_observations.json') and review['inventory_sha256']==sha(folder/'review_reuse_candidate_inventory.json')
    observations=read(folder/'direct_frame_observations.json');direct={r['image']:r for r in observations};assert len(direct)==len(observations)
    sheets=new=reused=0
    for entry in review['markers']:
        path=folder/entry['marker'];assert sha(path)==entry['sha256'];marker=read(path);base=path.parent;assert marker['status']=='agent_sampled_frame_review_complete' and marker['cases']==4 and not marker['human_review'] and not marker['full_video_playback']
        casefile='cases.json' if base.name=='false_positive_review' else 'visual_cases.json';doc='review.md' if base.name=='false_positive_review' else 'visual_review.md'
        assert sha(base/casefile)==marker['case_source_sha256'] and sha(base/doc)==marker['review_sha256'];reuse={r['image']:r for r in marker['verified_identical_reused_cases']}
        for case in read(base/casefile):
            image=base/case['image'];digest=sha(image);assert digest==case['image_sha256']==marker['image_hashes'][case['image']];key=image.relative_to(folder).as_posix()
            if key in direct:assert direct[key]['image_sha256']==digest and direct[key]['observation'].strip();new+=1
            else:
                source=reuse[case['image']]
                for field in ['source_image','source_marker','source_review','source_publication']:assert sha(HERE/source[field])==source[field+'_sha256']
                assert read(HERE/source['source_publication'])['status']=='passed';reused+=1
            sheets+=1
    assert sheets==24 and new==len(direct)==review['newly_inspected_cases'] and reused==review['verified_identical_reused_cases']
    conditional=read(folder/'family_conditions/summary.json')
    peak=max((r for r in conditional if r['policy'].endswith('/boundary_f1')),key=lambda r:(r['f1'],r['policy']))
    peak_condition=peak['policy'].rsplit('/',1)[0]
    need_extra=peak_condition not in ['paired_contrast/augmented/proposals','paired_profile/augmented/proposals']
    plots=read(folder/'plot_review_complete.json');assert plots['status']=='passed' and plots['agent_visual_inspection'] and set(plots['plots'])==({'main','p','s','r'} if need_extra else {'main','p','s'})
    for short,files in plots['plots'].items():hashed(folder/short if short!='main' else folder,files)
    finish=read(HERE/'pipeline_receipts/20261021_w59_frame_finish.json');assert finish['status']=='passed' and finish['exit_code']==0 and finish['source_sha256']==sha(HERE/'finalize_gated_appearance_review.py')
    for field in ['stdout','stderr']:assert sha(HERE/finish[field])==finish[field+'_sha256']
    extra_path=HERE/'pipeline_receipts'/(run+'_extra_f1.json')
    if need_extra:
        extra=read(folder/'extra_f1_frame_review_validation.json');assert extra['status']=='passed' and extra['posthoc'] and extra['standard_review_preserved'] and (extra['sheets'],extra['direct_case_inspections'])==(8,8)
        assert extra['standard_review_sha256']==sha(folder/'standard_frame_review_validation.json')
        extra_path=HERE/'pipeline_receipts'/(run+'_extra_f1.json');state=read(extra_path)
        assert state['condition']==peak_condition
        assert extra['extra_analysis_receipt_sha256']==sha(extra_path) and state['status']=='automatic_extra_f1_analysis_complete_actual_frame_review_pending' and state['posthoc']
        assert len(state['completed_steps'])==state['planned_steps']==8;hashed(HERE,state['source_hashes'])
        for step in state['completed_steps']:
            assert step['exit_code']==0
            for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
        assert extra['direct_observations_sha256']==sha(folder/'r/direct_frame_observations.json') and extra['plot_review_sha256']==sha(folder/'plot_review_complete.json')
        for entry in extra['markers']:
            path=folder/entry['marker'];assert sha(path)==entry['sha256'];marker=read(path);base=path.parent
            assert marker['status']=='agent_sampled_frame_review_complete' and marker['posthoc'] and marker['cases']==marker['newly_inspected_cases']==4 and not marker['human_review']
            casefile='cases.json' if base.name=='false_positive_review' else 'visual_cases.json';doc='review.md' if base.name=='false_positive_review' else 'visual_review.md'
            assert sha(base/casefile)==marker['case_source_sha256'] and sha(base/doc)==marker['review_sha256'];hashed(base,marker['image_hashes'])
        for name in ['independent_interval_validation.json','independent_validation.json','viewer_dom_validation.json']:assert read(folder/'r'/name)['status']=='passed'
        assert read(folder/'r/independent_interval_validation.json')['rows_checked']==64
        extra_finish=read(HERE/'pipeline_receipts/20261021_w59_extra_frame_finish.json');assert extra_finish['status']=='passed' and extra_finish['exit_code']==0 and extra_finish['source_sha256']==sha(HERE/'finalize_gated_extra_review.py')
        for field in ['stdout','stderr']:assert sha(HERE/extra_finish[field])==extra_finish[field+'_sha256']
    _,old_items,old_rows,old_pred=read_run(HERE/'runs'/cfg['frozen_policy_run']);_,current_items,current_rows,current_pred=read_run(folder);assert old_items==current_items
    lookup={(r['objective'],r['video_id']):r for r in old_rows};identity={}
    for objective in cfg['base_objectives']:identity[objective]=sum(np.array_equal(current_pred[r['config_id'],r['video_id']],old_pred[lookup[objective,r['video_id']]['config_id'],r['video_id']]) for r in current_rows if r['objective']==objective)
    assert (folder/'interpretation.md').is_file(),'Complete the readable interpretation before publication'
    summary=read(folder/'crossfit_summary.json')
    for r in summary:
        expected=aggregate([x for x in current_rows if x['objective']==r['objective']]);assert all(abs(v-r[k])<=1e-10 for k,v in expected.items())
    primary=next(r for r in summary if r['objective']=='boundary_f1')
    dump(folder/'main_endpoint_identity.json',dict(status='passed',arrays_compared_per_objective=32,arrays_exact=identity,scope='Observed main policy identities,not an assumption of improvement. Original controls separately exact64.'))
    artifacts={p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file() and p.suffix.lower() not in ['.png','.npz','.mp4']}
    proof=dict(status='passed',completed_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),validator_sha256=sha(Path(__file__)),artifact_hashes=artifacts,producer_receipt_sha256=sha(producer_path),numeric_receipt_sha256=sha(numeric_path),post_receipt_sha256=sha(post_path),extra_posthoc_receipt_sha256=sha(extra_path) if need_extra else None,review_sheets=24+8*int(need_extra),predeclared_review_sheets=24,posthoc_extra_review_sheets=8*int(need_extra),direct_case_inspections=new+8*int(need_extra),exact_published_image_reuses=reused,main_endpoint_identity=identity,primary_boundary_f1=primary['f1'],primary_85pct_reached=primary['f1']>=.85,
        scope='W59 numerical and sampled-agent-scene evidence,not independent final confirmation after development exposure. All heldout gated-appearance mean/score curves recomputed independently,selected utility optima checked separately. Human density unchanged;no new encoder/head or paid calls. Local native NPZ feature caches are regenerable and excluded from publication artifacts.',paid_calls=0,new_encoder_inference=0,new_trainable_heads=0)
    dump(target,proof);print(json.dumps({k:proof[k] for k in ['status','review_sheets','direct_case_inspections','exact_published_image_reuses','main_endpoint_identity','primary_boundary_f1','primary_85pct_reached']}),flush=True)


if __name__=='__main__':main()
