"""Gate W60 publication on independently reduced cached fusion scores,utility optima and scenes."""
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
    cfg=protocol['config'];features=protocol['content_features'];source=HERE/'runs'/cfg['source_run'];source_publication=source/'publication_validation.json';published=read(source_publication)
    assert cfg['source_run']=='20261021_wave59_gated_appearance32' and published['status']=='passed' and sha(source_publication)==features['source_publication_sha256']
    assert published['validator_sha256']==sha(HERE/'validate_wave59_publication.py');hashed(source,published['artifact_hashes']);hashed(source,features['source_hashes'])
    source_protocol=read(source/'protocol.json');assert source_protocol['inputs']==protocol['inputs'] and source_protocol['fold_by_video']==protocol['fold_by_video']
    assert source_protocol['content_features']==features['frozen_score_inputs']
    prep=HERE/'diagnostics'/cfg['fusion_preparation']/'receipt.json';preparation=read(prep)
    assert preparation['status']=='passed_real_fusion_preparation_only' and sha(prep)==protocol['preflight_sha256']==features['fusion_preparation_sha256']
    assert (preparation['aligned_outer_query_panels'],preparation['source_curve_anchor_hashes_checked'],preparation['selected_channel_arrays_exact'],preparation['fused_arrays'],preparation['old_control_arrays_independently_verified'])==(128,3072,6144,9216,64)
    assert preparation['maximum_scalar_error']<=6*np.finfo(float).eps and not preparation['detector_benchmark_run'] and preparation['new_encoder_forwards']==preparation['new_trainable_heads']==preparation['paid_calls']==0
    hashed(HERE,preparation['source_hashes']);hashed(source,preparation['input_hashes']);hashed(prep.parent,preparation['output_hashes'])
    assert preparation['numeric_receipt_sha256']==sha(HERE/'pipeline_receipts/20261021_wave59_gated_appearance32_checks.json')
    chain=read(HERE/'pipeline_receipts/20261021_wave59_gated_appearance32_fusion_prep_continuation.json')
    assert chain['status']=='fusion_real_array_preparation_complete_no_detector_benchmark' and len(chain['completed_steps'])==1
    assert chain['checked_pipeline_sha256']==preparation['numeric_receipt_sha256'] and chain['completed_check_chain_sha256']==sha(HERE/'pipeline_receipts/20261021_wave59_gated_appearance32_continuation.json')
    hashed(HERE,chain['source_hashes'])
    for step in chain['completed_steps']:
        assert step['exit_code']==0
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']

    math_path=HERE/'diagnostics/20261021_multiscale_fusion_math_v2/receipt.json';math=read(math_path);assert math['status']=='passed_synthetic_fusion_math_only' and sha(math_path)==preparation['math_receipt_sha256'];hashed(HERE,math['source_hashes']);hashed(math_path.parent,math['output_hashes'])
    adapter_path=HERE/'diagnostics/20261021_multiscale_fusion_adapter_v1/receipt.json';adapter=read(adapter_path)
    assert adapter['status']=='passed_adapter_preparation_only' and sha(adapter_path)==protocol['adapter_sha256'] and adapter['inputs']==features
    assert (adapter['old_control_arrays_exact'],adapter['w59_selected_arrays_exact'],adapter['full_candidate_fusions_checked'],adapter['fixed_mixture_arrays_checked'],adapter['independent_decoder_optima_checked'])==(64,64,288,2016,2016)
    assert adapter['maximum_fusion_error']<=6*np.finfo(float).eps and adapter['maximum_mixture_error']<=1e-14 and adapter['maximum_decoder_utility_gap']<=1e-9
    assert adapter['config_sha256']==protocol['config_sha256'] and adapter['paid_calls']==0 and not adapter['detector_metrics_computed'];hashed(HERE,adapter['source_hashes'])
    assert adapter['pilot_checks_sha256']==sha(adapter_path.parent/'pilot_checks.json')
    grid_path=HERE/'pipeline_receipts/20261021_multiscale_fusion_grid_v1.json';grid=read(grid_path);assert grid['status']=='passed_grid_preparation_only' and (grid['configurations'],grid['inherited_configuration_dicts_and_ids_exact'],grid['new_configurations'])==(10604,6068,4536)
    assert sha(grid_path)==adapter['grid_receipt_sha256'];hashed(HERE,grid['source_hashes'])
    return prep


