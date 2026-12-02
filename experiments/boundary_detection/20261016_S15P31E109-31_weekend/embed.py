"""User-authorized CLIP/DINOv2 extension. Same videos/grid/budgets as run.py."""
import argparse,json,time,os,subprocess,math
from pathlib import Path
import numpy as np
import run

def extract_models(item,clip,preprocess,dino,processor,torch,cache):
    from PIL import Image
    video=run.input_path(item['video'])
    cmd=[run.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(video),'-vf','fps=2:start_time=0,scale=320:-2:flags=area','-f','rawvideo','-pix_fmt','rgb24','-']
    cap=run.cv2.VideoCapture(str(video));w=320;h=round(cap.get(run.cv2.CAP_PROP_FRAME_HEIGHT)/cap.get(run.cv2.CAP_PROP_FRAME_WIDTH)*w/2)*2;cap.release()
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    batch=[];ce=[];de=[];started=time.perf_counter()
    def flush():
        if not batch:return
        with torch.inference_mode():
            x=torch.stack([preprocess(im) for im in batch])
            c=clip.encode_image(x).float();c=torch.nn.functional.normalize(c,dim=-1);ce.append(c.numpy())
            inp=processor(images=batch,return_tensors='pt')
            d=dino(**inp).last_hidden_state[:,1:,:].mean(1).float();d=torch.nn.functional.normalize(d,dim=-1);de.append(d.numpy())
        batch.clear()
        if sum(len(x) for x in ce)%128==0:print(json.dumps({'event':'embedding_progress','video_id':item['id'],'frames':sum(len(x) for x in ce),'seconds':time.perf_counter()-started}),flush=True)
    while True:
        buf=proc.stdout.read(w*h*3)
        if not buf:break
        if len(buf)!=w*h*3:raise RuntimeError('partial embedding frame')
        batch.append(Image.fromarray(np.frombuffer(buf,np.uint8).reshape(h,w,3)))
        if len(batch)==16:flush()
    flush();err=proc.stderr.read();code=proc.wait()
    if code:raise RuntimeError('decoder failure')
    c=np.concatenate(ce);d=np.concatenate(de);np.savez_compressed(cache,clip=c,dino_mean=d,times=np.arange(len(c))/2)
    return {'video_id':item['id'],'seconds':time.perf_counter()-started,'samples':len(c),'clip_shape':list(c.shape),'dino_shape':list(d.shape),'cache_sha256':run.sha(cache)}
def cos_tw(x):
    n=len(x);s=np.zeros(n);w=10
    for i in range(w,n-w):
        a=x[i-w:i].mean(0);b=x[i:i+w].mean(0);s[i]=1-np.dot(a,b)/max(np.linalg.norm(a)*np.linalg.norm(b),1e-12)
    return s
