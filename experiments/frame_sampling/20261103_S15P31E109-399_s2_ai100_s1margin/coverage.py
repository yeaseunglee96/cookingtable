"""S15P31E109-399 1단계: 모델 호출 없이 '어느 초를 VLM에 보낼지'만 계산한다.

전 구간 1fps 대비 읽는 초 비율, 정답 경계·구간이 읽은 초로 관측되는 비율, 읽지 않는 빈 구간을 조건별로 낸다.
S1 = -314 Gemma·KTS 후보(각 클립 앞 120초). 정답 = labels.ai.csv(미검수 Gemini 참조), boundary-supervision 마스크 적용.
실행: python coverage.py   →  runs/coverage/{conditions.csv, per_clip.csv, gaps.csv, gap_labels.csv}
"""
import csv
import json
import math
import pathlib
import random
import statistics

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / "data/ai_training_100_20261021"
CAND = ROOT / "experiments/boundary_detection/20261029_S15P31E109-314_s1_ai100_confirm/runs/ai100_v2/candidates"
OUT = HERE / "runs/coverage"

CAP_S = 120                 # -314 config_v2 cap_s
RATES = ("2", "4", "8")     # S1 분당 후보 수(-314 budgets_per_min)
MARGINS = (1, 3, 5)         # 분할 지점 전후 ±초
SAFETY = ("none", "10", "15", "mid")  # 안전 프레임: 없음 / 고정 간격 / 이웃 S1 경계 사이 중간점 1장
TOLS = (1, 3, 5)            # 경계 관측 허용 오차(초)
SHORT_S = 5                 # 짧은 구간 기준(초)
SPLIT_SEED = 20261102       # -376 sim.py ai100_split 과 같은 분할
RAND_SEEDS = range(5)


# ---------- 자료 ----------

def masked(t, unk):
    return any(a <= t <= b for a, b in unk)


