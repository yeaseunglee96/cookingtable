"""Postprocess terminal W52 numerical output; stop before agent image judgment."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import psutil
from search import HERE, ROOT, sha, dump


def plan(run):
    assert Path(run).name == run and run not in ['.', '..']
    out = HERE/'runs'/run;cfg = json.loads((HERE/'config_occupancy_motif.json').read_text(encoding='utf-8'))
    before = HERE/'runs'/cfg['frozen_policy_run'];jobs = []
    def py(name, script, *args):
        jobs.append(dict(name=name, args=[sys.executable, '-u', str(HERE/script)]+[str(a) for a in args]))
    py('fixed_tolerances', 'evaluate_occupancy_motif_tolerances.py', run)
    py('condition_report', 'report_occupancy_motif_conditions.py', run)
    py('export_color_signed', 'export_occupancy_motif_condition.py', run, '--family', 'color/signed', '--short-name', 'c')
    py('export_background_signed', 'export_occupancy_motif_condition.py', run, '--family', 'background/signed', '--short-name', 'b')
    py('interval_exports', 'verify_interval_matching.py', out/'c', out/'b')
    node = shutil.which('node');assert node
    for label, suffix in [('main', ''), ('color_signed', 'c'), ('background_signed', 'b')]:
        folder = out/suffix if suffix else out;run_name = run+'/'+suffix if suffix else run
        py(label+'_analysis', 'analyze_run.py', folder)
        py(label+'_viewer', 'make_viewer.py', folder)
        jobs.append(dict(name=label+'_viewer_dom', args=[node, str(HERE/'verify_viewer.cjs'), str(folder/'timeline_viewer.html')], dom_folder=str(folder)))
        py(label+'_false_positive_frames', 'extract_unmatched_predictions.py', run_name)
        py(label+'_comparison', 'compare_runs.py', before, folder)
    assert len(jobs) == 20
    return jobs


def main(run):
    jobs = plan(run);target = HERE/'pipeline_receipts'/(run+'_postprocess.json')
    logs = HERE/'pipeline_receipts'/(run+'_postprocess_output')
    assert not target.exists() and not logs.exists(), 'Preserve previous partial outputs;no automatic restart'
    numerical = HERE/'pipeline_receipts'/(run+'_pipeline.json')
    checked = json.loads(numerical.read_text(encoding='utf-8'))
    assert checked['status'] == 'numerical_checks_complete_analysis_and_original_frame_review_pending'
    assert len(checked['completed_steps']) == 4 and all(r['exit_code'] == 0 for r in checked['completed_steps'])
    assert all(sha(HERE/n) == h for n,h in checked['source_hashes'].items())
    sources = {Path(a).name:sha(Path(a)) for job in jobs for a in job['args'] if str(a).endswith(('.py', '.cjs'))}
    sources['postprocess_occupancy_motifs.py'] = sha(Path(__file__))
    for name in sources:
        relative = (HERE/name).relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+relative], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', relative], cwd=ROOT).strip(), 'Commit source before execution'
    proc = psutil.Process();start = time.perf_counter()
    state = dict(status='starting', execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        started_utc=datetime.now(timezone.utc).isoformat(), run_id=run, pid=proc.pid, create_time=proc.create_time(), command=proc.cmdline(),
        numerical_pipeline_sha256=sha(numerical), source_hashes=sources, planned_steps=20, completed_steps=[], current_step=None,
        agent_frame_review_complete=False, paid_calls=0,
        scope='Saved tolerance/condition tables,analysis,viewers and original-frame sheets;no agent/human semantic judgment.')
    dump(target,state);logs.mkdir()
    env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for i, job in enumerate(jobs, 1):
            assert all(sha(HERE/n)==h for n,h in sources.items())
            label=f'{i:02d}_'+job['name'];stdout=logs/(label+'.stdout.txt');stderr=logs/(label+'.stderr.txt');then=time.perf_counter()
            with stdout.open('xb') as sout,stderr.open('xb') as serr:
                child=subprocess.Popen(job['args'],cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=sout,stderr=serr,creationflags=subprocess.CREATE_NO_WINDOW)
                live=psutil.Process(child.pid)
                step=dict(name=label,args=job['args'],pid=child.pid,create_time=live.create_time(),command=live.cmdline())
                state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(stdout),stderr_sha256=sha(stderr))
            state['completed_steps'].append(step);dump(target,state)
            assert code==0,(label,code,'Preserve partial outputs')
            if 'dom_folder' in job:
                dom=json.loads(stdout.read_text(encoding='utf-8'));assert dom['status']=='passed' and dom['videos']==32 and dom['windows']==96
                dump(Path(job['dom_folder'])/'viewer_dom_validation.json',dom)
            print(json.dumps(dict(event='motif_postprocess_step_complete',step=label)),flush=True)
        assert sha(numerical)==state['numerical_pipeline_sha256']
        assert all(sha(HERE/n)==h for n,h in sources.items())
        state.update(status='automatic_postprocess_complete_agent_frame_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat())
        dump(target,state)
    except Exception as error:
        state.update(status='failed_preserve_partial_outputs_no_restart',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start)
        dump(target,state);raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);parser.add_argument('--show-plan',action='store_true');args=parser.parse_args()
    if args.show_plan:print(json.dumps(plan(args.run_id)))
    else:main(args.run_id)
