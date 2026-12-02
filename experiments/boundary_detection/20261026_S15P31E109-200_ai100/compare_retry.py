"""Frozen compare.py unchanged; retry Windows transient atomic-replace read locks."""
import json,time,sys,hashlib
from pathlib import Path
import compare as core
original_dump=core.dump
events=[]
def resilient_dump(p,x):
 for attempt in range(40):
  try:return original_dump(p,x)
  except PermissionError as error:
   events.append({'at':core.now(),'path':str(p.relative_to(core.H)),'attempt':attempt+1,'error':str(error)})
   if attempt==39:raise
   time.sleep(min(.025*(attempt+1),.5))
core.dump=resilient_dump
run=sys.argv[sys.argv.index('--run')+1]
try:core.main()
finally:
 out=core.H/'runs'/run
 if out.exists():
  resilient_dump(out/'io_retry_addendum.json',{'at':core.now(),'jira':'S15P31E109-200','parent_failed_run':'runs/frozen_compare_v1','parent_failure_sha256':core.sha(core.H/'runs/frozen_compare_v1/failure.json'),'wrapper_sha256':core.sha(Path(__file__)),'unchanged_core_sha256':core.sha(core.H/'compare.py'),'frozen_policy':'comparison_freeze_v2.json','change':'Only bounded retries for PermissionError during same atomic JSON write. No weights/features/masks/thresholds/selection changes. Existing failed run/partial receipts untouched.','retry_events':events,'quality_metrics_viewed_before_retry':False})
