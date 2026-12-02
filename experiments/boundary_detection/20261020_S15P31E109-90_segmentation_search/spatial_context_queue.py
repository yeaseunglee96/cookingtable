"""Wait for complete spatial caches, then run the existing exemplar comparison."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from search import HERE,ROOT,sha,dump


def read_available(path):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,json.JSONDecodeError):return None


def main(run_id='20261020_wave27_spatial_context32',config_name='config_spatial_context.json',receipt_name='20261020_spatial_context_queue.json',compare_run='20261020_wave10_context_exemplar_full32'):
    target=HERE/'pipeline_receipts'/receipt_name;assert not target.exists()
    feature=HERE/'feature_sets/20261020_dino_spatial_tiles_2fps_v1';run=HERE/'runs'/run_id
    code=['context_transfer.py','spatial_context_input.py',config_name,'context_selection.py','verify_spatial_feature_cache.py','analyze_run.py','verify_interval_matching.py','make_viewer.py','verify_viewer.cjs','compare_runs.py']
    receipt=dict(created_utc=datetime.now(timezone.utc).isoformat(),status='waiting_for_complete_spatial_features',run_id=run.name,config_name=config_name,compare_run=compare_run,
                 execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),queue_source_sha256=sha(Path(__file__)),source_hashes={p:sha(HERE/p) for p in code},model_calls=0,paid_calls=0,
                 note='Same numerical exemplar comparator as W10 with an additional unlearned projected spatial feature. No trainable linear/TCN head is authorized or executed. All 32 feature caches must complete before this run starts.')
    dump(target,receipt);last=0
    try:
        while True:
            failure=read_available(feature/'failure.json')
            if failure:raise RuntimeError('Spatial extraction failed; preserve the producer and inspect it before retrying')
            validation=read_available(feature/'validation.json')
            if validation:
                assert validation['status']=='passed' and validation['videos']==32
                break
            if time.monotonic()-last>=60:
                usage=read_available(feature/'usage_receipt.json')
                print(json.dumps(dict(event='waiting_for_full_spatial_features',completed_videos=usage.get('completed_videos') if usage else None)),flush=True);last=time.monotonic()
            time.sleep(5)
        assert all(sha(HERE/p)==value for p,value in receipt['source_hashes'].items())
        receipt['status']='verifying_complete_spatial_caches';dump(target,receipt)
        check=read_available(feature/'independent_cache_validation.json')
        if check:assert check['status']=='passed' and check['videos_checked']==32
        else:subprocess.run([sys.executable,str(HERE/'verify_spatial_feature_cache.py')],check=True)
        receipt['status']='running_full32_spatial_exemplar_comparison';dump(target,receipt)
        subprocess.run([sys.executable,str(HERE/'context_transfer.py'),'--run-id',run.name,'--config',config_name],check=True)
        for script in ['analyze_run.py','verify_interval_matching.py','make_viewer.py']:
            receipt['status']='postprocessing_'+script;dump(target,receipt)
            subprocess.run([sys.executable,str(HERE/script),str(run)],check=True)
        result=subprocess.check_output(['node',str(HERE/'verify_viewer.cjs'),str(run/'timeline_viewer.html')],text=True)
        (run/'viewer_validation.json').write_text(result,encoding='utf-8')
        subprocess.run([sys.executable,str(HERE/'compare_runs.py'),str(HERE/'runs'/compare_run),str(run)],check=True)
        receipt.update(status='numerical_and_independent_checks_complete_agent_frame_review_pending',finished_utc=datetime.now(timezone.utc).isoformat(),
                       validation_sha256=sha(run/'validation.json'),summary_sha256=sha(run/'crossfit_summary.json'))
        dump(target,receipt);print(json.dumps(dict(event='spatial_context_queue_complete',status=receipt['status'],run=run.name)),flush=True)
    except Exception as error:
        receipt.update(status='failed',failed_utc=datetime.now(timezone.utc).isoformat(),exception_type=type(error).__name__,message=str(error));dump(target,receipt);raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',default='20261020_wave27_spatial_context32');p.add_argument('--config',default='config_spatial_context.json');p.add_argument('--receipt-name',default='20261020_spatial_context_queue.json');p.add_argument('--compare-run',default='20261020_wave10_context_exemplar_full32');a=p.parse_args();main(a.run_id,a.config,a.receipt_name,a.compare_run)
