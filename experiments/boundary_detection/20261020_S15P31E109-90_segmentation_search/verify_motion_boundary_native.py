"""Separate original-video sample decode,exact classical-flow replay and cache audit."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import cv2
import imageio_ffmpeg
import numpy as np
from search import HERE,ROOT,sha,dump
from motion_boundary_features import describe,feature_views
from independent_motion_boundary_features import independent_describe

NAME='20261021_classical_motion_boundaries_v1'


def array_hash(x):return hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()


def verify_one(media,record,logs):
    start=time.perf_counter();video=ROOT/media['video'];assert sha(video)==media['video_sha256']==record['video_sha256']
    cache=ROOT/record['source'];sample=ROOT/record['sample_source'];assert sha(cache)==record['sha256'] and sha(sample)==record['sample_sha256']
    w,h=record['frame_size'];n=record['samples'];assert w==256 and h>=8 and h%4==0 and n>=3
    with np.load(cache) as a:
        assert set(a.files)=={'times','motion'};times=a['times'];motion=a['motion']
    assert times.dtype==np.float64 and motion.dtype==np.float32 and motion.shape==(n,16,25)
    np.testing.assert_array_equal(times,np.arange(n,dtype=float)/4)
    assert np.isfinite(motion).all() and np.all(motion>=0) and np.all(motion[:,:,8]<=1)
    np.testing.assert_array_equal(motion[0],np.zeros((16,25),np.float32))
    views=feature_views(motion)
    np.testing.assert_array_equal(views['positioned_hof'],motion[:,:,:9].reshape(n,144))
    np.testing.assert_array_equal(views['positioned_mbh'],motion[:,:,9:].reshape(n,256))
    np.testing.assert_array_equal(views['positioned_joint'],motion.reshape(n,400))
    expected=sorted({1,n//2,n-1})
    with np.load(sample) as a:
        assert set(a.files)=={'frame_indices','previous_gray','current_gray','flow'}
        indices=a['frame_indices'];previous=a['previous_gray'];current=a['current_gray'];flow=a['flow']
    np.testing.assert_array_equal(indices,expected);assert record['replay_frame_indices']==expected and len(expected)==3
    assert previous.dtype==current.dtype==np.uint8 and previous.shape==current.shape==(3,h,w)
    assert flow.dtype==np.float32 and flow.shape==(3,h,w,2) and np.isfinite(flow).all()
    selected=sorted({j for i in expected for j in [i-1,i]})
    expression='+'.join('eq(n,'+str(i)+')' for i in selected)
    filters=f"fps=4:start_time=0,scale={w}:{h}:flags=area,select='{expression}'"
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','1','-filter_threads','1','-i',str(video),'-vf',filters,'-vsync','0','-f','rawvideo','-pix_fmt','gray','-']
    error_path=logs/(media['id']+'.err.txt')
    with error_path.open('xb') as error:
        result=subprocess.run(command,stdout=subprocess.PIPE,stderr=error,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    assert result.returncode==0,('independent_sample_decode_failed',media['id'],result.returncode)
    assert len(result.stdout)==len(selected)*h*w
    decoded=np.frombuffer(result.stdout,np.uint8).reshape(len(selected),h,w);gray={i:decoded[j] for j,i in enumerate(selected)}
    rows=[];maximum=0.
    for j,i in enumerate(expected):
        np.testing.assert_array_equal(gray[i-1],previous[j]);np.testing.assert_array_equal(gray[i],current[j])
        replay=cv2.calcOpticalFlowFarneback(gray[i-1],gray[i],None,.5,3,15,3,5,1.2,0)
        np.testing.assert_array_equal(replay,flow[j])
        actual=describe(replay);independent=independent_describe(replay)
        np.testing.assert_allclose(actual,independent,atol=1e-9,rtol=0)
        np.testing.assert_array_equal(actual.astype(np.float32),motion[i])
        error=float(np.max(abs(independent-motion[i].astype(float))));assert error<=1e-4;maximum=max(maximum,error)
        rows.append(dict(video_id=media['id'],frame_index=i,nominal_time_s=i/4,previous_frame_index=i-1,
            previous_gray_sha256=array_hash(gray[i-1]),current_gray_sha256=array_hash(gray[i]),flow_sha256=array_hash(replay),
            original_gray_arrays_exact=True,flow_array_exact=True,serialized_descriptor_exact=True,
            maximum_independent_float64_error=float(np.max(abs(actual-independent))),maximum_serialization_error=error))
    assert sha(video)==media['video_sha256'] and sha(cache)==record['sha256'] and sha(sample)==record['sample_sha256']
    summary=dict(video_id=media['id'],samples=n,frame_size=[w,h],native_values_checked=n*400,source_sha256=record['sha256'],sample_sha256=record['sample_sha256'],
        native_timestamps_exact=True,first_frame_zero=True,view_layouts_exact=True,active_fraction_range=[float(motion[:,:,8].min()),float(motion[:,:,8].max())],
        maximum_hof_value=float(motion[:,:,:8].max()),maximum_mbh_value=float(motion[:,:,9:].max()),
        replay_frames=3,maximum_sampled_serialization_error=maximum,decoder_command=command,decoder_stderr=error_path.relative_to(HERE).as_posix(),decoder_stderr_sha256=sha(error_path),seconds=time.perf_counter()-start)
    return summary,rows


def main():
    start=time.perf_counter();folder=HERE/'feature_sets'/NAME;target=folder/'independent_validation.json';assert not target.exists()
    logs=folder/'replay_logs';logs.mkdir(exist_ok=False);cv2.setNumThreads(1)
    protocol=json.loads((folder/'protocol.json').read_text());validation=json.loads((folder/'validation.json').read_text());records=json.loads((folder/'receipts.json').read_text())
    assert validation['status']=='passed_native_preparation_independent_sample_replay_pending'
    assert all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    assert protocol['label_inputs']==protocol['new_encoder_forwards']==protocol['new_trainable_heads']==protocol['paid_calls']==0 and not protocol['detector_metrics_computed']
    parent=protocol['media_manifest_source'];assert sha(HERE/parent['source'])==parent['sha256']
    assert sha((HERE/parent['source']).parent/'publication_validation.json')==parent['publication_sha256']
    old=HERE/'feature_sets/20261020_flow_4fps_v1'
    for name in ['protocol','receipts','validation']:assert sha(old/(name+'.json'))==protocol['historical_count_source'][name+'_sha256']
    old_records=json.loads((old/'receipts.json').read_text());media={i['id']:i for i in protocol['inputs']}
    assert len(media)==32 and set(media)==set(records)==set(old_records)
    native=[];samples=[]
    for vid,item in sorted(media.items()):
        assert set(item)=={'id','video','video_sha256','duration_s'} and records[vid]['samples']==old_records[vid]['samples']
        record=records[vid];assert record['descriptor_coordinates_checked']==record['samples']*400
        assert record['maximum_float64_independent_error']<=1e-9 and record['maximum_float32_serialization_error']<=1e-4
        assert sha(HERE/record['decoder_stderr'])==record['decoder_stderr_sha256']
        row,checks=verify_one(item,record,logs);native.append(row);samples+=checks
        print(json.dumps(dict(event='motion_original_replay_checked',completed=len(native),videos=32,video_id=vid,replay_frames=3)),flush=True)
    assert len(samples)==96 and sum(r['samples'] for r in native)==protocol['expected_native_frames']==35524
    assert sum(r['native_values_checked'] for r in native)==validation['descriptor_coordinates_independently_checked']==14209600
    assert all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    assert all(sha(ROOT/i['video'])==i['video_sha256'] for i in media.values())
    dump(folder/'native_cache_checks.json',native);dump(folder/'sample_replay_checks.json',samples)
    names=['verify_motion_boundary_native.py','motion_boundary_features.py','independent_motion_boundary_features.py','MOTION_BOUNDARY_FEATURE_PROTOCOL.md']
    proof=dict(status='passed_preparation_only',created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},input_hashes={n:sha(folder/n) for n in ['protocol.json','receipts.json','validation.json']},
        videos=32,native_frames=35524,all_native_values_finite_nonnegative_checked=14209600,all_native_values_independently_compared_during_extraction=14209600,
        sampled_original_gray_pairs_exact=96,sampled_flow_arrays_exact=96,sampled_descriptors_recomputed=96,sampled_descriptor_coordinates_recomputed=38400,
        maximum_sampled_float64_error=max(r['maximum_independent_float64_error'] for r in samples),maximum_sampled_serialization_error=max(r['maximum_serialization_error'] for r in samples),
        outputs={n:sha(folder/n) for n in ['native_cache_checks.json','sample_replay_checks.json']},ffmpeg_binary_sha256=sha(Path(imageio_ffmpeg.get_ffmpeg_exe())),
        seconds=time.perf_counter()-start,detector_metrics_computed=False,paid_calls=0,
        scope='All native descriptor values/layouts/timestamps audited;full400-coordinate independent integration executed during extraction. Separate original-video decoding,exact gray/flow/float32 descriptor replay at3fixed label-blind indices per video. Neither nominal targets nor deterministic optical flow prove exactPTS,measured object dynamics or semantic detector accuracy.')
    dump(target,proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['source_hashes','input_hashes','outputs','scope']}),flush=True)


if __name__=='__main__':main()
