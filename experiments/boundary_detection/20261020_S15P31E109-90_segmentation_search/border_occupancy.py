"""Unfitted color/background masks and border-connected occupancy geometry."""
import math
import cv2
import numpy as np

FAMILIES = ['warm', 'chroma_box', 'background_difference']
STATISTICS = ['area', 'border_area', 'border_center', 'border_depth']
CHANNELS = [family+'_'+stat for family in FAMILIES for stat in STATISTICS]


def mask_families(frame, background, fps=4, background_seconds=16):
    assert frame.dtype == np.uint8 and frame.ndim == 3 and frame.shape[2] == 3
    assert fps > 0 and background_seconds > 0
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    chroma = cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float64)
    warm = ((hsv[:, :, 0] <= 25) | (hsv[:, :, 0] >= 170)) & (hsv[:, :, 1] >= 30) & (hsv[:, :, 2] >= 40)
    box = ((chroma[:, :, 1] >= 133) & (chroma[:, :, 1] <= 173) &
           (chroma[:, :, 2] >= 77) & (chroma[:, :, 2] <= 127))
    if background is None:
        foreground = np.zeros(gray.shape, bool)
        following = gray.copy()
    else:
        assert background.shape == gray.shape and np.isfinite(background).all()
        foreground = abs(gray-background) > 20
        alpha = 1-math.exp(-1/(fps*background_seconds))
        following = (1-alpha)*background+alpha*gray
    return [warm, box, foreground], following


def morphology(mask):
    assert mask.ndim == 2
    kernel = np.ones((3, 3), np.uint8)
    opened = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, kernel,
                             borderType=cv2.BORDER_CONSTANT, borderValue=0)
    closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel,
                             borderType=cv2.BORDER_CONSTANT, borderValue=0)
    return closed.astype(bool)


def border_components(mask, margin_fraction=.05, minimum_area_fraction=.001):
    assert mask.ndim == 2 and min(mask.shape) > 0
    assert 0 < margin_fraction <= .5 and 0 <= minimum_area_fraction <= 1
    h, w = mask.shape
    margin = max(2, math.ceil(min(h, w)*margin_fraction))
    minimum = max(1, math.ceil(h*w*minimum_area_fraction))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    border_ids = np.unique(np.concatenate([labels[:margin].ravel(), labels[-margin:].ravel(),
                                          labels[:, :margin].ravel(), labels[:, -margin:].ravel()]))
    eligible = np.zeros(count, bool)
    for index in border_ids:
        if index > 0 and stats[index, cv2.CC_STAT_AREA] >= minimum:
            eligible[index] = True
    return eligible[labels]


def geometry(mask, selected):
    assert mask.ndim == 2 and selected.shape == mask.shape and np.all(~selected | mask)
    h, w = mask.shape
    y0, y1 = int(.2*h), math.ceil(.8*h)
    x0, x1 = int(.2*w), math.ceil(.8*w)
    yy, xx = np.mgrid[:h, :w]
    depth = np.minimum.reduce([xx, w-1-xx, yy, h-1-yy])/(min(h, w)/2)
    values = np.array([mask.mean(), selected.mean(), selected[y0:y1, x0:x1].mean(),
                       np.mean(selected*depth)], np.float64)
    assert np.isfinite(values).all() and np.all((values >= 0) & (values <= 1))
    return values


def describe(frame, background, fps=4, background_seconds=16):
    masks, following = mask_families(frame, background, fps, background_seconds)
    cleaned = [morphology(mask) for mask in masks]
    selected = [border_components(mask) for mask in cleaned]
    features = np.concatenate([geometry(mask, chosen) for mask, chosen in zip(cleaned, selected)]).astype(np.float32)
    assert features.shape == (12,)
    return features, following
