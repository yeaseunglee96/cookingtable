"""Validate immutable Luna Teacher jobs and response JSON without making calls."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / 'response.schema.json').read_text(encoding='utf-8'))
SCHEMA_VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
EPS = 1e-6


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_job(job, check_images=True):
    errors = []
    for key in ['job_id', 'video_id', 'oid', 'source_group', 'split', 'window_start_s', 'window_end_s',
                'sample_fps', 'frame_height', 'requested_model', 'frames', 'prompt_version']:
        if key not in job:
            errors.append(f'job missing {key}')
    if errors:
        return errors
    start, end = job['window_start_s'], job['window_end_s']
    if not _num(start) or not _num(end) or start < 0 or end <= start:
        errors.append('job window must be a positive half-open interval')
        return errors
    if job['requested_model'] != 'gpt-6-luna':
        errors.append('requested_model must remain gpt-6-luna')
    if job['sample_fps'] != 1 or job['frame_height'] != 720:
        errors.append('teacher input must be 720p at 1 fps')
    context_start = job.get('context_start_s', start)
    context_end = job.get('context_end_s', end)
    if (not _num(context_start) or not _num(context_end) or context_start > start or
            context_end < end or context_end <= context_start):
        errors.append('context interval must contain the core job window')
        context_start, context_end = start, end
    frames = job['frames']
    if not isinstance(frames, list) or not frames:
        return errors + ['job frames must be a non-empty list']
    times = []
    seen_paths = set()
    for index, frame in enumerate(frames):
        for field in ['time_s', 'path', 'sha256', 'width', 'height']:
            if field not in frame:
                errors.append(f'frame {index} missing {field}')
        if any(field not in frame for field in ['time_s', 'path', 'sha256', 'width', 'height']):
            continue
        if not _num(frame['time_s']) or not context_start <= frame['time_s'] < context_end:
            errors.append(f'frame {index} timestamp outside job context interval')
        else:
            times.append(frame['time_s'])
        if frame['width'] != 1280 or frame['height'] != 720:
            errors.append(f'frame {index} metadata is not 1280x720')
        if frame['path'] in seen_paths:
            errors.append(f'duplicate frame path: {frame["path"]}')
        seen_paths.add(frame['path'])
        if check_images:
            p = Path(frame['path'])
            if not p.is_file():
                errors.append(f'frame {index} missing image bytes: {p}')
                continue
            data = p.read_bytes()
            if hashlib.sha256(data).hexdigest() != frame['sha256']:
                errors.append(f'frame {index} sha256 mismatch')
                continue
            try:
                with Image.open(p) as image:
                    if image.size != (1280, 720):
                        errors.append(f'frame {index} image is {image.width}x{image.height}, expected 1280x720')
            except Exception as exc:
                errors.append(f'frame {index} image unreadable: {exc}')
    if times:
        if times != sorted(set(times)):
            errors.append('frame timestamps must be strictly increasing')
        core_times = [t for t in times if start <= t < end]
        if not core_times or core_times[0] - start >= 1.0 or end - core_times[-1] > 1.0 + 0.001:
            errors.append('1 fps timestamps must cover the requested window without a full-second gap')
        for left, right in zip(times, times[1:]):
            if abs((right - left) - 1.0) > 0.001:
                errors.append('frame timestamps must be spaced at 1 second')
    return errors


def validate_response(job, response, check_images=True):
    errors = validate_job(job, check_images=check_images)
    for error in sorted(SCHEMA_VALIDATOR.iter_errors(response), key=lambda e: list(map(str, e.path))):
        path = '.'.join(map(str, error.path)) or '<root>'
        errors.append(f'{path}: {error.message}')
    if errors:
        return errors
    if response['job_id'] != job['job_id']:
        errors.append('job_id does not match request')
    if response['requested_model'] != job['requested_model']:
        errors.append('requested_model does not match request')
    if response['actual_model_source'] == 'unknown' and response['actual_model'] is not None:
        errors.append('unknown actual model source requires actual_model=null')
    if response['actual_model_source'] != 'unknown' and response['actual_model'] is None:
        errors.append('reported actual model source requires an actual_model value')
    start, end = float(job['window_start_s']), float(job['window_end_s'])
    frames = job['frames']
    if not frames:
        return errors + ['request contains no frames']
    first = float(next(frame['time_s'] for frame in frames if start <= frame['time_s'] < end))
    segments = response['segments']
    if not segments:
        return errors + ['response must cover the window with neutral or observed segments']
    previous_end = start
    for index, segment in enumerate(segments):
        s, e = segment['start_s'], segment['end_s']
        if s < start - EPS or e > end + EPS or e <= s:
            errors.append(f'segment {index} is empty or outside the request window')
        if abs(s - previous_end) > EPS:
            errors.append(f'segment {index} leaves a gap or overlaps the previous segment')
        previous_end = e
        if segment['reviewed'] is not False:
            errors.append(f'segment {index} must preserve reviewed:false')
    if abs(segments[0]['start_s'] - start) > EPS or abs(previous_end - end) > EPS:
        errors.append('segments must cover the complete [window_start_s, window_end_s) window')
    boundary_times = []
    for index, boundary in enumerate(response['boundaries']):
        t = boundary['time_s']
        if not start < t < end:
            errors.append(f'boundary {index} must be internal to the request window')
        if abs((t - round(t)) - (first - round(first))) > 0.001:
            errors.append(f'boundary {index} is not aligned to a sampled frame time')
        boundary_times.append(t)
        if boundary['kind'] == 'uncertain' and not boundary['uncertain']:
            errors.append(f'boundary {index} with kind=uncertain must set uncertain=true')
    if boundary_times != sorted(set(boundary_times)):
        errors.append('boundaries must be strictly increasing and unique')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path)
    parser.add_argument('response', type=Path)
    parser.add_argument('--metadata-only', action='store_true', help='Skip image byte/dimension verification')
    args = parser.parse_args()
    job = json.loads(args.job.read_text(encoding='utf-8-sig'))
    response = json.loads(args.response.read_text(encoding='utf-8-sig'))
    errors = validate_response(job, response, check_images=not args.metadata_only)
    if errors:
        print(json.dumps({'status': 'invalid', 'errors': errors}, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    print(json.dumps({'status': 'valid', 'job_id': response['job_id'], 'actual_model': response['actual_model'],
                      'actual_model_source': response['actual_model_source'], 'segment_count': len(response['segments']),
                      'boundary_count': len(response['boundaries'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
