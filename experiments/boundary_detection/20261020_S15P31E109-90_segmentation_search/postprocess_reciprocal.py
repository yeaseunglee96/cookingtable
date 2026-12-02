"""Checked W53 metrics,predeclared errors and extra reverse1 IoU error review sheets."""
import argparse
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


def plan(run):
    assert Path(run).name==run and run not in ['.','..']
    out=HERE/'runs'/run;before=HERE/'runs/20261020_wave42_joint_profiles32/j';jobs=[]
    def py(name,script,*args):jobs.append(dict(name=name,args=[sys.executable,'-u',str(HERE/script)]+[str(a) for a in args]))
    py('fixed_tolerances','evaluate_reciprocal_tolerances.py',run)
    py('condition_report','report_reciprocal_conditions.py',run)
    for variant,short in [('reverse3','c'),('reverse7','b'),('reverse1','r')]:py('export_'+variant,'export_reciprocal_condition.py',run,'--family',variant,'--short-name',short)
    py('interval_exports','verify_interval_matching.py',out/'c',out/'b',out/'r')
    py('all_strata','report_reciprocal_strata.py',run)
    node=shutil.which('node');assert node
    for short in ['', 'c', 'b', 'r']:
        folder=out/short if short else out;run_name=run+'/'+short if short else run;name=short or 'main'
        py(name+'_analysis','analyze_run.py',folder);py(name+'_viewer','make_viewer.py',folder)
        jobs.append(dict(name=name+'_dom',args=[node,str(HERE/'verify_viewer.cjs'),str(folder/'timeline_viewer.html')],dom_folder=str(folder)))
        py(name+'_fp','extract_unmatched_predictions.py',run_name);py(name+'_before','compare_runs.py',before,folder)
    py('reverse1_vs_oneway','compare_runs.py',out/'family_conditions',out/'r','--before-variant','one_way','--output-name','comparison_one_way')
    py('reverse1_vs_prior_IoU','compare_runs.py',HERE/'runs/20261020_wave46_regional_joint32/family_conditions',out/'r','--before-variant','center75','--output-name','comparison_prior_best')
    assert len(jobs)==29 and len({j['name'] for j in jobs})==29
    return jobs


def main(run):
    jobs=plan(run);checked_path=HERE/'pipeline_receipts'/(run+'_checks.json');checked=json.loads(checked_path.read_text())
    assert checked['status']=='independent_numeric_checks_complete_analysis_and_frame_review_pending'
    assert len(checked['completed_steps'])==4 and all(s['exit_code']==0 for s in checked['completed_steps'])
    assert all(sha(HERE/n)==h for n,h in checked['source_hashes'].items())
    target=HERE/'pipeline_receipts'/(run+'_post.json');logs=HERE/'pipeline_receipts'/'w53_post'
    assert not target.exists() and not logs.exists(),'Preserve prior outputs;no automatic restart'
    sources={Path(a).name:sha(Path(a)) for j in jobs for a in j['args'] if str(a).endswith(('.py','.cjs'))}
    sources['postprocess_reciprocal.py']=sha(Path(__file__))
    for n in sources:
        relative=(HERE/n).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source first'
    me=psutil.Process();start=time.perf_counter()
    state=dict(status='starting',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        started_utc=datetime.now(timezone.utc).isoformat(),pid=me.pid,create_time=me.create_time(),command=me.cmdline(),
        checked_pipeline_sha256=sha(checked_path),source_hashes=sources,planned_steps=29,completed_steps=[],current_step=None,
        extra_reverse1_review='Posthoc extra inspection because reverse1 IoU policy has observed new IoU high;predeclared main/reverse3/reverse7 preserved. Not independent method selection.',
        agent_frame_review_complete=False,paid_calls=0)
    dump(target,state);logs.mkdir();env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for i,job in enumerate(jobs,1):
            assert all(sha(HERE/n)==h for n,h in sources.items())
            sout=logs/(str(i)+'.out.txt');serr=logs/(str(i)+'.err.txt');then=time.perf_counter()
            assert len(str(sout))<250 and len(str(serr))<250
            with sout.open('xb') as out,serr.open('xb') as err:
                child=subprocess.Popen(job['args'],cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
                live=psutil.Process(child.pid);step=dict(number=i,name=job['name'],args=job['args'],pid=child.pid,create_time=live.create_time(),command=live.cmdline(),stdout=sout.relative_to(HERE).as_posix(),stderr=serr.relative_to(HERE).as_posix())
                state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(sout),stderr_sha256=sha(serr));state['completed_steps'].append(step);dump(target,state)
            assert code==0,(job['name'],code,'Preserve partial postprocess')
            if 'dom_folder' in job:
                dom=json.loads(sout.read_text(encoding='utf-8'));assert dom['status']=='passed' and dom['videos']==32 and dom['windows']==96
                dump(Path(job['dom_folder'])/'viewer_dom_validation.json',dom)
            print(json.dumps(dict(event='reciprocal_postprocess_complete_step',step=i,name=job['name'])),flush=True)
        assert all(sha(HERE/n)==h for n,h in sources.items()) and sha(checked_path)==state['checked_pipeline_sha256']
        state.update(status='automatic_postprocess_complete_agent_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial_postprocess',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);parser.add_argument('--show-plan',action='store_true');args=parser.parse_args()
    if args.show_plan:print(json.dumps(plan(args.run_id)))
    else:main(args.run_id)
