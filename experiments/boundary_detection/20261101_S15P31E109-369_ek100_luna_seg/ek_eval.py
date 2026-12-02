"""S15P31E109-369: EPIC-KITCHENS-100 사람 주석을 정답으로 영상 분할 경계를 채점한다. 모델 호출 없음.

정답(사전 등록, README 3절):
- action 수준: 공식 주석의 행위 시작 시각(start_timestamp). 1초 안에 몰린 시작은 첫 시각 하나로 묶는다.
- object 수준: 직전 행위와 주 대상(noun_class)이 바뀌는 행위의 시작 시각. 같은 대상을 다루는 연속 행위는 한 구간.
- 0초 근처(1초 이내)와 영상 끝 경계는 세지 않는다. 예측도 같다.
예측: 1fps 라벨에서 초 t-1과 t의 키가 다르면 경계를 t-0.5초에 둔다(두 표본의 중간).
매칭: tools/boundary_eval.match_boundaries(일대일, 가장 이른 짝) · 허용 ±1·2·3초 · 주 지표 ±2초 · 영상 합계 micro.
기준선: 같은 영상에 같은 개수를 균일 무작위로 찍은 경계 200회 평균(seed 20261101).
"""
import csv
import json
import pathlib
import random
import sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
REPO = next((p for p in HERE.parents if (p / "tools/boundary_eval/boundary_eval.py").exists()), None)
if REPO:
    sys.path.insert(0, str(REPO / "tools/boundary_eval"))
    from boundary_eval import match_boundaries  # noqa: E402
else:  # 저장소 밖 작업본에서 돌릴 때: 같은 함수(ai50_evaluate 매처) 복사본
    def match_boundaries(predictions, references, tolerance):
        p, r = sorted(map(float, predictions)), sorted(map(float, references))
        i = j = 0
        pairs = []
        while i < len(p) and j < len(r):
            if p[i] < r[j] - tolerance:
                i += 1
            elif r[j] < p[i] - tolerance:
                j += 1
            else:
                pairs.append((p[i], r[j])); i += 1; j += 1
        return pairs

EK_DATA = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_share_v1/data")
TOLS = (1.0, 2.0, 3.0)
PRIMARY_TOL = 2.0
SEED = 20261101
N_RANDOM = 200
EDGE_S = 1.0


def ts(s: str) -> float:
    h, m, x = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(x)


def video_info() -> dict:
    return {r["video_id"]: {"duration": float(r["duration"]), "fps": float(r["fps"])}
            for r in csv.DictReader((EK_DATA / "EPIC_100_video_info.csv").open())}


def annotations(videos) -> dict:
    want, out = set(videos), defaultdict(list)
    for name in ("EPIC_100_validation.csv", "EPIC_100_train.csv"):
        for r in csv.DictReader((EK_DATA / name).open(encoding="utf-8")):
            if r["video_id"] in want:
                out[r["video_id"]].append({"start": ts(r["start_timestamp"]), "stop": ts(r["stop_timestamp"]),
                                           "verb": r["verb"], "noun": r["noun"], "noun_class": r["noun_class"],
                                           "verb_class": r["verb_class"], "narration": r["narration"]})
    for v in out:
        out[v].sort(key=lambda a: (a["start"], a["stop"]))
    return out


def dedupe(times, gap=1.0):
    out = []
    for t in sorted(times):
        if not out or t - out[-1] >= gap:
            out.append(t)
    return out


def clip_edges(times, duration):
    return [t for t in times if EDGE_S < t < duration - EDGE_S]


def gt_boundaries(acts: list, duration: float) -> dict:
    action = dedupe([a["start"] for a in acts])
    obj, last = [], None
    for a in acts:
        if last is not None and a["noun_class"] != last:
            obj.append(a["start"])
        last = a["noun_class"]
    return {"action": clip_edges(action, duration), "object": clip_edges(dedupe(obj), duration)}


def pred_from_keys(keys: list, duration: float, t0: float = 0.0, step: float = 1.0) -> list:
    """keys[i] = 시각 t0+i*step의 라벨. 바뀌는 곳의 두 표본 중간을 경계로."""
    out = []
    for i in range(1, len(keys)):
        if keys[i] != keys[i - 1]:
            out.append(t0 + (i - 0.5) * step)
    return clip_edges(out, duration)


def score(pred: dict, ref: dict, duration: dict, tols=TOLS, n_random=N_RANDOM, seed=SEED) -> dict:
    """pred/ref: {video: [times]}. micro 합계와 같은 개수 무작위 평균."""
    rng = random.Random(seed)
    res = {}
    for tol in tols:
        tp = fp = fn = 0
        for v in ref:
            m = len(match_boundaries(pred.get(v, []), ref[v], tol))
            tp += m; fp += len(pred.get(v, [])) - m; fn += len(ref[v]) - m
        f1 = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0
        rf = []
        for _ in range(n_random):
            rtp = rfp = rfn = 0
            for v in ref:
                k, d = len(pred.get(v, [])), duration[v]
                rp = [rng.uniform(EDGE_S, d - EDGE_S) for _ in range(k)]
                m = len(match_boundaries(rp, ref[v], tol))
                rtp += m; rfp += k - m; rfn += len(ref[v]) - m
            rf.append(2 * rtp / (2 * rtp + rfp + rfn) if rtp + rfp + rfn else 0.0)
        rf.sort()
        res[f"{tol:g}"] = {"tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp) if tp + fp else 0.0,
                           "recall": tp / (tp + fn) if tp + fn else 0.0, "f1": f1,
                           "random_f1_mean": sum(rf) / len(rf), "random_f1_p95": rf[int(0.95 * len(rf)) - 1],
                           "delta_vs_random": f1 - sum(rf) / len(rf)}
    minutes = sum(duration[v] for v in ref) / 60
    res["pred_per_min"] = sum(len(pred.get(v, [])) for v in ref) / minutes
    res["ref_per_min"] = sum(len(ref[v]) for v in ref) / minutes
    return res


def per_video_f1(pred: dict, ref: dict, tol=PRIMARY_TOL) -> dict:
    out = {}
    for v in ref:
        m = len(match_boundaries(pred.get(v, []), ref[v], tol))
        k, n = len(pred.get(v, [])), len(ref[v])
        out[v] = 2 * m / (k + n) if k + n else 0.0
    return out


if __name__ == "__main__":
    sel = json.loads(pathlib.Path(sys.argv[1]).read_text())["videos"]
    info, ann = video_info(), annotations(sel)
    for v in sel:
        g = gt_boundaries(ann[v], info[v]["duration"])
        print(v, round(info[v]["duration"] / 60, 1), "min", {k: round(len(x) / (info[v]["duration"] / 60), 1) for k, x in g.items()})
