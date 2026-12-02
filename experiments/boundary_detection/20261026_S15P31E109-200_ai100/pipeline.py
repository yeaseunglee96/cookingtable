"""Continue the authorized frozen pipeline once immutable feature completion exists."""
import json,subprocess,sys,time,traceback
from pathlib import Path
from datetime import datetime,timezone
H=Path(__file__).resolve().parent;R=H.parents[2]
GPU='C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe'
def now():return datetime.now(timezone.utc).isoformat()
def dump(p,x):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p)
out=H/'runs/pipeline_v1';out.mkdir(exist_ok=False);started=time.perf_counter();receipts=[]
try:
 dump(out/'protocol.json',{'at':now(),'jira':'S15P31E109-200','purpose':'wait for canonical64 extraction then verify125+4opaque and run frozen125-only comparison/coverage/QA; no training/test4 quality','wait_max_s':3600})
 while not (H/'runs/feature_extract_v1/completion.json').exists():
  if (H/'STOP').exists():raise InterruptedError('STOP while waiting for features')
  if (H/'runs/feature_extract_v1/failure.json').exists():raise RuntimeError('Feature extraction failed; do not continue')
  if time.perf_counter()-started>3600:raise TimeoutError('Feature completion not present within wait budget')
  time.sleep(5)
 steps=[('verify_features',[sys.executable,str(H/'verify_features.py')]),('support_coverage',[sys.executable,str(H/'coverage.py')]),('frozen_compare',[GPU,str(H/'compare.py'),'--run','frozen_compare_v1']),('verify_results',[sys.executable,str(H/'verify_results.py')]),('write_report',[sys.executable,str(H/'write_report.py')]),('report_strict',['node','tools/reports/md_report/check.js',str(H/'method_report.md'),'--strict']),('report_build',['node','tools/reports/md_report/build.js',str(H/'method_report.md'),'--html']),('browser_QA',[GPU,str(H/'browser_qa.py'),'--output','browser_final_verification.json','method_report.html']),('finalize',[sys.executable,str(H/'finalize.py')])]
 for name,cmd in steps:
  if (H/'STOP').exists():raise InterruptedError('STOP before '+name)
  t=time.perf_counter();print('PIPELINE_START',name,flush=True)
  p=subprocess.run(cmd,cwd=R,capture_output=True,text=True,encoding='utf-8',errors='replace')
  (out/(name+'_stdout.log')).write_text(p.stdout,'utf-8');(out/(name+'_stderr.log')).write_text(p.stderr,'utf-8')
  rec={'at':now(),'step':name,'command':cmd,'exit_code':p.returncode,'wall_s':time.perf_counter()-t};receipts.append(rec);dump(out/'progress.json',{'at':now(),'completed':len(receipts),'total':len(steps),'receipts':receipts})
  print('PIPELINE_END',name,p.returncode,flush=True)
  if p.returncode:raise RuntimeError(name+' exited '+str(p.returncode))
 dump(out/'completion.json',{'at':now(),'status':'COMPLETE','steps':len(receipts),'wait_plus_execution_wall_s':time.perf_counter()-started})
except BaseException:
 dump(out/'failure.json',{'at':now(),'traceback':traceback.format_exc(),'completed_steps':receipts});raise
