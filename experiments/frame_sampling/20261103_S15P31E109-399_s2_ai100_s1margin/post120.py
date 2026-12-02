"""S15P31E109-399 H: 120초 이후 구간 실제 판독 준비와 채점(사전 등록 H).

prep : dev 중 -400 임베딩이 있고 길이 ≥ 300초인 클립에서 seed 20261104로 12개를 뽑고, 클립마다 [120, 길이−120) 안에서
       2분 창 시작을 seed로 고른다. 창 120초를 480p 1fps 프레임으로 뽑아 cache/<clip>_w<시작>/480p/frames/0000.jpg…(창 기준 초).
       선택 파일(창 기준 초): full / S1m3_10(S1 ±3초 + 10초 안전) / U_S1m3_10(같은 장수 균등) / HY4(4초 균등 + S1 ±1초) / U_HY4.
       S1 = runs/s1_full(-400 EmbeddingGemma-2 Gemma·KTS, 클립 전체 길이 분당 4개)에서 창 안의 지점만 창 기준으로 옮긴 것.
eval : 정답 labels.ai.csv를 창 기준으로 옮겨(마스크도 같이) 채점. 공통 마스크 = 정답 마스크 + 64초 ±1초.
실행: python post120.py prep  →  read_luna.py로 판독  →  python post120.py eval
"""
import csv
import json
import math
import pathlib
import random
import subprocess
import sys

from coverage import DATA, SPLIT_SEED, around, safety, uniform, masked

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/boundary_eval"))
from boundary_eval import match_boundaries  # noqa: E402
from score import count_match  # noqa: E402

SEED, N_CLIPS, WIN, MIN_LEN = 20261104, 12, 120, 300
SEL = HERE / "selections" / "post120"
CAND = HERE / "runs" / "s1_full" / "candidates"


