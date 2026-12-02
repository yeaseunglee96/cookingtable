"""Existing FFmpeg CUDA decode and pretrained video encoder smoke; local only."""
import csv
from pathlib import Path
import re
import shutil
import subprocess
import time
import traceback
import numpy as np
import torch
import torchvision
from torchvision.models.video import r3d_18,R3D_18_Weights
import run as core

FF=Path('C:/Users/SSAFY/miniforge3/envs/generative_ai/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
FILTER="select='isnan(prev_selected_t)+gte(t-prev_selected_t,0.065)',hwdownload,format=nv12,scale=171:128:flags=bilinear,format=rgb24,showinfo"

def decode(media,out,id,limit_s=None):
    cmd=[str(FF),'-hide_banner','-nostdin','-threads','2','-hwaccel','cuda','-hwaccel_output_format','cuda','-i',str(media)]
    if limit_s is not None:cmd+=['-t',str(limit_s)]
    cmd+=['-an','-vf',FILTER,'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    start=time.perf_counter();p=subprocess.run(cmd,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW);elapsed=time.perf_counter()-start
    log=p.stderr.decode('utf-8',errors='replace');(out/(id+'.decode_stderr.log')).write_text(log,encoding='utf-8')
    core.dump(out/(id+'.decode_receipt.json'),{'command':cmd,'exit_code':p.returncode,'decode_s':elapsed,'output_bytes':len(p.stdout),'hardware_evidence':'explicit CUDA output surfaces plus hwdownload; no silent software fallback'})
    assert p.returncode==0,log[-1500:]
    frames=np.frombuffer(p.stdout,np.uint8).reshape(-1,128,171,3)
    times=np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log)],np.float64)
    # FFmpeg may log one extra filtered frame before -t stops output.
    assert len(times)>=len(frames)>0
    times=times[:len(frames)];assert (np.diff(times)>0).all()
    return frames,times,elapsed

def load_model(out):
    weights=R3D_18_Weights.KINETICS400_V1
    destination=core.H/'runtime/r3d_18-b3b3357e.pth';destination.parent.mkdir(exist_ok=True)
    cached=destination.exists();start=time.perf_counter()
    if not cached:torch.hub.download_url_to_file(weights.url,str(destination),hash_prefix='b3b3357e',progress=False)
    digest=core.sha(destination);assert digest.startswith('b3b3357e')
    model=r3d_18(weights=None);model.load_state_dict(torch.load(destination,map_location='cpu',weights_only=True));model.fc=torch.nn.Identity()
    model=model.cuda().eval().requires_grad_(False)
    core.dump(out/'weights_receipt.json',{'url':weights.url,'actual_model':'torchvision.models.video.r3d_18','weights_enum':'R3D_18_Weights.KINETICS400_V1',
        'sha256':digest,'bytes':destination.stat().st_size,'downloaded_this_run':not cached,'local_cache_path':str(destination),'download_load_s':time.perf_counter()-start,
        'library_license':'torchvision BSD3-Clause; pretrained weights source is official download URL; Kinetics training-data terms distinct, not reclassified as a blanket library license',
        'license_source':'https://github.com/pytorch/vision/blob/v0.22.1/LICENSE','weights_documentation':'https://docs.pytorch.org/vision/0.22/models/generated/torchvision.models.video.r3d_18.html',
        'redistribution':'runtime cache ignored by Git; no redistribution/deployment in this run','model_provider_api_calls':0})
    return model,weights.transforms()

def main(out):
    core.dump(out/'protocol.json',{'at':core.now(),'schema_version':'1.0','method_metadata_version':'1.0','jira':'S15P31E109-193','phase':'video_encoder_smoke','source_sha256':core.sha(__file__),
        'parent_run_id':'persistence_gate_v1','parent_artifact_hash':core.sha(core.H/'runs/persistence_gate_v1/results.json'),'selection_reason':'test spatial-temporal pretrained representation after proxy gate hypothesis failed',
        'budget':'one hydrated original first3s decode; official pretrained127MiB download once if absent; batch1 smoke then optional batch2 if peak<3GiB',
        'precision':'FP32/no TF32','decode':FILTER,'decode_requested_fps':'approximately15 by actual PTS select>=0.065s; source30/29.97fps; preserve actual selected PTS',
        'transform':'FFmpeg bilinear resize171x128 then official112crop/normalization; not bit-exact original-full-resolution Torchvision resize claim',
        'no_fitting':True,'final_test':False,'paid_calls':0})
    (out/'source').mkdir();shutil.copyfile(__file__,out/'source'/'video_smoke.py')
    with (core.R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    row=rows[0];assert core.sha(core.R/row['path'])==row['oid'].removeprefix('sha256:')
    frames,times,seconds=decode(core.R/row['path'],out,row['video_id'],3)
    np.save(out/'actual_pts.npy',times)
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    model,transform=load_model(out)
    x=torch.from_numpy(frames[:16].copy()).permute(0,3,1,2);x=transform(x)[None].cuda()
    rec=[]
    for batch in (1,2):
        if batch==2 and rec[0]['peak_allocated_bytes']>=3*1024**3:break
        torch.cuda.reset_peak_memory_stats();torch.cuda.synchronize();start=time.perf_counter()
        with torch.inference_mode():y=model(x.repeat(batch,1,1,1,1))
        torch.cuda.synchronize();elapsed=time.perf_counter()-start
        assert y.shape==(batch,512) and torch.isfinite(y).all()
        rec.append({'batch':batch,'shape':list(y.shape),'forward_s':elapsed,'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_reserved_bytes':torch.cuda.max_memory_reserved()})
    core.dump(out/'smoke.json',{'device':torch.cuda.get_device_name(0),'torch':torch.__version__,'torchvision':torchvision.__version__,'cuda':torch.version.cuda,
        'decode_frames':len(frames),'selected_pts_first_last':times[[0,-1]].tolist(),'median_frame_step_s':float(np.median(np.diff(times))),
        'input_clip_pts_first_last_s':times[[0,15]].tolist(),'decode_s':seconds,'records':rec,'chosen_batch':rec[-1]['batch'],'predictions_evaluated':False})
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','phase':'smoke_only','benchmark_complete':False,'research_complete':False,'promotion_allowed':False})
    print('VIDEO_SMOKE_PASS',rec)

if __name__=='__main__':
    out=core.H/'runs/video_encoder_smoke_v1';out.mkdir(parents=True,exist_ok=False)
    try:main(out)
    except Exception:
        core.dump(out/'failure.json',{'at':core.now(),'status':'FAILED','traceback':traceback.format_exc()});raise
