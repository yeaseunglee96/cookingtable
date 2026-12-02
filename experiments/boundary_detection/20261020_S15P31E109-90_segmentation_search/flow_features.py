"""Deterministic local optical-flow descriptors, without learned weights or APIs."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import time
import cv2
import imageio_ffmpeg
import numpy as np
from search import HERE,ROOT,SNAPSHOT,sha,dump

FPS=4
WIDTH=160
GRID=4


def describe(flow):
    h,w=flow.shape[:2]
    residual=flow-np.median(flow.reshape(-1,2),axis=0)
    magnitude=np.linalg.norm(residual,axis=2)
    yy,xx=np.mgrid[:h,:w];dx=(xx-(w-1)/2)/w;dy=(yy-(h-1)/2)/h
    radial=(residual[:,:,0]*dx+residual[:,:,1]*dy)/np.maximum(np.sqrt(dx**2+dy**2),.01)
    # Motion components per second; fraction threshold remains 0.25 px/frame.
    raw=np.stack([magnitude*FPS,residual[:,:,0]*FPS,residual[:,:,1]*FPS,
                  np.maximum(radial,0)*FPS,np.maximum(-radial,0)*FPS,(magnitude>.25).astype(float)],axis=-1)
    tiles=raw.reshape(GRID,h//GRID,GRID,w//GRID,6).transpose(0,2,1,3,4).reshape(16,-1,6)
    p90=np.quantile(tiles[:,:,0],.9,axis=1)[:,None]
    return np.c_[tiles.mean(axis=1),p90].astype(np.float32)


def extract(media,out):
    started=time.perf_counter();video=ROOT/media['video'];assert sha(video)==media['video_sha256']
    cap=cv2.VideoCapture(str(video));ow=cap.get(cv2.CAP_PROP_FRAME_WIDTH);oh=cap.get(cv2.CAP_PROP_FRAME_HEIGHT);cap.release()
    h=max(4,round(oh/ow*WIDTH/4)*4);w=WIDTH
    args=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(video),'-vf',f'fps={FPS}:start_time=0,scale={w}:{h}:flags=area','-f','rawvideo','-pix_fmt','gray','-']
    proc=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE);features=[];previous=None
    while True:
        raw=proc.stdout.read(h*w)
        if not raw:break
        assert len(raw)==h*w
        gray=np.frombuffer(raw,np.uint8).reshape(h,w)
        flow=np.zeros((h,w,2),np.float32) if previous is None else cv2.calcOpticalFlowFarneback(previous,gray,None,.5,3,15,3,5,1.2,0)
        features.append(describe(flow));previous=gray
    error=proc.stderr.read();code=proc.wait()
    if code:raise RuntimeError(error.decode(errors='replace')[-500:])
    assert abs(len(features)/FPS-media['duration_s'])<.5
    path=out/'features'/(media['id']+'.npz');path.parent.mkdir(exist_ok=True)
    np.savez_compressed(path,times=np.arange(len(features))/FPS,flow=np.asarray(features))
    return dict(video_id=media['id'],video_sha256=media['video_sha256'],source=path.relative_to(ROOT).as_posix(),sha256=sha(path),samples=len(features),fps=FPS,frame_size=[w,h],seconds=time.perf_counter()-started)


def main(cache_id):
    cv2.setNumThreads(1);out=HERE/'feature_sets'/cache_id;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];media=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in items]
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  fps=FPS,width=WIDTH,grid=GRID,inputs=media,opencv=cv2.__version__,model_calls=0,paid_calls=0,workers=2,
                  method='Farneback dense flow, pyr_scale=.5 levels=3 winsize=15 iterations=3 poly_n=5 poly_sigma=1.2 flags=0. Subtract per-frame spatial median flow vector. No trained weights.',
                  channels=['mean residual speed px/s','mean residual vx px/s','mean residual vy px/s','mean outward radial speed px/s','mean inward radial speed px/s','moving area >.25px/frame','p90 residual speed px/s'],
                  caveat='Radial directions refer to frame center, not a verified pan/hand/object location. Optical flow is estimated motion, not robot dynamics.')
    dump(out/'protocol.json',protocol);receipts={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(extract,m,out) for m in media]
        for future in as_completed(futures):
            r=future.result();receipts[r['video_id']]=r;dump(out/'receipts.json',receipts);print(json.dumps(dict(event='flow_features',completed=len(receipts),total=32,video_id=r['video_id'],seconds=r['seconds'])),flush=True)
    assert sha(Path(__file__))==protocol['execution_source_sha256']
    dump(out/'validation.json',dict(status='passed',videos=len(receipts),original_video_hashes_checked=True,fps=FPS,source_unchanged=True,elapsed_seconds=time.perf_counter()-start,model_calls=0,paid_calls=0))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache-id',required=True);a=p.parse_args();main(a.cache_id)
