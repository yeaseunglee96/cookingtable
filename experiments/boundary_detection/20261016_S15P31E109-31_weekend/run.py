"""Fresh offline S1 benchmark. No model inference. Labels never enter detectors.

All feature arrays and selected indices are saved for independent evaluation.
Whole-frame and central-ellipse proxy are explicit variants, not pan tracking.
"""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, math, platform, subprocess, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import cv2, numpy as np
from scipy.ndimage import uniform_filter1d, maximum_filter1d
from scipy.optimize import linear_sum_assignment
import ruptures as rpt
import imageio_ffmpeg
cv2.setNumThreads(1)

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'tools/dataset'))
import path_support as recorded_paths
FPS=2.0
RATES=[0.25,0.5,1.0]
spec=importlib.util.spec_from_file_location('pmsc_original',HERE.parent/'persistent_multivariate_20261015/run_experiment.py')
pmsc=importlib.util.module_from_spec(spec); spec.loader.exec_module(pmsc)

def dump(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def input_path(value):
    path=Path(value)
    return Path(recorded_paths.resolve_path(path if path.is_absolute() else ROOT/path))

def sha(p):
    h=hashlib.sha256()
    with input_path(p).open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''): h.update(b)
    return h.hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()
def rank(s):
    from scipy.stats import rankdata
    return rankdata(np.asarray(s),method='average')/len(s)
def category(label):
    low=label.lower().strip()
    if low.startswith(('add ','adding ','pour ','pouring ','넣','투입')): return 'addition_labelled_stage'
    if any(t in low for t in ['turning off','turn off','serving','serve','transfer','finish']): return 'finish_or_transfer'
    return 'other_transition'
def load_reference(p):
    with input_path(p).open(encoding='utf-8-sig',newline='') as stream:
        rows=list(csv.DictReader(stream))
    seg=[dict(start_s=float(r['start_s']),end_s=float(r['end_s']),label=r['label'],category=category(r['label'])) for r in rows]
    for i,s in enumerate(seg):
        assert 0<=s['start_s']<s['end_s']
        if i: assert s['start_s']>=seg[i-1]['end_s']-.011,'overlap'
    # Drop same-label splits. The timestamp is incoming start; gaps remain explicit.
    refs=[{'time_s':s['start_s'],'category':s['category'],'incoming_label':s['label']} for a,s in zip(seg,seg[1:]) if a['label'].strip().casefold()!=s['label'].strip().casefold()]
    return seg,refs
def reference_candidates():
    """Join admitted Dataset exports to their originals; retain active inputs too."""
    candidates=[];seen=set()
    manifest=ROOT/'Dataset/manifest.csv'
    if manifest.exists():
        with manifest.open(encoding='utf-8-sig',newline='') as stream:
            for row in csv.DictReader(stream):
                p=input_path(row['annotation_path'])
                candidates.append((p,input_path(row['review_path']),input_path(row['path'])))
                seen.add(p)
    for p in sorted((ROOT/'video').rglob('labels_*.csv')):
        if 'TRASH' in p.parts or not list(p.parent.glob('*.mp4')): continue
        if p not in seen:candidates.append((p,p.with_suffix('.json'),next(p.parent.glob('*.mp4'))))
    return candidates

