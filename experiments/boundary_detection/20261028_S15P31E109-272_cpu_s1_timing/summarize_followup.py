"""Summarize the 2026-10-29 follow-up runs: concurrency_v1 (N workers on 4 CPUs) and gpu_v1 (CPU vs CUDA vs NVDEC).

Medians over rounds/repeats with min~max. Reads JSON only; no measurement here.
"""
import argparse
import json
import statistics as stats
from pathlib import Path


def med(xs):
    return {'median': stats.median(xs), 'min': min(xs), 'max': max(xs), 'n': len(xs)}


def concurrency(path):
    d = json.loads(Path(path).read_text(encoding='utf-8'))
    out = {}
    for n in sorted({r['n'] for r in d['rows']}):
        rows = [r for r in d['rows'] if r['n'] == n]
        ws = [w for r in rows for w in r['workers']]
        out[str(n)] = {
            'rounds': len(rows),
            'total_wall_s': med([r['total_wall_s'] for r in rows]),
            'throughput_video_min_per_min': med([r['throughput_video_min_per_min'] for r in rows]),
            'per_video_wall_s_per_video_min': med([w['wall_s'] / (w['duration_s'] / 60) for w in ws]),
            'per_video_wall_s': med([w['wall_s'] for w in ws]),
            'cpu_s_per_video_min': med([r['cpu_s_total'] / r['video_minutes'] for r in rows]),
            'peak_total_rss_gb': med([r['peak_total_rss_bytes'] / 1e9 for r in rows]),
            'peak_rss_gb_per_worker': med([r['peak_total_rss_bytes'] / 1e9 / n for r in rows]),
            'max_start_delay_s': max(w['start_delay_s'] for w in ws),
            'stage_share_decode': med([w['stages_wall_s']['a_decode_1fps'] / w['wall_s'] for w in ws]),
        }
    return out


def gpu(paths):
    out = {}
    for p in paths:
        d = json.loads(Path(p).read_text(encoding='utf-8'))
        env = d['environment']
        cond = {'device': env['device'], 'cuda_device': env['cuda_device'], 'decode_hwaccel': env['decode_hwaccel'], 'media': {}}
        for media in dict.fromkeys(r['media'] for r in d['results']):
            rs = [r for r in d['results'] if r['media'] == media]
            stages = {k: med([r['stages'][k]['wall_s'] for r in rs]) for k in rs[0]['stages']}
            total = [sum(s['wall_s'] for s in r['stages'].values()) for r in rs]
            cpu = [sum(s['cpu_s'] for s in r['stages'].values()) for r in rs]
            dur = rs[0]['duration_s'] / 60
            cond['media'][media] = {'duration_min': dur, 'stages_wall_s': stages, 'total_wall_s': med(total),
                                    'wall_s_per_video_min': med([t / dur for t in total]),
                                    'cpu_s_per_video_min': med([c / dur for c in cpu]),
                                    'peak_rss_gb': max(s['peak_rss_bytes'] for r in rs for s in r['stages'].values()) / 1e9}
        out[Path(p).stem] = cond
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--concurrency')
    ap.add_argument('--gpu', nargs='*', default=[])
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    res = {}
    if a.concurrency:
        res['concurrency'] = concurrency(a.concurrency)
    if a.gpu:
        res['gpu'] = gpu(a.gpu)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
