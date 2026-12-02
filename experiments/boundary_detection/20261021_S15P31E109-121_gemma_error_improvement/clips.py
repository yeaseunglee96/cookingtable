"""Local silent 8-second source-video excerpts for four representative errors."""
import cv2,numpy as np
from cache_scores import HERE,core
from audit import ROOT

def main():
    out=HERE/'runs/baseline_audit/clips';out.mkdir(exist_ok=False);receipts=[]
    cases=core.read(HERE/'runs/baseline_audit/cases.json')
    for key in ['FN09','FN14','FP48','FP65']:
        c=next(c for c in cases if c['case_id']==key);cap=cv2.VideoCapture(str(ROOT/c['lfs_object']));assert cap.isOpened()
        start=max(0,c['time_s']-4);cap.set(cv2.CAP_PROP_POS_MSEC,start*1000)
        fps=cap.get(cv2.CAP_PROP_FPS);ok,frame=cap.read();assert ok
        h,w=frame.shape[:2];scale=min(1,640/max(h,w));size=(int(w*scale)//2*2,int(h*scale)//2*2)
        writer=cv2.VideoWriter(str(out/(key+'.mp4')),cv2.VideoWriter_fourcc(*'mp4v'),fps,size);assert writer.isOpened()
        n=0;first=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
        while ok and n<round(8*fps):
            writer.write(cv2.resize(frame,size));n+=1;ok,frame=cap.read()
        cap.release();writer.release();check=cv2.VideoCapture(str(out/(key+'.mp4')));assert int(check.get(cv2.CAP_PROP_FRAME_COUNT))==n;check.release()
        receipts.append(dict(case_id=key,original_oid=c['oid'],requested_start_s=start,first_reported_s=first,frames=n,fps=fps,
            duration_s=n/fps,size=size,output_sha256=core.sha(out/(key+'.mp4')),audio=False,scope='local resized silent video excerpt; full motion at original fps; nominal seek, no independent PTS verification'))
        print(key,flush=True)
    core.dump(out/'receipt.json',receipts)

if __name__=='__main__':main()
