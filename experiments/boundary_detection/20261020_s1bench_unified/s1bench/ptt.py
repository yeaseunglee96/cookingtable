"""Robotable/portable-transition-tests methods on Dataset EmbeddingGemma-280 features.

Imports the kit's own algorithm code (no copies) and feeds it the same cached
1 fps ROI EmbeddingGemma-2 280-token features as the egemma_* methods.

Budget keys:
  "preset"  cooking settings from configs/editable-presets.json (tuned on the kit's
            single cooking video, never on Dataset labels), penalty/threshold driven
  "2","4","8" candidates per minute for budgetable methods (trees, TW-FINCH, peaks)
  "dense"   every sampled interior second (coverage control)
"""
from __future__ import annotations

import json
import sys
import warnings

import numpy as np

from .paths import ROBOTABLE

KIT = ROBOTABLE / "portable-transition-tests"
CORE = {  # s1bench name -> preset id in editable-presets.json["cooking"]
    "ptt_kmeans": "kmeans", "ptt_time_kmeans": "time-kmeans", "ptt_l2_pelt": "l2-pelt",
    "ptt_rbf_pelt": "rbf-pelt", "ptt_binary_seg": "binary", "ptt_bottomup_seg": "bottomup",
    "ptt_rtp": "rtp", "ptt_sliding_window": "window",
}


def _kit():
    path = str(KIT / "experiments")
    if path not in sys.path:
        sys.path.insert(0, path)


def presets():
    data = json.loads((KIT / "configs" / "editable-presets.json").read_text(encoding="utf-8"))
    return {r["id"]: r for r in data["cooking"]}


def _inputs(ctx):
    x = ctx.egemma1.astype(np.float32)
    return x, np.arange(len(x), dtype=float)


def _core(ctx):
    def build():
        _kit()
        from benchmark_gebd_pilot import predictions_for_clip
        x, ts = _inputs(ctx)
        table = presets()
        configs = [table[i] for i in CORE.values()]
        k = ctx.counts
        configs += [{"id": f"peaks-{key}", "method": "Visual-change peaks",
                     "parameters": {"budget": max(v, 1), "radius_frames": 1, "separation_frames": 1}}
                    for key, v in k.items()]
        return predictions_for_clip(x, ts, configs)
    return ctx.get("ptt_core", build)


def core_method(name):
    def run(ctx):
        return {"preset": sorted(_core(ctx)[CORE[name]])}
    run.__name__ = name
    return run


def visual_peaks(ctx):
    preds = _core(ctx)
    return {key: sorted(preds[f"peaks-{key}"]) for key in ctx.counts}


def _trees(ctx):
    def build():
        _kit()
        from benchmark_temporal_trees import clip_predictions
        x, ts = _inputs(ctx)
        budgets = sorted({max(v, 1) for v in ctx.counts.values()})
        records, _ = clip_predictions(x, ts, budgets, [1])
        return records
    return ctx.get("ptt_trees", build)


def tree_method(name, method, gamma=None):
    def run(ctx):
        records = _trees(ctx)
        out = {}
        for key, k in ctx.counts.items():
            row = next(r for r in records if r["method"] == method and r["budget"] == max(k, 1)
                       and (gamma is None or r.get("gamma_factor") == gamma))
            out[key] = sorted(row["timestamps"])
        return out
    run.__name__ = name
    return run


def twfinch(ctx):
    def build():
        _kit()
        from benchmark_new_methods import tw_rows
        x, ts = _inputs(ctx)
        x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            rows, _ = tw_rows(x, ts, sorted({max(v, 1) for v in ctx.counts.values()}))
        return rows
    rows = ctx.get("ptt_twfinch", build)
    by_id = {r["id"]: r["timestamps"] for r in rows}
    return {key: sorted(by_id[f"tw-target{max(k, 1)}"]) for key, k in ctx.counts.items()}


def graph(ctx):
    _kit()
    from graph_multiple_cp import GraphMultiple
    x, ts = _inputs(ctx)
    p = presets()["graph"]["parameters"]
    vectors = x.astype(float) / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    model = GraphMultiple(vectors, p.get("graph", "paper"), p.get("permutations", 999), p.get("seed", 42))
    cuts, _ = model.search(p.get("minimum_interval", 10), p.get("alpha", .01))
    path = model.path(cuts)
    best = max(path, key=lambda row: (row["eAS"] - p.get("penalty_c", 2) * len(row["cuts"]) * np.log(len(vectors)),
                                      -len(row["cuts"])))
    return {"preset": sorted(ts[best["cuts"]].tolist())}


