"""KTS sampling-rate ablation with the same crop, candidate budgets, and GT.

Four FPS is extracted once; nested 0.5/1/2 FPS grids are subsets. The
minimum segment duration is 3 seconds where the grid permits; at 0.5 FPS it
rounds up to two samples, or 4 seconds.
"""
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel,CLIPProcessor

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
ROOT=Path(__file__).parent
GT=(14,24,39,46,52,57,70,78,83,88,104)
TIMES=np.arange(3,133.0001,.25)


def extract_features():
    images=[]
    cap=cv2.VideoCapture(str(VIDEO))
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,float(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame unavailable at {t:.2f}s')
        rgb=cv2.cvtColor(frame[10:260,40:350],cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
    cap.release()
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inputs=processor(images=images[i:i+16],return_tensors='pt')
            vec=model.get_image_features(**inputs)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    return np.concatenate(features).astype(np.float64)


def kts(features,n_boundaries,min_length):
    gram=features@features.T
    n=len(features)
    prefix=np.zeros((n+1,n+1),dtype=np.float64)
    prefix[1:,1:]=gram.cumsum(0).cumsum(1)
    m=n_boundaries+1
    dp=np.full((m+1,n+1),-np.inf)
    prev=np.full((m+1,n+1),-1,dtype=np.int32)
    dp[0,0]=0
    for seg in range(1,m+1):
        for j in range(seg*min_length,n+1):
            i=np.arange((seg-1)*min_length,j-min_length+1)
            within=(prefix[j,j]-prefix[i,j]-prefix[j,i]+prefix[i,i])/(j-i)
            values=dp[seg-1,i]+within
            index=int(np.argmax(values))
            dp[seg,j]=values[index]
            prev[seg,j]=i[index]
    ends=[];j=n
    for seg in range(m,0,-1):
        i=int(prev[seg,j]);ends.append(i);j=i
    assert j==0
    return sorted(i for i in ends if i>0)


def match(pred,tol):
    from functools import lru_cache
    gt=GT;pred=tuple(sorted(pred))
    @lru_cache(None)
    def rec(i,j):
        if i==len(gt) or j==len(pred):return 0,0,()
        choices=[rec(i+1,j),rec(i,j+1)]
        error=abs(gt[i]-pred[j])
        if error<=tol:
            n,e,pairs=rec(i+1,j+1)
            choices.append((n+1,e+error,((gt[i],pred[j],error),)+pairs))
        return max(choices,key=lambda v:(v[0],-v[1]))
    n,error,pairs=rec(0,0)
    return {'matched':n,'total':len(gt),'recall':n/len(gt),
            'missed_gt_s':sorted(set(gt)-{p[0] for p in pairs}),
            'matches':[{'gt_s':g,'candidate_s':round(float(p),2),'error_s':round(float(e),2)} for g,p,e in pairs]}


def main():
    started=time.perf_counter()
    cache=ROOT/'clip_4fps_masked.npy'
    if cache.exists():
        features=np.load(cache)
        extraction_s=None
    else:
        features=extract_features()
        np.save(cache,features)
        extraction_s=round(time.perf_counter()-started,2)
    assert len(features)==len(TIMES)
    result={'video':str(VIDEO),'crop':'x=40:350 y=10:260; subtitles and timer excluded',
            'ground_truth_s':GT,'ground_truth_used_in_selection':False,
            'grid':'3..133s inclusive at 4fps; lower rates are nested subsets',
            'candidate_budgets':[12,16,20],'min_segment_target_duration_s':3,
            'feature_extraction_4fps_s':extraction_s,'conditions':{}}
    for fps,stride in [(0.5,8),(1,4),(2,2),(4,1)]:
        subset=features[::stride]
        times=TIMES[::stride]
        minlen=max(1,math.ceil(3*fps))
        block={'frames':len(subset),'actual_min_segment_duration_s':minlen/fps,'conditions':{}}
        for budget in [12,16,20]:
            indices=kts(subset,budget,minlen)
            pred=[round(float(times[i]),2) for i in indices]
            block['conditions'][str(budget)]={'candidates_s':pred,
                'recall_pm1':match(pred,1),'recall_pm3':match(pred,3)}
        result['conditions'][str(fps)]=block
    result['total_runtime_s']=round(time.perf_counter()-started,2)
    (ROOT/'fps_ablation_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('extract4fps',extraction_s,'total',result['total_runtime_s'])
    for fps,block in result['conditions'].items():
        print('fps',fps,'frames',block['frames'])
        for budget,c in block['conditions'].items():
            print(' ',budget,'pm1',c['recall_pm1']['matched'],'pm3',c['recall_pm3']['matched'],
                  'miss',c['recall_pm3']['missed_gt_s'])


if __name__=='__main__':main()
