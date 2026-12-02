"""S15P31E109-406: 라벨에서 f5 방식으로 기준 경계를 만든다(Luna 재현 확인 + Gemini 라벨 적용). 모델 API 호출 0, 로컬 글 인코더만.

f5 기준(376 bench.luna_part, lam=2, text=True)과 같은 강도:
  6·smooth3(대상 바뀜) + 3·smooth3(행위|대상 바뀜) + zn(대상 글 코사인 변화, 앞뒤 2초) + zn(행위 대상 글 코사인 변화, 앞뒤 2초)
→ 분당 d개(k = max(1, round(d·n/60))) 봉우리, 2초 억제, 처음·끝 1초 제외(375 lab.pick), 초 i → i - 0.5초.
Gemini 라벨에는 행위·대상 구분이 없어 두 자리 모두 구간 라벨 문장을 쓴다: 9·smooth3(라벨 바뀜) + 2·zn(라벨 글 코사인 변화).

  python label_ref.py build --run gemini_ref_v1      Luna 재현 확인 + Gemini 기준(인코더 2개 × 이음매 처리 2가지)
  python label_ref.py score --run gemini_ref_v1      기준끼리 일치, KTS(baseline_v1) 채점
"""
from __future__ import annotations

import csv
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import time

import numpy as np
from scipy.ndimage import uniform_filter1d

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("run406", HERE / "run.py")
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
REPO, DENS, TOL = R.REPO, R.DENS, R.TOL
AI100 = REPO / "data/ai_training_100_20261021"
LUNA_COMMIT = "8b3f178698"  # 370 브랜치(ai100_b120w448_v4f): f5 기준을 만든 라벨
LUNA_DIR = "experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"
ENCODERS = {"clip_b16": "open_clip ViT-B-16 laion2b_s34b_b88k (f5와 같음)",
            "egemma2": "google/embeddinggemma-2 f9972ac22e696a105c482202646979e33e4b5a1e 글 임베딩(FP32)"}


# ---------- f5 계산 부품(375 scorers·lab, 376 bench와 같은 식) ----------

def smooth(s, k=3):
    return uniform_filter1d(np.asarray(s, float), k, mode="nearest")


def zn(s):
    s = np.asarray(s, float)
    return (s - s[1:].mean()) / (s[1:].std() + 1e-9)


def cos_change(e, w):
    n = len(e)
    c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0)
    s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w)
        a = (c[i] - c[a0]) / (i - a0)
        b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s


def change(keys):
    c = np.zeros(len(keys))
    for i in range(1, len(keys)):
        c[i] = float(keys[i] != keys[i - 1])
    return c


def pick(s, k, gap=2, dur=None):
    order = np.argsort(-s[1:], kind="stable") + 1
    chosen, taken = [], np.zeros(len(s) + gap + 1, bool)
    for i in order:
        if len(chosen) >= k:
            break
        t = i - 0.5
        if dur is not None and not (1.0 < t < dur - 1.0):
            continue
        if not taken[max(0, i - gap + 1):i + gap].any():
            chosen.append(int(i)); taken[i] = True
    return sorted(i - 0.5 for i in chosen)


# ---------- 글 인코더 ----------

class Enc:
    def __init__(self, name):
        import torch
        self.name, self.cache, self.torch = name, {}, torch
        if name == "clip_b16":
            import open_clip
            self.m, _, _ = open_clip.create_model_and_transforms("ViT-B-16", pretrained="laion2b_s34b_b88k", device="cuda")
            self.tok = open_clip.get_tokenizer("ViT-B-16")
        else:
            from sentence_transformers import SentenceTransformer
            self.m = SentenceTransformer("google/embeddinggemma-2", revision="f9972ac22e696a105c482202646979e33e4b5a1e", device="cuda",
                                         model_kwargs={"torch_dtype": torch.float32}, config_kwargs={"audio_config": None})

    def __call__(self, strings):
        todo = sorted(set(strings) - set(self.cache))
        for i in range(0, len(todo), 256):
            part = todo[i:i + 256]
            if self.name == "clip_b16":
                with self.torch.no_grad():
                    t = self.m.encode_text(self.tok(part).cuda()).float()
                vecs = self.torch.nn.functional.normalize(t, dim=-1).cpu().numpy()
            else:
                vecs = self.m.encode(part, normalize_embeddings=True, convert_to_numpy=True, batch_size=64)
            self.cache.update(zip(part, vecs))
        return np.stack([self.cache[s] for s in strings])


