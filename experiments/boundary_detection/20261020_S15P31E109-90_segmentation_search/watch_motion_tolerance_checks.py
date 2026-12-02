"""Continue exact original W58 tolerance producer into two independent checks once."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump
from multiscale_fusion_sources import source_names
from watch_motion_boundary_preparation import live,read_optional


def main():
    base=HERE/'pipeline_receipts';target=base/'20261021_w58_tolerance_checks_continuation_v1.json';logs=base/'w58_tol_checks';assert not target.exists() and not logs.exists()
    launch_path=base/'20261021_w58_tolerance_selection_launch_v1.json';launch=json.loads(launch_path.read_text(encoding='utf-8'));assert launch['status']=='original_motion_tolerance_selection_wrapper_verified_live'
    original={k:launch[k] for k in ['pid','create_time','command']};parent_path=base/'20261021_w58_tolerance_selection_v1.json';parent,problem=read_optional(parent_path)
    assert parent and not problem and parent['source_hashes']==launch['source_hashes'] and (live(original) or parent['status']=='producer_complete_independent_checks_and_scene_review_pending')
    names=source_names('watch_motion_tolerance_checks.py','run_motion_tolerance_selection.py','reselect_motion_tolerances.py','verify_motion_tolerance_selected_matching.py','verify_motion_tolerance_selection.py','MOTION_TOLERANCE_SELECTION_PROTOCOL.md')
    for n in names:
        rel=(HERE/n).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+rel],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',rel],cwd=ROOT).strip()
    me=psutil.Process();start=time.perf_counter();sources={n:sha(HERE/n) for n in names};logs.mkdir()
    state=dict(status='waiting_for_original_motion_tolerance_selection',started_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),original_wrapper=original,original_launch_sha256=sha(launch_path),source_hashes=sources,completed_steps=[],current_step=None,actual_scene_review_complete=False,paid_calls=0)
    dump(target,state);missing=0;last=-1.
    try:
        while True:
            running=live(original);parent,problem=read_optional(parent_path)
            if parent and parent['status']=='failed_preserve_partial_selection':raise RuntimeError('Original tolerance producer failed;no automatic retry')
            if parent and parent['status']=='producer_complete_independent_checks_and_scene_review_pending' and not running:break
            missing=missing+1 if not running else 0
            if missing>=3:raise RuntimeError('Original wrapper gone without successful terminal receipt;preserve partial work')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_wrapper_live=running,last_parent_status=parent.get('status') if parent else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            time.sleep(2)
        assert parent['exit_code']==0 and parent['source_hashes']==launch['source_hashes']
        for f in ['stdout','stderr']:assert sha(HERE/parent[f])==parent[f+'_sha256']
        assert all(sha(HERE/n)==h for n,h in parent['source_hashes'].items());state['terminal_parent_receipt_sha256']=sha(parent_path)
        env=dict(os.environ,PYTHONUTF8='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
        for i,script in enumerate(['verify_motion_tolerance_selected_matching.py','verify_motion_tolerance_selection.py'],1):
            assert all(sha(HERE/n)==h for n,h in sources.items());command=[sys.executable,'-u',script];so=logs/(str(i)+'.out.txt');se=logs/(str(i)+'.err.txt');then=time.perf_counter()
            with so.open('xb') as out,se.open('xb') as err:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);step=dict(name=script,command=command,pid=p.pid,create_time=p.create_time(),stdout=so.relative_to(HERE).as_posix(),stderr=se.relative_to(HERE).as_posix());state.update(status='running_independent_tolerance_checks',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(so),stderr_sha256=sha(se));state['completed_steps'].append(step);dump(target,state);assert code==0,'Preserve check failure;no automatic retry'
        assert all(sha(HERE/n)==h for n,h in sources.items()) and sha(parent_path)==state['terminal_parent_receipt_sha256']
        state.update(status='independent_tolerance_checks_complete_actual_scene_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
