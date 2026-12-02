
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
import hashlib,json,sys
from pathlib import Path
import jsonschema
sys.path.insert(0,str(Path(__file__).parent))
import handoff
ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT=ROOT/'experiments/boundary_detection/all_methods_20261013'
def read(p):return rebase(json.loads(p.read_text(encoding='utf-8')))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
s=read(OUT/'summary.json'); plans=read(OUT/'plans.json'); manifest=read(OUT/'manifest.json')
assert s['status']=='complete' and len(s['ranking'])==len(plans)==77
assert len(manifest)==74
totals={'input_tokens':0,'output_tokens':0,'cached_input_tokens':0};calls=0
for plan in plans:
 times=plan['frame_plan_s'];assert len(times)==len(set(times))==422 and times==sorted(times)
 assert all(t*2==int(t*2) for t in times)
for method,batches in manifest.items():
 assert len(batches)==8
 plan=next(p for p in plans if p['method']==method)
 assert [f['time_s'] for b in batches for f in b['frames']]==plan['frame_plan_s']
 for b in batches:
  folder=OUT/'calls'/method/f"{b['index']:02d}"
  r=read(folder/'receipt.json');result=read(folder/'result.json')
  assert r['valid'];jsonschema.validate(result,read(folder/'schema.json'))
  assert [f['id'] for f in result['frames']]==[f['id'] for f in b['frames']]
  hashes=[sha(Path(i['path'])) for i in b['images']]
  assert hashes==[i['sha256'] for i in b['images']]==r['image_sha256']
  assert sha(folder/'prompt.txt')==r['prompt_sha256']
  for a in r['attempts']:
   assert not a.get('tool_calls')
   for k in totals:totals[k]+=a['usage'][k]
  calls+=1
assert calls==592
for row in s['ranking']:
 assert all(0<=row[k]<=1 for k in ['boundary_f1_5s','mean_action_segment_iou','step_omission_rate','composite_score'])
 assert abs(row['composite_score']-(row['boundary_f1_5s']+row['mean_action_segment_iou']+1-row['step_omission_rate'])/3)<1e-12
 if row['alias_of']:
  other=next(r for r in s['ranking'] if r['method']==row['alias_of'])
  assert row['composite_score']==other['composite_score'] and row['new_calls_this_condition']==0
canonical=[r for r in s['ranking'] if not r['alias_of']]
assert sum(r['input_tokens'] for r in canonical)==totals['input_tokens']
assert sum(r['output_tokens'] for r in canonical)==totals['output_tokens']
p=s['protocol'];assert sha(ROOT/p['video'])==p['source_sha256']
assert sha(OUT/'reference.json')==p['reference_sha256']
assert sha(OUT/'runner_at_detection.py')==p['source_code_sha256']
assert not read(OUT/'input_integrity.json')['errors']
query="SELECT json_build_object('input_tokens',sum(measured_input_tokens),'output_tokens',sum(measured_output_tokens),'cached_input_tokens',sum(measured_cached_input_tokens)) FROM recipe_pilot.model_usage_by_round WHERE experiment_key='all_methods_20261013';"
db=json.loads(handoff.sql('robotable_research',query).strip());assert db==totals,(db,totals)
final=ROOT/'experiments/archive/legacy/scripts/all_methods_benchmark.py';(OUT/'runner_final.py').write_bytes(final.read_bytes())
validation=dict(status='passed',conditions=77,unique_conditions=74,calls=calls,totals=totals,database_totals=db,final_reporting_source_sha256=sha(final))
(OUT/'validation.json').write_text(json.dumps(validation,indent=2),encoding='utf-8')
print(json.dumps(validation))