# ---------- 라벨 → 강도 ----------

def luna_rows(v):
    return json.loads(subprocess.run(["git", "show", f"{LUNA_COMMIT}:{LUNA_DIR}/{v}/labels.json"], cwd=REPO, capture_output=True).stdout.decode("utf-8"))


def luna_strength(rows, n, enc):
    rows = rows[:n]
    obj, last = [], None
    for r in rows:
        last = r.get("object") or last
        obj.append(last)
    act = [f"{r.get('verb')}|{r.get('object')}" for r in rows]
    s = 2.0 * 3 * (smooth(change(obj)) + 0.5 * smooth(change(act)))
    t_obj = [(r.get("object") or "nothing") for r in rows]
    t_vo = [f"{r.get('verb') or ''} {r.get('object') or ''}".strip() or "nothing" for r in rows]
    return s + zn(cos_change(enc(t_obj), 2)) + zn(cos_change(enc(t_vo), 2))


def gemini_seconds(clip, n):
    segs = json.loads((AI100 / "clips" / clip["clip_sha256"] / "project.ai.json").read_text(encoding="utf-8"))["segments"]
    out = []
    for t in range(n):
        s = next((x for x in segs if x["start_s"] <= t < x["end_s"]), segs[-1])
        out.append(s["label"])
    return out


def gemini_strength(labels, enc):
    return 2.0 * 3 * 1.5 * smooth(change(labels)) + 2 * zn(cos_change(enc(labels), 2))


def mask_unknown(s, intervals):
    """이음매·클립 끝 알 수 없음 구간(boundary-supervision)에 놓일 경계(초 i → i-0.5)의 강도를 없앤다."""
    s = s.copy()
    for i in range(len(s)):
        t = i - 0.5
        if any(a <= t <= b for a, b in intervals):
            s[i] = -np.inf
    return s


def cmd_build(a):
    out = R.runs(a.run)
    ref, split = R.load_refs()
    C = R.clips()
    unknown = {"ai100-" + c["clip_sha256"][:12]: c["unknown_boundary_intervals_closed_s"]
               for c in json.loads((AI100 / "boundary-supervision.json").read_text(encoding="utf-8"))["clips"]}
    n_of = {v: json.loads((HERE / "runs/baseline_v1/kts" / f"{v}.json").read_text(encoding="utf-8"))["n"] for v in C}
    refs, meta = {}, dict(luna_commit=LUNA_COMMIT, encoders=ENCODERS, seconds={})
    for name in ENCODERS:
        t0 = time.time()
        enc = Enc(name)
        luna = {}
        for v in sorted(ref):
            n = ref[v]["n"]
            s = luna_strength(luna_rows(v), n, enc)
            luna[v] = {str(d): pick(s, R.k_of(d, n), 2, n) for d in DENS}
        refs[f"luna_{name}"] = luna
        for tag, use_mask in (("raw", False), ("masked", True)):
            g = {}
            for v in sorted(C):
                n = n_of[v]
                s = gemini_strength(gemini_seconds(C[v], n), enc)
                if use_mask:
                    s = mask_unknown(s, unknown[v])
                g[v] = {str(d): pick(s, R.k_of(d, n), 2, n) for d in DENS}
            refs[f"gemini_{name}_{tag}"] = g
        meta["seconds"][name] = round(time.time() - t0, 1)
        del enc
        print(name, meta["seconds"][name], "s", flush=True)
    # 재현 확인: 우리 Luna·CLIP 기준 vs 376 고정 기준 경계
    same = tot = 0
    for v in ref:
        for d in DENS:
            a_, b_ = refs["luna_clip_b16"][v][str(d)], ref[v]["by_d"][str(d)]
            tot += len(b_); same += len(set(a_) & set(b_))
    meta["luna_clip_reproduces_f5"] = dict(identical_cuts=same, f5_cuts=tot, share=round(same / tot, 5))
    (out / "refs.json").write_text(json.dumps(dict(meta=meta, refs=refs)), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))


