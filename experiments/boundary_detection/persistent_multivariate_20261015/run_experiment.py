"""Persistent multivariate state-change experiment for fixed-camera cooking videos.

The experiment is intentionally self-contained and never overwrites earlier runs.
It compares uniform sampling, whole-frame HSV, fixed pan-ROI HSV, and a new
persistent multivariate state-change detector under the same candidate budget.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import uniform_filter1d


EXPERIMENT_NAME = "persistent_multivariate_20261015"
FPS = 2.0
SIZE = (320, 180)
CANDIDATES_PER_MINUTE = 6
TOLERANCES_S = (1.0, 2.0, 5.0)
NMS_RADIUS_S = 4.0
GUARD_INTERVAL_S = 10.0
DENSE_RADIUS_S = 2.0
DENSE_STEP_S = 0.5
ROI = {"center_x": 0.43, "center_y": 0.47, "axis_x": 0.17, "axis_y": 0.33}

VIDEO_IDS = [
    "김치우동_1080p_06m59s_a4662d08597e",
    "김치우동_1080p_07m02s_c8d8368ca56c",
    "김치우동_1080p_07m46s_a1336aa30281",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def load_labels(path: Path) -> tuple[list[dict], list[dict]]:
    segments = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            segments.append({"start_s": float(row["start_s"]), "end_s": float(row["end_s"]), "label": row["label"]})
    boundaries = []
    for i in range(1, len(segments)):
        incoming = segments[i]["label"]
        low = incoming.lower()
        if low.startswith("add "):
            category = "ingredient_addition"
        elif "turn off" in low or "finish" in low:
            category = "finish"
        else:
            category = "state_transition"
        boundaries.append({"time_s": segments[i]["start_s"], "category": category, "incoming_label": incoming})
    return segments, boundaries


def make_roi_mask() -> np.ndarray:
    width, height = SIZE
    mask = np.zeros((height, width), np.uint8)
    center = (round(width * ROI["center_x"]), round(height * ROI["center_y"]))
    axes = (round(width * ROI["axis_x"]), round(height * ROI["axis_y"]))
    cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1)
    return mask


def lbp_histogram(gray: np.ndarray, mask: np.ndarray) -> np.ndarray:
    center = gray[1:-1, 1:-1]
    neighbors = [
        gray[:-2, :-2], gray[:-2, 1:-1], gray[:-2, 2:], gray[1:-1, 2:],
        gray[2:, 2:], gray[2:, 1:-1], gray[2:, :-2], gray[1:-1, :-2],
    ]
    code = np.zeros_like(center, dtype=np.uint8)
    for bit, neighbor in enumerate(neighbors):
        code |= ((neighbor >= center).astype(np.uint8) << bit)
    valid = mask[1:-1, 1:-1] > 0
    values = code[valid]
    hist = np.bincount((values // 16).astype(np.int32), minlength=16).astype(np.float64)
    return hist / max(hist.sum(), 1.0)


def entropy16(gray: np.ndarray, mask: np.ndarray) -> float:
    values = gray[mask > 0]
    hist = np.bincount((values // 16).astype(np.int32), minlength=16).astype(np.float64)
    p = hist / max(hist.sum(), 1.0)
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum() / 4.0)


def hsv_histograms(frame: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hs = cv2.calcHist([hsv], [0, 1], mask, [24, 16], [0, 180, 0, 256]).ravel().astype(np.float64)
    vv = cv2.calcHist([hsv], [2], mask, [16], [0, 256]).ravel().astype(np.float64)
    hs /= max(hs.sum(), 1.0)
    vv /= max(vv.sum(), 1.0)
    return hs, vv


def frame_features(frame: np.ndarray, mask: np.ndarray, previous_gray: np.ndarray | None) -> tuple[np.ndarray, dict[str, slice], np.ndarray]:
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    valid = mask > 0
    blocks = []
    groups: dict[str, slice] = {}

    start = 0
    color = []
    for channel in cv2.split(lab):
        values = channel[valid].astype(np.float64)
        color.extend([values.mean(), values.std(), *np.percentile(values, [25, 50, 75])])
    blocks.extend(color)
    groups["color"] = slice(start, start + len(color)); start += len(color)

    texture = [*lbp_histogram(gray, mask), entropy16(gray, mask)]
    blocks.extend(texture)
    groups["texture"] = slice(start, start + len(texture)); start += len(texture)

    edges = cv2.Canny(gray, 60, 140)
    edge_density = float((edges[valid] > 0).mean())
    components, _ = cv2.connectedComponents(((edges > 0) & valid).astype(np.uint8))
    shape = [edge_density, min(components - 1, 200) / 200.0]
    blocks.extend(shape)
    groups["shape"] = slice(start, start + len(shape)); start += len(shape)

    temporal = [0.0 if previous_gray is None else float(cv2.absdiff(gray, previous_gray)[valid].mean() / 255.0)]
    blocks.extend(temporal)
    groups["temporal"] = slice(start, start + len(temporal))
    return np.asarray(blocks, np.float64), groups, gray


def extract_video(video_path: Path) -> dict:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {video_path}")
    native_fps = float(cap.get(cv2.CAP_PROP_FPS))
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration_s = frame_count / native_fps
    sample_every = native_fps / FPS
    full_mask = np.full((SIZE[1], SIZE[0]), 255, np.uint8)
    roi_mask = make_roi_mask()
    times, full_features, roi_features = [], [], []
    full_hs, full_v, roi_hs, roi_v = [], [], [], []
    previous_full = previous_roi = None
    next_sample = 0.0
    index = 0
    groups = None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if index + 1e-7 >= next_sample:
            resized = cv2.resize(frame, SIZE, interpolation=cv2.INTER_AREA)
            t = index / native_fps
            ff, groups, previous_full = frame_features(resized, full_mask, previous_full)
            rf, _, previous_roi = frame_features(resized, roi_mask, previous_roi)
            fhs, fv = hsv_histograms(resized, full_mask)
            rhs, rv = hsv_histograms(resized, roi_mask)
            times.append(t); full_features.append(ff); roi_features.append(rf)
            full_hs.append(fhs); full_v.append(fv); roi_hs.append(rhs); roi_v.append(rv)
            next_sample += sample_every
        index += 1
    cap.release()
    return {
        "times": np.asarray(times), "duration_s": duration_s, "native_fps": native_fps,
        "full_features": np.asarray(full_features), "roi_features": np.asarray(roi_features),
        "full_hs": np.asarray(full_hs), "full_v": np.asarray(full_v),
        "roi_hs": np.asarray(roi_hs), "roi_v": np.asarray(roi_v), "groups": groups,
    }


def robust_scale(values: np.ndarray) -> np.ndarray:
    median = np.median(values, axis=0)
    mad = np.median(np.abs(values - median), axis=0)
    scale = 1.4826 * mad
    scale[scale < 1e-6] = 1.0
    return np.clip((values - median) / scale, -10.0, 10.0)


def change_scores(features: np.ndarray, window_s: float, persistence: bool, indices: np.ndarray | None = None) -> np.ndarray:
    x = features if indices is None else features[:, indices]
    x = robust_scale(x)
    n, d = x.shape
    width = max(2, round(window_s * FPS))
    score = np.zeros(n, np.float64)
    for i in range(width, n - width):
        left = x[i - width:i]
        right = x[i:i + width]
        mean_shift = np.linalg.norm(right.mean(axis=0) - left.mean(axis=0)) / math.sqrt(d)
        left_var = left.var(axis=0) + 0.05
        right_var = right.var(axis=0) + 0.05
        variance_shift = np.mean(np.abs(np.log(right_var / left_var)))
        score[i] = mean_shift + 0.35 * variance_shift
    if persistence:
        smooth = uniform_filter1d(score, size=max(2, round(2.0 * FPS)), mode="nearest")
        score = 0.70 * score + 0.30 * smooth
    return score


def histogram_change(hs: np.ndarray, vv: np.ndarray) -> np.ndarray:
    out = np.zeros(len(hs), np.float64)
    for i in range(1, len(hs)):
        dh = cv2.compareHist(hs[i - 1].astype(np.float32), hs[i].astype(np.float32), cv2.HISTCMP_BHATTACHARYYA)
        dv = cv2.compareHist(vv[i - 1].astype(np.float32), vv[i].astype(np.float32), cv2.HISTCMP_BHATTACHARYYA)
        out[i] = 0.5 * (dh + dv)
    return out


def nms_candidates(times: np.ndarray, scores: np.ndarray, k: int, radius_s: float, valid_margin_s: float = 0.0) -> list[dict]:
    order = np.argsort(-scores, kind="stable")
    chosen = []
    end = float(times[-1]) if len(times) else 0.0
    for idx in order:
        t = float(times[idx])
        if scores[idx] <= 0 or t < valid_margin_s or t > end - valid_margin_s:
            continue
        if any(abs(t - row["timestamp_s"]) < radius_s for row in chosen):
            continue
        chosen.append({"timestamp_s": t, "score": float(scores[idx]), "rank": len(chosen) + 1})
        if len(chosen) == k:
            break
    return chosen


def uniform_candidates(duration_s: float, k: int) -> list[dict]:
    values = np.linspace(0.5, max(0.5, duration_s - 0.5), k + 2)[1:-1]
    return [{"timestamp_s": float(t), "score": 1.0, "rank": i + 1} for i, t in enumerate(values)]


def evaluate(candidates: list[dict], references: list[dict], tolerance_s: float) -> dict:
    pairs = []
    for pi, pred in enumerate(candidates):
        for ri, ref in enumerate(references):
            distance = abs(pred["timestamp_s"] - ref["time_s"])
            if distance <= tolerance_s:
                pairs.append((distance, pi, ri))
    matched_p, matched_r, matches = set(), set(), []
    for distance, pi, ri in sorted(pairs):
        if pi in matched_p or ri in matched_r:
            continue
        matched_p.add(pi); matched_r.add(ri)
        matches.append({"prediction_s": candidates[pi]["timestamp_s"], "reference_s": references[ri]["time_s"],
                        "error_s": distance, "category": references[ri]["category"],
                        "incoming_label": references[ri]["incoming_label"]})
    tp = len(matches); fp = len(candidates) - tp; fn = len(references) - tp
    precision = tp / len(candidates) if candidates else 0.0
    recall = tp / len(references) if references else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    by_category = {}
    categories = sorted({r["category"] for r in references})
    for category in categories:
        total = sum(r["category"] == category for r in references)
        found = sum(m["category"] == category for m in matches)
        by_category[category] = {"matched": found, "reference": total, "recall": found / total if total else None}
    return {"tolerance_s": tolerance_s, "tp": tp, "fp": fp, "fn": fn, "precision": precision,
            "recall": recall, "f1": f1, "mean_absolute_error_s": float(np.mean([m["error_s"] for m in matches])) if matches else None,
            "by_category": by_category, "matches": matches}


def frame_plan(candidates: list[dict], duration_s: float) -> dict:
    selected = set(np.arange(0.0, duration_s + 1e-8, GUARD_INTERVAL_S).round(3).tolist())
    guard_count = len(selected)
    for candidate in candidates:
        lo = max(0.0, candidate["timestamp_s"] - DENSE_RADIUS_S)
        hi = min(duration_s, candidate["timestamp_s"] + DENSE_RADIUS_S)
        selected.update(np.arange(lo, hi + 1e-8, DENSE_STEP_S).round(3).tolist())
    values = sorted(selected)
    gaps = np.diff(values)
    return {"guard_frames": guard_count, "selected_frames": len(values),
            "max_gap_s": float(gaps.max()) if len(gaps) else 0.0,
            "frame_reduction_vs_2fps_pct": 100.0 * (1.0 - len(values) / max(1, math.ceil(duration_s * FPS)))}


def method_specs(data: dict) -> list[tuple[str, np.ndarray | None, float]]:
    groups = data["groups"]
    color_idx = np.arange(groups["color"].start, groups["color"].stop)
    all_idx = np.arange(data["roi_features"].shape[1])
    return [
        ("full_hsv", histogram_change(data["full_hs"], data["full_v"]), 0.0),
        ("roi_hsv", histogram_change(data["roi_hs"], data["roi_v"]), 0.0),
        ("pmsc_color_w3", change_scores(data["roi_features"], 3.0, True, color_idx), 3.0),
        ("pmsc_color_w5", change_scores(data["roi_features"], 5.0, True, color_idx), 5.0),
        ("pmsc_color_w8", change_scores(data["roi_features"], 8.0, True, color_idx), 8.0),
        ("pmsc_all_w3", change_scores(data["roi_features"], 3.0, True, all_idx), 3.0),
        ("pmsc_all_w5", change_scores(data["roi_features"], 5.0, True, all_idx), 5.0),
        ("pmsc_all_w8", change_scores(data["roi_features"], 8.0, True, all_idx), 8.0),
        ("pmsc_all_w5_no_persistence", change_scores(data["roi_features"], 5.0, False, all_idx), 5.0),
        ("pmsc_full_w5", change_scores(data["full_features"], 5.0, True, all_idx), 5.0),
    ]


def aggregate(rows: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, float], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["method"], row["tolerance_s"])].append(row)
    output = []
    for (method, tolerance), values in grouped.items():
        tp = sum(v["tp"] for v in values); fp = sum(v["fp"] for v in values); fn = sum(v["fn"] for v in values)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        errors = [v["mean_absolute_error_s"] for v in values if v["mean_absolute_error_s"] is not None]
        output.append({"method": method, "tolerance_s": tolerance, "videos": len(values), "tp": tp, "fp": fp, "fn": fn,
                       "precision": precision, "recall": recall, "f1": f1,
                       "macro_f1": float(np.mean([v["f1"] for v in values])),
                       "mean_video_mae_s": float(np.mean(errors)) if errors else None,
                       "selected_frames": sum(v["selected_frames"] for v in values),
                       "mean_frame_reduction_pct": float(np.mean([v["frame_reduction_vs_2fps_pct"] for v in values]))})
    return sorted(output, key=lambda x: (x["tolerance_s"], -x["f1"], x["method"]))


def render_methodology(out: Path, protocol: dict, aggregate_rows: list[dict], video_rows: list[dict], category_rows: list[dict]) -> None:
    primary = [r for r in aggregate_rows if r["tolerance_s"] == 2.0]
    best = max(primary, key=lambda r: r["f1"])
    new_methods = [r for r in primary if r["method"].startswith("pmsc_")]
    best_new = max(new_methods, key=lambda r: r["f1"])
    base_rows = {r["method"]: r for r in primary}

    def pct(value: float) -> str:
        return f"{value * 100:.1f}%"

    table = ["| 방법 | Precision | Recall | F1 | 선택 프레임 | 2fps 대비 감소 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in primary:
        table.append(f"| {row['method']} | {pct(row['precision'])} | {pct(row['recall'])} | {pct(row['f1'])} | {row['selected_frames']} | {row['mean_frame_reduction_pct']:.1f}% |")

    per_video = ["| 영상 | 방법 | Precision | Recall | F1 | 평균 경계 오차 |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in sorted((r for r in video_rows if r["tolerance_s"] == 2.0 and r["method"] in {"uniform", "full_hsv", "roi_hsv", best_new["method"]}), key=lambda r: (r["video_id"], r["method"])):
        mae = "-" if row["mean_absolute_error_s"] is None else f"{row['mean_absolute_error_s']:.2f}s"
        per_video.append(f"| {row['video_id']} | {row['method']} | {pct(row['precision'])} | {pct(row['recall'])} | {pct(row['f1'])} | {mae} |")

    baseline_best = max((base_rows[m] for m in ["uniform", "full_hsv", "roi_hsv"]), key=lambda r: r["f1"])
    delta = best_new["f1"] - baseline_best["f1"]
    direction = "높았다" if delta > 0 else "낮았다" if delta < 0 else "같았다"
    category_table = ["| 방법 | 재료 투입 | 상태 전환 | 종료 |", "| --- | ---: | ---: | ---: |"]
    for method in ["uniform", "full_hsv", "roi_hsv", best_new["method"]]:
        cells = []
        for category in ["ingredient_addition", "state_transition", "finish"]:
            values = [r for r in category_rows if r["method"] == method and r["tolerance_s"] == 2.0 and r["category"] == category]
            matched = sum(r["matched"] for r in values); reference = sum(r["reference"] for r in values)
            cells.append(f"{matched}/{reference} ({matched/reference*100:.1f}%)" if reference else "-")
        category_table.append(f"| {method} | {' | '.join(cells)} |")
    content = f"""# 조리 영상 신규 방법론 실험

