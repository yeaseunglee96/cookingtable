"""Training-free interaction proxy on caption-free cooking pixels.

This is an HOI-inspired pilot, NOT the pretrained HOI detector or sparse-label
training method of Sayed et al. All candidate selection is label-free. The
border-connected skin mask is filtered by temporal-median background change.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT=Path(__file__).parent
TIMES=np.arange(3,134)
GT=[14,24,39,46,52,57,70,78,83,88,104]
ROI=(slice(15,300),slice(45,335))

def load_frames():
    cap=cv2.VideoCapture(str(VIDEO))
    images=[]
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,float(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame {t} unavailable')
        # Original right-side captions and bottom-right timer lie outside this crop.
        images.append(frame[:352,:340].copy())
    cap.release()
    return images

def border_connected_skin(frame,background):
    ycc=cv2.cvtColor(frame,cv2.COLOR_BGR2YCrCb)
    cr=ycc[:,:,1];cb=ycc[:,:,2]
    color=(cr>=135)&(cr<=180)&(cb>=85)&(cb<=135)
    # The wooden countertop has skin-like color but is static. Reject pixels
    # close to their temporal median before looking for entering hands.
    changed=np.max(cv2.absdiff(frame,background),axis=2)>25
    raw=(color&changed).astype(np.uint8)
    raw=cv2.morphologyEx(raw,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    count,labels,stats,_=cv2.connectedComponentsWithStats(raw,8)
    h,w=raw.shape
    kept=np.zeros_like(raw)
    for i in range(1,count):
        x,y,bw,bh,area=stats[i]
        if area>=90 and (x<=2 or y<=2 or x+bw>=w-2 or y+bh>=h-2):
            kept[labels==i]=1
    return kept

def interaction_signal(images):
    background=np.median(np.stack(images),axis=0).astype(np.uint8)
    prev=None
    data=[]
    masks=[]
    for image in images:
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        mask=border_connected_skin(image,background)
        masks.append(mask)
        area=float(mask[ROI].mean())
        contact=float(area>0.003)
        if prev is None:
            hand_motion=pan_motion=0.0
        else:
            flow=cv2.calcOpticalFlowFarneback(prev,gray,None,0.5,3,15,3,5,1.2,0)
            mag=np.linalg.norm(flow,axis=2)
            sub=mag[ROI]
            hand=mask[ROI].astype(bool)
            hand_motion=float(np.mean(sub[hand])) if hand.any() else 0.0
            pan_motion=float(np.mean(np.clip(sub,0,20)))
        data.append([area,contact,hand_motion,pan_motion])
        prev=gray
    return np.asarray(data),masks

def score_signal(data):
    # Fixed robust normalization and smoothing; no GT used.
    area,contact,hand_motion,pan_motion=data.T
    def robust(x):
        return np.clip(x/(np.percentile(x,90)+1e-6),0,3)
    area_delta=np.abs(np.diff(area,prepend=area[0]))
    contact_delta=np.abs(np.diff(contact,prepend=contact[0]))
    hm=robust(hand_motion)
    pm=robust(pan_motion)
    score=1.3*robust(area_delta)+1.1*contact_delta+0.7*hm+1.0*pm
    score[:2]=0
    return score

def select(score,budget,min_gap=3):
    chosen=[]
    for i in np.argsort(score)[::-1]:
        t=int(TIMES[i])
        if all(abs(t-c)>=min_gap for c in chosen):chosen.append(t)
        if len(chosen)==budget:break
    return sorted(chosen)

def kts(features,budget,min_len=3):
    gram=features@features.T
    n=len(features)
    p=np.zeros((n+1,n+1),dtype=np.float64)
    p[1:,1:]=gram.cumsum(0).cumsum(1)
    def val(i,j):return (p[j,j]-p[i,j]-p[j,i]+p[i,i])/(j-i)
    m=budget+1
    dp=np.full((m+1,n+1),-np.inf);prev=np.full((m+1,n+1),-1,dtype=int)
    dp[0,0]=0
    for seg in range(1,m+1):
        for j in range(seg*min_len,n+1):
            values=[dp[seg-1,i]+val(i,j) for i in range((seg-1)*min_len,j-min_len+1)]
            a=int(np.argmax(values));i=(seg-1)*min_len+a
            dp[seg,j]=values[a];prev[seg,j]=i
    starts=[];j=n
    for seg in range(m,0,-1):
        i=int(prev[seg,j]);starts.append(i);j=i
    return sorted(int(TIMES[i]) for i in starts if i>0)

def evaluate(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    gs,ps,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in gs and p not in ps:
            gs.add(g);ps.add(p);matches.append({'gt_s':g,'candidate_s':p,'error_s':error})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'missed_gt_s':sorted(set(GT)-gs),'matches':sorted(matches,key=lambda x:x['gt_s'])}

def main():
    start=time.perf_counter()
    images=load_frames()
    data,masks=interaction_signal(images)
    signal=score_signal(data)
    proxy={str(n):select(signal,n) for n in [12,20]}
    # Same caption-free image pixels and 1-fps schedule for the KTS comparison.
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inp=processor(images=[Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB)) for f in images[i:i+16]],return_tensors='pt')
            vec=model.get_image_features(**inp)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    features=np.concatenate(features).astype(np.float64)
    np.save(OUT/'hoi_proxy_features.npy',features)
    result={'video':str(VIDEO),'duration_s':137.28,'input':'1 fps, seconds 3..133, crop x=0:340 y=0:352',
            'method':'temporal-median foreground-filtered border-connected skin + optical flow interaction proxy; not a trained HOI detector',
            'candidate_selection_used_ground_truth':False,
            'ground_truth_action_onsets_s':GT,'runtime_s':round(time.perf_counter()-start,2),'conditions':{},
            'signal_per_second':{str(int(t)):{'hand_area':float(v[0]),'contact_proxy':int(v[1]),
                                       'hand_motion':float(v[2]),'pan_motion':float(v[3]),'score':float(s)}
                                 for t,v,s in zip(TIMES,data,signal)}}
    for n in [12,20]:
        h=proxy[str(n)];k=kts(features,n)
        result['conditions'][str(n)]={'interaction_proxy':{'candidates_s':h,**evaluate(h)},
                                      'kts_same_input':{'candidates_s':k,**evaluate(k)}}
    (OUT/'hoi_proxy_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n in [12,20]:
        c=result['conditions'][str(n)]
        print(n,'HOI proxy',c['interaction_proxy']['matched'],c['interaction_proxy']['candidates_s'],
              'KTS',c['kts_same_input']['matched'],c['kts_same_input']['candidates_s'])
    print('runtime',result['runtime_s'])

if __name__=='__main__':main()
