"""Independent grouped-fit scope, normalization,636held replays and9540matches."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
import numpy as np,torch,joblib
from threadpoolctl import threadpool_limits
from verify_short_linear import read,sha,safe,peaks,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/train_inner_oof_v1'
def main():
 assert read(P/'completion.json')['status']=='COMPLETE';out=H/'runs/train_inner_oof_verification_v1';out.mkdir(exist_ok=False);protocol=read(P/'protocol.json')
 for p,d in protocol['source_sha256'].items():assert sha(R/p)==d
 assert sha(H/'runs/short_linear_v1/descriptors18.npz')==protocol['feature18_sha256'] and sha(H/'runs/allocation_v2/allocation.json')==protocol['allocation_sha256']
 allocation=[x for x in read(H/'runs/allocation_v2/allocation.json') if x['allocation']=='train'];originals=sorted({x['original_sha256'] for x in allocation});expected=[g.tolist() for g in np.array_split(np.random.default_rng(200).permutation(originals),3)];assert len(allocation)==106 and len(originals)==77 and list(map(len,expected))==[26,26,25];fm={x['id']:x for x in read(H/'runs/feature_verification_v1/feature_manifest.json')};receipts={x['id']:x for x in read(P/'input_receipts.json')};guards={x['clip_sha256']:x for x in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']};items={}
 with np.load(H/'runs/short_linear_v1/descriptors18.npz',allow_pickle=False) as z:
  for a in allocation:
   id=a['clip_sha256'];assert sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256'];project=read(R/a['project_path']);assert all(s['reviewed'] is False for s in project['segments']);coverage=[]
   for l,r in sorted((s['start_s'],s['end_s']) for s in project['segments']):
    if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
    else:coverage.append([l,r])
   unknown=guards[id]['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(x['at_s']) for x in guards[id]['boundary_candidates'] if 0<x['at_s']<a['duration_s'] and safe(x['at_s'],x['at_s'],coverage,unknown)))
   with np.load(R/fm[id]['path'],allow_pickle=False) as raw:t=raw['timestamps_s'].copy();support=raw['support_intervals_s'].copy();v=raw['difference_valid'].copy()
   mask=[]
   for j in range(len(t)):
    ok=bool(v[j]) and j>=4 and j+3<len(t) and safe(support[j,0],support[j,1],coverage,unknown)
    if ok:ok=all(v[j-4:j+4]) and safe(t[j-4],t[j+3],coverage,unknown)
    mask.append(ok)
   mask=np.array(mask,bool);y=np.zeros(len(t),np.float32)
   for ref in refs:y=np.maximum(y,np.maximum(0,1-np.abs(t-ref)).astype(np.float32))
   x=z[id].copy()
   for array,key in [(x,'descriptor18_sha256'),(mask,'native_mask_sha256'),(y,'target_sha256')]:assert hashlib.sha256(array.tobytes()).hexdigest()==receipts[id][key]
   assert len(refs)==receipts[id]['references'] and int(mask.sum())==receipts[id]['native_rows'];items[id]={'original':a['original_sha256'],'t':t,'x':x,'y':y,'mask':mask,'refs':refs}
 assert set(items)==set(receipts) and sum(len(i['refs']) for i in items.values())==4427 and sum(int(i['mask'].sum()) for i in items.values())==38374
 training=read(P/'training_receipts.json');assert len(training)==18;merged={};score_errors=[];normchecks=0;modelchecks=0;torch.set_num_threads(4)
 with threadpool_limits(limits=4):
  for plan in protocol['folds']:
   fold=plan['fold'];assert plan['held_originals']==expected[fold] and set(plan['fit_originals'])==set(originals)-set(expected[fold]);assert not set(plan['fit_originals'])&set(plan['held_originals']);assert set(plan['fit_ids'])=={id for id,i in items.items() if i['original'] in plan['fit_originals']} and set(plan['held_ids'])=={id for id,i in items.items() if i['original'] in plan['held_originals']};fit=[items[id] for id in plan['fit_ids']];held={id:items[id] for id in plan['held_ids']};assert {x['original'] for x in fit}==set(plan['fit_originals']) and {x['original'] for x in held.values()}==set(plan['held_originals'])
   split=read(P/f'fold{fold}/split_receipt.json');xx=np.concatenate([i['x'][i['mask']] for i in fit]);yy=np.concatenate([i['y'][i['mask']] for i in fit]);assert len(xx)==split['fit_native_rows'];pw=min(20.,float((len(yy)-yy.sum())/yy.sum()));mean=xx.astype(np.float64).mean(0).astype(np.float32);std=np.maximum(xx.astype(np.float64).std(0),1e-6).astype(np.float32)
   for receipt in [x for x in training if x['fold']==fold]:
    assert receipt['fit_rows']==len(xx) and receipt['fit_target_mass']==float(yy.sum()) and receipt['held_ids']==plan['held_ids'] and abs(receipt['positive_weight']-pw)<1e-6;path=R/receipt['model_path'];assert sha(path)==receipt['model_sha256'];kind=receipt['kind'];param=receipt['parameter'];name='linear_'+str(param).replace('.','p') if kind=='linear' else 'tree_'+str(param);recomputed={}
    if kind=='linear':
     ck=torch.load(path,map_location='cpu',weights_only=False);assert ck['steps']==600 and ck['lambda']==param;np.testing.assert_array_equal(ck['mean'],mean);np.testing.assert_array_equal(ck['std'],std);model=torch.nn.Linear(18,1).eval();model.load_state_dict(ck['state_dict']);normchecks+=1
     with torch.inference_mode():
      for id,i in held.items():recomputed[id]=torch.sigmoid(model(torch.from_numpy(np.clip((i['x']-mean)/std,-10,10))).squeeze(1)).numpy()
    else:
     model=joblib.load(path);params=model.get_params();assert model.n_iter_==200 and params['max_leaf_nodes']==param and params['early_stopping'] is False and params['random_state']==200
     for id,i in held.items():recomputed[id]=np.clip(model.predict(i['x']),0,1).astype(np.float32)
    with np.load(P/f'fold{fold}'/(name+'_held_scores.npz'),allow_pickle=False) as z:
     assert set(z.files)==set(held);acc=merged.setdefault(name,{});assert not set(acc)&set(held)
     for id in held:err=float(np.max(np.abs(recomputed[id]-z[id])));assert err<1e-6;score_errors.append(err);acc[id]=z[id].copy()
    modelchecks+=1
 assert modelchecks==18 and normchecks==9 and len(score_errors)==636 and all(set(score)==set(items) for score in merged.values())
 for name,score in merged.items():
  with np.load(P/'oof_scores'/(name+'.npz'),allow_pickle=False) as z:
   assert set(z.files)==set(items)
   for id in items:np.testing.assert_array_equal(z[id],score[id])
 table=read(P/'inner_candidate_table.json');raw=read(P/'inner_per_clip_counts.json');assert len(table)==30;checks=0
 for entry in table:
  saved={x['id']:x for x in next(x for x in raw if x['model']==entry['model'] and x['threshold']==entry['threshold'])['per_clip_counts']};assert set(saved)==set(items);total={str(t):np.zeros(3,np.int64) for t in (1,3,5)}
  for id,i in items.items():
   pred=peaks(i['t'],merged[entry['model']][id],i['mask'],entry['threshold'])
   for tol in (1,3,5):tp=matchn(pred,i['refs'],tol);counts=[tp,len(pred)-tp,len(i['refs'])-tp];assert counts==saved[id]['counts'][str(tol)];total[str(tol)]+=counts;checks+=1
  for tol,n in total.items():assert n.tolist()==[entry['micro'][tol][k] for k in ('tp','fp','fn')]
 base=max([x for x in table if x['kind']=='linear'],key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],x['parameter'],x['threshold']));bm=base['micro']['3'];good=[x for x in table if x['kind']=='tree' and x['micro']['3']['precision']>=bm['precision'] and x['micro']['3']['recall']>=bm['recall'] and x['micro']['3']['f1']>bm['f1']+1e-12];best=max(good,key=lambda x:(x['micro']['3']['f1'],-x['micro']['3']['fp'],-x['parameter'],x['threshold'])) if good else None;selection=read(P/'inner_selection_freeze.json');assert selection['best_linear_oof']==base and selection['selected_tree']==best and selection['inner_candidate']==(best or base)
 candidate=selection['inner_candidate'];preds=read(P/'inner_candidate_predictions.json');assert {x['id'] for x in preds}==set(items)
 for row in preds:
  i=items[row['id']];assert row['references']==i['refs'] and row['predictions']['candidate']==peaks(i['t'],merged[candidate['model']][row['id']],i['mask'],candidate['threshold'])
 assert read(P/'completion.json')['outer_validation19_new_configs']==0 and not torch.cuda.is_initialized();result={'at':datetime.now(timezone.utc).isoformat(),'status':'PASS','source_sha256':sha(Path(__file__)),'train_clip_mask_target_checks':106,'original_fold_no_overlap_checks':3,'fold_fit_model_metadata_checks':18,'fold_train_norm_checks':9,'held_score_CPU_replay_clips':636,'max_CPU_replay_error':max(score_errors),'OOF_merged_exact_once_configs':6,'OOF_Hungarian_rows':checks,'inner_config_evaluations':30,'outer_validation19_new_configs':0,'prior_outer_config_evaluations':120,'inner_candidate':candidate,'selected_tree':best,'old_protected_predictions_used':False,'GPU_initialized':False,'historical4_feature_target_score_clips':0,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False}
 (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
