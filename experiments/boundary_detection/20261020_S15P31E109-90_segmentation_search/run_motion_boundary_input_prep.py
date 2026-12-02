"""Actual committed exact-time bank tests/audit;no detector and no retry."""
from datetime import datetime,timezone
import os
import json
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump


def main():
    target=HERE/'pipeline_receipts/20261021_motion_boundary_input_prep_v1.json';assert not target.exists()
    names=['run_motion_boundary_input_prep.py','probe_motion_boundary_inputs.py','motion_boundary_inputs.py',
        'motion_temporal_features.py','temporal_boundary_inputs.py','temporal_boundary_banks.py',
        'test_temporal_boundary_banks.py','MOTION_BOUNDARY_INPUT_PROTOCOL.md','MOTION_TEMPORAL_ADAPTER_PROTOCOL.md',
        'motion_boundary_features.py','temporal_bin_features.py','test_temporal_bins.py','test_motion_temporal_features.py',
        'segment_template_energy.py','verify_temporal_bin_cache.py','query_score_archive.py','publish_motion_boundary_inputs.py']
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    native=HERE/'feature_sets/20261021_classical_motion_boundaries_v1/publication_validation.json'
    assert json.loads(native.read_text())['status']=='passed_preparation_only'
    me=psutil.Process();start=time.perf_counter();state=dict(status='starting',
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        started_utc=datetime.now(timezone.utc).isoformat(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        source_hashes={n:sha(HERE/n) for n in names},native_publication_sha256=sha(native),detector_metrics_computed=False,steps=[],current_step=None,paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for name,args in [('tests',['-m','unittest','test_temporal_bins','test_motion_temporal_features','test_temporal_boundary_banks','-v']),('probe',['-u','probe_motion_boundary_inputs.py'])]:
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            so=target.with_name('motion_inputs_v1_'+name+'.out.txt');se=target.with_name('motion_inputs_v1_'+name+'.err.txt');then=time.perf_counter();command=[sys.executable]+args
            with so.open('xb') as o,se.open('xb') as e:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=o,stderr=e,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);state.update(status='running',current_step=name,child_pid=p.pid,child_create_time=p.create_time(),child_command=p.cmdline());dump(target,state);code=child.wait()
            state['steps'].append(dict(name=name,command=command,exit_code=code,seconds=time.perf_counter()-then,
                stdout=so.relative_to(HERE).as_posix(),stderr=se.relative_to(HERE).as_posix(),stdout_sha256=sha(so),stderr_sha256=sha(se)));dump(target,state)
            assert code==0,(name,code,'Preserve failure;no automatic retry')
            print(name,'complete',flush=True)
        assert sha(native)==state['native_publication_sha256']
        state.update(status='passed_preparation_only',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
