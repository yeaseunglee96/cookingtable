"""Independent convolution/order-statistic reference for occupancy change scores."""
from bisect import bisect_right
import math
import numpy as np


def reference_changes(values, fps, window_s, normalization):
    values = np.asarray(values, np.float64)
    n, channels = values.shape
    assert channels == 12 and normalization in ['fixed', 'q95']
    width = round(fps*window_s)
    assert width >= 1 and abs(width-fps*window_s) < 1e-9
    indices = np.arange(n)
    valid = np.array([width <= i and i+width <= n for i in range(n)], bool)
    signed = np.zeros((n, 12))
    if n >= 2*width:
        # np.convolve reverses this kernel: future mean minus past mean.
        kernel = np.array([1/width]*width+[-1/width]*width)
        for j in range(12):
            convolved = np.convolve(values[:, j], kernel, mode='valid')
            signed[width:n-width+1, j] = convolved
    scales = []
    for j in range(12):
        ordered = sorted(abs(float(signed[i, j])) for i in range(n) if valid[i])
        quantile = 0.
        if normalization == 'q95' and ordered:
            position = .95*(len(ordered)-1)
            lower, upper = math.floor(position), math.ceil(position)
            quantile = ordered[lower]+(position-lower)*(ordered[upper]-ordered[lower])
        scales.append(max(.005, quantile))
    raw = abs(signed)
    responses = raw/(raw+np.asarray(scales))
    color = (responses[:, 1]+responses[:, 2]+responses[:, 3]+
             responses[:, 5]+responses[:, 6]+responses[:, 7])/6
    background = (responses[:, 9]+responses[:, 10]+responses[:, 11])/3
    return dict(times=(indices-.5)/fps, valid=valid, signed_differences=signed,
                scale=np.asarray(scales), scores=dict(color_border=color,
                background_border=background, mixed_border=(color+background)/2))


def scalar_interpolation(knots, values, queries):
    assert len(knots) == len(values) and len(knots) and all(a < b for a, b in zip(knots, knots[1:]))
    output = []
    for query in queries:
        if query <= knots[0]:
            output.append(float(values[0]));continue
        if query >= knots[-1]:
            output.append(float(values[-1]));continue
        right = bisect_right(knots, query);left = right-1
        fraction = (query-knots[left])/(knots[right]-knots[left])
        output.append(math.fsum([(1-fraction)*float(values[left]), fraction*float(values[right])]))
    return np.asarray(output)
