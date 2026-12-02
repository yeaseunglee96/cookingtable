"""8fps non-model spatial features for small/local actions; no label input."""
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

FPS=8
WIDTH=192
GRID=4


def tiles_mean(array):
    h,w=array.shape[:2]
    if array.ndim==2:array=array[:,:,None]
    return array.reshape(GRID,h//GRID,GRID,w//GRID,-1).mean(axis=(1,3)).reshape(GRID*GRID,-1)


def extract_one(media,cache):
    started=time.perf_counter();video=ROOT/media['video']
    assert sha(video)==media['video_sha256']
    cap=cv2.VideoCapture(str(video));ow=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));oh=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));cap.release()
    width=WIDTH;height=max(GRID,round(oh/ow*width/GRID)*GRID)
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(video),'-vf',f'fps={FPS}:start_time=0,scale={width}:{height}:flags=area','-f','rawvideo','-pix_fmt','bgr24','-']
    proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    color=[];motion=[];histograms=[];previous=None;frame_bytes=width*height*3
    while True:
        raw=proc.stdout.read(frame_bytes)
        if not raw:break
        if len(raw)!=frame_bytes:raise RuntimeError('partial raw frame')
        frame=np.frombuffer(raw,np.uint8).reshape(height,width,3)
        hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV);gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        angle=hsv[:,:,0].astype(np.float32)*(2*np.pi/180)
        sat=hsv[:,:,1].astype(np.float32)/255;val=hsv[:,:,2].astype(np.float32)/255
        edge=np.abs(cv2.Laplacian(gray,cv2.CV_32F))/255
        features=np.stack([sat*np.cos(angle),sat*np.sin(angle),sat,val,edge],axis=-1)
        color.append(tiles_mean(features).astype(np.float32))
        difference=np.zeros_like(gray,dtype=np.float32) if previous is None else cv2.absdiff(gray,previous).astype(np.float32)/255
        motion.append(tiles_mean(difference).ravel().astype(np.float32))
        histogram=cv2.calcHist([hsv],[0,1],None,[12,8],[0,180,0,256]).ravel();histogram/=histogram.sum()
        histograms.append(histogram)
        previous=gray
    error=proc.stderr.read();code=proc.wait()
    if code:raise RuntimeError(error.decode(errors='replace')[-500:])
    assert abs(len(color)/FPS-media['duration_s'])<.5
    cache.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(cache,times=np.arange(len(color))/FPS,color=np.asarray(color),motion=np.asarray(motion),hist=np.asarray(histograms))
    return dict(video_id=media['id'],video_sha256=media['video_sha256'],source=cache.relative_to(ROOT).as_posix(),sha256=sha(cache),
                fps=FPS,samples=len(color),frame_size=[width,height],grid=[GRID,GRID],seconds=time.perf_counter()-started)


def main(cache_id,workers):
    out=HERE/'feature_sets'/cache_id;out.mkdir(parents=True,exist_ok=False)
    prior=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))
    # Only media properties enter extraction, not segments or boundaries.
    media=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in prior['inputs']]
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),fps=FPS,width=WIDTH,grid=GRID,execution_source_sha256=sha(Path(__file__)),
                  execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  inputs=media,opencv=cv2.__version__,numpy=np.__version__,model_calls=0,paid_calls=0,
                  note='Hue circular mean, saturation/value/edge and per-tile interframe gray difference; numerical features, no trained weights.')
    dump(out/'protocol.json',protocol);receipts={};start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(extract_one,m,out/'features'/(m['id']+'.npz')) for m in media]
        for future in as_completed(futures):
            r=future.result();receipts[r['video_id']]=r;dump(out/'receipts.json',receipts)
            print(json.dumps(dict(event='dense_features',completed=len(receipts),total=len(media),video_id=r['video_id'],seconds=r['seconds'])),flush=True)
    assert sha(Path(__file__))==protocol['execution_source_sha256']
    dump(out/'validation.json',dict(status='passed',videos=len(receipts),original_video_hashes_checked=True,fps=FPS,source_unchanged=True,
                                    elapsed_seconds=time.perf_counter()-start,model_calls=0,paid_calls=0))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache-id',required=True);p.add_argument('--workers',type=int,default=3)
    args=p.parse_args();main(args.cache_id,args.workers)
