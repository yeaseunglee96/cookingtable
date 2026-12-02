
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Local-only scouting previews; no model calls and no database writes."""
import csv
import html
import json
from pathlib import Path

import cv2
from PIL import Image, ImageDraw

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT = ROOT / 'experiments/lfs_cooking_range_selection_20261012'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with (ROOT/'S15P31E109/research/collections/video/manifest.csv').open(encoding='utf-8-sig', newline='') as source:
        videos = list(csv.DictReader(source))
    panels, inventory = [], []
    for video in videos:
        ident = video['video_id']
        path = ROOT/'S15P31E109/video'/video['filename']
        duration = float(video['duration_seconds'])
        horizon = min(360, duration)
        seconds = [round(i * (horizon - 0.1) / 23, 3) for i in range(24)]
        preview = OUT/f'{ident}_overview.jpg'
        frames = []
        if not preview.exists():
            capture = cv2.VideoCapture(str(path))
            canvas = Image.new('RGB', (6*176, 4*278), '#eeeeee')
            draw = ImageDraw.Draw(canvas)
            for i, second in enumerate(seconds):
                capture.set(cv2.CAP_PROP_POS_MSEC, second*1000)
                ok, frame = capture.read()
                if not ok:
                    raise RuntimeError(f'Cannot decode {ident} at {second}')
                image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                image.thumbnail((168, 248), Image.Resampling.LANCZOS)
                x, y = (i % 6)*176, (i // 6)*278
                canvas.paste(image, (x+(176-image.width)//2, y+22))
                draw.text((x+6, y+5), f'{int(second)//60:02}:{int(second)%60:02}', fill='black')
                frames.append({'requested_s': second, 'decode_index': int(capture.get(cv2.CAP_PROP_POS_FRAMES))-1})
            capture.release()
            canvas.save(preview, quality=90)
        inventory.append({'video_id': ident, 'preview_horizon_s': horizon, 'source_duration_s': duration,
                          'preview': preview.name, 'sample_times_s': seconds,
                          'status': 'scouting_only_not_selected', 'decoded_frames': frames})
        panels.append(f'<section><h2>{html.escape(ident)} ({duration/60:.1f}분)</h2>'
                      f'<p>{html.escape(video["title"])} · 처음 {horizon/60:.1f}분 미리보기</p>'
                      f'<img src="{preview.name}" loading="lazy">'
                      f'<details><summary>원본 재생 · 구간 확인</summary><video controls preload="none" '
                      f'src="{html.escape(path.as_uri())}"></video></details></section>')
        print('Preview '+ident, flush=True)
    (OUT/'scouting.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT/'index.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8">'
        '<title>조리 구간 선택 미리보기</title><style>body{font:16px sans-serif;max-width:1120px;margin:32px auto;'
        'padding:0 16px;background:#f8fafc}section{background:white;padding:20px;margin:24px 0}img{max-width:100%}'
        'video{max-width:100%;max-height:700px}h2{font-size:20px}</style>'
        '<h1>조리 구간 선택 미리보기</h1><p>범위를 줄이기 위한 로컬 미리보기입니다. '
        '긴 영상은 처음 6분만 표시하며, 전체 영상의 조리 구간 목록은 아닙니다. '
        'Luna 호출이나 DB 변경은 수행하지 않았습니다.</p>'+''.join(panels)+'</html>', encoding='utf-8')


if __name__ == '__main__':
    main()