def manifest():
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    groups = sorted({c["source_key"] for c in man["clips"]})
    random.Random(SPLIT_SEED).shuffle(groups)
    dev_g = set(groups[:len(groups) // 2])
    return [c for c in man["clips"] if c["source_key"] in dev_g]


def prep():
    SEL.mkdir(parents=True, exist_ok=True)
    pool = []
    for c in manifest():
        k = c["clip_sha256"][:12]
        p = CAND / f"{k}.json"
        if p.exists() and json.loads(p.read_text(encoding="utf-8"))["seconds"] >= MIN_LEN:
            pool.append(c)
    rng = random.Random(SEED)
    pick = sorted(rng.sample(sorted(pool, key=lambda c: c["clip_sha256"]), N_CLIPS), key=lambda c: c["clip_sha256"])
    plan, sels = [], {n: {} for n in ("full", "S1m3_10", "U_S1m3_10", "HY4", "U_HY4")}
    for c in pick:
        k = c["clip_sha256"][:12]
        cand = json.loads((CAND / f"{k}.json").read_text(encoding="utf-8"))
        start = rng.randrange(WIN, cand["seconds"] - WIN)
        name = f"{k}_w{start}"
        a = [p - start for p in cand["gemma__kts"]["4"] if start <= p < start + WIN]
        out = HERE / "cache" / name / "480p" / "frames"
        out.mkdir(parents=True, exist_ok=True)
        if not any(out.iterdir()):
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(WIN), "-i", str(DATA / c["video"]), "-an",
                            "-vf", "fps=1,scale=-2:480", "-q:v", "3", "-start_number", "0", str(out / "%04d.jpg")], check=True)
        n = min(WIN, len(list(out.glob("*.jpg"))))
        s1 = around(a, 3, n) | safety("10", a, n)
        hy = (set(range(0, n, 4)) | {n - 1}) | around(a, 1, n)
        for nm, r in (("full", set(range(n))), ("S1m3_10", s1), ("U_S1m3_10", uniform(n, len(s1))), ("HY4", hy), ("U_HY4", uniform(n, len(hy)))):
            sels[nm][name] = sorted(t for t in r if t < n)
        plan.append(dict(window=name, clip=k, start=start, frames=n, s1_points=len(a), duration_s=c["duration_s"]))
    for nm, s in sels.items():
        (SEL / f"{nm}.json").write_text(json.dumps(s), encoding="utf-8")
    (SEL / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    secs = sum(p["frames"] for p in plan)
    print(json.dumps(plan, ensure_ascii=False))
    print({nm: round(100 * sum(len(v) for v in s.values()) / secs, 1) for nm, s in sels.items()})


def window_truth(c, start, n):
    sup = {x["clip_sha256"]: x for x in json.loads((DATA / "boundary-supervision.json").read_text(encoding="utf-8"))["clips"]}
    unk = [(a - start, b - start) for a, b in sup[c["clip_sha256"]]["unknown_boundary_intervals_closed_s"]] + [(-1, 1), (n - 1, n + 1), (63, 65)]
    segs = []
    for row in csv.DictReader((DATA / c["labels"]).read_text(encoding="utf-8").splitlines()):
        s, e = float(row["start_s"]) - start, float(row["end_s"]) - start
        if e > 0 and s < n:
            segs.append((max(0.0, s), min(float(n), e)))
    gt = [s for s, _ in segs[1:] if 0 < s < n and not masked(s, unk)]
    return gt, segs, unk


def evaluate():
    plan = json.loads((SEL / "plan.json").read_text(encoding="utf-8"))
    man = {c["clip_sha256"][:12]: c for c in manifest()}
    conds = [("1fps 전부", "480p_b64_full"), ("S1 ±3초+10초", "480p_b64_S1m3_10"), ("같은 양 균등", "480p_b64_U_S1m3_10"),
             ("균등4초+S1±1초", "480p_b64_HY4"), ("같은 양 균등(HY4 짝)", "480p_b64_U_HY4")]
    truth = {p["window"]: window_truth(man[p["clip"]], p["start"], p["frames"]) for p in plan}
    ref = {}
    rows = []
    for name, folder in conds:
        tp = p = r = tpc = pc = 0; errs = []; sh = sht = 0; fr = secs = tok = 0; rtp = rr = 0
        for w in plan:
            win, n = w["window"], w["frames"]
            gt, segs, unk = truth[win]
            d = HERE / "runs" / "post120" / win / folder
            sg = sorted(json.loads((d / "segments.json").read_text(encoding="utf-8")), key=lambda s: float(s["start_s"]))
            pred = [float(s["start_s"]) for s in sg[1:] if 0 < float(s["start_s"]) < n and not masked(float(s["start_s"]), unk)]
            if folder.endswith("full"):
                ref[win] = pred
            m = match_boundaries(pred, gt, 3)
            tp += len(m); p += len(pred); r += len(gt)
            cm = count_match(pred, len(gt), n); tpc += len(match_boundaries(cm, gt, 3)); pc += len(cm)
            errs += [abs(a - b) for a, b in match_boundaries(pred, gt, 5)]
            hit = {g for _, g in m}
            for s, e in segs[1:]:
                if e - s < 5 and s in gt:
                    sht += 1; sh += s in hit
            rtp += len(match_boundaries(pred, ref.get(win, []), 3)); rr += len(ref.get(win, []))
            rec = json.loads((d / "receipt.json").read_text(encoding="utf-8"))
            fr += rec["frames"]; secs += n; tok += rec["input_tokens"]
        rows.append(dict(condition=name, frames_pct=round(100 * fr / secs, 1), input_tokens_per_min=round(tok / (secs / 60)),
                         recall_gt=round(tp / r, 3), precision=round(tp / p, 3) if p else 0, F1cm=round(2 * tpc / (pc + r), 3),
                         mean_err_s=round(sum(errs) / len(errs), 2) if errs else None, short_recall=round(sh / sht, 3) if sht else None,
                         recall_vs_1fps=round(rtp / rr, 3) if rr else None, gt_boundaries=r, pred=p))
    out = HERE / "runs" / "post120"
    with (out / "compare.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    {"prep": prep, "eval": evaluate}[sys.argv[1]]()
