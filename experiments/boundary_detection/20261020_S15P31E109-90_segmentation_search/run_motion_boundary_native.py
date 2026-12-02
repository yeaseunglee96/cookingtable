"""Immutable actual native motion-feature extraction logs;never restart on timeout."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump


def main():
    target=HERE/'pipeline_receipts/20261021_motion_boundary_native_v1.json';assert not target.exists()
    names=['run_motion_boundary_native.py','extract_motion_boundaries.py','motion_boundary_features.py','independent_motion_boundary_features.py','test_motion_boundary_features.py','MOTION_BOUNDARY_FEATURE_PROTOCOL.md']
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    kernel=HERE/'pipeline_receipts/20261021_motion_boundary_kernel_v1.json';r=json.loads(kernel.read_text());assert r['status']=='passed_preparation_only' and r['exit_code']==0
    assert all(sha(HERE/n)==h for n,h in r['source_hashes'].items())
    stdout=HERE/'pipeline_receipts/motion_native_v1_stdout.txt';stderr=HERE/'pipeline_receipts/motion_native_v1_stderr.txt';start=time.perf_counter();me=psutil.Process()
    state=dict(status='starting',started_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        wrapper_pid=me.pid,wrapper_create_time=me.create_time(),wrapper_command=me.cmdline(),source_hashes={n:sha(HERE/n) for n in names},kernel_receipt_sha256=sha(kernel),
        feature_set='20261021_classical_motion_boundaries_v1',detector_metrics_computed=False,paid_calls=0)
    dump(target,state);command=[sys.executable,'-u','extract_motion_boundaries.py']
    try:
        with stdout.open('xb') as so,stderr.open('xb') as se:
            child=subprocess.Popen(command,cwd=HERE,env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2'),stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
            p=psutil.Process(child.pid);state.update(status='native_features_running_independent_replay_and_publication_pending',pid=p.pid,create_time=p.create_time(),command=p.cmdline());dump(target,state);code=child.wait()
        state.update(exit_code=code,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));assert code==0,'Preserve failed native preparation;no automatic retry'
        assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
        state.update(status='native_features_complete_independent_replay_pending',completed_utc=datetime.now(timezone.utc).isoformat(),seconds=time.perf_counter()-start);dump(target,state)
        print(state['status'],flush=True)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
