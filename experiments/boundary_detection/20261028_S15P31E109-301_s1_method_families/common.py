"""공통: 경로, 평가 자료(A Dataset 16편 · B 로보터블 시트 15편), s1bench 함수 재사용.

라벨은 load_boundaries / load_intervals 에서만 읽는다. 특징 추출(extract.py)과 후보 생성(methods.py)은
videos() 의 영상 경로·길이만 받는다.
"""
from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
S1B = ROOT / "experiments/boundary_detection/20261020_s1bench_unified"
sys.path.append(str(S1B))  # 뒤에 붙여 이 폴더의 run.py 가 가려지지 않게 한다

from s1bench.evaluate import match  # noqa: E402,F401
from s1bench.methods import kts_boundaries, ranked_peaks  # noqa: E402,F401

CACHE = HERE / "cache"
SHEET = S1B / "references/spreadsheet"
S1B_CANDIDATES = S1B / "runs/20261019_unified/candidates"
RATES = (2, 4, 8)


def budget_counts(duration_s):
    return {str(r): round(r * duration_s / 60) for r in RATES}


def _read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def videos():
    """영상 단위 목록(라벨 내용 없음). key = OID 앞 12자리."""
    out = {}
    for r in _read_csv(ROOT / "Dataset/manifest.csv"):
        key = r["oid"].split(":")[1][:12]
        out[key] = dict(key=key, path=ROOT / r["path"], duration_s=float(r["duration_s"]),
                        width=int(r["width"]), height=int(r["height"]), video_id=r["video_id"])
    for r in _read_csv(SHEET / "manifest.csv"):
        key = r["video_oid12"]
        if key in out:
            continue
        hits = [p for p in (ROOT / "video").rglob(f"*{key}*.mp4") if p.stat().st_size > 10000]
        if not hits:
            raise FileNotFoundError(key)
        out[key] = dict(key=key, path=hits[0], duration_s=float(r["video_duration_s"]),
                        width=None, height=None, video_id=f"sha256-{key}")
    return out


def load_intervals(path):
    rows = _read_csv(path)
    return sorted((float(r["start_s"]), float(r["end_s"]), r["label"]) for r in rows)


def _starts(intervals, duration):
    pts = {round(s, 3) for s, _, _ in intervals[1:] if 0 < s < duration}
    return sorted(pts)


def benchmarks():
    """{"A": [...], "B": [...]} 각 항목: key, cluster, boundaries, intervals, label_sha256."""
    vids = videos()
    a = []
    for r in _read_csv(ROOT / "Dataset/manifest.csv"):
        key = r["oid"].split(":")[1][:12]
        iv = load_intervals(ROOT / r["annotation_path"])
        a.append(dict(key=key, cluster=r["source_group"], intervals=iv,
                      boundaries=_starts(iv, vids[key]["duration_s"] + 1),
                      label_sha256=hashlib.sha256((ROOT / r["annotation_path"]).read_bytes()).hexdigest()))
    b = []
    for r in _read_csv(SHEET / "manifest.csv"):
        key = r["video_oid12"]
        p = SHEET / r["labels_csv"]
        iv = load_intervals(p)
        dish = r["sheet"].rstrip("0123456789 ").strip()
        b.append(dict(key=key, cluster=dish, intervals=iv,
                      boundaries=_starts(iv, vids[key]["duration_s"] + 1),
                      label_sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    return {"A": a, "B": b}
