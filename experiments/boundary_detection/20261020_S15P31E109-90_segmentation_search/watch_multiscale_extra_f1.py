"""Posthoc F1-high inspection only after original W60 analysis terminates."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import psutil
from search import HERE,ROOT,sha,dump

RUN='20261021_wave60_multiscale_fusion32'


def live(record):
    try:
        p=psutil.Process(record['pid'])
        if abs(p.create_time()-record['create_time'])>=.001:return False
        assert p.cmdline()==record['command'];return p.is_running()
    except psutil.NoSuchProcess:return False


def plan(family):
    root=HERE/'runs'/RUN;out=root/'r';jobs=[]
    def py(name,script,*args):jobs.append(dict(name=name,args=[sys.executable,'-u',str(HERE/script)]+[str(x) for x in args]))
    py('export','export_multiscale_fusion_condition.py',RUN,'--family',family,'--short-name','r')
    py('intervals','verify_interval_matching.py',out)
    py('analysis','analyze_run.py',out);py('viewer','make_viewer.py',out)
    node=shutil.which('node');assert node
    jobs.append(dict(name='dom',args=[node,str(HERE/'verify_viewer.cjs'),str(out/'timeline_viewer.html')],dom=True))
    py('extra_predictions','extract_unmatched_predictions.py',RUN+'/r')
    py('prior_best_comparison','compare_runs.py',HERE/'runs/20261021_wave58_motion_boundaries32/r',out,'--output-name','comparison_prior_best')
    py('predeclared_p_comparison','compare_runs.py',root/'family_conditions',out,'--before-variant','fusion/paired/both/maximum/augmented/proposals','--output-name','comparison_predeclared_p')
    assert len(jobs)==8;return jobs


def main(family):
    target=HERE/'pipeline_receipts'/(RUN+'_extra_f1.json');logs=HERE/'pipeline_receipts/w60_extra';assert not target.exists() and not logs.exists()
    root=HERE/'runs'/RUN;assert not (root/'r').exists()
    summary=root/'family_conditions/summary.json';rows=json.loads(summary.read_text());row=next(r for r in rows if r['policy']==family+'/boundary_f1')
    assert family not in ['fusion/paired/both/maximum/augmented/proposals','fusion/paired/both/median/augmented/proposals']
    assert row['f1']==max(r['f1'] for r in rows if r['policy'].endswith('/boundary_f1'))
    original_path=HERE/'pipeline_receipts'/(RUN+'_post_continuation.json');launch=json.loads((HERE/'pipeline_receipts'/(RUN+'_post_continuation_launch.json')).read_text());original={k:launch[k] for k in ['pid','create_time','command']}
    jobs=plan(family);sources={Path(a).name:sha(Path(a)) for j in jobs for a in j['args'] if str(a).endswith(('.py','.cjs'))};sources['watch_multiscale_extra_f1.py']=sha(Path(__file__))
    for name in sources:
        relative=(HERE/name).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip()
    me=psutil.Process();start=time.perf_counter();logs.mkdir()
    state=dict(status='waiting_for_original_analysis',started_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),source_hashes=sources,
        posthoc=True,rationale='Additional posthoc review because '+family+' has the observed F1-selected conditional point high. Not independent selection/confirmation. Original main/paired-both-maximum-augmented-proposals/paired-both-median-augmented-proposals review is retained.',condition=family,source_summary_sha256=sha(summary),observed_f1=row['f1'],observed_same_policy_iou=row['gt_matched_miou_macro_video'],planned_steps=8,completed_steps=[],current_step=None,agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);last=-1.
    try:
        while True:
            try:prior=json.loads(original_path.read_text())
            except (OSError,json.JSONDecodeError):prior=None
            running=live(original)
            if prior and prior['status']=='failed_preserve_partial':raise RuntimeError('Main continuation failed;preserve it and do not bypass its gate')
            if prior and prior['status']=='automatic_analysis_complete_actual_agent_frame_review_pending' and not running:break
            if time.perf_counter()-start-last>=15:
                state.update(last_observed_utc=datetime.now(timezone.utc).isoformat(),original_analysis_live=running,original_analysis_status=prior.get('status') if prior else None,seconds=time.perf_counter()-start);dump(target,state);last=time.perf_counter()-start
            time.sleep(2)
        assert sha(summary)==state['source_summary_sha256'];state['original_continuation_sha256']=sha(original_path)
        env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        for i,job in enumerate(jobs,1):
            assert all(sha(HERE/n)==h for n,h in sources.items())
            so=logs/(str(i)+'.out.txt');se=logs/(str(i)+'.err.txt');then=time.perf_counter()
            with so.open('xb') as stdout,se.open('xb') as stderr:
                child=subprocess.Popen(job['args'],cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
                p=psutil.Process(child.pid);step=dict(name=job['name'],command=job['args'],pid=p.pid,create_time=p.create_time(),stdout=so.relative_to(HERE).as_posix(),stderr=se.relative_to(HERE).as_posix());state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(so),stderr_sha256=sha(se));state['completed_steps'].append(step);dump(target,state);assert code==0,(job['name'],code)
            if job.get('dom'):
                dom=json.loads(so.read_text());assert dom['status']=='passed' and (dom['videos'],dom['windows'])==(32,96);dump(root/'r/viewer_dom_validation.json',dom)
            print(json.dumps(dict(event='extra_f1_step_complete',step=job['name'])),flush=True)
        state.update(status='automatic_extra_f1_analysis_complete_actual_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--family',required=True);main(parser.parse_args().family)
