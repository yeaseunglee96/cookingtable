"""Wait for verified local descriptors, then evaluate all 32 without API calls.

Never overwrite an existing run. No git mutation: review and publication remain
separate checkpoints handled by the working agent under the user's authorization.
"""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from search import HERE,ROOT,sha,dump


def main():
    queue_id='20261020_full32_local_features'
    folder=HERE/'pipeline_receipts';folder.mkdir(exist_ok=True);receipt=folder/(queue_id+'.json')
    assert not receipt.exists(),'Queue ID already used; preserve historical queue receipts'
    scripts=['local_embedding_search.py','reference_transfer.py','context_transfer.py','analyze_run.py','make_viewer.py','verify_viewer.cjs']
    frozen={p:sha(HERE/p) for p in scripts}
    cfgs=['config_local_embeddings.json','config_reference_transfer.json','config_context_transfer.json']
    frozen.update({p:sha(HERE/p) for p in cfgs})
    state=dict(queue_id=queue_id,created_utc=datetime.now(timezone.utc).isoformat(),status='waiting_for_verified_32_video_features',paid_calls=0,
               execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_sha256=sha(Path(__file__)),frozen_sources=frozen,completed=[])
    dump(receipt,state);fs=HERE/'feature_sets/20261020_local_clip_dino_2fps';last_print=0
    while not (fs/'validation.json').exists():
        if time.monotonic()-last_print>60:
            count=len(json.loads((fs/'receipts.json').read_text(encoding='utf-8')))
            print(json.dumps(dict(event='queue_waiting',completed_features=count,total=32)),flush=True);last_print=time.monotonic()
        time.sleep(5)
    validation=json.loads((fs/'validation.json').read_text(encoding='utf-8'))
    assert validation['status']=='passed' and validation['videos']==32 and validation['paid_api_calls']==0
    jobs=[('local_embedding_search.py','20261020_wave8_local_embeddings_full32'),
          ('reference_transfer.py','20261020_wave9_reference_dtw_full32'),
          ('context_transfer.py','20261020_wave10_context_exemplar_full32')]
    try:
        for script,run_id in jobs:
            assert all(sha(HERE/p)==fingerprint for p,fingerprint in frozen.items()),'Queued sources changed; explicit new queue required'
            out=HERE/'runs'/run_id;assert not out.exists(),'Existing run is immutable; use a new queue/run ID'
            state.update(status='evaluating',active_run=run_id);dump(receipt,state)
            subprocess.run([sys.executable,str(HERE/script),'--run-id',run_id],cwd=ROOT,check=True)
            subprocess.run([sys.executable,str(HERE/'analyze_run.py'),str(out)],cwd=ROOT,check=True)
            subprocess.run([sys.executable,str(HERE/'make_viewer.py'),str(out)],cwd=ROOT,check=True)
            checked=subprocess.check_output(['node',str(HERE/'verify_viewer.cjs'),str(out/'timeline_viewer.html')],cwd=ROOT,text=True)
            dump(out/'viewer_validation.json',json.loads(checked))
            v=json.loads((out/'validation.json').read_text(encoding='utf-8'));assert v['status']=='passed' and v['videos']==32
            state['completed'].append(dict(run_id=run_id,validation_sha256=sha(out/'validation.json'),summary_sha256=sha(out/'crossfit_summary.json'),status='numerical_verification_complete_visual_review_pending'))
            dump(receipt,state)
        state.update(status='complete_numerical_runs_visual_review_and_publication_pending');dump(receipt,state)
    except Exception as error:
        state.update(status='failed',error_type=type(error).__name__,error=str(error));dump(receipt,state);raise
    print(json.dumps(state),flush=True)


if __name__=='__main__':main()
