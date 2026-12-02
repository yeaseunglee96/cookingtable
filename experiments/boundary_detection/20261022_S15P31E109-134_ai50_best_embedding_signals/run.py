"""Stages and safe continuation: no stage is reported complete on launch."""
import argparse,json,pathlib,subprocess,sys,time,traceback
H=pathlib.Path(__file__).resolve().parent


def main():
 p=argparse.ArgumentParser();p.add_argument('stage',choices=['train','verify','report','continue-after-features']);p.add_argument('--run',default='ai50_signals_v1');a=p.parse_args()
 stages={'train':'pipeline.py','verify':'verify_v2.py','report':'report.py'}
 def execute(stage):
  log=H/(stage+'.log')
  with log.open('w',encoding='utf-8') as output:
   result=subprocess.run([sys.executable,'-u',str(H/stages[stage]),'--run',a.run],stdout=output,stderr=subprocess.STDOUT)
  if result.returncode:raise RuntimeError(stage+' failed; see '+str(log))
 if a.stage!='continue-after-features':execute(a.stage);return
 marker=H/'continuation-status.json'
 def status(state,**kw):marker.write_text(json.dumps(dict(status=state,updated_unix=time.time(),**kw),indent=2),encoding='utf-8')
 try:
  status('waiting_for_complete_feature_manifest')
  start=time.monotonic()
  while True:
   if (H/'STOP').exists():status('stopped_before_training');return
   path=H/'features/manifest.json'
   if path.exists() and json.loads(path.read_text())['status']=='READY':break
   if time.monotonic()-start>4*3600:raise TimeoutError('Feature readiness not reached in4hours')
   time.sleep(20)
  for stage in ['train','verify','report']:
   status('running_'+stage);execute(stage)
  status('trained_verified_reported',run=a.run)
 except Exception as e:status('failed',error=str(e),traceback=traceback.format_exc());raise


if __name__=='__main__':main()
