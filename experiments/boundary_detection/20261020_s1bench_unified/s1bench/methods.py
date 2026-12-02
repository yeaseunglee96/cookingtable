"""Label-blind S1 candidate generators ported from archive/outputs/.

Every method returns ``{budget_key: sorted candidate seconds}``. Budget keys
are "2", "4", "8" candidates per minute (k = round(rate * duration / 60),
as in reproduce_labeled_s1_benchmark.py); FlowGEBD additionally emits "raw".
Nothing here reads labels.
"""
from __future__ import annotations

import time

import cv2
import numpy as np

from .paths import CACHE
from .ptt import CLIP_PELT, METHODS as PTT
from .video import decode, stream_frames

RATES_PER_MIN = (2, 4, 8)
SEED = 20261015


def budget_counts(duration_s):
    return {str(r): round(r * duration_s / 60) for r in RATES_PER_MIN}


# --- shared signal code (reproduce_labeled_s1_benchmark.py) ----------------

def ranked_peaks(times, score, gap=3.0):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    ordered = sorted(inds, key=lambda i: (-score[i], times[i]))
    selected = []
    for i in ordered:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def peak_score(energy, frames_per_second):
    onset = np.zeros_like(energy)
    span = max(1, round(frames_per_second))
    for i in range(1, len(energy)):
        onset[i] = max(0., energy[i] - np.median(energy[max(0, i - span):i]))
    return (0.5 * energy / (np.percentile(energy, 90) + 1e-9)
            + 0.5 * onset / (np.percentile(onset, 90) + 1e-9))