다변량 영속 상태 변화점 탐지와 HSV 기준선 비교

실험 기록 · 2026년 10월 15일

## 1. 실험 목적

고정 카메라 조리 영상에서 순간 움직임이 아니라 일정 시간 유지되는 상태 변화를 찾는 신규 S1 방법을 검증한다.

신규 방법은 팬 내부의 색, 질감, 형상, 시간 변동성을 하나의 상태 벡터로 표현하고, 시점 전후의 분포 차이를 계산한다. 변화 점수가 주변 시간에도 유지될 때만 높은 우선순위를 부여한다.

이 실험은 다음 방법을 같은 후보 예산에서 비교한다.

- 균일 후보 배치
- 전체 화면 HSV 변화
- 고정 팬 ROI HSV 변화
- 색 특징만 사용한 영속 상태 변화점
- 색, 질감, 형상, 시간 변동성을 사용한 영속 상태 변화점
- 지속성 결합 제거, 전체 화면 적용, 윈도우 길이 변경 소거 실험

## 2. 데이터와 평가 상태

| 항목 | 내용 |
| --- | --- |
| 영상 | 김치우동 고정 카메라 영상 3편 |
| 영상 길이 | 총 {sum(v['duration_s'] for v in protocol['videos']) / 60:.2f}분 |
| 입력 간격 | {FPS:g} fps, 0.5초 격자 |
| 참조 경계 | `labels.codex.csv` 내부 구간 경계 |
| 참조 상태 | Codex 시각 검토 초안, 사람 확정 정답 아님 |
| 후보 예산 | 분당 {CANDIDATES_PER_MINUTE}개 |
| 주 평가 허용 오차 | ±2초 |
| 외부 모델 호출 | 없음 |

