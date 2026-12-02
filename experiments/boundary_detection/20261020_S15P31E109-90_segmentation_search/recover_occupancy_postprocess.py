"""Recover only W52 postprocess steps19/20 after verified Windows log-path failure."""
import argparse
from datetime import datetime, timezone
import json
import os
import subprocess
import time
import psutil
from search import HERE, sha, dump
from postprocess_occupancy_motifs import plan


def main(run):
    original_path=HERE/'pipeline_receipts'/(run+'_postprocess.json')
    original=json.loads(original_path.read_text(encoding='utf-8'))
    assert original['status']=='failed_preserve_partial_outputs_no_restart'
    assert original['exception_type']=='FileNotFoundError' and len(original['completed_steps'])==18
    assert all(s['exit_code']==0 for s in original['completed_steps'])
    assert '19_background_signed_false_positive_frames.stdout.txt' in original['message']
    try:
        live=psutil.Process(original['pid'])
        assert abs(live.create_time()-original['create_time'])>=.001,'Original parent still live'
    except psutil.NoSuchProcess:pass
    sources=original['source_hashes'];assert all(sha(HERE/n)==h for n,h in sources.items())
    logs=HERE/'pipeline_receipts'/(run+'_postprocess_output');assert logs.is_dir()
    for step in original['completed_steps']:
        assert sha(logs/(step['name']+'.stdout.txt'))==step['stdout_sha256']
        assert sha(logs/(step['name']+'.stderr.txt'))==step['stderr_sha256']
    bad=logs/'19_background_signed_false_positive_frames.stdout.txt'
    assert len(str(bad))==260 and not bad.exists()
    assert not (HERE/'runs'/run/'b/false_positive_review').exists()
    assert not (HERE/'runs'/run/'b/comparison_with_previous').exists()
    target=HERE/'pipeline_receipts'/(run+'_post_recovery.json');assert not target.exists()
    recovery_logs=HERE/'pipeline_receipts'/(run+'_recovery');assert not recovery_logs.exists();recovery_logs.mkdir()
    parent=psutil.Process();start=time.perf_counter()
    state=dict(status='starting',started_utc=datetime.now(timezone.utc).isoformat(),pid=parent.pid,create_time=parent.create_time(),command=parent.cmdline(),
        original_failure_sha256=sha(original_path),source_sha256=sha(HERE/'recover_occupancy_postprocess.py'),source_hashes=sources,
        completed_original_steps=18,remaining_steps=[j['name'] for j in plan(run)[18:]],completed_steps=[],current_step=None,
        reason='Original existing log directory plus260-character filename fails Windows legacy path limit before child19 starts. Short filenames;run only steps19/20.',paid_calls=0)
    dump(target,state);env=dict(os.environ,PYTHONUTF8='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
    try:
        for i,job in enumerate(plan(run)[18:],19):
            sout=recovery_logs/(str(i)+'.out.txt');serr=recovery_logs/(str(i)+'.err.txt');then=time.perf_counter()
            assert len(str(sout))<250 and all(sha(HERE/n)==h for n,h in sources.items())
            with sout.open('xb') as out,serr.open('xb') as err:
                child=subprocess.Popen(job['args'],cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
                live=psutil.Process(child.pid);step=dict(name=job['name'],number=i,args=job['args'],pid=child.pid,create_time=live.create_time(),command=live.cmdline(),stdout=sout.relative_to(HERE).as_posix(),stderr=serr.relative_to(HERE).as_posix())
                state.update(status='running',current_step=step);dump(target,state);code=child.wait()
            step.update(exit_code=code,seconds=time.perf_counter()-then,stdout_sha256=sha(sout),stderr_sha256=sha(serr));state['completed_steps'].append(step);dump(target,state)
            assert code==0,('Preserve partial recovery',job['name'],code)
            print(json.dumps(dict(event='postprocess_recovered_step',step=i)),flush=True)
        assert sha(original_path)==state['original_failure_sha256']
        state.update(status='passed_remaining_steps_only_agent_review_pending',current_step=None,seconds=time.perf_counter()-start,completed_utc=datetime.now(timezone.utc).isoformat());dump(target,state)
        dump(HERE/'runs'/run/'postprocess_completion_validation.json',dict(status='passed',original_steps=18,recovered_steps=2,total_steps=20,
            original_failure_sha256=sha(original_path),recovery_receipt_sha256=sha(target),recovery_source_sha256=sha(HERE/'recover_occupancy_postprocess.py'),
            scope='Original terminal failure preserved;only missing steps19/20 executed with shorter log paths. No detector restart or original-frame semantic review.',agent_frame_review_complete=False))
    except Exception as error:
        state.update(status='failed_preserve_partial_recovery',exception_type=type(error).__name__,message=str(error),seconds=time.perf_counter()-start);dump(target,state);raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