def prf_sets(pred, ref_, vids, mask=None):
    res = {}
    for d in DENS:
        tp = p = r = 0
        for v in vids:
            P, G = pred[v][str(d)], ref_[v][str(d)]
            if mask:
                P = [x for x in P if not any(a <= x <= b for a, b in mask[v])]
            tp += len(R.match_boundaries(P, G, TOL)); p += len(P); r += len(G)
        res[str(d)] = dict(P=round(tp / p, 4) if p else 0.0, R=round(tp / r, 4) if r else 0.0, F1=round(2 * tp / (p + r), 4) if p + r else 0.0,
                           tp=tp, pred=p, ref=r)
    for tag, ds in (("sparse", R.SPARSE), ("dense", R.DENSE)):
        res[tag] = round(float(np.mean([res[str(d)]["F1"] for d in ds])), 4)
    return res


def cmd_score(a):
    out = R.runs(a.run)
    refs = json.loads((out / "refs.json").read_text(encoding="utf-8"))["refs"]
    f5, split = R.load_refs()
    C = R.clips()
    unknown = {"ai100-" + c["clip_sha256"][:12]: c["unknown_boundary_intervals_closed_s"]
               for c in json.loads((AI100 / "boundary-supervision.json").read_text(encoding="utf-8"))["clips"]}
    kts = {v: {str(d): [j - 0.5 for j in json.loads((HERE / "runs/baseline_v1/kts" / f"{v}.json").read_text(encoding="utf-8"))["by_d"][str(d)]]
               for d in DENS} for v in C}
    f5r = {v: {str(d): f5[v]["by_d"][str(d)] for d in DENS} for v in f5}
    v121, v129 = sorted(f5), sorted(C)
    import random
    rnd = {}
    for v in v129:
        n = json.loads((HERE / "runs/baseline_v1/kts" / f"{v}.json").read_text(encoding="utf-8"))["n"]
        rnd[v] = {}
        for d in DENS:
            rng = random.Random(f"{R.SEED}|{v}|{d}")
            rnd[v][str(d)] = [sorted(rng.uniform(1.0, n - 1.0) for _ in range(R.k_of(d, n))) for _ in range(20)]
    def rand_f1(ref_, vids, mask=None):
        res = {}
        for d in DENS:
            tp = p = r = 0
            for v in vids:
                for draw in rnd[v][str(d)]:
                    P = [x for x in draw if not any(a_ <= x <= b_ for a_, b_ in mask[v])] if mask else draw
                    tp += len(R.match_boundaries(P, ref_[v][str(d)], TOL)); p += len(P); r += len(ref_[v][str(d)])
            res[str(d)] = round(2 * tp / (p + r), 4)
        res["sparse"] = round(float(np.mean([res[str(d)] for d in R.SPARSE])), 4); res["dense"] = round(float(np.mean([res[str(d)] for d in R.DENSE])), 4)
        return res
    res = dict(agreement={}, kts={}, random={})
    names = ["luna_clip_b16", "luna_egemma2"] + [f"gemini_{e}_{t}" for e in ENCODERS for t in ("raw", "masked")]
    for nm in names:  # 기준끼리: 각 기준을 f5(Luna·CLIP 고정)와 비교, 121클립
        res["agreement"][f"{nm}_vs_f5"] = prf_sets(refs[nm], f5r, v121)
    res["agreement"]["gemini_clip_masked_vs_gemini_egemma2_masked"] = prf_sets(refs["gemini_clip_b16_masked"], refs["gemini_egemma2_masked"], v129)
    res["kts"]["f5_121"] = prf_sets(kts, f5r, v121); res["random"]["f5_121"] = rand_f1(f5r, v121)
    for nm in [f"gemini_{e}_{t}" for e in ENCODERS for t in ("raw", "masked")]:
        mask = unknown if nm.endswith("masked") else None
        for tag, vids in (("129", v129), ("121", v121), ("test20", split["test"])):
            res["kts"][f"{nm}_{tag}"] = prf_sets(kts, refs[nm], vids, mask)
            res["random"][f"{nm}_{tag}"] = rand_f1(refs[nm], vids, mask)
    (out / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    show = lambda r_: " ".join(f"d{d}:{r_[str(d)]['F1']:.3f}" for d in DENS) + f" | sparse {r_['sparse']:.3f} dense {r_['dense']:.3f}"
    for k, v in res["agreement"].items():
        print("AGREE", k, show(v))
    for k, v in res["kts"].items():
        print("KTS  ", k, show(v), "| random", res["random"][k]["sparse"], res["random"][k]["dense"])


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["build", "score"]); ap.add_argument("--run", default="gemini_ref_v1")
    A = ap.parse_args()
    {"build": cmd_build, "score": cmd_score}[A.cmd](A)
