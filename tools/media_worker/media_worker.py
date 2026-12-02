"""Opt-in bounded local media inspection. No semantic inference, models or paid calls."""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid

SCHEMA = 'robotable.media-inspection.v1'
FILTER = "setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2,showinfo"
MAX_BYTES = 1024 * 1024 * 1024
MAX_DURATION = 600.0
MAX_STDERR = 4 * 1024 * 1024
MAX_RGB = 224 * 224 * 3 * 603


class Rejected(RuntimeError):
    """Safe error code; detailed native logs stay private."""


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def dump(path, data):
    # Only caller-owned newly created output directories are accepted.
    raw = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    with Path(path).open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    return raw


def validate_input(media, root, expected):
    root = Path(root).resolve(strict=True)
    media = Path(media).resolve(strict=True)
    if not media.is_relative_to(root) or not media.is_file():
        raise Rejected('input_outside_approved_root')
    if not re.fullmatch('[0-9a-f]{64}', expected):
        raise Rejected('invalid_input_sha256')
    size = media.stat().st_size
    if size <= 0 or size > MAX_BYTES:
        raise Rejected('unsupported_input_size')
    if digest(media) != expected:
        raise Rejected('input_hash_mismatch')
    return media, size


@contextlib.contextmanager
def worker_lock(lock_root, key):
    """Fail closed on a stale lock; never kill another worker or reclaim its lock."""
    lock_root = Path(lock_root)
    lock_root.mkdir(parents=True, exist_ok=True)
    lock = lock_root / (hashlib.sha256(key.encode()).hexdigest() + '.lock')
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise Rejected('duplicate_worker_lock') from None
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump({'pid': os.getpid(), 'created_at': now()}, f)
        yield
    finally:
        lock.unlink()


