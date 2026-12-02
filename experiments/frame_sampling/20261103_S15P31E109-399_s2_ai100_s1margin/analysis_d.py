"""S15P31E109-399 D단계(모델 호출 0): 이미 받은 판독으로 세 가지를 계산한다.

1. 공통 채점 대상: 모든 조건에 같은 마스크(C0의 호출 경계 64초 ±1초)를 씌워 B단계를 다시 비교.
2. Luna 자신 기준: C0(480p·64장 전부 보기) Luna 판독의 경계를 기준으로 각 조건이 얼마나 재현하나(모델 차이 제거).
3. 흉내(-376 sim 방식): C0의 초별 라벨을 '판독기'로 삼아, 읽은 초만 남겼을 때를 계산한다.
   - U{k}: k초마다 균등
   - S1 r4 ±1 / ±3(+10초): B단계와 같은 선택
   - HY{k}: k초마다 균등 + S1(분당 4) 지점 ±1초
   - TP{k}: k초마다 먼저 읽고, 이웃 판독의 라벨이 다르면 그 사이 가운데를 다시 읽기를 반복(두 번 나눠 읽기)
   채운 라벨: 다음 판독 전까지 앞 판독 라벨 유지. 경계 = 채운 라벨이 바뀌는 초.
   흉내는 실제보다 낙관적이다(-238·-239·-376에서 확인). 판정이 아니라 실제 판독 후보를 고르는 용도.
실행: python analysis_d.py  →  runs/analysis_d/{common_mask.json, vs_luna.json, sim.csv}
"""
import csv
import json
import math
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402
from coverage import load_clips, masked, around, safety  # noqa: E402
from score import count_match, per_second  # noqa: E402

OUT = HERE / "runs" / "analysis_d"
TOL = 3
B, SEED = 2000, 20261103
COMMON = [64]  # C0(64장, 120초)의 호출 경계


def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()


def segs_of(path):
    return sorted(json.loads(path.read_text(encoding="utf-8")), key=lambda s: float(s["start_s"]))


def keep(t, clip):
    return t < clip["n"] and not masked(t, clip["unk"]) and all(abs(t - e) > 1 for e in COMMON)


def bounds_from_segs(segs, clip):
    return [float(s["start_s"]) for s in segs[1:] if keep(float(s["start_s"]), clip)]


def bounds_from_labels(lab, clip):
    return [float(t) for t in range(1, len(lab)) if lab[t] != lab[t - 1] and keep(float(t), clip)]


def tally(pairs):
    """pairs: [(pred, ref)] → (tp, p, r) 합과 개수 맞춤 tp"""
    tp = p = r = tpc = pc = 0
    for pr, rf, n in pairs:
        tp += len(match_boundaries(pr, rf, TOL)); p += len(pr); r += len(rf)
        cm = count_match(pr, len(rf), n)
        tpc += len(match_boundaries(cm, rf, TOL)); pc += len(cm)
    return dict(F1=2 * tp / (p + r) if p + r else 0, F1_cm=2 * tpc / (pc + r) if pc + r else 0, pred=p, ref=r)


def boot_diff(a, b, keys):
    rng = random.Random(SEED)
    vals = []
    for _ in range(B):
        s = [rng.choice(keys) for _ in keys]
        vals.append(tally([a[k] for k in s])["F1_cm"] - tally([b[k] for k in s])["F1_cm"])
    vals.sort()
    return [round(vals[int(0.025 * B)], 4), round(vals[int(0.975 * B) - 1], 4)]


def short_recall(pred, clip):
    gt_short = [s for s, e, _ in clip["segs"][1:] if e - s < 5 and keep(s, clip)]
    gt = [b for b, _ in clip["gt"] if keep(b, clip)]
    hit = {r for _, r in match_boundaries(pred, gt, TOL)}
    return sum(s in hit for s in gt_short), len(gt_short)


def fill(lab, read, n):
    pts = sorted(t for t in read if t < n)
    out, j = [""] * n, 0
    for t in range(n):
        while j + 1 < len(pts) and pts[j + 1] <= t:
            j += 1
        out[t] = lab[pts[j]] if pts and pts[0] <= t else (lab[pts[0]] if pts else "")
    return out


