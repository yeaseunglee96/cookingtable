"""공통: 경로, 정답(로보터블 시트·Dataset 개인 검수), 상태 클래스, 경계 평가."""
import csv
import glob
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UNIFIED = ROOT / "experiments/boundary_detection/20261020_s1bench_unified"
SHEETS = UNIFIED / "references/spreadsheet"
FEAT_UNIFIED = UNIFIED / "runs/20261019_unified/features"
CACHE = HERE / "cache"
sys.path.insert(0, str(UNIFIED))
from s1bench.evaluate import match  # noqa: E402  보고서와 같은 일대일 매칭

# 상태 클래스: 경계는 상태가 바뀌거나 같은 상태라도 새 행이 시작되는 시점
STATES = ["heat", "add", "stir", "flip", "still"]


def state_of(label):
    s = label.replace(" ", "")
    if re.search(r"투입|넣|부어|붓", s):
        return "add"
    if re.search(r"뒤집|흔들", s):
        return "flip"
    if re.search(r"저어|저으|젓|섞", s):
        return "stir"
    if re.search(r"불켜|불키|불끄|예열|가열|영상시작", s):
        return "heat"
    return "still"  # 볶기·끓이기·대기·식히기 등 손을 대지 않고 익히는 상태


def sheet_videos():
    """로보터블 시트 15편: video_id, 영상 경로, 길이, 구간 목록."""
    out = []
    for r in csv.DictReader((SHEETS / "manifest.csv").open(encoding="utf-8-sig")):
        oid = r["video_oid12"]
        path = glob.glob(str(ROOT / f"video/0. */*_{oid}/*_{oid}.mp4"))
        rows = [(float(x["start_s"]), float(x["end_s"]), x["label"])
                for x in csv.DictReader((SHEETS / r["labels_csv"]).open(encoding="utf-8-sig"))]
        out.append({"video_id": "sha256-" + oid, "oid12": oid, "sheet": r["sheet"], "dish": r["sheet"].rstrip(" 0123456789"),
                    "path": Path(path[0]), "duration_s": float(r["video_duration_s"]), "rows": rows})
    return out


def sheet_boundaries(rows):
    """보고서·시트 NOTES 규칙: 첫 행을 뺀 각 행의 시작 시각, 0초 제외, 중복 제거."""
    return sorted({round(s, 3) for s, _, _ in rows[1:] if s > 0})


def state_track(rows, n):
    """초 단위(0..n-1) 상태 인덱스. 겹치는 행은 뒤 행이 덮어쓴다."""
    y = np.full(n, STATES.index("still"), np.int64)
    for s, e, label in rows:
        a, b = int(np.floor(s)), int(np.floor(max(e, s))) + 1  # 시트 시각은 양 끝 포함 정수 초
        y[max(a, 0):min(b, n)] = STATES.index(state_of(label))
    return y


def dataset_boundaries(video_id):
    man = {r["video_id"]: r for r in csv.DictReader((ROOT / "Dataset/manifest.csv").open(encoding="utf-8"))}
    with (ROOT / man[video_id]["annotation_path"]).open(encoding="utf-8-sig") as f:
        iv = sorted((float(r["start_s"]), float(r["end_s"])) for r in csv.DictReader(f))
    return sorted({round(s, 3) for s, _ in iv[1:]})


def prf(gts, preds, tol):
    """영상별 일대일 매칭을 합산한 micro P/R/F1."""
    found = total = n = 0
    for g, p in zip(gts, preds):
        r = match(g, sorted(p), tol)
        found += r["found"]; total += r["total"]; n += len(p)
    p = found / n if n else 0.0
    r = found / total if total else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)
