"""S15P31E109-408 채점(모델 호출 0, 글 임베딩만 GPU). 사전 등록 6~8절.

판독 라벨(고른 초) → 구역 [lo, hi)의 1초 라벨로 채움(U·UI3a2: 앞 라벨 유지 = -376 score_v6.dense, I3a2: -376 sim.fill_s1)
→ -376 score_v6.signals 주 점수(동작·대상 임베딩 + desc 임베딩, 앞뒤 2초) → 상위 k초(2초 억제, 동점은 seed 20개로 깸)
→ 정답 경계와 일대일 매칭(-399 match_boundaries). k = 클립 구역의 채점 정답 경계 수(보조: 분당 4·8개).
실행(GPU, sentence-transformers): python score.py --split dev|test --run <실행ID>  →  runs/<run>/score/{summary.csv, verdict.json}
"""
import argparse
import csv
import json
import math
import pathlib
import random
import sys

import numpy as np

from coverage_v6 import coverage, cos_change as _cc, zn as _zn  # noqa: F401
from read_v6 import BATCH, MIN_LAST

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "20261103_S15P31E109-399_s2_ai100_s1margin"))
from analysis_d import match_boundaries  # noqa: E402  (-399와 같은 ±tol 일대일 매칭)

MODEL, REVISION = "google/embeddinggemma-2", "f9972ac22e696a105c482202646979e33e4b5a1e"
SEEDS, B, BOOT_SEED = range(20), 2000, 20261104
TOLS, MAIN_TOL, SHORT_S, SEAM_S = (2, 3, 5), 3, 5, 2
CONDS = ["U1", "U2", "U3", "I3a2", "UI3a2"]


def cos_change(e, w=2):  # -376 score_v6.cos_change
    n = len(e); c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0); s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w); a = (c[i] - c[a0]) / (i - a0); b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


zn = lambda s: (s - s[1:].mean()) / (s[1:].std() + 1e-9)


def pick(s, k, n, gap=2):  # -376 score_v6.pick. 반환: 구역 안 인덱스 i(초 i-1 → i 사이 경계 = 구간 시작 초 i)
    order = np.argsort(-s[1:], kind="stable") + 1; ch = []; taken = np.zeros(len(s) + gap + 1, bool)
    for i in order:
        if len(ch) >= k: break
        if not (1 < i < n - 1) or not np.isfinite(s[i]): continue
        if not taken[max(0, i - gap + 1):i + gap].any(): ch.append(int(i)); taken[i] = True
    return sorted(ch)


def fields(r):  # -376 score_v6.fields
    a, o, d = (r.get("action") or ""), str(r.get("object") or "").strip(), (r.get("desc") or "")[:200]
    return {"act": a, "objraw": o.lower(), "vo": f"{a} {o}".strip() or "nothing", "obj": o or "nothing", "desc": d or "nothing"}


akey = lambda r: f"{r.get('action')}|{r.get('object')}"


def fill(rows, lo, hi, s1=None):
    """고른 초의 판독 → [lo, hi) 1초 라벨. 실패 초는 판독 없음으로 본다. s1이 있으면 -376 fill_s1(라벨이 다른 이웃 사이 S1 최고점에서 전환)."""
    byt = {int(r["t"]): r for r in rows if not r.get("failed")}
    pts = sorted(t for t in byt if lo <= t < hi)
    if not pts:
        return [fields({})] * (hi - lo)
    out = [None] * (hi - lo)
    for t in range(lo, pts[0]):
        out[t - lo] = byt[pts[0]]
    for a, b in zip(pts, pts[1:]):
        cut = b
        if s1 is not None and akey(byt[a]) != akey(byt[b]) and b - a > 1:
            cut = a + 1 + int(np.argmax(s1[a + 1:b + 1]))
        for t in range(a, b):
            out[t - lo] = byt[a] if t < cut else byt[b]
    for t in range(pts[-1], hi):
        out[t - lo] = byt[pts[-1]]
    return [fields(r) for r in out]


