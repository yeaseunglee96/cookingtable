"""Immutable actual W59 adapter and producer execution logs;grid preparation separately verified."""
import os
import psutil
import subprocess
import sys
import time
from datetime import datetime,timezone
from search import HERE,ROOT,dump,sha


def main():
    run='20261021_wave59_gated_appearance32';target=HERE/'pipeline_receipts'/(run+'_search.json');assert not target.exists()
    names=['run_gated_appearance_search.py', 'gated_appearance_search.py', 'probe_gated_appearance_adapter.py', 'gated_appearance_model.py', 'gated_appearance_grid.py', 'config_gated_appearance_search.json', 'GATED_APPEARANCE_SEARCH_PROTOCOL.md', 'gated_appearance_inputs.py', 'gated_appearance_temporal.py', 'GATED_APPEARANCE_INPUT_PROTOCOL.md', 'motion_temporal_features.py', 'motion_boundary_features.py', 'temporal_boundary_inputs.py', 'temporal_bin_features.py', 'segment_template_energy.py', 'temporal_boundary_model.py', 'temporal_boundary_banks.py', 'border_change_model.py', 'event_profile_model.py', 'query_score_archive.py', 'relative_context.py', 'proposal_context.py', 'verify_calibrated_selection.py', 'search.py', '../20261019_label_frequency_benchmark/run.py']
    for n in names:
        relative=(HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before execution'
    grid=HERE/'pipeline_receipts/20261021_gated_appearance_grid_v1.json'
    import json
    checked=json.loads(grid.read_text(encoding='utf-8'));assert checked['status']=='passed_grid_preparation_only' and checked['configurations']==6068
    assert all(sha(HERE/n)==h for n,h in checked['source_hashes'].items())
    prepared=HERE/'diagnostics/20261021_gated_appearance_inputs_v1/preparation_publication_validation.json'
    assert json.loads(prepared.read_text(encoding='utf-8'))['status']=='passed_preparation_only'
    start=time.perf_counter();state=dict(status='starting',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in names},started_utc=datetime.now(timezone.utc).isoformat(),grid_preparation_sha256=sha(grid),input_preparation_sha256=sha(prepared),steps=[],paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        jobs=[('adapter',['-u','probe_gated_appearance_adapter.py']),('producer',['-u','gated_appearance_search.py','--run-id',run])]
        for name,args in jobs:
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            stdout=target.with_name('w59_'+name+'_stdout.txt');stderr=target.with_name('w59_'+name+'_stderr.txt');then=time.perf_counter();command=[sys.executable]+args
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                state.update(status='running',current_step=name,pid=child.pid,process_create_time=psutil.Process(child.pid).create_time(),command=command);dump(target,state);code=child.wait()
            step=dict(name=name,command=command,exit_code=code,seconds=time.perf_counter()-then,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr))
            state['steps'].append(step);dump(target,state);assert code==0,(name,code)
            print(name,'complete',flush=True)
        state.update(status='producer_complete_independent_checks_and_original_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
