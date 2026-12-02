"""Immutable actual W56 tests,adapter and producer execution logs."""
import os
import subprocess
import sys
import time
from datetime import datetime,timezone
from search import HERE,ROOT,dump,sha


def main():
    run='20261021_wave56_projected_paths32';target=HERE/'pipeline_receipts'/(run+'_search.json');assert not target.exists()
    names=['segment_template_energy.py','ordered_segment_energy.py','projected_path_model.py','projected_path_grid.py','projected_segment_inputs.py','segment_path_model.py','segment_path_fast.py','projected_path_search.py','config_projected_path_search.json','PROJECTED_PATH_SEARCH_PROTOCOL.md','test_segment_path_grid.py','test_segment_path_fast.py','probe_projected_path_adapter.py','run_projected_path_search.py']
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before execution'
    start=time.perf_counter();state=dict(status='starting',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes={n:sha(HERE/n) for n in names},started_utc=datetime.now(timezone.utc).isoformat(),steps=[],paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        jobs=[('tests',['-m','unittest','test_segment_templates','test_ordered_segments','test_segment_path_fast','test_segment_path_grid','-v']),('adapter',['-u','probe_projected_path_adapter.py']),('producer',['-u','projected_path_search.py','--run-id',run])]
        for name,args in jobs:
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            stdout=target.with_name('w56_'+name+'_stdout.txt');stderr=target.with_name('w56_'+name+'_stderr.txt');then=time.perf_counter();command=[sys.executable]+args
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                state.update(status='running',current_step=name,pid=child.pid,command=command);dump(target,state);code=child.wait()
            step=dict(name=name,command=command,exit_code=code,seconds=time.perf_counter()-then,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr))
            state['steps'].append(step);dump(target,state);assert code==0,(name,code)
            print(name,'complete',flush=True)
        state.update(status='producer_complete_independent_checks_and_original_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