def seams(secs):  # read_v6.label과 같은 묶음 규칙으로 호출이 바뀌는 첫 초
    ch = [secs[i:i + BATCH] for i in range(0, len(secs), BATCH)]
    if len(ch) > 1 and len(ch[-1]) < MIN_LAST:
        last = ch.pop(); ch[-1] += last
    return [c[0] for c in ch[1:]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["dev", "test"])
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    plan = json.loads((HERE / "selections" / f"{a.split}.json").read_text(encoding="utf-8"))
    run = HERE / "runs" / a.run
    clips = {c["key"]: c for c in coverage.load_clips()}
    keys = sorted(plan["region"])
    names = CONDS + ["UI3a2F"] + (["U1r"] if a.split == "test" else [])
    lab, have = {}, {}
    for k in keys:
        lo, hi = plan["region"][k]
        s1 = np.asarray(json.loads((HERE / "selections" / "s1" / f"{k}.json").read_text(encoding="utf-8")))
        for nm in names:
            src = {"UI3a2F": "UI3a2"}.get(nm, nm)
            p = run / k / src / "labels.json"
            if not p.exists():
                continue
            rows = json.loads(p.read_text(encoding="utf-8"))
            lab[(nm, k)] = fill(rows, lo, hi, s1 if nm in ("I3a2", "UI3a2F") else None)
            have.setdefault(nm, []).append(k)
    texts = sorted({x[f] for v in lab.values() for x in v for f in ("vo", "obj", "desc")})
    cache = run / "score" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    if (cache / "texts.json").exists() and json.loads((cache / "texts.json").read_text(encoding="utf-8")) == texts:
        E = np.load(cache / "E.npy")
    else:
        import torch
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer(MODEL, revision=REVISION, device="cuda", config_kwargs={"audio_config": None}, model_kwargs={"torch_dtype": torch.float32})
        E = m.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
        np.save(cache / "E.npy", E); (cache / "texts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    idx = {t: i for i, t in enumerate(texts)}
    emb = lambda rows, f: E[[idx[r[f]] for r in rows]]

    gt, short, seam = {}, {}, {}
    for k in keys:
        lo, hi = plan["region"][k]; c = clips[k]
        gt[k] = [s - lo for s, _ in c["gt"] if lo + 1 < s < hi - 1]  # 구역 처음·끝 1초 제외, 마스크는 load_clips가 이미 뺌
        short[k] = {s - lo for s, e, _ in c["segs"][1:] if e - s < SHORT_S and lo + 1 < s < hi - 1}
        seam[k] = sorted({t - lo for nm in CONDS for t in seams(plan["conds"][nm][k])})
    masked = lambda k, i: coverage.masked(i + plan["region"][k][0], clips[k]["unk"])

    picks = {}  # (nm, rule, k, seed) -> 경계 인덱스
    tie = {}
    for (nm, k), rows in lab.items():
        n = len(rows)
        B_ = zn(cos_change(emb(rows, "vo"))) + zn(cos_change(emb(rows, "obj")))
        s = B_ + zn(cos_change(emb(rows, "desc")))
        s = np.array([v if not masked(k, i) else -np.inf for i, v in enumerate(s)])
        fin = s[np.isfinite(s)]
        tie[(nm, k)] = 1 - len(np.unique(np.round(fin, 9))) / max(1, len(fin))
        for rule, kk in (("k=정답 수", len(gt[k])), ("분당 4개", max(1, round(4 * n / 60))), ("분당 8개", max(1, round(8 * n / 60)))):
            for sd in SEEDS:
                picks[(nm, rule, k, sd)] = pick(s + np.random.default_rng(sd).uniform(0, 1e-7, n), kk, n)

    def counts(nm, rule, k, sd, tol, ref=None, drop_seam=False):
        p, r = picks[(nm, rule, k, sd)], (gt[k] if ref is None else ref)
        if drop_seam:
            far = lambda t: all(abs(t - x) > SEAM_S for x in seam[k])
            p, r = [t for t in p if far(t)], [t for t in r if far(t)]
        m = match_boundaries(p, r, tol)
        return len(m), len(p), len(r), sum(1 for _, g in m if g in short[k]), sum(1 for g in r if g in short[k])

    def f1(nm, rule, ks, tol=MAIN_TOL, **kw):
        vals = []
        for sd in SEEDS:
            tp = pp = rr = 0
            for k in ks:
                t, p, r, _, _ = counts(nm, rule, k, sd, tol, **kw); tp += t; pp += p; rr += r
            vals.append(2 * tp / (pp + rr) if pp + rr else 0)
        return float(np.mean(vals)), min(vals), max(vals)

    out = run / "score"
    rows_out = []
    for rule in ("k=정답 수", "분당 4개", "분당 8개"):
        for nm in names:
            ks = [k for k in keys if k in have.get(nm, [])]
            if not ks:
                continue
            row = dict(rule=rule, cond=nm, clips=len(ks), gt=sum(len(gt[k]) for k in ks))
            for tol in TOLS:
                m_, lo_, hi_ = f1(nm, rule, ks, tol)
                row[f"F1_{tol}s"] = round(m_, 3)
                if tol == MAIN_TOL:
                    row["F1_3s_seed_min"], row["F1_3s_seed_max"] = round(lo_, 3), round(hi_, 3)
            row["F1_3s_no_seam"] = round(f1(nm, rule, ks, drop_seam=True)[0], 3)
            sh = [counts(nm, rule, k, sd, MAIN_TOL) for k in ks for sd in SEEDS]
            row["short_recall_3s"] = round(sum(x[3] for x in sh) / max(1, sum(x[4] for x in sh)), 3)
            if nm != "U1" and all(k in have.get("U1", []) for k in ks):
                fid = []
                for sd in SEEDS:
                    tp = pp = rr = 0
                    for k in ks:
                        t, p, r, _, _ = counts(nm, rule, k, sd, MAIN_TOL, ref=picks[("U1", rule, k, sd)]); tp += t; pp += p; rr += r
                    fid.append(2 * tp / (pp + rr) if pp + rr else 0)
                row["agree_U1_3s"] = round(float(np.mean(fid)), 3)
            row["tie_share"] = round(float(np.mean([tie[(nm, k)] for k in ks])), 3)
            rows_out.append(row)
    cost = []
    for nm in CONDS + (["U1r"] if a.split == "test" else []):
        ss = [json.loads((run / k / nm / "summary.json").read_text(encoding="utf-8")) for k in keys if (run / k / nm / "summary.json").exists()]
        if not ss:
            continue
        secs = sum(plan["region"][s["clip"]][1] - plan["region"][s["clip"]][0] for s in ss)
        lat = sorted(x for s in ss for x in s["call_elapsed_s"])
        q = lambda x: lat[min(len(lat) - 1, int(x * len(lat)))]
        cost.append(dict(cond=nm, clips=len(ss), minutes=round(secs / 60, 1), frames_pct=round(100 * sum(s["frames_sent"] for s in ss) / secs, 1),
                         calls=sum(s["calls"] for s in ss), input_tokens=sum(s["input_tokens"] for s in ss),
                         input_tokens_per_min=round(sum(s["input_tokens"] for s in ss) / (secs / 60)),
                         output_tokens=sum(s["output_tokens"] for s in ss), failed_seconds=sum(s["failed_seconds"] for s in ss),
                         call_s_p50=q(0.5), call_s_p95=q(0.95), call_s_per_video_min=round(sum(lat) / (secs / 60), 1)))
    with (out / "summary.csv").open("w", newline="\n", encoding="utf-8") as f:
        cols = sorted({c for r in rows_out for c in r}, key=lambda c: list(rows_out[0]).index(c) if c in rows_out[0] else 99)
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n"); w.writeheader(); w.writerows(rows_out)
    with (out / "cost.csv").open("w", newline="\n", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cost[0]), lineterminator="\n"); w.writeheader(); w.writerows(cost)

    full = [k for k in keys if all(k in have.get(nm, []) for nm in CONDS)]
    rng = random.Random(BOOT_SEED); samples = [[rng.choice(full) for _ in full] for _ in range(B)]
    rule = "k=정답 수"

    def diff(x, y, ks=full):
        d = f1(x, rule, ks)[0] - f1(y, rule, ks)[0]
        v = sorted(f1(x, rule, s)[0] - f1(y, rule, s)[0] for s in samples) if ks is full else None
        return round(d, 3), ([round(v[int(.025 * B)], 3), round(v[int(.975 * B) - 1], 3)] if v else None)

    ver = {"clips": len(full), "rule": rule, "tol_s": MAIN_TOL}
    d, ci = diff("I3a2", "UI3a2")
    ver["H1 I3a2F-UI3a2"] = dict(diff=d, ci95=ci, verdict="S1 배분 이득" if ci[0] > 0 and d >= 0.03 else "S1 배분 손해" if ci[1] < 0 else "구별 안 됨")
    for nm, h in (("U2", "H2a"), ("U3", "H2b")):
        d, ci = diff(nm, "U1")
        ver[f"{h} {nm}-U1"] = dict(diff=d, ci95=ci, verdict=f"{nm[1]}초 유지" if ci[0] >= -0.03 else f"{nm[1]}초 손실")
    d, ci = diff("I3a2", "U3"); ver["참고 I3a2F-U3"] = dict(diff=d, ci95=ci)
    d, ci = diff("UI3a2F", "UI3a2"); ver["보조 UI3a2F-UI3a2(채우기 효과)"] = dict(diff=d, ci95=ci)
    d, ci = diff("I3a2", "UI3a2F"); ver["보조 I3a2F-UI3a2F(배분 효과)"] = dict(diff=d, ci95=ci)
    if a.split == "test":
        rr = [k for k in plan["reread_U1"] if k in have.get("U1r", [])]
        if rr:
            ver["U1r-U1 (판독 흔들림, 10클립)"] = dict(diff=round(f1("U1r", rule, rr)[0] - f1("U1", rule, rr)[0], 3), clips=len(rr))
    (out / "verdict.json").write_text(json.dumps(ver, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows_out:
        print(r)
    for r in cost:
        print(r)
    print(json.dumps(ver, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
