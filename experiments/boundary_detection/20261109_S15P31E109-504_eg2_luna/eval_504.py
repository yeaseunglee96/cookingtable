"""EG2 + Luna 결합을 375 채점기로 잰다(모델 호출 없음).
python eval_504.py dev                    # 개발 23편 곡선 → runs/dev_504.json
python eval_504.py locked final_504.json  # 잠금 35편 1회 → runs/locked_504.json
"""
import json, pathlib, random, sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
L375 = HERE.parent / "20261102_S15P31E109-375_s1_strength"
sys.path.insert(0, str(L375))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
import scorers as sc  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

EG2 = "embeddinggemma-2"
N_BOOT, SEED, KD, MINLEN = 2000, 20261109, 16, 2
_kts = {}


def kts(feats, k, min_len):
    """402 loop.kts와 같은 동적 계획."""
    n = len(feats)
    k = min(k, n // min_len - 1)
    if k <= 0:
        return []
    gram = feats @ feats.T
    prefix = np.zeros((n + 1, n + 1)); prefix[1:, 1:] = gram.cumsum(0).cumsum(1)
    coh = np.full((n + 1, n + 1), -np.inf)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        coh[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf); back = np.full((k + 2, n + 1), -1, np.int64); dp[0, 0] = 0.0
    for s in range(1, k + 2):
        for j in range(s * min_len, n + 1):
            ii = np.arange((s - 1) * min_len, j - min_len + 1)
            vals = dp[s - 1, ii] + coh[ii, j]; b = int(np.argmax(vals)); dp[s, j], back[s, j] = vals[b], ii[b]
    j, out = n, []
    for s in range(k + 1, 0, -1):
        j = int(back[s, j])
        if j > 0:
            out.append(j)
    return sorted(out)


def eg(v):
    n = len(lab.emb(ri.B16, v)); e = lab.emb(EG2, v)
    if len(e) < n:
        e = np.vstack([e, np.repeat(e[-1:], n - len(e), 0)])
    return e[:n]


def kts_mask(v):
    if v not in _kts:
        e = eg(v); m = np.zeros(len(e)); m[[i for i in kts(e, max(1, round(KD * len(e) / 60)), MINLEN) if i < len(e)]] = 1
        _kts[v] = m
    return _kts[v]


def _text(v, n):
    import zeroshot as zs
    return sc.zn(zs.luna_text_change(v, n, "b120f", "obj", 2)) + sc.zn(zs.luna_text_change(v, n, "b120f", "vo", 2))


def luna(v, s):
    """375 lfuse에서 영상 신호만 s로 바꾼 식(lam 2, 글 거리 포함)."""
    return s + 2.0 * 3 * (sc.smooth(lab.luna_change(v, len(s), "object", "b120f"), 3) + 0.5 * sc.smooth(lab.luna_change(v, len(s), "action", "b120f"), 3)) + _text(v, len(s))


def clip3(v): return sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3))
def eg3(v): return sc.zn(sc.cos_change(eg(v), 3))
def ref(v): return ri.lfuse(v, ("b120f",))


def mask_fn(v):
    s = ref(v); near = np.convolve(kts_mask(v), np.ones(3), "same") > 0
    return np.where(near, s, s.min() - 1 + 1e-3 * s)


METHODS = {"ref": ref, "A_replace": lambda v: luna(v, eg3(v)), "B_add": lambda v: luna(v, clip3(v) + eg3(v)),
           "C_kts_add": lambda v: ref(v) + sc.smooth(kts_mask(v), 3), "D_kts_mask": mask_fn,
           "S1": ri.CONFIGS["base_b16_w1"], "eg2_w1": lambda v: sc.cos_change(eg(v), 1), "eg2_w3": lambda v: sc.cos_change(eg(v), 3)}
CAND = ("A_replace", "B_add", "C_kts_add", "D_kts_mask")


def kts_curve(data):
    res = {}
    for d in lab.DENS:
        tp = dict(action=0, object=0); k = 0; n = dict(action=0, object=0)
        for v, x in data.items():
            p = [i - 0.5 for i in kts(eg(v), max(1, round(d * x["duration"] / 60)), MINLEN)]; k += len(p)
            for lv in lab.LEVELS:
                tp[lv] += len(match_boundaries(p, x["refs"][lv], lab.TOL)); n[lv] += len(x["refs"][lv])
        res[d] = {lv: round(2 * tp[lv] / (k + n[lv]), 4) for lv in lab.LEVELS}
    best = {lv: max(res, key=lambda d: res[d][lv]) for lv in lab.LEVELS}
    return dict(F_action=res[best["action"]]["action"], d_action=best["action"], F_object=res[best["object"]]["object"], d_object=best["object"],
                main=round((res[best["action"]]["action"] + res[best["object"]]["object"]) / 2, 4)), res


def dev():
    data = lab.dataset("dev"); out = {}
    for name, fn in METHODS.items():
        s, c = lab.curve({v: fn(v) for v in data}, data, with_random=False); out[name] = dict(summary=s, curve=c); print(name, s, flush=True)
    s, c = kts_curve(data); out["eg2_kts"] = dict(summary=s, curve=c); print("eg2_kts", s, flush=True)
    top = max(CAND, key=lambda m: (out[m]["summary"]["main"], -CAND.index(m)))
    out["selected"] = top; print("selected", top)
    (HERE / "runs" / "dev_504.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def counts(s, data, d, lv):
    r = {}
    for v, x in data.items():
        p = lab.pick(s[v], round(d * x["duration"] / 60), dur=x["duration"]); r[v] = (len(match_boundaries(p, x["refs"][lv], lab.TOL)), len(p), len(x["refs"][lv]))
    return r


def f1(c, vs):
    tp = sum(c[v][0] for v in vs); k = sum(c[v][1] for v in vs); n = sum(c[v][2] for v in vs); return 2 * tp / (k + n) if k + n else 0.0


def locked(decl):
    D = json.loads((HERE / decl).read_text(encoding="utf-8")); data = lab.dataset("locked"); vs = list(data); C, res = {}, {}
    for name, m in D["methods"].items():
        s = {v: METHODS[name](v) for v in vs}; C[name] = counts(s, data, m["d_action"], "action"), counts(s, data, m["d_object"], "object")
        a, o = f1(C[name][0], vs), f1(C[name][1], vs); res[name] = dict(F_action=round(a, 4), F_object=round(o, 4), main=round((a + o) / 2, 4)); print(name, res[name], flush=True)
    rng = random.Random(SEED); boots = [[rng.choice(vs) for _ in vs] for _ in range(N_BOOT)]
    for name in res:
        if name == "ref":
            continue
        x = sorted(((f1(C[name][0], b) + f1(C[name][1], b)) - (f1(C["ref"][0], b) + f1(C["ref"][1], b))) / 2 for b in boots)
        res[name]["vs_ref"] = dict(point=round(res[name]["main"] - res["ref"]["main"], 4), lo95=round(x[int(.025 * N_BOOT)], 4), hi95=round(x[int(.975 * N_BOOT) - 1], 4)); print(name, res[name]["vs_ref"], flush=True)
    (HERE / "runs" / "locked_504.json").write_text(json.dumps(dict(declaration=decl, videos=len(vs), results=res), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    {"dev": dev, "locked": lambda: locked(sys.argv[2])}[sys.argv[1]]()
