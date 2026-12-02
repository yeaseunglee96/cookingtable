"""Pinned-encoder attention features at historical AI50 observation timestamps."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import time
import itertools
import cv2
import imageio_ffmpeg
import numpy as np
import torch
from PIL import Image
from attention import load_gemma, load_internvideo

H = pathlib.Path(__file__).resolve().parent
R = H.parents[2]
DATA = R/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50'
FILTER = "setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',showinfo"

def sha(p):
    h=hashlib.sha256()
    with pathlib.Path(p).open('rb') as f:
        for b in iter(lambda:f.read(8<<20),b''): h.update(b)
    return h.hexdigest()

def dump(p,x):
    p=pathlib.Path(p);tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8');tmp.replace(p)

def native_frames(media,log):
    cap=cv2.VideoCapture(str(media));w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));cap.release()
    size=w*h*3
    with log.open('wb') as err:
        proc=subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-nostdin','-threads','2','-i',str(media),'-an','-vf',FILTER,'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE,stderr=err)
        try:
            while True:
                raw=proc.stdout.read(size)
                if not raw: break
                assert len(raw)==size
                yield Image.fromarray(np.frombuffer(raw,np.uint8).reshape(h,w,3))
            assert proc.wait()==0
        finally:
            if proc.poll() is None:proc.kill();proc.wait()

def clip_frames(media):
    vf='setpts=PTS-STARTPTS,fps=4,scale=224:224:force_original_aspect_ratio=increase,crop=224:224'
    raw=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-nostdin','-threads','2','-i',str(media),'-an','-vf',vf,'-f','rawvideo','-pix_fmt','rgb24','pipe:1'],capture_output=True,check=True).stdout
    return np.frombuffer(raw,np.uint8).reshape(-1,224,224,3)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--encoder',choices=['gemma','internvideo'],required=True);parser.add_argument('--smoke',action='store_true');parser.add_argument('--batch',type=int,default=8);a=parser.parse_args()
    torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    out=H/'features'/a.encoder;out.mkdir(parents=True,exist_ok=True)
    dataset=json.loads((DATA/'data/dataset.json').read_text(encoding='utf-8'))
    model,probe,encode=(load_gemma if a.encoder=='gemma' else load_internvideo)()
    began=time.perf_counter();receipts=[]
    for vi,v in enumerate(dataset['videos']):
        cid=v['id'];dest=out/(cid+'.npz');recpath=dest.with_suffix('.json')
        if not a.smoke and dest.exists() and recpath.exists():
            rec=json.loads(recpath.read_text(encoding='utf-8'));assert sha(dest)==rec['sha256'];receipts.append(rec);continue
        media=DATA/v['media_path'];assert sha(media)==cid
        with np.load(DATA/v['feature_path']) as z: times=z['timestamps_s'].copy()
        log=out/(cid+'.decode.log');frames4=clip_frames(media) if a.encoder=='internvideo' else None
        iterator=iter(native_frames(media,log) if a.encoder=='gemma' else range(len(times)))
        embeds=[];graphs=[];structures=[];clipstart=time.perf_counter();parity=None
        with torch.inference_mode():
            j=0
            while True:
                batch=list(itertools.islice(iterator,a.batch))
                if not batch:break
                if a.encoder=='internvideo':
                    batch=np.stack([frames4[np.clip(np.arange(round(float(times[k])*4)-8,round(float(times[k])*4)+8),0,len(frames4)-1)] for k in batch])
                if j==0:
                    probe.enabled=False;baseline=encode(batch)
                    probe.enabled=True
                probe.begin();emb=encode(batch)
                graph,structure=probe.arrays()
                assert np.isfinite(emb).all() and np.isfinite(graph).all() and np.isfinite(structure).all()
                if j==0:
                    parity=float(np.max(np.abs(emb-baseline)));assert parity==0., parity
                embeds.extend(emb);graphs.extend(graph);structures.extend(structure)
                if a.smoke:
                    # Real-image batch/single comparison checks row alignment and
                    # records any BF16/FP16 batch-dependent numerical differences.
                    probe.begin();single=encode(batch[:1]);g1,s1=probe.arrays()
                    emb_cos=float(np.dot(emb[0],single[0])/(np.linalg.norm(emb[0])*np.linalg.norm(single[0])))
                    graph_error=float(np.max(np.abs(graph[0]-g1[0])))
                    assert emb_cos>.999 and graph_error<.02,(emb_cos,graph_error)
                    dump(H/f'{a.encoder}-smoke.json',dict(status='PASS',device=torch.cuda.get_device_name(0),capture_output_max_error=parity,
                        sampled_attention_validation=probe.validation,layout=probe.layout,embedding_dim=emb.shape[1],graph_dim=graph.shape[1],structure_dim=structure.shape[1],batch_size=len(batch),batch_single_cosine=emb_cos,batch_single_graph_max_error=graph_error,
                        elapsed_s=time.perf_counter()-began,gpu_peak_bytes=torch.cuda.max_memory_allocated()))
                    print(a.encoder,'SMOKE_PASS',round(time.perf_counter()-began,2),probe.layout,flush=True)
                    return
                j+=len(batch)
        assert len(embeds)==len(times)
        if a.encoder=='gemma':
            decoded=np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log.read_text(encoding='utf-8',errors='replace'))])
            np.testing.assert_array_equal(decoded,times)
        embedding=np.stack(embeds).astype(np.float32);embedding/=np.maximum(np.linalg.norm(embedding,axis=1,keepdims=True),1e-8)
        np.savez_compressed(dest,embedding=embedding,attention_graph=np.stack(graphs),attention_structure=np.stack(structures),timestamps=times)
        rec=dict(id=cid,sha256=sha(dest),media_sha256=cid,original=v['original_sha256'],samples=len(times),wall_s=time.perf_counter()-clipstart,
                 layout=probe.layout,encoder=a.encoder,batch_size=a.batch,capture_output_max_error=parity,source_sha256=sha(__file__),attention_source_sha256=sha(H/'attention.py'))
        if a.encoder=='gemma':
            historical=R/'experiments/boundary_detection/20261022_S15P31E109-134_ai50_best_embedding_signals/features'/(cid+'.npz')
            with np.load(historical) as z:old=z['frames'].copy()
            old/=np.maximum(np.linalg.norm(old,axis=1,keepdims=True),1e-8)
            rec['historical_embedding_cosine_min']=float((old*embedding).sum(1).min())
        dump(recpath,rec);receipts.append(rec)
        dump(out/'progress.json',dict(status='extracting',completed=len(receipts),total=len(dataset['videos']),samples=sum(r['samples'] for r in receipts),elapsed_s=time.perf_counter()-began,last=cid))
        print(a.encoder,f'{len(receipts)}/65',cid[:12],len(times),round(rec['wall_s'],2),flush=True)
    dump(out/'manifest.json',dict(status='READY',clips=len(receipts),samples=sum(r['samples'] for r in receipts),receipts=receipts,dataset_sha256=sha(DATA/'data/dataset.json'),elapsed_s=time.perf_counter()-began,
        sampled_attention_validation=probe.validation,device=torch.cuda.get_device_name(0),torch=torch.__version__,paid_calls=0))
    print(a.encoder,'EXTRACTION_COMPLETE',flush=True)

if __name__=='__main__':main()
