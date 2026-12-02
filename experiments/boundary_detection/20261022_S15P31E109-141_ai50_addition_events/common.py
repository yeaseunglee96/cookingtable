"""AI50-only addition experiment. Helpers do not change source annotations."""
import hashlib,json,pathlib,re,time,os
import numpy as np
H=pathlib.Path(__file__).resolve().parent
R=H.parents[2]
OLD=H.parent/'20261022_S15P31E109-128_modular_ai50'
GEMMA=H.parent/'20261022_S15P31E109-134_ai50_best_embedding_signals'
CASE='bcf4b4eacff3'
def read(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def dump(p,x):
 p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
def is_addition(label):
 return bool(re.match(r'^(Adding |Pouring |Sprinkling |Seasoning |Squeezing .*juice|Cracking .* into )',label,re.I))
def videos(): return read(OLD/'data/dataset.json')['videos']
def mask(times,v):
 m=np.ones(len(times),bool)
 for a,b in v['unknown_intervals_closed_s']:m&=~((times>=a-1e-8)&(times<=b+1e-8))
 return m
def events(v):
 rows=[]
 for j,s in enumerate(v['segments']):
  if is_addition(s['label']):
   a,b=s['start_s'],s['end_s'];valid=bool(mask(np.array([a,b,(a+b)/2]),v).all())
   rows.append(dict(start_s=a,end_s=b,label=s['label'],segment_index=j,reviewed=s['reviewed'],eligible=valid))
 return rows
def freeze_protocol():
 p=H/'protocol.json'
 if p.exists():return read(p)
 vs=videos();splits={s:[v['id'] for v in vs if v['split']==s] for s in ['train','validation','test']}
 orig={s:{v['original_sha256'] for v in vs if v['split']==s} for s in splits}
 assert not(orig['train']&orig['validation'] or orig['train']&orig['test'] or orig['validation']&orig['test'])
 case=next(v for v in vs if v['id'].startswith(CASE));assert case['split']=='validation'
 cfg=dict(schema='ai50-addition-events-v1',jira='S15P31E109-141',dataset_sha256=sha(OLD/'data/dataset.json'),
  reference='unreviewed AI only; explicit AI50 user authorization; never human GT',historical32_inputs=0,
  splits=splits,case=case['id'],selection_validation=[v['id'] for v in vs if v['split']=='validation' and v['original_sha256']!=case['original_sha256']],
  case_role='Previously observed failure; excluded from SGD, normalization, checkpoint/threshold/architecture selection. Case-driven development, not blind test.',
  addition_rule='English label regex: ^(Adding |Pouring |Sprinkling |Seasoning |Squeezing .*juice|Cracking .* into ). Broad ingredient additions including pouring/transfers, not exclusive butter.',
  event_eligibility='Both boundaries and center outside closed unknown masks. Excluded events are ignored, not negatives, in event matching.',
  sampling_hz=5,encoder='Frozen ImageNet MobileNetV3Small spatial 2x2 pooling 2304D, 3x3 absolute RGB/gray difference45D and RGB means27D; no object tracker or hand-specific ROI',
  gemma='Frozen existing AI50-only Gemma768D + absolute previous sampled change768D. 5Hz branch uses previous observed1Hz vector (zero-order hold).',
  arms={'gemma1_short':[1,2],'gemma1_long':[1,2,4],'spatial5_short':[1,2,4],'spatial5_long':[1,2,4,8]},
  context_seconds={'gemma1_short':3,'gemma1_long':7,'spatial5_short':1.4,'spatial5_long':3},
  width=32,seeds=[104,205],steps=800,lr=.001,batch=12,crop=128,weight_decay=.0001,
  targets='4 heads: event occupancy, event center heatmap, log1p(left distance seconds), log1p(right distance seconds). Center sigma=max(.25,min(1,duration/4)). Duration supervision within1sigma center.',
  training_sampling='50% uniform training clip/time; 50% eligible addition centered crop with random jitter. Full selected checkpoint minimizes validation loss excluding case.',
  loss='weighted BCE occupancy + weighted BCE center +0.5 SmoothL1 left/right log1p distance; train-only weights capped20',
  decode='center local maxima and duration regression; interval IoU NMS0.3, no2second boundary NMS. Score=sqrt(center*occupancy). Clip interval to video.',
  threshold_grid=[.05,.1,.15,.2,.25,.3,.35,.4,.45,.5,.55,.6,.65,.7,.75,.8,.85,.9,.95],
  selection='2seed ensemble; threshold/arm maximizing micro event F1 at tIoU0.3 over15 validation originals excluding case; ties recall then higher threshold.',
  metrics='one-to-one max-cardinality event matching tIoU0.3 and0.5; start+end within1second. Case240-265s; full validation and previously exposed4-original devtest.',
  fusion='Parallel union of frozen134 fusion7_context boundary detections and new paired event start/end; do not apply old2second NMS to new pairs.',
  test_status='Already exposed development test4, never claimed blind holdout',paid_provider_calls=0,source_review_flag_edits=0)
 dump(p,cfg);dump(H/'event-audit.json',{v['id']:events(v) for v in vs})
 dump(H/'coordination.json',dict(jira=cfg['jira'],purpose='AI50-only repeated addition event detector',claimed_path=str(H.relative_to(R)),validation=cfg['metrics'],dependencies=['128 frozen dataset/media','134 Gemma features/frozen base outputs'],shared_index='Another session holds experiments/index.csv; keep pending record until claim available'))
 return cfg
