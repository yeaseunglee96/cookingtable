"""S15P31E109-375 실험 틀: 초 단위 경계 강도 점수 s(t) → 굵기(분당 경계 수 d)별 F1 곡선. 모델 API 호출 없음.

자료(사전 등록): 개발 = 369 selection_dev 12편 전체 + 371 stable_dev 11구간. 잠금 = 369 heldout·heldout2 + 371 stable_test.
정답: EK100 사람 주석, action(행위 시작)·object(대상 바뀜) 두 층(369 ek_eval.gt_boundaries).
예측: s[i] = 초 i-0.5 경계 강도(i=1..n-1). d×분만큼 높은 봉우리(2초 간격 억제), 영상 끝 1초 제외.
"""
import json
import pathlib
import random
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261101_S15P31E109-369_ek100_luna_seg"))
sys.path.insert(0, str(B / "20261101_S15P31E109-371_ek100_stable_view"))
from ek_eval import annotations, gt_boundaries, match_boundaries, video_info  # noqa: E402

ROOT = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace")
WORK = ROOT / "local-data/ek100_work"
DENS = (2, 3, 4, 6, 8, 10, 12, 15, 20)
TOL = 2.0
LEVELS = ("action", "object")


def _stable_refs(sel_name):
    sel = json.loads((B / "20261101_S15P31E109-371_ek100_stable_view" / sel_name).read_text(encoding="utf-8"))
    ann = annotations(sorted({c["video_id"] for c in sel["clips"].values()}))
    out = {}
    for cid, c in sel["clips"].items():
        s0, d = c["start_s"], c["dur_s"]
        acts = [{**a, "start": a["start"] - s0, "stop": a["stop"] - s0} for a in ann[c["video_id"]] if s0 <= a["start"] < s0 + d]
        out[cid] = dict(duration=float(d), refs=gt_boundaries(acts, float(d)), participant=c["video_id"].split("_")[0])
    return out


def _full_refs(sel_name):
    vids = json.loads((B / "20261101_S15P31E109-369_ek100_luna_seg" / sel_name).read_text(encoding="utf-8"))["videos"]
    info, ann = video_info(), annotations(vids)
    return {v: dict(duration=info[v]["duration"], refs=gt_boundaries(ann[v], info[v]["duration"]), participant=v.split("_")[0])
            for v in vids}


def dataset(split="dev"):
    if split == "dev":
        d = _full_refs("selection_dev.json")
        d.update(_stable_refs("selection_stable_dev.json"))
        return d
    if split == "locked":  # 사전 등록: 최종 적용 전까지 점수를 계산하지 않는다
        d = _full_refs("selection_heldout.json")
        d.update(_full_refs("selection_heldout2.json"))
        d.update(_stable_refs("selection_stable_test.json"))
        return d
    raise ValueError(split)


def emb(model_dir, vid):
    return np.load(WORK / "emb" / model_dir / f"{vid}.npy")


def pick(s, k, gap=2, dur=None):
    order = np.argsort(-s[1:], kind="stable") + 1
    chosen = []
    taken = np.zeros(len(s) + gap + 1, bool)
    for i in order:
        if len(chosen) >= k:
            break
        t = i - 0.5
        if dur is not None and not (1.0 < t < dur - 1.0):
            continue
        if not taken[max(0, i - gap + 1):i + gap].any():
            chosen.append(int(i))
            taken[i] = True
    return sorted(i - 0.5 for i in chosen)


_RAND = {}


def random_f1(data, level, d, n=200, seed=20261101):
    key = (tuple(sorted(data)), level, d)
    if key not in _RAND:
        rng = random.Random(seed)
        tot = []
        for _ in range(n):
            tp = k = m = 0
            for v, x in data.items():
                kk = round(d * x["duration"] / 60)
                p = sorted(rng.uniform(1.0, x["duration"] - 1.0) for _ in range(kk))
                r = x["refs"][level]
                tp += len(match_boundaries(p, r, TOL)); k += kk; m += len(r)
            tot.append(2 * tp / (k + m) if k + m else 0)
        _RAND[key] = float(np.mean(tot))
    return _RAND[key]


GAP_ALPHA = 0.0  # 굵기 비례 최소 간격: gap = max(2, GAP_ALPHA * 60 / d) 초 (16회차에 추가, 기본 0 = 기존과 같음)


def gap_for(d):
    return max(2, int(round(GAP_ALPHA * 60 / d)))