def pelt_budget(costs, minimum, k, iterations=48):
    """Penalty search for the PELT cut count closest to k (ties prefer fewer).

    Same selection rule as archive/outputs/reproduce_pelt.py (budget only, no
    labels); bisection on log-penalty since the cut count is non-increasing in
    the penalty. Uses the kit's exact pruned solver.
    """
    _kit()
    from pelt_saved_run import solve
    if k < 1:
        return [], None
    n = len(costs) - 1
    cache = {}

    def cuts_at(beta):
        if beta not in cache:
            cache[beta] = solve(costs, beta, minimum)[0][:-1]
        return cache[beta]

    lo, hi = np.log(1e-8), np.log(float(costs[0, n]) + 1.0)
    best = None
    for _ in range(iterations):
        mid = (lo + hi) / 2
        cuts = cuts_at(float(np.exp(mid)))
        key = (abs(len(cuts) - k), len(cuts) > k)
        if best is None or key < best[0]:
            best = (key, float(np.exp(mid)), cuts)
        if len(cuts) == k:
            break
        if len(cuts) > k:
            lo = mid
        else:
            hi = mid
    return best[2], best[1]


def l2_costs(x):
    _kit()
    from pelt_saved_run import segment_costs
    x = x.astype(float) / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    return segment_costs(x)


def rbf_costs(x, gamma_factor=0.5):
    """Same RBF kernel cost construction as benchmark_gebd_pilot.predictions_for_clip."""
    _kit()
    from test_other_transition_algorithms import kernel_costs
    x = x.astype(float) / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
    distances = np.maximum(0., 2 - 2 * (x @ x.T))
    upper = distances[np.triu_indices(len(x), 1)]
    positive = upper[upper > 1e-12]
    median = float(np.median(positive)) if len(positive) else 1.
    return kernel_costs(np.exp(-gamma_factor / median * distances))


def pelt_budget_method(name, features, kind, minimum):
    def run(ctx):
        x = features(ctx)
        costs = ctx.get(f"{name}_costs", lambda: l2_costs(x) if kind == "l2" else rbf_costs(x))
        out, penalties = {}, {}
        for key, k in ctx.counts.items():
            cuts, beta = pelt_budget(costs, minimum, k)
            out[key] = sorted(float(c) for c in cuts)  # 1 fps: frame index == seconds
            penalties[key] = beta
        ctx.meta[f"{name}_penalties"] = penalties
        return out
    run.__name__ = name
    run.__doc__ = f"{kind.upper()} PELT, min {minimum} frames, penalty searched per budget."
    return run


def dense(ctx):
    n = len(ctx.egemma1)
    return {"dense": [float(i) for i in range(1, n)]}


METHODS = {
    **{name: core_method(name) for name in CORE},
    "ptt_visual_peaks": visual_peaks,
    "ptt_rbf_tree": tree_method("ptt_rbf_tree", "RBF temporal tree", 0.5),
    "ptt_l2_tree": tree_method("ptt_l2_tree", "L2 temporal tree"),
    "ptt_kmeans_tree": tree_method("ptt_kmeans_tree", "K-means temporal tree"),
    "ptt_flat_kmeans_ranked": tree_method("ptt_flat_kmeans_ranked", "Flat K-means, ranked switches"),
    "ptt_twfinch": twfinch,
    "ptt_graph": graph,
    "ptt_dense": dense,
    # Budget-matched PELT on EmbeddingGemma-280 (kit preset minimum length 2)
    "ptt_l2_pelt_budget": pelt_budget_method("ptt_l2_pelt_budget", lambda c: c.egemma1, "l2", 2),
    "ptt_rbf_pelt_budget": pelt_budget_method("ptt_rbf_pelt_budget", lambda c: c.egemma1, "rbf", 2),
}

# Budget-matched PELT on CLIP 1 fps features (archive reproduce_pelt.py: SSE, min 3)
CLIP_PELT = {
    "clip_pelt_budget": pelt_budget_method("clip_pelt_budget", lambda c: c.clip1, "l2", 3),
    "clip_rbf_pelt_budget": pelt_budget_method("clip_rbf_pelt_budget", lambda c: c.clip1, "rbf", 3),
}
