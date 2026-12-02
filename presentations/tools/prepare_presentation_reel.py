
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Extract a small, source-recorded set of cooking scenes for the cover reel."""
import hashlib
import json
from pathlib import Path

import cv2

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT = ROOT / 'presentations/robotable_direction/assets'
SCENES = [
    ('FC01', 19, '재료 투입', '닭고기 볶음밥'),
    ('FC06', 23, '밝은 조각 투입', '청경채 볶음'),
    ('FC06', 100, '팬 안에서 혼합', '청경채 볶음'),
    ('FC09', 19, '흰 재료 투입', '간장 볶음밥'),
    ('BG', 30, '고기 조리', '불고기'),
    ('BG', 430, '채소 투입 후', '불고기'),
    ('BG', 600, '고기 재투입 후', '불고기'),
    ('BG', 684, '첫 소스 투입 후', '불고기'),
    ('BG', 923, '버터 투입 후', '불고기'),
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = rebase(json.loads((ROOT / 'research/collections/fixed_camera_cooking/manifest.json').read_text(encoding='utf-8')))
    sources = {row['collection_id']: row for row in manifest['videos']}
    records = []
    for clip_id, time_s, stage, dish in SCENES:
        if clip_id == 'BG':
            path = ROOT / 'video/불고기_480p_16m26s_f7e32e89f159/불고기_480p_16m26s_f7e32e89f159.mp4'
            url = 'https://www.youtube.com/watch?v=uxaviluHHm4'
            offset = 1560
        else:
            source = sources[clip_id]
            path = Path(source['clip_path'])
            url = source['source_url']
            offset = source['source_start_s']
        cap = cv2.VideoCapture(str(path))
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            assert fps > 0, path
            frame_index = round(time_s * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            ok, frame = cap.read()
            assert ok, (clip_id, time_s)
            decoded = round(cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1
            assert decoded == frame_index
            target = OUT / f'reel_{clip_id.lower()}_{time_s}.jpg'
            assert cv2.imwrite(str(target), frame, [cv2.IMWRITE_JPEG_QUALITY, 93])
            records.append({
                'clip_id': clip_id, 'target_clip_s': time_s,
                'decoded_frame_index': decoded, 'decoded_clip_s': decoded / fps,
                'source_s': decoded / fps + offset, 'source_url': url,
                'source_path': str(path), 'file': target.name,
                'width': frame.shape[1], 'height': frame.shape[0],
                'sha256': digest(target), 'stage_caption': stage, 'dish': dish,
                'status': 'illustrative_observation_not_verified_autolabel',
            })
        finally:
            cap.release()
    (OUT / 'reel_frames.json').write_text(json.dumps({
        'purpose': 'presentation cover only, not new model inputs',
        'basis': ['experiments/frame_sampling/fixed_camera_pilot/visual_drafts.json',
                  'experiments/review_loop/bulgogi_tracked/reference.json'],
        'frames': records, 'new_model_calls': 0,
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'frames': len(records), 'clips': len(set(row['clip_id'] for row in records))}))


if __name__ == '__main__':
    main()
