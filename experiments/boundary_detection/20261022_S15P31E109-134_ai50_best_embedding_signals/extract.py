"""Full-native-frame Gemma extraction at EXACT historical AI50 observed PTS."""
import argparse,json,pathlib,re,subprocess,time
import cv2,imageio_ffmpeg,numpy as np,torch
from PIL import Image
from sentence_transformers import SentenceTransformer
import temporal as c
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2]
FILTER="setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',showinfo"


def main():
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int);p.add_argument('--smoke',action='store_true');a=p.parse_args()
 cfg=c.read(H/'config.yaml');old=R/cfg['dataset_root'];dataset=c.read(old/'data/dataset.json')
 out=H/'features';out.mkdir(exist_ok=True);torch.set_num_threads(4)
 torch.set_float32_matmul_precision('high');torch.backends.cuda.matmul.allow_tf32=True;torch.backends.cudnn.allow_tf32=True
 dtype=getattr(torch,cfg['encoder_dtype'])
 model=SentenceTransformer(str(H/'runtime/model'),device='cuda',local_files_only=True,
        model_kwargs={'torch_dtype':dtype,'attn_implementation':'sdpa'},config_kwargs={'audio_config':None})
 model[0].processor.image_processor.max_soft_tokens=280
 assert next(model.parameters()).dtype==dtype
 model.eval();receipts=[];began=time.perf_counter()
 encoder_meta=dict(id=cfg['encoder'],revision=cfg['encoder_revision'],dtype=cfg['encoder_dtype'],storage_dtype='float32',math='Official-recommended BF16; strict-FP32 parity checked on16 actual frames before full extraction; TF32 allowed for any FP32 operations',tokens=280,batch_size=cfg['extract_batch'],
    processor=str(type(model[0].processor)),max_soft_tokens=model[0].processor.image_processor.max_soft_tokens,
    transformers=__import__('transformers').__version__,sentence_transformers=__import__('sentence_transformers').__version__,
    input='full native-resolution RGB, already cropped media; no second ROI/crop/letterbox',filter=FILTER,
    weights_sha256=c.sha(H/'runtime/model/model.safetensors'),code_sha256=c.sha(__file__),
    note='Original Robotable wrapper absent; official ST implementation, not old-cache bitwise equivalence claim')
 if (out/'extractor.json').exists():assert c.read(out/'extractor.json')==encoder_meta
 else:c.dump(out/'extractor.json',encoder_meta)
 for v in dataset['videos'][:a.limit]:
  cid=v['id'];dest=out/(cid+'.npz');receipt=out/(cid+'.json')
  if dest.exists():
   rec=c.read(receipt);assert c.sha(dest)==rec['sha256'];receipts.append(rec);continue
  media=old/v['media_path'];assert c.sha(media)==cid
  with np.load(old/v['feature_path']) as z:expected=z['timestamps_s'].copy()
  cap=cv2.VideoCapture(str(media));w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT));cap.release()
  size=w*h*3;log=out/(cid+('.smoke.decode.log' if a.smoke else '.decode.log'))
  cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-nostdin','-threads','2','-i',str(media),'-an','-vf',FILTER,'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
  start=time.perf_counter();encoded=[];batch=[];frames=0;forward_seconds=0
  with log.open('wb') as logs:
   proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=logs)
   try:
    while True:
     data=proc.stdout.read(size)
     if not data:break
     assert len(data)==size,'partial native frame'
     batch.append(Image.fromarray(np.frombuffer(data,np.uint8).reshape(h,w,3)));frames+=1
     if len(batch)==cfg['extract_batch']:
      s=time.perf_counter()
      emb=model.encode([{'image':img} for img in batch],batch_size=len(batch),normalize_embeddings=True,show_progress_bar=False,convert_to_numpy=True)
      forward_seconds+=time.perf_counter()-s;encoded.append(emb);batch=[]
      if a.smoke:break
    if batch and not a.smoke:
     s=time.perf_counter();encoded.append(model.encode([{'image':img} for img in batch],batch_size=len(batch),normalize_embeddings=True,show_progress_bar=False,convert_to_numpy=True));forward_seconds+=time.perf_counter()-s
    if a.smoke:proc.kill()
    ret=proc.wait()
    if not a.smoke:assert ret==0
   except BaseException:
    proc.kill();proc.wait();raise
  x=np.concatenate(encoded).astype(np.float32);assert x.shape[1]==768 and np.isfinite(x).all()
  if a.smoke:
   replay=model.encode([{'image':Image.fromarray(np.zeros((h,w,3),np.uint8))}],batch_size=1,normalize_embeddings=True,show_progress_bar=False)
   np.savez_compressed(H/'smoke_features.npz',frames=x)
   c.dump(H/'smoke.json',dict(status='PASS',frames=len(x),seconds=time.perf_counter()-start,forward_seconds=forward_seconds,dim=768,
      finite=True,gpu_peak_allocated=torch.cuda.max_memory_allocated(),encoder=encoder_meta));print(c.read(H/'smoke.json'),flush=True);return
  times=np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log.read_text(encoding='utf-8',errors='replace'))],np.float64)
  np.testing.assert_array_equal(times,expected);assert len(x)==len(times)
  np.savez_compressed(dest,frames=x,timestamps=times,revision=cfg['encoder_revision'],dtype=cfg['encoder_dtype'],storage_dtype='float32',input='full_native',vision_token_cap=280)
  rec=dict(id=cid,samples=len(x),sha256=c.sha(dest),media_sha256=cid,old_feature_sha256=c.sha(old/v['feature_path']),
     wall_seconds=time.perf_counter()-start,encoder_seconds=forward_seconds,exact_original_pts=True,source_original=v['original_sha256'])
  c.dump(receipt,rec);receipts.append(rec)
  c.dump(out/'progress.json',dict(completed=len(receipts),total=len(dataset['videos']),elapsed_s=time.perf_counter()-began,last=cid))
  print(f"{len(receipts)}/65 {cid[:12]} frames={len(x)} wall={rec['wall_seconds']:.1f}s encoder={forward_seconds:.1f}s",flush=True)
 c.dump(out/'manifest.json',dict(status='READY' if len(receipts)==65 else 'partial',clips=len(receipts),samples=sum(r['samples'] for r in receipts),receipts=receipts,
    extractor_sha256=c.sha(out/'extractor.json'),dataset_sha256=c.sha(old/'data/dataset.json'),elapsed_s=time.perf_counter()-began))


if __name__=='__main__':main()
