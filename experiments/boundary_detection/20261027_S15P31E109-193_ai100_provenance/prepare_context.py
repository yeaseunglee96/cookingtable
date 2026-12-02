"""Prepare an explicitly selected exposed TRAIN/development source, never a held-out row."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
WS = HERE.parents[3]
REPO = WS / 'S15P31E109'
OLD = HERE.with_name('20261027_S15P31E109-193_agy_context_1fps')
ROOT = HERE / 'runs/ac1'
VIDEO = 'ab09b7ac840699431b48904af147027add2d71ee3b44cebf2c77082312c4869e'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump(p, d):
    with p.open('x', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main(*, root=None, video=None, reference_status=None, development_id=None, development_inventory=None):
    ROOT = Path(root) if root is not None else globals()['ROOT']
    VIDEO = video if video is not None else globals()['VIDEO']
    if (ROOT / 'protocol.json').exists():
        assert json.loads((ROOT/'protocol.json').read_text(encoding='utf-8-sig'))['video_sha256'] == VIDEO
        print('Existing run; no duplicate preparation')
        return
    if development_id is None:
        dataset = REPO / 'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50/data/dataset.json'
        row = next(r for r in json.loads(dataset.read_text(encoding='utf-8-sig'))['videos'] if r['id'] == VIDEO)
        assert row['split'] == 'train' and row['human_reviewed'] is False
        media = WS / 'data/ai_training_100_20261021' / row['video']
    elif development_inventory is not None:
        # Only the explicitly frozen additional development inventory is accepted.
        # The older D2 path below remains restricted to its original source.
        dataset = Path(development_inventory)
        assert dataset.resolve() == (HERE/'runs/broader-dev14-controls1/protocol.json').resolve()
        inventory = json.loads(dataset.read_text(encoding='utf-8-sig'))
        assert inventory['eligible_count'] == 14
        original = next(r for r in inventory['inventory'] if r['id'] == development_id)
        assert original['video_sha256'] == VIDEO
        assert development_id not in inventory['excluded_ids']
        media = REPO/original['video_relative_path']
        row = {'split':'previously-exposed-personal-human-development',
               'original_sha256':None, 'original_time_offset_s':None}
    else:
        # One already-selected exposed dev source only. Never broaden to a
        # validation/test glob or send reference labels into the model prompt.
        assert development_id == 'sha256-714664eea0a8'
        dataset = REPO/'experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3/protocol.json'
        original = next(r for r in json.loads(dataset.read_text(encoding='utf-8-sig'))['manifest_rows'] if r['video_id']==development_id)
        assert original['oid']=='sha256:'+VIDEO and original['annotation_status']=='human_reviewed_personal'
        media = REPO/original['path']
        offset=original.get('source_start_s')
        row={'split':'previously-exposed-personal-human-development','original_sha256':original.get('parent_oid','').removeprefix('sha256:') or None,
             'original_time_offset_s':float(offset) if offset not in ('',None) else None}
    # Existing local bytes only; no LFS download or new source acquisition.
    assert sha(media) == VIDEO
    ROOT.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location('alignment', OLD / 'prepare.py')
    align = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(align)
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    ffprobe = shutil.which('ffprobe')
    cmd = [ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_frames', '-show_streams', '-show_format',
           '-show_entries', 'frame=pts,pts_time,best_effort_timestamp,best_effort_timestamp_time:stream=width,height,time_base,avg_frame_rate:format=duration', '-of', 'json', str(media)]
    raw = subprocess.run(cmd, capture_output=True, check=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    (ROOT / 'original-frame-pts.json').write_bytes(raw)
    info = json.loads(raw)
    frames = info['frames']
    pts = [float(f.get('pts_time', f.get('best_effort_timestamp_time'))) for f in frames]
    duration = float(info['format']['duration'])
    targets, indexes, relative = align.align_1fps(pts, duration)
    folder = ROOT / 'terminal-requests' / uuid.uuid4().hex[:8]
    (folder / 'frames').mkdir(parents=True)
    (folder / 'prompts').mkdir()
    # Both maximum dimensions preserved; aspect ratio never stretched.
    filt = 'select=' + '+'.join(f'eq(n\\,{i})' for i in indexes) + ",scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,showinfo"
    cmd2 = [ffmpeg, '-hide_banner', '-nostdin', '-threads', '2', '-i', str(media), '-map', '0:v:0', '-an',
            '-vf', filt, '-vsync', '0', '-q:v', '2', '-start_number', '0', str(folder / 'frames/%08d.jpg')]
    with (ROOT / 'extraction.stderr.log').open('xb') as log:
        subprocess.run(cmd2, stdout=subprocess.DEVNULL, stderr=log, check=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
    import re
    actual = [float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+\-]+)', (ROOT / 'extraction.stderr.log').read_text(encoding='utf-8'))]
    assert len(actual) == len(indexes) and all(abs(t - pts[i]) < 1e-4 for t, i in zip(actual, indexes))
    sys.path.insert(0, str(REPO / 'tools/labeling_desktop'))
    from ai import make_prompt
    from policy import POLICY_VERSION, PROMPT_POLICY
    from core import PROMPT_VERSION
    from PIL import Image
    jobs = []
    for n, (target, i) in enumerate(zip(targets, indexes)):
        image = folder / f'frames/{n:08d}.jpg'
        prompt = folder / f'prompts/{n:08d}.txt'
        prompt.write_text(make_prompt(float(target), None), encoding='utf-8', newline='\n')
        with Image.open(image) as im:
            width, height = im.size
        assert width <= 1280 and height <= 720
        jobs.append(dict(sample_index=n, time_s=float(target), target_time_s=float(target),
                         source_frame_index=i, original_pts=frames[i].get('pts', frames[i].get('best_effort_timestamp')),
                         original_pts_time_s=pts[i], normalized_pts_time_s=relative[i], decoded_position_ms=relative[i]*1000,
                         frame_sha256=sha(image), image=image.relative_to(folder).as_posix(), image_absolute_path=image.as_posix(),
                         frame_width=width, frame_height=height, prompt_file=prompt.relative_to(folder).as_posix(), prompt_sha256=sha(prompt)))
    request = dict(format='robotable-terminal-request-v1', batch_id=folder.name, video_sha256=VIDEO,
                   duration_s=duration, total_samples=len(jobs), jobs=jobs, sampling_fps=1, backend='terminal',
                   requested_model='gemini-3.8-flash', requested_thinking_level='medium', prompt_version=PROMPT_VERSION,
                   annotation_policy=POLICY_VERSION, output_language='en', model_policy='terminal-model-preference-v1')
    dump(folder / 'request.json', request)
    (folder / 'requests.jsonl').write_text(''.join(json.dumps(dict(batch_id=folder.name, **j))+'\n' for j in jobs), encoding='utf-8')
    dump(ROOT / 'protocol.json', dict(task_id='20261027-overnight-adaptive-loop-model', jira='S15P31E109-193',
         run_id=ROOT.name, created_at=datetime.now(timezone.utc).isoformat(), video_sha256=VIDEO, video_path=str(media), duration_s=duration,
         original_sha256=row['original_sha256'], original_time_offset_s=row['original_time_offset_s'],
         source_decoded_frames=len(frames), time_base=info['streams'][0]['time_base'], pts_origin_s=pts[0],
         sampling_fps=1, selection='First original source frame at/after integer target; target grid and source PTS kept separately.',
         request_path=str(folder / 'request.json'), request_sha256=sha(folder / 'request.json'),
         policy_text=PROMPT_POLICY, policy_sha256=sha(REPO / 'tools/labeling_desktop/policy.py'),
         reference_status=reference_status or 'Already-exposed TRAIN clip; existing Task193 context_probe used it. Not sealed final. No old AI/human labels provided to agy.',
         exposure_evidence={'dataset_sha256':sha(dataset),'selected_row_split':row['split'], 'clip_sha256':VIDEO},
         requested_model='gemini-3.8-flash',requested_thinking_level='medium',provider_actual_model=None,provider_actual_usage=None,
         session_id='5e91924c-fd8c-4f2b-a494-26fd4aa2e810',conversation_id='95fc41e4-28c9-4627-8939-14e784aa27e6',pid=25144,
         historical_labels_supplied=False, native_studio_import_performed=False, frame_cache_reuse=False, model_cache_reuse=False,
         code_sha256=sha(__file__), extraction_commands=[cmd,cmd2], ffmpeg_sha256=sha(ffmpeg),ffprobe_sha256=sha(ffprobe)))
    dump(ROOT / 'progress.json', dict(phase='prepared', validated_frames=0,total_frames=len(jobs),pending_request=None,chunks=[]))
    print(json.dumps({'run':str(ROOT),'frames':len(jobs),'source_sha256':VIDEO,'split':row['split']}))


if __name__ == '__main__':
    main()
