"""Actual immutable logs for projected-tile feature derivation and independent verification."""
import os
import subprocess
import sys
import time
from datetime import datetime,timezone
from search import HERE,ROOT,dump,sha


def main():
    target=HERE/'pipeline_receipts/20261020_projected_tile_prep.json'
    assert not target.exists(),'Preserve prior attempts;no overwrite'
    sources=['projected_tile_states.py','test_projected_tile_states.py','PROJECTED_TILE_STATE_PROTOCOL.md','derive_projected_tile_states.py','verify_projected_tile_states.py','run_projected_tile_prep.py']
    for n in sources:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before execution'
    start=time.perf_counter();state=dict(status='starting',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),started_utc=datetime.now(timezone.utc).isoformat(),source_hashes={n:sha(HERE/n) for n in sources},steps=[],paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    try:
        for name,args in [('tests',['-m','unittest','test_projected_tile_states','-v']),('derive',['-u','derive_projected_tile_states.py']),('verify',['-u','verify_projected_tile_states.py'])]:
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            stdout=target.with_name('20261020_projected_tile_'+name+'_stdout.txt');stderr=target.with_name('20261020_projected_tile_'+name+'_stderr.txt');then=time.perf_counter();command=[sys.executable]+args
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                state.update(status='running',current_step=name,pid=child.pid,command=command);dump(target,state);code=child.wait()
            state['steps'].append(dict(name=name,command=command,exit_code=code,seconds=time.perf_counter()-then,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),stdout_sha256=sha(stdout),stderr_sha256=sha(stderr)));dump(target,state)
            assert code==0,(name,code)
        state.update(status='passed_preparation_only',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
        print(state['status'],flush=True)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
