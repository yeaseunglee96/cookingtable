"""Launch exactly one committed W53 producer;preserve live/terminal receipts."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump


def main(run):
    assert Path(run).name==run and run not in ['.','..']
    out=HERE/'runs'/run;target=HERE/'pipeline_receipts'/(run+'_search.json')
    stdout=HERE/'pipeline_receipts'/'w53_search.out.txt';stderr=HERE/'pipeline_receipts'/'w53_search.err.txt'
    assert not any(p.exists() for p in [out,target,stdout,stderr]),'No automatic restart/overwrite'
    adapter_path=HERE/'diagnostics/20261020_reciprocal_adapter_v1/receipt.json';checked=json.loads(adapter_path.read_text())
    assert checked['status']=='passed' and checked['frozen_control_arrays_exact']==64
    assert all(sha(HERE/n)==h for n,h in checked['source_hashes'].items())
    names=['launch_reciprocal_search.py','reciprocal_profile_search.py','reciprocal_profile_model.py','reciprocal_profile_scores.py','config_reciprocal_profiles.json',
        'RECIPROCAL_SEARCH_PROTOCOL.md','search.py','query_score_archive.py','border_change_model.py','joint_profile_model.py',
        'content_profile_model.py','directed_profile_model.py','event_profile_model.py','context_neighbor_pool.py','activity_fusion.py','relative_context.py','proposal_context.py']
    sources={n:sha(HERE/n) for n in names}
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before execution'
    parent=psutil.Process();command=[sys.executable,'-u',str(HERE/'reciprocal_profile_search.py'),'--run-id',run];start=time.perf_counter()
    state=dict(status='starting',started_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        parent_pid=parent.pid,parent_create_time=parent.create_time(),parent_command=parent.cmdline(),source_hashes=sources,
        adapter_validation_sha256=sha(adapter_path),command=command,stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix(),paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        with stdout.open('xb') as sout,stderr.open('xb') as serr:
            child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=sout,stderr=serr,creationflags=subprocess.CREATE_NO_WINDOW)
            live=psutil.Process(child.pid);state.update(status='running',pid=child.pid,create_time=live.create_time(),child_command=live.cmdline());dump(target,state)
            code=child.wait()
        state.update(exit_code=code,seconds=time.perf_counter()-start,stdout_sha256=sha(stdout),stderr_sha256=sha(stderr),completed_utc=datetime.now(timezone.utc).isoformat())
        assert code==0,('Producer failed;preserve partial outputs;no restart',code)
        assert all(sha(HERE/n)==h for n,h in sources.items())
        state.update(status='producer_complete_independent_checks_and_original_review_pending');dump(target,state)
        print(json.dumps(dict(status=state['status'],exit_code=code,seconds=state['seconds'])),flush=True)
    except Exception as error:
        state.update(status='failed_preserve_partial_outputs_no_restart',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start)
        dump(target,state);raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);main(parser.parse_args().run_id)
