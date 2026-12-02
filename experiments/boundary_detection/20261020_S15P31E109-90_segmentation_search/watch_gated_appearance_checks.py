"""Wait for exact W59 dispatcher,then independent checks of the original run."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump
from watch_motion_boundary_preparation import live,read_optional

RUN='20261021_wave59_gated_appearance32'


def main():
    target=HERE/'pipeline_receipts'/(RUN+'_continuation.json');assert not target.exists()
    launch_path=HERE/'pipeline_receipts'/(RUN+'_dispatch_launch.json');launch=json.loads(launch_path.read_text())
    assert launch['status']=='original_gated_appearance_dispatcher_verified_live_waiting_for_inputs'
    original={k:launch[k] for k in ['pid','create_time','command']}
    dispatch_path=HERE/'pipeline_receipts'/(RUN+'_dispatch.json');prior,problem=read_optional(dispatch_path)
    assert prior and not problem and (live(original) or prior['status']=='producer_complete_independent_validation_and_scene_review_pending')
    logs=HERE/'pipeline_receipts/w59_chain';assert not logs.exists()
    names=['watch_gated_appearance_checks.py', 'watch_motion_boundary_preparation.py', 'verify_gated_appearance_job.py', 'verify_gated_appearance_curves.py', 'verify_gated_appearance_predictions.py', 'verify_gated_appearance_selection.py', 'gated_appearance_saved_model.py', 'gated_appearance_grid.py', 'gated_appearance_inputs.py', 'gated_appearance_temporal.py', 'motion_temporal_features.py', 'motion_boundary_features.py', 'temporal_boundary_inputs.py', 'temporal_boundary_banks.py', 'temporal_bin_features.py', 'segment_template_energy.py', 'verify_calibrated_selection.py', 'verify_interval_matching.py', 'query_score_archive.py', 'border_change_model.py', 'event_profile_model.py', 'relative_context.py', 'proposal_context.py', 'search.py', 'GATED_APPEARANCE_INPUT_PROTOCOL.md', '../20261019_label_frequency_benchmark/run.py']
    for name in names:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit check source before waiting'
    me=psutil.Process();start=time.perf_counter();sources={n:sha(HERE/n) for n in names};logs.mkdir()
    state=dict(status='waiting_for_original_gated_appearance_search_dispatcher',started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        original_dispatcher=original,original_dispatch_launch_sha256=sha(launch_path),source_hashes=sources,agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);last=-1.;missing=0
    try:
        while True:
            running=live(original);prior,problem=read_optional(dispatch_path)
            if prior and prior['status']=='failed_preserve_partial':raise RuntimeError('Original W59 dispatch/search failed;do not restart or bypass it')
            if prior and prior['status']=='producer_complete_independent_validation_and_scene_review_pending' and not running:
                assert prior['completed_step']['exit_code']==0;break
            missing=missing+1 if not running else 0
            if missing>=3:raise RuntimeError('Original dispatcher is gone without successful terminal receipt;preserve partial work')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_dispatcher_live=running,last_dispatch_status=prior.get('status') if prior else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            time.sleep(2)
        producer_path=HERE/'pipeline_receipts'/(RUN+'_search.json');producer=json.loads(producer_path.read_text())
        assert producer['status']=='producer_complete_independent_checks_and_original_review_pending' and sha(producer_path)==prior['terminal_search_receipt_sha256']
        assert len(producer['steps'])==2 and all(s['exit_code']==0 for s in producer['steps'])
        state.update(terminal_dispatch_receipt_sha256=sha(dispatch_path),terminal_producer_receipt_sha256=sha(producer_path))
        assert all(sha(HERE/n)==h for n,h in sources.items())
        command=[sys.executable,'-u','verify_gated_appearance_job.py','--run-id',RUN];stdout=logs/'checks.out.txt';stderr=logs/'checks.err.txt';then=time.perf_counter()
        with stdout.open('xb') as so,stderr.open('xb') as se:
            child=subprocess.Popen(command,cwd=HERE,env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2'),stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
            p=psutil.Process(child.pid);state.update(status='running_independent_gated_appearance_checks',current_step=dict(pid=p.pid,create_time=p.create_time(),command=p.cmdline()));dump(target,state);code=child.wait()
        state['completed_step']=dict(command=command,exit_code=code,seconds=time.perf_counter()-then,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));assert code==0,'Preserve failed independent checks;no automatic retry'
        checked=json.loads((HERE/'pipeline_receipts'/(RUN+'_checks.json')).read_text());assert checked['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending' and len(checked['completed_steps'])==4
        assert all(sha(HERE/n)==h for n,h in sources.items())
        state.update(status='independent_checks_complete_analysis_and_actual_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
        print(state['status'],flush=True)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
