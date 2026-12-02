"""S15P31E109-408 0단계(모델 호출 0): -399 test 판독 결과를 -376 v6의 '글 임베딩 바뀜 점수' 경계 방식으로 다시 채점한다.

-399는 판독 구간의 시작 시각을 그대로 경계로 쓰고, 경계 수 보정은 '양옆 구간이 짧은 경계부터 지우기'였다.
여기서는 판독 구간을 1초 단위로 펼친 뒤 label 글과 description 글을 EmbeddingGemma-2(-400과 같은 판)로 임베딩하고,
-376 score_v6.signals처럼 앞뒤 2초 평균 벡터의 코사인 거리를 각각 표준화해 더한 점수에서 상위 k초를 고른다(pick, 2초 억제).
- k = 클립의 채점 정답 경계 수(경계 수 맞춤, P = R = F1). 보조로 분당 4개.
- 동점은 seed 20개로 아주 작은 무작위 값을 더해 깨고(-376 score_v6 7절), seed 평균을 쓴다.
- 채점·마스크·매칭은 -399와 같다(keep, match_boundaries ±3초, 마스크 초는 고르지 않음).
- 판독 글이 v6 형식(action·object·desc)이 아니라 label·description 두 글만 쓴다.
실행(GPU, sentence-transformers): python rescore_399.py  →  runs/rescore_399/{summary.csv, boot.json}
"""
import csv
import json
import pathlib
import random
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
E399 = ROOT / "experiments/frame_sampling/20261103_S15P31E109-399_s2_ai100_s1margin"
sys.path.insert(0, str(E399))
from test_final import test_clips, CONDS, OUT  # noqa: E402
from analysis_d import keep, segs_of, bounds_from_segs, match_boundaries  # noqa: E402

MODEL, REVISION = "google/embeddinggemma-2", "f9972ac22e696a105c482202646979e33e4b5a1e"
SEEDS, B, BOOT_SEED, TOL = range(20), 2000, 20261104, 3
CACHE = HERE / "cache" / "rescore_399"


def cos_change(e, w=2):  # -376 score_v6.cos_change
    n = len(e); c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0); s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w); a = (c[i] - c[a0]) / (i - a0); b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


zn = lambda s: (s - s[1:].mean()) / (s[1:].std() + 1e-9)


def pick(s, k, n, gap=2):  # -376 score_v6.pick, 경계 t = i-0.5 를 '구간 시작 초 i'로 돌려준다
    order = np.argsort(-s[1:], kind="stable") + 1; ch = []; taken = np.zeros(len(s) + gap + 1, bool)
    for i in order:
        if len(ch) >= k: break
        if not (1 < i < n - 1) or not np.isfinite(s[i]): continue
        if not taken[max(0, i - gap + 1):i + gap].any(): ch.append(float(i)); taken[i] = True
    return sorted(ch)


def dense(segs, n):
    segs = sorted(segs, key=lambda s: float(s["start_s"])); out, j = [], 0
    for t in range(n):
        while j + 1 < len(segs) and float(segs[j + 1]["start_s"]) <= t: j += 1
        out.append(((segs[j].get("label") or "nothing").strip() or "nothing", (segs[j].get("description") or "nothing")[:200]))
    return out


def main():
    clips = test_clips(); keys = sorted(clips)
    gt = {k: [b for b, _ in clips[k]["gt"] if keep(b, clips[k])] for k in keys}
    lab = {nm: {k: dense(segs_of(OUT / k / f"480p_b64_{nm}" / "segments.json"), clips[k]["n"]) for k in keys} for _, nm in CONDS}
    texts = sorted({x for L in lab.values() for rows in L.values() for r in rows for x in r})
    CACHE.mkdir(parents=True, exist_ok=True)
    if (CACHE / "texts.json").exists() and json.loads((CACHE / "texts.json").read_text(encoding="utf-8")) == texts:
        E = np.load(CACHE / "E.npy")
    else:
        import torch
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer(MODEL, revision=REVISION, device="cuda", config_kwargs={"audio_config": None}, model_kwargs={"torch_dtype": torch.float32})
        E = m.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
        np.save(CACHE / "E.npy", E); (CACHE / "texts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    idx = {t: i for i, t in enumerate(texts)}
    hits = {}  # (cond, rule) -> {clip: [tp per seed]}, 분모 = 정답 수
    for _, nm in CONDS:
        for k in keys:
            c, n, rows = clips[k], clips[k]["n"], lab[nm][k]
            s = zn(cos_change(E[[idx[r[0]] for r in rows]])) + zn(cos_change(E[[idx[r[1]] for r in rows]]))
            s = np.array([v if keep(float(i), c) else -np.inf for i, v in enumerate(s)])
            for rule, kk in (("k=정답 수", len(gt[k])), ("분당 4개", max(1, round(4 * n / 60)))):
                tps = []
                for sd in SEEDS:
                    jit = np.random.default_rng(sd).uniform(0, 1e-7, n)
                    p = pick(s + jit, kk, n)
                    tps.append((len(match_boundaries(p, gt[k], TOL)), len(p)))
                hits.setdefault((nm, rule), {})[k] = tps
        # -399 방식(구간 시작 = 경계, 보정 없음) 참고
        hits.setdefault((nm, "-399 구간 시작"), {})
        for k in keys:
            p = bounds_from_segs(segs_of(OUT / k / f"480p_b64_{nm}" / "segments.json"), clips[k])
            hits[(nm, "-399 구간 시작")][k] = [(len(match_boundaries(p, gt[k], TOL)), len(p))]
    G = sum(len(v) for v in gt.values())

    def f1(nm, rule, ks):
        h = hits[(nm, rule)]; S = len(next(iter(h.values())))
        vals = []
        for i in range(S):
            tp = sum(h[k][i][0] for k in ks); pp = sum(h[k][i][1] for k in ks); g = sum(len(gt[k]) for k in ks)
            vals.append(2 * tp / (pp + g) if pp + g else 0)
        return float(np.mean(vals))

    rows = []
    for rule in ("k=정답 수", "분당 4개", "-399 구간 시작"):
        for name, nm in CONDS:
            h = hits[(nm, rule)]
            sd = [sum(h[k][i][0] for k in keys) for i in range(len(next(iter(h.values()))))]
            rows.append(dict(rule=rule, cond=name, F1=round(f1(nm, rule, keys), 3), tp_seed_min=min(sd), tp_seed_max=max(sd), gt=G))
    out = HERE / "runs" / "rescore_399"; out.mkdir(parents=True, exist_ok=True)
    with (out / "summary.csv").open("w", newline="\n", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    rng = random.Random(BOOT_SEED); samples = [[rng.choice(keys) for _ in keys] for _ in range(B)]
    boot = {}
    for rule in ("k=정답 수", "분당 4개"):
        for a, b in (("S1m3_10", "U_S1m3_10"), ("HY4", "U_HY4"), ("U_S1m3_10", "full"), ("HY4", "full")):
            d = f1(a, rule, keys) - f1(b, rule, keys)
            v = sorted(f1(a, rule, s) - f1(b, rule, s) for s in samples)
            boot[f"{rule} {a}-{b}"] = dict(diff=round(d, 3), ci95=[round(v[int(.025 * B)], 3), round(v[int(.975 * B) - 1], 3)])
    (out / "boot.json").write_text(json.dumps(boot, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows: print(r)
    print(json.dumps(boot, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
