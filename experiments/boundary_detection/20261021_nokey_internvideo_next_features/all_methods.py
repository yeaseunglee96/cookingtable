"""Every embedding-based s1bench method on InternVideo-Next vectors, next to every unified method.

    Robotable/.venv-gpu python all_methods.py --features-run 20261021_ivn_large_v1 --run 20261021_ivn_allmethods_v1

Runs the unchanged Robotable/s1_methods method code (egemma_* VideoTree/KTS/similarity rows, the
portable-transition-tests ptt_* rows, and the clip_* KTS/similarity/PELT rows) with the per-second
feature property replaced by L2-normalised InternVideo-Next vectors (`centre` and `clip`, see
extract.py). ptt_dense (coverage control) is skipped. Names: ivn_<centre|clip>__<original method>.
Each candidate file also carries every method of the unified run for that video (copied verbatim)
and the learned-head rows of runs/<features-run>/candidates, so one `s1bench evaluate` scores the
whole list on the same videos. No labels are read here.
"""
import argparse
import json
import sys
import time
import traceback
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
S1 = ROOT.parent / 'Robotable/s1_methods'
sys.path.insert(0, str(S1))
from s1bench import methods as M  # noqa: E402
from s1bench.dataset import load_manifest  # noqa: E402

UNIFIED = ROOT / 'experiments/boundary_detection/20261020_s1bench_unified/runs/20261019_unified/candidates'
SKIP = {'ptt_dense'}


class IvnContext(M.VideoContext):
    """VideoContext whose 1 fps embedding properties return InternVideo-Next vectors."""

    def __init__(self, sample, feats, duration):
        super().__init__(sample)
        self._feats, self._duration = feats, duration

    @property
    def duration(self):
        return self._duration

    @property
    def egemma1(self):
        return self._feats

    @property
    def clip1(self):
        return self._feats


def main(args):
    out = HERE / 'runs' / args.run
    (out / 'candidates').mkdir(parents=True, exist_ok=True)
    src = HERE / 'runs' / args.features_run
    receipts = json.loads((src / 'receipts.json').read_text(encoding='utf-8'))
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    names = sorted((M.EGEMMA_METHODS | M.CLIP_METHODS) - SKIP)
    log = {}
    for vid in sorted(receipts):
        base = json.loads((UNIFIED / f'{vid}.json').read_text(encoding='utf-8'))
        heads = json.loads((src / 'candidates' / f'{vid}.json').read_text(encoding='utf-8'))['methods']
        rec = dict(video_id=vid, oid=base['oid'], annotation_sha256=base['annotation_sha256'], duration_decoded_s=base['duration_decoded_s'],
                   budget_counts=base['budget_counts'], methods=dict(base['methods']), meta=dict(unified_source=str(UNIFIED / f'{vid}.json')))
        for k, v in heads.items():
            if 'head_' in k:
                rec['methods'][k] = v
        with np.load(ROOT / receipts[vid]['path']) as d:
            vecs = {k: d[k].astype(np.float64) for k in ['centre', 'clip']}
        for kind, x in vecs.items():
            x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
            ctx = IvnContext(samples[vid], x, base['duration_decoded_s'])
            assert ctx.counts == base['budget_counts']
            for name in names:
                t0 = time.perf_counter()
                try:
                    res = M.METHODS[name](ctx)
                    rec['methods'][f'ivn_{kind}__{name}'] = {k: [float(t) for t in v] for k, v in res.items()}
                    log.setdefault(f'ivn_{kind}__{name}', []).append(round(time.perf_counter() - t0, 2))
                except Exception as exc:
                    log.setdefault('errors', []).append(dict(video=vid, method=f'ivn_{kind}__{name}', error=repr(exc),
                                                             trace=traceback.format_exc()[-400:]))
                    print('FAILED', vid, kind, name, repr(exc), flush=True)
            rec['meta'][f'ivn_{kind}_meta'] = {k: v for k, v in ctx.meta.items()}
        (out / 'candidates' / f'{vid}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
        print('done', vid, len(rec['methods']), flush=True)
    (out / 'methods_log.json').write_text(json.dumps(dict(features_run=args.features_run, methods=names, timings_s=log), indent=1), encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--features-run', required=True); p.add_argument('--run', required=True)
    main(p.parse_args())