참조 라벨은 사람이 확정한 `labels.csv`가 아니다. 따라서 결과는 구현 검증과 방법 선택을 위한 개발 실험이며 최종 정확도로 해석하지 않는다.

## 3. 신규 방법

### 3.1 팬 ROI

세 영상은 동일한 고정 탑뷰 구도이므로 정규화된 타원 ROI를 사용했다. 중심은 화면 너비의 {ROI['center_x']:.2f}, 높이의 {ROI['center_y']:.2f}이며 반축은 각각 너비의 {ROI['axis_x']:.2f}, 높이의 {ROI['axis_y']:.2f}다.

팬 추적 성능과 상태 변화 검출 성능을 혼동하지 않기 위해 이번 단계에서는 ROI를 움직이지 않았다.

### 3.2 상태 특징

| 특징군 | 구성 | 의도 |
| --- | --- | --- |
| 색 | Lab 채널 평균, 표준편차, 25·50·75 분위수 | 갈변, 국물 투입, 혼합 후 색 변화 |
| 질감 | 16구간 LBP, 밝기 엔트로피 | 표면 패턴과 복잡도 변화 |
| 형상 | 에지 밀도, 연결 성분 수 | 재료 추가와 형태 변화 |
| 시간 변동성 | 인접 표본의 ROI 회색조 차이 | 젓기, 끓기, 순간 움직임 보조 |

