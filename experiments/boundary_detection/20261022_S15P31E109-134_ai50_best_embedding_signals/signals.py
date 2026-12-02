"""Label-blind linear-kernel KTS and temporal signal construction."""
import numpy as np


def prefix_stats(e):
    e = np.asarray(e, np.float64)
    return np.vstack([np.zeros((1, e.shape[1])), e.cumsum(0)]), np.r_[0., (e * e).sum(1).cumsum()]


def segment_cost(p, q, a, b):
    # sum K_ii - sum K_ij / n; exact linear-kernel KTS scatter.
    v = p[b] - p[a]
    return np.maximum(0., q[b] - q[a] - np.sum(v * v, axis=-1) / (b - a))


def kts_cuts(e, counts, min_len=3):
    n = len(e); p, q = prefix_stats(e)
    max_k = min(max(counts, default=0), n // min_len - 1)
    if max_k < 1:
        return {k: [] for k in counts}
    cost = np.full((n + 1, n + 1), np.inf)
    for b in range(min_len, n + 1):
        a = np.arange(b - min_len + 1)
        cost[a, b] = segment_cost(p, q, a, b)
    dp = np.full((max_k + 2, n + 1), np.inf); dp[0, 0] = 0
    back = np.full(dp.shape, -1, np.int32)
    result = {}
    for s in range(1, max_k + 2):
        for b in range(s * min_len, n + 1):
            a = np.arange((s - 1) * min_len, b - min_len + 1)
            values = dp[s - 1, a] + cost[a, b]
            j = int(np.argmin(values)); dp[s, b] = values[j]; back[s, b] = a[j]
        if s - 1 in counts:
            b = n; cuts = []
            for ss in range(s, 0, -1):
                b = int(back[ss, b])
                if b > 0: cuts.append(b)
            result[s - 1] = sorted(cuts)
    return {k: result.get(min(k, max_k), []) for k in counts}


def kts_signals(e, times, duration, cfg):
    e = np.asarray(e, np.float64); n = len(e); p, q = prefix_stats(e)
    counts = [round(r * duration / 60) for r in cfg['kts_rates_per_minute']]
    cuts = kts_cuts(e, counts, cfg['kts_min_length_samples'])
    vote = np.zeros(n)
    for k in counts:
        if cuts[k]:
            distance = (times[:, None] - times[np.asarray(cuts[k])][None, :]) / cfg['kts_vote_sigma_s']
            vote += np.exp(-.5 * distance ** 2).max(1) / len(counts)
    gains = []
    for w in cfg['local_split_windows_s']:
        gain = np.zeros(n)
        for t in range(w, n - w + 1):
            # Split lies immediately BEFORE frame t; same convention as KTS cuts.
            gain[t] = max(0., (segment_cost(p, q, t-w, t+w) - segment_cost(p, q, t-w, t)
                              - segment_cost(p, q, t, t+w)) / (2*w))
        gains.append(gain)
    change = np.r_[0., np.maximum(0., 1 - (e[1:] * e[:-1]).sum(1))]
    matrix = np.stack([*gains, vote, change], axis=1).astype(np.float32)
    scale = np.percentile(gains[-1], 95) + 1e-8
    baseline = np.clip(.5 * vote + .5 * gains[-1] / scale, 0, 1).astype(np.float32)
    return matrix, baseline, {str(r): times[np.asarray(cuts[k], dtype=int)].tolist()
                              for r, k in zip(cfg['kts_rates_per_minute'], counts)}


def feature_channels(tcn, kts, arm):
    if arm == 'tcn_context': return tcn[:, None].astype(np.float32)
    if arm == 'kts_context': return kts.copy()
    if arm in ('fusion_point', 'fusion_context'): return np.column_stack([tcn, kts]).astype(np.float32)
    raise ValueError(arm)


def threshold_events(times, scores, duration, threshold, gap):
    idx = np.arange(1, len(scores)-1)
    idx = idx[(times[idx] > 0) & (times[idx] < duration) & (scores[idx] >= threshold)
              & (scores[idx] >= scores[idx-1]) & (scores[idx] > scores[idx+1])]
    rank = sorted(idx, key=lambda j: (-float(scores[j]), float(times[j])))
    selected = []
    for j in rank:
        if all(abs(times[j]-times[k]) >= gap for k in selected): selected.append(j)
    return np.sort(times[selected])
