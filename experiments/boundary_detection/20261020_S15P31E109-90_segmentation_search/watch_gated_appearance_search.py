"""Dispatch original W59 only after full gated appearance input publication;no retries."""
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
    target=HERE/'pipeline_receipts'/(RUN+'_dispatch.json');assert not target.exists()
    launch_path=HERE/'pipeline_receipts/20261021_gated_appearance_inputs_chain_v1_launch.json';launch=json.loads(launch_path.read_text())
    assert launch['status']=='original_gated_appearance_input_supervisor_verified_live'
    original={k:launch[k] for k in ['pid','create_time','command']}
    parent_path=HERE/'pipeline_receipts/20261021_gated_appearance_inputs_chain_v1.json';parent,problem=read_optional(parent_path)
    assert parent and not problem and (live(original) or parent['status']=='gated_appearance_input_preparation_complete_no_detector_benchmark')
    test_path=HERE/'pipeline_receipts/20261021_gated_appearance_grid_v1.json';tests=json.loads(test_path.read_text())
    assert tests['status']=='passed_grid_preparation_only' and tests['configurations']==6068
    assert all(sha(HERE/n)==h for n,h in tests['source_hashes'].items())
    names=['watch_gated_appearance_search.py', 'watch_motion_boundary_preparation.py', 'run_gated_appearance_search.py', 'gated_appearance_search.py', 'probe_gated_appearance_adapter.py', 'gated_appearance_model.py', 'gated_appearance_grid.py', 'config_gated_appearance_search.json', 'GATED_APPEARANCE_SEARCH_PROTOCOL.md', 'gated_appearance_inputs.py', 'gated_appearance_temporal.py', 'GATED_APPEARANCE_INPUT_PROTOCOL.md', 'motion_temporal_features.py', 'motion_boundary_features.py', 'temporal_boundary_inputs.py', 'temporal_bin_features.py', 'segment_template_energy.py', 'temporal_boundary_model.py', 'temporal_boundary_banks.py', 'border_change_model.py', 'event_profile_model.py', 'query_score_archive.py', 'relative_context.py', 'proposal_context.py', 'verify_calibrated_selection.py', 'search.py', '../20261019_label_frequency_benchmark/run.py', 'motion_boundary_grid.py', 'config_motion_boundary_search.json']
    for name in names:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit all source before dispatch'
    sources={n:sha(HERE/n) for n in names};me=psutil.Process();start=time.perf_counter()
    state=dict(status='waiting_for_verified_gated_appearance_inputs',started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        original_input_supervisor=original,original_input_launch_sha256=sha(launch_path),grid_preparation_sha256=sha(test_path),
        source_hashes=sources,detector_run_id=RUN,detector_benchmark_complete=False,paid_calls=0)
    dump(target,state);last=-1.;missing=0
    try:
        while True:
            running=live(original);parent,problem=read_optional(parent_path)
            if parent and parent['status']=='failed_preserve_partial':raise RuntimeError('Original input audit failed;do not bypass its publication gate')
            if parent and parent['status']=='gated_appearance_input_preparation_complete_no_detector_benchmark' and not running:
                assert len(parent['completed_steps'])==2 and all(s['exit_code']==0 for s in parent['completed_steps']);break
            missing=missing+1 if not running else 0
            if missing>=3:raise RuntimeError('Original input supervisor is gone without successful publication;preserve partial work')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_input_supervisor_live=running,last_input_status=parent.get('status') if parent else None,observation_problem=problem,seconds=elapsed);dump(target,state);last=elapsed
            time.sleep(2)
        guard=HERE/'diagnostics/20261021_gated_appearance_inputs_v1/preparation_publication_validation.json'
        assert sha(guard)==parent['input_publication_sha256'] and json.loads(guard.read_text())['status']=='passed_preparation_only'
        assert all(sha(HERE/n)==h for n,h in sources.items())
        state.update(completed_input_chain_sha256=sha(parent_path),input_publication_sha256=sha(guard))
        command=[sys.executable,'-u','run_gated_appearance_search.py'];stdout=HERE/'pipeline_receipts'/(RUN+'_dispatch.out.txt');stderr=HERE/'pipeline_receipts'/(RUN+'_dispatch.err.txt')
        assert max(len(str(stdout)),len(str(stderr)))<250
        search_path=HERE/'pipeline_receipts'/(RUN+'_search.json');producer_launch=HERE/'pipeline_receipts'/(RUN+'_launch.json');assert not search_path.exists() and not producer_launch.exists()
        then=time.perf_counter()
        with stdout.open('xb') as so,stderr.open('xb') as se:
            child=subprocess.Popen(command,cwd=HERE,env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2'),stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
            wrapper=psutil.Process(child.pid);record=dict(pid=wrapper.pid,create_time=wrapper.create_time(),command=wrapper.cmdline())
            state.update(status='running_original_gated_appearance_search',search_wrapper=record);dump(target,state);last=-1.
            while child.poll() is None:
                observed,problem=read_optional(search_path)
                protocol_path=HERE/'runs'/RUN/'protocol.json'
                if observed and observed.get('current_step')=='producer' and len(observed['steps'])==1 and protocol_path.exists() and not producer_launch.exists():
                    try:
                        p=psutil.Process(observed['pid'])
                        assert abs(p.create_time()-observed['process_create_time'])<.001 and p.cmdline()==observed['command'] and p.ppid()==wrapper.pid
                        for step in observed['steps']:
                            assert step['exit_code']==0
                            for f in ['stdout','stderr']:assert sha(HERE/step[f])==step[f+'_sha256']
                        protocol,protocol_problem=read_optional(protocol_path)
                        if protocol and not protocol_problem:
                            dump(producer_launch,dict(status='original_producer_verified_live_not_complete',observed_utc=datetime.now(timezone.utc).isoformat(),
                                execution_code_commit=observed['execution_code_commit'],source_hashes=observed['source_hashes'],producer_pid=p.pid,producer_create_time=p.create_time(),producer_command=p.cmdline(),
                                wrapper_pid=wrapper.pid,wrapper_create_time=wrapper.create_time(),wrapper_command=wrapper.cmdline(),closed_prelaunch_steps=observed['steps'],
                                adapter_receipt_sha256=sha(HERE/'diagnostics/20261021_gated_appearance_adapter_v1/receipt.json'),protocol_sha256=sha(protocol_path),paid_calls=0))
                    except psutil.NoSuchProcess:pass
                elapsed=time.perf_counter()-then
                if elapsed-last>=15:
                    state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),search_wrapper_live=live(record),search_status=observed.get('status') if observed else None,
                        search_step=observed.get('current_step') if observed else None,observation_problem=problem,producer_launch_recorded=producer_launch.exists());dump(target,state);last=elapsed
                time.sleep(1)
            code=child.wait()
        state['completed_step']=dict(command=command,exit_code=code,seconds=time.perf_counter()-then,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr))
        assert code==0,'Preserve failed original adapter/search;no automatic retry'
        actual=json.loads(search_path.read_text());assert actual['status']=='producer_complete_independent_checks_and_original_review_pending' and len(actual['steps'])==2 and all(s['exit_code']==0 for s in actual['steps'])
        assert producer_launch.exists() and all(sha(HERE/n)==h for n,h in sources.items())
        state.update(status='producer_complete_independent_validation_and_scene_review_pending',seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat(),terminal_search_receipt_sha256=sha(search_path));dump(target,state)
        print(state['status'],flush=True)
    except BaseException as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