def main():
    run='20261021_wave60_multiscale_fusion32';folder=HERE/'runs'/run;target=folder/'publication_validation.json';assert not target.exists()
    protocol=read(folder/'protocol.json');cfg=protocol['config'];validation=read(folder/'validation.json')
    assert validation['status']=='passed' and (validation['configurations'],validation['conditions'],validation['outer_query_evaluations'],validation['case_score_arrays'])==(10604,339328,1357312,9216)
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert validation['model_calls']==validation['new_model_forwards']==validation['paid_calls']==0
    assert sha(HERE/'multiscale_fusion_search.py')==protocol['execution_source_sha256'] and sha(HERE/protocol['config_file'])==protocol['config_sha256'];hashed(HERE,protocol['dependencies'])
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
    curves=read(folder/'multiscale_fusion_curve_validation.json');assert curves['status']=='passed'
    assert (curves['curves_checked'],curves['full_arrays_recomputed'],curves['aligned_panels_checked'],curves['real_preparation_arrays_exact'])==(2304,9216,128,9216)
    assert curves['maximum_scalar_error']<=6*np.finfo(float).eps and curves['coordinates_recomputed']==read(prep)['coordinates_independently_checked']
    hashed(folder,curves['input_hashes']);hashed(HERE,curves['source_hashes']);hashed(HERE/'runs'/cfg['source_run'],curves['source_input_hashes'])
    assert curves['preparation_receipt_sha256']==sha(prep)
    predictions=read(folder/'multiscale_fusion_prediction_validation.json');assert predictions['status']=='passed'
    assert (predictions['predictions_checked'],predictions['selected_boundary_rows_checked'],predictions['family_boundary_rows_checked'])==(339328,6784,6720)
    assert 0<predictions['selected_unique_utility_optima_checked']<=6784
    assert predictions['maximum_utility_gap']<=1e-9 and predictions['control_arrays_exact']==predictions['control_metric_rows_exact']==64;hashed(folder,predictions['input_hashes'])
    assert predictions['inherited_w59_arrays_exact']==predictions['inherited_w59_metric_rows_exact']==194176
    replay=read(folder/'inherited_w59_validation.json');assert replay['status']=='passed' and replay['inherited_configuration_dicts_and_ids']==6068 and replay['prediction_arrays_exact']==replay['per_video_metric_rows_exact']==194176
    source=HERE/'runs'/cfg['source_run'];assert replay['source_publication_sha256']==sha(source/'publication_validation.json') and replay['source_prediction_sha256']==sha(source/'predictions.jsonl.gz') and replay['source_metric_sha256']==sha(source/'per_video_scores.csv')
    producer_replay=read(folder/'producer_w59_replay_checks.json');assert producer_replay['status']=='passed' and (producer_replay['inherited_prediction_arrays_exact'],producer_replay['inherited_training_metric_rows_checked'],producer_replay['inherited_selected_choices_exact'])==(194176,48544,8)
    assert producer_replay['source_publication_sha256']==sha(source/'publication_validation.json') and producer_replay['source_prediction_sha256']==sha(source/'predictions.jsonl.gz')
    original_controls=read(folder/'inherited_control_validation.json');assert original_controls['status']=='passed' and original_controls['selected_arrays_exact']==original_controls['validation_metric_rows_exact']==64
    ranks=read(folder/'selection_consistency_validation.json');assert ranks['status']=='passed' and (ranks['training_ranking_rows_checked'],ranks['selected_choices_checked'],ranks['selected_summary_rows_checked'])==(84832,848,212);hashed(folder,ranks['input_hashes'])
    assert ranks['inherited_training_rows_checked']==48544 and ranks['inherited_training_choices_exact']==8;hashed(source,ranks['inherited_training_source_hashes'])
    fixed=read(folder/'fixed_tolerance_validation.json');assert fixed['status']=='passed' and (fixed['per_video_rows_checked'],fixed['original1s_rows_exact'],fixed['summary_rows'],fixed['selection_repeated'])==(13696,6848,428,False);hashed(folder,fixed['output_hashes'])
    for short,count in [('',64),('family_conditions',6720),('p',64),('s',64)]:
        proof=read(folder/short/'independent_interval_validation.json');assert proof['status']=='passed' and proof['rows_checked']==count
        assert proof['prediction_sha256']==sha(folder/short/'predictions.jsonl.gz') and proof['score_sha256']==sha(folder/short/'crossfit_per_video_scores.csv')
    for short in ['', 'p','s']:
        assert read(folder/short/'independent_validation.json')['status']=='passed'
        dom=read(folder/short/'viewer_dom_validation.json');assert dom['status']=='passed' and (dom['videos'],dom['windows'])==(32,96)
    strata=read(folder/'strata/receipt.json');assert strata['status']=='passed' and (strata['selected_metric_rows_checked'],strata['density_rows'],strata['frequency_per_video_rows'],strata['frequency_summary_rows'])==(6848,642,20544,642)
    hashed(HERE,strata['source_hashes']);hashed(folder/'strata',strata['outputs'])
    report=read(folder/'family_conditions/report_consistency_validation.json');assert report['status']=='passed' and report['summary_rows']==210 and report['report_sha256']==sha(folder/'family_conditions/report.md')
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
    need_extra=peak_condition not in ['fusion/paired/both/maximum/augmented/proposals','fusion/paired/both/median/augmented/proposals']
    plots=read(folder/'plot_review_complete.json');assert plots['status']=='passed' and plots['agent_visual_inspection'] and set(plots['plots'])==({'main','p','s','r'} if need_extra else {'main','p','s'})
    for short,files in plots['plots'].items():hashed(folder/short if short!='main' else folder,files)
    finish=read(HERE/'pipeline_receipts/20261021_w60_frame_finish.json');assert finish['status']=='passed' and finish['exit_code']==0 and finish['source_sha256']==sha(HERE/'finalize_multiscale_fusion_review.py')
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
        extra_finish=read(HERE/'pipeline_receipts/20261021_w60_extra_frame_finish.json');assert extra_finish['status']=='passed' and extra_finish['exit_code']==0 and extra_finish['source_sha256']==sha(HERE/'finalize_multiscale_extra_review.py')
        for field in ['stdout','stderr']:assert sha(HERE/extra_finish[field])==extra_finish[field+'_sha256']
    _,old_items,old_rows,old_pred=read_run(HERE/'runs'/protocol['content_features']['frozen_score_inputs']['frozen_policy_run']);_,current_items,current_rows,current_pred=read_run(folder);assert old_items==current_items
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
        scope='W60 numerical and sampled-agent-scene evidence,not independent final confirmation after development exposure. All128fusion panels independently reduced from published W59scores,selected utility optima and complete inherited W59predictions/metrics checked separately. Source distance/training sampling scope retained. Human density unchanged;no new encoder/head or paid calls. Local native NPZ feature caches are regenerable and excluded from publication artifacts.',paid_calls=0,new_encoder_inference=0,new_trainable_heads=0)
    dump(target,proof);print(json.dumps({k:proof[k] for k in ['status','review_sheets','direct_case_inspections','exact_published_image_reuses','main_endpoint_identity','primary_boundary_f1','primary_85pct_reached']}),flush=True)


if __name__=='__main__':main()
