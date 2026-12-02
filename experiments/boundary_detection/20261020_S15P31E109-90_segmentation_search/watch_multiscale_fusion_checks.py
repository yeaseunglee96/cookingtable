"""Wait for exact W60 wrapper,then independent checks of the original run."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump
from watch_motion_boundary_preparation import live,read_optional
from multiscale_fusion_sources import source_names

RUN='20261021_wave60_multiscale_fusion32'


def main():
    target=HERE/'pipeline_receipts'/(RUN+'_continuation.json');assert not target.exists()
    launch_path=HERE/'pipeline_receipts'/(RUN+'_launch.json');launch=json.loads(launch_path.read_text())
    assert launch['status']=='original_producer_verified_live_not_complete'
    original=dict(pid=launch['wrapper_pid'],create_time=launch['wrapper_create_time'],command=launch['wrapper_command'])
    wrapper_path=HERE/'pipeline_receipts'/(RUN+'_search.json');prior,problem=read_optional(wrapper_path)
    assert prior and not problem and (live(original) or prior['status']=='producer_complete_independent_checks_and_original_review_pending')
    assert prior['source_hashes']==launch['source_hashes'] and len(launch['closed_prelaunch_steps'])==1
    assert prior['steps'][:1]==launch['closed_prelaunch_steps'] and all(sha(HERE/n)==h for n,h in launch['source_hashes'].items())
    logs=HERE/'pipeline_receipts/w60_chain';assert not logs.exists()
    names=source_names('watch_multiscale_fusion_checks.py','verify_multiscale_fusion_job.py','verify_multiscale_fusion_curves.py','verify_multiscale_fusion_predictions.py','verify_multiscale_fusion_selection.py','verify_interval_matching.py','config_multiscale_fusion_search.json','config_gated_appearance_search.json','MULTISCALE_FUSION_SEARCH_PROTOCOL.md','MULTISCALE_FUSION_ADAPTER_PROTOCOL.md','MULTISCALE_SCORE_FUSION_PROTOCOL.md')
    for name in names:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit check source before waiting'
    me=psutil.Process();start=time.perf_counter();sources={n:sha(HERE/n) for n in names};logs.mkdir()
    state=dict(status='waiting_for_original_multiscale_fusion_search_wrapper',started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        original_wrapper=original,original_wrapper_launch_sha256=sha(launch_path),source_hashes=sources,agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);last=-1.;missing=0
    try:
        while True:
            running=live(original);prior,problem=read_optional(wrapper_path)
            if prior and prior['status']=='failed_preserve_partial':raise RuntimeError('Original W60 wrapper/search failed;do not restart or bypass it')
            if prior and prior['status']=='producer_complete_independent_checks_and_original_review_pending' and not running:
                assert len(prior['steps'])==2 and all(step['exit_code']==0 for step in prior['steps']);break
            missing=missing+1 if not running else 0
            if missing>=3:raise RuntimeError('Original wrapper is gone without successful terminal receipt;preserve partial work')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_wrapper_live=running,last_wrapper_status=prior.get('status') if prior else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            time.sleep(2)
        producer_path=HERE/'pipeline_receipts'/(RUN+'_search.json');producer=json.loads(producer_path.read_text())
        assert producer['status']=='producer_complete_independent_checks_and_original_review_pending' and producer['source_hashes']==launch['source_hashes']
        assert producer['steps'][:1]==launch['closed_prelaunch_steps'] and all(sha(HERE/n)==h for n,h in producer['source_hashes'].items())
        for step in producer['steps']:
            for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
        assert len(producer['steps'])==2 and all(s['exit_code']==0 for s in producer['steps'])
        state.update(terminal_wrapper_receipt_sha256=sha(wrapper_path),terminal_producer_receipt_sha256=sha(producer_path))
        assert all(sha(HERE/n)==h for n,h in sources.items())
        command=[sys.executable,'-u','verify_multiscale_fusion_job.py','--run-id',RUN];stdout=logs/'checks.out.txt';stderr=logs/'checks.err.txt';then=time.perf_counter()
        with stdout.open('xb') as so,stderr.open('xb') as se:
            child=subprocess.Popen(command,cwd=HERE,env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2'),stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
            p=psutil.Process(child.pid);state.update(status='running_independent_multiscale_fusion_checks',current_step=dict(pid=p.pid,create_time=p.create_time(),command=p.cmdline()));dump(target,state);code=child.wait()
        state['completed_step']=dict(command=command,exit_code=code,seconds=time.perf_counter()-then,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));assert code==0,'Preserve failed independent checks;no automatic retry'
        checked=json.loads((HERE/'pipeline_receipts'/(RUN+'_checks.json')).read_text());assert checked['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending' and len(checked['completed_steps'])==4
        assert all(sha(HERE/n)==h for n,h in sources.items()) and sha(producer_path)==state['terminal_producer_receipt_sha256']
        state.update(status='independent_checks_complete_analysis_and_actual_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
        print(state['status'],flush=True)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
