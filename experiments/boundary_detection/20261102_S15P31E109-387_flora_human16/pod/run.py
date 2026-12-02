"""Native Flora Human segmentation only; no captions, rewards or training."""
import argparse
import csv
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import time
import traceback
import signal

CODE_REVISION = 'b3f079b160a23f78026b72b80fb7a0e05c57eba8'


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n')
    os.replace(tmp, path)


def emit(event, **values):
    print(json.dumps(dict(event=event, utc=datetime.now(timezone.utc).isoformat(), **values), default=str), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--sampling-fps', type=int, choices=[1,4], default=1)
    parser.add_argument('--min-duration-s', type=float, default=0)
    parser.add_argument('--optimize-cpu', action='store_true')
    parser.add_argument('--replay-windows', action='store_true')
    parser.add_argument('--run-label', default='baseline')
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(args.source))
    import torch
    import av
    from batch_utils import media, pipeline
    from batch_utils.models import Session
    from batch_utils.config import MODELS
    sampling = dict(sampling_fps=4, view_seconds=16, core_seconds=12,
                    left_context_seconds=2, right_context_seconds=2, native_training_profile=True)
    if args.sampling_fps == 1:
        from context_1fps import install
        sampling = install(pipeline)
    manifest = json.loads((args.data / 'source-manifest.json').read_text())
    clips = sorted(manifest['clips'], key=lambda c: (float(c['duration_s']), c['clip_sha256']))
    clips = [c for c in clips if c['duration_s'] >= args.min_duration_s]
    if args.limit:
        clips = clips[:args.limit]
    # Keep source timestamps; sampling profile is recorded explicitly, never inferred from labels.
    media.MAX_DURATION_S = 4 * 3600
    media.MAX_FRAME_COUNT = 2_000_000
    # S15P31E109-387: task and data revision come from the input manifest (was hard-coded for -182).
    facts = dict(task=manifest.get('task', 'S15P31E109-182'),
                 source_data_revision=manifest.get('data_revision', '90e15f32a6e3949afbb45c3e1654f5f25088fdf7'),
                 code_revision=CODE_REVISION, model_revisions={k:v for k,v in MODELS.items() if k != 'captioner'},
                 python=platform.python_version(), torch=torch.__version__, cuda=torch.version.cuda,
                 gpu=torch.cuda.get_device_name(0), device_total_bytes=torch.cuda.get_device_properties(0).total_memory,
                 profile='human', quantization=None, captioner_used=False, training=False,
                 sampling=sampling,
                 wrapper_limit_change=dict(duration_s=media.MAX_DURATION_S, frame_count=media.MAX_FRAME_COUNT),
                 full_clip_clock=True, expected_clips=len(clips), annotation_status='AI_prediction_not_human_reviewed')
    facts.update(run_label=args.run_label, cpu_optimized=args.optimize_cpu,
                 replay_windows=args.replay_windows, runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    facts['support_sha256']={name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                             for name in ['context_1fps.py','resume_support.py']}
    attempt=out/'attempts'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    write_json(attempt/'environment.json',facts)
    if not (out/'environment.json').exists():write_json(out/'environment.json',facts)

    class CachedSession(Session):
        def load(self, kind):
            assert kind == 'tempseg'
            if self.model is not None:
                return self.model, self.proc
            return super().load(kind)

    # Seek to the preceding keyframe, then select by the exact original frame PTS.
    # Parity with the original decoder is checked on a sample before enabling it.
    original_decode = media.decode_selected
    pts_maps = {}

    def seek_decode(video, wanted, canonical=False):
        if canonical:
            return original_decode(video, wanted, canonical)
        wanted = set(wanted)
        if not wanted:
            return {}
        if min(wanted) < 0 or max(wanted) >= len(video.pts_us):
            raise ValueError('Requested frame outside source')
        path_key = str(video.path)
        if path_key not in pts_maps:
            with av.open(path_key) as container:
                stream = container.streams.video[0]
                first = next(container.decode(stream))
                zero = first.pts
            pts_maps[path_key] = (zero, {t:i for i,t in enumerate(video.pts_us)})
        zero, mapping = pts_maps[path_key]
        result = {}
        with av.open(path_key, options={'err_detect':'explode'}) as container:
            stream = container.streams.video[0]
            stream.codec_context.thread_count = 4 if args.optimize_cpu else 1
            first_time = video.pts_us[min(wanted)]
            seek_tick = int(Fraction(first_time, 1_000_000) / stream.time_base) + zero
            container.seek(seek_tick, stream=stream, backward=True, any_frame=False)
            for frame in container.decode(stream):
                if frame.pts is None:
                    raise ValueError('Missing source PTS after seek')
                t = Fraction(frame.pts-zero) * stream.time_base * 1_000_000
                index = mapping.get(t)
                if index in wanted:
                    result[index] = frame.to_image().convert('RGB')
                if t >= video.pts_us[max(wanted)]:
                    break
        if set(result) != wanted:
            raise ValueError('Seek decoder did not recover exact source frames')
        return result

    current = {}
    original_predict = pipeline.Predictor.predict

    def predict_and_record(self, request):
        start = len(self.calls)
        try:
            return original_predict(self, request)
        finally:
            for record in self.calls[start:]:
                with (current['directory'] / 'windows.jsonl').open('a') as stream:
                    stream.write(json.dumps(record, default=str) + '\n')

    from resume_support import Stager, FrameLRU, load_cache, install_replay, install_transport_cache
    if args.optimize_cpu:install_transport_cache(pipeline,current)
    if args.replay_windows:
        install_replay(pipeline,current,emit)
    else:
        pipeline.Predictor.predict = predict_and_record
    decoded=FrameLRU(seek_decode) if args.optimize_cpu else seek_decode
    stager=Stager(args.data,Path('/opt/flora-staging'),media,enabled=args.optimize_cpu)
    pause_requested=False
    def request_pause(signum,frame):
        nonlocal pause_requested
        pause_requested=True
    signal.signal(signal.SIGUSR1,request_pause)
    session = CachedSession()
    completed = []
    failures = []
    started = time.monotonic()
    previous_elapsed=0
    if (out/'progress.json').exists():
        previous_elapsed=json.loads((out/'progress.json').read_text()).get('elapsed_s',0)
    def publish_progress():
        write_json(out/'progress.json',dict(completed=completed,failures=failures,total=len(clips),
                   elapsed_s=previous_elapsed+time.monotonic()-started,attempt_elapsed_s=time.monotonic()-started,
                   run_label=args.run_label))
    try:
        load_started = time.monotonic()
        session.load('tempseg')
        dispatch={}
        for module in session.model.modules():
            if module.__class__.__name__=='Qwen3_5GatedDeltaNet':
                for name in ['chunk_gated_delta_rule','recurrent_gated_delta_rule','causal_conv1d_update']:
                    fn=getattr(module,name,None)
                    dispatch[name]=getattr(fn,'__module__','')+'.'+getattr(fn,'__name__','')
                break
        write_json(attempt/'kernel-dispatch.json',dispatch)
        emit('kernel_dispatch',dispatch=dispatch)
        write_json(out/'model-load.json', dict(seconds=time.monotonic()-load_started, audit=session.audit,
                   allocated_bytes=torch.cuda.memory_allocated(), reserved_bytes=torch.cuda.memory_reserved()))
        emit('model_loaded', allocated_GB=torch.cuda.memory_allocated()/1e9)
        for number, clip in enumerate(clips, 1):
            oid = clip['clip_sha256']
            directory = out/'clips'/oid
            directory.mkdir(parents=True, exist_ok=True)
            result_file = directory/'result.json'
            if result_file.exists():
                old = json.loads(result_file.read_text())
                if old['input_sha256'] != oid or old.get('sampling') != sampling or old['model_revisions']!=facts['model_revisions']:
                    raise ValueError('Existing result source, sampling, or model binding mismatch')
                completed.append(oid)
                emit('clip_skipped_completed',clip_sha256=oid)
                continue
            if (directory/'failure.json').exists():
                failures.append(json.loads((directory/'failure.json').read_text()))
                emit('clip_skipped_prior_failure',clip_sha256=oid)
                continue
            if pause_requested:
                publish_progress()
                write_json(out/'paused.json',dict(status='paused_at_clip_boundary',completed=completed,failures=failures,next_clip_sha256=oid))
                return
            current['directory'] = directory
            current['cache'] = load_cache(directory)
            write_json(out/'current.json',dict(clip_sha256=oid,number=number,total=len(clips),run_label=args.run_label))
            clip_start = time.monotonic()
            torch.cuda.reset_peak_memory_stats()
            emit('clip_start', number=number, total=len(clips), clip_sha256=oid, source_duration_s=clip['duration_s'])
            try:
                video,preparation_s = stager.get(clip)
                if video.sha256 != oid:
                    raise ValueError('Source video SHA does not match manifest')
                probe_s = time.monotonic()-clip_start
                if args.optimize_cpu:
                    for following in clips[number:]:
                        fd=out/'clips'/following['clip_sha256']
                        if not (fd/'result.json').exists() and not (fd/'failure.json').exists():
                            stager.submit(following)
                            break
                sample = sorted(set([0, len(video.pts_us)//4, len(video.pts_us)//2, len(video.pts_us)-1]))
                # Validate RGB and source frame identity on every clip, including later seek positions.
                receipt=directory/'decoder-parity.json'
                old_parity=json.loads(receipt.read_text()) if receipt.exists() else {}
                reused_parity=old_parity.get('exact_rgb_match') is True and old_parity.get('frame_indices')==sample
                if reused_parity:
                    parity=True
                else:
                    a = original_decode(video, sample)
                    b = seek_decode(video, sample)
                    parity = all(a[i].size==b[i].size and a[i].tobytes()==b[i].tobytes() for i in sample)
                if not parity:
                    raise ValueError('Native/seek RGB parity failed')
                if not reused_parity:write_json(receipt, dict(frame_indices=sample, exact_rgb_match=True))
                media.decode_selected = decoded
                def progress(fraction, desc=''):
                    emit('progress', clip_sha256=oid, description=desc)
                infer_start=time.monotonic()
                segments, calls = pipeline.segment({'main':video}, 'human', session, '', progress)
                inference_s=time.monotonic()-infer_start
                write_json(result_file, dict(input_sha256=oid, original_sha256=clip['original_sha256'],
                    original_time_offset_s=clip.get('original_time_offset_s'), source_duration_s=video.duration_s,
                    source_clock='seconds from first original source PTS', profile='human',
                    segments=segments, windows=len(calls), probe_seconds=probe_s, inference_seconds=inference_s,
                    total_seconds=time.monotonic()-clip_start, peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                    peak_reserved_bytes=torch.cuda.max_memory_reserved(), reviewed=False, labels_generated=False,
                    native_decoder_parity_verified=True, sampling=sampling, model_revisions=facts['model_revisions'],
                    run_label=args.run_label,preparation_seconds=preparation_s,runner_sha256=facts['runner_sha256']))
                completed.append(oid)
                emit('clip_complete', completed=len(completed), total=len(clips), clip_sha256=oid,
                     segments=len(segments), windows=len(calls), inference_seconds=inference_s,
                     peak_allocated_GB=torch.cuda.max_memory_allocated()/1e9)
                publish_progress()
                stager.release(clip)
            except torch.cuda.OutOfMemoryError:
                raise
            except Exception as error:
                record=dict(clip_sha256=oid,error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc())
                failures.append(record)
                write_json(directory/'failure.json',record)
                publish_progress()
                stager.release(clip)
                emit('clip_failed',clip_sha256=oid,error_type=type(error).__name__)
                if len(failures)>=3 and not completed:
                    raise RuntimeError('Three clips failed without a successful prediction; stopping')
        write_json(out/'complete.json',dict(status='complete' if not failures else 'complete_with_failures',
                   completed=completed,failures=failures,total=len(clips),elapsed_s=time.monotonic()-started))
    except Exception as error:
        write_json(out/'failed.json',dict(status='failed',error_type=type(error).__name__,error=str(error),
                   traceback=traceback.format_exc(),completed=completed,failures=failures,
                   elapsed_s=time.monotonic()-started))
        emit('run_failed',error_type=type(error).__name__)
        raise
    finally:
        stager.close()
        session.close()
        emit('run_exit',completed=len(completed),failures=len(failures))


if __name__=='__main__':
    main()