def diff_energy(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def flow_energy(a, b):
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    magnitude = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    patches = [float(np.percentile(p, 90)) for row in np.array_split(magnitude, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def take(times, rank, counts):
    return {key: sorted(round(float(times[i]), 3) for i in rank[:k]) for key, k in counts.items()}


def kts_boundaries(features, k, min_len=3):
    n = len(features)
    if k <= 0:
        return []
    k = min(k, n // min_len - 1)
    gram = features @ features.T
    prefix = np.zeros((n + 1, n + 1), np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    cohesion = np.zeros((n + 1, n + 1), np.float64)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        cohesion[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int32)
    dp[0, 0] = 0.
    for segment in range(1, k + 2):
        for j in range(segment * min_len, n + 1):
            ii = np.arange((segment - 1) * min_len, j - min_len + 1)
            values = dp[segment - 1, ii] + cohesion[ii, j]
            best = int(np.argmax(values))
            dp[segment, j] = values[best]
            back[segment, j] = ii[best]
    j, result = n, []
    for segment in range(k + 1, 0, -1):
        j = int(back[segment, j])
        if j > 0:
            result.append(float(j))
    return sorted(result)


# --- per-video context: decode each stream once, share across methods ------

class VideoContext:
    def __init__(self, sample, clip_loader=None, egemma_loader=None):
        self.sample = sample
        self._cache = {}
        self._clip_loader = clip_loader
        self._egemma_loader = egemma_loader
        self.timings = {}
        self.meta = {}

    def seed(self, name, result):
        """Expose an already computed method result (e.g. from a candidate file) to other methods."""
        self._cache[f"method:{name}"] = result

    def method(self, name, fn, force=False):
        if force:
            self._cache.pop(f"method:{name}", None)
        return self.get(f"method:{name}", fn)

    def get(self, key, fn):
        if key not in self._cache:
            t0 = time.perf_counter()
            self._cache[key] = fn()
            self.timings[key] = time.perf_counter() - t0
        return self._cache[key]

    @property
    def counts(self):
        return budget_counts(self.duration)

    @property
    def duration(self):
        return len(self.bgr4) / 4

    @property
    def bgr4(self):
        return self.get("decode_4fps", lambda: decode(self.sample, 4))

    @property
    def blur4(self):
        return self.get("gray_blur_4fps", lambda: [
            cv2.GaussianBlur(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY), (3, 3), 0) for c in self.bgr4])

    def gray160(self, fps):
        def build():
            frames = self.bgr4 if fps == 4 else decode(self.sample, fps)
            return [cv2.cvtColor(cv2.resize(c, (160, 160)), cv2.COLOR_BGR2GRAY) for c in frames]
        return self.get(f"gray160_{fps}fps", build)

    @property
    def clip1(self):
        def build():
            from PIL import Image
            CACHE.mkdir(parents=True, exist_ok=True)
            path = CACHE / f"{self.sample.video_id}.clip_vitb32_roi_1fps.npz"
            frames = self.bgr4[::4]
            if path.exists():
                with np.load(path, allow_pickle=False) as data:
                    if len(data["frames"]) == len(frames):
                        return data["frames"].astype(np.float64)
            images = [Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB)) for c in frames]
            values = self._clip_loader().encode(images)
            np.savez(path, frames=values.astype(np.float32))
            return values
        return self.get("clip_1fps", build)

    @property
    def egemma1(self):
        """EmbeddingGemma-2 features, one per second (every 4th frame of the 4 fps stream)."""
        def build():
            from .egemma import features
            n = len(self.bgr4[::4])
            roi = lambda: [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in self.bgr4[::4]]  # noqa: E731
            return features(self, self._egemma_loader, n, roi)
        return self.get("egemma_1fps", build)

    def release(self):
        self._cache.clear()


# --- methods ----------------------------------------------------------------

def uniform(ctx):
    d = ctx.duration
    return {key: [round(float(x), 3) for x in np.linspace(0, d, k + 2)[1:-1]]
            for key, k in ctx.counts.items()}


def frame_difference_4fps(ctx):
    g = ctx.blur4
    energy = np.array([0.] + [diff_energy(g[i], g[i - 1]) for i in range(1, len(g))])
    times = np.arange(len(g)) / 4
    return take(times, ranked_peaks(times, peak_score(energy, 4)), ctx.counts)


def frame_difference_1fps(ctx):
    g = ctx.blur4[::4]
    energy = np.array([0.] + [diff_energy(g[i], g[i - 1]) for i in range(1, len(g))])
    times = np.arange(len(g), dtype=float)
    return take(times, ranked_peaks(times, peak_score(energy, 1)), ctx.counts)


def _diff160(ctx, fps):
    g = ctx.gray160(fps)
    energy = np.array([0.] + [diff_energy(g[i], g[i - 1]) for i in range(1, len(g))])
    times = np.arange(len(g)) / fps
    return take(times, ranked_peaks(times, peak_score(energy, fps)), ctx.counts)


def frame_difference_4fps_160(ctx):
    """reproduce_flowgebd_matched_input_diff.py: FlowGEBD's 160x160 input."""
    return _diff160(ctx, 4)


def frame_difference_6fps_160(ctx):
    """reproduce_6fps_frame_difference.py."""
    return _diff160(ctx, 6)


def optical_flow_4fps(ctx):
    small = [cv2.resize(g, (128, 80)) for g in ctx.blur4]
    energy = np.array([0.] + [flow_energy(small[i], small[i - 1]) for i in range(1, len(small))])
    times = np.arange(len(small)) / 4
    return take(times, ranked_peaks(times, peak_score(energy, 4)), ctx.counts)


def clip_kts_1fps(ctx):
    feats = ctx.clip1
    return {key: kts_boundaries(feats, k) for key, k in ctx.counts.items()}


def _window_score(sim, width):
    n = len(sim)
    values = np.zeros(n)
    for t in range(width, n - width):
        left = sim[t - width:t, t - width:t]
        right = sim[t:t + width, t:t + width]
        same_left = (left.sum() - np.trace(left)) / (width * (width - 1))
        same_right = (right.sum() - np.trace(right)) / (width * (width - 1))
        cross = sim[t - width:t, t:t + width].mean()
        values[t] = max(0., (same_left + same_right) / 2 - cross)
    return values


def clip_local_similarity_1fps(ctx):
    """reproduce_local_similarity_boundary.py (UBoCo/DDM-inspired proxy)."""
    return _local_similarity(ctx, ctx.clip1)


def _local_similarity(ctx, feats):
    sim = feats @ feats.T
    parts = [_window_score(sim, w) for w in (3, 8)]
    score = sum(c / (np.percentile(c[c > 0], 90) + 1e-9) if np.any(c > 0) else c
                for c in parts) / 2
    times = np.arange(len(score), dtype=float)
    return take(times, ranked_peaks(times, score, gap=3), ctx.counts)


def multiscale_hybrid_4fps(ctx):
    """reproduce_s1_multiscale_test.py generalized: fast diff + 3s LAB contrast, 3:1 quota."""
    g = ctx.blur4
    n = len(g)
    times = np.arange(n) / 4
    energy = np.array([0.] + [diff_energy(g[i], g[i - 1]) for i in range(1, n)])
    fast = peak_score(energy, 4)
    colors = np.asarray([cv2.resize(cv2.cvtColor(c, cv2.COLOR_BGR2LAB), (24, 20))
                         for c in ctx.bgr4], np.float32)
    slow = np.zeros(n)
    radius = 3 * 4
    for i in range(2 * radius, n - radius):
        before = np.median(colors[i - 2 * radius:i - radius], axis=0)
        after = np.median(colors[i:i + radius], axis=0)
        slow[i] = np.mean(np.abs(after - before))
    fast_order = ranked_peaks(times, fast)
    slow_order = ranked_peaks(times, slow)
    out = {}
    for key, k in ctx.counts.items():
        quota = k // 4
        hybrid = fast_order[:k - quota]
        for i in slow_order:
            if len(hybrid) >= k:
                break
            if all(abs(times[i] - times[j]) >= 3 for j in hybrid):
                hybrid.append(i)
        out[key] = sorted(round(float(times[i]), 3) for i in hybrid)
    return out


# --- FlowGEBD paper-near (reproduce_flowgebd_paper_near.py) ----------------

FG_FPS, FG_CLIP_FRAMES, PT_TH, FN_TH, CLUSTER_S, POINTS = 4, 40, .4, .25, .5, 20


def _fg_patches():
    edges = np.linspace(0, 160, 6).round().astype(int)
    rects = [(edges[c], edges[r], edges[c + 1], edges[r + 1]) for r in range(5) for c in range(5)]
    mids = ((edges[:-1] + edges[1:]) / 2).round().astype(int)
    rects += [(mids[c], mids[r], mids[c + 1], mids[r + 1]) for r in range(4) for c in range(4)]
    return rects


def _fg_points(rng, h, w):
    xy = np.column_stack((rng.uniform(2, w - 2, POINTS), rng.uniform(2, h - 2, POINTS)))
    return xy.astype(np.float32).reshape(-1, 1, 2)


def _fg_signals(frames, rects, rng):
    n = len(frames)
    pt = np.zeros((n, len(rects)), np.float32)
    fn = np.zeros((n, len(rects)), np.float32)
    for j, (x1, y1, x2, y2) in enumerate(rects):
        crops = [f[y1:y2, x1:x2] for f in frames]
        state = _fg_points(rng, y2 - y1, x2 - x1)
        for i in range(1, n):
            a, b = crops[i - 1], crops[i]
            nxt, status, _ = cv2.calcOpticalFlowPyrLK(
                a, b, state, None, winSize=(9, 9), maxLevel=1,
                criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, .03))
            if nxt is None:
                nxt = state.copy()
                status = np.zeros((len(state), 1), np.uint8)
            xy = nxt.reshape(-1, 2)
            good = (status.reshape(-1).astype(bool) & (xy[:, 0] >= 0) & (xy[:, 0] < b.shape[1])
                    & (xy[:, 1] >= 0) & (xy[:, 1] < b.shape[0]))
            ratio = np.count_nonzero(good) / POINTS
            if ratio < PT_TH:
                pt[i, j] = 1. - ratio
                state = _fg_points(rng, y2 - y1, x2 - x1)
            else:
                state = nxt[good].reshape(-1, 1, 2).astype(np.float32)
            flow = cv2.calcOpticalFlowFarneback(a, b, None, .5, 2, 9, 2, 5, 1.2, 0)
            fn[i, j] = cv2.magnitude(flow[:, :, 0], flow[:, :, 1]).max()
    norm = np.linalg.norm(fn, axis=0)
    fn = np.divide(fn, norm[None, :], out=np.zeros_like(fn), where=norm[None, :] > 0)
    fn[fn <= FN_TH] = 0
    return pt, fn


def _fg_clusters(indices, scores):
    if not len(indices):
        return []
    out, group = [], [int(indices[0])]
    for idx in indices[1:]:
        idx = int(idx)
        if (idx - group[0]) / FG_FPS <= CLUSTER_S:
            group.append(idx)
        else:
            out.append((group[(len(group) - 1) // 2] / FG_FPS, max(float(scores[k]) for k in group)))
            group = [idx]
    out.append((group[(len(group) - 1) // 2] / FG_FPS, max(float(scores[k]) for k in group)))
    return out


def _fg_budget(candidates, budget, gap=3.):
    kept = []
    for t, _ in sorted(candidates, key=lambda x: (-x[1], x[0])):
        if len(kept) >= budget:
            break
        if all(abs(t - u) >= gap for u in kept):
            kept.append(t)
    return sorted(kept)


def _flowgebd_raw(ctx):
    def build():
        cv2.setNumThreads(1)
        frames, rects = ctx.gray160(4), _fg_patches()
        rng = np.random.default_rng(SEED)
        raw = {"pt": [], "fn": [], "ensemble": []}
        for offset in range(0, len(frames), FG_CLIP_FRAMES):
            pt, fn = _fg_signals(frames[offset:offset + FG_CLIP_FRAMES], rects, rng)
            for name, a in (("pt", pt), ("fn", fn), ("ensemble", np.maximum(pt, fn))):
                score = np.count_nonzero(a, axis=1).astype(float) + np.max(a, axis=1)
                raw[name] += [(round(t + offset / FG_FPS, 3), s)
                              for t, s in _fg_clusters(np.flatnonzero(score > 0), score)]
        cv2.setNumThreads(-1)
        return raw
    return ctx.get("flowgebd_signals", build)


def _flowgebd(name):
    def method(ctx):
        arr = _flowgebd_raw(ctx)[name]
        out = {key: _fg_budget(arr, k) for key, k in ctx.counts.items()}
        out["raw"] = sorted(set(t for t, _ in arr))
        return out
    method.__name__ = f"flowgebd_{name}"
    method.__doc__ = "reproduce_flowgebd_paper_near.py; independent, not official code."
    return method


# --- local timestamp refinement (reproduce_local_timestamp_refinement.py) --

LOCAL_RADIUS = 1.5


def _normal(s):
    return s / (np.percentile(s, 90) + 1e-6)


def _refine_one(window, candidate, fps):
    if len(window) < 15:
        return candidate
    t = np.array([x[0] for x in window])
    frames = [x[1] for x in window]
    feats = np.stack([x[2] for x in window])
    n = len(t)
    energy = np.zeros(n)
    for i in range(1, n):
        energy[i] = diff_energy(frames[i], frames[i - 1])
    step = 2 if fps > 20 else 1
    inds = np.arange(2, n - 2, step)
    onset = np.array([max(0., energy[i] - np.median(energy[max(0, i - round(.5 * fps)):i]))
                      for i in inds])
    span = max(2, round(.4 * fps))
    context = np.array([np.mean(np.abs(np.median(feats[max(0, i - span):i], axis=0)
                                       - np.median(feats[i:min(n, i + span)], axis=0)))
                        for i in inds])
    score = .45 * _normal(energy[inds]) + .35 * _normal(onset) + .20 * _normal(context)
    score *= np.exp(-.5 * ((t[inds] - candidate) / .8) ** 2)
    center = int(inds[np.argmax(score)])
    lo = max(1, center - round(.35 * fps))
    hi = min(n, center + round(.15 * fps) + 1)
    peak = int(lo + np.argmax(energy[lo:hi]))
    baseline = float(np.median(energy[max(0, lo - round(.3 * fps)):lo])) if lo > 0 else 0.
    threshold = baseline + .35 * max(0., energy[peak] - baseline)
    start = peak
    for i in range(lo, peak + 1):
        if energy[i] >= threshold and (i + 1 > peak or energy[i + 1] >= threshold):
            start = i
            break
    return float(t[start])


def frame_difference_4fps_refined(ctx):
    """4fps frame-difference candidates refined on native-fps local windows."""
    base = ctx.method("frame_difference_4fps", lambda: frame_difference_4fps(ctx))
    union = sorted(set(c for v in base.values() for c in v))
    windows = [[] for _ in union]
    j = 0
    fps = ctx.sample.fps
    for t, crop in stream_frames(ctx.sample, None):
        while j < len(union) and t > union[j] + LOCAL_RADIUS:
            j += 1
        if j >= len(union):
            break
        if t < union[j] - LOCAL_RADIUS:
            continue
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(cv2.resize(gray, (96, 64), interpolation=cv2.INTER_AREA), (3, 3), 0)
        feat = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        windows[j].append((t, gray, feat))
    refined = {c: round(_refine_one(w, c, fps), 3) for c, w in zip(union, windows)}
    return {key: sorted(refined[c] for c in v) for key, v in base.items()}


# --- EmbeddingGemma-2, 280 image tokens (input variant set in egemma.py) ---

def egemma_kts_1fps(ctx):
    feats = ctx.egemma1
    return {key: kts_boundaries(feats, k) for key, k in ctx.counts.items()}


def egemma_local_similarity_1fps(ctx):
    return _local_similarity(ctx, ctx.egemma1)


def egemma_window_change_1fps(ctx):
    """robotable_videotree window_change (3-sample before/after cosine), 3 s NMS."""
    feats = ctx.egemma1
    x = feats / np.linalg.norm(feats, axis=1, keepdims=True)
    score = np.zeros(len(x))
    for i in range(1, len(x)):
        a, b = x[max(0, i - 3):i].mean(0), x[i:i + 3].mean(0)
        score[i] = 1 - a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-10)
    times = np.arange(len(x), dtype=float)
    return take(times, ranked_peaks(times, score), ctx.counts)


def _egemma_tree(method):
    def run(ctx):
        from .egemma import videotree_detect
        feats = ctx.egemma1
        return {key: videotree_detect(feats, k, method) for key, k in ctx.counts.items()}
    run.__name__ = f"egemma_{method}_1fps"
    run.__doc__ = f"robotable_videotree.tree.detect(method={method!r}); may return < k."
    return run


METHODS = {
    "uniform": uniform,
    "frame_difference_1fps": frame_difference_1fps,
    "frame_difference_4fps": frame_difference_4fps,
    "frame_difference_4fps_160": frame_difference_4fps_160,
    "frame_difference_6fps_160": frame_difference_6fps_160,
    "optical_flow_4fps": optical_flow_4fps,
    "multiscale_hybrid_4fps": multiscale_hybrid_4fps,
    "flowgebd_pt": _flowgebd("pt"),
    "flowgebd_fn": _flowgebd("fn"),
    "flowgebd_ensemble": _flowgebd("ensemble"),
    "frame_difference_4fps_refined": frame_difference_4fps_refined,
    "clip_kts_1fps": clip_kts_1fps,
    "clip_local_similarity_1fps": clip_local_similarity_1fps,
    "egemma_kts_1fps": egemma_kts_1fps,
    "egemma_local_similarity_1fps": egemma_local_similarity_1fps,
    "egemma_window_change_1fps": egemma_window_change_1fps,
    "egemma_grouping_1fps": _egemma_tree("grouping"),
    "egemma_tree_1fps": _egemma_tree("tree"),
}
METHODS.update(PTT)        # portable-transition-tests methods on EmbeddingGemma features
METHODS.update(CLIP_PELT)  # budget-matched PELT on CLIP features
CLIP_METHODS = {m for m in METHODS if m.startswith("clip_")}
PTT_METHODS = set(PTT)
# Every method that needs the EmbeddingGemma encoder (egemma_* and the kit's ptt_*).
EGEMMA_METHODS = {m for m in METHODS if m.startswith(("egemma_", "ptt_"))}
DEFAULT_METHODS = [m for m in METHODS if m not in CLIP_METHODS | EGEMMA_METHODS]
