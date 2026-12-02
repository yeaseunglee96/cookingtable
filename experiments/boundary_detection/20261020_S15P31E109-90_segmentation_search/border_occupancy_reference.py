"""Independent scalar components/geometry and SciPy morphology for cue audits."""
from collections import deque
import math
import cv2
import numpy as np
from scipy.ndimage import binary_opening, binary_closing


def independent_components(mask, margin_fraction=.05, minimum_area_fraction=.001):
    h, w = mask.shape
    margin = max(2, math.ceil(min(h, w)*margin_fraction))
    minimum = max(1, math.ceil(h*w*minimum_area_fraction))
    visited = set()
    selected = np.zeros_like(mask, bool)
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or (y, x) in visited:
                continue
            queue = deque([(y, x)])
            visited.add((y, x))
            component = []
            while queue:
                a, b = queue.popleft()
                component.append((a, b))
                for dy in [-1, 0, 1]:
                    for dx in [-1, 0, 1]:
                        c, d = a+dy, b+dx
                        if 0 <= c < h and 0 <= d < w and mask[c, d] and (c, d) not in visited:
                            visited.add((c, d));queue.append((c, d))
            if len(component) >= minimum and any(a < margin or b < margin or a >= h-margin or b >= w-margin for a, b in component):
                for a, b in component:
                    selected[a, b] = True
    return selected


def independent_features(frame, foreground):
    # Color conversion primitives are shared with the installed OpenCV library;
    # mask inequalities,morphology,component traversal and sums are separate.
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    ycc = cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb)
    masks = [(((hsv[:, :, 0] <= 25) | (hsv[:, :, 0] >= 170)) &
              (hsv[:, :, 1] >= 30) & (hsv[:, :, 2] >= 40)),
             ((ycc[:, :, 1] >= 133) & (ycc[:, :, 1] <= 173) &
              (ycc[:, :, 2] >= 77) & (ycc[:, :, 2] <= 127)), foreground]
    values = []
    h, w = frame.shape[:2]
    y0, y1, x0, x1 = int(.2*h), math.ceil(.8*h), int(.2*w), math.ceil(.8*w)
    for mask in masks:
        clean = binary_closing(binary_opening(mask, structure=np.ones((3, 3)), border_value=0),
                               structure=np.ones((3, 3)), border_value=0)
        selected = independent_components(clean)
        coordinates = list(zip(*np.nonzero(selected)))
        center_count = sum(y0 <= y < y1 and x0 <= x < x1 for y, x in coordinates)
        depth = math.fsum(min(x, w-1-x, y, h-1-y)/(min(h, w)/2) for y, x in coordinates)
        values.extend([int(np.count_nonzero(clean))/(h*w), len(coordinates)/(h*w),
                       center_count/((y1-y0)*(x1-x0)), depth/(h*w)])
    return np.asarray(values, np.float64)
