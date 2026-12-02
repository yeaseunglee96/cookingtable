"""Wait on the verified extractor and audit its terminal full cache;no publishing."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import psutil
from search import HERE,sha,dump


def main(cache_id,pid):
    folder=HERE/'feature_sets'/cache_id;statepath=folder/'postprocess_state.json';assert not statepath.exists()
    sources={n:sha(HERE/n) for n in ['dino_letterbox_features.py','verify_dino_letterbox.py','dino_spatial_features.py','search.py']};protocol=json.loads((folder/'protocol.json').read_text())
    state=dict(status='checking_extractor_identity',cache_id=cache_id,producer_pid=pid,created_utc=datetime.now(timezone.utc).isoformat(),source_hashes=sources,protocol_sha256=sha(folder/'protocol.json'),supervisor_source_sha256=sha(Path(__file__)),completed_steps=[],scope='Wait and full serialized/preprocessing audit only. No Git writes,new encoder calls,human review or final publication.',paid_api_calls=0);dump(statepath,state)
    try:
        producer=psutil.Process(pid);command=producer.cmdline();assert cache_id in command and 'dino_letterbox_features.py' in [Path(x).name for x in command[1:]]
        state.update(status='waiting_on_verified_extractor',producer_create_time=producer.create_time(),producer_command=command);dump(statepath,state);started=time.perf_counter();polls=0
        while True:
            try:
                code=producer.wait(timeout=10);state.update(producer_exit_code=code,status='extractor_terminal_checking_artifacts');dump(statepath,state);break
            except psutil.TimeoutExpired:
                assert producer.is_running() and producer.create_time()==state['producer_create_time'];polls+=1
                state.update(last_verified_alive_utc=datetime.now(timezone.utc).isoformat(),wait_seconds=time.perf_counter()-started);dump(statepath,state)
                if polls%3==0:print(json.dumps(dict(event='letterbox_extractor_verified_alive',cache_id=cache_id,pid=pid,wait_seconds=state['wait_seconds'])),flush=True)
        assert code==0 and not (folder/'failure.json').exists(),'Preserve extractor failure;do not restart'
        assert sha(folder/'protocol.json')==state['protocol_sha256'] and all(sha(HERE/n)==v for n,v in sources.items())
        assert json.loads((folder/'validation.json').read_text())['status']=='passed'
        logdir=folder/'postprocess_output';logdir.mkdir(exist_ok=False);out=logdir/'verify.stdout.txt';err=logdir/'verify.stderr.txt';args=[sys.executable,'verify_dino_letterbox.py',cache_id]
        state.update(status='running_full_cache_audit');dump(statepath,state)
        with out.open('w',encoding='utf-8') as stdout,err.open('w',encoding='utf-8') as stderr:result=subprocess.run(args,cwd=HERE,stdout=stdout,stderr=stderr)
        state['completed_steps'].append(dict(command=args,exit_code=result.returncode,stdout_sha256=sha(out),stderr_sha256=sha(err)));assert result.returncode==0,'Preserve failed audit'
        assert json.loads((folder/'independent_cache_validation.json').read_text())['status']=='passed'
        state.update(status='automatic_full_cache_checks_complete_agent_review_pending',completed_utc=datetime.now(timezone.utc).isoformat(),full_cache_validation_sha256=sha(folder/'independent_cache_validation.json'));dump(statepath,state)
        print(json.dumps(dict(event='letterbox_full_cache_audit_passed',cache_id=cache_id)),flush=True)
    except Exception as error:
        state.update(status='failed_preserve_partial_postprocessing',exception_type=type(error).__name__,message=str(error));dump(statepath,state);dump(folder/'postprocess_failure.json',state);raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache_id');p.add_argument('--producer-pid',required=True,type=int);a=p.parse_args();main(a.cache_id,a.producer_pid)
