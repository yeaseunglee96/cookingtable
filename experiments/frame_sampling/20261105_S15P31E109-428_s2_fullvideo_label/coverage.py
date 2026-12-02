"""S15P31E109-428: 영상 전체 길이 커버리지와 판독 비용 추산(모델 호출 0).

조건
- 일정 간격 U1(1초마다 전부, 천장)·U2·U3·U4·U5
- S1 분당 r개(2·4·8) 지점 ±m초(1·2·3·5) + 안전 프레임(없음·8초마다·S1 사이 중간점) = S1_r{r}_m{m}[_8|_mid],
  그리고 클립마다 같은 장수의 일정 간격 = UC_r{r}_m{m}[_8|_mid]
지표(dev만, 정답 사용): 읽는 초 비율, 경계 관측(정답 경계 앞뒤 ±3초 안에 읽은 초가 양쪽 다 있음), 구간 관측(구간 안에 읽은 초가 하나 이상),
짧은 구간(5초 미만) 관측, 읽지 않은 빈 구간 길이. 앞 120초·120초 이후·전체로 나눠 본다.
test는 정답을 보지 않고 읽는 초 수만 세어 토큰을 추산한다(-399 test 480p·64장 묶음 실측 사진당 입력 825토큰).
정의·분할·함수는 -399 coverage.py에서 가져온다. 실행: python coverage.py → runs/coverage/{conditions.csv, cost.csv, summary.json}
"""
import csv
import importlib.util
import json
import math
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_spec = importlib.util.spec_from_file_location(  # -399 coverage.py(이 파일과 이름이 같아 경로로 불러온다)
    "coverage399", ROOT / "experiments/frame_sampling/20261103_S15P31E109-399_s2_ai100_s1margin/coverage.py")
_c399 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_c399)
DATA, SPLIT_SEED, around, uniform, observed, masked, safety = (_c399.DATA, _c399.SPLIT_SEED, _c399.around, _c399.uniform,
                                                               _c399.observed, _c399.masked, _c399.safety)

OUT = HERE / "runs" / "coverage"
CAND = HERE / "runs" / "s1_full" / "candidates"
RATES, MARGINS, STEPS = ("2", "4", "8"), (1, 2, 3, 5), (1, 2, 3, 4, 5)
SAFETY = ("none", "8", "mid")
TOK_PER_FRAME = 825


def split():
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    groups = sorted({c["source_key"] for c in man["clips"]})
    random.Random(SPLIT_SEED).shuffle(groups)
    dev_g = set(groups[:len(groups) // 2])
    return man, dev_g


def load(gt_test=False):
    """gt_test=True는 채점(score.py)에서만 쓴다. 커버리지 계산은 test 정답을 보지 않는다."""
    man, dev_g = split()
    sup = {c["clip_sha256"]: c for c in json.loads((DATA / "boundary-supervision.json").read_text(encoding="utf-8"))["clips"]}
    out = []
    for c in man["clips"]:
        key = c["clip_sha256"][:12]
        cand = json.loads((CAND / f"{key}.json").read_text(encoding="utf-8"))
        n = cand["seconds"]
        part = "dev" if c["source_key"] in dev_g else "test"
        rec = dict(key=key, n=n, part=part, s1={r: [p for p in cand["gemma__kts"][r] if p < n] for r in RATES})
        if part == "dev" or gt_test:
            unk = [tuple(x) for x in sup[c["clip_sha256"]]["unknown_boundary_intervals_closed_s"]]
            segs, segs_l = [], []
            for row in csv.DictReader((DATA / c["labels"]).read_text(encoding="utf-8").splitlines()):
                s, e = float(row["start_s"]), float(row["end_s"])
                if s < n:
                    segs.append((s, min(e, n))); segs_l.append((s, min(e, n), row["label"]))
            rec.update(segs=segs, segs_l=segs_l, gt=[s for s, _ in segs[1:] if not masked(s, unk)])
        out.append(rec)
    return out


def conds(c):
    n = c["n"]
    for k in STEPS:
        yield f"U{k}", set(range(0, n, k)) | {n - 1}
    for r in RATES:
        for m in MARGINS:
            for sf in SAFETY:  # 안전 프레임: 없음 · 8초마다 · 이웃 S1 지점(과 클립 양 끝) 사이 중간점 1장
                s = around(c["s1"][r], m, n) | safety(sf, c["s1"][r], n)
                tag = "" if sf == "none" else f"_{sf}"
                yield f"S1_r{r}_m{m}{tag}", s
                yield f"UC_r{r}_m{m}{tag}", uniform(n, len(s))


def gaps(read, n):
    t, out = sorted(read), []
    for a, b in zip([-1] + t, t + [n]):
        if b - a > 1:
            out.append(b - a - 1)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    clips = load()
    agg, cost = {}, {}
    for c in clips:
        for name, read in conds(c):
            k = cost.setdefault((name, c["part"]), dict(frames=0, secs=0))
            k["frames"] += len(read); k["secs"] += c["n"]
            if c["part"] != "dev":
                continue
            for part, lo, hi in (("앞 120초", 0, 120), ("120초 이후", 120, c["n"]), ("전체", 0, c["n"])):
                if hi <= lo:
                    continue
                a = agg.setdefault((name, part), dict(read=0, secs=0, gt=0, obs=0, seg=0, seen=0, short=0, short_seen=0, gaps=[]))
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
                if part == "전체":
                    a["gaps"] += gaps(read, c["n"])
    pct = lambda x, y: round(100 * x / y, 1) if y else None
    rows = []
    for (name, part), v in sorted(agg.items()):
        g = sorted(v["gaps"])
        rows.append(dict(condition=name, part=part, read_pct=pct(v["read"], v["secs"]), boundary_observed_pct=pct(v["obs"], v["gt"]),
                         segment_seen_pct=pct(v["seen"], v["seg"]), short_seen_pct=pct(v["short_seen"], v["short"]),
                         gap_median_s=g[len(g) // 2] if g else 0, gap_max_s=g[-1] if g else 0, gt_boundaries=v["gt"], seconds=v["secs"]))
    with (OUT / "conditions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    crow = [dict(condition=k[0], split=k[1], frames=v["frames"], read_pct=pct(v["frames"], v["secs"]),
                 est_input_tokens=v["frames"] * TOK_PER_FRAME) for k, v in sorted(cost.items())]
    with (OUT / "cost.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(crow[0])); w.writeheader(); w.writerows(crow)
    summ = {p: dict(clips=sum(c["part"] == p for c in clips), minutes=round(sum(c["n"] for c in clips if c["part"] == p) / 60, 1),
                    over_120=sum(c["part"] == p and c["n"] > 120 for c in clips)) for p in ("dev", "test")}
    (OUT / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(summ)


if __name__ == "__main__":
    main()
