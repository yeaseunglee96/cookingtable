"""Task210 opt-in real media worker: loopback fenced APIs, bounded CPU decode only."""
from __future__ import annotations

import argparse
import base64
import hashlib
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, ProxyHandler, HTTPHandler, HTTPRedirectHandler
import uuid

from media_worker import Rejected, digest, dump, now, run_native, validate_input, worker_lock

MAX_INPUT = 33554432
MAX_OUTPUT = 2 * 1024 * 1024
BOUNDS = {'max_wall_s': 30, 'max_decode_frames': 120, 'max_decode_span_s': 5, 'threads': 1}


class ServiceFailure(Rejected):
    """Closed service failure, separate from any native media rejection."""
    def __init__(self, detail, *, http_status=None, retryable=False):
        super().__init__(detail)
        self.http_status = http_status
        self.retryable = retryable
        self.failure_code = 'service_operation_failed' if retryable else 'worker_service_rejected'


def read_service_response(response, size):
    try:
        return response.read(size)
    except (URLError, OSError, HTTPException) as error:
        raise ServiceFailure('service_transport_failed', retryable=True) from None


class ServiceResponse:
    """Keep transport errors distinct even during response context entry/close."""
    def __init__(self, raw):
        self.raw = raw

    def __enter__(self):
        try:
            self.raw.__enter__()
            return self
        except (URLError, OSError, HTTPException):
            raise ServiceFailure('service_transport_failed', retryable=True) from None

    def read(self, size):
        return read_service_response(self.raw, size)

    def __exit__(self, kind, value, trace):
        try:
            return self.raw.__exit__(kind, value, trace)
        except (URLError, OSError, HTTPException):
            if kind is not None:
                return False  # A close error must not mask the original failure.
            raise ServiceFailure('service_transport_failed', retryable=True) from None


def fenced_failure(error, stage):
    """Service receives truthful categories; no new attempt/retry is created here."""
    if isinstance(error, ServiceFailure):
        return error.failure_code, error.retryable
    code = str(error) if isinstance(error, Rejected) else ''
    if code in ('resource_limit', 'processing_timeout', 'processing_output_limit'):
        return 'resource_limit', True
    if code in ('input_hash_mismatch', 'input_hash_or_size_mismatch', 'input_download_size_mismatch', 'input_changed_during_processing'):
        return 'input_integrity_error', False
    if code in ('unsupported_media_container', 'media_probe_failed', 'unsupported_media_profile', 'unsupported_or_corrupt_media', 'media_decode_failed'):
        return ('media_probe_failed' if stage == 'probe' else 'media_decode_failed'), True
    # Missing local executables, filesystem errors or unexpected worker bugs do
    # not establish that the input media failed to decode.
    return 'processing_failed', True


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ServiceFailure('service_redirect_refused')


class API:
    def __init__(self, origin, username, password):
        url = urlparse(origin)
        if url.scheme != 'http' or url.hostname != '127.0.0.1' or url.username or url.password or url.path not in ('', '/') or url.query or url.fragment or not url.port:
            raise Rejected('service_loopback_origin_required')
        self.origin = origin.rstrip('/')
        self.auth = 'Basic ' + base64.b64encode((username + ':' + password).encode()).decode()
        self.opener = build_opener(ProxyHandler({}), HTTPHandler(), NoRedirects())

    def request(self, method, path, body=None, binary=False):
        if not re.fullmatch(r'/internal/v1/[A-Za-z0-9/._?=&\-]+', path):
            raise ServiceFailure('service_invalid_internal_path')
        data = body if binary else (json.dumps(body).encode() if body is not None else None)
        headers = {'Authorization': self.auth, 'Content-Type': 'application/octet-stream' if binary else 'application/json'}
        if binary:
            headers['X-Content-SHA256'] = hashlib.sha256(data).hexdigest()
        try:
            return ServiceResponse(self.opener.open(Request(self.origin + path, data=data, headers=headers, method=method), timeout=5))
        except HTTPError as error:
            status = error.code
            error.close()
            raise ServiceFailure('service_http_' + str(status), http_status=status, retryable=500 <= status < 600) from None
        except (URLError, OSError, HTTPException):
            raise ServiceFailure('service_transport_failed', retryable=True) from None

    def json(self, method, path, body=None, binary=False):
        try:
            with self.request(method, path, body, binary) as response:
                raw = read_service_response(response, 1048577)
                if len(raw) > 1048576:
                    raise ServiceFailure('service_response_limit')
                try:
                    value = json.loads(raw)
                except (ValueError, UnicodeDecodeError):
                    raise ServiceFailure('service_response_invalid') from None
                if not isinstance(value, dict):
                    raise ServiceFailure('service_response_invalid')
                return value
        except (URLError, OSError, HTTPException):
            raise ServiceFailure('service_transport_failed', retryable=True) from None


