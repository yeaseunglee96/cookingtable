"""Independent scalar plateau/prominence and candidate-run eligibility checks."""
import numpy as np


def independent_candidates(times, scores, rule, floor):
    x, y = list(times), list(scores); n = len(y)
    if rule == 'all': return np.asarray([i for i in range(n) if y[i] > floor], int)
    peaks = []; i = 1
    while i < n-1:
        left = i; right = i
        while right+1 < n and y[right+1] == y[left]: right += 1
        if y[left] > y[left-1] and right < n-1 and y[right] > y[right+1]:
            middle = (x[left]+x[right])/2
            center = min(range(left, right+1), key=lambda j: (abs(x[j]-middle), x[j]))
            low_left = low_right = y[left]
            j = left-1
            while j >= 0 and y[j] <= y[left]: low_left = min(low_left, y[j]); j -= 1
            j = right+1
            while j < n and y[j] <= y[left]: low_right = min(low_right, y[j]); j += 1
            prominence = y[left]-max(low_left, low_right)
            minimum = .025 if rule == 'prom025' else .05 if rule == 'prom050' else 0.
            if y[center] > floor and prominence >= minimum-1e-12: peaks.append(center)
        i = right+1
    if rule in ['peaks', 'prom025', 'prom050']: return np.asarray(peaks, int)
    chosen = []; start = 0
    while start < n:
        if y[start] <= floor: start += 1; continue
        end = start
        while end+1 < n and y[end+1] > floor: end += 1
        members = [p for p in peaks if start <= p <= end]
        if members:
            if rule == 'episode_peak': chosen.append(min(members, key=lambda j: (-y[j], x[j])))
            elif start > 0: chosen.append(start)
        start = end+1
    return np.asarray(chosen, int)
