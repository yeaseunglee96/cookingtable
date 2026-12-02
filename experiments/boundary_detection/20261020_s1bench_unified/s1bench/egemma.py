"""EmbeddingGemma-2 frame embeddings via Robotable's own encoder.

Uses robotable_videotree.encoder.EmbeddingGemma2 with the project-local model
cache (Robotable/.cache/huggingface), frame-only input, 768-d, and a
280-token image cap. Needs transformers>=5 / sentence-transformers>=6, i.e.
Robotable/.venv-gpu. Features are cached per video under s1_methods/cache/.
"""
from __future__ import annotations

import os
import sys
import numpy as np

from .paths import CACHE, ROBOTABLE

IMAGE_TOKENS = 280
# Input variant. "roi": 1 fps caption-free ROI crop of the 320x180 decode (the
# first s1bench runs). "full": full frame at native resolution, as the kit and
# robotable embedding runs fed EmbeddingGemma. DTYPE "float32" matches the kit
# (its cooking embeddings were FP32); "auto" picks bf16 on GPUs that support it.
INPUT = os.environ.get("S1_EGEMMA_INPUT", "roi")
DTYPE = os.environ.get("S1_EGEMMA_DTYPE", "auto")
TAG = f"egemma2_{IMAGE_TOKENS}tok_{INPUT}_1fps" + ("_fp32" if DTYPE == "float32" else "")


def lazy_loader(image_tokens=IMAGE_TOKENS, batch_size=16):
    state = {}

    def load():
        if "enc" not in state:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            if str(ROBOTABLE) not in sys.path:
                sys.path.insert(0, str(ROBOTABLE))
            import torch
            from robotable_videotree.encoder import EmbeddingGemma2
            original = torch.cuda.is_bf16_supported
            if DTYPE == "float32":  # the encoder picks bf16 whenever the GPU supports it
                torch.cuda.is_bf16_supported = lambda *a, **k: False
            try:
                state["enc"] = EmbeddingGemma2(batch_size=batch_size, image_tokens=image_tokens,
                                               cache_dir=str(ROBOTABLE / ".cache" / "huggingface"),
                                               progress=False)
            finally:
                torch.cuda.is_bf16_supported = original
        return state["enc"]
    return load


def _full_frames(sample, n, batch=16):
    """Yield RGB batches of full native-resolution frames at 1 fps (no crop, no resize)."""
    import subprocess
    from .video import ffmpeg
    w, h = sample.width, sample.height
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-threads", "2", "-i", str(sample.video),
           # Same samples as the ROI path (every 4th frame of the fps=4 stream), so the
           # last partial second is kept exactly as for every other 1 fps method.
           "-an", "-sn", "-vf", "fps=4,select=not(mod(n\,4))", "-fps_mode", "passthrough",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**7)
    size, got, buf = w * h * 3, 0, []
    try:
        while got < n:
            raw = proc.stdout.read(size)
            if len(raw) != size:
                break
            buf.append(np.frombuffer(raw, np.uint8).reshape(h, w, 3))
            got += 1
            if len(buf) == batch:
                yield buf
                buf = []
        if buf:
            yield buf
    finally:
        proc.kill()
        proc.wait()
    if got != n:
        raise RuntimeError(f"full-frame decode gave {got} frames, expected {n} ({sample.video_id})")


def features(ctx, loader, n, roi_frames):
    """Return (n, 768) float64 features, cached as NPZ keyed by video, input variant and dtype.

    ``roi_frames`` is a callable returning the 1 fps RGB ROI crops; only INPUT="roi" uses it.
    """
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{ctx.sample.video_id}.{TAG}.npz"
    if path.exists():
        with np.load(path, allow_pickle=False) as data:
            if len(data["frames"]) == n:
                return data["frames"].astype(np.float64)
    enc = loader()
    if INPUT == "full":
        values = np.concatenate([enc.images(b) for b in _full_frames(ctx.sample, n)])
    elif INPUT == "roi":
        values = enc.images(roi_frames())
    else:
        raise ValueError(f"S1_EGEMMA_INPUT={INPUT}")
    np.savez(path, frames=values.astype(np.float32),
             timestamps=np.arange(len(values), dtype=np.float32),
             vision_token_cap=IMAGE_TOKENS, revision=enc.metadata["revision"],
             dtype=enc.metadata["dtype"], input=INPUT)
    return values.astype(np.float64)


def videotree_detect(feats, k, method):
    """robotable_videotree.tree.detect with the benchmark's 3 s gap and budget k."""
    if str(ROBOTABLE) not in sys.path:
        sys.path.insert(0, str(ROBOTABLE))
    from robotable_videotree.tree import detect
    if k < 1:
        return []
    out = detect({"embeddings": feats.astype(np.float32), "timestamps": np.arange(len(feats), dtype=float)},
                 method=method, budget=k, window=3, min_gap_seconds=3, threshold=1e-9)
    return sorted(round(c["timestamp_seconds"], 3) for c in out["candidates"])
