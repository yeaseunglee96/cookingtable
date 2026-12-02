"""Caption-excluded CLIP/KTS boundary proposal experiment for one local cooking video."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO = Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT = Path(__file__).parent
MODEL = 'openai/clip-vit-base-patch32'
# Prespecified visible action onsets from the user's ranges. Passive cooking starts excluded.
GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]

def frames():
    cap = cv2.VideoCapture(str(VIDEO))
    images, seconds = [], []
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
    # Exclude the title card at the end; the cooking view continues through 133 s.
    for t in range(3, min(int(duration), 134)):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        # Pan and food only: removes right-side subtitles and bottom timer.
        rgb = cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
        seconds.append(t)
    cap.release()
    return images, seconds

def kts(features, n_boundaries, min_length=3):
    # Linear kernel on unit-normalized CLIP visual embeddings.
    gram = features @ features.T
    n = len(features)
    prefix = np.zeros((n+1,n+1), dtype=np.float64)
    prefix[1:,1:] = gram.cumsum(axis=0).cumsum(axis=1)
    def score(i,j):
        return (prefix[j,j]-prefix[i,j]-prefix[j,i]+prefix[i,i])/(j-i)
    m = n_boundaries + 1
    dp = np.full((m+1,n+1), -np.inf)
    back = np.full((m+1,n+1), -1, dtype=int)
    dp[0,0] = 0
    for s in range(1,m+1):
        for j in range(s*min_length,n+1):
            best = -np.inf
            arg = -1
            for i in range((s-1)*min_length,j-min_length+1):
                value = dp[s-1,i]+score(i,j)
                if value > best:
                    best,arg = value,i
            dp[s,j],back[s,j] = best,arg
    starts=[]
    j=n
    for s in range(m,0,-1):
        i=back[s,j]
        starts.append(i)
        j=i
    return sorted(starts[:-1])[1:] if starts[-1] != 0 else sorted(x for x in starts if x>0)

def metrics(pred, tol=3):
    # Maximum-cardinality greedy matching for equal tolerance windows.
    edges = sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p);matches.append({'gt':g,'candidate':p,'error_s':error})
    return {'recall':len(matches)/len(GT),'matched':len(matches),'total_gt':len(GT),
            'median_error_s':float(np.median([x['error_s'] for x in matches])) if matches else None,
            'matches':sorted(matches,key=lambda x:x['gt']),'missed_gt':sorted(set(GT)-used_g)}

def main():
    start=time.perf_counter()
    images,seconds=frames()
    processor=CLIPProcessor.from_pretrained(MODEL, local_files_only=True)
    model=CLIPModel.from_pretrained(MODEL, local_files_only=True).eval()
    batch_size=16
    feats=[]
    with torch.inference_mode():
        for i in range(0,len(images),batch_size):
            inputs=processor(images=images[i:i+batch_size], return_tensors='pt')
            f=model.get_image_features(**inputs)
            if hasattr(f,'pooler_output'):
                f=f.pooler_output
            f=torch.nn.functional.normalize(f,dim=-1)
            feats.append(f.cpu().numpy())
    arr=np.concatenate(feats).astype(np.float64)
    np.save(OUT/'clip_masked_1fps.npy',arr)
    results={'video':str(VIDEO),'duration_s':137.28,'sampling':f'1 fps {seconds[0]}..{seconds[-1]} s, crop x=40:350 y=10:260',
             'model':MODEL,'ground_truth_action_onsets_s':GT,'runtime_s':None,'conditions':{}}
    for budget in (12,20):
        idx=kts(arr,budget)
        pred=[seconds[i] for i in idx]
        results['conditions'][f'kts_{budget}']={'candidates_s':pred,**metrics(pred)}
        uniform=np.linspace(seconds[0],seconds[-1],budget+2)[1:-1]
        upred=[int(round(x)) for x in uniform]
        results['conditions'][f'uniform_{budget}']={'candidates_s':upred,**metrics(upred)}
    results['runtime_s']=round(time.perf_counter()-start,2)
    (OUT/'kts_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
