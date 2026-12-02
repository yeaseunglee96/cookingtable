"""Four independent checks of one terminal W61v2 producer;short immutable logs."""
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
from multiscale_fusion_sources import source_names


def plan(run):
    assert Path(run).name==run and run not in ['.','..']
    out=HERE/'runs'/run
    return [('curves','verify_local_prominence_curves.py',[run]),('predictions','verify_local_prominence_predictions.py',[run]),
            ('selection','verify_local_prominence_selection.py',[run]),('intervals','verify_interval_matching.py',[str(out),str(out/'family_conditions')])]


def require_terminal_parent(parent):
    assert parent['status']=='producer_complete_independent_checks_and_original_review_pending'
    assert len(parent['steps'])==1 and all(s['exit_code']==0 for s in parent['steps'])


def main(run):
    jobs=plan(run);parent_path=HERE/'pipeline_receipts'/(run+'_search.json');parent=json.loads(parent_path.read_text())
    require_terminal_parent(parent)
    for step in parent['steps']:
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert all(sha(HERE/n)==h for n,h in parent['source_hashes'].items())
    target=HERE/'pipeline_receipts'/(run+'_checks.json');logs=HERE/'pipeline_receipts'/'w61_v2_verify'
    assert not target.exists() and not logs.exists(),'No automatic restart/overwrite'
    names=source_names('verify_local_prominence_job.py',*[script for _,script,_ in jobs],'config_local_prominence_search.json','LOCAL_PROMINENCE_SEARCH_PROTOCOL.md','LOCAL_SCORE_PROMINENCE_PROTOCOL.md','LOCAL_PROMINENCE_RECOVERY_V2.md','LOCAL_PROMINENCE_VERIFICATION_PROTOCOL.md')
    sources={n:sha(HERE/n) for n in names}
    for n in names:
        relative=(HERE/n).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit check source before execution'
    me=psutil.Process();start=time.perf_counter()
    state=dict(status='starting',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        started_utc=datetime.now(timezone.utc).isoformat(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        producer_receipt_sha256=sha(parent_path),source_hashes=sources,completed_steps=[],current_step=None,paid_calls=0)
    dump(target,state);logs.mkdir();env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for i,(name,script,args) in enumerate(jobs,1):
            assert all(sha(HERE/n)==h for n,h in sources.items())
            command=[sys.executable,'-u',str(HERE/script)]+args;sout=logs/(str(i)+'.out.txt');serr=logs/(str(i)+'.err.txt');then=time.perf_counter()
            with sout.open('xb') as out,serr.open('xb') as err:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
                live=psutil.Process(child.pid);step=dict(number=i,name=name,args=command,pid=child.pid,create_time=live.create_time(),command=live.cmdline(),stdout=sout.relative_to(HERE).as_posix(),stderr=serr.relative_to(HERE).as_posix())
                state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(sout),stderr_sha256=sha(serr));state['completed_steps'].append(step);dump(target,state)
            assert code==0,(name,code,'Preserve partial checks;no automatic restart')
            print(json.dumps(dict(event='local_prominence_check_complete',step=name)),flush=True)
        assert sha(parent_path)==state['producer_receipt_sha256']
        assert all(sha(HERE/n)==h for n,h in sources.items())
        state.update(status='independent_numeric_checks_complete_analysis_and_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial_checks',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);parser.add_argument('--show-plan',action='store_true');args=parser.parse_args()
    if args.show_plan:print(json.dumps(plan(args.run_id)))
    else:main(args.run_id)
