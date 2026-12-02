"""Medians per stage and derived capacity estimates from bench.py outputs.

Capacity numbers are arithmetic on this PC's 4-thread measurements, not server measurements.
AWS figures (t3.xlarge: 4 vCPU, 96 credits/hour, 2304 max accrued, 40% baseline per vCPU,
1 credit = 1 vCPU-minute at 100%) are from the AWS EC2 burstable-instance documentation, read 2026-10-28.
"""
import argparse
import json
from pathlib import Path
import statistics

VCPU, BASELINE, EARN_PER_HOUR, MAX_CREDITS, MEMORY_GB = 4, .40, 96, 2304, 16
STAGES_TORCH = ['a_decode_1fps', 'b_mobilenet576_torch_cpu', 'c_kts_6_per_min', 'd1_difference_tcn_verifier',
                'd2_hgb_predict_synthetic_input', 'e_repetition_rule']
STAGES_ORT = [s if s != 'b_mobilenet576_torch_cpu' else 'b2_mobilenet576_onnxruntime_cpu' for s in STAGES_TORCH]


def summarize(path):
    r = json.loads(Path(path).read_text(encoding='utf-8'))
    out = {'run': Path(path).stem, 'affinity': r['environment']['affinity'], 'cpu': r['environment']['cpu'],
           'startup': r['startup'], 'media': {}}
    for media in dict.fromkeys(x['media'] for x in r['results']):
        rows = [x for x in r['results'] if x['media'] == media]
        dur_min = rows[0]['duration_s'] / 60
        stages = {}
        for name in rows[0]['stages']:
            vals = [x['stages'][name] for x in rows]
            stages[name] = {k: statistics.median(v[k] for v in vals) for k in ('wall_s', 'cpu_s', 'peak_rss_bytes')}
            stages[name]['wall_range_s'] = [min(v['wall_s'] for v in vals), max(v['wall_s'] for v in vals)]
            if 'max_abs_diff_vs_torch' in vals[0]:
                stages[name]['max_abs_diff_vs_torch'] = max(v['max_abs_diff_vs_torch'] for v in vals)
        pipes = {}
        for label, names in (('torch', STAGES_TORCH), ('onnxruntime', STAGES_ORT)):
            wall = sum(stages[n]['wall_s'] for n in names)
            cpu = sum(stages[n]['cpu_s'] for n in names)
            peak = max(stages[n]['peak_rss_bytes'] for n in names)
            cpu_per_min = cpu / dur_min
            pipes[label] = {
                'wall_s': wall, 'cpu_s': cpu, 'peak_rss_gb': peak / 1e9,
                'wall_s_per_video_min': wall / dur_min, 'cpu_s_per_video_min': cpu_per_min,
                'realtime_factor': wall / (dur_min * 60),
                # CPU-bound upper bound: all 4 vCPU busy, perfect scaling, no other services.
                'streams_realtime_full_burst': VCPU * 60 / cpu_per_min,
                'streams_realtime_at_baseline': VCPU * BASELINE * 60 / cpu_per_min,
                'streams_by_memory_16gb': MEMORY_GB / (peak / 1e9),
                # 1 credit = 1 vCPU-minute at 100% => credits per processed video minute.
                'credits_per_video_min': cpu_per_min / 60,
                'video_min_per_hour_at_baseline': EARN_PER_HOUR / (cpu_per_min / 60),
                'video_min_from_full_credit_bucket': MAX_CREDITS / (cpu_per_min / 60),
            }
        out['media'][media] = {'duration_min': dur_min, 'repeats': len(rows), 'stages': stages, 'pipeline': pipes}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    s = {'note': __doc__.strip(), 'runs': [summarize(p) for p in a.runs]}
    Path(a.out).write_text(json.dumps(s, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for run in s['runs']:
        for media, m in run['media'].items():
            p = m['pipeline']
            print(run['run'], media, f"{m['duration_min']:.1f}min",
                  'torch %.2f s/min cpu %.2f s/min streams %.1f/%.1f' % (p['torch']['wall_s_per_video_min'], p['torch']['cpu_s_per_video_min'],
                                                                         p['torch']['streams_realtime_full_burst'], p['torch']['streams_realtime_at_baseline']),
                  '| ort %.2f s/min' % p['onnxruntime']['wall_s_per_video_min'])


if __name__ == '__main__':
    main()