def two_pass(lab, n, k):
    read = set(range(0, n, k)) | {n - 1}
    todo = [(a, b) for a, b in zip(sorted(read), sorted(read)[1:]) if lab[a] != lab[b] and b - a > 1]
    while todo:
        nxt = []
        for a, b in todo:
            m = (a + b) // 2
            read.add(m)
            nxt += [(x, y) for x, y in ((a, m), (m, b)) if lab[x] != lab[y] and y - x > 1]
        todo = nxt
    return read


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = {c["key"]: c for c in load_clips() if c["split"] == "dev"}
    conds = {"C0": "dev_A/{k}/480p_b64_full", "S1a": "dev_B/{k}/480p_b64_S1a", "C1a": "dev_B/{k}/480p_b64_C1a",
             "S1b": "dev_B/{k}/480p_b64_S1b", "C1b": "dev_B/{k}/480p_b64_C1b", "C5": "dev_B/{k}/480p_b64_C5"}
    segs = {c: {k: segs_of(HERE / "runs" / (p.format(k=k)) / "segments.json") for k in clips} for c, p in conds.items()}
    keys = sorted(clips)
    gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in keys}

    # 1. 공통 채점 대상, 정답 기준
    vs_gt = {c: {k: (bounds_from_segs(segs[c][k], clips[k]), gt[k], clips[k]["n"]) for k in keys} for c in conds}
    r1 = {c: {**{m: round(v, 4) for m, v in tally(list(vs_gt[c].values())).items()}} for c in conds}
    for a, b in (("S1a", "C1a"), ("S1b", "C1b"), ("C1b", "C0"), ("C1a", "C0"), ("S1b", "C0")):
        r1[f"{a}-{b}_F1cm_ci"] = boot_diff(vs_gt[a], vs_gt[b], keys)
    # 2. Luna 자신(C0) 기준
    ref = {k: bounds_from_segs(segs["C0"][k], clips[k]) for k in keys}
    vs_l = {c: {k: (bounds_from_segs(segs[c][k], clips[k]), ref[k], clips[k]["n"]) for k in keys} for c in conds if c != "C0"}
    r2 = {c: {m: round(v, 4) for m, v in tally(list(vs_l[c].values())).items()} for c in vs_l}
    for a, b in (("S1a", "C1a"), ("S1b", "C1b")):
        r2[f"{a}-{b}_F1cm_ci"] = boot_diff(vs_l[a], vs_l[b], keys)
    (OUT / "common_mask.json").write_text(json.dumps(r1, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "vs_luna.json").write_text(json.dumps(r2, ensure_ascii=False, indent=1), encoding="utf-8")

    # 3. 흉내
    rows = []
    sims = [("U3", lambda c, n: set(range(0, n, 3)) | {n - 1}), ("U4", lambda c, n: set(range(0, n, 4)) | {n - 1}),
            ("U6", lambda c, n: set(range(0, n, 6)) | {n - 1}), ("U8", lambda c, n: set(range(0, n, 8)) | {n - 1}),
            ("S1_r4_m1_mid", lambda c, n: around(c["s1"]["4"], 1, n) | safety("mid", c["s1"]["4"], n)),
            ("S1_r4_m3_10", lambda c, n: around(c["s1"]["4"], 3, n) | safety("10", c["s1"]["4"], n))]
    sims += [(f"HY{k}", (lambda k: lambda c, n: (set(range(0, n, k)) | {n - 1}) | around(c["s1"]["4"], 1, n))(k)) for k in (4, 6, 8)]
    sims += [(f"TP{k}", (lambda k: lambda c, n, lab: two_pass(lab, n, k))(k)) for k in (4, 6, 8, 12)]
    for name, fn in sims:
        p_gt, p_l, read_n, tot, sh, sht = [], [], 0, 0, 0, 0
        for k in keys:
            c, n = clips[k], clips[k]["n"]
            lab = [norm(x) for x in per_second(segs["C0"][k], n)]
            read = fn(c, n, lab) if name.startswith("TP") else fn(c, n)
            read = {t for t in read if t < n}
            pred = bounds_from_labels(fill(lab, read, n), c)
            p_gt.append((pred, gt[k], n)); p_l.append((pred, ref[k], n))
            read_n += len(read); tot += n
            a, b = short_recall(pred, c); sh += a; sht += b
        g, l = tally(p_gt), tally(p_l)
        rows.append(dict(sim=name, read_pct=round(100 * read_n / tot, 1), F1_gt=round(g["F1"], 4), F1cm_gt=round(g["F1_cm"], 4),
                         F1_luna=round(l["F1"], 4), F1cm_luna=round(l["F1_cm"], 4), short_recall=round(sh / sht, 3), pred=g["pred"]))
    with (OUT / "sim.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps(r1, ensure_ascii=False)); print(json.dumps(r2, ensure_ascii=False))
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
