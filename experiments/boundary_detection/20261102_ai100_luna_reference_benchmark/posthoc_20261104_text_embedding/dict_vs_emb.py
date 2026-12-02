"""2단계: 사전(동사·대상 글자 그대로 비교) 대신 글 임베딩으로 라벨 바뀜을 재면 경계가 어떻게 되나. 새 호출 없음(사후 탐색, 사전 등록 없음).

  python text_emb.py && python -X utf8 dict_vs_emb.py > results.txt
"""
import json, pathlib, sys
import numpy as np
from scipy.ndimage import uniform_filter1d
WS = pathlib.Path(r"C:/Users/SSAFY/Desktop/robotable_hj_workspace")
F5 = WS / "S15P31E109-luna-ref-bench/experiments/boundary_detection/20261102_ai100_luna_reference_benchmark"
L370 = WS / "shared-data/ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/runs/ai100_b120w448_v4f"
LR3 = WS / "S15P31E109-402-loop/experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop/runs/dev10_v4_read3"
R404 = WS / "S15P31E109-404-recipe/experiments/boundary_detection/20261103_S15P31E109-404_recipe_steps_ref/recipe_steps_ref.json"
SEL = WS / "S15P31E109-402-loop/experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop/selection_dev10.json"
TE = pathlib.Path(__file__).resolve().parent / "cache"
J = lambda p: json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
E = np.load(TE / "E.npy"); IDX = {t: i for i, t in enumerate(J(TE / "texts.json"))}
ref5 = J(F5 / "runs/ref/reference_boundaries.json")["clips"]; ref4 = J(R404)["clips"]
dev = [v for v in J(F5 / "split.json")["dev"] if v in ref5 and v in ref4]
dev10 = J(SEL)["videos"]

def fields(r):
    v, o, d = (r.get("verb") or ""), str(r.get("object") or "").strip(), (r.get("desc") or "")[:200]
    return {"verb": v, "objraw": o.lower(), "vo": f"{v} {o}".strip() or "nothing", "obj": o or "nothing", "desc": d or "nothing"}
def dense(path, n=None):
    rows = sorted(J(path), key=lambda r: int(r["t"])); n = n or int(rows[-1]["t"]) + 1; out = []; j = 0
    for t in range(n):
        while j + 1 < len(rows) and int(rows[j + 1]["t"]) <= t: j += 1
        out.append(fields(rows[j]))
    return out
def cos_change(e, w=2):
    n = len(e); c = np.cumsum(np.vstack([np.zeros((1, e.shape[1])), e]), 0); s = np.zeros(n)
    for i in range(1, n):
        a0, b1 = max(0, i - w), min(n, i + w); a = (c[i] - c[a0]) / (i - a0); b = (c[b1] - c[i]) / (b1 - i)
        s[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)
    return s
zn = lambda s: (s - s[1:].mean()) / (s[1:].std() + 1e-9)
sm = lambda s: uniform_filter1d(s, 3, mode="nearest")
def chg(rows, key):
    c = np.zeros(len(rows))
    for i in range(1, len(rows)): c[i] = float(rows[i][key] != rows[i - 1][key])
    return c
def emb(rows, key): return E[[IDX[r[key]] for r in rows]]
def signals(rows):
    A = 6 * (sm(chg(rows, "objraw")) + 0.5 * sm(chg(rows, "verb")))
    B = zn(cos_change(emb(rows, "vo"))) + zn(cos_change(emb(rows, "obj")))
    C = cos_change(emb(rows, "desc"))
    return {"사전 (동사·대상 글자 비교)": A, "임베딩 (동사·대상 글)": B, "임베딩 (desc만, 사전 없음)": C,
            "사전 + 임베딩 동사·대상 (f5 꼴, CLIP 대신 Gemma)": A + B, "임베딩 (동사·대상 + desc)": B + zn(C)}
def pick(s, k, n, gap=2):
    order = np.argsort(-s[1:], kind="stable") + 1; ch = []; taken = np.zeros(len(s) + gap + 1, bool)
    for i in order:
        if len(ch) >= k: break
        t = i - 0.5
        if not (1.0 < t < n - 1.0): continue
        if not taken[max(0, i - gap + 1):i + gap].any(): ch.append(t); taken[i] = True
    return sorted(ch)
