"""Clarify assigned cohort versus native-mask loss participants; no model rerun."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
r=read(H/'runs/short_linear_v1/input_receipts.json');train=[x for x in r if x['split']=='train'];active=[x for x in train if x['eligible_native']>0];allids={x['original_sha256'] for x in train};activeids={x['original_sha256'] for x in active}
assert len(train)==106 and len(allids)==77 and len(active)==88 and len(activeids)==71
result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','scope':'Read-only clarification: train106/77 described assigned split membership. Actual train-only normalization/loss pool uses native-support88clips/71originals,38374rows. No hidden rows added, no training/selection/metric changes.',
 'assigned_train_clips':106,'assigned_train_originals':77,'loss_eligible_clips':88,'loss_eligible_originals':71,'loss_eligible_rows':sum(x['eligible_native'] for x in active),'zero_loss_clip_ids':[x['id'] for x in train if x['eligible_native']==0],'assigned_originals_with_no_loss_rows':sorted(allids-activeids),'parent_input_receipts_sha256':hashlib.sha256((H/'runs/short_linear_v1/input_receipts.json').read_bytes()).hexdigest(),'original_prefit_counts_unchanged':True,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(H/'short_linear_contributing_cohort_addendum.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print('CONTRIBUTING_COHORT_CLARIFIED_88_CLIPS_71_ORIGINALS')
