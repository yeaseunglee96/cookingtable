"""Frozen-feature noncausal temporal models. No encoder/provider dependencies."""
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

BRANCHES = {"difference": ("difference",), "embedding": ("embedding",),
            "fusion": ("difference", "embedding")}
MASK_VERSION = "closed-unknown-support-covered-v1"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def merged_coverage(segments):
    intervals = sorted((float(s["start_s"]), float(s["end_s"])) for s in segments)
    out = []
    for a, b in intervals:
        if not np.isfinite([a, b]).all() or b <= a:
            raise ValueError("invalid segment interval")
        if out and a <= out[-1][1] + 1e-9:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def interval_mask(support, meta):
    """Require entire feature support covered; unknown intervals are CLOSED."""
    valid = np.zeros(len(support), dtype=bool)
    for a, b in merged_coverage(meta["segments"]):
        valid |= (support[:, 0] >= a) & (support[:, 1] <= b)
    for a, b in meta["unknown_intervals_closed_s"]:
        valid &= ~((support[:, 0] <= b) & (support[:, 1] >= a))
    return valid


def eligible_boundaries(meta):
    times = np.asarray(meta["boundary_times_s"], dtype=np.float64)
    if not len(times):
        return times
    # Edges cannot be reference events, even if supplied by malformed input.
    keep = interval_mask(np.column_stack([times, times]), meta)
    keep &= (times > 0) & (times < meta["duration_s"])
    return np.unique(times[keep])


def soft_targets(timestamps, boundaries):
    y = np.zeros(len(timestamps), dtype=np.float32)
    for boundary in boundaries:
        y = np.maximum(y, np.maximum(0, 1 - np.abs(timestamps - boundary)).astype(np.float32))
    return y


def load_features(root, meta):
    path = (Path(root) / meta["feature_path"]).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError("feature path escapes experiment")
    with np.load(path, allow_pickle=False) as z:
        arrays = {k: z[k] for k in ("timestamps_s", "embedding", "difference", "embedding_valid",
                                   "difference_valid", "support_intervals_s")}
    t, support = arrays["timestamps_s"], arrays["support_intervals_s"]
    if t.dtype != np.float64 or t.ndim != 1 or not len(t) or not np.isfinite(t).all():
        raise ValueError("invalid timestamps")
    if np.any(np.diff(t) <= 0) or t[0] < 0 or t[-1] > meta["duration_s"]:
        raise ValueError("timestamps must increase within clip")
    if support.dtype != np.float64 or support.shape != (len(t), 2) or not np.isfinite(support).all():
        raise ValueError("invalid support")
    if np.any(support[:, 0] > t) or np.any(support[:, 1] < t) or np.any(support[:, 0] < 0) or np.any(support[:, 1] > meta["duration_s"]):
        raise ValueError("support must contain timestamp within clip")
    for key in ("embedding", "difference"):
        x, valid = arrays[key], arrays[key + "_valid"]
        if x.dtype != np.float32 or x.ndim != 2 or x.shape[0] != len(t):
            raise ValueError("invalid feature dimensions/dtype")
        if valid.dtype != bool or valid.shape != t.shape or not np.isfinite(x[valid]).all():
            raise ValueError("invalid feature validity")
        arrays[key] = np.where(valid[:, None], x, 0).astype(np.float32)
    arrays["supervision_valid"] = interval_mask(support, meta)
    arrays["targets"] = soft_targets(t, eligible_boundaries(meta))
    return arrays


def mode_mask(arrays, mode):
    # Fusion requires at least one observed branch; zero-filled missing branches carry mask channels.
    return arrays["supervision_valid"] & np.logical_or.reduce([arrays[k + "_valid"] for k in BRANCHES[mode]])


def fit_normalization(items):
    if not items or any(meta["split"] != "train" for meta, _ in items):
        raise ValueError("normalization accepts TRAIN clips only")
    result = {}
    for key in ("difference", "embedding"):
        observed = [a[key][a[key + "_valid"]].astype(np.float64) for _, a in items]
        n = sum(len(x) for x in observed)
        if not n:
            raise ValueError("no valid TRAIN observations")
        mean = sum(x.sum(0) for x in observed) / n
        variance = sum(((x - mean) ** 2).sum(0) for x in observed) / n
        result[key] = {"mean": mean.tolist(), "std": np.maximum(np.sqrt(variance), 1e-6).tolist(), "n": n}
    return result


def tensor_inputs(arrays, normalization, device):
    out = {}
    for key in ("difference", "embedding"):
        n = normalization[key]
        valid = arrays[key + "_valid"]
        x = (arrays[key] - np.asarray(n["mean"], np.float32)) / np.asarray(n["std"], np.float32)
        x = np.where(valid[:, None], x, 0)
        out[key] = torch.as_tensor(np.column_stack([x, valid]).T[None], dtype=torch.float32, device=device)
    return out


class TemporalBoundaryModel(nn.Module):
    def __init__(self, dimensions, mode, width=32, kernel=3, dilations=(1, 2, 4)):
        super().__init__()
        self.mode = mode
        self.adapters = nn.ModuleDict({k: nn.Conv1d(dimensions[k] + 1, width // 2, 1) for k in BRANCHES[mode]})
        self.mix = nn.Conv1d(len(self.adapters) * (width // 2), width, 1)
        self.layers = nn.ModuleList([nn.Conv1d(width, width, kernel, padding=d * (kernel // 2), dilation=d) for d in dilations])
        self.head = nn.Conv1d(width, 1, 1)

    def forward(self, inputs):
        x = torch.relu(self.mix(torch.cat([torch.relu(layer(inputs[k])) for k, layer in self.adapters.items()], dim=1)))
        for layer in self.layers:
            x = torch.relu(x + layer(x))
        return self.head(x)[0, 0]


def restore_checkpoint(path, device="cpu"):
    checkpoint = torch.load(path, map_location=device, weights_only=False)
    model = TemporalBoundaryModel(**checkpoint["config"]).to(device)
    model.load_state_dict(checkpoint["weights"])
    model.eval()
    return model, checkpoint
