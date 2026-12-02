"""Matched full-video S1 -> S2 -> image-only Luna -> S4 benchmark.

Historical PDF-only names are explicitly reconstructed comparison variants,
not claimed identical reproductions. No GT enters detectors or frame allocation.
"""
import argparse,csv,hashlib,html,inspect,json,math,os,shutil,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import cv2,numpy as np
from PIL import Image,ImageDraw

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT=ROOT/'experiments/boundary_detection/all_methods_20261013'
VIDEO=ROOT/'video/불고기_480p_16m26s_f7e32e89f159/불고기_480p_16m26s_f7e32e89f159.mp4'
OLD=ROOT/'experiments/review_loop/bulgogi_tracked'
DURATION=986.;FPS=2;BUDGET=422;K=math.ceil(DURATION/60*3)
MODEL='gpt-6-luna';CONFIG=dict(version=1,video=str(VIDEO.relative_to(ROOT)),duration_s=DURATION,scan_fps=2,frame_budget=BUDGET,candidate_budget=K,guard_step_s=10,dense_radius_s=2,frame_grid_s=.5,frames_per_call=54,tile_pixels=[512,288],tile_capacity=9,model=MODEL,reasoning_effort='low',repeats=1,primary_boundary_tolerance_s=5,step_match_iou=.5,composite_weights=[1/3]*3,reference_status='frozen Codex development reference; not human GT; six nonempty broad phases; tiny/repeated additions excluded',scope='S1 methods all get identical S2/VLM/S4; input-format arms separately tagged; single development video',original_pdf_reproduction=False)
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');tmp.replace(p)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def normalize(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-9)
def pct(x):
 from scipy.stats import rankdata
 return rankdata(x,method='average')/len(x)
def hist(im,mask=None):
 hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
 hs=cv2.calcHist([hsv],[0,1],mask,[24,16],[0,180,0,256]).ravel()
 v=cv2.calcHist([hsv],[2],mask,[16],[0,256]).ravel()
 return hs/max(hs.sum(),1),v/max(v.sum(),1)
def bh(a,b):return np.sqrt(np.maximum(0,1-np.minimum(1,np.sqrt(np.maximum(a,0)*np.maximum(b,0)).sum(axis=-1))))
def adjacent(h):return np.r_[0,bh(h[1:],h[:-1])]
def tw(x,w=10,kind='cos'):
 c=np.vstack([np.zeros((1,x.shape[1])),np.cumsum(x,axis=0)]);n=len(x);s=np.zeros(n)
 idx=np.arange(w,n-w+1);a=(c[idx]-c[idx-w])/w;b=(c[idx+w]-c[idx])/w
 s[idx]=bh(a,b) if kind=='bh' else 1-(normalize(a)*normalize(b)).sum(axis=1)
 return s

def features():
 OUT.mkdir(parents=True,exist_ok=True)
 basic=OUT/'features/basic.npz'
 if not basic.exists():
  cap=cv2.VideoCapture(str(VIDEO));fps=cap.get(cv2.CAP_PROP_FPS);tracks=read(OLD/'signals.json');blocks={v:[] for v in ['full_hs','full_v','center_hs','center_v','fixed_hs','fixed_v','tracked_hs','tracked_v']};grays=[];times=[];prev=None
  indices={round(t*fps):i for i,t in enumerate(np.arange(0,DURATION,.5))};start=time.monotonic()
  fixedmask=np.zeros((240,427),np.uint8);cv2.ellipse(fixedmask,(115,125),(101,90),0,0,360,255,-1)
  folder=OUT/'features/rgb';folder.mkdir(parents=True,exist_ok=True)
  for index in range(int(cap.get(cv2.CAP_PROP_FRAME_COUNT))):
   if not cap.grab():raise RuntimeError('incomplete decode')
   if index not in indices:continue
   i=indices[index];ok,frame=cap.retrieve()
   if not ok:raise RuntimeError('retrieve failed')
   small=cv2.resize(frame,(320,180));gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY);grays.append(0 if prev is None else cv2.absdiff(gray,prev).mean()/255);prev=gray;times.append(i*.5)
   for view,image,mask in [('full',small,None),('center',small[36:162,48:272],None)]:
    h,v=hist(image,mask);blocks[view+'_hs'].append(h);blocks[view+'_v'].append(v)
   view=cv2.resize(frame,(427,240));r=tracks[i];mask=np.zeros((240,427),np.uint8);cv2.ellipse(mask,tuple(np.round(r['center']).astype(int)),tuple(np.round(np.array(r['axes'])*.78).astype(int)),0,0,360,255,-1)
   for name,m in [('fixed',fixedmask),('tracked',mask if r['tracking_valid'] else None)]:
    h,v=hist(view,m);blocks[name+'_hs'].append(h);blocks[name+'_v'].append(v)
   Image.fromarray(cv2.cvtColor(small,cv2.COLOR_BGR2RGB)).save(folder/f'{i:04}.png')
   if i%240==0:print('decode',i,len(indices),flush=True)
  cap.release();assert len(times)==1972
  basic.parent.mkdir(parents=True,exist_ok=True);np.savez_compressed(basic,times=np.array(times),gray=np.array(grays),**{k:np.array(v)for k,v in blocks.items()})
  save(OUT/'features/basic_receipt.json',dict(elapsed_s=time.monotonic()-start,source_sha256=sha(VIDEO),frames=len(times),tracking_receipt_sha256=sha(OLD/'signals.json'),histogram_views='full/center 320x180, fixed/tracked 427x240; no human mask GT'))
 import torch
 torch.set_num_threads(6)
 device='cuda' if torch.cuda.is_available() else 'cpu';print('embedding device',device,flush=True)
 paths=sorted((OUT/'features/rgb').glob('*.png'))
 for name in ['clip','dino']:
  target=OUT/f'features/{name}.npy'
  if target.exists():continue
  if name=='clip':
   import open_clip
   model,_,processor=open_clip.create_model_and_transforms('ViT-B-16',pretrained='laion2b_s34b_b88k',device=device);model.eval()
   revision='open_clip ViT-B-16 laion2b_s34b_b88k'
  else:
   from transformers import AutoImageProcessor,AutoModel
   processor=AutoImageProcessor.from_pretrained('facebook/dinov2-base');model=AutoModel.from_pretrained('facebook/dinov2-base',use_safetensors=True).to(device).eval();revision='facebook/dinov2-base CLS token'
  arr=[];start=time.monotonic()
  for first in range(0,len(paths),16):
   images=[Image.open(p).convert('RGB') for p in paths[first:first+16]]
   with torch.inference_mode():
    if name=='clip':z=model.encode_image(torch.stack([processor(im)for im in images]).to(device))
    else:z=model(**processor(images=images,return_tensors='pt').to(device)).last_hidden_state[:,0]
   arr.append(z.float().cpu().numpy())
   for im in images:im.close()
   if first%160==0:print(name,first,len(paths),round(time.monotonic()-start,1),flush=True)
  np.save(target,normalize(np.concatenate(arr)))
  save(OUT/f'features/{name}_receipt.json',dict(model=revision,device=device,elapsed_s=time.monotonic()-start,frames=len(paths),dimensions=arr[0].shape[1],model_config=str(model.config) if name=='dino' else str(model.visual),torch_version=torch.__version__,source_frame_hashes=[sha(p)for p in paths]))
  del model

