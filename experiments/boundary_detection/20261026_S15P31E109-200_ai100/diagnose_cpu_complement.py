"""Fixed-policy accounting and leave-one-original-out sensitivity, no reselection."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metric(tp,fp,fn):return {'tp':tp,'fp':fp,'fn':fn,'precision':tp/(tp+fp) if tp+fp else 0.,'recall':tp/(tp+fn) if tp+fn else 0.,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.}
def feasible(a,b):return a['precision']>=b['precision'] and a['recall']>=b['recall'] and a['f1']>b['f1']+1e-12
def main():
 assert read(H/'runs/cpu_tree_complement_verification_v1/verification.json')['status']=='PASS';out=H/'runs/cpu_tree_complement_accounting_v1';out.mkdir(exist_ok=False);parent=read(H/'runs/native_extension_union_v1/results.json');current=read(H/'runs/cpu_tree_complement_v1/results.json');base={x['id']:x for x in parent['all_development']['per_clip']};new={x['id']:x for x in current['all_development']['per_clip']};detail=[]
 for row in read(H/'runs/cpu_tree_complement_v1/predictions.json'):
  id=row['id'];bp=base[id]['metrics']['3']['pairs_s'];np=new[id]['metrics']['3']['pairs_s'];oldmatched={p for p,r in bp};newmatched={p for p,r in np};oldref={r for p,r in bp};newref={r for p,r in np};old=set(row['protected_native_predictions']);added=set(row['added_tree_predictions']);assert old<=set(row['predictions']['complementary_union']);matched=added&newmatched;unmatched=added-newmatched;lost=oldmatched-newmatched;gained=(newmatched&old)-oldmatched;tp=len(matched)-len(lost)+len(gained);fp=len(unmatched)+len(lost)-len(gained)
  assert tp==new[id]['metrics']['3']['tp']-base[id]['metrics']['3']['tp'] and fp==new[id]['metrics']['3']['fp']-base[id]['metrics']['3']['fp']
  detail.append({'id':id,'original':row['original'],'split':row['split'],'added':len(added),'added_matched':len(matched),'added_unmatched':len(unmatched),'old_prediction_lost_match':len(lost),'old_prediction_gained_match':len(gained),'net_tp':tp,'net_fp':fp,'newly_matched_reference_count':len(newref-oldref),'previous_reference_lost_match':len(oldref-newref)})
 totals={}
 for scope in ('all_development','train','validation'):
  subset=[x for x in detail if scope=='all_development' or x['split']==scope];totals[scope]={k:sum(x[k] for x in subset) for k in ['added','added_matched','added_unmatched','old_prediction_lost_match','old_prediction_gained_match','net_tp','net_fp','newly_matched_reference_count','previous_reference_lost_match']}
 old=parent['validation']['micro']['3'];now=current['validation']['micro']['3'];assert feasible(now,old);loo=[];keys=('tp','fp','fn')
 for original,p in parent['validation']['per_original'].items():
  n=current['validation']['per_original'][original];b=metric(*(old[k]-p['3'][k] for k in keys));a=metric(*(now[k]-n['3'][k] for k in keys));loo.append({'omitted_original_sha256':original,'remaining_references':a['tp']+a['fn'],'parent':b,'fixed_complement':a,'same_rule_feasible':feasible(a,b),'precision_margin_pp':(a['precision']-b['precision'])*100})
 assert len(loo)==19;plusfp=metric(now['tp'],now['fp']+1,now['fn'])
 result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'totals':totals,'validation_precision_margin_pp':(now['precision']-old['precision'])*100,'leave_one_original_out':{'originals':19,'same_rule_pass':sum(x['same_rule_feasible'] for x in loo),'same_rule_fail':sum(not x['same_rule_feasible'] for x in loo),'min_precision_margin_pp':min(x['precision_margin_pp'] for x in loo),'max_precision_margin_pp':max(x['precision_margin_pp'] for x in loo),'interpretation':'Post-selection descriptive sensitivity of SAMEfixedpolicy; no retraining/threshold search/reselection,not independent folds or significance test'},'hypothetical_one_extra_FP':{'counts':plusfp,'same_rule_feasible':feasible(plusfp,old),'interpretation':'Arithmetic stress scenario only,not an observed relabeling or altered result'},'config_evaluation_count_unchanged':120,'new_policy_or_fit':False,'raw_labels_predictions_unchanged':True,'human_flags_changed':False,'historical4_accessed':False,'paid_calls':0,'parent_results_sha256':sha(H/'runs/native_extension_union_v1/results.json'),'current_results_sha256':sha(H/'runs/cpu_tree_complement_v1/results.json')}
 for name,x in [('summary.json',result),('per_clip.json',detail),('leave_one_original_out.json',loo)]: (out/name).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
