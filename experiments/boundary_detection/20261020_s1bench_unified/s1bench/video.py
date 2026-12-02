"""ffmpeg decoding with the archived caption-free central cooking ROI.

The archive resized every (landscape) video to 320x180 and cropped
(26, 14, 275, 169). Here the ROI is kept as the same fractions of the frame,
and portrait videos are decoded at 180x320, so landscape inputs are
byte-identical to the archived pipeline.
"""
from __future__ import annotations

import os
import shutil
import subprocess

import numpy as np

ROI_FRAC = (26 / 320, 14 / 180, 275 / 320, 169 / 180)


def ffmpeg() -> str:
    exe = os.environ.get("S1_FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found; set S1_FFMPEG")
    return exe


def geometry(sample):
    w, h = (180, 320) if sample.portrait else (320, 180)
    x1, y1, x2, y2 = ROI_FRAC
    roi = (round(x1 * w), round(y1 * h), round(x2 * w), round(y2 * h))
    return (w, h), roi


def stream_frames(sample, fps=None):
    """Yield (time_s, BGR ROI crop). ``fps=None`` decodes every native frame."""
    (w, h), (x1, y1, x2, y2) = geometry(sample)
    vf = f"scale={w}:{h}" if fps is None else f"fps={fps},scale={w}:{h}"
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(sample.video), "-an", "-sn", "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    size = w * h * 3
    rate = fps or sample.fps
    i, finished = 0, False
    try:
        while True:
            buf = proc.stdout.read(size)
            if not buf:
                finished = True
                break
            if len(buf) != size:
                raise RuntimeError(f"partial ffmpeg frame: {len(buf)} bytes")
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            yield i / rate, frame[y1:y2, x1:x2]
            i += 1
    finally:
        if not finished:
            proc.kill()  # consumer stopped early; not an error
        err = proc.stderr.read().decode("utf-8", errors="replace")
        code = proc.wait()
    if finished and code != 0:
        raise RuntimeError(f"ffmpeg failed on {sample.video}: {err}")


def decode(sample, fps):
    return [crop.copy() for _, crop in stream_frames(sample, fps)]
