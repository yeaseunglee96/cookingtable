"""S15P31E109-408 0단계(모델 호출 0): 조건별로 어느 초를 판독기에 보낼지와, 정답 경계 앞뒤를 사진으로 봤는지 센다.

조건
- U1·U2·U3·U4: 1·2·3·4초마다(-376 sim.uniform과 같이 0초부터 k초 간격 + 마지막 초)
- I3a2: -376 sim.its(k=3, alpha=2)를 그대로 옮김. S1 강도 = zn(cos_change(임베딩, 3)).
    S1 임베딩은 -400 EmbeddingGemma-2(1fps, 초 수 × 768). -376이 쓴 CLIP ViT-B/16은 이 PC에 없어 인코더가 다르다.
- UI3a2: I3a2와 클립마다 같은 장수의 균등 간격(-399 coverage.uniform)
- I3a2_lfuse(참고): -375 runs/ai100_strength의 lfuse 강도. 1초 전체 Luna 판독 라벨이 들어간 점수라 S2 입력으로 쓸 수 없고 상한 참고용이다.
정답·마스크·분할은 -399 coverage.load_clips(CAP_S만 전체 길이로)와 같다. 구역: 앞 120초 / 120초 이후.
실행(numpy 필요): python coverage_v6.py --emb <-400 emb 폴더>  →  runs/coverage/summary.csv
"""
import argparse
import csv
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
E399 = ROOT / "experiments/frame_sampling/20261103_S15P31E109-399_s2_ai100_s1margin"
STRENGTH375 = ROOT / "experiments/boundary_detection/20261102_S15P31E109-375_s1_strength/runs/ai100_strength"
sys.path.insert(0, str(E399))
import coverage  # noqa: E402

coverage.CAP_S = 10 ** 6  # 클립 전체 길이
SHORT_S = 5


def cos_change(e, w=1):  # -375 scorers.cos_change
    n = len(e)
    c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0)
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w)
        a = (c[i] - c[a0]) / (i - a0)
        b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


def zn(s):  # -375 scorers.zn
    s = np.asarray(s, float)
    return (s - s[1:].mean()) / (s[1:].std() + 1e-9)


def uniform_step(n, k):  # -376 sim.uniform
    return set(range(0, n, k)) | {n - 1}


def its(s, n, k, alpha):  # -376 sim.its, 강도 s를 인자로 받게만 바꿈
    budget = math.ceil(n / k)
    s = (s - s.min()) / (s.max() - s.min() + 1e-9)
    w = (s + 1e-3) ** alpha
    cdf = np.cumsum(w) / w.sum()
    return {int(min(n - 1, np.searchsorted(cdf, (j + 0.5) / budget))) for j in range(budget)} | {0, n - 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emb", required=True)
    emb = pathlib.Path(ap.parse_args().emb)
    clips = coverage.load_clips()
    rows, len_note = [], []
    for c in clips:
        n = c["n"]
        x = np.load(emb / f"ai100-{c['key']}.npy").astype(np.float64)
        if len(x) != n:
            len_note.append((c["key"], n, len(x)))
        x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        g = zn(cos_change(x, 3))
        g = np.concatenate([g, np.zeros(max(0, n - len(g)))])[:n]
        lf = np.asarray(json.loads((STRENGTH375 / f"ai100-{c['key']}.json").read_text(encoding="utf-8"))["strength"], float)
        lf = np.concatenate([lf, np.zeros(max(0, n - len(lf)))])[:n]
        sel = {f"U{k}": uniform_step(n, k) for k in (1, 2, 3, 4)}
        sel["I3a2"] = its(g, n, 3, 2)
        sel["UI3a2"] = coverage.uniform(n, len(sel["I3a2"]))
        sel["I3a2_lfuse"] = its(lf, n, 3, 2)
        short = {s for s, e, _ in c["segs"][1:] if e - s < SHORT_S}
        for region, lo, hi in (("first120", 0, min(120, n)), ("after120", 120, n)):
            if hi <= lo:
                continue
            gt = [s for s, _ in c["gt"] if lo <= s < hi and s < n - 1]
            for nm, r in sel.items():
                rr = {t for t in r if lo <= t < hi}
                rows.append(dict(split=c["split"], region=region, cond=nm, clip=c["key"], secs=hi - lo, read=len(rr), gt=len(gt),
                                 obs1=sum(coverage.observed(b, r, 1) for b in gt), obs2=sum(coverage.observed(b, r, 2) for b in gt),
                                 short=sum(b in short for b in gt), short_obs1=sum(coverage.observed(b, r, 1) for b in gt if b in short)))
    out = HERE / "runs" / "coverage"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "per_clip.csv").open("w", newline="\n", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    keys = sorted({(r["split"], r["region"], r["cond"]) for r in rows}, key=lambda k: (k[0], k[1] != "first120", k[2]))
    summ = []
    for k in keys:
        rs = [r for r in rows if (r["split"], r["region"], r["cond"]) == k]
        tot = lambda f: sum(r[f] for r in rs)
        summ.append(dict(split=k[0], region=k[1], cond=k[2], clips=len(rs), minutes=round(tot("secs") / 60, 1),
                         read_pct=round(100 * tot("read") / tot("secs"), 1), gt=tot("gt"),
                         obs1=round(tot("obs1") / tot("gt"), 3), obs2=round(tot("obs2") / tot("gt"), 3),
                         short_obs1=round(tot("short_obs1") / max(1, tot("short")), 3)))
    with (out / "summary.csv").open("w", newline="\n", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0]), lineterminator="\n"); w.writeheader(); w.writerows(summ)
    (out / "length_mismatch.json").write_text(json.dumps(len_note), encoding="utf-8")
    for s in summ:
        print(s)
    print("embedding length mismatch:", len(len_note), len_note[:5])


if __name__ == "__main__":
    main()
