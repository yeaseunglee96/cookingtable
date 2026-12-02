"""Fixed-rule exploratory test: frame difference instead of optical flow."""
import json, time
from pathlib import Path
import cv2
import numpy as np

VIDEO=r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT=Path(__file__).resolve().parent / "fast_frame_diff_results.json"
start=time.perf_counter()
cap=cv2.VideoCapture(VIDEO)
fps=cap.get(cv2.CAP_PROP_FPS)
step=6
times=[]; grays=[]; index=0
while True:
    ok,frame=cap.read()
    if not ok:break
    t=index/fps
    if 3<=t<=133 and index%step==0:
        crop=frame[10:260,40:350]
        g=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
        grays.append(cv2.GaussianBlur(g,(3,3),0))
        times.append(t)
    index+=1
cap.release()
times=np.asarray(times)
energy=np.zeros(len(times)); active=np.zeros(len(times))
for i in range(1,len(times)):
    delta=cv2.absdiff(grays[i],grays[i-1])
    binary=(delta>20).astype(np.float32)
    active[i]=binary.mean()
    patch=[float(p.mean()) for row in np.array_split(binary,4,axis=0)
           for p in np.array_split(row,4,axis=1)]
    energy[i]=np.mean(sorted(patch)[-4:])
onset=np.zeros(len(times))
for i in range(1,len(times)):
    onset[i]=max(0,energy[i]-np.median(energy[max(0,i-4):i]))
score=0.5*energy/(np.percentile(energy,90)+1e-9)+0.5*onset/(np.percentile(onset,90)+1e-9)
peaks=[i for i in range(1,len(times)-1) if score[i]>=score[i-1] and score[i]>=score[i+1]]
order=sorted(peaks,key=lambda i:(-score[i],times[i]))
chosen=[]
for i in order:
    if all(abs(times[i]-times[j])>=3 for j in chosen):chosen.append(i)
    if len(chosen)==20:break
runtime=time.perf_counter()-start
result={"method":"4.17fps 4x4 patch frame difference; top4 patch activity+onset; min3s peak gap",
        "video":VIDEO,"caption_text_used":False,"ground_truth_used_in_selection":False,
        "crop_xyxy":[40,10,350,260],"frame_stride":step,"sample_rate_fps":fps/step,
        "frames":len(times),"runtime_wall_s":runtime,
        "candidates_s":sorted(round(float(times[i]),2) for i in chosen),
        "ranked_selected_s": [round(float(times[i]),2) for i in chosen],
        "candidates_by_budget_s": {str(n): sorted(round(float(times[i]),2) for i in chosen[:n])
                                   for n in (12,16,20)},
        "top_peak_s": [round(float(times[i]),2) for i in order[:30]]}
OUT.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
