"""Actual immutable logs for score-case unit checks and numerical preparation."""
import os
import subprocess
import sys
import time
from datetime import datetime,timezone
from search import HERE,ROOT,dump,sha


def main():
    target=HERE/'pipeline_receipts/20261020_score_case_prep.json'
    assert not target.exists(),'Preserve prior attempts;no overwrite'
    sources=['config_score_case_prep.json','SCORE_CASE_PROTOCOL.md','score_case_features.py','score_case_neighbors.py','score_case_inputs.py','test_score_cases.py','probe_score_cases.py','run_score_case_prep.py']
    for n in sources:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before execution'
    start=time.perf_counter();state=dict(status='starting',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),started_utc=datetime.now(timezone.utc).isoformat(),source_hashes={n:sha(HERE/n) for n in sources},steps=[],paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for name,args in [('tests',['-m','unittest','test_score_cases','-v']),('probe',['-u','probe_score_cases.py'])]:
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            stdout=target.with_name('20261020_score_case_'+name+'_stdout.txt');stderr=target.with_name('20261020_score_case_'+name+'_stderr.txt');then=time.perf_counter();command=[sys.executable]+args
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