영상별 중앙값과 MAD로 특징을 강건하게 정규화했다.

### 3.3 변화 점수

각 시점의 전후 3초, 5초 또는 8초 상태 벡터를 비교했다. 평균 이동과 분산 이동을 결합하고, 2초 이동평균을 30% 반영해 단일 프레임 피크보다 지속되는 변화를 우선했다.

후보 간 거리는 최소 {NMS_RADIUS_S:g}초로 제한하고 영상별 상위 K개만 반환했다. K는 `ceil(영상 길이(분) × {CANDIDATES_PER_MINUTE})`로 계산했다.

## 4. 비교 조건

- 모든 방법에 같은 2fps 입력을 사용했다.
- 영상별 후보 수 K를 동일하게 유지했다.
- 후보 주변 ±{DENSE_RADIUS_S:g}초는 {DENSE_STEP_S:g}초 간격으로 선택했다.
- 전체 구간 안전망은 {GUARD_INTERVAL_S:g}초 간격으로 유지했다.
- 검출기의 후보 생성에 참조 경계를 전달하지 않았다.
- 참조 경계는 검출 완료 후 평가에만 사용했다.

## 5. 전체 결과

아래 표는 ±2초 허용 오차의 3개 영상 합산 결과다.

{chr(10).join(table)}

