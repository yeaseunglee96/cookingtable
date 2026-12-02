"""External supervisor captures native process exits that Python cannot catch."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

H=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(); ap.add_argument('--python',required=True);ap.add_argument('--entry',default='run.py'); a,run_args=ap.parse_known_args()
run=run_args[run_args.index('--run')+1]; out=H/'runs'/run
assert not out.exists(), 'immutable run already exists'
assert Path(a.entry).name==a.entry and (H/a.entry).is_file()
cmd=[a.python,str(H/a.entry),*run_args]
p=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace')
out.mkdir(parents=True,exist_ok=True)
(out/'process_stdout.log').write_text(p.stdout,'utf-8'); (out/'process_stderr.log').write_text(p.stderr,'utf-8')
(out/'process_receipt.json').write_text(json.dumps({'at':datetime.now(timezone.utc).isoformat(),'command':cmd,'exit_code':p.returncode,'supervisor':str(Path(__file__).resolve()),'status':'EXITED_SUCCESS' if p.returncode==0 else 'EXITED_FAILURE'},indent=2),'utf-8')
if p.returncode and not (out/'failure.json').exists():
    (out/'native_failure.json').write_text(json.dumps({'exit_code':p.returncode,'stderr':p.stderr,'python_exception_receipt_present':False,'completion_present':(out/'completion.json').exists()},indent=2),'utf-8')
print(p.stdout); print(p.stderr,file=sys.stderr); sys.exit(p.returncode)
