"""Hand-feature latency for one 10-minute video on this PC (phone-deployment input for S13).

Stages, same code paths as extract_mphand.py (full frame, 480 px wide, no crop):
  decode_1fps   bench select filter        landmark_1fps   Hand Landmarker IMAGE mode, per frame
  decode_4fps   fps=4                      landmark_4fps   Hand Landmarker VIDEO mode (tracking)
  features      static + dynamics rows
MediaPipe Python on Windows runs the CPU (XNNPACK) delegate; no GPU path is measured here.
Usage: <mpvenv>/python hand/latency_mphand.py <video> <tag>   -> runs/latency_<tag>.json
"""
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from mediapipe.tasks.python import vision

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_mphand as e  # noqa: E402


def main(video, tag):
    p = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration',
                        '-of', 'json', video], capture_output=True, text=True, check=True)
    info = json.loads(p.stdout)
    W, H = info['streams'][0]['width'], info['streams'][0]['height']
    dur = float(info['format']['duration'])
    w, h = e.out_size([0, 0, W, H])
    crop = [0, 0, W, H]
    t = {}
    s = time.perf_counter(); f1 = e.decode(video, e.vf_for(crop, 1), w, h); t['decode_1fps'] = time.perf_counter() - s
    s = time.perf_counter(); f4 = e.decode(video, e.vf_for(crop, 4), w, h); t['decode_4fps'] = time.perf_counter() - s
    s = time.perf_counter(); r1 = e.run_frames(f1, vision.RunningMode.IMAGE, 1); t['landmark_1fps'] = time.perf_counter() - s
    s = time.perf_counter(); r4 = e.run_frames(f4, vision.RunningMode.VIDEO, e.FPS); t['landmark_4fps'] = time.perf_counter() - s
    s = time.perf_counter(); x, _ = e.features(r1, r4, len(f1)); t['features'] = time.perf_counter() - s
    out = dict(video=str(video), width=W, height=H, duration_s=dur, frames_1fps=len(f1), frames_4fps=len(f4), input_px=[w, h],
               stages_s={k: round(v, 3) for k, v in t.items()},
               total_1fps_only_s=round(t['decode_1fps'] + t['landmark_1fps'] + t['features'], 2),
               total_s=round(sum(t.values()), 2),
               ms_per_frame={'landmark_1fps': round(1000 * t['landmark_1fps'] / len(f1), 2),
                             'landmark_4fps': round(1000 * t['landmark_4fps'] / len(f4), 2)},
               hand_detect_rate_1fps=float(np.mean(x[:, 0] > 0)), delegate='CPU (mediapipe python, XNNPACK)',
               cpu=platform.processor(), mediapipe=e.mp.__version__)
    (e.HERE / 'runs').mkdir(exist_ok=True)
    (e.HERE / f'runs/latency_{tag}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
