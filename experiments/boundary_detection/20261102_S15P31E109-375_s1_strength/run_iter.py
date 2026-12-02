"""S15P31E109-375 회차 실행: 이름 붙인 설정들을 개발 세트에서 채점하고 iterations.jsonl에 남긴다.

실행: python run_iter.py <회차 이름> <가설 한 줄> <설정 이름 ...>
설정은 CONFIGS 사전에 함수로 정의한다(입력: 영상 id → 출력: 초별 강도 s).
"""
import json
import sys
import time

import numpy as np

import lab
import scorers as sc

B16 = "ViT-B-16_laion2b_s34b_b88k"
L14 = "ViT-L-14_laion2b_s32b_b82k"
SIG = "ViT-B-16-SigLIP_webli"
SIG2 = "ViT-B-16-SigLIP2_webli"
SIG2L = "ViT-L-16-SigLIP2-256_webli"
DINO = "dinov2_vitb14"
EVA = "EVA02-B-16_merged2b_s8b_b131k"


def E(m):
    return lambda v: lab.emb(m, v)


CONFIGS = {
    "base_b16_w1": lambda v: sc.cos_change(lab.emb(B16, v), 1),
    "b16_w2": lambda v: sc.cos_change(lab.emb(B16, v), 2),
    "b16_w3": lambda v: sc.cos_change(lab.emb(B16, v), 3),
    "b16_multi124": lambda v: sc.multi(lab.emb(B16, v), (1, 2, 4)),
    "b16_multi12": lambda v: sc.multi(lab.emb(B16, v), (1, 2)),
    "b16_w1_ln31": lambda v: sc.local_norm(sc.cos_change(lab.emb(B16, v), 1), 31),
    "b16_w1_ln61": lambda v: sc.local_norm(sc.cos_change(lab.emb(B16, v), 1), 61),
    "b16_w2_ln31": lambda v: sc.local_norm(sc.cos_change(lab.emb(B16, v), 2), 31),
    "b16_multi12_ln31": lambda v: sc.local_norm(sc.multi(lab.emb(B16, v), (1, 2)), 31),
    "b16_foote2": lambda v: sc.foote(lab.emb(B16, v), 2),
    "b16_foote4": lambda v: sc.foote(lab.emb(B16, v), 4),
    "b16_w1_sm3": lambda v: sc.smooth(sc.cos_change(lab.emb(B16, v), 1), 3),
}


def model_cfgs():
    out = {}
    for tag, m in (("l14", L14), ("sig", SIG), ("sig2", SIG2), ("sig2l", SIG2L), ("dino", DINO), ("eva", EVA)):
        out[f"{tag}_w1"] = (lambda mm: lambda v: sc.cos_change(lab.emb(mm, v), 1))(m)
        out[f"{tag}_w2"] = (lambda mm: lambda v: sc.cos_change(lab.emb(mm, v), 2))(m)
        out[f"{tag}_multi12"] = (lambda mm: lambda v: sc.multi(lab.emb(mm, v), (1, 2)))(m)
    return out


CONFIGS.update(model_cfgs())


def evaluate(name, fn, data):
    t0 = time.time()
    scores = {v: fn(v) for v in data}
    summ, res = lab.curve(scores, data)
    return summ, res, round(time.time() - t0, 1)


def best_so_far():
    p = lab.HERE / "iterations.jsonl"
    if not p.exists():
        return None
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = [r for r in rows if r.get("main") is not None]
    return max(rows, key=lambda r: r["main"]) if rows else None


def main():
    it, hyp, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    data = lab.dataset("dev")
    base = None
    for name in names:
        prev = best_so_far()
        summ, res, secs = evaluate(name, CONFIGS[name], data)
        if name == "base_b16_w1":
            base = summ
        row = dict(iteration=it, hypothesis=hyp, config=name, **summ, curve=res, eval_s=secs, tokens=0,
                   prev_best=(prev["config"], prev["main"]) if prev else None,
                   adopted=bool(prev is None or summ["main"] > prev["main"]))
        lab.log_iteration(row)
        print(f"{name:22s} main {summ['main']:.4f}  A {summ['F_action']:.4f}@{summ['d_action']}  "
              f"O {summ['F_object']:.4f}@{summ['d_object']}  {'ADOPT' if row['adopted'] else ''}", flush=True)



def fusion_cfgs():
    out = {}
    for lam in (0.5, 1.0, 2.0):
        for lv in ("action", "object", "verb", "family"):
            out[f"b16w3+luna_{lv}_{lam}"] = (lambda l, L: lambda v: (lambda s: s + L * sc.smooth(lab.luna_change(v, len(s), l), 3) * 3)(
                sc.zn(sc.cos_change(lab.emb(B16, v), 3))))(lv, lam)
        out[f"b16w3+luna_obj_act_{lam}"] = (lambda L: lambda v: (lambda s: s + L * 3 * (sc.smooth(lab.luna_change(v, len(s), "object"), 3)
                                                                                       + 0.5 * sc.smooth(lab.luna_change(v, len(s), "action"), 3)))(
            sc.zn(sc.cos_change(lab.emb(B16, v), 3))))(lam)
    out["luna_only_action"] = lambda v: sc.smooth(lab.luna_change(v, len(lab.emb(B16, v)), "action"), 3) + 1e-3 * sc.zn(sc.cos_change(lab.emb(B16, v), 3))
    return out