def load_clips():
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    sup = {c["clip_sha256"]: c for c in json.loads((DATA / "boundary-supervision.json").read_text(encoding="utf-8"))["clips"]}
    groups = sorted({c["source_key"] for c in man["clips"]})
    random.Random(SPLIT_SEED).shuffle(groups)
    dev_g = set(groups[:len(groups) // 2])
    clips = []
    for c in man["clips"]:
        sha = c["clip_sha256"]
        n = int(min(CAP_S, math.floor(c["duration_s"])))
        unk = [tuple(x) for x in sup[sha]["unknown_boundary_intervals_closed_s"]]
        if c["duration_s"] > CAP_S:
            unk.append((CAP_S - 1, CAP_S))  # 잘린 끝(-314 cap_edge)
        segs = []
        for row in csv.DictReader((DATA / c["labels"]).read_text(encoding="utf-8").splitlines()):
            s, e = float(row["start_s"]), float(row["end_s"])
            if s < n:
                segs.append((s, min(e, n), row["label"]))
        gt = [(s, lab) for s, _, lab in segs[1:] if not masked(s, unk)]
        s1 = json.loads((CAND / f"{sha[:12]}.json").read_text(encoding="utf-8"))["methods"]["gemma__kts"]
        clips.append(dict(key=sha[:12], n=n, dur=c["duration_s"], split="dev" if c["source_key"] in dev_g else "test",
                          unk=unk, segs=segs, gt=gt, s1={r: [p for p in s1[r] if p < n] for r in RATES}))
    return clips


# ---------- 읽을 초 고르기 ----------

def around(points, m, n):
    read = set()
    for p in points:
        read |= set(range(max(0, math.floor(p - m)), min(n, math.ceil(p + m) + 1)))
    return read


def safety(kind, anchors, n):
    if kind == "none" or n == 0:
        return set()
    if kind == "mid":
        edges = [0.0] + sorted(anchors) + [float(n - 1)]
        return {min(n - 1, int(round((a + b) / 2))) for a, b in zip(edges, edges[1:]) if b > a}
    return set(range(0, n, int(kind)))


def uniform(n, k):
    if k <= 0:
        return set()
    if k >= n:
        return set(range(n))
    return {int(round(i * (n - 1) / (k - 1))) for i in range(k)} if k > 1 else {n // 2}


# ---------- 측정 ----------

def observed(b, read, tol):
    """경계 b(초 경계 시각)의 앞뒤를 tol초 안에서 모두 봤는가. 1fps 전 구간이면 항상 참."""
    left = any((b - tol) <= t < b for t in read)
    right = any(b <= t <= (b + tol) for t in read)
    return left and right


def gaps_of(read, n):
    out, start = [], None
    for t in range(n):
        if t not in read and start is None:
            start = t
        if t in read and start is not None:
            out.append((start, t - 1)); start = None
    if start is not None:
        out.append((start, n - 1))
    return out


def measure(clip, read):
    n = clip["n"]
    res = dict(read=len(read), n=n)
    for tol in TOLS:
        res[f"obs{tol}"] = sum(observed(b, read, tol) for b, _ in clip["gt"])
    segs = [(s, e) for s, e, _ in clip["segs"] if e > s]
    seen = [any(math.floor(s) <= t < math.ceil(e) for t in read) for s, e in segs]
    res["seg"], res["seg_seen"] = len(segs), sum(seen)
    short = [x for (s, e), x in zip(segs, seen) if e - s < SHORT_S]
    res["short"], res["short_seen"] = len(short), sum(short)
    res["gaps"] = gaps_of(read, n)
    return res


def conditions(clip):
    """(조건 이름, 계열, 읽는 초) 를 낸다. 대조군은 같은 클립의 S1 조건과 읽는 초 수를 맞춘다."""
    n, out = clip["n"], []
    out.append(("C0_full", "C0", set(range(n))))
    for r in RATES:
        anchors = clip["s1"][r]
        for m in MARGINS:
            for sf in SAFETY:
                name = f"S1_r{r}_m{m}_{sf}"
                read = around(anchors, m, n) | safety(sf, anchors, n)
                out.append((name, "S1", read))
                k = len(read)
                out.append((f"C1_uniform~{name}", "C1", uniform(n, k)))
                for sd in RAND_SEEDS:
                    rng = random.Random(f"{clip['key']}|{name}|{sd}")
                    out.append((f"C2_random~{name}#{sd}", "C2", set(rng.sample(range(n), min(k, n)))))
                    fake = sorted(rng.uniform(0, max(n - 1, 0)) for _ in anchors)
                    out.append((f"C3_randanchor~{name}#{sd}", "C3", around(fake, m, n) | safety(sf, fake, n)))
                gt_pts = [b for b, _ in clip["gt"]]
                out.append((f"C4_oracle_r{r}_m{m}_{sf}", "C4", around(gt_pts, m, n) | safety(sf, gt_pts, n)))
        for sf in ("10", "15", "mid"):
            out.append((f"C6_safety_r{r}_{sf}", "C6", safety(sf, anchors, n)))
    out.append(("C5_m2_n8_r4", "C5", around(clip["s1"]["4"], 2, n) | safety("8", clip["s1"]["4"], n)))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = load_clips()
    agg, per_clip_rows, gap_rows, gap_label = {}, [], [], {}
    for clip in clips:
        for name, fam, read in conditions(clip):
            base = name.split("#")[0]
            r = measure(clip, read)
            for split in (clip["split"], "all"):
                a = agg.setdefault((base, split), dict(fam=fam, reps=set(), read=0, n=0, gt=0, seg=0, seg_seen=0,
                                                       short=0, short_seen=0, gaplens=[], **{f"obs{t}": 0 for t in TOLS}))
                a["reps"].add(name)
                for k in ("read", "n", "seg", "seg_seen", "short", "short_seen", *[f"obs{t}" for t in TOLS]):
                    a[k] += r[k]
                a["gt"] += len(clip["gt"])
                a["gaplens"] += [e - s + 1 for s, e in r["gaps"]]
            if fam in ("S1", "C0", "C5"):
                per_clip_rows.append(dict(condition=name, clip=clip["key"], split=clip["split"], n=clip["n"],
                                          read=r["read"], gt=len(clip["gt"]), obs3=r["obs3"], gaps=len(r["gaps"])))
                for s, e in r["gaps"]:
                    inside = [(b, lab) for b, lab in clip["gt"] if s <= b <= e + 1]
                    gap_rows.append(dict(condition=name, clip=clip["key"], split=clip["split"], start=s, end=e,
                                         length=e - s + 1, gt_inside=len(inside), labels=" | ".join(l for _, l in inside)))
                    for _, lab in inside:
                        gap_label[(name, lab)] = gap_label.get((name, lab), 0) + 1
    rows = []
    for (base, split), a in sorted(agg.items()):
        reps = len(a["reps"])
        gl = sorted(a["gaplens"])
        row = dict(condition=base, family=a["fam"], split=split, reps=reps,
                   read_pct=round(100 * a["read"] / a["n"], 2), call_cut_pct=round(100 - 100 * a["read"] / a["n"], 2),
                   **{f"obs{t}_pct": round(100 * a[f"obs{t}"] / a["gt"], 2) if a["gt"] else None for t in TOLS},
                   seg_seen_pct=round(100 * a["seg_seen"] / a["seg"], 2),
                   short_seen_pct=round(100 * a["short_seen"] / a["short"], 2) if a["short"] else None,
                   gaps_per_clip=round(len(gl) / (reps * 0 + max(1, a["n"] and len({1}))), 2) if False else None,
                   gap_median_s=gl[len(gl) // 2] if gl else 0, gap_p90_s=gl[int(len(gl) * 0.9)] if gl else 0,
                   gap_max_s=gl[-1] if gl else 0)
        row.pop("gaps_per_clip")
        rows.append(row)
    def dump(name, data):
        if not data:
            return
        with (OUT / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader(); w.writerows(data)
    dump("conditions.csv", rows)
    dump("per_clip.csv", per_clip_rows)
    dump("gaps.csv", gap_rows)
    dump("gap_labels.csv", [dict(condition=c, label=l, count=k) for (c, l), k in sorted(gap_label.items(), key=lambda x: (x[0][0], -x[1]))])
    summary = dict(clips=len(clips), dev=sum(c["split"] == "dev" for c in clips), test=sum(c["split"] == "test" for c in clips),
                   gt_boundaries=sum(len(c["gt"]) for c in clips), seconds=sum(c["n"] for c in clips))
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
