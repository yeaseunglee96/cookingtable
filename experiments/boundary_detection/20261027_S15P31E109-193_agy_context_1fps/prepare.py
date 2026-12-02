"""Immutable PTS-aligned existing-session labeling bundle. No model/API invocation."""
import ast
import bisect
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[3]
REPO = WORKSPACE / 'S15P31E109'
SESSION = '5e91924c-fd8c-4f2b-a494-26fd4aa2e810'
TASK = '20261026-agy-persistent-context-1fps-labeling'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump(p, x):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False, indent=2)
        f.write('\n')


def align_1fps(pts, duration):
    if not pts or not math.isfinite(duration) or duration <= 0 or not all(math.isfinite(t) for t in pts):
        raise ValueError('Finite source PTS and duration required')
    if not all(a < b for a, b in zip(pts, pts[1:])):
        raise ValueError('Source PTS must strictly increase')
    relative = [t - pts[0] for t in pts]
    targets = list(range(math.ceil(duration - 1e-9)))
    indexes = [bisect.bisect_left(relative, t - 1e-9) for t in targets]
    if not all(i < len(pts) for i in indexes) or len(set(indexes)) != len(indexes):
        raise ValueError('Unavailable target/source frames; do not invent timestamps or duplicate source images')
    return targets, indexes, relative


