"""등록 G 준비(모델 호출 없음): 학습 창마다 EK100 공개 사람 경계(그 창 시간 범위 안)를 붙인다.

python make_grpo.py → pod/grpo_windows.json, runs/grpo_stats.json
- 창: pod/train_std.json(826창, EK100 학습 구간, 시험 58편과 원본 영상 겹침 없음 — 499에서 검사).
- 사람 경계: 369 ek_eval.gt_boundaries와 같은 정의. 행위 = 구간 시작, 대상 = noun_class가 직전 구간과 다른 구간의 시작. 1초 안 중복은 합침.
  원본 영상 시각을 클립 기준(구간 시작 s0를 뺌)으로 바꾸고, 창의 [첫 장면 − 1.5초, 마지막 장면 + 1.5초] 안의 것만 남긴다.
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B / "20261101_S15P31E109-369_ek100_luna_seg"))
from ek_eval import annotations, dedupe  # noqa: E402

rows = [json.loads(l) for l in (B / "20261102_S15P31E109-375_s1_strength" / "train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
more = B / "20261107_ek100_2b_reading" / "train_more_manifest.jsonl"
rows += [r for r in (json.loads(l) for l in more.read_text(encoding="utf-8").splitlines() if l.strip()) if r.get("ok")]
CLIP = {r["clip_id"]: r for r in rows}


def bounds(acts, s0, dur):
    acts = [a for a in acts if s0 <= a["start"] < s0 + dur]
    act = dedupe([a["start"] - s0 for a in acts])
    obj, last = [], None
    for a in acts:
        if last is not None and a["noun_class"] != last:
            obj.append(a["start"] - s0)
        last = a["noun_class"]
    return act, dedupe(obj)


def main():
    W = json.loads((HERE / "pod" / "train_std.json").read_text(encoding="utf-8"))["windows"]
    ann = annotations(sorted({CLIP[w["clip"]]["video_id"] for w in W}))
    cache, out, n_obj, n_act, empty = {}, [], 0, 0, 0
    for w in W:
        c = CLIP[w["clip"]]
        if w["clip"] not in cache:
            cache[w["clip"]] = bounds(ann.get(c["video_id"], []), c["source_start_s"], c["dur_s"])
        act, obj = cache[w["clip"]]
        lo, hi = w["ts"][0] - 1.5, w["ts"][-1] + 1.5
        go = [t for t in obj if lo <= t <= hi]; ga = [t for t in act if lo <= t <= hi]
        out.append(dict(clip=w["clip"], ts=w["ts"], every=w.get("every", 3), gt_obj=go, gt_act=ga))
        n_obj += len(go); n_act += len(ga); empty += not go and not ga
    (HERE / "pod" / "grpo_windows.json").write_text(json.dumps(dict(windows=out), ensure_ascii=False), encoding="utf-8")
    st = dict(windows=len(out), gt_obj_per_window=round(n_obj / len(out), 2), gt_act_per_window=round(n_act / len(out), 2), windows_without_gt=empty)
    (HERE / "runs" / "grpo_stats.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
    print(st)


if __name__ == "__main__":
    main()
