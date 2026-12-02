"""Decode original videos into unlabeled12-channel border occupancy cues."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import cv2
import imageio_ffmpeg
import numpy as np
import psutil
from search import HERE, ROOT, sha, dump
from border_occupancy import describe, CHANNELS


def frames(media, folder, cfg, role):
    video = ROOT/media['video']
    assert sha(video) == media['video_sha256']
    capture = cv2.VideoCapture(str(video))
    width0, height0 = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    capture.release()
    assert width0 > 0 and height0 > 0
    width = cfg['width'];height = max(4, round(height0/width0*width/4)*4)
    logs = folder/(role+'_decode_logs');logs.mkdir(exist_ok=True)
    errpath = logs/(media['id']+'.stderr.txt');assert not errpath.exists()
    args = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-threads', str(cfg['ffmpeg_decode_threads']),
            '-filter_threads', str(cfg['ffmpeg_filter_threads']), '-i', str(video),
            '-vf', f"fps={cfg['fps']}:start_time=0,scale={width}:{height}:flags=area",
            '-threads', str(cfg['ffmpeg_output_threads']), '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    with errpath.open('wb') as errors:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        process = psutil.Process(proc.pid)
        dump(logs/(media['id']+'.process.json'), dict(pid=proc.pid, create_time=process.create_time(),
            command=process.cmdline(), role=role, original_size=[width0, height0], decoded_size=[width, height]))
        try:
            size = width*height*3
            while True:
                raw = proc.stdout.read(size)
                if not raw:
                    break
                assert len(raw) == size, 'Partial decoded frame;preserve logs'
                yield np.frombuffer(raw, np.uint8).reshape(height, width, 3)
            assert proc.wait() == 0, 'Decoder failed;preserve its stderr'
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait()
    assert sha(video) == media['video_sha256']


def main(cache_id):
    assert Path(cache_id).name == cache_id and cache_id not in ['.', '..']
    folder = HERE/'feature_sets'/cache_id;folder.mkdir(exist_ok=False)
    start = time.perf_counter()
    cfgpath = HERE/'config_border_occupancy.json';cfg = json.loads(cfgpath.read_text(encoding='utf-8'))
    assert cfg['workers'] == cfg['opencv_threads'] == 1 and not cfg['new_model_forwards'] and not cfg['paid_calls_allowed']
    cv2.setNumThreads(1)
    source = HERE/'runs'/cfg['cohort_source_run']/'protocol.json'
    # Project cohort metadata to media properties;no GT fields enter describe().
    media = [{k: row[k] for k in ['id', 'video', 'video_sha256', 'duration_s']}
             for row in json.loads(source.read_text(encoding='utf-8'))['inputs']]
    assert len(media) == 32
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        execution_source_sha256=sha(Path(__file__)), dependencies={'border_occupancy.py': sha(HERE/'border_occupancy.py'), 'search.py': sha(HERE/'search.py')},
        config=cfg, config_sha256=sha(cfgpath), cohort_protocol_sha256=sha(source), inputs=media,
        channels=CHANNELS, opencv=cv2.__version__, numpy=np.__version__, psutil=psutil.__version__,
        ffmpeg_executable_sha256=sha(Path(imageio_ffmpeg.get_ffmpeg_exe())),
        scope='Unlabeled numerical mask geometry only;not verified hands/tools or detector output.4fps nominal samples,width192,zero-padded3x3 opening/closing,8-connected outer5pct(min2px) regions,min area.001.16s EMA absolute gray difference>20.',
        model_calls=0, new_model_forwards=0, paid_calls=0)
    dump(folder/'protocol.json', protocol)
    data = folder/'features';data.mkdir()
    receipts = {};total = 0
    try:
        for item in media:
            current = time.perf_counter();values = [];hashes = [];background = None;shape = None
            dump(folder/'progress.json', dict(status='decoding', current_video=item['id'], completed_videos=len(receipts), completed_frames=total))
            for index, frame in enumerate(frames(item, folder, cfg, 'producer')):
                vector, background = describe(frame, background, cfg['fps'], cfg['background_seconds'])
                values.append(vector);hashes.append(hashlib.sha256(frame.tobytes()).hexdigest());shape = frame.shape
                if (index+1) % (cfg['fps']*60) == 0:
                    print(json.dumps(dict(event='border_video_progress', video_id=item['id'], decoded_frames=index+1)), flush=True)
            assert values and abs(len(values)/cfg['fps']-item['duration_s']) < .5
            arrays = dict(times=np.arange(len(values), dtype=np.float64)/cfg['fps'],
                          occupancy=np.asarray(values, np.float32), frame_sha256=np.asarray(hashes, dtype='<U64'))
            path = data/(item['id']+'.npz');partial = data/(item['id']+'.partial.npz')
            assert not path.exists() and not partial.exists()
            with partial.open('wb') as stream: np.savez_compressed(stream, **arrays)
            os.replace(partial, path)
            receipts[item['id']] = dict(source=path.relative_to(ROOT).as_posix(), sha256=sha(path),
                original_video_sha256=item['video_sha256'], samples=len(values), frame_size=[shape[1], shape[0]],
                arrays_sha256={k: hashlib.sha256(v.tobytes()).hexdigest() for k, v in arrays.items()},
                seconds=time.perf_counter()-current, new_model_forwards=0, paid_calls=0)
            total += len(values);dump(folder/'receipts.json', receipts)
            print(json.dumps(dict(event='border_video_complete', video_id=item['id'], completed_videos=len(receipts), total_decoded_frames=total)), flush=True)
        assert sha(Path(__file__)) == protocol['execution_source_sha256'] and sha(cfgpath) == protocol['config_sha256']
        assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items()) and sha(source) == protocol['cohort_protocol_sha256']
        dump(folder/'validation.json', dict(status='passed', videos=32, new_decoded_frames=total, channels=12,
            receipts_sha256=sha(folder/'receipts.json'), elapsed_seconds=time.perf_counter()-start,
            inputs_and_source_unchanged=True, independent_audit_complete=False, detector_benchmark_complete=False,
            new_model_forwards=0, paid_calls=0))
        dump(folder/'progress.json', dict(status='producer_complete_independent_audit_pending', completed_videos=32, completed_frames=total))
    except Exception as error:
        dump(folder/'failure.json', dict(status='failed_preserve_partial_cache', exception_type=type(error).__name__,
             message=str(error), completed_videos=len(receipts), completed_frames=total, new_model_forwards=0, paid_calls=0))
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser();parser.add_argument('--cache-id', default='20261020_border_occupancy_4fps_v1')
    main(parser.parse_args().cache_id)
