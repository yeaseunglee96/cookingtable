"""AI100 클립 목록·정답·마스크. 정답(labels.ai.csv)은 references() 에서만 읽는다.

clips() 는 영상 경로·길이·묶음만 돌려주며 특징 추출과 후보 생성은 이것만 쓴다.
영상은 Git LFS 원본이 있는 메인 작업 트리(MEDIA_ROOT)에서 읽고, 목록·라벨·마스크는 이 브랜치의 파일을 쓴다.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
# v2(앞 120초)가 현재 설정. v1(config.yaml, 앞 300초)은 계산 시간 때문에 채점 전에 바꿨다(config_v2.yaml 머리 주석)
CONFIG = HERE / os.environ.get("AI100_CONFIG", "config_v2.yaml")
CFG = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
DATA = ROOT / "data/ai_training_100_20261021"
MEDIA_ROOT = Path(os.environ.get("AI100_MEDIA_ROOT", r"C:\Users\SSAFY\ssafy\S15P31E109")) / "data/ai_training_100_20261021"
CAP = float(CFG["data"]["cap_s"])


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def clips():
    """{key: dict(key, clip_sha256, cluster, path, duration_s, used_s)}. key = clip_sha256 앞 12자리."""
    m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    out = {}
    for c in m["clips"]:
        key = c["clip_sha256"][:12]
        assert key not in out, key
        out[key] = dict(key=key, clip_sha256=c["clip_sha256"], cluster=c["original_sha256"],
                        path=MEDIA_ROOT / c["video"], duration_s=float(c["duration_s"]),
                        used_s=min(float(c["duration_s"]), CAP))
    return out


def masks():
    """{key: [(a, b), ...]} 알 수 없음 구간(닫힌 구간). 300초에서 잘린 클립은 [CAP-1, CAP] 추가."""
    sup = json.loads((DATA / "boundary-supervision.json").read_text(encoding="utf-8-sig"))
    out = {}
    for c in sup["clips"]:
        iv = [tuple(x) for x in c["unknown_boundary_intervals_closed_s"]]
        if c["duration_s"] > CAP:
            iv.append((CAP - 1.0, CAP))
        out[c["clip_sha256"][:12]] = iv
    return out


def masked(t, iv):
    return any(a <= t <= b for a, b in iv)


def references():
    """채점 항목 목록: key, cluster, boundaries(마스크·300초 밖 제외), label_sha256."""
    sup = {c["clip_sha256"][:12]: c for c in
           json.loads((DATA / "boundary-supervision.json").read_text(encoding="utf-8-sig"))["clips"]}
    m = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    mk = masks()
    items = []
    for c in m["clips"]:
        key = c["clip_sha256"][:12]
        p = DATA / c["labels"]
        with open(p, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        starts = sorted({round(float(r["start_s"]), 3) for r in rows[1:]})
        cand = sorted({round(float(b["at_s"]), 3) for b in sup[key]["boundary_candidates"]})
        assert starts == cand, (key, "labels.ai.csv 구간 시작과 boundary_candidates 가 다름")
        used = min(float(c["duration_s"]), CAP)
        gt = [t for t in starts if 0 < t < used and not masked(t, mk[key])]
        items.append(dict(key=key, cluster=c["original_sha256"], boundaries=gt, all_boundaries=len(starts),
                          label_sha256=sha256(p)))
    return items