def main():
    assert REPO.is_dir(), REPO
    out = HERE / 'runs/agy-1fps-001'
    if (HERE / 'task_binding.json').exists():
        binding = json.loads((HERE / 'task_binding.json').read_text())
        assert binding['task_id'] == TASK and binding['run'] == str(out)
        print('Existing task/run binding; refusing duplicate preparation.')
        return
    out.mkdir(parents=True, exist_ok=False)
    dump(HERE / 'task_binding.json', {'task_id': TASK, 'run': str(out), 'session_id': SESSION})
    protocol_path = REPO / 'experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3/protocol.json'
    rows = json.loads(protocol_path.read_text(encoding='utf-8'))['manifest_rows']
    row = next(r for r in rows if r['video_id'] == 'sha256-dccab305e722')
    media = REPO / row['path']
    digest = sha(media)
    assert digest == row['oid'].removeprefix('sha256:')
    ffprobe = shutil.which('ffprobe')
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_frames', '-show_streams', '-show_format',
           '-show_entries', 'frame=pts,pts_time,best_effort_timestamp,best_effort_timestamp_time:stream=width,height,time_base,avg_frame_rate,nb_frames:format=duration', '-of', 'json', str(media)]
    result = subprocess.run(cmd, capture_output=True, check=True, timeout=60,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    (out / 'original-frame-pts.json').write_bytes(result.stdout)
    info = json.loads(result.stdout)
    frames = info['frames']
    pts = [float(f.get('pts_time', f['best_effort_timestamp_time'])) for f in frames]
    assert all(math.isfinite(t) for t in pts) and all(a < b for a, b in zip(pts, pts[1:]))
    origin = pts[0]
    duration = float(info['format']['duration'])
    targets, indexes, relative = align_1fps(pts, duration)
    folder = out / 'terminal-requests' / str(uuid.uuid4())
    (folder / 'frames').mkdir(parents=True)
    (folder / 'prompts').mkdir()
    filt = 'select=' + '+'.join(f'eq(n\\,{i})' for i in indexes) + ',scale=1280:-2,showinfo'
    cmd2 = [ffmpeg, '-hide_banner', '-nostdin', '-threads', '2', '-i', str(media), '-map', '0:v:0', '-an', '-vf', filt,
            '-vsync', '0', '-q:v', '2', '-start_number', '0', str(folder / 'frames/%08d.jpg')]
    with (out / 'extraction.stderr.log').open('xb') as log:
        subprocess.run(cmd2, stdout=subprocess.DEVNULL, stderr=log, check=True, timeout=180,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    import re
    extracted_pts = [float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', (out / 'extraction.stderr.log').read_text(encoding='utf-8', errors='replace'))]
    assert len(extracted_pts) == len(indexes)
    assert all(abs(a - pts[i]) <= 1e-4 for a, i in zip(extracted_pts, indexes))
    sys.path.insert(0, str(REPO / 'tools/labeling_desktop'))
    from ai import make_prompt
    from policy import POLICY_VERSION, PROMPT_POLICY
    from core import PROMPT_VERSION
    jobs = []
    for sample, (target, index) in enumerate(zip(targets, indexes)):
        image = folder / f'frames/{sample:08d}.jpg'
        prompt = make_prompt(float(target), None)
        prompt_file = folder / f'prompts/{sample:08d}.txt'
        prompt_file.write_text(prompt, encoding='utf-8', newline='\n')
        original = frames[index]
        jobs.append({'sample_index': sample, 'time_s': float(target), 'target_time_s': float(target),
            'image': image.relative_to(folder).as_posix(), 'frame_sha256': sha(image),
            'prompt_file': prompt_file.relative_to(folder).as_posix(), 'prompt_sha256': sha(prompt_file),
            'frame_width': 1280, 'frame_height': round(info['streams'][0]['height'] * 1280 / info['streams'][0]['width'] / 2) * 2,
            'source_frame_index': index, 'original_pts': original.get('pts', original.get('best_effort_timestamp')),
            'original_pts_time_s': pts[index], 'normalized_pts_time_s': relative[index],
            'decoded_position_ms': relative[index] * 1000, 'pts_source': 'ffprobe pts/pts_time when available, otherwise best_effort_timestamp explicitly',
            'image_absolute_path': image.as_posix()})
    request = {'format': 'robotable-terminal-request-v1', 'batch_id': folder.name, 'video_sha256': digest,
        'video_filename': media.name, 'duration_s': duration, 'source_fps': float(info['streams'][0]['avg_frame_rate'].split('/')[0]) / float(info['streams'][0]['avg_frame_rate'].split('/')[1]),
        'frame_count': len(frames), 'sampling_fps': 1.0, 'total_samples': len(jobs), 'backend': 'terminal',
        'model': 'gemini-3.8-flash', 'thinking_level': 'medium', 'requested_model': 'gemini-3.8-flash',
        'requested_thinking_level': 'medium', 'model_policy': 'terminal-model-preference-v1',
        'prompt_version': PROMPT_VERSION, 'annotation_policy': POLICY_VERSION, 'output_language': 'en',
        'frame_encoding': 'ffmpeg-jpeg-q2-1280-pts-index-v1', 'export_complete': True, 'export_error': None, 'jobs': jobs}
    dump(folder / 'request.json', request)
    with (folder / 'requests.jsonl').open('x', encoding='utf-8') as f:
        for job in jobs:
            f.write(json.dumps(dict(batch_id=folder.name, **job), ensure_ascii=False) + '\n')
    dump(out / 'protocol.json', {'task_id': TASK, 'jira': 'S15P31E109-193', 'created_at': datetime.now(timezone.utc).isoformat(),
        'session_id': SESSION, 'pid': 25144, 'provider': 'agy', 'conversation_id': None,
        'requested_model': 'gemini-3.8-flash', 'requested_thinking_level': 'medium', 'provider_actual_model': None, 'provider_actual_usage': None,
        'selected_config_observation': 'Root console header/footer Gemini3.8Flash/medium; not provider receipt',
        'video_path': str(media), 'video_sha256': digest, 'duration_s': duration, 'source_decoded_frames': len(frames),
        'time_base': info['streams'][0]['time_base'], 'pts_origin_s': origin, 'sampling_fps': 1,
        'selection': 'First source frame at or after each target integer second, using original ffprobe PTS; original PTS and grid stored separately.',
        'request_path': str(folder / 'request.json'), 'request_sha256': sha(folder / 'request.json'),
        'code_sha256': sha(__file__), 'ffmpeg_sha256': sha(ffmpeg), 'ffprobe_sha256': sha(ffprobe),
        'policy_sha256': sha(REPO / 'tools/labeling_desktop/policy.py'), 'policy_text': PROMPT_POLICY,
        'extraction_commands': [cmd, cmd2], 'frame_cache_reuse': False, 'model_cache_reuse': False,
        'reference_status': 'AI draft; already-exposed development input, no human truth supplied; not sealed evaluation',
        'compatibility': 'Studio frame/response envelope retained. Extra agy/session/context/PTS provenance lives in sidecar; no Codex/Claude impersonation. No existing project import/write.',
        'direct_api_calls': 0, 'runpod_calls': 0})
    dump(out / 'progress.json', {'phase': 'prepared', 'validated_frames': 0, 'total_frames': len(jobs), 'chunks': [], 'pending_request': None})
    assert sha(media) == digest
    print(json.dumps({'run': str(out), 'request': str(folder / 'request.json'), 'frames': len(jobs), 'source_frames': len(frames), 'duration_s': duration, 'pts_first_last': [pts[0], pts[-1]]}))


if __name__ == '__main__':
    main()
