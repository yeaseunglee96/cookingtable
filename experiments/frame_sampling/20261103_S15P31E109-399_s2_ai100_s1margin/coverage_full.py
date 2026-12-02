"""S15P31E109-399 G: 클립 전체 길이 커버리지(모델 호출 0). S1 = -400 EmbeddingGemma-2 임베딩으로 만든 Gemma·KTS(runs/s1_full).

coverage.py와 같은 정의(경계 관측 = 정답 경계 앞뒤 ±3초 안에 읽은 초가 양쪽 다 있음, 구간 관측 = 구간 안에 읽은 초가 하나 이상)를
클립 전체에서 계산하고, 앞 120초와 그 뒤를 나눠 보고한다. dev 클립 중 -400 임베딩이 있는 것만(test는 보지 않음).
조건: S1 분당 4개 × 마진 ±1·3·5초 × 안전 프레임(없음·10초·15초·중간점) + 칸마다 같은 장수 균등 + 균등4초+S1±1(HY4) + 같은 양 균등.
실행: python coverage_full.py → runs/coverage_full/{conditions.csv, summary.json}
"""
import csv
import json
import math
import pathlib
import random

from coverage import DATA, SPLIT_SEED, around, safety, uniform, observed, masked

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "runs" / "coverage_full"
CAND = HERE / "runs" / "s1_full" / "candidates"


def load():
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    sup = {c["clip_sha256"]: c for c in json.loads((DATA / "boundary-supervision.json").read_text(encoding="utf-8"))["clips"]}
    groups = sorted({c["source_key"] for c in man["clips"]})
    random.Random(SPLIT_SEED).shuffle(groups)
    dev_g = set(groups[:len(groups) // 2])
    out = []
    for c in man["clips"]:
        key = c["clip_sha256"][:12]
        if c["source_key"] not in dev_g or not (CAND / f"{key}.json").exists():
            continue
        cand = json.loads((CAND / f"{key}.json").read_text(encoding="utf-8"))
        n = cand["seconds"]
        unk = [tuple(x) for x in sup[c["clip_sha256"]]["unknown_boundary_intervals_closed_s"]]
        segs = []
        for row in csv.DictReader((DATA / c["labels"]).read_text(encoding="utf-8").splitlines()):
            s, e = float(row["start_s"]), float(row["end_s"])
            if s < n:
                segs.append((s, min(e, n)))
        gt = [s for s, _ in segs[1:] if not masked(s, unk)]
        out.append(dict(key=key, n=n, gt=gt, segs=segs, s1=[p for p in cand["gemma__kts"]["4"] if p < n]))
    return out


def conds(c):
    n, a = c["n"], c["s1"]
    for m in (1, 3, 5):
        for sf in ("none", "10", "15", "mid"):
            r = around(a, m, n) | safety(sf, a, n)
            yield f"S1_m{m}_{sf}", r
            yield f"U~S1_m{m}_{sf}", uniform(n, len(r))
    hy = (set(range(0, n, 4)) | {n - 1}) | around(a, 1, n)
    yield "HY4", hy
    yield "U~HY4", uniform(n, len(hy))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = load()
    agg = {}
    for c in clips:
        for name, read in conds(c):
            for part, lo, hi in (("앞 120초", 0, 120), ("120초 이후", 120, c["n"]), ("전체", 0, c["n"])):
                if hi <= lo:
                    continue
                a = agg.setdefault((name, part), dict(read=0, secs=0, gt=0, obs=0, seg=0, seen=0, short=0, short_seen=0))
                rd = {t for t in read if lo <= t < hi}
                a["read"] += len(rd); a["secs"] += hi - lo
                g = [b for b in c["gt"] if lo <= b < hi]
                a["gt"] += len(g); a["obs"] += sum(observed(b, read, 3) for b in g)
                for s, e in c["segs"]:
                    if lo <= s < hi and e > s:
                        seen = any(math.floor(s) <= t < math.ceil(e) for t in read)
                        a["seg"] += 1; a["seen"] += seen
                        if e - s < 5:
                            a["short"] += 1; a["short_seen"] += seen
    rows = [dict(condition=k[0], part=k[1], read_pct=round(100 * v["read"] / v["secs"], 1),
                 boundary_observed_pct=round(100 * v["obs"] / v["gt"], 1) if v["gt"] else None,
                 segment_seen_pct=round(100 * v["seen"] / v["seg"], 1), short_seen_pct=round(100 * v["short_seen"] / v["short"], 1) if v["short"] else None,
                 gt_boundaries=v["gt"], seconds=v["secs"]) for k, v in sorted(agg.items())]
    with (OUT / "conditions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    summ = dict(clips=len(clips), seconds=sum(c["n"] for c in clips), minutes_after_120=round(sum(max(0, c["n"] - 120) for c in clips) / 60, 1))
    (OUT / "summary.json").write_text(json.dumps(summ, ensure_ascii=False), encoding="utf-8")
    print(summ)
    by = {(r["condition"], r["part"]): r for r in rows}
    for name in ["S1_m1_none", "S1_m1_mid", "S1_m3_none", "S1_m3_10", "S1_m5_none", "HY4"]:
        for part in ("앞 120초", "120초 이후"):
            s, u = by.get((name, part)), by.get(("U~" + name, part))
            if s:
                print(f"{name:11} {part:7} 읽음 {s['read_pct']:5}% | 경계관측 S1 {s['boundary_observed_pct']} 균등 {u['boundary_observed_pct']} | 짧은구간 S1 {s['short_seen_pct']} 균등 {u['short_seen_pct']}")


if __name__ == "__main__":
    main()
