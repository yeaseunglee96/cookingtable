"""Local RMS/spectral-band/flux features; no speech or other learned model."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import time
import imageio_ffmpeg
import numpy as np
from search import HERE,ROOT,SNAPSHOT,sha,dump


def extract(media,out):
    start=time.perf_counter();video=ROOT/media['video'];assert sha(video)==media['video_sha256'];rate=16000;fps=4;hop=rate//fps
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','1','-i',str(video),'-map','0:a:0','-vn','-af','aresample=16000:async=1:first_pts=0','-ac','1','-ar',str(rate),'-f','f32le','pipe:1']
    result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    present=result.returncode==0
    if not present:
        error=result.stderr.decode(errors='replace')
        if not ('matches no streams' in error or 'does not contain any stream' in error):raise RuntimeError('Audio decode failed: '+media['id'])
    samples=np.frombuffer(result.stdout,np.float32) if present else np.zeros(0,np.float32);assert np.isfinite(samples).all()
    coverage=len(samples)/rate/media['duration_s'];available=present and coverage>=.99
    n=int(np.ceil(media['duration_s']*fps));padded=np.pad(samples,(hop//2,max(0,n*hop-hop//2-len(samples))))[:n*hop];frames=padded.reshape(n,hop)
    rms=np.log1p(np.sqrt(np.mean(frames**2,axis=1))*1000)
    power=np.abs(np.fft.rfft(frames*np.hanning(hop),axis=1))**2/hop**2;frequencies=np.fft.rfftfreq(hop,1/rate);edges=np.geomspace(50,rate/2,17)
    bands=np.stack([power[:,(frequencies>=a)&(frequencies<(b if j<15 else b+1))].sum(axis=1) for j,(a,b) in enumerate(zip(edges[:-1],edges[1:]))],axis=1)
    distribution=bands/np.maximum(bands.sum(axis=1,keepdims=True),1e-12);flux=np.r_[0,np.maximum(0,distribution[1:]-distribution[:-1]).sum(axis=1)]
    path=out/'features'/(media['id']+'.npz');path.parent.mkdir(exist_ok=True)
    np.savez_compressed(path,times=np.arange(n)/fps,bands=np.log1p(bands*1000).astype(np.float32),rms=rms.astype(np.float32),flux=flux.astype(np.float32),available=np.array(available))
    return dict(video_id=media['id'],video_sha256=media['video_sha256'],source=path.relative_to(ROOT).as_posix(),sha256=sha(path),fps=fps,samples=n,audio_present=present,audio_duration_s=len(samples)/rate,coverage_ratio=coverage,available=available,seconds=time.perf_counter()-start)


def main():
    out=HERE/'feature_sets/20261020_audio_4fps_v1';out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];media=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in items]
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  inputs=media,sample_rate=16000,fps=4,window_s=.25,window_center='i/4 seconds, zero padded at media edges',spectral_bands=16,band_edges_hz=np.geomspace(50,8000,17).tolist(),
                  timestamp_filter='aresample=16000:async=1:first_pts=0',model_calls=0,paid_calls=0,
                  missing_policy='All videos stay in evaluation. Missing or <99% audio coverage: audio-only scores zero and fusion explicitly uses visual-only scores. No transcript or learned audio encoder.',
                  note='FFT/RMS/positive normalized spectral-band flux only; no speech recognition and no audio semantics claimed.')
    dump(out/'protocol.json',protocol);receipts={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(extract,m,out) for m in media]
        for future in as_completed(futures):
            r=future.result();receipts[r['video_id']]=r;dump(out/'receipts.json',receipts);print(json.dumps(dict(event='audio_features',completed=len(receipts),total=32,video_id=r['video_id'],available=r['available'])),flush=True)
    assert sha(Path(__file__))==protocol['execution_source_sha256'];dump(out/'validation.json',dict(status='passed',videos=len(receipts),available=sum(r['available'] for r in receipts.values()),original_video_hashes_checked=True,source_unchanged=True,elapsed_seconds=time.perf_counter()-start,model_calls=0,paid_calls=0))


if __name__=='__main__':main()