k_of = lambda d, n: max(1, round(d * n / 60))
def match(p, r, tol=2.0):
    p, r = sorted(p), sorted(r); i = j = tp = 0
    while i < len(p) and j < len(r):
        if p[i] < r[j] - tol: i += 1
        elif r[j] < p[i] - tol: j += 1
        else: tp += 1; i += 1; j += 1
    return tp
def prf(rows):
    tp, k, r = (sum(x[i] for x in rows.values()) for i in range(3))
    return (2 * tp / (k + r) if k + r else 0, tp / k if k else 0, tp / r if r else 0, k, r)
SIG = {v: signals(dense(L370 / v / "labels.json")) for v in dev}
names = list(SIG[dev[0]])
rng = np.random.default_rng(20261104); BOOT = [list(rng.choice(dev, len(dev))) for _ in range(2000)]
def table(title, target, ds, vids, boot=True):
    print(f"\n== {title}")
    for d in ds:
        print(f"  분당 {d:g}개   F1     P      R      경계/정답   F1 차(사전 대비, 95%)")
        res = {}
        for nm in names:
            res[nm] = {v: (lambda p, R: (match(p, R), len(p), len(R)))(pick(SIG[v][nm] if v in SIG else None, k_of(d, len(SIG[v][nm])), len(SIG[v][nm])), target(v, d)) for v in vids}
        base = res[names[0]]
        for nm in names:
            f1, P, Rc, k, r = prf(res[nm]); ci = ""
            if nm != names[0] and boot:
                dd = [prf({v: res[nm][v] for v in s})[0] - prf({v: base[v] for v in s})[0] for s in BOOT]
                ci = f"{f1 - prf(base)[0]:+.3f} ({np.percentile(dd, 2.5):+.3f}~{np.percentile(dd, 97.5):+.3f})"
            print(f"    {nm:42s} {f1:.3f}  {P:.3f}  {Rc:.3f}  {k:5d}/{r:<5d} {ci}")
table("f5 기준(Luna 라벨 경계, 사전 바뀜 + CLIP 글 거리로 만듦 → 사전·f5꼴은 순환) · 개발 %d클립" % len(dev), lambda v, d: ref5[v]["by_d"][str(d)], (2, 8), dev)
table("404 레시피 단계 정답(desc 포함 판독으로 Luna가 묶음) · 개발 %d클립" % len(dev), lambda v, d: ref4[v]["boundaries"], (2,), dev)
# 다시 읽기 안정성: 같은 표현으로 370 1초 판독과 4판 3초 판독(따로 읽음)에서 낸 경계가 얼마나 같은가
print("\n== 다시 읽기 안정성: 370 1초 판독 경계 대 4판 3초 판독(다른 날·다른 지시문 v4f_e3) 경계 · 개발 10클립")
for d in (2, 8):
    print(f"  분당 {d}개   F1     P      R")
    for nm in names:
        rows = {}
        for v in dev10:
            n = len(SIG[v][nm]); s3 = signals(dense(LR3 / v / "labels.json", n))[nm]
            a, b = pick(SIG[v][nm], k_of(d, n), n), pick(s3, k_of(d, n), n)
            rows[v] = (match(b, a), len(b), len(a))
        f1, P, Rc, k, r = prf(rows); print(f"    {nm:42s} {f1:.3f}  {P:.3f}  {Rc:.3f}")

# 다시 읽기 안정성의 사전 대비 차이(클립 부트스트랩 2000회, 개발 10클립)
print("\n== 다시 읽기 안정성: 사전 대비 F1 차이 (95%)")
SIG10 = {v: signals(dense(L370 / v / "labels.json")) for v in dev10}
rng = np.random.default_rng(7); B = [list(rng.choice(dev10, 10)) for _ in range(2000)]
for d in (2, 8):
    res = {}
    for nm in names:
        res[nm] = {}
        for v in dev10:
            n = len(SIG10[v][nm]); s3 = signals(dense(LR3 / v / "labels.json", n))[nm]
            a, b = pick(SIG10[v][nm], k_of(d, n), n), pick(s3, k_of(d, n), n); res[nm][v] = (match(b, a), len(b), len(a))
    for nm in names[1:]:
        dd = [prf({v: res[nm][v] for v in s})[0] - prf({v: res[names[0]][v] for v in s})[0] for s in B]
        print(d, nm, f"{prf(res[nm])[0]-prf(res[names[0]])[0]:+.3f} ({np.percentile(dd,2.5):+.3f}~{np.percentile(dd,97.5):+.3f})")
