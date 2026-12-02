"""Dataset/manifest.csv loading for the S15P31E109 benchmark tree.

Labels are only returned by ``load_boundaries``; prediction code receives
``Sample`` objects that carry no label content.
"""
from __future__ import annotations

import csv
import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .paths import default_dataset_repo

LFS_PREFIX = b"version https://git-lfs.github.com/spec/v1"
DEFAULT_REPO = default_dataset_repo()


@dataclass(frozen=True)
class Sample:
    video_id: str
    oid: str
    video: Path
    annotation: Path
    annotation_sha256: str
    dish: str
    duration_s: float
    width: int
    height: int
    fps: float
    source_group: str

    @property
    def portrait(self) -> bool:
        return self.height > self.width

    def is_lfs_pointer(self) -> bool:
        with self.video.open("rb") as stream:
            return stream.read(len(LFS_PREFIX)) == LFS_PREFIX


def load_manifest(repo: Path = DEFAULT_REPO) -> list[Sample]:
    """Read Dataset/manifest.csv; all paths are relative to the repository root."""
    with (repo / "Dataset" / "manifest.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    return [Sample(video_id=r["video_id"], oid=r["oid"], video=repo / r["path"],
                   annotation=repo / r["annotation_path"],
                   annotation_sha256=r["annotation_sha256"], dish=r["dish"],
                   duration_s=float(r["duration_s"]), width=int(r["width"]),
                   height=int(r["height"]), fps=float(r["fps"]),
                   source_group=r["source_group"])
            for r in rows]


def repo_commit(repo: Path = DEFAULT_REPO) -> str | None:
    try:
        return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                       text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def load_intervals(sample: Sample) -> list[tuple[float, float, str]]:
    data = sample.annotation.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sample.annotation_sha256:
        raise RuntimeError(f"annotation hash mismatch for {sample.video_id}: {digest}")
    rows = csv.DictReader(data.decode("utf-8-sig").splitlines())
    return [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in rows]


def load_boundaries(sample: Sample, mode: str = "starts") -> list[float]:
    """Ground-truth transition times in seconds.

    ``starts-distinct`` matches the weekend run.py rule (same-label splits dropped).
    ``starts`` follows the archived labeled benchmark: every interval start
    except the first interval's (``rows[1:]``). ``starts+ends`` also adds an
    interval end when an unlabeled gap follows it (end != next start) and it
    lies inside the clip.
    """
    intervals = sorted(load_intervals(sample))
    points = {round(s, 3) for s, _, _ in intervals[1:]}
    if mode == "starts-distinct":
        # run.py (20261016 weekend) rule: drop starts whose label repeats the previous one.
        return sorted({round(b[0], 3) for a, b in zip(intervals, intervals[1:])
                       if a[2].strip().casefold() != b[2].strip().casefold()})
    if mode == "starts+ends":
        for (s, e, _), nxt in zip(intervals, intervals[1:] + [None]):
            if (nxt is None or abs(nxt[0] - e) > 1e-6) and e < sample.duration_s - 0.5:
                points.add(round(e, 3))
    elif mode != "starts":
        raise ValueError(mode)
    return sorted(points)
