"""Existing peak controls plus absolute distance-ratio score floors.

An absolute score is a numerical exemplar/background comparison, not a
calibrated probability. No GT count or duration-scaled minimum is used.
"""
import math
import numpy as np
from scipy.signal import find_peaks
from search import select_peaks as legacy_select_peaks


def select_context_peaks(score,duration,distance_s,threshold):
    if not threshold.startswith('absolute_'):
        return legacy_select_peaks(score,duration,distance_s,threshold)
    floor=float(threshold.split('_',1)[1])
    if not math.isfinite(floor) or not 0<=floor<=1:raise ValueError('Absolute exemplar score floor must be within [0,1]')
    values=np.asarray(score,float)
    assert np.isfinite(values).all()
    peaks,_=find_peaks(values,height=floor,distance=max(1,round(distance_s*2)))
    times=peaks/2
    return times[(times>0)&(times<duration)]