def main(out,limit):
    import torch,open_clip,transformers
    from transformers import AutoImageProcessor,AutoModel
    from sklearn.cluster import KMeans
    torch.set_num_threads(max(1,min(8,(os.cpu_count() or 4)//2)))
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'));items=protocol['inputs']
    if limit:items=items[:limit]
    folder=out/'embedding';folder.mkdir(exist_ok=True)
    meta={'authorization':'User explicitly approved new CLIP/DINOv2 feature extraction in this benchmark on 2026-10-16','model_policy':'Generative calls remain gemini-3.8-flash / medium','source_commit':run.git('rev-parse','HEAD'),'source_sha256':run.sha(Path(__file__)),'clip':{'architecture':'ViT-B-16','pretrained':'laion2b_s34b_b88k','pooling':'normalized encode_image','preprocessing':'open_clip official evaluation transform'},'dino':{'repository':'facebook/dinov2-base','pooling':'mean patch tokens, normalized','preprocessing':'AutoImageProcessor official resize/center crop'},'device':'cpu','torch':torch.__version__,'open_clip':open_clip.__version__,'transformers':transformers.__version__,'sample_fps':2,'threads':torch.get_num_threads(),'seed':0,'inputs':[v['id'] for v in items],'status':'loading_models'}
    run.dump(folder/'protocol.json',meta)
    print('Loading approved CLIP and DINOv2 weights on CPU',flush=True)
    clip,_,preprocess=open_clip.create_model_and_transforms('ViT-B-16',pretrained='laion2b_s34b_b88k',device='cpu');clip.eval()
    processor=AutoImageProcessor.from_pretrained('facebook/dinov2-base');dino=AutoModel.from_pretrained('facebook/dinov2-base').eval()
    meta['dino']['resolved_commit']=getattr(dino.config,'_commit_hash',None)
    meta['status']='extracting';run.dump(folder/'protocol.json',meta)
    timings=[];rows=[];candrows=[]
    for item in items:
        path=folder/f"{item['id']}.npz"
        if not path.exists():
            t=extract_models(item,clip,preprocess,dino,processor,torch,path);timings.append(t);print(json.dumps(t),flush=True);run.dump(folder/'timing.json',timings)
        f=dict(np.load(path));classic=dict(np.load(out/'features'/f"{item['id']}.npz"));n=len(f['times'])
        assert n==len(classic['times'])
        d=f['dino_mean'];c=f['clip'];kclusters=max(2,math.ceil(item['duration_s']/30))
        lab=KMeans(n_clusters=kclusters,n_init=10,random_state=0).fit_predict(d)
        ds=np.r_[0,1-(d[1:]*d[:-1]).sum(1)];ks=np.r_[0,(lab[1:]!=lab[:-1]).astype(float)]*(1+ds)
        scores={'dino_tw5':cos_tw(d),'clip_tw5':cos_tw(c),'dino_adjacent':ds,'dino_kmeans':ks}
        smooth=run.uniform_filter1d(d,size=10,axis=0);smooth/=np.maximum(np.linalg.norm(smooth,axis=1,keepdims=True),1e-9)
        scores['abd_style_dino']=np.r_[0,1-(smooth[1:]*smooth[:-1]).sum(1)]
        # Foote checkerboard novelty over normalized patch-mean embeddings.
        fs=np.zeros(n)
        for i in range(10,n-10):
            a=d[i-10:i].mean(0);b=d[i:i+10].mean(0);fs[i]=np.dot(a-b,a-b)
        scores['foote_style_dino']=fs
        orders={m:run.ranked_indices(s) for m,s in scores.items()}
        orders['dino_kmeans']=[i for i in orders['dino_kmeans'] if ks[i]>0]
        a=run.ranked_indices(classic['gray_diff']);b=orders['dino_kmeans'];mix=[]
        for i in range(max(len(a),len(b))):
            for order in (a,b):
                if i<len(order) and order[i] not in mix:mix.append(order[i])
        orders['half_gray_dino']=mix
        np.savez_compressed(folder/f"{item['id']}_signals.npz",**scores)
        for method,order in orders.items():
            kk=math.ceil(item['duration_s']/60*3);ct=np.array(order[:kk])/2
            for tol in (1,2,5):
                pp,err=run.match(ct,[r['time_s'] for r in item['boundaries']],tol);tp=len(pp);nr=len(item['boundaries'])
                candrows.append({'video_id':item['id'],'split':item['split'],'reference_type':item['reference_type'],'method':method,'tol_s':tol,'requested_k':kk,'actual_k':len(ct),'tp':tp,'n_ref':nr,'recall':tp/max(nr,1),'precision':tp/max(len(ct),1),'f1':2*tp/max(nr+len(ct),1),'matched_mae_s':float(np.mean(err)) if err else None})
            for rate in run.RATES:
                budget=min(n,math.ceil(item['duration_s']*rate));sel=run.select_frames(order,n,budget)
                ev=run.evaluate_selected(f['times'][sel],item['segments'],item['boundaries'])
                rows.append({'video_id':item['id'],'split':item['split'],'reference_type':item['reference_type'],'method':method,'frames_per_second_budget':rate,'selected_frames':budget,'dense_2fps_frames':n,**ev})
                run.dump(out/'selections'/item['id']/f'{method}_{rate}.json',{'sample_indices':sel.tolist(),'times_s':f['times'][sel].tolist(),'ranked_candidates':order,'evaluation':ev})
        run.dump(folder/'results.json',{'rows':rows,'candidate_rows':candrows,'timing':timings,'status':'running'})
        print('Embedding methods evaluated '+item['id'],flush=True)
    meta['status']='completed';run.dump(folder/'protocol.json',meta)
    run.dump(folder/'results.json',{'rows':rows,'candidate_rows':candrows,'timing':timings,'status':'completed'})
    print('Embedding benchmark completed',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',default='20261016_initial');p.add_argument('--limit',type=int);args=p.parse_args();main(run.HERE/'runs'/args.run_id,args.limit)
