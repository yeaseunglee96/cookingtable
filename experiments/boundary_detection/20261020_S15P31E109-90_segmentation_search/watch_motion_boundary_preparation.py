"""Follow original native extraction,then committed replay and feature publication."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump


def live(record):
    try:
        p=psutil.Process(record['pid'])
        if abs(p.create_time()-record['create_time'])>=.001:return False
        assert p.cmdline()==record['command'],'Never adopt another process'
        return p.is_running()
    except psutil.NoSuchProcess:return False


def read_optional(path):
    try:return json.loads(path.read_text(encoding='utf-8')),None
    except (OSError,json.JSONDecodeError) as error:return None,type(error).__name__


def main():
    target=HERE/'pipeline_receipts/20261021_motion_boundary_preparation_chain_v1.json';assert not target.exists()
    launch_path=HERE/'pipeline_receipts/20261021_motion_boundary_native_v1_launch.json';launch=json.loads(launch_path.read_text())
    assert launch['status']=='original_native_feature_process_verified_live_not_complete'
    original=dict(native={k:launch[k] for k in ['pid','create_time','command']},
        wrapper=dict(pid=launch['wrapper_pid'],create_time=launch['wrapper_create_time'],command=launch['wrapper_command']))
    native_path=HERE/'pipeline_receipts/20261021_motion_boundary_native_v1.json'
    native,problem=read_optional(native_path)
    assert native and not problem and (any(live(r) for r in original.values()) or native['status']=='native_features_complete_independent_replay_pending')
    pilot_path=HERE/'diagnostics/20261021_motion_replay_pilot_v1/receipt.json';pilot=json.loads(pilot_path.read_text())
    assert pilot['status']=='passed_verifier_preparation_only' and pilot['original_gray_pairs_exact']==pilot['flow_arrays_exact']==pilot['serialized_descriptor_arrays_exact']==3
    assert pilot['native_protocol_sha256']==launch['native_protocol_sha256']
    assert all(sha(HERE/n)==h for n,h in pilot['source_hashes'].items())
    assert all(sha(pilot_path.parent/n)==h for n,h in pilot['outputs'].items())
    pilot_job_path=HERE/'pipeline_receipts/20261021_motion_replay_pilot_v1.json';pilot_job=json.loads(pilot_job_path.read_text())
    assert pilot_job['status']=='passed_verifier_preparation_only' and pilot_job['exit_code']==0
    for f in ['stdout','stderr']:assert sha(HERE/pilot_job[f])==pilot_job[f+'_sha256']
    names=['watch_motion_boundary_preparation.py','verify_motion_boundary_native.py','publish_motion_boundary_features.py',
        'motion_boundary_features.py','independent_motion_boundary_features.py','MOTION_BOUNDARY_FEATURE_PROTOCOL.md']
    for name in names:
        relative=(HERE/name).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before continuation'
    sources={n:sha(HERE/n) for n in names};me=psutil.Process();start=time.perf_counter()
    state=dict(status='waiting_for_original_native_features',started_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        pid=me.pid,create_time=me.create_time(),command=me.cmdline(),original_processes=original,original_launch_sha256=sha(launch_path),
        pilot_receipt_sha256=sha(pilot_path),pilot_actual_job_sha256=sha(pilot_job_path),source_hashes=sources,completed_steps=[],current_step=None,detector_metrics_computed=False,paid_calls=0)
    dump(target,state);last=-1.;missing=0
    try:
        while True:
            observed={n:live(r) for n,r in original.items()};native,problem=read_optional(native_path)
            if native and native['status']=='failed_preserve_partial':raise RuntimeError('Original native extraction failed;preserve evidence,no automatic restart')
            if native and native['status']=='native_features_complete_independent_replay_pending' and not any(observed.values()):
                assert native['exit_code']==0;break
            missing=missing+1 if not any(observed.values()) and native is not None else 0
            if missing>=3:raise RuntimeError('Original process handles are gone without successful terminal receipt;preserve partial extraction')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_processes_live=observed,last_native_status=native.get('status') if native else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            time.sleep(2)
        for f in ['stdout','stderr']:assert sha(HERE/native[f])==native[f+'_sha256']
        state['terminal_native_receipt_sha256']=sha(native_path)
        env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        for name,script,prefix in [('replay','verify_motion_boundary_native.py','motion_replay_v1'),('publish','publish_motion_boundary_features.py','motion_publish_v1')]:
            assert all(sha(HERE/n)==h for n,h in sources.items())
            command=[sys.executable,'-u',script];stdout=HERE/'pipeline_receipts'/(prefix+'_stdout.txt');stderr=HERE/'pipeline_receipts'/(prefix+'_stderr.txt');then=time.perf_counter()
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);step=dict(name=name,command=p.cmdline(),pid=p.pid,create_time=p.create_time(),stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix());state.update(status='running_'+name,current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));state['completed_steps'].append(step);dump(target,state);assert code==0,(name,'Preserve failed preparation;no automatic retry')
            if name=='replay':
                proof=HERE/'feature_sets/20261021_classical_motion_boundaries_v1/independent_validation.json';assert json.loads(proof.read_text())['status']=='passed_preparation_only'
                receipt=HERE/'pipeline_receipts/20261021_motion_boundary_replay_v1.json';assert not receipt.exists()
                replay_sources=['verify_motion_boundary_native.py','motion_boundary_features.py','independent_motion_boundary_features.py','MOTION_BOUNDARY_FEATURE_PROTOCOL.md']
                dump(receipt,dict(status='passed_preparation_only',completed_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=state['execution_code_commit'],
                    source_hashes={n:sha(HERE/n) for n in replay_sources},native_pipeline_receipt_sha256=sha(native_path),independent_validation_sha256=sha(proof),detector_metrics_computed=False,paid_calls=0,**step))
            print(json.dumps(dict(event='motion_preparation_step_complete',step=name)),flush=True)
        assert sha(native_path)==state['terminal_native_receipt_sha256'] and all(sha(HERE/n)==h for n,h in sources.items())
        guard=HERE/'feature_sets/20261021_classical_motion_boundaries_v1/publication_validation.json';assert json.loads(guard.read_text())['status']=='passed_preparation_only'
        state.update(status='classical_motion_feature_preparation_complete_no_detector_benchmark',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat(),feature_publication_sha256=sha(guard));dump(target,state)
        print(state['status'],flush=True)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
