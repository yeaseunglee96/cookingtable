"""Label-free native4fps HOF/MBH extraction with all-frame independent math audit."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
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
WIDTH=256
FPS=4


def extract(media,expected,out):
    start=time.perf_counter();video=ROOT/media['video'];assert sha(video)==media['video_sha256']
    capture=cv2.VideoCapture(str(video));ow=capture.get(cv2.CAP_PROP_FRAME_WIDTH);oh=capture.get(cv2.CAP_PROP_FRAME_HEIGHT);capture.release();assert ow>0 and oh>0
    h=max(8,round(oh/ow*WIDTH/4)*4);w=WIDTH;count=expected['samples'];assert count>=3
    indices=sorted({1,count//2,count-1});samples={};features=[];previous=None;maximum_error=serialization_error=0.
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-threads','1','-filter_threads','1','-i',str(video),'-vf',f'fps=4:start_time=0,scale={w}:{h}:flags=area','-f','rawvideo','-pix_fmt','gray','-']
    error_path=out/'decoder_logs'/(media['id']+'.err.txt')
    with error_path.open('xb') as errors:
        process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=errors,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            while True:
                raw=process.stdout.read(h*w)
                if not raw:break
                assert len(raw)==h*w,'Partial decoder frame'
                gray=np.frombuffer(raw,np.uint8).reshape(h,w);i=len(features)
                flow=np.zeros((h,w,2),np.float32) if previous is None else cv2.calcOpticalFlowFarneback(previous,gray,None,.5,3,15,3,5,1.2,0)
                values=describe(flow);independent=independent_describe(flow)
                error=float(np.max(abs(values-independent)));maximum_error=max(maximum_error,error);assert error<=1e-9
                stored=values.astype(np.float32);error=float(np.max(abs(stored.astype(float)-independent)));serialization_error=max(serialization_error,error);assert error<=1e-4
                features.append(stored)
                if i in indices:samples[i]=(previous.copy(),gray.copy(),flow.copy())
                previous=gray
                if (i+1)%240==0:print(json.dumps(dict(event='motion_native_progress',video_id=media['id'],frames=i+1,expected=count)),flush=True)
            code=process.wait();assert code==0,('decoder_failed',code,error_path.as_posix())
        except BaseException:
            if process.poll() is None:process.kill();process.wait()
            raise
        finally:process.stdout.close()
    assert len(features)==count and set(samples)==set(indices) and abs(count/4-media['duration_s'])<.5
    values=np.asarray(features);assert values.shape==(count,16,25)
    views=feature_views(values);assert {k:v.shape[1] for k,v in views.items()}==dict(positioned_hof=144,positioned_mbh=256,positioned_joint=400)
    path=out/'features'/(media['id']+'.npz');np.savez_compressed(path,times=np.arange(count,dtype=float)/4,motion=values)
    sample_path=out/'samples'/(media['id']+'.npz');np.savez_compressed(sample_path,frame_indices=indices,
        previous_gray=np.stack([samples[i][0] for i in indices]),current_gray=np.stack([samples[i][1] for i in indices]),flow=np.stack([samples[i][2] for i in indices]))
    assert sha(video)==media['video_sha256']
    return dict(video_id=media['id'],video_sha256=media['video_sha256'],source=path.relative_to(ROOT).as_posix(),sha256=sha(path),
        samples=count,frame_size=[w,h],fps=4,descriptor_coordinates_checked=count*400,maximum_float64_independent_error=maximum_error,
        maximum_float32_serialization_error=serialization_error,sample_source=sample_path.relative_to(ROOT).as_posix(),sample_sha256=sha(sample_path),
        replay_frame_indices=indices,decoder_command=command,decoder_stderr=error_path.relative_to(HERE).as_posix(),decoder_stderr_sha256=sha(error_path),seconds=time.perf_counter()-start)


def main():
    start=time.perf_counter();out=HERE/'feature_sets'/NAME;out.mkdir(exist_ok=False)
    for n in ['features','samples','decoder_logs']:(out/n).mkdir()
    names=['extract_motion_boundaries.py','motion_boundary_features.py','independent_motion_boundary_features.py','MOTION_BOUNDARY_FEATURE_PROTOCOL.md']
    kernel_path=HERE/'pipeline_receipts/20261021_motion_boundary_kernel_v1.json';kernel=json.loads(kernel_path.read_text());assert kernel['status']=='passed_preparation_only' and kernel['exit_code']==0
    assert all(sha(HERE/n)==h for n,h in kernel['source_hashes'].items())
    for f in ['stdout','stderr']:assert sha(HERE/kernel[f])==kernel[f+'_sha256']
    parent=HERE/'feature_sets/20261020_dino_projected_set_states_v1';guard=json.loads((parent/'publication_validation.json').read_text());assert guard['status']=='passed'
    assert all(sha(parent/n)==h for n,h in guard['hashes'].items())
    media=json.loads((parent/'protocol.json').read_text())['inputs'];assert len(media)==32 and all(set(i)=={'id','video','video_sha256','duration_s'} for i in media)
    old=HERE/'feature_sets/20261020_flow_4fps_v1';old_protocol=json.loads((old/'protocol.json').read_text());old_records=json.loads((old/'receipts.json').read_text())
    assert json.loads((old/'validation.json').read_text())['status']=='passed'
    assert {i['id']:i for i in media}=={i['id']:i for i in old_protocol['inputs']} and set(old_records)=={i['id'] for i in media}
    sources={n:sha(HERE/n) for n in names}
    for n in names:
        relative=(HERE/n).relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit source before native extraction'
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes=sources,
        kernel_test_receipt_sha256=sha(kernel_path),inputs=media,width=256,fps=4,grid=[4,4],orientation_bins=8,
        dimensions=dict(positioned_hof=144,positioned_mbh=256,positioned_joint=400),opencv=cv2.__version__,numpy=np.__version__,ffmpeg=imageio_ffmpeg.get_ffmpeg_exe(),
        media_manifest_source=dict(source=(parent/'protocol.json').relative_to(HERE).as_posix(),sha256=sha(parent/'protocol.json'),publication_sha256=sha(parent/'publication_validation.json')),
        historical_count_source=dict(protocol_sha256=sha(old/'protocol.json'),receipts_sha256=sha(old/'receipts.json'),validation_sha256=sha(old/'validation.json')),
        expected_native_frames=sum(r['samples'] for r in old_records.values()),workers=2,opencv_threads_per_worker=1,label_inputs=0,new_encoder_forwards=0,new_trainable_heads=0,paid_calls=0,detector_metrics_computed=False,
        method='Classical Farneback,per-frame component-median subtraction,HOF+active fraction and Sobel MBHx/MBHy;all400coordinates independently integrated on every flow frame before float32serialization.',
        scope='Label-free preparation only. New width256is explicit versus historical160. Nominal index/4times are not exact decoderPTS;estimated flow is not measured hand/object dynamics.')
    dump(out/'protocol.json',protocol);cv2.setNumThreads(1);records={};futures=[]
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(extract,m,old_records[m['id']],out) for m in media]
            try:
                for future in as_completed(futures):
                    r=future.result();records[r['video_id']]=r;dump(out/'receipts.json',records)
                    print(json.dumps(dict(event='motion_native_video_complete',completed=len(records),total=32,video_id=r['video_id'],seconds=r['seconds'])),flush=True)
            except BaseException:
                for future in futures:future.cancel()
                raise
        assert len(records)==32 and sum(r['samples'] for r in records.values())==protocol['expected_native_frames']
        assert all(sha(HERE/n)==h for n,h in sources.items())
        assert all(sha(ROOT/i['video'])==i['video_sha256'] for i in media)
        dump(out/'validation.json',dict(status='passed_native_preparation_independent_sample_replay_pending',videos=32,native_frames=sum(r['samples'] for r in records.values()),
            descriptor_coordinates_independently_checked=sum(r['descriptor_coordinates_checked'] for r in records.values()),maximum_float64_independent_error=max(r['maximum_float64_independent_error'] for r in records.values()),
            maximum_float32_serialization_error=max(r['maximum_float32_serialization_error'] for r in records.values()),source_hashes=sources,input_media_unchanged=True,seconds=time.perf_counter()-start,detector_metrics_computed=False,paid_calls=0))
        print('native_preparation_complete_independent_sample_replay_pending',flush=True)
    except BaseException as error:
        dump(out/'execution_failure.json',dict(status='failed_preserve_partial',exception_type=type(error).__name__,message=str(error),completed_videos=len(records),detector_metrics_computed=False,paid_calls=0));raise


if __name__=='__main__':main()
