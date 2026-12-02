"""Unfitted pruning of scored irregular candidates before the existing DP."""
import numpy as np
from scipy.signal import find_peaks, peak_prominences


RULES = ['all', 'peaks', 'prom025', 'prom050', 'episode_peak', 'episode_start']


def candidate_indices(times, scores, rule, floor):
    times = np.asarray(times, np.float64); values = np.asarray(scores, np.float64)
    assert times.ndim == values.ndim == 1 and len(times) == len(values)
    assert np.isfinite(times).all() and np.isfinite(values).all()
    assert np.all(np.diff(times) > 0)
    assert rule in RULES and np.isfinite(floor) and 0 <= floor <= 1
    positive = values > floor
    if rule == 'all': return np.flatnonzero(positive)
    if len(times) < 3: return np.array([], dtype=int)
    peaks, properties = find_peaks(values, plateau_size=(1, None))
    if not len(peaks): return np.array([], dtype=int)
    prominence = peak_prominences(values, peaks)[0]
    # A plateau's midpoint is defined in time,not by irregular candidate count.
    chosen = []
    for left, right in zip(properties['left_edges'], properties['right_edges']):
        middle = (times[left]+times[right])/2
        chosen.append(int(left+np.argmin(abs(times[left:right+1]-middle))))
    chosen = np.asarray(chosen, int)
    minimum = .025 if rule == 'prom025' else .05 if rule == 'prom050' else 0.
    chosen = chosen[positive[chosen] & (prominence >= minimum-1e-12)]
    if rule in ['peaks', 'prom025', 'prom050'] or not len(chosen): return chosen
    starts = np.flatnonzero(positive & np.r_[True, ~positive[:-1]])
    labels = np.cumsum(positive & np.r_[True, ~positive[:-1]])-1
    # These are contiguous positive runs in candidate order,not verified actions.
    # No assumption is made about unobserved native scores between sparse anchors.
    result = []
    for component in sorted(set(labels[chosen])):
        members = chosen[labels[chosen] == component]
        if rule == 'episode_peak':
            result.append(min(members, key=lambda index: (-values[index], times[index])))
        else:
            start = int(starts[component])
            # A run already active at the first candidate has no observed onset.
            if start > 0: result.append(start)
    result = np.asarray(sorted(result), dtype=int)
    assert np.all(positive[result]) and len(result) == len(set(result))
    return result
