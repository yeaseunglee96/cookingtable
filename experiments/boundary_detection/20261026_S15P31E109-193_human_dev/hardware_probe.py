"""Decode-only experiment after frozen evaluation; preserve RGB/PTS semantics."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import numpy as np

H=Path(__file__).resolve().parent;R=H.parents[2]
DATA=H.with_name('20261022_S15P31E109-128_modular_ai50')
sys.path.insert(0,str(DATA))
s=importlib.util.spec_from_file_location('hardware_exact_extractor',DATA/'extract_features.py')
ex=importlib.util.module_from_spec(s);s.loader.exec_module(ex)


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    assert (H/'runs/frozen_v3/completion.json').exists(),'Do not contend with the ongoing frozen GPU/CPU benchmark'
    out=H/'runs/decode_hw_v1';out.mkdir(exist_ok=False)
    shutil.copyfile(__file__,out/'source.py')
    with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest=list(csv.DictReader(f))
    selected=[next(x for x in manifest if x['video_id']==id) for id in ['sha256-03c4a9ca683f','sha256-07562391322b']]
    ffmpeg=ex.imageio_ffmpeg.get_ffmpeg_exe()
    protocol={'profiles':selected,'policies':['software','cuda_host','cuda_select_then_download'],
              'acceptance':'decoded RGB uint8 byte-identical and actual PTS array-identical to software on both profiles; no fallback',
              'scope':'decode/filter/raw-output only, no encoder/model/labels; one serial pass per policy/profile; OS/driver cache not flushed',
              'reference_filter':ex.FILTER,'extractor_sha256':sha(DATA/'extract_features.py'),'ffmpeg_sha256':sha(Path(ffmpeg)),
              'source_sha256':sha(Path(__file__)),'direct_api_calls':0,'runpod_calls':0,
              'gpu_driver':subprocess.check_output(['nvidia-smi','--query-gpu=name,driver_version,memory.total','--format=csv,noheader'],text=True,creationflags=subprocess.CREATE_NO_WINDOW).strip(),
              'ffmpeg_version':subprocess.check_output([ffmpeg,'-version'],text=True,creationflags=subprocess.CREATE_NO_WINDOW).splitlines()[:2],
              'official_sources':['https://www.ffmpeg.org/ffmpeg.html','https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/ffmpeg-with-nvidia-gpu/']}
    (out/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2),'utf-8')
    records=[]
    for row in selected:
        assert sha(R/row['path'])==row['oid'].removeprefix('sha256:'),'Pilot input OID changed'
        metadata=subprocess.run([ffmpeg,'-hide_banner','-i',str(R/row['path'])],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        (out/f"{row['video_id']}.input_metadata.log").write_bytes(metadata.stderr)
        reference=None;ref_times=None
        for policy in protocol['policies']:
            if (H/'STOP').exists():raise InterruptedError('User stop between decode policies')
            filter=ex.FILTER
            opts=[]
            if policy=='cuda_host':opts=['-hwaccel','cuda']
            if policy=='cuda_select_then_download':
                opts=['-hwaccel','cuda','-hwaccel_output_format','cuda']
                assert ',scale=' in filter
                filter=filter.replace(',scale=',',hwdownload,format=nv12,scale=',1)
            command=[ffmpeg,'-hide_banner','-nostdin','-threads','2',*opts,'-i',str(R/row['path']),
                     '-an','-vf',filter,'-vsync','0','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
            start=time.perf_counter();result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
            elapsed=time.perf_counter()-start
            log=result.stderr.decode('utf-8',errors='replace')
            (out/f"{row['video_id']}_{policy}.stderr.log").write_text(log,'utf-8')
            rec={'video_id':row['video_id'],'policy':policy,'command':command,'exit_code':result.returncode,
                 'decode_s':elapsed,'rtf':elapsed/float(row['duration_s']),'duration_s':float(row['duration_s'])}
            rec['hardware_path_evidence']=('explicit CUDA surfaces then hwdownload; CPU fallback would fail filter negotiation' if policy=='cuda_select_then_download' else ('CUDA requested; host-output selection not independently instrumented' if policy=='cuda_host' else 'software reference'))
            if result.returncode or len(result.stdout)%(224*224*3):
                rec['status']='FAILED';rec['reason']=log[-1500:]
            else:
                frames=np.frombuffer(result.stdout,np.uint8).reshape(-1,224,224,3)
                times=np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log)],dtype=np.float64)
                assert len(times)==len(frames)>0 and (np.diff(times)>0).all()
                if policy=='software':reference=frames.copy();ref_times=times.copy()
                equal_shape=frames.shape==reference.shape
                exact=equal_shape and np.array_equal(frames,reference)
                rec.update(status='COMPLETE',frames=len(frames),pts_exact=np.array_equal(times,ref_times),rgb_exact=exact,
                           rgb_sha256=hashlib.sha256(frames.tobytes()).hexdigest(),shape=list(frames.shape))
                if equal_shape and not exact:
                    difference=np.abs(frames.astype(np.int16)-reference.astype(np.int16))
                    rec.update(rgb_max_abs=int(difference.max()),changed_pixel_channels=int(np.count_nonzero(difference)))
                np.save(out/f"{row['video_id']}_{policy}_pts.npy",times)
            records.append(rec)
            (out/'records.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),'utf-8')
            print('DECODE_HW',row['video_id'],policy,{k:rec.get(k) for k in ['status','decode_s','pts_exact','rgb_exact']},flush=True)
    complete={'research_state':'active','round_status':'COMPLETE','records':records,
              'all_hardware_rgb_pts_exact':all(r.get('rgb_exact') and r.get('pts_exact') for r in records),
              'promotion_allowed':False,'new_model_inference':False}
    (out/'completion.json').write_text(json.dumps(complete,ensure_ascii=False,indent=2),'utf-8')


if __name__=='__main__':main()
