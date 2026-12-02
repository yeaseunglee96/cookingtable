"""Read-only diagnostic of frozen S1 outputs, fixed image caps, and A-only oracle ceilings."""
from pathlib import Path
import hashlib,itertools,json,sys,time,subprocess
import numpy as np
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]
E=ROOT/'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
sys.path.insert(0,str(E))
from train_v2 import order_frames,uniform_pair_indices,boundary_hits
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
pins={}
def read(p):
 p=Path(p);pins[str(p.relative_to(ROOT))]=sha(p);return json.loads(p.read_text(encoding='utf-8'))
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
start=time.perf_counter()
cohort=read(E/'runs/20261020_cohort_audit_v2/cohort.json')
old=read(E/'runs/20261020_full41_comparison_v2/curves.json')
pins[str((E/'train_v2.py').relative_to(ROOT))]=sha(E/'train_v2.py')
canonical={}
for row in old['uniform_pairs']['per_video']:canonical.setdefault(row['id'],row['references'])
data={}
files={'diff_tcn':E/'runs/20261020_full41_mobile_v2/diff_tcn_oof_scores.npz','vector_tcn':E/'runs/20261020_full41_mobile_v2/vector_tcn_oof_scores.npz','small_fusion':E/'runs/20261020_full41_mobile_v2/fusion_tcn_oof_scores.npz','large_fusion':E/'runs/20261020_full41_dino_v2/fusion_tcn_oof_scores.npz','rbf_adapter':E/'runs/20261020_nonlearned_dino_rbf_41_v2/rbf_persistence_scores.npz'}
for key,p in files.items():
 pins[str(p.relative_to(ROOT))]=sha(p)
 with np.load(p) as a:data[key]={v:a[v].copy() for v in a.files}
def hfast(times,b,gap):
 times=np.asarray(times);b=np.asarray(b);idx=np.searchsorted(times,b,side='left');ok=(idx>0)&(idx<len(times));r=np.zeros(len(b),bool);j=idx[ok]
 r[ok]=(times[j]-times[j-1]<=gap+1e-9)&(times[j-1]<b[ok])&(b[ok]<=times[j]);return r
def hindependent(times,b,gap):
 t=np.asarray(times);b=np.asarray(b)
 return np.any((t[:-1,None]<b)&(b<=t[1:,None])&((np.diff(t)<=gap+1e-9)[:,None]),axis=0) if len(t)>1 else np.zeros(len(b),bool)
def rates(times,refs,gap):
 a=[]
 for r in refs:
  b=r['boundaries'];hit=hfast(times,b,gap);assert np.array_equal(hit,hindependent(times,b,gap))
  if len(hit):a.append(float(hit.mean()))
 return float(np.mean(a))
def oracle_curve(times,refs,max_k,gap):
 # A boundary is credited exactly once by the edge between adjacent chosen frames.
 # For short edges reward is weighted boundaries in (left,right]; long edges earn zero.
 n=len(times);valid=[r for r in refs if r['boundaries']];c=np.zeros(n)
 for r in valid:
  for b in r['boundaries']:
   j=int(np.searchsorted(times,b,side='left'))
   if j<n:c[j]+=1/len(valid)/len(r['boundaries'])
 c=np.cumsum(c);dp=np.zeros(n);result={1:0.}
 lags=int(round(gap/(times[1]-times[0])))
 for k in range(2,max_k+1):
  new=np.r_[-np.inf,np.maximum.accumulate(dp)[:-1]]
  for lag in range(1,min(lags,n-1)+1):new[lag:]=np.maximum(new[lag:],dp[:-lag]+c[lag:]-c[:-lag])
  dp=new;result[k]=float(np.max(dp))
 return result
