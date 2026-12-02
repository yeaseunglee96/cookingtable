"""Wait for the exact original W55 processes,then verify/analyze without restart."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump

RUN='20261020_wave55_segment_paths32'


def same_live(record):
    try:
        p=psutil.Process(record['pid'])
        if abs(p.create_time()-record['create_time'])>=.001:return False
        assert p.cmdline()==record['command'],'Do not adopt a different process command'
        return p.is_running()
    except psutil.NoSuchProcess:return False


def plan():
    return [('checks','verify_segment_path_job.py',['--run-id',RUN]),
        ('post','postprocess_segment_paths.py',['--run-id',RUN]),
        ('inventory','inventory_segment_path_review.py',[RUN,'--prior','20261020_wave54_score_cases32'])]


def main():
    target=HERE/'pipeline_receipts'/(RUN+'_continuation.json');logs=HERE/'pipeline_receipts/w55_chain'
    assert not target.exists() and not logs.exists(),'No automatic continuation restart or overwrite'
    launch_path=HERE/'pipeline_receipts'/(RUN+'_launch.json');launch=json.loads(launch_path.read_text())
    parent_path=HERE/'pipeline_receipts'/(RUN+'_search.json');folder=HERE/'runs'/RUN
    assert sha(folder/'protocol.json')==launch['protocol_sha256']
    assert not (HERE/'pipeline_receipts'/(RUN+'_checks.json')).exists() and not (HERE/'pipeline_receipts'/(RUN+'_post.json')).exists()
    names=['watch_segment_path_pipeline.py','verify_segment_path_job.py','postprocess_segment_paths.py','inventory_segment_path_review.py',
        'verify_segment_energy_tables.py','verify_segment_path_predictions.py','verify_segment_path_selection.py','independent_segment_costs.py']
    for name in names:
        relative=(HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    me=psutil.Process();start=time.perf_counter();logs.mkdir()
    state=dict(status='waiting_for_original_producer',started_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        pid=me.pid,create_time=me.create_time(),command=me.cmdline(),original_launch_sha256=sha(launch_path),source_hashes={n:sha(HERE/n) for n in names},completed_steps=[],current_step=None,
        original_processes=launch['processes'],agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);last=-1.
    try:
        while True:
            observed={name:same_live(record) for name,record in launch['processes'].items()}
            try:parent=json.loads(parent_path.read_text());problem=None
            except (OSError,json.JSONDecodeError) as error:parent=None;problem=type(error).__name__
            if parent and parent['status']=='failed_preserve_partial':raise RuntimeError('Original producer failed;preserve its partial outputs,do not restart')
            if parent and parent['status']=='producer_complete_independent_checks_and_original_review_pending' and not any(observed.values()):
                assert len(parent['steps'])==3 and all(s['exit_code']==0 for s in parent['steps']);break
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_processes_live=observed,last_receipt_status=parent.get('status') if parent else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            # A stale/missing status or transient observation error never restarts work.
            time.sleep(2)
        state['terminal_producer_receipt_sha256']=sha(parent_path);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        for i,(name,script,args) in enumerate(plan(),1):
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            command=[sys.executable,'-u',str(HERE/script)]+args;stdout=logs/(str(i)+'.out.txt');stderr=logs/(str(i)+'.err.txt');then=time.perf_counter()
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);step=dict(name=name,command=command,pid=p.pid,create_time=p.create_time(),stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix())
                state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));state['completed_steps'].append(step);dump(target,state)
            assert code==0,(name,code,'Preserve failed step;no automatic retry')
            print(json.dumps(dict(event='w55_continuation_step_complete',step=name)),flush=True)
        state.update(status='automatic_analysis_complete_actual_agent_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
