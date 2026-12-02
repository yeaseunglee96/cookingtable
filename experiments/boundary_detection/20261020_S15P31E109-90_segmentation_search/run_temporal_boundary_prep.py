"""Actual committed exact-time bank tests/audit;no detector and no retry."""
from datetime import datetime,timezone
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump


def main():
    target=HERE/'pipeline_receipts/20261021_temporal_boundary_prep.json';assert not target.exists()
    names=['run_temporal_boundary_prep.py','probe_temporal_boundary_inputs.py','temporal_boundary_inputs.py',
        'temporal_boundary_banks.py','test_temporal_boundary_banks.py','TEMPORAL_BOUNDARY_PROTOCOL.md',
        'temporal_bin_features.py','test_temporal_bins.py','segment_template_energy.py','verify_temporal_bin_cache.py',
        'publish_temporal_boundary_preparation.py']
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    me=psutil.Process();start=time.perf_counter();state=dict(status='starting',
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        started_utc=datetime.now(timezone.utc).isoformat(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        source_hashes={n:sha(HERE/n) for n in names},steps=[],current_step=None,paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for name,args in [('tests',['-m','unittest','test_temporal_bins','test_temporal_boundary_banks','-v']),('probe',['-u','probe_temporal_boundary_inputs.py'])]:
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            so=target.with_name('temporal_boundary_'+name+'.out.txt');se=target.with_name('temporal_boundary_'+name+'.err.txt');then=time.perf_counter();command=[sys.executable]+args
            with so.open('xb') as o,se.open('xb') as e:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=o,stderr=e,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);state.update(status='running',current_step=name,child_pid=p.pid,child_create_time=p.create_time(),child_command=p.cmdline());dump(target,state);code=child.wait()
            state['steps'].append(dict(name=name,command=command,exit_code=code,seconds=time.perf_counter()-then,
                stdout=so.relative_to(HERE).as_posix(),stderr=se.relative_to(HERE).as_posix(),stdout_sha256=sha(so),stderr_sha256=sha(se)));dump(target,state)
            assert code==0,(name,code,'Preserve failure;no automatic retry')
            print(name,'complete',flush=True)
        state.update(status='passed_preparation_only',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