# Brute-force validation of the upper bound on many short grids, independent scoring.
cases=0
rng=np.random.default_rng(1801)
for n in [6,8,10]:
 times=np.arange(n)/2
 for trial in range(5):
  refs=[dict(boundaries=np.sort(rng.uniform(.01,times[-1],size=3)).tolist()),dict(boundaries=np.sort(rng.uniform(.01,times[-1],size=2)).tolist())]
  for gap in [1.,3.]:
   answers=oracle_curve(times,refs,min(5,n),gap)
   for k in range(2,min(5,n)+1):
    brute=max(np.mean([hindependent(times[list(idx)],r['boundaries'],gap).mean() for r in refs]) for idx in itertools.combinations(range(n),k))
    assert abs(brute-answers[k])<1e-12,(n,trial,gap,k,brute,answers[k])
    cases+=1
rows=[];reference_counts=[];all_segments=0
for v in cohort['videos']:
 vid=v['id'];refs=canonical[vid];n=len(data['small_fusion'][vid]);times=np.arange(n)/2
 assert all(len(a[vid])==n for a in data.values())
 for ref in v['references']:
  assert sha(ROOT/ref['review_path'])==ref['review_sha256'] and sha(ROOT/ref['csv_path'])==ref['csv_sha256']
  pins[ref['review_path']]=ref['review_sha256'];pins[ref['csv_path']]=ref['csv_sha256']
  all_segments+=len(ref['reviewed_segments'])
 reference_counts.append(dict(id=vid,group=v['source_group'],references=len(refs),boundaries=[len(r['boundaries']) for r in refs]))
 upper={g:oracle_curve(times,refs,min(40,n),g) for g in [1.,3.]}
 common_paths={r['review_path'] for r in v['references'] if r['in_dataset']}
 common_refs=[r for r in refs if r['path'] in common_paths]
 common_upper={g:oracle_curve(times,common_refs,min(40,n),g) for g in [1.,3.]} if common_refs else None
 methods={key:order_frames(a[vid]) for key,a in data.items()}
 for k in [10,20,40]:
  count=min(k,n)
  selections={m:np.sort(order[:count]) for m,order in methods.items()}
  selections['uniform_frames']=np.unique(np.rint(np.linspace(0,n-1,count)).astype(int))
  selections['uniform_pairs']=uniform_pair_indices(n,count)
  for method,idx in selections.items():
   t=times[idx];assert len(t)==count==len(set(t))
   cover=[];short=[];common_cover=[]
   for r in v['references']:
    observed=[];small=[]
    for s in r['reviewed_segments']:
     hit=bool(np.any((t>=s['start_s'])&(t<s['end_s'])))
     observed.append(hit)
     if s['end_s']-s['start_s']<=3.:small.append(hit)
    cover.append(float(np.mean(observed)))
    if r['in_dataset']:common_cover.append(float(np.mean(observed)))
    if small:short.append(float(np.mean(small)))
   a1=rates(t,refs,1.);a3=rates(t,refs,3.)
   assert a1<=upper[1.][count]+1e-10 and a3<=upper[3.][count]+1e-10
   if count==n:assert abs(a1-1)<1e-12 and abs(a3-1)<1e-12
   common=None if not common_refs else dict(A1=rates(t,common_refs,1.),A3=rates(t,common_refs,3.),oracle_A1=common_upper[1.][count],oracle_A3=common_upper[3.][count],segment_observation=float(np.mean(common_cover)))
   rows.append(dict(id=vid,group=v['source_group'],in_common=any(r['in_dataset'] for r in v['references']),common_32_original_reference=common,method=method,cap=k,selected_frames=count,
                    selected_times_s=t.tolist(),A1=a1,A3=a3,oracle_A1=upper[1.][count],oracle_A3=upper[3.][count],segment_observation=float(np.mean(cover)),
                    short_segment_observation=None if not short else float(np.mean(short)),max_unobserved_gap_s=float(np.diff(np.r_[0.,t,v['duration_s']]).max())))
