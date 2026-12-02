"""Scalar references kept separate from W61 production transforms."""
import bisect
import math
import numpy as np
from probe_local_score_prominence_math import scalar as scalar_prominence


def scalar_rank5(times, scores):
    times, scores = list(map(float, times)), list(map(float, scores))
    samples = []
    for k in range(math.ceil(times[0]*4), math.floor(times[-1]*4)+1):
        t = k/4
        j = bisect.bisect_right(times, t)-1
        if j == len(times)-1:
            value = scores[j]
        else:
            slope = (scores[j+1]-scores[j])/(times[j+1]-times[j])
            value = slope*(t-times[j])+scores[j]
        samples.append((t, value))
    result = []
    for t, score in zip(times, scores):
        values = [v for x, v in samples if t-5 <= x <= t+5]
        assert values
        result.append((sum(v < score for v in values)+.5*sum(v == score for v in values))/len(values))
    return np.asarray(result)


def independent_transform(times, values, duration, method):
    if method == 'raw':
        return np.asarray(values, dtype=float).copy()
    if method == 'rank5':
        return scalar_rank5(times, values)
    assert method in ['prominence2', 'prominence5', 'prominence10']
    return scalar_prominence(list(times), list(values), duration, float(method.removeprefix('prominence')))[0]