def inventory():
    items=[]; excluded=[]
    for p,j,video in reference_candidates():
        if not j.exists(): excluded.append({'path':p.relative_to(ROOT).as_posix(),'reason':'missing provenance JSON'}); continue
        meta=json.loads(j.read_text(encoding='utf-8-sig')); prov=meta.get('provenance',{})
        vs=meta.get('videos',[])
        if len(vs)!=1: continue
        ann=vs[0].get('annotation',{}); ss=ann.get('segments',[])
        reason=None
        if prov.get('annotator_type') not in ('human','human_reviewed_ai'): reason='recipe-compressed or non-human reference; not short-event GT'
        elif not prov.get('human_reviewed') or not ann.get('completed') or not ss or not all(s.get('reviewed') for s in ss): reason='human review incomplete'
        seg,refs=load_reference(p)
        # Check exported time intervals against review metadata (labels may be reworded).
        if not reason and (len(seg)!=len(ss) or any(abs(a['start_s']-b['start_s'])>.011 or abs(a['end_s']-b['end_s'])>.011 for a,b in zip(seg,ss))): reason='CSV/JSON interval mismatch'
        if reason: excluded.append({'path':p.relative_to(ROOT).as_posix(),'reason':reason}); continue
        if video.stat().st_size<1024: excluded.append({'path':str(p),'reason':'LFS pointer'});continue
        oid=sha(video)
        if vs[0].get('sha256') and vs[0]['sha256']!=oid: raise ValueError('Video hash mismatch')
        cap=cv2.VideoCapture(str(video)); duration=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS); cap.release()
        assert max(s['end_s'] for s in seg)<=duration+.6
        ident=oid[:12]
        # Predeclared development videos, chosen before computing any scores.
        split='development' if ident in ('ae125f5dd5b3','42eb79bb7b8d') else 'evaluation'
        items.append({'id':ident,'title':video.stem,'video':video.relative_to(ROOT).as_posix(),'video_sha256':oid,'label':p.relative_to(ROOT).as_posix(),'label_sha256':sha(p),'metadata_sha256':sha(j),'duration_s':duration,'reference_type':prov['annotator_type'],'author':ann.get('author'),'split':split,'segments':seg,'boundaries':refs,'review_evidence':'exported JSON human_reviewed/completed/all reviewed; not independently re-reviewed in this run'})
    return items,excluded
def extract(item,cache):
    started=time.perf_counter(); path=input_path(item['video'])
    cap=cv2.VideoCapture(str(path)); width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));cap.release()
    # Preserve aspect ratio: frame width 320; portrait inputs are not stretched.
    w=320; h=round(height/width*w/2)*2
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(path),'-vf',f'fps=2:start_time=0,scale={w}:{h}:flags=area','-f','rawvideo','-pix_fmt','bgr24','-']
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    full=np.full((h,w),255,np.uint8); center=np.zeros((h,w),np.uint8)
    cv2.ellipse(center,(round(w*.5),round(h*.55)),(round(w*.32),round(h*.35)),0,0,360,255,-1)
    arrays={k:[] for k in ['full_features','center_features','full_hs','full_v','center_hs','center_v','gray_diff','center_motion']}
    prev_full=prev_center=None; nbytes=w*h*3
    while True:
        buf=proc.stdout.read(nbytes)
        if not buf: break
        if len(buf)!=nbytes: raise RuntimeError('partial decoded frame')
        frame=np.frombuffer(buf,np.uint8).reshape(h,w,3)
        ff,groups,g=pmsc.frame_features(frame,full,prev_full)
        rf,_,_=pmsc.frame_features(frame,center,prev_center)
        a,b=pmsc.hsv_histograms(frame,full);c,e=pmsc.hsv_histograms(frame,center)
        for key,value in [('full_features',ff),('center_features',rf),('full_hs',a),('full_v',b),('center_hs',c),('center_v',e),('gray_diff',0 if prev_full is None else np.abs(g.astype(float)-prev_full).mean()/255),('center_motion',rf[-1])]: arrays[key].append(value)
        prev_full=g;prev_center=g
    err=proc.stderr.read(); code=proc.wait()
    if code: raise RuntimeError('decoder failure '+err.decode(errors='replace')[-500:])
    arr={k:np.asarray(v,dtype=np.float32) for k,v in arrays.items()}; arr['times']=np.arange(len(arr['gray_diff']))/FPS
    if abs(len(arr['times'])/FPS-item['duration_s'])>1: raise RuntimeError('decode duration mismatch')
    cache.parent.mkdir(parents=True,exist_ok=True);np.savez_compressed(cache,**arr)
    return {'video_id':item['id'],'seconds':time.perf_counter()-started,'samples':len(arr['times']),'size':[w,h],'cache_sha256':sha(cache)}
def tw(x,seconds=5):
    x=pmsc.robust_scale(x); w=round(seconds*FPS); out=np.zeros(len(x))
    for i in range(w,len(x)-w): out[i]=np.linalg.norm(x[i:i+w].mean(0)-x[i-w:i].mean(0))/math.sqrt(x.shape[1])
    return out
