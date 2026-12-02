"""Wait for a verified producer PID,then run automatic checks; never publish/review."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE,sha,dump


def main(run_name,pid,attempt=1):
    folder=HERE/'runs'/run_name;protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
    activity=bool(protocol['config'].get('activity_feature_set'))
    calibration=bool(protocol['config'].get('calibration_methods'))
    archived=bool(protocol['config'].get('score_archive_run'))
    directed=bool(protocol['config'].get('directed_feature_set'))
    shaped=bool(protocol['config'].get('profile_transform_mode'))
    text_states=bool(protocol['config'].get('vocabularies'))
    content=bool(protocol['config'].get('content_feature_set'))
    joint=bool(protocol['config'].get('joint_content_weights'))
    late=bool(protocol['config'].get('late_profile_fusion'))
    view=bool(protocol['config'].get('view_content_profiles'))
    local=bool(protocol['config'].get('local_content_profiles'))
    regional_joint=bool(protocol['config'].get('regional_joint_content_sources'))
    anchored=bool(protocol['config'].get('anchored_profile_bands'))
    paired=bool(protocol['config'].get('paired_reference_methods'))
    event_rules=bool(protocol['config'].get('event_candidate_rules'))
    retrieved=bool(protocol['config'].get('retrieval_reference_methods'))
    archive_verifier='verify_retrieved_profiles.py' if retrieved else 'verify_event_profiles.py' if event_rules else 'verify_paired_profiles.py' if paired else 'verify_anchored_profiles.py' if anchored else 'verify_regional_joint_profiles.py' if regional_joint else 'verify_local_profiles_v2.py' if local else 'verify_view_profiles.py' if view else 'verify_late_profiles.py' if late else 'verify_joint_profiles.py' if joint else 'verify_content_profiles.py' if content else 'verify_label_states.py' if text_states else 'verify_shape_profiles.py' if shaped else 'verify_directed_profile.py' if directed else 'verify_archived_blend.py'
    activity_verifier='verify_query_calibration.py' if calibration else 'verify_activity_fusion.py'
    assert attempt in [1,2]
    suffix='' if attempt==1 else '_attempt2'
    if attempt==2:
        previous=json.loads((folder/'postprocess_failure.json').read_text(encoding='utf-8'))
        assert previous['status']=='failed_preserve_partial_postprocessing' and not previous['completed_steps']
        assert previous['exception_type']=='AssertionError' and 'Producer command does not match requested run' in previous['message']
    state_path=folder/f'postprocess{suffix}_state.json';assert not state_path.exists(),'Preserve previous supervisor state'
    tools=['verify_proposal_context.py','verify_global_context_controls.py','verify_interval_matching.py','analyze_run.py','make_viewer.py','verify_viewer.cjs','compare_runs.py','extract_unmatched_predictions.py','search.py']
    if directed:tools+=['directed_profile_model.py','verify_directed_curves.py']
    if shaped:tools+=['profile_shape_model.py','verify_profile_shapes.py']
    if text_states:tools+=['label_state_model.py','verify_state_paths.py','state_decode.py']
    if content:tools+=['content_profile_model.py','directed_profile_model.py','verify_content_curves.py']
    if view:tools+=['view_profile_model.py','verify_joint_curves.py']
    if local:tools+=['local_profile_model.py','verify_local_curves.py']
    if retrieved:tools+=['retrieved_profile_model.py','video_reference_retrieval.py','verify_retrieved_curves.py','verify_retrieved_reference_sets.py']
    if event_rules:tools+=['event_profile_model.py','event_candidate_rules.py','verify_event_candidates.py','verify_event_curves.py']
    if paired:tools+=['paired_profile_model.py','paired_reference_pool.py','verify_paired_curves.py','probe_paired_reference_pool.py']
    if anchored:tools+=['anchored_profile_model.py','anchored_profile_dtw.py','verify_anchored_curves.py','verify_regional_joint_vectors.py']
    if regional_joint:tools+=['regional_joint_profile_model.py','verify_regional_joint_vectors.py','joint_profile_model.py']
    if late:tools+=['late_profile_model.py','verify_late_curves.py']
    if joint:tools+=['joint_profile_model.py','verify_joint_curves.py','verify_joint_vectors.py']
    if archived:tools+=[archive_verifier,'query_score_archive.py','archived_blend.py','verify_calibrated_selection.py']
    elif activity:tools+=[activity_verifier,'verify_inherited_controls.py']
    if calibration:tools+=['verify_time_rank_curves.py']
    fingerprints={name:sha(HERE/name) for name in tools}
    state=dict(status='checking_producer_identity',run_name=run_name,pid=pid,created_utc=datetime.now(timezone.utc).isoformat(),
        supervisor_source_sha256=sha(Path(__file__)),postprocess_source_hashes=fingerprints,
        producer_protocol_sha256=sha(folder/'protocol.json'),psutil=psutil.__version__,completed_steps=[],
        model_calls=0,paid_calls=0,scope='Automatic numerical checks and sampled-frame generation only. No Git writes,new model calls,human review or agent semantic review.')
    dump(state_path,state)
    try:
        producer=psutil.Process(pid);command=producer.cmdline()
        expected_script='motion_proposal_search.py' if protocol['config'].get('encoder_restrictions') else 'proposal_context_search.py'
        if activity:expected_script='query_calibration_search.py' if calibration else 'activity_fusion_search.py'
        if archived:expected_script='retrieved_profile_search.py' if retrieved else 'event_profile_search.py' if event_rules else 'paired_profile_search.py' if paired else 'anchored_profile_search.py' if anchored else 'regional_joint_search.py' if regional_joint else 'local_profile_search.py' if local else 'view_profile_search.py' if view else 'late_profile_search.py' if late else 'joint_profile_search.py' if joint else 'content_profile_search.py' if content else 'label_state_search.py' if text_states else 'shape_profile_search.py' if shaped else 'directed_profile_search.py' if directed else 'archived_blend_search.py'
        assert run_name in command and expected_script in [Path(arg).name for arg in command[1:]],(pid,'Producer command does not match requested run')
        state.update(status='waiting_on_verified_producer',producer_create_time=producer.create_time(),producer_command=command)
        dump(state_path,state);start=time.perf_counter();polls=0
        while True:
            try:
                code=producer.wait(timeout=10)
                state.update(producer_exit_code=code,status='producer_terminal_checking_artifacts');dump(state_path,state);break
            except psutil.TimeoutExpired:
                assert producer.is_running() and producer.create_time()==state['producer_create_time']
                polls+=1;state.update(last_verified_alive_utc=datetime.now(timezone.utc).isoformat(),wait_seconds=time.perf_counter()-start)
                dump(state_path,state)
                if polls%3==0:print(json.dumps(dict(event='producer_verified_alive',run=run_name,pid=pid,wait_seconds=state['wait_seconds'])),flush=True)
        assert not (folder/'execution_failure.json').exists(),'Numerical producer recorded failure;do not restart it'
        validation=json.loads((folder/'validation.json').read_text(encoding='utf-8'))
        assert validation['status']=='passed' and validation['videos']==32
        assert all(validation[name] for name in ['execution_source_unchanged','dependencies_unchanged','configuration_unchanged','labels_unchanged'])
        assert all(sha(HERE/name)==digest for name,digest in fingerprints.items()),'Postprocess source changed while waiting'
        logdir=folder/f'postprocess{suffix}_output';logdir.mkdir(exist_ok=False)
        env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        def step(name,args):
            state.update(status='postprocessing',current_step=name);dump(state_path,state)
            stdout=logdir/(name+'.stdout.txt');stderr=logdir/(name+'.stderr.txt');started=time.perf_counter()
            with stdout.open('w',encoding='utf-8') as out,stderr.open('w',encoding='utf-8') as err:
                result=subprocess.run(args,cwd=HERE,env=env,stdout=out,stderr=err)
            record=dict(name=name,args=args,exit_code=result.returncode,elapsed_seconds=time.perf_counter()-started,
                stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));state['completed_steps'].append(record);dump(state_path,state)
            assert result.returncode==0,('Postprocess failed;preserve outputs',name,result.returncode)
            print(json.dumps(dict(event='postprocess_step_done',run=run_name,step=name)),flush=True)
        if archived:
            step('01_membership',[sys.executable,archive_verifier,run_name])
            control_name='inherited_control_validation.json';groups=['family_conditions']
        elif activity:
            step('01_membership',[sys.executable,activity_verifier,run_name])
            step('02_controls',[sys.executable,'verify_inherited_controls.py',run_name])
            if calibration:step('02b_rank_curves',[sys.executable,'verify_time_rank_curves.py',run_name])
            control_name='inherited_control_validation.json';groups=['family_conditions']
        else:
            step('01_membership',[sys.executable,'verify_proposal_context.py',run_name])
            step('02_controls',[sys.executable,'verify_global_context_controls.py','--old-run','20261020_wave32_proposal_context32','--new-run',run_name,'--receipt-name','w32_control_prediction_validation.json','--expected-configs','1728'])
            control_name='w32_control_prediction_validation.json';groups=['negative_pool_conditions']
            if len(protocol['config'].get('descriptor_modes',['transition']))>1:groups.append('descriptor_conditions')
            if protocol['config'].get('encoder_restrictions'):groups.append('encoder_conditions')
        assert json.loads((folder/control_name).read_text(encoding='utf-8'))['status']=='passed','Control mismatch;do not attribute new results solely to new method'
        step('03_intervals',[sys.executable,'verify_interval_matching.py',str(folder)]+[str(folder/group) for group in groups])
        step('04_boundary_and_frames',[sys.executable,'analyze_run.py',str(folder)])
        step('05_viewer',[sys.executable,'make_viewer.py',str(folder)])
        step('06_viewer_dom',['node','verify_viewer.cjs',str(folder/'timeline_viewer.html')])
        dom=json.loads((logdir/'06_viewer_dom.stdout.txt').read_text(encoding='utf-8'))
        assert dom['status']=='passed' and dom['videos']==32 and dom['windows']==96
        dump(folder/'viewer_dom_validation.json',dom)
        baseline=HERE/'runs'/(protocol['config']['source_comparison_run'] if archived else protocol['config']['source_semantic_run'] if activity else '20261020_wave32_proposal_context32')
        step('07_comparison',[sys.executable,'compare_runs.py',str(baseline),str(folder)])
        step('08_extra_cut_frames',[sys.executable,'extract_unmatched_predictions.py',run_name])
        assert all(sha(HERE/name)==digest for name,digest in fingerprints.items())
        state.update(status='automatic_checks_complete_agent_frame_review_pending',completed_utc=datetime.now(timezone.utc).isoformat(),current_step=None,
            validation_sha256=sha(folder/'validation.json'),control_validation_sha256=sha(folder/control_name))
        dump(state_path,state);print(json.dumps(dict(event='postprocess_complete_agent_review_pending',run=run_name)),flush=True)
    except Exception as error:
        state.update(status='failed_preserve_partial_postprocessing',exception_type=type(error).__name__,message=str(error))
        dump(state_path,state);target=folder/f'postprocess{suffix}_failure.json';assert not target.exists();dump(target,state)
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run_name');parser.add_argument('--producer-pid',required=True,type=int)
    parser.add_argument('--attempt',type=int,default=1)
    args=parser.parse_args();main(args.run_name,args.producer_pid,args.attempt)