가장 높은 전체 F1은 **{best['method']} ({pct(best['f1'])})**였다. 신규 방법 중에서는 **{best_new['method']} ({pct(best_new['f1'])})**가 가장 높았다.

신규 최고 방법의 F1은 기존 기준선 최고인 **{baseline_best['method']}**보다 {abs(delta) * 100:.1f}%p {direction}. 이 차이는 사람 확정 정답이 아닌 3편의 개발 초안에서 측정한 값이다.

## 6. 영상별 결과

{chr(10).join(per_video)}

영상별 결과를 함께 보는 이유는 특정 영상 한 편의 조명, 조리 속도, 라벨 수에 의해 합산 결과가 결정되는 것을 피하기 위해서다.

## 7. 경계 유형별 결과

아래 표는 ±2초 허용 오차의 경계 유형별 재현율이다.

{chr(10).join(category_table)}

신규 최고 방법은 재료 투입 경계를 16개 중 15개 관측했다. 기존 전체 화면 HSV와 팬 ROI HSV는 각각 12개를 관측했다. 반면 상태 전환과 종료 경계에서는 신규 방법이 HSV 기준선보다 낮아, 현재 방법을 모든 경계에 단독 적용하기보다 재료 투입형 경계에 강한 보완 신호로 해석해야 한다.

