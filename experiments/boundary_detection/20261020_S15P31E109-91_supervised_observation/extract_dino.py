"""Reuse verified DINO32 caches and extend only the eight additional videos."""
import json
import argparse
from pathlib import Path
import subprocess
import time
from PIL import Image
import cv2
import imageio_ffmpeg
import numpy as np
import torch
from transformers import AutoImageProcessor,AutoModel
from run import ROOT,HERE,sha,dump


def main(args):
    out=HERE/'runs'/args.run
    if out.exists():raise RuntimeError('Output exists')
    out.mkdir(parents=True)
    cohort_path=HERE/args.cohort
    cohort=json.loads(cohort_path.read_text(encoding='utf-8'))
    previous=ROOT/'experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/runs/20261020_paper5_diff5_v1'
    old_protocol=json.loads((previous/'protocol.json').read_text(encoding='utf-8'))
    reused_receipts_path=HERE/args.reuse_receipts if args.reuse_receipts else previous/'feature_receipts.json'
    receipts=json.loads(reused_receipts_path.read_text(encoding='utf-8'))
    old_inputs={v['id']:v for v in old_protocol['inputs']}
    current={v['id']:v for v in cohort['videos']}
    for vid,rec in receipts.items():
        assert (old_inputs[vid]['video_sha256'] if vid in old_inputs else rec['video_sha256'])==current[vid]['oid']
        assert sha(ROOT/rec['path'])==rec['sha256']
    dump(out/'receipts.json',receipts)
    pending=sorted([v for v in cohort['videos'] if v['id'] not in receipts],key=lambda v:not (ROOT/v['cache_path']).exists())
    torch.set_num_threads(4)
    model_dir=Path.home()/'.cache/huggingface/hub/models--facebook--dinov2-base/snapshots/f9e44c814b77203eaa57a6bdbbd535f21ede1415'
    processor=AutoImageProcessor.from_pretrained(str(model_dir),local_files_only=True)
    model=AutoModel.from_pretrained(str(model_dir),local_files_only=True).cuda().eval()
    protocol=dict(jira='S15P31E109-91',status='running',code_sha256=sha(__file__),cohort_sha256=sha(cohort_path),
                  reused_receipts_sha256=sha(reused_receipts_path),reused_receipts_path=reused_receipts_path.relative_to(ROOT).as_posix(),reused_protocol_sha256=sha(previous/'protocol.json'),
                  model='facebook/dinov2-base',revision=model_dir.name,pooling='normalized mean of patch tokens excluding CLS',
                  preprocessing=processor.to_dict(),weights={p.name:sha(p) for p in model_dir.iterdir() if p.suffix in ['.json','.bin','.safetensors']},
                  reused_videos=len(receipts),new_video_ids=[v['id'] for v in pending],fps=2,batch=4,precision='float32',
                  encoder_parameters=sum(p.numel() for p in model.parameters()),device=torch.cuda.get_device_name(),
                  torch=torch.__version__,labels_used=False,paid_calls=0,note='New GPU extraction vs earlier CPU caches: same pinned weights/pooling and official processor. Hardware/library differences remain recorded; not bit-identical recomputation of old caches.')
    dump(out/'protocol.json',protocol)
    for v in pending:
        path=ROOT/v['cache_path'];waiting=0
        while not path.exists():
            fetch=HERE/'runs/20261020_selected_lfs_fetch_v1/receipt.json'
            if fetch.exists() and json.loads(fetch.read_text(encoding='utf-8')).get('status')=='failed':raise RuntimeError('Media fetch failed')
            if waiting>=3600:raise RuntimeError('Media acquisition timed out')
            if waiting%60==0:print(json.dumps(dict(waiting_for=v['id'],wait_seconds=waiting)),flush=True)
            time.sleep(5);waiting+=5
        assert sha(path)==v['oid']
        cap=cv2.VideoCapture(str(path));height=round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)/cap.get(cv2.CAP_PROP_FRAME_WIDTH)*320/2)*2;cap.release()
        cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','2','-i',str(path),'-vf',f'fps=2:start_time=0,scale=320:{height}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-']
        chunks=[];batch=[];started=time.perf_counter()
        def flush():
            if not batch:return
            with torch.inference_mode():
                inputs={k:x.cuda() for k,x in processor(images=batch,return_tensors='pt').items()}
                encoded=model(**inputs).last_hidden_state[:,1:,:].mean(1).float()
                chunks.append(torch.nn.functional.normalize(encoded,dim=-1).cpu().numpy())
            batch.clear()
        with (out/(v['id']+'.decode.log')).open('wb') as errors:
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=errors)
            while True:
                raw=proc.stdout.read(320*height*3)
                if not raw:break
                assert len(raw)==320*height*3
                batch.append(Image.fromarray(np.frombuffer(raw,np.uint8).reshape(height,320,3)))
                if len(batch)==4:flush()
            flush();assert proc.wait()==0
        x=np.concatenate(chunks);assert abs(len(x)/2-v['duration_s'])<.6
        target=out/'features'/(v['id']+'.npz');target.parent.mkdir(exist_ok=True)
        np.savez_compressed(target,dino_mean=x,times=np.arange(len(x))/2)
        receipts[v['id']]=dict(path=target.relative_to(ROOT).as_posix(),sha256=sha(target),reused=False,samples=len(x),video_sha256=v['oid'],seconds=time.perf_counter()-started)
        dump(out/'receipts.json',receipts)
        print(json.dumps(dict(video=v['id'],completed=len(receipts),seconds=receipts[v['id']]['seconds'])),flush=True)
    assert sha(__file__)==protocol['code_sha256']
    protocol.update(status='completed',videos=len(receipts));dump(out/'protocol.json',protocol)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',default='20261020_dino40_extension_v1')
    p.add_argument('--cohort',default='runs/20261020_cohort_audit_v1/cohort.json');p.add_argument('--reuse-receipts')
    main(p.parse_args())
