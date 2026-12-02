"""Continue after IO-only comparison retry; preserve failed pipeline_v1 intact."""
import json,subprocess,sys,time,traceback
from pathlib import Path
from datetime import datetime,timezone
H=Path(__file__).resolve().parent;R=H.parents[2]
GPU='C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe'
def now():return datetime.now(timezone.utc).isoformat()
def dump(p,x):
 for i in range(40):
  try:
   t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p);return
  except PermissionError:
   if i==39:raise
   time.sleep(min(.025*(i+1),.5))
out=H/'runs/pipeline_v2';out.mkdir(exist_ok=False);started=time.perf_counter();receipts=[]
try:
 dump(out/'protocol.json',{'at':now(),'jira':'S15P31E109-200','parent_failure':'runs/pipeline_v1/failure.json','purpose':'Continue same frozen model/policy after bounded status-IO retry, no extraction/refitting/selection repeated','comparison':'runs/frozen_compare_v2','unchanged_policy':'comparison_freeze_v2.json'})
 while not (H/'runs/frozen_compare_v2/completion.json').exists():
  if (H/'STOP').exists():raise InterruptedError('STOP while waiting for comparison')
  if (H/'runs/frozen_compare_v2/failure.json').exists():raise RuntimeError('Comparison v2 failed')
  if time.perf_counter()-started>300:raise TimeoutError('Comparison not complete in300s')
  time.sleep(1)
 steps=[('verify_results',[sys.executable,str(H/'verify_results.py')]),('cache_inventory',[sys.executable,str(H/'cache_inventory.py')]),('write_report',[sys.executable,str(H/'write_report.py')]),('report_strict',['node','tools/reports/md_report/check.js',str(H/'method_report.md'),'--strict']),('report_build',['node','tools/reports/md_report/build.js',str(H/'method_report.md'),'--html']),('browser_QA',[GPU,str(H/'browser_qa.py'),'--output','browser_final_verification.json','method_report.html']),('finalize',[sys.executable,str(H/'finalize.py')])]
 for name,cmd in steps:
  if (H/'STOP').exists():raise InterruptedError('STOP before '+name)
  t=time.perf_counter();print('PIPELINE2_START',name,flush=True)
  p=subprocess.run(cmd,cwd=R,capture_output=True,text=True,encoding='utf-8',errors='replace')
  (out/(name+'_stdout.log')).write_text(p.stdout,'utf-8');(out/(name+'_stderr.log')).write_text(p.stderr,'utf-8')
  receipts.append({'at':now(),'step':name,'command':cmd,'exit_code':p.returncode,'wall_s':time.perf_counter()-t});dump(out/'progress.json',{'at':now(),'completed':len(receipts),'total':len(steps),'receipts':receipts});print('PIPELINE2_END',name,p.returncode,flush=True)
  if p.returncode:raise RuntimeError(name+' exited '+str(p.returncode))
 dump(out/'completion.json',{'at':now(),'status':'COMPLETE','steps':len(receipts),'wait_plus_execution_wall_s':time.perf_counter()-started})
except BaseException:
 dump(out/'failure.json',{'at':now(),'traceback':traceback.format_exc(),'completed_steps':receipts});raise