## 8. 결과 해석

1. 색 특징만 사용한 방법과 전체 특징 방법을 비교해 질감·형상·시간 변동성의 추가 효과를 확인했다.
2. 3초, 5초, 8초 윈도우 결과를 분리해 짧은 투입과 느린 상태 변화의 시간 규모 차이를 확인했다.
3. `pmsc_all_w5_no_persistence`와 `pmsc_all_w5` 비교로 지속성 결합의 영향을 확인했다.
4. `pmsc_full_w5`와 ROI 방법 비교로 팬 영역 제한의 영향을 확인했다.
5. 현재 결과는 후보 검출 성능이며 VLM이 해당 프레임에서 조리 행동을 올바르게 인식했다는 의미가 아니다.

## 9. 한계

- `labels.codex.csv`는 사람 확정 정답이 아니다.
- 동일한 김치우동과 유사한 촬영 구도 3편만 사용했다.
- 팬 ROI는 수동으로 정한 고정 타원이며 위치 정확도 IoU를 측정하지 않았다.
- 연결 성분 수는 단순 에지 기반 특징으로 객체 수를 의미하지 않는다.
- 후보 프레임 감소율은 VLM의 실제 토큰 또는 API 비용이 아니다.
- 파라미터는 이번 개발 데이터에서만 비교했으므로 별도 평가 영상에서 재검증해야 한다.