def run_native(command, out, name, timeout_s=180, tick=lambda: None, max_stdout=MAX_RGB, poll_interval_s=.1):
    """Bound native wall time, stdout, stderr and heartbeat interval without a shell."""
    stdout = out / (name + '.stdout.private')
    stderr = out / (name + '.stderr.private.log')
    start = time.perf_counter()
    with stdout.open('xb') as capture, stderr.open('xb') as log:
        process = subprocess.Popen(command, stdout=capture, stderr=log,
                                   stdin=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            while process.poll() is None:
                tick()
                if time.perf_counter() - start > timeout_s:
                    raise Rejected('processing_timeout')
                if stdout.stat().st_size > max_stdout or stderr.stat().st_size > MAX_STDERR:
                    raise Rejected('processing_output_limit')
                time.sleep(poll_interval_s)
            # Also check files after fast process exit.
            if stdout.stat().st_size > max_stdout or stderr.stat().st_size > MAX_STDERR:
                raise Rejected('processing_output_limit')
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
    elapsed = time.perf_counter() - start
    if process.returncode:
        raise Rejected('unsupported_or_corrupt_media')
    return stdout, stderr, elapsed


def probe(media, ffprobe, out, tick):
    command = [ffprobe, '-v', 'error', '-protocol_whitelist', 'file,pipe', '-select_streams', 'v:0',
               '-show_entries', 'stream=codec_name,profile,width,height,pix_fmt,avg_frame_rate:stream_disposition=attached_pic:stream_side_data=rotation:format=duration',
               '-of', 'json', str(media)]
    raw, _, elapsed = run_native(command, out, 'probe', timeout_s=15, tick=tick)
    if raw.stat().st_size > 65536:
        raise Rejected('unsupported_probe_metadata')
    try:
        data = json.loads(raw.read_bytes())
        stream = data['streams'][0]
        duration = float(data['format']['duration'])
        width, height = int(stream['width']), int(stream['height'])
    except (KeyError, IndexError, ValueError, TypeError):
        raise Rejected('unsupported_probe_metadata') from None
    if (not math.isfinite(duration) or not 0 < duration <= MAX_DURATION or
            not 1 <= width <= 4096 or not 1 <= height <= 4096 or width * height > 4096 * 2160 or
            stream.get('codec_name') not in ('h264', 'hevc', 'vp9', 'av1', 'mpeg4') or
            stream.get('disposition', {}).get('attached_pic', 0)):
        raise Rejected('unsupported_media_profile')
    return {'codec': stream.get('codec_name'), 'profile': stream.get('profile'),
            'pixel_format': stream.get('pix_fmt'), 'width': width, 'height': height,
            'duration_s': duration, 'avg_frame_rate': stream.get('avg_frame_rate'),
            'rotation_degrees': [x['rotation'] for x in stream.get('side_data_list', []) if 'rotation' in x]}, elapsed, command


def decode(media, ffmpeg, policy, out, tick):
    opts, filt = [], FILTER
    if policy == 'cuda':
        opts = ['-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda']
        filt = filt.replace(',scale=', ',hwdownload,format=nv12,scale=', 1)
    command = [ffmpeg, '-hide_banner', '-nostdin', '-xerror', '-threads', '2', '-protocol_whitelist', 'file,pipe',
               *opts, '-i', str(media), '-map', '0:v:0', '-an', '-sn', '-dn', '-vf', filt,
               '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    raw, log, elapsed = run_native(command, out, 'decode-' + policy, tick=tick)
    count, remainder = divmod(raw.stat().st_size, 224 * 224 * 3)
    times = [float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', log.read_text(encoding='utf-8', errors='replace'))]
    if (remainder or not 0 < count <= 603 or count != len(times) or
            not all(math.isfinite(t) for t in times) or
            not all(a < b for a, b in zip(times, times[1:])) or
            len({math.floor(t + 1e-6) for t in times}) != len(times)):
        raise Rejected('invalid_decoded_samples')
    result = {'frame_count': count, 'rgb_sha256': digest(raw), 'rgb_bytes': raw.stat().st_size,
              'pts_s': times, 'pts_sha256': hashlib.sha256(json.dumps(times, separators=(',', ':')).encode()).hexdigest(),
              'duration_s': elapsed}
    raw.unlink()  # Delete only this run's transient raw RGB, never original media.
    return result, command


def process(media, expected_sha, approved_root, output, decoder='software', tick=lambda: None, input_ref=None):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    stages = []
    private = {'schema_version': 'robotable.media-worker-receipt.v1', 'created_at': now(),
               'input_path': str(Path(media).resolve()), 'output_path': str(output), 'commands': []}
    try:
        with worker_lock(output.parent / '.worker-locks', input_ref or expected_sha):
            began = time.perf_counter()
            media, size = validate_input(media, approved_root, expected_sha)
            stages.append({'name': 'input_hash_verify', 'duration_s': time.perf_counter() - began, 'completed_units': size, 'unit': 'bytes'})
            ffprobe = shutil.which('ffprobe')
            if not ffprobe:
                raise Rejected('ffprobe_unavailable')
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            metadata, seconds, command = probe(media, ffprobe, output, tick)
            private['commands'].append(command)
            stages.append({'name': 'media_probe', 'duration_s': seconds, 'completed_units': 1, 'unit': 'video'})
            software, command = decode(media, ffmpeg, 'software', output, tick)
            private['commands'].append(command)
            stages.append({'name': 'software_decode', 'duration_s': software['duration_s'], 'completed_units': software['frame_count'], 'unit': 'sampled_frames'})
            selected, actual, reason = software, 'software', None
            verification = {'scope': 'software reference only; no alternative decoder equivalence claimed', 'input_specific': True, 'rgb_pts_exact': None}
            if decoder == 'cuda-verify':
                if metadata['codec'] not in ('h264', 'hevc') or metadata['pixel_format'] != 'yuv420p':
                    reason = 'cuda_profile_not_in_verified_candidate_set'
                else:
                    began = time.perf_counter()
                    try:
                        cuda, command = decode(media, ffmpeg, 'cuda', output, tick)
                        private['commands'].append(command)
                        exact = all(cuda[k] == software[k] for k in ('frame_count', 'rgb_sha256', 'rgb_bytes', 'pts_s'))
                        verification = {'scope': 'same input/software reference versus explicit CUDA surfaces, same filter/output RGB and parsed showinfo PTS', 'input_specific': True, 'rgb_pts_exact': exact}
                        stages.append({'name': 'cuda_verification_decode', 'duration_s': cuda['duration_s'], 'completed_units': cuda['frame_count'], 'unit': 'sampled_frames'})
                        if exact:
                            selected, actual = cuda, 'cuda_verified'
                        else:
                            reason = 'cuda_rgb_pts_mismatch'
                    except Rejected as error:
                        # Lease/cancellation errors are never decoder fallback.
                        if str(error).startswith('service_'):
                            raise
                        reason = str(error)
                        stages.append({'name': 'cuda_verification_decode', 'duration_s': time.perf_counter() - began, 'completed_units': 0, 'unit': 'sampled_frames', 'state': 'failed'})
            # Immutable input contract: fail if the source changed while being decoded.
            began = time.perf_counter()
            if media.stat().st_size != size or digest(media) != expected_sha:
                raise Rejected('input_changed_during_processing')
            stages.append({'name': 'input_hash_recheck', 'duration_s': time.perf_counter() - began, 'completed_units': size, 'unit': 'bytes'})
            manifest = {'schema_version': SCHEMA, 'processing_kind': 'media_decode_probe',
                        'classification': 'measured_local_media', 'semantic_analysis': False,
                        'created_at': now(), 'producer': {'run_id': str(uuid.uuid4()), 'code_sha256': digest(__file__)},
                        'input': {'input_ref': input_ref, 'sha256': expected_sha, 'size_bytes': size}, 'media': metadata,
                        'decoder': {'requested': decoder, 'actual': actual, 'fallback_reason': reason, 'verification': verification,
                                    'ffmpeg_sha256': digest(ffmpeg), 'ffprobe_sha256': digest(ffprobe)},
                        'samples': {'sampling': 'first decoded frame in each integer-second bucket; no synthesis',
                                    'timestamp_scope': 'FFmpeg showinfo decoded PTS relative to first frame; printed precision',
                                    'width': 224, 'height': 224, 'pixel_format': 'rgb24',
                                    **{k: selected[k] for k in ('frame_count', 'rgb_sha256', 'rgb_bytes', 'pts_s', 'pts_sha256')}},
                        'metrics': {'measurement_scope': 'worker local input verification + probe + decode + optional equivalence verification; excludes queue, download, service publication and semantic inference',
                                    'worker_processing_s': time.perf_counter() - start,
                                    'stages': stages, 'cache_reused': False, 'cache_flushed': False,
                                    'model_calls': 0, 'api_model_calls': 0, 'rtf_scope': 'selected decoder process startup/filter/pipe output only',
                                    'selected_decode_rtf': selected['duration_s'] / metadata['duration_s']},
                        'limitations': ['No recipe, ingredients, actions, semantic labels or model inference.', 'Input-specific decode check does not establish all-codec support or model-output equivalence.', 'Local worker time is not service accepted-to-published E2E or throughput.']}
            raw = dump(output / 'manifest.json', manifest)
            private.update(state='complete', manifest_sha256=hashlib.sha256(raw).hexdigest(), stages=stages)
            dump(output / 'receipt.private.json', private)
            return manifest
    except Exception as error:
        private.update(state='failed', error_code=str(error) if isinstance(error, Rejected) else 'worker_internal_error', stages=stages)
        dump(output / 'receipt.private.json', private)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--approved-root', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--decoder', choices=['software', 'cuda-verify'], default='software')
    args = parser.parse_args()
    try:
        result = process(args.input, args.sha256, args.approved_root, args.out, args.decoder)
        print(json.dumps({'state': 'complete', 'schema_version': result['schema_version'], 'sampled_frames': result['samples']['frame_count'], 'decoder': result['decoder']['actual']}))
        return 0
    except (Rejected, FileNotFoundError, FileExistsError) as error:
        print(json.dumps({'state': 'failed', 'error_code': str(error) if isinstance(error, Rejected) else 'invalid_or_existing_path'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
