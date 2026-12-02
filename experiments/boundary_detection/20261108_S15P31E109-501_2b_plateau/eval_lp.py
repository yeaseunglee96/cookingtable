"""등록 H 채점(모델 호출 없음): 대상 이름 첫 토큰 확률 분포의 이웃 장면 젠슨-섀넌 거리로 연속 바뀜 점수를 만들어 개발(또는 잠금)에서 비교.

python eval_lp.py dev <pod_out_dir> a0f g1      # read_<arm>_lp/<arm>_lp.jsonl을 읽어 개발 곡선 → runs/lp_dev.json
python eval_lp.py locked <선언.json>            # 잠금 1회(499 locked와 같은 채점·부트스트랩)
방법(갈래 k = a0f·g1, 라벨 기준 갈래 = k_e3 runs/의 판독 라벨):
- s1        : zn(S1)                                     (S1 = CLIP B/16 장면 바뀜, 375 cos_change)
- s1text:k  : zn(S1) + zn(글 임베딩 대상) + zn(글 임베딩 동사+대상)   (조사 11.2절 W=0·T=1)
- s1lp:k    : zn(S1) + zn(smooth(확률 바뀜, 3))
- lponly:k  : smooth(확률 바뀜, 3) + 1e-3·zn(S1)
- labonly:k : 3·(smooth(대상 라벨 바뀜) + 0.5·smooth(행위 라벨 바뀜)) + 1e-3·zn(S1)   (499 only:와 같음)
- lfuse:k   : 499 lfuse(라벨) 그대로
"""
import json, math, os, pathlib, re, sys

if os.environ.get("CPU_TEXT"):
    import torch, open_clip
    torch.Tensor.cuda = lambda self, *a, **k: self
    _cm = open_clip.create_model_and_transforms
    open_clip.create_model_and_transforms = lambda *a, **k: _cm(*a, **dict(k, device="cpu"))

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_501 as M  # noqa: E402
E, lab = M.E, M.lab
ri, sc = E.ri, E.sc
import zeroshot as zs  # noqa: E402

LAB = {"a0f": "a0f_e3", "g1": "g1_e3"}


def norm(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def dist(top):
    d, mass = {}, 0.0
    for t, lp in top:
        p = math.exp(lp); d[norm(t)] = d.get(norm(t), 0.0) + p; mass += p
    d["<other>"] = max(0.0, 1.0 - mass)
    s = sum(d.values()) or 1.0
    return {k: v / s for k, v in d.items()}


def js(p, q):
    keys = set(p) | set(q)
    m = {k: (p.get(k, 0) + q.get(k, 0)) / 2 for k in keys}
    kl = lambda a: sum(a.get(k, 0) * math.log(a.get(k, 0) / m[k]) for k in keys if a.get(k, 0) > 0)
    return (kl(p) + kl(q)) / 2 / math.log(2)


def lp_series(pod_out, arm):
    by = {}
    for line in (pathlib.Path(pod_out) / f"read_{arm}_lp" / f"{arm}_lp.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if not r["ok"]:
            continue
        for t, top in zip(r["ts"], r["obj_top"]):
            by.setdefault(r["clip"], {})[t] = dist(top)
    return by


def change(series, n):
    c = [0.0] * n
    ts = sorted(series)
    for a, b in zip(ts, ts[1:]):
        i = min(n - 1, int((a + b) / 2 + 0.5))
        c[i] = max(c[i], js(series[a], series[b]))
    return c


def methods(LP):
    def s1(v):
        return sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3))
    out = {"s1": s1}
    for k, labk in LAB.items():
        if k not in LP:
            continue
        def text(v, labk=labk):
            n = len(lab.emb(ri.B16, v))
            return s1(v) + sc.zn(zs.luna_text_change(v, n, labk, "obj", 2)) + sc.zn(zs.luna_text_change(v, n, labk, "vo", 2))
        def lpc(v, k=k):
            n = len(lab.emb(ri.B16, v)); return sc.smooth(change(LP[k].get(v, {}), n), 3)
        out[f"s1text:{k}"] = text
        out[f"s1lp:{k}"] = lambda v, lpc=lpc: s1(v) + sc.zn(lpc(v))
        out[f"lponly:{k}"] = lambda v, lpc=lpc: lpc(v) + 1e-3 * s1(v)
        out[f"labonly:{k}"] = E.method(f"only:{labk}")
        out[f"lfuse:{k}"] = E.method(f"lfuse:{labk}")
    return out


def dev(pod_out, arms):
    M.register()
    LP = {k: lp_series(pod_out, k) for k in arms}
    data = lab.dataset("dev")
    res = {}
    for name, fn in methods(LP).items():
        s, _ = lab.curve({v: fn(v) for v in data}, data)
        res[name] = s; print(name, s, flush=True)
    (HERE / "runs" / "lp_dev.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "dev":
        dev(sys.argv[2], sys.argv[3:])