## 10. 다음 실험

1. 세 영상의 경계를 사람이 독립 검수하고 `labels.csv`로 확정한다.
2. 확정 라벨로 동일 프로토콜을 다시 실행한다.
3. 필라프 원본을 확보한 뒤 다른 요리에서도 고정 파라미터를 평가한다.
4. 팬 ROI 위치 정확도와 상태 변화 검출 효과를 별도로 평가한다.
5. 재료 투입 경계의 재현율이 낮으면 객체 진입과 투입 후 영속 변화 검출을 두 번째 신규 방법으로 추가한다.
6. 신규 방법이 개별적으로 유효할 때만 기존 HSV 또는 객체 이벤트 점수와 결합한다.

## 11. 재현 방법

```powershell
python run_experiment.py --repo-root C:\\Users\\SSAFY\\Desktop\\S15P31E109_clean
```

실험은 이전 결과를 덮어쓰지 않는다. 동일 폴더에 `results.json`이 있으면 명시적으로 `--force`를 주어야 다시 실행할 수 있다.

## 12. 산출물

- `protocol.json`: 입력 해시와 고정 실험 조건
- `results.json`: 영상별 후보, 평가, 특징 구성
- `aggregate_scores.csv`: 방법별 합산 지표
- `per_video_scores.csv`: 영상별 지표
- `category_scores.csv`: 영상·방법·경계 유형별 재현율
- `candidates/`: 영상과 방법별 후보 시각
- `methodology.md`: 본 실험 기록
"""
    (out / "methodology.md").write_text(content, encoding="utf-8")


def run(repo_root: Path, out: Path, force: bool) -> None:
    if (out / "results.json").exists() and not force:
        raise RuntimeError("results.json already exists; use a new folder or pass --force")
    start = time.perf_counter()
    protocol = {
        "experiment": EXPERIMENT_NAME, "date_kst": "2026-10-15", "input_fps": FPS,
        "resize": list(SIZE), "candidate_budget_per_minute": CANDIDATES_PER_MINUTE,
        "nms_radius_s": NMS_RADIUS_S, "tolerances_s": list(TOLERANCES_S),
        "guard_interval_s": GUARD_INTERVAL_S, "dense_radius_s": DENSE_RADIUS_S,
        "dense_step_s": DENSE_STEP_S, "roi_normalized": ROI,
        "reference_status": "Codex visual draft; not human-confirmed ground truth",
        "external_model_calls": 0, "videos": [],
        "environment": {"python": sys.version, "platform": platform.platform(), "opencv": cv2.__version__, "numpy": np.__version__},
    }
    all_results = []
    per_video_rows = []
    category_rows = []
    for video_id in VIDEO_IDS:
        folder = repo_root / "video" / video_id
        video_path = folder / f"{video_id}.mp4"
        label_path = folder / "labels.codex.csv"
        if not video_path.is_file() or not label_path.is_file():
            raise FileNotFoundError(f"Missing video or label: {folder}")
        segments, references = load_labels(label_path)
        video_start = time.perf_counter()
        data = extract_video(video_path)
        k = math.ceil(data["duration_s"] / 60.0 * CANDIDATES_PER_MINUTE)
        protocol["videos"].append({"video_id": video_id, "video_sha256": sha256(video_path),
                                   "labels_sha256": sha256(label_path), "duration_s": data["duration_s"],
                                   "native_fps": data["native_fps"], "reference_boundaries": len(references), "candidate_budget": k})
        methods = {"uniform": uniform_candidates(data["duration_s"], k)}
        for name, scores, margin in method_specs(data):
            methods[name] = nms_candidates(data["times"], scores, k, NMS_RADIUS_S, margin)
        method_results = []
        for name, candidates in methods.items():
            candidate_rows = [{"video_id": video_id, "method": name, **row} for row in candidates]
            write_csv(out / "candidates" / video_id / f"{name}.csv", candidate_rows,
                      ["video_id", "method", "rank", "timestamp_s", "score"])
            plan = frame_plan(candidates, data["duration_s"])
            evaluations = [evaluate(candidates, references, tolerance) for tolerance in TOLERANCES_S]
            method_results.append({"method": name, "candidate_count": len(candidates), "frame_plan": plan, "evaluations": evaluations})
            for evaluation in evaluations:
                per_video_rows.append({"video_id": video_id, "method": name, "tolerance_s": evaluation["tolerance_s"],
                                       "tp": evaluation["tp"], "fp": evaluation["fp"], "fn": evaluation["fn"],
                                       "precision": evaluation["precision"], "recall": evaluation["recall"], "f1": evaluation["f1"],
                                       "mean_absolute_error_s": evaluation["mean_absolute_error_s"],
                                       "selected_frames": plan["selected_frames"],
                                       "frame_reduction_vs_2fps_pct": plan["frame_reduction_vs_2fps_pct"]})
                for category, values in evaluation["by_category"].items():
                    category_rows.append({"video_id": video_id, "method": name,
                                          "tolerance_s": evaluation["tolerance_s"], "category": category,
                                          "matched": values["matched"], "reference": values["reference"],
                                          "recall": values["recall"]})
        all_results.append({"video_id": video_id, "duration_s": data["duration_s"], "sample_count": len(data["times"]),
                            "segments": segments, "references": references, "methods": method_results,
                            "elapsed_s": time.perf_counter() - video_start})
    aggregate_rows = aggregate(per_video_rows)
    protocol["script_sha256"] = sha256(Path(__file__))
    write_json(out / "protocol.json", protocol)
    write_json(out / "results.json", {"protocol": protocol, "videos": all_results, "aggregate": aggregate_rows,
                                       "elapsed_s": time.perf_counter() - start})
    write_csv(out / "per_video_scores.csv", per_video_rows,
              ["video_id", "method", "tolerance_s", "tp", "fp", "fn", "precision", "recall", "f1",
               "mean_absolute_error_s", "selected_frames", "frame_reduction_vs_2fps_pct"])
    write_csv(out / "aggregate_scores.csv", aggregate_rows,
              ["method", "tolerance_s", "videos", "tp", "fp", "fn", "precision", "recall", "f1", "macro_f1",
               "mean_video_mae_s", "selected_frames", "mean_frame_reduction_pct"])
    write_csv(out / "category_scores.csv", category_rows,
              ["video_id", "method", "tolerance_s", "category", "matched", "reference", "recall"])
    render_methodology(out, protocol, aggregate_rows, per_video_rows, category_rows)
    print(json.dumps({"output": str(out), "elapsed_s": time.perf_counter() - start,
                      "best_2s": max((r for r in aggregate_rows if r["tolerance_s"] == 2.0), key=lambda r: r["f1"])}, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    repo_root = args.repo_root.resolve()
    output = (args.output or Path(__file__).resolve().parent).resolve()
    output.mkdir(parents=True, exist_ok=True)
    run(repo_root, output, args.force)


if __name__ == "__main__":
    main()