def counts(scores, data, d):
    """영상별 (tp_action, tp_object, k, n_action, n_object)."""
    out = {}
    for v, x in data.items():
        s = scores[v]
        p = pick(s, round(d * x["duration"] / 60), gap=gap_for(d), dur=x["duration"])
        out[v] = (len(match_boundaries(p, x["refs"]["action"], TOL)), len(match_boundaries(p, x["refs"]["object"], TOL)),
                  len(p), len(x["refs"]["action"]), len(x["refs"]["object"]))
    return out


def f1_from(c, vids, level):
    j = 0 if level == "action" else 1
    tp = sum(c[v][j] for v in vids); k = sum(c[v][2] for v in vids); n = sum(c[v][3 + j] for v in vids)
    return 2 * tp / (k + n) if k + n else 0.0


def curve(scores, data, dens=DENS, with_random=True):
    res = {}
    for d in dens:
        c = counts(scores, data, d)
        res[d] = {lv: round(f1_from(c, list(data), lv), 4) for lv in LEVELS}
        if with_random:
            res[d].update({f"rand_{lv}": round(random_f1(data, lv, d), 4) for lv in LEVELS})
    best = {lv: max(dens, key=lambda d: res[d][lv]) for lv in LEVELS}
    summary = dict(F_action=res[best["action"]]["action"], d_action=best["action"], F_object=res[best["object"]]["object"],
                   d_object=best["object"])
    summary["main"] = round((summary["F_action"] + summary["F_object"]) / 2, 4)
    return summary, res


def log_iteration(row):
    with (HERE / "iterations.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


LUNA_RUNS = {  # 같은 판독 방식(18장 640px, v4e)을 세트별 실행 폴더에서 찾는다
    "b18": [("20261101_S15P31E109-369_ek100_luna_seg/runs", ("b18w640", "ho_b18w640", "h2_b18w640")),
            ("20261101_S15P31E109-371_ek100_stable_view/runs", ("st_b18w640", "tst_b18w640"))],
    "b120e2": [("20261102_S15P31E109-375_s1_strength/runs", ("dev_b120w448_v4f_e2", "lock_b120w448_v4f_e2"))],
    "b120f": [("20261102_S15P31E109-375_s1_strength/runs", ("dev_b120w448_v4f",)),
              ("20261101_S15P31E109-369_ek100_luna_seg/runs", ("ho_b120w448_v4f", "h2_b120w448_v4f")),
              ("20261101_S15P31E109-371_ek100_stable_view/runs", ("st_b120w448_v4f", "tst_b120w448_v4f"))],
}


def verify_answers(vid, run="v1"):
    p = HERE / "runs" / f"verify_{run}" / vid / "answers.json"
    return json.loads(p.read_text(encoding="utf-8"))


def luna_rows(vid, kind="b18"):
    for base, names in LUNA_RUNS[kind]:
        for n in names:
            p = B / base / n / vid / "labels.json"
            if p.exists():
                return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(vid)


MODE_WIN = 1  # 17회차: 라벨 다수결 창(초). 1 = 끔(기존과 같음)


def _mode_filter(k, w):
    if w <= 1:
        return k
    from collections import Counter
    h = w // 2
    return [Counter(k[max(0, i - h):i + h + 1]).most_common(1)[0][0] for i in range(len(k))]


def luna_change(vid, n, level="action", kind="b18"):
    """Luna 1fps 라벨이 초 i-1→i에서 바뀌면 1 (369 evaluate_runs.keys 수준). MODE_WIN>1이면 다수결로 다듬은 뒤."""
    import evaluate_runs as ev
    rows = ev.dense(luna_rows(vid, kind), n)
    k = _mode_filter(ev.keys(rows, level), MODE_WIN)
    c = np.zeros(n)
    for i in range(1, min(n, len(k))):
        c[i] = float(k[i] != k[i - 1])
    return c



def s4llm_levels(vid, n, kind="b120f"):
    """S4-LLM 경계를 층별 지시 배열로(초 i 경계 = t가 i 근처). 반환 [3, n]: 층 1·2·3."""
    p = HERE / "runs" / f"s4llm_{kind}" / vid / "s4.json"
    b = json.loads(p.read_text(encoding="utf-8"))["boundaries"]
    out = np.zeros((3, n))
    for r in b:
        i = int(round(r["t"]))
        if 1 <= i < n and 1 <= r["level"] <= 3:
            out[r["level"] - 1, i] = 1.0
    return out
