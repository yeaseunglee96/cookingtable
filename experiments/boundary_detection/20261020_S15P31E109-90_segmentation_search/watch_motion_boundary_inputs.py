"""Wait for original full motion publication,then audit exact-time boundary inputs."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump
from watch_motion_boundary_preparation import live,read_optional


def main():
    target=HERE/'pipeline_receipts/20261021_motion_boundary_inputs_chain_v1.json';assert not target.exists()
    launch_path=HERE/'pipeline_receipts/20261021_motion_boundary_preparation_chain_v1_launch.json';launch=json.loads(launch_path.read_text())
    assert launch['status']=='original_motion_preparation_supervisor_verified_live'
    original={k:launch[k] for k in ['pid','create_time','command']}
    parent_path=HERE/'pipeline_receipts/20261021_motion_boundary_preparation_chain_v1.json';parent,problem=read_optional(parent_path)
    assert parent and not problem and (live(original) or parent['status']=='classical_motion_feature_preparation_complete_no_detector_benchmark')
    names=['watch_motion_boundary_inputs.py','watch_motion_boundary_preparation.py','run_motion_boundary_input_prep.py',
        'probe_motion_boundary_inputs.py','publish_motion_boundary_inputs.py','motion_boundary_inputs.py',
        'motion_temporal_features.py','temporal_boundary_inputs.py','temporal_boundary_banks.py',
        'test_temporal_boundary_banks.py','MOTION_BOUNDARY_INPUT_PROTOCOL.md','MOTION_TEMPORAL_ADAPTER_PROTOCOL.md',
        'motion_boundary_features.py','temporal_bin_features.py','test_temporal_bins.py','test_motion_temporal_features.py',
        'segment_template_energy.py','verify_temporal_bin_cache.py','query_score_archive.py']
    for name in names:
        relative=(HERE/name).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before continuation'
    me=psutil.Process();start=time.perf_counter();sources={n:sha(HERE/n) for n in names}
    state=dict(status='waiting_for_original_full_motion_feature_publication',started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        original_feature_supervisor=original,original_feature_launch_sha256=sha(launch_path),source_hashes=sources,
        completed_steps=[],current_step=None,detector_metrics_computed=False,paid_calls=0)
    dump(target,state);last=-1.;missing=0
    try:
        while True:
            running=live(original);parent,problem=read_optional(parent_path)
            if parent and parent['status']=='failed_preserve_partial':raise RuntimeError('Original motion preparation failed;do not bypass native publication')
            if parent and parent['status']=='classical_motion_feature_preparation_complete_no_detector_benchmark' and not running:
                assert len(parent['completed_steps'])==2 and all(s['exit_code']==0 for s in parent['completed_steps']);break
            missing=missing+1 if not running and parent is not None else 0
            if missing>=3:raise RuntimeError('Original feature supervisor handle is gone without successful publication;preserve partial work')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_feature_supervisor_live=running,
                    last_feature_status=parent.get('status') if parent else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            time.sleep(2)
        guard=HERE/'feature_sets/20261021_classical_motion_boundaries_v1/publication_validation.json'
        assert sha(guard)==parent['feature_publication_sha256'] and json.loads(guard.read_text())['status']=='passed_preparation_only'
        state.update(completed_feature_chain_sha256=sha(parent_path),native_publication_sha256=sha(guard))
        env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        for name,script in [('prep','run_motion_boundary_input_prep.py'),('publish','publish_motion_boundary_inputs.py')]:
            assert all(sha(HERE/n)==h for n,h in sources.items())
            stdout=HERE/'pipeline_receipts'/('motion_inputs_chain_v1_'+name+'_stdout.txt');stderr=HERE/'pipeline_receipts'/('motion_inputs_chain_v1_'+name+'_stderr.txt')
            assert max(len(str(stdout)),len(str(stderr)))<250
            command=[sys.executable,'-u',script];then=time.perf_counter()
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);step=dict(name=name,command=p.cmdline(),pid=p.pid,create_time=p.create_time(),stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix());state.update(status='running_'+name,current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));state['completed_steps'].append(step);dump(target,state);assert code==0,(name,'Preserve failure;no automatic retry')
            print(json.dumps(dict(event='motion_input_preparation_step_complete',step=name)),flush=True)
        publication=HERE/'diagnostics/20261021_motion_boundary_inputs_v1/preparation_publication_validation.json'
        assert json.loads(publication.read_text())['status']=='passed_preparation_only' and sha(guard)==state['native_publication_sha256']
        state.update(status='motion_boundary_input_preparation_complete_no_detector_benchmark',current_step=None,
            completed_utc=datetime.now(timezone.utc).isoformat(),seconds=time.perf_counter()-start,input_publication_sha256=sha(publication));dump(target,state)
        print(state['status'],flush=True)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
