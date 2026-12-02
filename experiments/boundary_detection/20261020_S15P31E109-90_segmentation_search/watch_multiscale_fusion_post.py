"""Wait for the exact W60 check supervisor; prepare analysis, never auto-review."""
from datetime import datetime,timezone
import json
import os
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump
from watch_motion_boundary_preparation import live as same_live
from postprocess_multiscale_fusion import plan
from multiscale_fusion_sources import source_names

RUN='20261021_wave60_multiscale_fusion32'


def read_optional(path):
    try:return json.loads(path.read_text()),None
    except (OSError,json.JSONDecodeError) as error:return None,type(error).__name__


def main():
    target=HERE/'pipeline_receipts'/(RUN+'_post_continuation.json');logs=HERE/'pipeline_receipts/w60_post_chain'
    assert not target.exists() and not logs.exists(),'No restart or overwritten records'
    original_path=HERE/'pipeline_receipts'/(RUN+'_continuation_launch.json')
    original=json.loads(original_path.read_text())
    record={k:original[k] for k in ['pid','create_time','command']}
    chain_path=HERE/'pipeline_receipts'/(RUN+'_continuation.json')
    checked_path=HERE/'pipeline_receipts'/(RUN+'_checks.json')
    jobs=[('post','postprocess_multiscale_fusion.py',['--run-id',RUN]),
          ('inventory','inventory_multiscale_fusion_review.py',[RUN,'--prior','20261021_wave58_motion_boundaries32'])]
    names={'watch_multiscale_fusion_post.py','watch_multiscale_fusion_checks.py','watch_motion_boundary_preparation.py','postprocess_multiscale_fusion.py',
        'inventory_multiscale_fusion_review.py','frequency_assignment_bounds.py','selected_tolerance_diagnostic.py'}
    names.update(str(a).split('\\')[-1].split('/')[-1] for j in plan(RUN) for a in j['args'] if str(a).endswith(('.py','.cjs')))
    names=set(source_names(*sorted(names),'MULTISCALE_FUSION_REVIEW_PROTOCOL.md','config_multiscale_fusion_search.json','config_gated_appearance_search.json'))
    for name in names:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    chain,problem=read_optional(chain_path)
    assert chain and not problem and (same_live(record) or chain['status']=='independent_checks_complete_analysis_and_actual_frame_review_pending')
    assert not (HERE/'pipeline_receipts'/(RUN+'_post.json')).exists()
    me=psutil.Process();start=time.perf_counter();logs.mkdir()
    state=dict(status='waiting_for_original_independent_checks',started_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        pid=me.pid,create_time=me.create_time(),command=me.cmdline(),original_check_supervisor=record,
        original_check_launch_sha256=sha(original_path),source_hashes={n:sha(HERE/n) for n in sorted(names)},
        completed_steps=[],current_step=None,agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);last=-1.;missing=0
    try:
        while True:
            live=same_live(record);chain,problem=read_optional(chain_path);checked,check_problem=read_optional(checked_path)
            if chain and chain['status']=='failed_preserve_partial':raise RuntimeError('Original checks failed; no automatic retry')
            if checked and checked['status']=='failed_preserve_partial_checks':raise RuntimeError('Independent check failed; preserve partial results')
            if checked and checked['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending' and chain and chain['status']=='independent_checks_complete_analysis_and_actual_frame_review_pending' and not live:
                assert len(checked['completed_steps'])==4 and all(s['exit_code']==0 for s in checked['completed_steps']);break
            missing=missing+1 if not live else 0
            if missing>=3:raise RuntimeError('Original check supervisor is gone without successful completion;preserve partial work')
            elapsed=time.perf_counter()-start
            if elapsed-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_check_supervisor_live=live,
                    last_chain_status=chain.get('status') if chain else None,last_checked_status=checked.get('status') if checked else None,
                    observation_problem=problem,checked_observation_problem=check_problem,seconds=elapsed)
                dump(target,state);last=elapsed
            time.sleep(2)
        state['checked_pipeline_sha256']=sha(checked_path);state['completed_check_chain_sha256']=sha(chain_path)
        env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        for i,(name,script,args) in enumerate(jobs,1):
            assert all(sha(HERE/n)==h for n,h in state['source_hashes'].items())
            command=[sys.executable,'-u',str(HERE/script)]+args;stdout=logs/(str(i)+'.out.txt');stderr=logs/(str(i)+'.err.txt');then=time.perf_counter()
            with stdout.open('xb') as so,stderr.open('xb') as se:
                child=subprocess.Popen(command,cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=so,stderr=se,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);step=dict(name=name,command=command,pid=p.pid,create_time=p.create_time(),stdout=stdout.relative_to(HERE).as_posix(),stderr=stderr.relative_to(HERE).as_posix())
                state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(stdout),stderr_sha256=sha(stderr));state['completed_steps'].append(step);dump(target,state)
            assert code==0,'Preserve failure; no automatic retry'
            print(json.dumps(dict(event='multiscale_fusion_post_continuation_step_complete',step=name)),flush=True)
        state.update(status='automatic_analysis_complete_actual_agent_frame_review_pending',current_step=None,
            seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':main()