CONFIGS.update(fusion_cfgs())


def fusion2_cfgs():
    out = {}
    for lam in (3.0, 5.0, 10.0):
        for wo, wa in ((1, 0.5), (1, 1), (0.5, 1), (1, 0.25)):
            out[f"b16w3+luna_o{wo}a{wa}_{lam}"] = (lambda L, a, b: lambda v: (lambda s: s + L * 3 * (a * sc.smooth(lab.luna_change(v, len(s), "object"), 3)
                                                                                            + b * sc.smooth(lab.luna_change(v, len(s), "action"), 3)))(
                sc.zn(sc.cos_change(lab.emb(B16, v), 3))))(lam, wo, wa)
    return out


CONFIGS.update(fusion2_cfgs())


def _noun(x):
    w = str(x or "").lower().split()
    return w[-1] if w else ""


def s4_verify(v, run="v1", w_change=3.0, w_obj=2.0, w_s1=0.3, w_luna=0.0, luna_kind="b18"):
    """S4: 후보는 Luna 바뀜 정도로 먼저, 대상 바뀜 가산, S1 강도는 순서 보조. 후보 밖은 S1만(아래로)."""
    s1 = sc.zn(sc.cos_change(lab.emb(B16, v), 3))
    a = lab.verify_answers(v, run)
    out = w_s1 * s1 - 10.0
    for k, r in a["answers"].items():
        i = int(k)
        if i >= len(out):
            continue
        ch = r.get("change")
        ch = float(ch) if isinstance(ch, (int, float)) else 1.0
        obj = float(_noun(r.get("before")) != _noun(r.get("after")))
        out[i] = 10.0 + w_change * ch + w_obj * obj + w_s1 * s1[i]
    if w_luna:
        out = out + w_luna * 3 * (sc.smooth(lab.luna_change(v, len(out), "object", luna_kind), 3)
                                  + 0.5 * sc.smooth(lab.luna_change(v, len(out), "action", luna_kind), 3))
    return out


def verify_cfgs():
    out = {}
    for wc, wo in ((3, 0), (3, 1), (3, 2), (3, 4), (1, 3), (0, 3)):
        out[f"s4v1_c{wc}_o{wo}"] = (lambda a, b: lambda v: s4_verify(v, "v1", a, b))(wc, wo)
    for wl in (1.0, 2.0):
        out[f"s4v1_c3_o2_luna18x{wl}"] = (lambda L: lambda v: s4_verify(v, "v1", 3, 2, 0.3, L, "b18"))(wl)
        out[f"s4v1_c3_o2_luna120x{wl}"] = (lambda L: lambda v: s4_verify(v, "v1", 3, 2, 0.3, L, "b120f"))(wl)
    for lam in (1.0, 2.0, 3.0):
        out[f"b16w3+luna120_obj_act_{lam}"] = (lambda L: lambda v: (lambda s: s + L * 3 * (sc.smooth(lab.luna_change(v, len(s), "object", "b120f"), 3)
                                                                                          + 0.5 * sc.smooth(lab.luna_change(v, len(s), "action", "b120f"), 3)))(
            sc.zn(sc.cos_change(lab.emb(B16, v), 3))))(lam)
    return out


CONFIGS.update(verify_cfgs())


def zs_cfgs():
    import zeroshot as zs
    out = {}
    for tag in ("b16", "l14", "sig2"):
        for w in (2, 3, 5):
            out[f"zs_{tag}_w{w}"] = (lambda t, ww: lambda v: zs.js_change(zs.noun_probs(v, t), ww))(tag, w)
    for lam in (0.5, 1.0, 2.0):
        out[f"b16w3+zs_b16w3_{lam}"] = (lambda L: lambda v: sc.zn(sc.cos_change(lab.emb(B16, v), 3)) + L * sc.zn(zs.js_change(zs.noun_probs(v, "b16"), 3)))(lam)
        out[f"luna18fuse+zs_{lam}"] = (lambda L: lambda v: CONFIGS["b16w3+luna_obj_act_2.0"](v) + L * sc.zn(zs.js_change(zs.noun_probs(v, "b16"), 3)))(lam)
    return out


CONFIGS.update(zs_cfgs())


HAND = "ViT-B-16_laion2b_s34b_b88k_hand"
NOCROP = "ViT-B-16_laion2b_s34b_b88k_nocrop"


