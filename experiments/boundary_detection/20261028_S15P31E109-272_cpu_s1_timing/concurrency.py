"""Run N S1 pipelines at once on the same 4 logical CPUs (approximation of N workers on a 4-vCPU server).

Each worker is a separate bench.py process (own model copy, like separate server workers), pinned to
the same CPU set. Workers load models, report ready, and start together when the go file appears, so
model load is outside the measured window. Total peak memory is the sum of RSS of every worker and
its FFmpeg child, polled every 50 ms. No model downloads, no external or paid calls.
"""
import argparse
import json
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent


def total_rss(pids):
    total = 0
    for pid in pids:
        try:
            p = psutil.Process(pid)
            total += p.memory_info().rss
            for c in p.children(recursive=True):
                try:
                    total += c.memory_info().rss
                except psutil.Error:
                    pass
        except psutil.Error:
            pass
    return total


def one_round(args, n, rnd, out_dir):
    # Inputs cycle through the given videos (N=4 uses the first video twice).
    media = [args.media[i % len(args.media)] for i in range(n)]
    bar = out_dir / f'barrier_n{n}_r{rnd}'
    shutil.rmtree(bar, ignore_errors=True)
    bar.mkdir(parents=True)
    outs = [out_dir / f'n{n}_r{rnd}_w{i}.json' for i in range(n)]
    procs = [subprocess.Popen([sys.executable, str(HERE / 'bench.py'), '--cpus', args.cpus, '--repo', args.repo, '--kts-code', args.kts_code,
                               '--out', str(o), '--repeats', '1', '--skip-onnx', '--barrier', str(bar), '--media', m],
                              stdout=subprocess.DEVNULL) for o, m in zip(outs, media)]
    while len(list(bar.glob('ready-*'))) < n:
        if any(p.poll() not in (None, 0) for p in procs):
            raise RuntimeError(f'worker failed before start (n={n}, round={rnd})')
        time.sleep(.05)
    pids = [int(f.read_text()) for f in bar.glob('ready-*')]
    peak, stop = [total_rss(pids)], threading.Event()

    def poll():
        while not stop.wait(.05):
            peak[0] = max(peak[0], total_rss(pids))
    t = threading.Thread(target=poll, daemon=True)
    t.start()
    t_go = time.time()
    (bar / 'go').write_text('go', encoding='utf-8')
    codes = [p.wait() for p in procs]
    stop.set(); t.join()
    shutil.rmtree(bar, ignore_errors=True)
    if any(codes):
        raise RuntimeError(f'worker exit codes {codes} (n={n}, round={rnd})')
    workers = []
    for o in outs:
        r = json.loads(o.read_text(encoding='utf-8'))['results'][0]
        workers.append({'file': o.name, 'media': r['media'], 'duration_s': r['duration_s'],
                        'wall_s': r['t_end_epoch'] - r['t_start_epoch'], 'start_delay_s': r['t_start_epoch'] - t_go,
                        'cpu_s': sum(s['cpu_s'] for s in r['stages'].values()),
                        'stages_wall_s': {k: s['wall_s'] for k, s in r['stages'].items()}})
    total_wall = max(json.loads(o.read_text(encoding='utf-8'))['results'][0]['t_end_epoch'] for o in outs) - t_go
    video_min = sum(w['duration_s'] for w in workers) / 60
    row = {'n': n, 'round': rnd, 'total_wall_s': total_wall, 'video_minutes': video_min,
           'throughput_video_min_per_min': video_min / (total_wall / 60), 'peak_total_rss_bytes': peak[0],
           'cpu_s_total': sum(w['cpu_s'] for w in workers), 'workers': workers}
    print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items() if k != 'workers'}), flush=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cpus', default='0,1,2,3')
    ap.add_argument('--repo', required=True)
    ap.add_argument('--kts-code', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--levels', default='1,2,4')
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--media', nargs='+', required=True)
    a = ap.parse_args()
    out_dir = Path(a.out_dir)
    if (out_dir / 'concurrency.json').exists():
        raise SystemExit(f'{out_dir} already has results; choose a new run path')
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    # Rounds outermost so slow drift (heat, background load) spreads across all levels.
    for rnd in range(a.rounds):
        for n in [int(x) for x in a.levels.split(',')]:
            rows.append(one_round(a, n, rnd, out_dir))
    out = {'schema_version': 'robotable.s1-concurrency.v1', 'created_at': datetime.now(timezone.utc).isoformat(),
           'approximation': 'N worker processes share this PC\'s logical CPUs ' + a.cpus + '; NOT a measurement on the AWS server',
           'cpus': a.cpus, 'levels': a.levels, 'rounds': a.rounds, 'media': [Path(m).name for m in a.media],
           'memory': 'sum of RSS of all workers and their children, polled every 50 ms',
           'wall': 'go file written -> last worker finished (time.time across processes)', 'new_model_calls': 0, 'rows': rows}
    (out_dir / 'concurrency.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