def peaks(score,gap=6,nms=False,quota=None):
 from scipy.signal import find_peaks
 ids=find_peaks(score)[0] if nms else np.arange(1,len(score)-1)
 order=sorted(ids,key=lambda i:(-score[i],i));selected=[];counts={}
 for i in order:
  if all(abs(i-j)>=gap*2 for j in selected):
   bucket=int(i*.5//quota) if quota else None
   if quota and counts.get(bucket,0)>=max(1,math.ceil(K*quota/DURATION)):continue
   selected.append(int(i));counts[bucket]=counts.get(bucket,0)+1
   if len(selected)>=K:break
 return [(i*.5,float(score[i])) for i in selected]
def allocate(candidates,score,*,gap=0,partial=False,quota=None):
 grid=np.arange(0,DURATION,.5);chosen=set(range(0,len(grid),20));selected=[];quota_counts={};trace=[]
 for t,s in sorted(candidates,key=lambda c:(-c[1],c[0])):
  ids=set(np.flatnonzero(abs(grid-t)<=2));extra=ids-chosen
  bucket=int(t//quota) if quota else None
  if any(abs(t-x)<gap for x in selected):reason='gap'
  elif quota and quota_counts.get(bucket,0)>=max(1,math.ceil(K*quota/DURATION)):reason='quota'
  elif len(chosen)+len(extra)>BUDGET:
   if partial:
    extra=set(sorted(extra,key=lambda i:(abs(grid[i]-t),i))[:BUDGET-len(chosen)]);reason='partial'
   else:reason='budget'
  else:reason='accepted'
  if reason in ['accepted','partial']:
   chosen.update(extra);selected.append(t);quota_counts[bucket]=quota_counts.get(bucket,0)+1
  trace.append(dict(time_s=t,score=s,reason=reason))
 for i in sorted(range(len(grid)),key=lambda i:(-score[i],i)):
  if len(chosen)<BUDGET:chosen.add(i)
 assert len(chosen)==BUDGET
 return sorted(grid[list(chosen)].tolist()),trace
def tree_splits(x,k,kernel='l2',kmeans=False):
 from sklearn.cluster import KMeans
 if kernel=='rbf':
  from scipy.spatial.distance import pdist,squareform
  d=squareform(pdist(x,'sqeuclidean'));g=np.exp(-d/max(float(np.median(d[np.triu_indices(len(x),1)])),1e-9));cs=np.pad(g,((1,0),(1,0))).cumsum(0).cumsum(1)
  def cost(a,b):return b-a-(cs[b,b]-cs[a,b]-cs[b,a]+cs[a,a])/(b-a)
 else:
  cs=np.vstack([np.zeros(x.shape[1]),np.cumsum(x,axis=0)]);ss=np.r_[0,np.cumsum((x*x).sum(1))]
  def cost(a,b):return ss[b]-ss[a]-((cs[b]-cs[a])**2).sum()/(b-a)
 def best(a,b):
  if b-a<2:return None
  ids=np.arange(a+1,b)
  if kmeans and b-a>2:
   lab=KMeans(n_clusters=2,n_init=3,random_state=17).fit_predict(x[a:b]);sw=np.flatnonzero(np.diff(lab))+a+1
   if len(sw):ids=sw
  gains=np.array([cost(a,b)-cost(a,i)-cost(i,b)for i in ids]);j=int(gains.argmax());return (float(gains[j]),int(ids[j]),a,b)
 pool=[best(0,len(x))];out=[]
 while pool and len(out)<k:
  gain,split,a,b=max(pool,key=lambda z:(z[0],-z[1]));pool.remove((gain,split,a,b));out.append((split,gain))
  for l,r in [(a,split),(split,b)]:
   item=best(l,r)
   if item is not None:pool.append(item)
 return out

def methods():
 from scipy.ndimage import uniform_filter1d
 from sklearn.cluster import KMeans
 import ruptures as rpt
 h=np.load(OUT/'features/basic.npz');times=h['times'];clip=np.load(OUT/'features/clip.npy');dino=np.load(OUT/'features/dino.npy');scores={'gray':h['gray']}
 for view in ['full','center','fixed','tracked']:
  for chan in ['hs','v']:scores[view+'_'+chan]=adjacent(h[view+'_'+chan])
  scores[view+'_hsv']=(pct(scores[view+'_hs'])+pct(scores[view+'_v']))/2
 for view in ['fixed','tracked']:
  scores['full_'+view+'_mean']=(pct(scores['full_hsv'])+pct(scores[view+'_hsv']))/2
  scores['full_'+view+'_max']=np.maximum(pct(scores['full_hsv']),pct(scores[view+'_hsv']))
 tracks=read(OLD/'signals.json');persist=(pct(np.array([r['persistent_hist']for r in tracks]))+pct(np.array([r['full_persistent_hist']for r in tracks])))/2
 persistmax=np.maximum(pct(np.array([r['persistent_hist']for r in tracks])),pct(np.array([r['full_persistent_hist']for r in tracks])))
 hsvtw=(pct(tw(h['full_hs'],kind='bh'))+pct(tw(h['full_v'],kind='bh')))/2
 dinotw=tw(dino);cliptw=tw(clip);plans=[]
 def add(name,family,score,candidates=None,detail='',**kwargs):
  if any(p['method']==name for p in plans):raise ValueError(name)
  candidates=peaks(score) if candidates is None else candidates
  ts,trace=allocate(candidates,score,**kwargs)
  plans.append(dict(method=name,family=family,definition=detail,frame_plan_s=ts,candidates=[dict(time_s=t,score=s)for t,s in candidates],allocation=trace,tile_width=512,tile_capacity=9,status='planned'))
 uniform=np.linspace(0,DURATION-.5,BUDGET);uniform=np.unique(np.round(uniform*2)/2);assert len(uniform)==BUDGET
 plans.append(dict(method='uniform_frames',family='baseline',definition='422 uniformly distributed .5s-grid frames; exact matched budget',frame_plan_s=uniform.tolist(),candidates=[],tile_width=512,tile_capacity=9,status='planned'))
 add('uniform_candidates','baseline',scores['full_hsv'],[(float(t),1.)for t in np.linspace(0,DURATION,K+2)[1:-1]],'50 uniform candidates plus guard and shared allocator')
 add('every_interior_boundary','baseline',scores['gray'],[(float(t),float(s))for t,s in zip(times[1:-1],scores['gray'][1:-1])],detail='all sampled boundaries; ranking/422-frame cap still enforced')
 for key,score in scores.items():add('adjacent_'+key,'adjacent_roi',score,detail='adjacent grayscale or HS24x16/V16; hsv is equal percentile-rank fusion')
 # Feature fusion and voting are scored then use the identical allocator.
 for key,pairs in [('gray_roi_meanrank',['gray','center_hsv']),('all_meanrank',['gray','full_hsv','center_hsv'])]:
  score=np.mean([pct(scores[k])for k in pairs],axis=0);add(key,'feature_fusion',score)
 add('full_roi_meanrank','feature_fusion',(pct(scores['full_hsv'])+pct(scores['center_hsv']))/2,detail='equal rank fusion of full and center ROI')
 add('visual_change_peaks','baseline',scores['gray'],candidates=peaks(scores['gray'],gap=3,nms=True),detail='grayscale local maxima NMS 3s; reconstructed A baseline')
 even=np.round(np.linspace(0,DURATION-.5,BUDGET)*2)/2
 plans.append(dict(method='even_frames',family='allocation_persistence',definition='same exact uniform 422-frame baseline; identical input reused',frame_plan_s=even.tolist(),candidates=[],tile_width=512,tile_capacity=9,status='planned'))
 for count in [2,3]:
  matrix=np.array([pct(scores[k])for k in ['gray','full_hsv','center_hsv']]);score=matrix.mean(0);gate=(matrix>=.95).sum(0)>=count
  add(f'vote{count}_q95','feature_fusion',score,candidates=[(float(times[i]),float(score[i]))for i in np.flatnonzero(gate)],detail='native q95 vote candidates; common residual fill restores exact budget')
 for name,score in [('hsv_two_window_5s',hsvtw),('dino_two_window_5s',dinotw),('clip_two_window_5s',cliptw),('dino_hsv_rank_fusion',(pct(dinotw)+pct(hsvtw))/2)]:add(name,'two_window',score,candidates=peaks(score,gap=3,nms=True),detail='mean of preceding/following 10 samples; NMS 3s; offline')
 add('hsv_two_window_minute_quota','two_window',hsvtw,candidates=peaks(hsvtw,gap=3,nms=True,quota=60),detail='at most ceil(3.04)=4 peaks per 60s bucket; reconstructed quota')
 for w in [6,20]:
  score=(pct(tw(h['full_hs'],w,kind='bh'))+pct(tw(h['full_v'],w,kind='bh')))/2;add(f'hsv_two_window_{w/2:g}s','two_window_ablation',score,candidates=peaks(score,gap=3,nms=True))
 add('wok_roi_two_window','two_window_ablation',tw(h['tracked_hs'],kind='bh'),detail='tracked pan HS only; benchmark-specific ROI variant')
 smooth=normalize(uniform_filter1d(dino,10,axis=0,mode='nearest'));abd=np.r_[0,1-(smooth[1:]*smooth[:-1]).sum(1)]
 add('abd_smoothed_adjacent_reconstruction','two_window',abd,candidates=peaks(abd,gap=3,nms=True),detail='5-second smoothed DINO adjacent cosine; not exact original ABD model')
 half=np.zeros(len(times));half[:]=.5*(pct(scores['gray'])+pct(scores['full_hsv']));a=peaks(scores['gray'])[:K//2];b=peaks(scores['full_hsv'])[:K-K//2];add('half_half_candidate_reconstruction','feature_fusion',half,candidates=a+b,detail='half gray candidates plus half HSV; PDF method 3 internals unavailable')
 # Foote checkerboard cosine novelty: difference between within-window and cross-window similarities.
 foote=np.zeros(len(times));w=10
 for i in range(w,len(times)-w):
  a=clip[i-w:i];b=clip[i:i+w];foote[i]=np.linalg.norm(a.mean(0)-b.mean(0))**2
 add('foote_checkerboard_clip','two_window_ablation',foote,candidates=peaks(foote,gap=3,nms=True),detail='cosine checkerboard novelty; sum of four quadrants /w^2')
 base=scores['full_tracked_mean']
 for name,score,kw in [('gap0',base,{}),('partial_full_hsv',scores['full_hsv'],{'partial':True}),('partial_mean',base,{'partial':True}),('quota10',base,{'quota':10}),('quota20',base,{'quota':20}),('quota30',base,{'quota':30}),('persist_global',persist,{'gap':6}),('persist_gap0',persist,{}),('persist_quota20',persist,{'quota':20}),('persist_max_global',persistmax,{'gap':6}),('persist_max_quota20',persistmax,{'quota':20})]:
  add(name,'allocation_persistence',score,candidates=[(float(t),float(s))for t,s in zip(times[1:-1],score[1:-1])],detail='exact 422-frame allocator; all eligible score locations',**kw)
 # One-second DINO input for structural methods; no GT tuning or PCA.
 x=dino[::2].astype('float64');xt=times[::2];n=len(x);adj=np.r_[0,1-(x[1:]*x[:-1]).sum(1)]
 def breaks_add(name,breaks,detail):
  cand=[((float(xt[i-1])+float(xt[i]))/2,float(adj[i]))for i in breaks if 0<i<n]
  add(name,'temporal_structure',np.repeat(adj,2)[:len(times)],candidates=cand,detail=detail)
 for weighted in [False,True]:
  z=np.column_stack([x,(np.arange(n)/(n-1))*.5])if weighted else x
  lab=KMeans(n_clusters=K+1,n_init=5,random_state=17).fit_predict(z)
  breaks_add('timestamp_weighted_kmeans'if weighted else 'embedding_kmeans',np.flatnonzero(np.diff(lab))+1,'DINO, 51 clusters, seed17, n_init5; timestamp weight .5 when enabled')
 for kernel in ['l2','rbf']:
  start=time.monotonic();print('structural',kernel,flush=True)
  for cls,name in [(rpt.Binseg,'binary_segmentation'),(rpt.BottomUp,'bottom_up_segmentation'),(rpt.Window,'sliding_window')]:
   model=cls(model=kernel,min_size=2,jump=1,**({'width':10}if name=='sliding_window'else{})).fit(x)
   try:bk=model.predict(n_bkps=K)
   except Exception as e:
    print('fallback fewer breakpoints',name,repr(e),flush=True);bk=model.predict(n_bkps=min(20,K))
   breaks_add(name+'_'+kernel,bk,'ruptures; min_size2s jump1; Window width10s; fixed candidate target50')
  for penalty in [1.,3.,10.]:
   model=rpt.KernelCPD(kernel='linear'if kernel=='l2'else'rbf',min_size=2,jump=1).fit(x);bk=model.predict(pen=penalty)
   breaks_add(f'{kernel}_pelt_pen{penalty:g}',bk,'ruptures KernelCPD; fixed penalty, not best-GT tuned; shared frame budget')
  splits=tree_splits(x,K,kernel=kernel);add(kernel+'_temporal_tree','temporal_structure',np.repeat(adj,2),candidates=[((xt[i-1]+xt[i])/2,s)for i,s in splits],detail='greedy contiguous cost-reduction hierarchy; split max gain; no GT')
  print('structural elapsed',kernel,round(time.monotonic()-start,1),flush=True)
 splits=tree_splits(x,K,kmeans=True);add('kmeans_temporal_tree','temporal_structure',np.repeat(adj,2),candidates=[((xt[i-1]+xt[i])/2,s)for i,s in splits],detail='contiguous L2 gain among local 2-means switches; benchmark reconstruction')
 splits=tree_splits(x,K);add('rtp_inspired_recursive_partition','temporal_structure',np.repeat(adj,2),candidates=[((xt[i-1]+xt[i])/2,s)for i,s in splits if s>.05],detail='recursive temporal L2 cost splitting with fixed gain .05; PDF implementation unavailable')
 sys.path.insert(0,str(OUT/'vendor'))
 from twfinch import FINCH
 clusters,num,_=FINCH(x,distance='cosine',verbose=False)
 for level in [0,min(1,clusters.shape[1]-1)]:breaks_add(f'tw_finch_level{level}',np.flatnonzero(np.diff(clusters[:,level]))+1,'author TW-FINCH code; native hierarchy level, no GT choice')
 # Graph adaptation explicitly uses a permutation statistic, not original unpublished PDF code.
 from scipy.spatial.distance import cdist
 from scipy.sparse import csr_matrix
 rng=np.random.default_rng(17);graphscore=np.zeros(n);w=10
 for i in range(w,n-w):
  z=x[i-w:i+w];dist=cdist(z,z,'cosine');np.fill_diagonal(dist,np.inf);nn=np.argpartition(dist,3,axis=1)[:,:3];src=np.repeat(np.arange(2*w),3);dst=nn.ravel();part=np.arange(2*w)>=w;observed=np.mean(part[src]!=part[dst]);null=[]
  for j in range(49):
   perm=rng.permutation(part);null.append(np.mean(perm[src]!=perm[dst]))
  pv=(1+sum(a<=observed for a in null))/50
  graphscore[i]=(1-observed)if pv<=.05 else 0
 breaks_add('graph_permutation_adaptation',np.flatnonzero(graphscore>0),'local 20s cosine 3NN cross-edge permutation test; 49 permutations p<=.05; reconstructed adaptation')
 # CLIP text probe represents the requested variant, with no supervised training.
 import torch,open_clip
 torch.set_num_threads(6);model,_,_=open_clip.create_model_and_transforms('ViT-B-16',pretrained='laion2b_s34b_b88k');tokenizer=open_clip.get_tokenizer('ViT-B-16');model.eval()
 with torch.inference_mode():text=normalize(model.encode_text(tokenizer(['an empty cooking pan','beef cooking in a pan','taking cooked beef out of a pan','vegetables cooking in a pan','beef and vegetables cooking together','pouring sauce into food in a pan','mixing butter into cooked food'])).float().numpy())
 logits=clip@text.T;state=logits.argmax(1);probe=np.r_[0,np.diff(state)!=0].astype(float)*(1-np.r_[1,(clip[1:]*clip[:-1]).sum(1)])
 add('clip_text_state_probe','two_window_ablation',probe,candidates=peaks(probe,gap=3,nms=True),detail='zero-shot fixed seven English prompts; label-switch cosine score; not PDF exact prompts')
 # Input format arms are not a cross-product with S1; use the same uniform frames.
 for width,capacity in [(512,1),(512,4),(320,1),(320,4),(320,9),(854,9)]:
  plans.append(dict(method=f'uniform_input_w{width}_pack{capacity}',family='input_format',definition='same uniform 422 frames; only attachment pixels/capacity change',frame_plan_s=uniform.tolist(),candidates=[],tile_width=width,tile_capacity=capacity,status='planned'))
 for plan in plans:
  assert len(plan['frame_plan_s'])==BUDGET and len(set(plan['frame_plan_s']))==BUDGET
  plan['plan_sha256']=hashlib.sha256(json.dumps({k:plan[k]for k in ['frame_plan_s','tile_width','tile_capacity']},sort_keys=True).encode()).hexdigest()
 save(OUT/'plans.json',plans);save(OUT/'protocol.json',{**CONFIG,'source_sha256':sha(VIDEO),'reference_sha256':sha(OLD/'reference.json'),'plan_count':len(plans),'candidate_raw_counts':{p['method']:len(p['candidates'])for p in plans},'vendor_sha256':sha(OUT/'vendor/twfinch.py'),'source_code_sha256':sha(__file__),'source_links':['https://github.com/ssarfraz/FINCH-Clustering/tree/master/TW-FINCH','https://huggingface.co/facebook/dinov2-base','https://github.com/mlfoundations/open_clip'],'not_claimed':['exact PDF implementations','held-out accuracy','human GT','full fine-grained step coverage','learned AR/TAS model benchmark']})
 shutil.copy2(OLD/'reference.json',OUT/'reference.json')
 print('PLANS',len(plans),flush=True)

def prepare():
 import tracked_pipeline_experiment as pipeline
 pipeline.OUT=OUT
 plans=read(OUT/'plans.json');manifest={};canonical={};old_manifest=read(OUT/'manifest.json')if(OUT/'manifest.json').exists()else{};cap=cv2.VideoCapture(str(VIDEO));fps=cap.get(cv2.CAP_PROP_FPS)
 framefolder=OUT/'frames';framefolder.mkdir(exist_ok=True)
 union=sorted(set(t for p in plans for t in p['frame_plan_s']))
 for i,t in enumerate(union):
  path=framefolder/f'{round(t*2):04}.png'
  if path.exists():continue
  cap.set(cv2.CAP_PROP_POS_FRAMES,round(t*fps));ok,im=cap.read()
  if not ok:raise RuntimeError(t)
  Image.fromarray(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)).save(path)
 cap.release()
 for p in plans:
  key=p['plan_sha256']
  if key in canonical:
   p['alias_of']=canonical[key];continue
  canonical[key]=p['method'];batches=[];width=p['tile_width'];height=round(width*480/854);capacity=p['tile_capacity'];cols={1:1,4:2,9:3}[capacity]
  for start in range(0,BUDGET,54):
   folder=OUT/'calls'/p['method']/f'{start//54:02}';folder.mkdir(parents=True,exist_ok=True);bt=p['frame_plan_s'][start:start+54];images=[]
   expected_frames=[dict(id=f'F{i:04}',time_s=t)for i,t in enumerate(bt,start)]
   if p['method']in old_manifest and old_manifest[p['method']][start//54]['frames']!=expected_frames:
    raise ValueError('Existing cached inputs have different timestamps. Use a new experiment folder, never overwrite prior evidence.')
   for first in range(0,len(bt),capacity):
    path=folder/f'sheet_{first//capacity:02}.png'
    if path.exists():
     images.append({'path':str(path),'sha256':sha(path)})
     continue
    tiletimes=bt[first:first+capacity];sheet=Image.new('RGB',(width*cols,(height+28)*math.ceil(len(tiletimes)/cols)),'white');draw=ImageDraw.Draw(sheet)
    for j,t in enumerate(tiletimes):
     x=j%cols*width;y=j//cols*(height+28);fid=f'F{start+first+j:04}'
     with Image.open(framefolder/f'{round(t*2):04}.png')as im:sheet.paste(im.convert('RGB').resize((width,height),Image.Resampling.LANCZOS),(x,y+28))
     draw.text((x+5,y+6),f'{fid} | clip {t:.1f}s',fill='black')
    sheet.save(path,compress_level=1);images.append({'path':str(path),'sha256':sha(path)})
   batches.append(dict(index=start//54,frames=[dict(id=f'F{i:04}',time_s=t)for i,t in enumerate(bt,start)],images=images))
  manifest[p['method']]=batches
  print('prepared',p['method'],len(batches),flush=True)
 save(OUT/'plans.json',plans);save(OUT/'manifest.json',manifest)
 protocol=read(OUT/'protocol.json') if (OUT/'protocol.json').exists() else {}
 protocol['execution_source_sha256']=sha(__file__)
 protocol['png_compression']='Lossless zlib level 6 for cached sheets, level 1 for new sheets; same decoded pixels, no changed resolution or tile order'
 save(OUT/'protocol.json',protocol)

def bootstrap():
 """Start exact basic arms while independent embedding extraction runs."""
 h=np.load(OUT/'features/basic.npz');scores={'gray':h['gray']};plans=[]
 for view in ['full','center','fixed','tracked']:
  for channel in ['hs','v']:scores[view+'_'+channel]=adjacent(h[view+'_'+channel])
  scores[view+'_hsv']=(pct(scores[view+'_hs'])+pct(scores[view+'_v']))/2
 for view in ['fixed','tracked']:
  scores['full_'+view+'_mean']=(pct(scores['full_hsv'])+pct(scores[view+'_hsv']))/2
  scores['full_'+view+'_max']=np.maximum(pct(scores['full_hsv']),pct(scores[view+'_hsv']))
 uniform=np.unique(np.round(np.linspace(0,DURATION-.5,BUDGET)*2)/2)
 plans.append(dict(method='uniform_frames',family='baseline',definition='422 uniformly distributed .5s-grid frames; exact matched budget',frame_plan_s=uniform.tolist(),candidates=[],tile_width=512,tile_capacity=9,status='planned'))
 for key,score in scores.items():
  candidates=peaks(score);ts,trace=allocate(candidates,score)
  plans.append(dict(method='adjacent_'+key,family='adjacent_roi',definition='adjacent grayscale or HS24x16/V16; hsv is equal percentile-rank fusion',frame_plan_s=ts,candidates=[dict(time_s=t,score=s)for t,s in candidates],allocation=trace,tile_width=512,tile_capacity=9,status='planned'))
 for p in plans:p['plan_sha256']=hashlib.sha256(json.dumps({k:p[k]for k in ['frame_plan_s','tile_width','tile_capacity']},sort_keys=True).encode()).hexdigest()
 save(OUT/'plans.json',plans);shutil.copy2(OLD/'reference.json',OUT/'reference.json');prepare();run(3)

def run_batch(method,index):
 import tracked_pipeline_experiment as pipeline
 batch=read(OUT/'manifest.json')[method][index];folder=OUT/'calls'/method/f'{index:02}';expected=[r['id']for r in batch['frames']];result=folder/'result.json'
 if (folder/'receipt.json').exists() and read(folder/'receipt.json')['valid']:
  pipeline.validate(read(result),expected);return
 save(folder/'schema.json',pipeline.schema())
 # Preserve the historical exact vocabulary instructions but never pass GT.
 src=inspect.getsource(pipeline.run_batch);prompt=src.split("prompt='''",1)[1].split("'''",1)[0]
 prompt+='\n'.join(f"{r['id']} {r['time_s']:.1f}"for r in batch['frames']);(folder/'prompt.txt').write_text(prompt,encoding='utf-8')
 runtime=folder/'runtime';runtime.mkdir(exist_ok=True)
 executable=Path(os.environ.get('APPDATA',''))/'npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe'
 args=[str(executable),'exec','--model',MODEL,'--sandbox','read-only','--skip-git-repo-check','--ephemeral','--ignore-user-config','--ignore-rules','--color','never','--json','--output-schema',str(folder/'schema.json'),'-o',str(result),'-c','model_reasoning_effort="low"','-c','sqlite_home='+json.dumps(runtime.as_posix()),'-c','log_dir='+json.dumps((runtime/'logs').as_posix()),'-c','history.persistence="none"']
 for feature in ['apps','remote_plugin','shell_snapshot','skill_mcp_dependency_install','multi_agent']:args+=['--disable',feature]
 for im in batch['images']:args+=['--image',im['path']]
 args+=['-'];attempts=[]
 for attempt in range(2):
  start=time.monotonic();log=folder/f'events_{attempt}.jsonl';err=folder/f'stderr_{attempt}.log';code=-1
  print('RUN',method,index,'attempt',attempt,flush=True)
  with log.open('w',encoding='utf-8')as stdout,err.open('w',encoding='utf-8')as stderr:
   try:code=subprocess.run(args,input=prompt,text=True,encoding='utf-8',cwd=ROOT,stdout=stdout,stderr=stderr,timeout=600).returncode
   except subprocess.TimeoutExpired:pass
  usage={};tools=[];errors=[]
  for line in log.read_text(encoding='utf-8').splitlines():
   try:e=json.loads(line)
   except json.JSONDecodeError:continue
   if e.get('type')=='turn.completed':usage=e.get('usage',{})
   if e.get('type') in ['error','turn.failed']:errors.append(e)
   if e.get('type')=='item.completed' and e.get('item',{}).get('type')in ['command_execution','web_search','mcp_tool_call']:tools.append(e['item']['type'])
  valid=False;error=None
  try:
   if code or tools or not usage:raise RuntimeError('exit/tool/usage validation')
   pipeline.validate(read(result),expected);valid=True
  except Exception as e:error=str(e)
  attempts.append(dict(attempt=attempt,usage=usage,elapsed_s=time.monotonic()-start,completed_at_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),exit_code=code,valid=valid,validation_error=error,errors=errors,tool_calls=tools))
  save(folder/'receipt.json',dict(method=method,index=index,model=MODEL,valid=valid,attempts=attempts,image_sha256=[im['sha256']for im in batch['images']],prompt_sha256=sha(folder/'prompt.txt')))
  try:
   from sync_token_usage import sync
   sync(folders=[folder])
  except Exception as exception:
   # A DB outage must preserve the measured receipt and permit later import.
   (folder/'database_sync_error.txt').write_text(type(exception).__name__+': '+str(exception),encoding='utf-8')
   print('DB sync deferred; measured receipt retained:',method,index,flush=True)
  if valid:print('DONE',method,index,usage,flush=True);return
 raise RuntimeError(method+' '+str(index)+' failed')

def run(workers=3,exclude=None):
 manifest=read(OUT/'manifest.json');exclude=set(exclude or []);jobs=sorted([(m,b['index'])for m,bs in manifest.items()if m not in exclude for b in bs],key=lambda x:(x[1],x[0]));errors=[]
 with ThreadPoolExecutor(max_workers=workers)as pool:
  futures={pool.submit(run_batch,m,i):(m,i)for m,i in jobs}
  for f in as_completed(futures):
   try:f.result()
   except Exception as e:errors.append({'job':futures[f],'error':str(e)});print('FAILED',futures[f],e,flush=True)
   done=sum(x.done()for x in futures);save(OUT/'progress.json',dict(completed=done,total=len(jobs),errors=errors,updated_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())))
 save(OUT/'run_errors.json',errors)
 if errors:raise RuntimeError(f'{len(errors)} batches failed; rerun only failed batches')

def report():
 import tracked_pipeline_experiment as pipeline
 from scipy.optimize import linear_sum_assignment
 plans=read(OUT/'plans.json');manifest=read(OUT/'manifest.json');reference=read(OUT/'reference.json');refs=pipeline.ref_segments(reference);actions=[r for r in refs if r['label']!='empty_pan'];rows=[]
 for plan in plans:
  name=plan['method'];canonical=plan.get('alias_of',name);frames=[];usage={};attempt_count=0;elapsed=0;valid=True
  if canonical not in manifest:continue
  for batch in manifest[canonical]:
   folder=OUT/'calls'/canonical/f"{batch['index']:02}"
   if not(folder/'receipt.json').exists()or not read(folder/'receipt.json')['valid']:valid=False;break
   receipt=read(folder/'receipt.json')
   for attempt in receipt['attempts']:
    attempt_count+=1;elapsed+=attempt['elapsed_s']
    for k,v in attempt['usage'].items():usage[k]=usage.get(k,0)+v
   output={r['id']:r for r in read(folder/'result.json')['frames']}
   frames += [{**r,**output[r['id']]}for r in batch['frames']]
  if not valid:continue
  frames.sort(key=lambda r:r['time_s']);segments,boundaries=pipeline.segments_from_frames(frames);bm=[pipeline.boundary_metrics(boundaries,reference['boundaries'],t)for t in [1,2,3,5,10]]
  matrix=np.zeros((len(actions),len(segments)))
  for i,g in enumerate(actions):
   for j,p in enumerate(segments):
    if p['label']!=g['label']:continue
    overlap=max(0,min(g['end_s'],p['end_s'])-max(g['start_s'],p['start_s']));matrix[i,j]=overlap/((g['end_s']-g['start_s'])+(p['end_s']-p['start_s'])-overlap)
  gi,pi=linear_sum_assignment(-matrix);matched={int(i):(int(j),float(matrix[i,j]))for i,j in zip(gi,pi)};iou=float(np.mean([matched.get(i,(None,0))[1]for i in range(len(actions))]));omission=sum(matched.get(i,(None,0))[1]<.5 for i in range(len(actions)))/len(actions);bf=next(b['f1']for b in bm if b['tolerance_s']==5)
  steps=[dict(reference=g,prediction_index=matched.get(i,(None,0))[0]if matched.get(i,(None,0))[1]>0 else None,iou=float(matched.get(i,(None,0))[1]),missed=bool(matched.get(i,(None,0))[1]<.5),same_label_present=any(p['label']==g['label']for p in segments))for i,g in enumerate(actions)]
  row=dict(method=name,family=plan['family'],alias_of=plan.get('alias_of'),frames=len(frames),calls=len(manifest[canonical]),attempts=attempt_count,input_tokens=usage.get('input_tokens'),output_tokens=usage.get('output_tokens'),cached_input_tokens=usage.get('cached_input_tokens'),boundary_f1_5s=bf,mean_action_segment_iou=float(iou),step_omission_rate=omission,composite_score=(bf+iou+1-omission)/3,steps=steps,boundary_metrics=bm,segments=segments,sum_call_elapsed_s=elapsed,unknown_frames=sum(f['label']=='unknown'for f in frames))
  row['composite_score_1s']=(bm[0]['f1']+iou+1-omission)/3
  row['composite_score_2s']=(bm[1]['f1']+iou+1-omission)/3
  row['label_absence_rate']=sum(not step['same_label_present']for step in steps)/len(steps)
  row['new_calls_this_condition']=0 if plan.get('alias_of')else row['calls']
  row['measured_input_tokens_this_condition']=0 if plan.get('alias_of')else row['input_tokens']
  rows.append(row);save(OUT/'results'/name/'result.json',row);save(OUT/'results'/name/'frame_labels.json',frames)
 rows.sort(key=lambda r:(-r['composite_score'],r['method']))
 for r in rows:r['rank']=1+sum(other['composite_score']>r['composite_score']+1e-12 for other in rows)
 summary=dict(protocol=read(OUT/'protocol.json'),planned=len(plans),complete=len(rows),status='complete'if len(rows)==len(plans)else'partial',composite='100*(boundary F1 +/-5s + mean same-label nonempty segment IoU + 1 - omission rate at IoU .5)/3',ranking=rows)
 save(OUT/'summary.json',summary)
 fields=['rank','method','family','alias_of','boundary_f1_5s','mean_action_segment_iou','step_omission_rate','label_absence_rate','composite_score','frames','calls','new_calls_this_condition','attempts','input_tokens','measured_input_tokens_this_condition','output_tokens','cached_input_tokens','unknown_frames']
 with (OUT/'ranking.csv').open('w',encoding='utf-8-sig',newline='')as f:w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
 with (OUT/'ranking_sensitivity.csv').open('w',encoding='utf-8-sig',newline='')as f:
  writer=csv.writer(f);writer.writerow(['method','rank_1s','score_1s','rank_2s','score_2s','rank_5s','score_5s'])
  for row in rows:
   values=[row['method']]
   for key in ['composite_score_1s','composite_score_2s','composite_score']:
    values += [1+sum(r[key]>row[key]+1e-12 for r in rows),row[key]]
   writer.writerow(values)
 markup='<html lang="ko"><meta charset="utf-8"><title>전 방법 완주 벤치마크</title><style>body{font:15px system-ui;max-width:1400px;margin:40px auto}td,th{padding:8px;border-bottom:1px solid #ccc;text-align:left}th{background:#173e62;color:white}table{border-collapse:collapse}p{line-height:1.7}</style><h1>동일 예산 전체 영상 완주 벤치마크</h1><p>불고기 986초 / 방법별 422프레임 / gpt-6-luna low / 같은 S4. 개발 영상 1개, 사람 GT 아님. 큰 행동 단계 6개; 짧은 투입 누락은 측정하지 못함. 원본 PDF 코드가 없는 방법은 재구현이며 설정은 plans/protocol에 공개. 입력 방식 arms는 S1 순위와 별도 해석.</p><p>점수 = 100 × (경계 F1 ±5초 + 평균 행동 구간 IoU + 1 - 단계 누락률)/3. 같은 행동 구간 IoU .5 미만을 복원 실패로 집계. 단계를 전혀 관측하지 못했다는 뜻과 구분.</p>'
 for family,title in [('s1','S1 및 예산 정책'),('input','입력 형식')]:
  markup+='<h2>'+title+'</h2><table><tr>'+''.join('<th>'+s+'</th>'for s in ['순위','방법','점수','경계F1','IoU','누락률','입력토큰','동일 입력 재사용'])+'</tr>'
  subset=[r for r in rows if (r['family']=='input_format')==(family=='input')]
  for r in subset:
   rank=1+sum(other['composite_score']>r['composite_score']+1e-12 for other in subset)
   markup+='<tr>'+''.join('<td>'+html.escape(str(x))+'</td>'for x in [rank,r['method'],round(r['composite_score']*100,2),round(r['boundary_f1_5s'],3),round(r['mean_action_segment_iou'],3),f"{100*r['step_omission_rate']:.1f}%",r['input_tokens'],r['alias_of']or''])+'</tr>'
  markup+='</table>'
 markup+='<p><a href="ranking.csv">CSV</a> / <a href="summary.json">모든 구간·단계별 근거</a> / <a href="plans.json">방법별 설정과 선택 시각</a></p>'
 (OUT/'report.html').write_text(markup,encoding='utf-8');print('REPORT',len(rows),'/',len(plans),flush=True)

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['features','methods','prepare','run','report','all','bootstrap']);parser.add_argument('--workers',type=int,default=3);a=parser.parse_args()
 for mode in (['features','methods','prepare','run','report']if a.mode=='all'else[a.mode]):
  if mode=='run':run(a.workers)
  else:globals()[mode]()
