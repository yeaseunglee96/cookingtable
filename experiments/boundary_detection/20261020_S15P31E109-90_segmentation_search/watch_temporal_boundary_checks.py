"""Wait for the original W57 only; run committed numeric checks without restart."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump

RUN='20261021_wave57_temporal_boundaries32'


def same_live(record):
    try:
        p=psutil.Process(record['pid'])
        if abs(p.create_time()-record['create_time'])>=.001:return False
        assert p.cmdline()==record['command'],'Never adopt a different process'
        return p.is_running()
    except psutil.NoSuchProcess:return False


def main():
    target=HERE/'pipeline_receipts'/(RUN+'_continuation.json')
    logs=HERE/'pipeline_receipts/w57_chain'
    assert not target.exists() and not logs.exists(),'No restart or overwritten evidence'
    launch_path=HERE/'pipeline_receipts'/(RUN+'_launch.json');launch=json.loads(launch_path.read_text())
    assert launch['status']=='original_producer_verified_live_not_complete'
    original={'producer':dict(pid=launch['producer_pid'],create_time=launch['producer_create_time'],command=launch['producer_command'])}
    if same_live(original['producer']):
        wrapper=psutil.Process(psutil.Process(launch['producer_pid']).ppid())
        assert 'run_temporal_boundary_search.py' in ' '.join(wrapper.cmdline())
        original['wrapper']=dict(pid=wrapper.pid,create_time=wrapper.create_time(),command=wrapper.cmdline())
    names=['watch_temporal_boundary_checks.py','verify_temporal_boundary_job.py','verify_temporal_boundary_curves.py',
        'verify_temporal_boundary_predictions.py','verify_temporal_boundary_selection.py','temporal_boundary_saved_model.py',
        'temporal_boundary_grid.py','temporal_boundary_inputs.py','temporal_boundary_banks.py','temporal_bin_features.py',
        'verify_calibrated_selection.py','verify_interval_matching.py']
    for name in names:
        relative=(HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    me=psutil.Process();start=time.perf_counter();logs.mkdir()
    state=dict(status='waiting_for_original_producer',started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        pid=me.pid,create_time=me.create_time(),command=me.cmdline(),original_processes=original,
        original_launch_sha256=sha(launch_path),source_hashes={n:sha(HERE/n) for n in names},
        agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);last=-1.;parent_path=HERE/'pipeline_receipts'/(RUN+'_search.json')
    try:
        while True:
            observed={name:same_live(record) for name,record in original.items()}
            try:parent=json.loads(parent_path.read_text());problem=None
            except (OSError,json.JSONDecodeError) as error:parent=None;problem=type(error).__name__
            if parent and parent['status']=='failed_preserve_partial':
                raise RuntimeError('Original producer failed: preserve partial outputs; no retry')
            if parent and parent['status']=='producer_complete_independent_checks_and_original_review_pending' and not any(observed.values()):
                assert len(parent['steps'])==3 and all(s['exit_code']==0 for s in parent['steps']);break
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_processes_live=observed,
                    last_receipt_status=parent.get('status') if parent else None,observation_problem=problem,seconds=elapsed)
                dump(target,state);last=elapsed
            time.sleep(2)  # Observation failure never starts another producer.
        assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
        state['terminal_producer_receipt_sha256']=sha(parent_path)
        command=[sys.executable,'-u',str(HERE/'verify_temporal_boundary_job.py'),'--run-id',RUN]
        stdout=logs/'checks.out.txt';stderr=logs/'checks.err.txt';then=time.perf_counter()
        with stdout.open('xb') as so,stderr.open('xb') as se:
            child=subprocess.Popen(command,cwd=HERE,env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2'),
                stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
            p=psutil.Process(child.pid)
            state.update(status='running_independent_checks',current_step=dict(command=command,pid=p.pid,create_time=p.create_time()))
            dump(target,state);code=child.wait()
        state['completed_step']=dict(command=command,exit_code=code,seconds=time.perf_counter()-then,
            stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr))
        assert code==0,'Preserve failed checks; no automatic retry'
        state.update(status='independent_checks_complete_analysis_and_actual_frame_review_pending',current_step=None,
            seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat())
        dump(target,state);print(state['status'],flush=True)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start)
        dump(target,state);raise


if __name__=='__main__':main()