summary={}
for method in sorted({r['method'] for r in rows}):
 summary[method]={}
 for k in [10,20,40]:
  chosen=[r for r in rows if r['method']==method and r['cap']==k]
  summary[method][str(k)]={field:float(np.mean([r[field] for r in chosen])) for field in ['A1','A3','oracle_A1','oracle_A3','segment_observation','max_unobserved_gap_s']}
  summary[method][str(k)].update(videos=len(chosen),unique_frames=sum(r['selected_frames'] for r in chosen),worst_video_A1=min(r['A1'] for r in chosen),p10_video_A1=float(np.quantile([r['A1'] for r in chosen],.1)),
                               zero_hit_videos_A1=sum(r['A1']==0 for r in chosen),short_segment_observation_macro=float(np.mean([r['short_segment_observation'] for r in chosen if r['short_segment_observation'] is not None])))
common_summary={}
for method in summary:
 common_summary[method]={}
 for k in [10,20,40]:
  subset=[r for r in rows if r['method']==method and r['cap']==k and r['common_32_original_reference'] is not None]
  assert len(subset)==32
  common_summary[method][str(k)]={field:float(np.mean([r['common_32_original_reference'][field] for r in subset])) for field in ['A1','A3','oracle_A1','oracle_A3','segment_observation']}
# Two-person reference diagnostic; ordinal comparison only when exact interval text order agrees.
pair=next(v for v in cohort['videos'] if len(v['references'])>1)
r1,r2=pair['references'];b1=np.array(canonical[pair['id']][0]['boundaries']);b2=np.array(canonical[pair['id']][1]['boundaries'])
same_text=[s['label'] for s in r1['reviewed_segments']]==[s['label'] for s in r2['reviewed_segments']]
def match_f1(a,b,tol):
 d=np.zeros((len(a)+1,len(b)+1),int)
 for i in range(1,len(a)+1):
  for j in range(1,len(b)+1):
   d[i,j]=max(d[i-1,j],d[i,j-1],d[i-1,j-1]+int(abs(a[i-1]-b[j-1])<=tol+1e-9))
 hits=int(d[-1,-1]);return dict(matched=hits,F1=2*hits/(len(a)+len(b)))
rater=dict(video_id=pair['id'],videos_with_multiple_exact_video_references=1,total_videos=41,references=2,independent_blind_annotation_verified=False,
           same_text_order=same_text,boundary_counts=[len(b1),len(b2)],one_to_one_match={str(t):match_f1(b1,b2,t) for t in [.5,1.,2.,3.]},
           limitation='One pair of checked personal references; shared draft ancestry/annotator independence not established. Not a population estimate of human uncertainty. Source-related edits with different timelines are not additional exact-video raters.')
if same_text and len(b1)==len(b2):rater['ordinal_boundary_abs_delta_s']=np.abs(b1-b2).tolist()
dump(OUT/'fixed_cap_diagnostics.json',dict(summary=summary,common_32_original_references=common_summary,per_video=rows,reference_inventory=reference_counts,rater_pair=rater))
assert all(sha(ROOT/p)==h for p,h in pins.items())
dump(OUT/'diagnostic_protocol.json',dict(jira='S15P31E109-101',status='completed',kind='Exploratory reanalysis of frozen development-exposed OOF outputs; not new training or a production benchmark',caps=[10,20,40],gaps_s=[1,3],
 oracle='Exact dynamic program maximizing the mean reference A of one shared frame set per video, with ground-truth access, under count cap on the actual 2fps grid. A-only upper bound; not a feasible selector, semantic upper bound, or perfect S3.',
 oracle_bruteforce_conditions=cases,oracle_bruteforce_passed=True,independent_interval_checks=True,source_files_unchanged=True,
 input_sha256=pins,source_sha256=sha(__file__),selected_conditions=len(rows),checked_segments=all_segments,seconds=time.perf_counter()-start,paid_calls=0,new_model_inference=0,training_runs=0))
print(json.dumps(dict(status='completed',conditions=len(rows),oracle_validation_cases=cases,summary={m:summary[m] for m in ['uniform_frames','small_fusion','large_fusion']},rater_pair=rater)))