def tw_hist(x,seconds=5):
    w=round(seconds*FPS);out=np.zeros(len(x))
    for i in range(w,len(x)-w):
        a=x[i-w:i].mean(0);b=x[i:i+w].mean(0)
        out[i]=cv2.compareHist(a,b,cv2.HISTCMP_BHATTACHARYYA)
    return out
def signals(f):
    x=f['full_features'];c=f['center_features']
    fullh=pmsc.histogram_change(f['full_hs'],f['full_v']); centerh=pmsc.histogram_change(f['center_hs'],f['center_v'])
    s={'gray_adjacent':f['gray_diff'],'hsv_full':fullh,'hsv_center_proxy':centerh,'lab_tw5':tw(x[:,:15]),'lab_center_tw5':tw(c[:,:15]),'hsv_tw5':tw_hist(np.c_[f['full_hs'],f['full_v']])}
    for key,sl in [('color',slice(0,15)),('texture',slice(15,32)),('shape',slice(32,34)),('motion',slice(34,35))]: s['feature_'+key]=tw(c[:,sl])
    s['feature_fusion']=np.mean([rank(s['feature_'+k]) for k in ['color','texture','shape','motion']],axis=0)
    s['entry_proxy']=rank(maximum_filter1d(f['center_motion'],size=5))
    s['entry_x_persistence']=s['entry_proxy']*rank(s['feature_fusion'])
    s['pmsc_full_w5']=pmsc.change_scores(x,5,True)
    s['pmsc_color_w5']=pmsc.change_scores(x,5,True,np.arange(15))
    s['pmsc_full_no_persistence']=pmsc.change_scores(x,5,False)
    s['pmsc_full_w3']=pmsc.change_scores(x,3,True)
    s['pmsc_full_w8']=pmsc.change_scores(x,8,True)
    # Explicit handcrafted variants, not DINO/CLIP or full paper reproduction.
    z=pmsc.robust_scale(x[:,:15]);z=z/np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-9)
    abd=uniform_filter1d(z,size=10,axis=0);s['abd_style_lab']=np.r_[0,1-(abd[1:]*abd[:-1]).sum(1)]
    foote=np.zeros(len(z));w=10
    for i in range(w,len(z)-w):
        a=z[i-w:i].mean(0); b=z[i:i+w].mean(0);foote[i]=float(np.dot(a-b,a-b))
    s['foote_style_lab']=foote
    return s
def ranked_indices(scores,maxn=None):
    chosen=[]
    for i in np.argsort(-scores,kind='stable'):
        if i<1 or i>=len(scores)-1: continue
        if all(abs(int(i)-j)>=8 for j in chosen): chosen.append(int(i))
        if maxn and len(chosen)>=maxn:break
    return chosen
