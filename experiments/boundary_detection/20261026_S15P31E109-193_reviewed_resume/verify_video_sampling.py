"""Reconstruct failed nearest-frame tie and verify distinct-block selection on saved PTS."""
import re
import numpy as np
import run as core
import video_compare as v
failed=core.H/'runs/video_compare_v1'
log=(failed/'sha256-03c4a9ca683f.decode_stderr.log').read_text('utf-8')
times=np.array([float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)',log)],np.float64)
targets=np.linspace(4.5,5.5,16);ix=np.searchsorted(times,targets);prev=np.maximum(0,ix-1)
old=np.where(abs(times[prev]-targets)<abs(times[ix]-targets),prev,ix)
assert len(set(old))<16
new=np.arange(int(np.argmin(abs(times-targets[0]))),int(np.argmin(abs(times-targets[0])))+16)
assert len(set(new))==16 and np.max(abs(times[new]-targets))<.04
core.dump(failed/'sampling_failure_addendum.json',{'recorded_at':core.now(),'recorded_after_execution':True,'source_sha256':core.sha(__file__),
    'observed_old_unique_indices':len(set(old)),'old_indices':old.tolist(),'new_indices':new.tolist(),'old_max_grid_error_s':float(np.max(abs(times[old]-targets))),
    'interpretation':'independent nearest rounding around half-frame ties alternates with rounded PTS/float precision and can duplicate indices; first failure is not a missing CUDA capability',
    'original_failure_sha256':core.sha(failed/'failure.json'),'change':'nearest start then16consecutive selected frames; new run/protocol/source, no quality metric generated before failure'})
# Check every eligible original candidate window on saved first-clip PTS.
meta={'segments':[{'start_s':0.,'end_s':216.}],'unknown_intervals_closed_s':[]}
r=core.read(core.H/'runs/paper_rescue_v1/results.json');cand=next(i['predictions_s'] for i in r['per_clip'] if i['id']=='sha256-03c4a9ca683f')
dummy=np.zeros((len(times),128,171,3),np.uint8);valid=0
for t in cand:
 for delta in (-3.,-1.5,1.5,3.):
    clip,pts,why=v.raw_clip(dummy,times,t+delta,meta)
    if clip is not None:
        assert pts.shape==(16,) and len(set(pts))==16 and np.all(np.diff(pts)>0);valid+=1
core.dump(core.H/'verification_video_sampling.json',{'status':'PASS','source_sha256':core.sha(__file__),'actual_pts_source_sha256':core.sha(failed/'sha256-03c4a9ca683f.decode_stderr.log'),
    'valid_candidate_side_windows_checked':valid,'scope':'index/time/support logic over saved actual selected PTS, no video quality or end-to-end extraction completion'})
print('VIDEO_SAMPLING_PASS',valid)