def inspect(media, expected_sha, size, input_ref, output, tick=lambda stage=None: None):
    """Actual first <=5s/max120frame RGB decode. Public manifest contains no paths."""
    start = time.perf_counter()
    local, actual_size = validate_input(media, Path(media).parent, expected_sha)
    if actual_size != size or actual_size > MAX_INPUT:
        raise Rejected('input_hash_or_size_mismatch')
    with local.open('rb') as source:
        if source.read(12)[4:8] != b'ftyp':
            raise Rejected('unsupported_media_container')
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        raise Rejected('ffprobe_unavailable')
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [ffprobe, '-v', 'error', '-protocol_whitelist', 'file', '-select_streams', 'v:0',
               '-show_entries', 'stream=codec_name,width,height,avg_frame_rate:stream_disposition=attached_pic:format=duration',
               '-of', 'json', str(local)]
    raw, _, probe_s = run_native(command, output, 'probe', timeout_s=10, tick=tick, max_stdout=65536, poll_interval_s=.01)
    try:
        data = json.loads(raw.read_bytes())
        stream = data['streams'][0]
        duration = float(data['format']['duration'])
        rate_parts = stream['avg_frame_rate'].split('/')
        rate = float(rate_parts[0]) / float(rate_parts[1])
        width, height = int(stream['width']), int(stream['height'])
        codec = stream['codec_name']
    except (KeyError, IndexError, ValueError, TypeError, ZeroDivisionError):
        raise Rejected('media_probe_failed') from None
    if (not math.isfinite(duration) or not 0 < duration <= 60 or not math.isfinite(rate) or
            not 0 < rate <= 60 or not 0 < width <= 1280 or not 0 < height <= 720 or
            codec not in ('h264', 'mpeg4') or stream.get('disposition', {}).get('attached_pic', 0)):
        raise Rejected('unsupported_media_profile')
    tick('decode')
    # Automatic rotation follows FFmpeg's software input path. No hardware adoption.
    filt = 'scale=64:64:force_original_aspect_ratio=decrease,pad=64:64:(ow-iw)/2:(oh-ih)/2,showinfo'
    command2 = [ffmpeg, '-hide_banner', '-nostdin', '-xerror', '-threads', '1', '-filter_threads', '1',
                '-protocol_whitelist', 'file,pipe', '-enable_drefs', '0', '-use_absolute_path', '0',
                '-i', str(local), '-map', '0:v:0', '-t', '5', '-frames:v', '120', '-an', '-sn', '-dn',
                '-vf', filt, '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    raw, log, decode_s = run_native(command2, output, 'decode', timeout_s=max(.01, 30 - (time.perf_counter() - start)),
                                    tick=tick, max_stdout=MAX_OUTPUT, poll_interval_s=.01)
    size_rgb = raw.stat().st_size
    count, remainder = divmod(size_rgb, 64 * 64 * 3)
    pts = [float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', log.read_text(encoding='utf-8', errors='replace'))]
    # showinfo may observe one lookahead frame beyond -frames:v/-t output.
    pts = pts[:count]
    if (remainder or not 0 < count <= 120 or len(pts) != count or
            not all(math.isfinite(t) for t in pts) or not all(a < b for a, b in zip(pts, pts[1:]))):
        raise Rejected('media_decode_failed')
    rgb_sha = digest(raw)
    if digest(local) != expected_sha:
        raise Rejected('input_changed_during_processing')
    raw.unlink()
    manifest = {'schema_version': 'robotable.media-analysis.v1', 'kind': 'media-analysis-only',
                'source': {'input_ref': input_ref, 'sha256': expected_sha, 'size_bytes': size},
                'media': {'duration_s': duration, 'width_px': width, 'height_px': height, 'video_codec': codec, 'frame_rate': rate},
                'decode': {'frames_decoded': count, 'output_bytes': size_rgb, 'output_sha256': rgb_sha,
                           'first_pts_s': pts[0], 'last_pts_s': pts[-1]},
                'metrics': {'probe_wall_s': probe_s, 'decode_wall_s': decode_s, 'process_wall_s': time.perf_counter() - start},
                'limits': BOUNDS, 'model_calls': 0}
    dump(output / 'manifest.json', manifest)
    dump(output / 'decode.private.json', {'schema_version': 'robotable.media-worker-receipt.v1',
        'classification': 'measured_local_media', 'measurement_scope': 'software CPU probe and bounded first<=5s/max120frames decode; no semantic inference; queue/download/publication excluded',
        'source_code_sha256': digest(__file__), 'common_code_sha256': digest(Path(__file__).with_name('media_worker.py')),
        'ffmpeg_sha256': digest(ffmpeg), 'ffprobe_sha256': digest(ffprobe), 'decoder': 'software',
        'gpu_alternative_equivalence': 'not tested or adopted in service worker', 'commands': [command, command2],
        'pts_s': pts, 'pts_scope': 'FFmpeg showinfo decoded PTS printed precision; output order; no synthetic timestamps',
        'cache_reused': False, 'cache_flushed': False, 'semantic_analysis': False, 'model_calls': 0})
    return manifest


def run_one(api, output, instance, request_id=None):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    claim = api.json('POST', '/internal/v1/requests/' + str(uuid.UUID(request_id)) + '/claim') if request_id else api.json('POST', '/internal/v1/requests/next', {'worker_instance_id': instance}).get('claim')
    if claim is None:
        dump(output / 'worker.private.json', {'state': 'idle', 'at': now()})
        return {'state': 'idle'}
    attempt, request = str(uuid.UUID(claim['attempt_id'])), str(uuid.UUID(claim['request_id']))
    epoch = claim['lease_epoch']
    if type(epoch) is not int or epoch < 1:
        raise Rejected('service_invalid_epoch')
    stem = '/internal/v1/attempts/' + attempt + '/'
    query = '?lease_epoch=' + str(epoch)
    began = time.perf_counter()
    last_beat = 0.
    stage = 'probe'
    receipt = {'at': now(), 'request_id': request, 'attempt_id': attempt, 'lease_epoch': epoch, 'producer_run_id': str(uuid.uuid4()), 'input_ref': claim.get('input_ref')}
    def tick(next_stage=None):
        nonlocal last_beat, stage
        if time.perf_counter() - began > 30:
            raise Rejected('resource_limit')
        if next_stage and next_stage != stage:
            stage = next_stage
            api.json('POST', stem + 'progress' + query, {'stage': stage, 'completed_units': None, 'total_units': None, 'unit': 'frames', 'process_wall_s': None})
        if time.perf_counter() - last_beat >= 5:
            api.json('POST', stem + 'heartbeat' + query)
            last_beat = time.perf_counter()
    try:
        if claim.get('adapter_mode') != 'local-media' or not str(claim.get('input_ref', '')).startswith('media:'):
            raise ServiceFailure('service_real_media_claim_required')
        source = claim.get('input')
        if not isinstance(source, dict):
            raise ServiceFailure('service_invalid_input_identity')
        expected, size = source.get('sha256'), source.get('size_bytes')
        if type(size) is not int or not 0 < size <= MAX_INPUT or not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
            raise ServiceFailure('service_invalid_input_identity')
        download_path = stem + 'input' + query
        if source.get('download_path', download_path) != download_path:
            raise ServiceFailure('service_input_path_mismatch')
        tick()
        media = output / 'input.private.mp4'
        downloaded = 0
        with api.request('GET', download_path) as response, media.open('xb') as f:
            while chunk := read_service_response(response, 65536):
                tick()
                downloaded += len(chunk)
                if downloaded > size:
                    raise Rejected('input_download_size_mismatch')
                f.write(chunk)
        if downloaded != size or digest(media) != expected:
            raise Rejected('input_hash_or_size_mismatch')
        receipt['download_s'] = time.perf_counter() - began
        api.json('POST', stem + 'progress' + query, {'stage': 'probe', 'completed_units': None, 'total_units': None, 'unit': 'frames', 'process_wall_s': None})
        manifest = inspect(media, expected, size, claim['input_ref'], output, tick)
        tick('publish')
        api.json('POST', stem + 'progress' + query, {'stage': 'publish', 'completed_units': manifest['decode']['frames_decoded'], 'total_units': manifest['decode']['frames_decoded'], 'unit': 'frames', 'process_wall_s': manifest['metrics']['process_wall_s']})
        raw = (output / 'manifest.json').read_bytes()
        artifact = api.json('POST', stem + 'artifacts' + query, raw, binary=True)
        artifact_id = str(uuid.UUID(artifact['artifact_id']))
        complete = api.json('POST', stem + 'complete' + query, {'artifact_id': artifact_id})
        receipt.update(state=complete['state'], artifact_id=artifact_id, manifest_sha256=hashlib.sha256(raw).hexdigest(),
                       service_operation_wall_s=time.perf_counter()-began, processing_kind='media-analysis-only')
        dump(output / 'worker.private.json', receipt)
        media.unlink()
        return {k: receipt[k] for k in ['state', 'request_id', 'attempt_id', 'lease_epoch', 'artifact_id', 'manifest_sha256']}
    except Exception as error:
        code = str(error) if isinstance(error, Rejected) else 'worker_processing_failed'
        safe_code, retryable = fenced_failure(error, stage)
        receipt.update(state='failed', error_code=code, completed_at=now(), failure_code=safe_code,
                       failure_retryable=retryable, failure_scope='Worker observed operation; service state authoritative, fenced fail may be rejected')
        if isinstance(error, ServiceFailure):
            receipt['service_http_status'] = error.http_status
        # Fenced fail can lose to cancellation/expiry; never retry/complete after that.
        try:
            api.json('POST', stem + 'fail' + query + '&code=' + safe_code)
            receipt['failure_recorded'] = True
        except (Rejected, OSError, HTTPException, URLError):
            receipt['failure_recorded'] = False
        dump(output / 'worker.private.json', receipt)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', default='http://127.0.0.1:8000')
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--request-id')
    parser.add_argument('--allow-queue', action='store_true', help='Explicitly opt into global queue consumption; coordinate ownership first')
    parser.add_argument('--instance-id', default=str(uuid.uuid4()))
    parser.add_argument('--watch-seconds', type=int, default=0, help='Opt-in bounded queue polling, 0..300 seconds; no automatic retries')
    parser.add_argument('--max-jobs', type=int, default=1, help='Maximum distinct queued media claims, 1..8')
    args = parser.parse_args()
    user, password = os.environ.get('ROBOTABLE_WORKER_USER'), os.environ.get('ROBOTABLE_WORKER_PASSWORD')
    if not user or not password:
        print(json.dumps({'state': 'failed', 'error_code': 'worker_credentials_required'}))
        return 1
    try:
        if not 0 <= args.watch_seconds <= 300 or not 1 <= args.max_jobs <= 8 or (args.request_id and args.watch_seconds):
            raise Rejected('invalid_worker_bounds')
        if not args.request_id and not args.allow_queue:
            raise Rejected('explicit_request_or_queue_optin_required')
        api = API(args.origin, user, password)
        # One origin-wide lock per PC, independent of chosen output directory.
        with worker_lock(Path(tempfile.gettempdir()) / 'robotable-media-worker-locks', api.origin):
            instance = str(uuid.UUID(args.instance_id))
            if args.watch_seconds:
                args.out.mkdir(parents=True, exist_ok=False)
                began, jobs, polls = time.monotonic(), 0, 0
                results = []
                while time.monotonic() - began < args.watch_seconds and jobs < args.max_jobs:
                    if (args.out / 'STOP').exists():
                        break
                    job_dir = args.out / f'poll-{polls:04d}'
                    try:
                        result = run_one(api, job_dir, instance)
                    except Rejected as error:
                        receipt_path = job_dir / 'worker.private.json'
                        receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
                        if not receipt.get('failure_recorded'):
                            raise
                        # A terminal, fenced media failure ends only this request.
                        # Polling another queued request never retries the failed one.
                        result = {'state': 'failed', 'request_id': receipt['request_id'],
                                  'attempt_id': receipt['attempt_id'], 'error_code': str(error)}
                    polls += 1
                    if result['state'] != 'idle':
                        jobs += 1
                        results.append(result)
                        print(json.dumps(result), flush=True)
                    else:
                        time.sleep(min(3, max(0, args.watch_seconds - (time.monotonic() - began))))
                result = {'state': 'bounded_watch_complete', 'jobs': jobs, 'polls': polls, 'results': results}
                dump(args.out / 'watch.private.json', result)
            else:
                result = run_one(api, args.out, instance, args.request_id)
        print(json.dumps(result))
        return 0
    except (Rejected, ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        print(json.dumps({'state': 'failed', 'error_code': str(error) if isinstance(error, Rejected) else 'worker_processing_failed'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
