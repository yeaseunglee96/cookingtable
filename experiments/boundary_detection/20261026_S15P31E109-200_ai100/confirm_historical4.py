"""Same frozen engine, only cohort/report scope adapted for exposed historical4."""
import ast,inspect,json,time,sys
from pathlib import Path
import compare as core
H=core.H;R=core.R
class ScopeOnly(ast.NodeTransformer):
 def __init__(self):self.changes=[]
 def visit_Compare(self,node):
  self.generic_visit(node)
  if isinstance(node.left,ast.Subscript) and isinstance(node.left.value,ast.Name) and node.left.value.id=='x' and isinstance(node.left.slice,ast.Constant) and node.left.slice.value=='allocation' and len(node.ops)==1 and isinstance(node.ops[0],ast.NotEq) and len(node.comparators)==1 and isinstance(node.comparators[0],ast.Constant) and node.comparators[0].value=='test':
   node.ops=[ast.Eq()];self.changes.append('allocation !=test -> ==test')
  return node
 def visit_Constant(self,node):
  if type(node.value)==int and node.value==125:node.value=4;self.changes.append('cohort/progress count125->4')
  elif node.value=='all_development':node.value='historical_exposed_confirmation';self.changes.append('report scope label')
  elif isinstance(node.value,str):node.value=node.value.replace('/125','/4')
  return node
 def visit_Tuple(self,node):
  self.generic_visit(node)
  if [x.value if isinstance(x,ast.Constant) else None for x in node.elts]==['historical_exposed_confirmation','train','validation']:
   node.elts=[ast.Constant('historical_exposed_confirmation'),ast.Constant('test')];self.changes.append('report scopes -> historical confirmation/test')
  return node
 def visit_Dict(self,node):
  self.generic_visit(node)
  for i,k in enumerate(node.keys):
   if isinstance(k,ast.Constant) and k.value=='test4' and isinstance(node.values[i],ast.Constant) and node.values[i].value is False:
    node.values[i]=ast.Constant(True);self.changes.append('completion test4 opened flag true')
  return node
def main():
 assert sys.argv[sys.argv.index('--run')+1]=='historical4_confirm_v1'
 freeze=core.read(H/'comparison_freeze_v2.json');parent=H/'runs/frozen_compare_v2/results.json'
 assert core.read(H/'runs/result_verification_v1/verification.json')['status']=='PASS'
 for p,d in freeze['source_sha256'].items():assert core.sha(R/p)==d
 rows=[x for x in core.read(H/'runs/allocation_v2/allocation.json') if x['allocation']=='test']
 assert len(rows)==4 and len({x['original_sha256'] for x in rows})==4
 tree=ast.parse(inspect.getsource(core.main));adapter=ScopeOnly();tree=adapter.visit(tree);ast.fix_missing_locations(tree)
 assert adapter.changes.count('allocation !=test -> ==test')==1
 generated=H/'historical4_main_generated.py';assert not generated.exists();generated.write_text(ast.unparse(tree)+'\n','utf-8')
 protocol={'at':core.now(),'jira':'S15P31E109-200','authorization':'Coordinator explicit instruction after initial125 verified: finish AI100 using unchanged frozen policy on historically exposed4; no tuning/selection',
  'scope':'4clips/4originals, historically evaluated and published in Task128; reuse confirmation only, NOT independent holdout; keep separate from initial125 primary',
  'cohort':[{'clip_sha256':x['clip_sha256'],'original_sha256':x['original_sha256'],'labels_sha256':x['labels_sha256'],'project_sha256':x['project_sha256']} for x in rows],
  'parent125_results_sha256':core.sha(parent),'model_policy_freeze_sha256':core.sha(H/'comparison_freeze_v2.json'),'allocation_sha256':core.sha(H/'runs/allocation_v2/allocation.json'),
  'unchanged_core_sha256':core.sha(H/'compare.py'),'scope_adapter_sha256':core.sha(Path(__file__)),'generated_main_sha256':core.sha(generated),'scope_only_changes':adapter.changes,
  'model_weights_thresholds_normalization_encoder_masks_matching_unchanged':True,'previous125_metrics_seen':True,'selection_or_training_after125':False,'official_final6_opened':False,'paid_calls':0,'promotion_allowed':False}
 protocolpath=H/'historical4_freeze.json';assert not protocolpath.exists();core.dump(protocolpath,protocol)
 original_dump=core.dump;events=[]
 def dump(p,x):
  if p.name=='protocol.json':x={'historical4_confirmation':protocol,'unchanged_model_policy':x}
  if p.name=='live_status.json':
   x.update({'phase':'historical4_reuse_confirmation','state':'CONFIRMING_HISTORICAL4','current_action':f'과거 노출 평가4개를 같은 고정 정책으로 별도 확인 중: {x["progress"]["completed"]}/4','next_action':'125개 원결과와 분리 검산하고100원본/129클립 범위 인계','limitations':['미검수 AI 참조','과거 노출4개, 독립holdout 아님','125결과 이후 정책·마스크·모델 변경0']})
  for attempt in range(40):
   try:return original_dump(p,x)
   except PermissionError as e:
    events.append({'at':core.now(),'path':str(p.relative_to(H)),'attempt':attempt+1,'error':str(e)})
    if attempt==39:raise
    time.sleep(min(.025*(attempt+1),.5))
 core.dump=dump
 try:
  exec(compile(tree,str(generated),'exec'),core.__dict__);core.main()
 finally:
  out=H/'runs/historical4_confirm_v1'
  if out.exists():dump(out/'scope_and_io_addendum.json',{'at':core.now(),'protocol_sha256':core.sha(protocolpath),'parent125_results_sha256_unchanged':core.sha(parent)==protocol['parent125_results_sha256'],'retry_events':events,'training':False,'selection':False})
if __name__=='__main__':main()
