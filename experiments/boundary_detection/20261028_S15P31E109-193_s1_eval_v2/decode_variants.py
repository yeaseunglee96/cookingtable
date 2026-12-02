"""Decode is ~90% of S1 wall time (s1_latency.py). Time the two S1 decodes as they run now (two ffmpeg passes) against
one pass that splits the decoded stream into both outputs, with thread counts and optional NVDEC.
Outputs are raw frames written to the null device (timing only; frame equality with the two-pass result is not checked here).
Output: runs/latency/decode_<tag>.json
"""
import argparse
import json
import os
import platform
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
F1 = ("select='isnan(prev_selected_t)+gte(t,floor(prev_selected_t)+1)',"
      "scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2")  # Task128 FILTER without showinfo
F4 = 'fps=4,scale=128:72:flags=area'  # Task193 extract_motion (full frame)


def timed(cmd):
    t = time.perf_counter()
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.perf_counter() - t


def variants(video, threads, hw):
    pre = ['ffmpeg', '-v', 'error', '-nostdin'] + (['-hwaccel', 'cuda'] if hw else []) + ['-threads', str(threads), '-i', video, '-an']
    two = [pre + ['-vf', F1, '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-y', os.devnull],
           pre + ['-vf', F4, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-y', os.devnull]]
    one = pre + ['-filter_complex', f'[0:v]split=2[a][b];[a]{F1}[o1];[b]{F4}[o2]',
                 '-map', '[o1]', '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-y', os.devnull,
                 '-map', '[o2]', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-y', os.devnull]
    return dict(two_pass_s=sum(timed(c) for c in two), one_pass_split_s=timed(one))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--videos', nargs='+', required=True)
    ap.add_argument('--threads', default='1,4,0')
    ap.add_argument('--hw', action='store_true', help='also try -hwaccel cuda')
    ap.add_argument('--tag', required=True)
    a = ap.parse_args()
    out = dict(host=platform.node(), cpu=platform.processor(), logical_cpus=os.cpu_count(), results={})
    for v in a.videos:
        for th in a.threads.split(','):
            for hw in ([False, True] if a.hw else [False]):
                r = variants(v, th, hw)
                key = f'{Path(v).stem}|threads={th}|{"nvdec" if hw else "cpu"}'
                out['results'][key] = r
                print(key, {k: round(x, 1) for k, x in r.items()}, flush=True)
    (HERE / 'runs/latency').mkdir(parents=True, exist_ok=True)
    (HERE / 'runs/latency' / f'decode_{a.tag}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
