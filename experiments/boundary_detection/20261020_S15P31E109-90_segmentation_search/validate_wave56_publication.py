"""Gate W56 publication on independent full heldout costs,global optima and scenes."""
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


def main():
    run='20261021_wave56_projected_paths32';folder=HERE/'runs'/run;target=folder/'publication_validation.json';assert not target.exists()
    protocol=read(folder/'protocol.json');cfg=protocol['config'];validation=read(folder/'validation.json')
    assert validation['status']=='passed' and (validation['configurations'],validation['conditions'],validation['outer_query_evaluations'],validation['interval_energy_tables'])==(884,28288,113152,1536)
    assert all(v for k,v in validation.items() if k.endswith('_unchanged'))
    assert sha(HERE/'projected_path_search.py')==protocol['execution_source_sha256'] and sha(HERE/protocol['config_file'])==protocol['config_sha256'];hashed(HERE,protocol['dependencies'])
    items=protocol['inputs'];assert (len(items),len({r['source_group'] for r in items}),sum(len(r['segments']) for r in items),sum(len(r['boundaries']) for r in items))==(32,22,451,419)
    assert all(sha(ROOT/r['label'])==r['label_sha256'] and sha(ROOT/r['video'])==r['video_sha256'] for r in items)
    assert all(cfg[k] is False for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head']) and cfg['new_policy_cap'] is None
    prep=HERE/'diagnostics'/cfg['projected_preparation']/'preparation_publication_validation.json';adapter=HERE/'diagnostics/20261021_projected_path_adapter_v1/receipt.json'
    assert read(prep)['status']=='passed_preparation_only' and sha(prep)==protocol['preflight_sha256']
    assert read(adapter)['status']=='passed' and sha(adapter)==protocol['adapter_sha256']
    assert read(adapter)['inputs']==protocol['content_features'] and (read(adapter)['control_arrays_exact'],read(adapter)['direct_cost_samples_checked'],read(adapter)['scalar_fast_path_arrays_exact'])==(64,36,24)
    hashed(HERE,read(adapter)['source_hashes'])
    cache=HERE/'feature_sets'/cfg['feature_set']
    assert set(protocol['content_features']['projected_inputs'])==set(cfg['views'])
    for view,feature in protocol['content_features']['projected_inputs'].items():
        assert feature['view']==view
        assert sha(cache/'publication_validation.json')==feature['publication_sha256'];hashed(cache,feature['metadata_hashes'])
        assert all(sha(ROOT/r['source'])==r['sha256'] for r in feature['records'].values())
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
    assert len(producer['steps'])==3 and len(numeric['completed_steps'])==5 and len(post['completed_steps'])==post['planned_steps']==27
    tests=read(HERE/'pipeline_receipts/20261021_projected_verifier_prep_v2.json');assert tests['status']=='passed_verifier_preparation_only';hashed(HERE,tests['source_hashes'])
    assert len(tests['steps'])==2 and all(step['exit_code']==0 for step in tests['steps'])
    for step in tests['steps']:
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    energy=read(folder/'interval_energy_validation.json');assert energy['status']=='passed'
    assert (energy['tables_metadata_checked'],energy['heldout_tables_fully_recomputed'],energy['training_tables_exact_production_replay'],energy['training_tables_independently_sampled'],energy['training_interval_samples'])==(1536,384,48,48,144)
    assert energy['independent_training_case_banks']==288
    assert energy['maximum_numeric_error']<=2e-9;hashed(folder,energy['input_hashes']);hashed(HERE,energy['source_hashes'])
    assert sha(folder/'independent_energy_cache_manifest.json')==energy['manifest_sha256'] and sha(folder/'training_energy_samples.json')==energy['training_samples_sha256']
    for r in read(folder/'independent_energy_cache_manifest.json'):assert sha(folder/r['path'])==r['sha256']
    with gzip.open(folder/'segment_energy_tables.jsonl.gz','rt',encoding='utf-8') as stream:tables=[json.loads(line) for line in stream]
    expected_values=sum(r['intervals'] for r in tables if r['outer_fold']==protocol['fold_by_video'][r['video_id']]);assert energy['heldout_interval_values_recomputed']==expected_values
    predictions=read(folder/'segment_path_prediction_validation.json');assert predictions['status']=='passed'
    assert (predictions['predictions_checked'],predictions['selected_boundary_rows_checked'],predictions['family_boundary_rows_checked'])==(28288,896,832)
    assert predictions['selected_unique_utility_optima_checked']==predictions['selected_global_graph_optima_checked']+predictions['selected_baseline_DAG_optima_checked']
    assert predictions['maximum_utility_gap']<=2e-8 and predictions['control_arrays_exact']==predictions['control_metric_rows_exact']==64;hashed(folder,predictions['input_hashes'])
    ranks=read(folder/'selection_consistency_validation.json');assert ranks['status']=='passed' and (ranks['training_ranking_rows_checked'],ranks['selected_choices_checked'],ranks['selected_summary_rows_checked'])==(7072,112,28);hashed(folder,ranks['input_hashes'])
    fixed=read(folder/'fixed_tolerance_validation.json');assert fixed['status']=='passed' and (fixed['per_video_rows_checked'],fixed['original1s_rows_exact'],fixed['summary_rows'],fixed['selection_repeated'])==(1920,960,60,False);hashed(folder,fixed['output_hashes'])
    for short,count in [('',64),('family_conditions',832),('p',64),('s',64)]:
        proof=read(folder/short/'independent_interval_validation.json');assert proof['status']=='passed' and proof['rows_checked']==count
        assert proof['prediction_sha256']==sha(folder/short/'predictions.jsonl.gz') and proof['score_sha256']==sha(folder/short/'crossfit_per_video_scores.csv')
    for short in ['', 'p','s']:
        assert read(folder/short/'independent_validation.json')['status']=='passed'
        dom=read(folder/short/'viewer_dom_validation.json');assert dom['status']=='passed' and (dom['videos'],dom['windows'])==(32,96)
    strata=read(folder/'strata/receipt.json');assert strata['status']=='passed' and (strata['selected_metric_rows_checked'],strata['density_rows'],strata['frequency_per_video_rows'],strata['frequency_summary_rows'])==(960,90,2880,90)
    hashed(HERE,strata['source_hashes']);hashed(folder/'strata',strata['outputs'])
    report=read(folder/'family_conditions/report_consistency_validation.json');assert report['status']=='passed' and report['summary_rows']==26 and report['report_sha256']==sha(folder/'family_conditions/report.md')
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
    plots=read(folder/'plot_review_complete.json');assert plots['status']=='passed' and plots['agent_visual_inspection'] and set(plots['plots'])=={'main','p','s','r'}
    for short,files in plots['plots'].items():hashed(folder/short if short!='main' else folder,files)
    finish=read(HERE/'pipeline_receipts/20261021_w56_frame_finish.json');assert finish['status']=='passed' and finish['exit_code']==0 and finish['source_sha256']==sha(HERE/'finalize_projected_path_review.py')
    for field in ['stdout','stderr']:assert sha(HERE/finish[field])==finish[field+'_sha256']
    extra=read(folder/'extra_f1_frame_review_validation.json');assert extra['status']=='passed' and extra['posthoc'] and extra['standard_review_preserved'] and (extra['sheets'],extra['direct_case_inspections'])==(8,8)
    assert extra['standard_review_sha256']==sha(folder/'standard_frame_review_validation.json')
    extra_path=HERE/'pipeline_receipts'/(run+'_extra_f1.json');state=read(extra_path)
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
    extra_finish=read(HERE/'pipeline_receipts/20261021_w56_extra_frame_finish.json');assert extra_finish['status']=='passed' and extra_finish['exit_code']==0 and extra_finish['source_sha256']==sha(HERE/'finalize_projected_extra_review.py')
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
    proof=dict(status='passed',completed_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),validator_sha256=sha(Path(__file__)),artifact_hashes=artifacts,producer_receipt_sha256=sha(producer_path),numeric_receipt_sha256=sha(numeric_path),post_receipt_sha256=sha(post_path),extra_posthoc_receipt_sha256=sha(extra_path),review_sheets=32,predeclared_review_sheets=24,posthoc_extra_review_sheets=8,direct_case_inspections=new+8,exact_published_image_reuses=reused,main_endpoint_identity=identity,primary_boundary_f1=primary['f1'],primary_85pct_reached=primary['f1']>=.85,
        scope='W56 numerical and sampled-agent-scene evidence,not independent final confirmation after development exposure. All heldout costs recomputed independently,selected global optima checked separately. Human density unchanged;no new encoder/head or paid calls. Local independent NPZ cost cache is regenerable and excluded from publication artifacts.',paid_calls=0,new_encoder_inference=0,new_trainable_heads=0)
    dump(target,proof);print(json.dumps({k:proof[k] for k in ['status','review_sheets','direct_case_inspections','exact_published_image_reuses','main_endpoint_identity','primary_boundary_f1','primary_85pct_reached']}),flush=True)


if __name__=='__main__':main()
