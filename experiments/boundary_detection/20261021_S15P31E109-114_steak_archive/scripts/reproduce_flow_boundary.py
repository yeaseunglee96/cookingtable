"""Motion-only boundary proposals on caption-excluded cooking pixels.

This is inspired by FlowGEBD's patchwise optical-flow idea, not a faithful
implementation of its Pixel Tracking / Flow Normalization ensemble.
No ground-truth timestamp enters candidate selection.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np

from reproduce_adaptive_sampling import GT, metrics

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT=Path(__file__).parent
STEP=6 # 25/6 = 4.167 fps
MIN_GAP_S=3


def frames():
    cap=cv2.VideoCapture(str(VIDEO))
    fps=cap.get(cv2.CAP_PROP_FPS)
    index=0
    times=[];gray=[]
    while True:
        ok,frame=cap.read()
        if not ok:break
        t=index/fps
        if 3<=t<=133 and index%STEP==0:
            # Excludes right-side instructional captions and bottom timer.
            crop=frame[10:260,40:350]
            gray.append(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY))
            times.append(t)
        index+=1
    cap.release()
    return np.asarray(times),gray


def motion_scores(times,gray):
    energy=np.zeros(len(gray))
    for i in range(1,len(gray)):
        flow=cv2.calcOpticalFlowFarneback(gray[i-1],gray[i],None,
                                         0.5,3,15,3,5,1.2,0)
        mag=cv2.magnitude(flow[:,:,0],flow[:,:,1])
        patch=[]
        # Patchwise high-percentile motion detects local hand or pan motion.
        for ys in np.array_split(np.arange(mag.shape[0]),4):
            for xs in np.array_split(np.arange(mag.shape[1]),4):
                patch.append(float(np.percentile(mag[np.ix_(ys,xs)],90)))
        energy[i]=float(np.mean(sorted(patch)[-4:]))
    onset=np.zeros_like(energy)
    for i in range(1,len(energy)):
        baseline=np.median(energy[max(0,i-4):i])
        onset[i]=max(0.,energy[i]-baseline)
    # Two label-free motion cues: burst magnitude and onset relative to the
    # preceding second. Percentile scaling prevents a large flip dominating.
    def scale(x):
        return np.clip(x/(np.percentile(x,90)+1e-9),0,3)
    score=0.5*scale(energy)+0.5*scale(onset)
    return energy,onset,score


def select(times,score,budget):
    # Pick local peaks before enforcing temporal diversity.
    peaks=[]
    for i in range(1,len(score)-1):
        if score[i]>=score[i-1] and score[i]>=score[i+1]:
            peaks.append(i)
    order=sorted(peaks,key=lambda i:(-score[i],times[i]))
    chosen=[]
    for i in order:
        if all(abs(times[i]-times[j])>=MIN_GAP_S for j in chosen):
            chosen.append(i)
        if len(chosen)==budget:break
    if len(chosen)<budget:raise RuntimeError('not enough peaks')
    return sorted(chosen,key=lambda i:times[i])


def main():
    start=time.perf_counter()
    times,gray=frames()
    energy,onset,score=motion_scores(times,gray)
    result={'video':str(VIDEO),'method':'patchwise dense optical-flow magnitude + motion onset; FlowGEBD-inspired proxy, not paper implementation',
            'input':f'frame stride {STEP} at 25 fps (~{25/STEP:.3f} fps), seconds 3..133, crop x=40:350 y=10:260',
            'analyzed_frames':len(times),'selection_used_ground_truth':False,
            'ground_truth_action_onsets_s':GT,'conditions':{},
            'signal':[{ 't_s':round(float(t),3),'energy':float(e),'onset':float(o),'score':float(s)}
                      for t,e,o,s in zip(times,energy,onset,score)]}
    for n in [12,20]:
        idx=select(times,score,n)
        pred=[round(float(times[i]),2) for i in idx]
        result['conditions'][str(n)]={'candidates_s':pred,**metrics(pred)}
    result['runtime_s']=round(time.perf_counter()-start,2)
    (OUT/'flow_boundary_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n,c in result['conditions'].items():
        print(n,c['matched'],c['missed_gt'],c['candidates_s'])
    print('runtime',result['runtime_s'])


if __name__=='__main__':main()
