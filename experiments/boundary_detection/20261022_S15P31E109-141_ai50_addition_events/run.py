"""Resume cached heads and finish the measured experiment once65 feature clips exist."""
import argparse,subprocess,sys,time,shutil
from common import *
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='events_v1');ap.add_argument('--wait-features',action='store_true');a=ap.parse_args();cfg=freeze_protocol();vs=videos();out=H/'runs'/a.run;out.mkdir(parents=True,exist_ok=True)
 while a.wait_features and not all((H/'features5'/(v['id']+'.json')).exists() for v in vs):
  time.sleep(5)
 assert all((H/'features5'/(v['id']+'.npz')).exists() for v in vs)
 snap=out/'source';snap.mkdir(exist_ok=True)
 for p in H.glob('*.py'):
  q=snap/p.name
  if q.exists():assert sha(q)==sha(p)
  else:shutil.copy(p,q)
 shutil.copy(H/'protocol.json',out/'protocol.json');statuses=[]
 verifier='verify_v3.py' if (H/'verify_v3.py').exists() else 'verify.py'
 for script in ['experiment.py',verifier,'report.py']:
  began=time.perf_counter()
  with (out/(script+'.log')).open('w',encoding='utf-8') as log:r=subprocess.run([sys.executable,str(H/script),'--run',a.run],cwd=H,stdout=log,stderr=subprocess.STDOUT)
  statuses.append(dict(script=script,returncode=r.returncode,wall_s=time.perf_counter()-began));dump(out/'runner-status.json',statuses)
  print(script,r.returncode,flush=True)
  if r.returncode:raise SystemExit(r.returncode)
 print('Experiment/training, numerical verification and report completed',flush=True)
if __name__=='__main__':main()