def view_cfgs():
    out = {}
    for w in (1, 2, 3):
        out[f"hand_w{w}"] = (lambda ww: lambda v: sc.cos_change(lab.emb(HAND, v), ww))(w)
        out[f"nocrop_w{w}"] = (lambda ww: lambda v: sc.cos_change(lab.emb(NOCROP, v), ww))(w)
    for lam in (0.5, 1.0):
        out[f"b16w3+hand_w3_{lam}"] = (lambda L: lambda v: sc.zn(sc.cos_change(lab.emb(B16, v), 3)) + L * sc.zn(sc.cos_change(lab.emb(HAND, v), 3)))(lam)
        out[f"luna18fuse+hand_{lam}"] = (lambda L: lambda v: CONFIGS["b16w3+luna_obj_act_2.0"](v) + L * sc.zn(sc.cos_change(lab.emb(HAND, v), 3)))(lam)
    return out


CONFIGS.update(view_cfgs())


def ltext_cfgs():
    import zeroshot as zs
    out = {}
    for kind in ("b18", "b120f"):
        for field in ("vo", "obj", "desc"):
            for lam in (1.0, 2.0):
                out[f"b16w3+ltext_{kind}_{field}_{lam}"] = (lambda k, f, L: lambda v: (lambda s: s + L * sc.zn(zs.luna_text_change(v, len(s), k, f, 2)))(
                    sc.zn(sc.cos_change(lab.emb(B16, v), 3))))(kind, field, lam)
        out[f"lfuse_{kind}+ltext_obj_vo"] = (lambda k: lambda v: (lambda s: s + 2 * 3 * (sc.smooth(lab.luna_change(v, len(s), "object", k), 3)
                                                                                     + 0.5 * sc.smooth(lab.luna_change(v, len(s), "action", k), 3))
                                                                  + sc.zn(zs.luna_text_change(v, len(s), k, "obj", 2)) + sc.zn(zs.luna_text_change(v, len(s), k, "vo", 2)))(
            sc.zn(sc.cos_change(lab.emb(B16, v), 3))))(kind)
    return out


CONFIGS.update(ltext_cfgs())


def lfuse(v, kinds=("b120f",), lam=2.0, text=True, s1w=1.0):
    import zeroshot as zs
    s = s1w * sc.zn(sc.cos_change(lab.emb(B16, v), 3))
    for k in kinds:
        s = s + lam * 3 * (sc.smooth(lab.luna_change(v, len(s), "object", k), 3) + 0.5 * sc.smooth(lab.luna_change(v, len(s), "action", k), 3)) / len(kinds)
        if text:
            s = s + (sc.zn(zs.luna_text_change(v, len(s), k, "obj", 2)) + sc.zn(zs.luna_text_change(v, len(s), k, "vo", 2))) / len(kinds)
    return s


def ens_cfgs():
    out = {}
    out["lfuse_b18+b120"] = lambda v: lfuse(v, ("b18", "b120f"))
    out["lfuse_b18+b120_lam3"] = lambda v: lfuse(v, ("b18", "b120f"), 3.0)
    out["lfuse_b120_s1w0.5"] = lambda v: lfuse(v, ("b120f",), 2.0, True, 0.5)
    out["lfuse_b120_s1w2"] = lambda v: lfuse(v, ("b120f",), 2.0, True, 2.0)
    out["lfuse_b120_notext"] = lambda v: lfuse(v, ("b120f",), 2.0, False)
    return out


CONFIGS.update(ens_cfgs())


def s4llm_score(v, w=(3.0, 2.0, 1.0), base="lfuse", kind="b120f", hier=True):
    s = lfuse(v, (kind,)) if base == "lfuse" else sc.zn(sc.cos_change(lab.emb(B16, v), 3))
    L = lab.s4llm_levels(v, len(s), kind)
    if hier:  # 층 1은 2·3도 겸한다
        L[1] = np.maximum(L[1], L[0]); L[2] = np.maximum(L[2], L[1])
    for j in range(3):
        s = s + w[j] * 3 * sc.smooth(L[j], 3)
    return s


def s4llm_cfgs():
    out = {}
    for name, w in (("w321", (3, 2, 1)), ("w111", (1, 1, 1)), ("w532", (5, 3, 2)), ("w210", (2, 1, 0)), ("w001", (0, 0, 1)), ("w010", (0, 1, 0))):
        out[f"s4llm_{name}"] = (lambda ww: lambda v: s4llm_score(v, ww))(w)
        out[f"s4llm_s1only_{name}"] = (lambda ww: lambda v: s4llm_score(v, ww, "s1"))(w)
    return out


CONFIGS.update(s4llm_cfgs())


def e2_cfgs():
    return {"lfuse_b120e2": lambda v: lfuse(v, ("b120e2",)),
            "lfuse_b120e2_lam3": lambda v: lfuse(v, ("b120e2",), 3.0),
            "lfuse_b120e2_notext": lambda v: lfuse(v, ("b120e2",), 2.0, False)}


CONFIGS.update(e2_cfgs())


if __name__ == "__main__":
    main()
