"""Same-command decode on this PC for comparison with the server decode run.

Runs (A) the exact command the coordination session ran on the server and (B) the 576-d
extractor's decode command, each 3 times, with FFmpeg limited to logical CPUs 0-3.
Wall time is time.perf_counter around the whole FFmpeg process; output goes to os.devnull.
"""
import argparse
import json
import os
import statistics
import subprocess
import time
from pathlib import Path

import psutil
import yaml

HERE = Path(__file__).resolve().parent
SERVER_VF = 'fps=1,scale=224:224:force_original_aspect_ratio=decrease,pad=224:224:(ow-iw)/2:(oh-ih)/2'


def run(cmd, cpus):
    with open(os.devnull, 'wb') as sink:
        p = psutil.Popen(cmd, stdout=sink, stderr=subprocess.DEVNULL)
        p.cpu_affinity(cpus)
        t0 = time.perf_counter()
        last = 0.
        while p.poll() is None:
            try:
                ct = p.cpu_times(); last = ct.user + ct.system
            except psutil.Error:
                pass
            time.sleep(.05)
        wall = time.perf_counter() - t0
    if p.returncode:
        raise RuntimeError(f'ffmpeg exit {p.returncode}')
    return wall, last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--media', required=True)
    ap.add_argument('--repo', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--cpus', default='0,1,2,3')
    a = ap.parse_args()
    cfg = yaml.safe_load((HERE / 'config.yaml').read_text(encoding='utf-8'))
    extractor_vf = json.loads((Path(a.repo) / Path(cfg['extractor']).parent / 'features/extractor.json').read_text(encoding='utf-8'))['ffmpeg_filter']
    cpus = [int(x) for x in a.cpus.split(',')]
    ff = cfg['ffmpeg']
    commands = {
        'A_server_command': [ff, '-hide_banner', '-nostdin', '-threads', '4', '-i', a.media, '-vf', SERVER_VF,
                             '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
        'B_extractor_command': [ff, '-hide_banner', '-nostdin', '-threads', '4', '-i', a.media, '-an', '-vf', extractor_vf,
                                '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
    }
    out = {'media': Path(a.media).name, 'cpus': cpus, 'ffmpeg': ff, 'server_vf': SERVER_VF, 'extractor_vf': extractor_vf, 'runs': {}}
    for name, cmd in commands.items():
        rows = [run(cmd, cpus) for _ in range(3)]
        out['runs'][name] = {'wall_s': [r[0] for r in rows], 'cpu_s_sampled': [r[1] for r in rows],
                             'wall_median_s': statistics.median(r[0] for r in rows)}
        print(name, [round(r[0], 2) for r in rows], 'cpu', [round(r[1], 1) for r in rows], flush=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
