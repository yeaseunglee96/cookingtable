"""Frozen initial AI100 development comparison. Never opens historical test4 arrays."""
import argparse, ast, hashlib, json, time, traceback
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timezone
import numpy as np, torch
from torch import nn
from torch.nn import functional as F
H=Path(__file__).resolve().parent;R=H.parents[2]
OLD=H.with_name('20261022_S15P31E109-134_ai50_best_embedding_signals')
LOCAL=H.with_name('20261026_S15P31E109-193_local_research')
MOBILE=H.with_name('20261026_S15P31E109-193_mobile_context')
CONTEXT=H.with_name('20261026_S15P31E109-193_context_confirm')
PREV=H.with_name('20261026_S15P31E109-193_reviewed_resume')
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for c in iter(lambda:f.read(1048576),b''):h.update(c)
 return h.hexdigest()
def dump(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');tmp.replace(p)
def extract(p,names,ns):
 tree=ast.parse(Path(p).read_text('utf-8-sig'));nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
 assert {n.name for n in nodes}==set(names)
 exec(compile(ast.Module(body=nodes,type_ignores=[]),str(p),'exec'),ns)
NS={'np':np,'torch':torch,'nn':nn,'F':F}
extract(OLD/'ai50_model.py',['merged_coverage','interval_mask','eligible_boundaries'],NS)
extract(OLD/'ai50_evaluate.py',['peaks','match_boundaries','counts_metric','short_boundaries'],NS)
extract(LOCAL/'run.py',['Head'],NS)
extract(CONTEXT/'run.py',['descriptors','Verifier'],NS)
extract(PREV/'paper_phase.py',['novelty_gpu','recursive'],NS)
def paths():
 parent=MOBILE/'runs/mobile_v1';best=next(x for x in read(parent/'results.json')['rows'] if x['id']==read(parent/'selection_freeze.json')['best'])
 assert best['id']=='m001' and best['window']=='short' and best['combine']=='verifier'
 return LOCAL/'runs/night_v1/trials/trial001/checkpoint.pt',parent/best['model_dir']/'step0800.pt',best
def protocol():
 b,v,best=paths();old=read(LOCAL/'runs/night_v1/results.json')['rows'][0]
 sources=[Path(__file__),OLD/'ai50_model.py',OLD/'ai50_evaluate.py',LOCAL/'run.py',CONTEXT/'run.py',MOBILE/'run.py',PREV/'paper_phase.py']
 return {'at':now(),'jira':'S15P31E109-200','source_sha256':{p.relative_to(R).as_posix():sha(p) for p in sources},
  'allocation_sha256':sha(H/'runs/allocation_v2/allocation.json'),'model_freeze':{'baseline_checkpoint':str(b.relative_to(R)),'baseline_checkpoint_sha256':sha(b),'mobile_checkpoint':str(v.relative_to(R)),'mobile_checkpoint_sha256':sha(v),'baseline_selection':{k:old['selection'][k] for k in ('threshold','nms_s')},'mobile_selection':{k:best['selection'][k] for k in ('threshold','nms_s')},'proposal_threshold':.1,'proposal_nms_s':1.},
  'candidate':{'parser':'recursive','width':2,'delta':.02,'add_if_distance_from_frozen_mobile_gt_s':3.,'selection':'fixed before AI100 quality; previous human16 folds selected this in5/6; sixth used localpeak width8/.02; no refitting or AI100 tuning'},
  'mask_primary':'COMMON support [sample i-11,sample i+8], entirely annotation-covered and no closed unknown overlap; require both edges exist and every difference-valid sample in support. Covers TCN layers ±7, difference derivative previous2, verifier base-score derivative previous1, neighboring localpeak ±1. Conservative index hull.',
  'mask_secondary':'Historical point mask = previous/current difference support closed guard, difference_valid. Separate sensitivity only; same thresholds/weights/no selection. Mobile proposals recalculated for each fixed mask.',
  'reference':'AI candidate times from boundary-supervision; point eligible after closed unknown/clip edge filtering; keep every eligible reference in FN denominator even if strict model context cannot predict near it. Short subset segments<=3s.',
  'metric':'maximum-cardinality one-to-one ±1/3/5s; primary3s, split/original totals; FP per eligible sampled minute is a sample-count proxy, not exact continuous duration',
  'scope':'125clip/96original development only (106 train +19 validation); historical exposed test4 not opened by this script; official final6 registry unknown; no independent generalization claim',
  'compute_budget':'one FP32 frozen TCN/MLP and w2 novelty perclip; two fixed mask sensitivities; no training/sweeps/paid API/downloads; STOP between clips',
  'novelty_support':'TSM diagonal width2 fixed MobileNet raw embeddings unit-normalized on GPU; parser accepts only common support valid positions; recursive node means use only valid candidates',
  'posthoc_promotion_allowed':False}
def mask_for(times,support,valid,meta,strict):
 point=NS['interval_mask'](support,meta)&valid
 if not strict:return point
 idx=np.arange(len(times));a=np.maximum(0,idx-11);b=np.minimum(len(times)-1,idx+8)
 span=np.column_stack([times[a],times[b]])
 bad=np.r_[0,np.cumsum(~valid)]
 return point&NS['interval_mask'](span,meta)&(idx>=11)&(idx+8<len(times))&((bad[b+1]-bad[a])==0)
def predictions(item,bscore,emb,verifier,vck,strict):
 mask=mask_for(item['times'],item['support'],item['valid'],item['meta'],strict)
 t=item['times'];p=NS['peaks'](t,bscore,mask,.1,1.)
 idx=np.searchsorted(t,p);scores=np.full(len(t),-1.,np.float32)
 x=NS['descriptors'](item,bscore,'embedding')[:,list(range(4))+list(range(4,12))+list(range(28,36))]
 with torch.inference_mode():
  if len(idx):scores[idx]=torch.sigmoid(verifier(torch.from_numpy(np.clip((x[idx]-vck['mean'])/vck['std'],-10,10)).cuda())).cpu().numpy()
 return mask,scores
def metric(rows,method):
 totals={str(t):[0,0,0] for t in (1,3,5)};per=[];by={};sn=sm=eligible=0
 for i in rows:
  pred=i['predictions'][method];ref=i['references'];short=i['short'];rr={'id':i['id'],'original_sha256':i['original'],'split':i['split'],'predictions_s':pred,'references_s':ref,'short_reference_count':len(short),'metrics':{}}
  source=by.setdefault(i['original'],{str(t):[0,0,0] for t in (1,3,5)})
  for tol in (1,3,5):
   pairs=NS['match_boundaries'](pred,ref,tol);n=[len(pairs),len(pred)-len(pairs),len(ref)-len(pairs)]
   rr['metrics'][str(tol)]={**NS['counts_metric'](*n),'pairs_s':pairs,'false_positives_s':[p for p in pred if p not in {a for a,b in pairs}],'missed_s':[r for r in ref if r not in {b for a,b in pairs}]}
   for j in range(3):totals[str(tol)][j]+=n[j];source[str(tol)][j]+=n[j]
   if tol==3:sm+=sum(s not in {b for a,b in pairs} for s in short)
  sn+=len(short);eligible+=i['eligible_samples'];per.append(rr)
 return {'micro':{t:NS['counts_metric'](*v) for t,v in totals.items()},'per_clip':per,'per_original':{s:{t:NS['counts_metric'](*v) for t,v in x.items()} for s,x in by.items()},'short_reference_count':sn,'short_missed':sm,'short_omission_rate':sm/sn if sn else None,'eligible_samples':eligible,'fp_per_eligible_sample_minute':totals['3'][1]/(eligible/60) if eligible else None}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');ap.add_argument('--run',default='frozen_compare_v1');a=ap.parse_args()
 if a.freeze_only:
  p=H/'comparison_freeze_v2.json';assert not p.exists();dump(p,protocol());print('comparison freeze written, no arrays/scores evaluated');return
 out=H/'runs'/a.run;out.mkdir(exist_ok=False)
 try:
  frozen=read(H/'comparison_freeze_v2.json')
  for p,d in frozen['source_sha256'].items():assert sha(R/p)==d,p
  assert read(H/'runs/feature_extract_v1/completion.json')['status']=='COMPLETE'
  dump(out/'protocol.json',frozen);rows=read(H/'runs/allocation_v2/allocation.json');selected=[x for x in rows if x['allocation']!='test'];assert len(selected)==125
  assert sha(H/'runs/allocation_v2/allocation.json')==frozen['allocation_sha256']
  torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
  b,v,_=paths();ck=torch.load(b,map_location='cpu',weights_only=False);vc=torch.load(v,map_location='cpu',weights_only=False)
  base=NS['Head'](len(ck['mean']),ck['spec']).cuda().eval();base.load_state_dict(ck['state_dict'])
  verifier=NS['Verifier'](len(vc['mean']),32).cuda().eval();verifier.load_state_dict(vc['state_dict'])
  sup=read(R/'data/ai_training_100_20261021/boundary-supervision.json');guards={x['clip_sha256']:x for x in sup['clips']}
  output={'strict':[],'historical_point_sensitivity':[]};receipts=[];start=time.perf_counter()
  for k,x in enumerate(selected):
   if (H/'STOP').exists():raise InterruptedError('STOP between clips')
   id=x['clip_sha256'];prior=x['prior_ai50_feature_cache'] or {'state':'not_in_prior_cache'};fp=Path(prior['path']) if prior['state']=='file_verified' else H/'features'/f'{id}.npz'
   assert sha(fp)==(prior['sha256'] if prior['state']=='file_verified' else read(fp.with_suffix('.json'))['npz_sha256'])
   t0=time.perf_counter()
   with np.load(fp,allow_pickle=False) as z:times=z['timestamps_s'].copy();diff=z['difference'].copy();valid=z['difference_valid'].copy();support=z['support_intervals_s'].copy();emb=z['embedding'].copy()
   project=read(R/x['project_path']);assert sha(R/x['project_path'])==x['project_sha256'];assert all(s['reviewed'] is False for s in project['segments'])
   guard=guards[id];meta={'duration_s':x['duration_s'],'segments':project['segments'],'boundary_times_s':[b['at_s'] for b in guard['boundary_candidates']],'unknown_intervals_closed_s':guard['unknown_boundary_intervals_closed_s']}
   refs=NS['eligible_boundaries'](meta).tolist();short=NS['short_boundaries'](meta)
   d=np.column_stack([diff,valid]).astype(np.float32);dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
   e=emb/np.maximum(np.linalg.norm(emb,axis=1,keepdims=True),1e-8)
   item={'id':id,'times':times,'features':{'difference':dx,'embedding':np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])},'support':support,'valid':valid,'meta':meta}
   with torch.inference_mode():bscore=torch.sigmoid(base(torch.from_numpy(np.clip((dx-ck['mean'])/ck['std'],-10,10).T.copy())[None].cuda()))[0].cpu().numpy()
   novelty=NS['novelty_gpu'](emb,2)
   coverage={}
   for key,strict in [('strict',True),('historical_point_sensitivity',False)]:
    mask,mscore=predictions(item,bscore,emb,verifier,vc,strict)
    bp=NS['peaks'](times,bscore,mask,frozen['model_freeze']['baseline_selection']['threshold'],3.)
    mp=NS['peaks'](times,mscore,mask,.25,3.)
    parsermask=mask.copy();parsermask[:2]=False;parsermask[-2:]=False
    spans=np.column_stack([times[np.maximum(0,np.arange(len(times))-2)],times[np.minimum(len(times)-1,np.arange(len(times))+2)]])
    parsermask&=NS['interval_mask'](spans,meta)
    indices,_=NS['recursive'](novelty,parsermask,2,.02);rp=[float(times[j]) for j in indices]
    cp=sorted(mp+[t for t in rp if all(abs(t-b)>3 for b in mp)])
    output[key].append({'id':id,'original':x['original_sha256'],'split':x['allocation'],'references':refs,'short':short,'eligible_samples':int(mask.sum()),'predictions':{'baseline':bp,'mobile':mp,'fixed_rescue':cp}})
    coverage[key]=int(mask.sum())
   rec={'id':id,'split':x['allocation'],'feature_sha256':sha(fp),'samples':len(times),'eligible_samples':coverage,'raw_reference_candidates':len(guard['boundary_candidates']),'eligible_references':len(refs),'masked_reference_candidates':len(guard['boundary_candidates'])-len(refs),'short_references':len(short),'cache_to_predictions_s':time.perf_counter()-t0}
   receipts.append(rec);dump(out/'progress.json',{'at':now(),'completed':k+1,'total':125,'latest':rec});dump(out/'receipts.json',receipts)
   if (k+1)%5==0:print('COMPARE',k+1,125,flush=True)
   dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now(),'role':'model_research','phase':'ai100_frozen_comparison','state':'COMPARING','current_action':f'고정 모델 비교 {k+1}/125클립 완료. 과거 평가4개는 제외 중입니다.','run_id':a.run,'progress':{'completed':k+1,'total':125,'unit':'개발 클립'},'latest_result':{'training':False,'policies_frozen':True},'evidence_paths':['comparison_freeze_v2.json',f'runs/{a.run}/progress.json'],'next_action':'125클립 종료 후 독립 집계·마스크 검증','limitations':['미검수 AI 참조','독립 최종평가 아님']})
  results={}
  for key,data in output.items():
   results[key]={scope:{m:metric([x for x in data if scope=='all_development' or x['split']==scope],m) for m in ('baseline','mobile','fixed_rescue')} for scope in ('all_development','train','validation')}
  dump(out/'predictions.json',output);dump(out/'results.json',results)
  dump(out/'completion.json',{'at':now(),'status':'COMPLETE','clips':125,'originals':len({x['original_sha256'] for x in selected}),'test4':False,'final6':False,'training':False,'wall_s':time.perf_counter()-start,'results_sha256':sha(out/'results.json'),'reference_status':'unreviewed_ai_only','promotion_allowed':False})
  print(json.dumps({k:{m:v['micro']['3'] for m,v in x['all_development'].items()} for k,x in results.items()},indent=2))
 except BaseException:
  dump(out/'failure.json',{'at':now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