def fill_uniform(selected,n,b):
    while len(selected)<b:
        if not selected: selected.add(n//2);continue
        dist=np.full(n,n,dtype=int)
        for i in selected: dist=np.minimum(dist,np.abs(np.arange(n)-i))
        selected.add(int(np.argmax(dist)))
    return selected
def select_frames(order,n,b,uniform=False):
    selected=set(range(0,n,20))
    if len(selected)>b: raise ValueError('B below mandatory guard budget')
    if not uniform:
        for c in order:
            # Reserve the same ±2 second context, giving top-ranked candidates priority.
            for off in [0,-1,1,-2,2,-3,3,-4,4]:
                idx=c+off
                if 0<=idx<n and len(selected)<b: selected.add(idx)
            if len(selected)==b: break
    return np.array(sorted(fill_uniform(selected,n,b)),dtype=int)
def match(pred,truth,tol):
    pred=np.asarray(pred);truth=np.asarray(truth)
    if len(truth)==0:return [],[]
    cost=np.ones((len(truth),len(pred)+len(truth)))
    if len(pred):
        delta=np.abs(truth[:,None]-pred[None,:]);cost[:,:len(pred)]=np.where(delta<=tol,delta/(tol+1)/(len(truth)+1),2)
    rr,cc=linear_sum_assignment(cost)
    pairs=[(int(r),int(c)) for r,c in zip(rr,cc) if c<len(pred) and cost[r,c]<1]
    return pairs,[abs(float(truth[r])-float(pred[c])) for r,c in pairs]
def evaluate_selected(times,segs,refs):
    hit=[]
    for r in refs:
        k=np.searchsorted(times,r['time_s'],side='left')
        hit.append(bool(0<k<len(times) and times[k]-times[k-1]<=1.00001))
    stage=[bool(np.any((times>=s['start_s'])&(times<s['end_s']))) for s in segs]
    adds=[i for i,s in enumerate(segs) if s['category']=='addition_labelled_stage']
    short=[i for i in adds if segs[i]['end_s']-segs[i]['start_s']<=5]
    return {'boundary_observed':sum(hit),'n_boundaries':len(refs),'boundary_observation_recall':sum(hit)/max(1,len(hit)),'stage_hit':sum(stage),'n_stages':len(segs),'addition_stage_hit':sum(stage[i] for i in adds),'n_addition_stages':len(adds),'short_addition_hit':sum(stage[i] for i in short),'n_short_additions':len(short),'boundary_observed_flags':hit,'stage_hit_flags':stage}
def pelt_order(f):
    # Fixed penalty grid, independent of labels. Union breakpoints ranked by local Lab score.
    z=pmsc.robust_scale(f['full_features'][::2,:15]);score=tw(f['full_features'][:,:15]);found=set();start=time.perf_counter()
    model=rpt.Pelt(model='rbf',min_size=2,jump=1).fit(z)
    counts={}
    for penalty in [2,5,10,20]:
        bp=model.predict(pen=penalty)[:-1];counts[str(penalty)]=len(bp);found.update(int(i*2) for i in bp)
    return sorted(found,key=lambda i:(-score[min(i,len(score)-1)],i)),{'penalty_grid_counts':counts,'seconds':time.perf_counter()-start,'variant':'union of fixed-penalty PELT breakpoints ranked by local Lab; not original single-penalty PELT'}
def write_csv(p,rows):
    keys=list(rows[0]);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def execute(out):
    out.mkdir(parents=True,exist_ok=False)
    items,excluded=inventory()
    protocol={'run_id':out.name,'created_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'source_commit':git('rev-parse','HEAD'),'runner_sha256':sha(Path(__file__)),'pmsc_source_sha256':sha(Path(pmsc.__file__)),'python':platform.python_version(),'versions':{'opencv':cv2.__version__,'numpy':np.__version__,'ruptures':rpt.__version__},'fps':FPS,'frame_rates_per_second':RATES,'candidate_diagnostic_per_minute':3,'nms_seconds':4,'guard_interval_s':10,'dense_radius_s':2,'boundary_observation_max_gap_s':1,'matching':'maximum cardinality then minimum distance, one-to-one; same-label splits dropped; no first/last video boundary','window_default_s':5,'roi':'full frame; central ellipse (.5,.55,.32,.35) is a proxy, not a detected/tracked pan','tuning':'all parameters fixed a priori; development videos only select S2 shortlist; evaluation never tunes parameters','reference_policy':'human and human_reviewed_ai exported review flags; recipe compressed drafts excluded; no new review or consensus fabricated','model_inference_calls':0,'inputs':items,'excluded':excluded}
    dump(out/'protocol.json',protocol)
    def log(event,**kw):
        v={'event':event,**kw};print(json.dumps(v,ensure_ascii=False),flush=True)
        with (out/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(v,ensure_ascii=False)+'\n')
    log('protocol_frozen',videos=len(items),boundaries=sum(len(v['boundaries']) for v in items))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures={pool.submit(extract,v,out/'features'/f"{v['id']}.npz"):v for v in items}
        for future in as_completed(futures): log('features_completed',**future.result())
    rows=[];candidate_rows=[];method_timing=[]
    for item in items:
        f=dict(np.load(out/'features'/f"{item['id']}.npz"));n=len(f['times']);st=time.perf_counter();scores=signals(f)
        np.savez_compressed(out/'signals'/f"{item['id']}.npz",**scores) if (out/'signals').is_dir() else ((out/'signals').mkdir(),np.savez_compressed(out/'signals'/f"{item['id']}.npz",**scores))
        orders={'uniform':[]};orders.update({k:ranked_indices(s) for k,s in scores.items()});po,pm=pelt_order(f);orders['pelt_lab_fixed_grid']=po
        method_timing.append({'video_id':item['id'],'all_signal_and_pelt_seconds':time.perf_counter()-st,'pelt':pm})
        for method,order in orders.items():
            k=math.ceil(item['duration_s']/60*3)
            cand=np.array(order[:k],int)/FPS
            if method=='uniform':cand=np.linspace(0,item['duration_s'],k+2)[1:-1]
            for tol in (1,2,5):
                pairs,err=match(cand,[r['time_s'] for r in item['boundaries']],tol);tp=len(pairs);nr=len(item['boundaries']);nc=len(cand)
                candidate_rows.append({'video_id':item['id'],'split':item['split'],'reference_type':item['reference_type'],'method':method,'tol_s':tol,'requested_k':k,'actual_k':nc,'tp':tp,'n_ref':nr,'recall':tp/max(nr,1),'precision':tp/max(nc,1),'f1':2*tp/max(nr+nc,1),'matched_mae_s':float(np.mean(err)) if err else None})
            for rate in RATES:
                b=min(n,math.ceil(item['duration_s']*rate));sel=select_frames(order,n,b,method=='uniform')
                assert len(sel)==b and len(np.unique(sel))==b
                assert set(range(0,n,20))<=set(sel.tolist())
                ev=evaluate_selected(f['times'][sel],item['segments'],item['boundaries'])
                row={'video_id':item['id'],'split':item['split'],'reference_type':item['reference_type'],'method':method,'frames_per_second_budget':rate,'selected_frames':b,'dense_2fps_frames':n,**ev}
                rows.append(row)
                dump(out/'selections'/item['id']/f'{method}_{rate}.json',{'sample_indices':sel.tolist(),'times_s':f['times'][sel].tolist(),'ranked_candidates':order,'evaluation':ev})
        log('video_evaluated',video_id=item['id'],methods=len(orders),rows=len(orders)*len(RATES))
    dump(out/'results.json',{'rows':rows,'candidate_rows':candidate_rows,'timing':method_timing})
    scalar=[{k:v for k,v in r.items() if not k.endswith('_flags')} for r in rows];write_csv(out/'per_video_scores.csv',scalar);write_csv(out/'candidate_scores.csv',candidate_rows)
    aggregate=[]
    for split in ('development','evaluation'):
        for rate in RATES:
            for method in sorted(set(r['method'] for r in rows)):
                group=[r for r in rows if r['split']==split and r['method']==method and r['frames_per_second_budget']==rate]
                if not group:continue
                sums={k:sum(r[k] for r in group) for k in ['boundary_observed','n_boundaries','addition_stage_hit','n_addition_stages','short_addition_hit','n_short_additions','selected_frames','dense_2fps_frames']}
                aggregate.append({'split':split,'method':method,'frames_per_second_budget':rate,'videos':len(group),**sums,'boundary_observation_recall_micro':sums['boundary_observed']/max(1,sums['n_boundaries']),'boundary_observation_recall_macro':float(np.mean([r['boundary_observation_recall'] for r in group])),'addition_stage_coverage':sums['addition_stage_hit']/sums['n_addition_stages'] if sums['n_addition_stages'] else None,'short_addition_coverage':sums['short_addition_hit']/sums['n_short_additions'] if sums['n_short_additions'] else None})
    write_csv(out/'aggregate_scores.csv',aggregate);dump(out/'aggregate_scores.json',aggregate)
    log('benchmark_completed',videos=len(items),methods=len(set(r['method'] for r in rows)),observational_conditions=len(rows),candidate_metric_rows=len(candidate_rows))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);args=parser.parse_args();execute(HERE/'runs'/args.run_id)
