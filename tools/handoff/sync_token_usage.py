
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Import actual per-call receipts idempotently; never infer missing usage."""
import argparse,hashlib,json,re,time,threading
from pathlib import Path
import handoff
ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
COLS={'id':'text','experiment_key':'text','condition_key':'text','repeat_index':'integer','batch_index':'integer','attempt_index':'integer','video_ref':'text','model_id':'text','usage_source':'text','usage_status':'text','outcome':'text','input_tokens':'bigint','cached_input_tokens':'bigint','cache_write_input_tokens':'bigint','output_tokens':'bigint','reasoning_output_tokens':'bigint','elapsed_ms':'numeric','completed_at':'timestamptz','source_path':'text','payload_sha256':'text','raw_usage_snapshot':'jsonb','metadata_snapshot':'jsonb'}
_receipt_sync_lock=threading.Lock()

def sync_saved_receipt(path):
 """Called after durable receipt writes; DB outages never lose model outputs."""
 path=Path(path).resolve()
 if path.name!='receipt.json' or not path.is_relative_to(ROOT/'experiments'):return
 with _receipt_sync_lock:
  error_file=path.parent/'database_sync_error.txt'
  try:
   sync(folders=[path.parent])
   error_file.unlink(missing_ok=True)
  except Exception as error:
   error_file.write_text(str(error),encoding='utf-8')
def records(folder):
 rows=[]
 for path in sorted(folder.rglob('receipt.json')):
  # Historical pipelines keep a root pointer to the last attempt receipt.
  # Import the actual attempt directories, not that duplicate pointer.
  if any(path.parent.glob('attempt_*/receipt.json')):continue
  try:d=json.loads(path.read_text(encoding='utf-8'))
  except (OSError,json.JSONDecodeError):continue
  if not isinstance(d,dict):continue
  if not any(k in d for k in ['exit_code','requested_model','attempts']):continue
  rel=path.relative_to(ROOT).as_posix();parts=tuple(x for x in path.relative_to(ROOT/'experiments').parts if not re.fullmatch(r'attempt_\d+',x));exp=parts[0];parent=parts[-2]
  if 'method'in d:condition=d['method']
  elif 'config'in d:condition=(parts[1]+'/'if parts[1]!='calls'else'')+d['config']
  elif parent.isdigit():condition=path.parent.parent.name
  else:condition='/'.join(parts[1:-2])+('/'+re.sub(r'[_-]?\d+$','',parent) if len(parts)>3 else parent)
  batch=int(d.get('index',d.get('batch',re.search(r'(\d+)$',parent).group(1)if re.search(r'(\d+)$',parent) and 'config'not in d else 0)))
  repeat_match=re.search(r'_r(\d+)$',parent)
  repeat=int(d.get('repeat',repeat_match.group(1)if repeat_match else 0));model=d.get('model',d.get('requested_model','gpt-6-luna'))
  attempts=d.get('attempts');events_derived=False
  if attempts is None:
   usages=d.get('usage',{})
   if not usages and (path.parent/'events.jsonl').exists():
    event_usages=[]
    for line in (path.parent/'events.jsonl').read_text(encoding='utf-8').splitlines():
     try:event=json.loads(line)
     except json.JSONDecodeError:continue
     if event.get('type')=='turn.completed':event_usages.append(event.get('usage',{}))
    if event_usages:usages=event_usages;events_derived=True
   usages=usages if isinstance(usages,list)else[usages]
   attempts=[{**d,'usage':u,'attempt':int(d.get('attempt',0))+i}for i,u in enumerate(usages)]
  for index,attempt in enumerate(attempts):
   usage=attempt.get('usage')or{};measured='input_tokens'in usage and 'output_tokens'in usage
   ai=int(attempt.get('attempt',index));payload={'source_path':rel,'attempt':ai,'usage':usage,'exit_code':attempt.get('exit_code'),'elapsed_s':attempt.get('elapsed_s'),'elapsed_ms':attempt.get('elapsed_ms')}
   digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
   row=dict(id=hashlib.sha256(f'{rel}:attempt:{ai}'.encode()).hexdigest(),experiment_key=exp,condition_key=condition,repeat_index=repeat,batch_index=batch,attempt_index=ai,video_ref=d.get('video_id','uxaviluHHm4'if exp in ['all_methods_20261013','bulgogi_tracked']else None),model_id=model,usage_source='cli_receipt',usage_status='measured'if measured else'unavailable',outcome='valid'if attempt.get('valid',attempt.get('exit_code')==0)else'failed'if attempt.get('exit_code',0)!=0 else'invalid',elapsed_ms=attempt.get('elapsed_ms',attempt.get('elapsed_s',0)*1000),completed_at=attempt.get('completed_at',attempt.get('completed_at_utc',d.get('completed_at',d.get('completed_at_utc')))),source_path=rel,payload_sha256=digest,raw_usage_snapshot=usage,metadata_snapshot={'exit_code':attempt.get('exit_code'),'image_sha256':d.get('image_sha256'),'prompt_sha256':d.get('prompt_sha256'),'historical_retry_history_complete':'attempts'in d})
   for key in ['input_tokens','cached_input_tokens','cache_write_input_tokens','output_tokens','reasoning_output_tokens']:row[key]=usage.get(key)if measured else None
   if events_derived:
    row['metadata_snapshot']['supersedes_usage_id']=row['id']
    row['id']=hashlib.sha256(f'{rel}:events:attempt:{ai}'.encode()).hexdigest()
    row['usage_source']='provider_receipt'
   rows.append(row)
 return rows
def sync(database='robotable_research',folders=None):
 if not re.fullmatch('[a-z][a-z0-9_]{0,62}',database):raise ValueError('Invalid database name')
 folders=folders or [ROOT/'experiments']
 rows=[r for folder in folders for r in records(folder)]
 # Same file can be supplied through overlapping scopes; import once.
 rows=list({r['id']:r for r in rows}.values())
 handoff.sql(database,(ROOT/'db/migrations/001_model_call_usage.sql').read_text(encoding='utf-8'))
 definitions=','.join(k+' '+v for k,v in COLS.items());names=','.join(COLS)
 for first in range(0,len(rows),200):
  payload=json.dumps(rows[first:first+200],ensure_ascii=False).replace("'","''")
  cte=f"SELECT * FROM jsonb_to_recordset('{payload}'::jsonb) AS x({definitions})"
  q=f"BEGIN; SET LOCAL search_path=recipe_pilot,public; CREATE TEMP TABLE incoming_usage ON COMMIT DROP AS {cte}; DO $$ BEGIN IF EXISTS(SELECT 1 FROM incoming_usage i JOIN model_call_usage u ON i.id=u.id WHERE i.payload_sha256<>u.payload_sha256) THEN RAISE EXCEPTION 'Existing usage receipt changed; do not overwrite historical charges'; END IF; END $$; INSERT INTO model_call_usage({names}) SELECT {names} FROM incoming_usage ON CONFLICT(id) DO NOTHING; COMMIT;"
  handoff.sql(database,q)
 totals=json.loads(handoff.sql(database,"SELECT row_to_json(t) FROM (SELECT count(*) AS receipts,count(*) FILTER(WHERE usage_status='unavailable') AS unavailable,sum(input_tokens) AS input_tokens,sum(cached_input_tokens) AS cached_input_tokens,sum(output_tokens) AS output_tokens,sum(total_tokens) AS total_tokens FROM recipe_pilot.model_call_usage u WHERE usage_source<>'pipeline_run_aggregate' AND NOT EXISTS(SELECT 1 FROM recipe_pilot.model_call_usage n WHERE n.metadata_snapshot->>'supersedes_usage_id'=u.id)) t;"))
 report={'database':database,'files_collected':len(rows),'database_totals':totals,'at_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())};(ROOT/'research/token_usage_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8');return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--database',default='robotable_research');p.add_argument('--folder',action='append');p.add_argument('--collect-only',action='store_true');p.add_argument('--watch',action='store_true');a=p.parse_args();folders=[ROOT/x for x in a.folder]if a.folder else None
 if a.collect_only:
  rs=[r for folder in (folders or[ROOT/'experiments'])for r in records(folder)];dest=ROOT/'tmp/token_usage_import.json';dest.parent.mkdir(exist_ok=True);dest.write_text(json.dumps(rs,ensure_ascii=False),encoding='utf-8');print('collected',len(rs))
 else:
  while True:
   try:
    report=sync(a.database,folders);print(json.dumps(report),flush=True)
   except Exception as error:
    if not a.watch:raise
    print('sync failed; receipts retained for next retry:',str(error),flush=True)
   complete=ROOT/'experiments/boundary_detection/all_methods_20261013/summary.json'
   benchmark_watch=bool(folders) and all(folder.resolve()==complete.parent.resolve() for folder in folders)
   if not a.watch or(benchmark_watch and complete.exists()and json.loads(complete.read_text(encoding='utf-8')).get('status')=='complete'):break
   time.sleep(20)
