"""S15P31E109-376: Luna 전체 판독(1초마다)을 기준으로, 일부 초만 읽었을 때 375 최종 결합(lfuse) 경계를 얼마나 재현하는지 잰다.
새 Luna 호출 없음: 이미 있는 1초 라벨에서 '읽은 초'만 남겨 흉내 낸다. 방식·지표는 preregistration.md.
실행: python sim.py ai100_dev|ai100_test|ek_dev|ek_locked [설정이름...]
"""
import json
import math
import pathlib
import random
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261102_S15P31E109-375_s1_strength"))
import lab  # noqa: E402
import run_iter as ri  # noqa: E402
import scorers as sc  # noqa: E402
import evaluate_runs as ev  # noqa: E402
from ek_eval import match_boundaries  # noqa: E402

A370 = lab.ROOT / "ai100_370/experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel"
lab.LUNA_RUNS["b120f"].append((str(A370 / "runs"), ("ai100_b120w448_v4f",)))
lab.LUNA_RUNS["b72a"] = [(str(A370 / "runs"), ("ai100_b72w448",))]
lab.LUNA_RUNS["b120e3"] = [("20261102_S15P31E109-376_luna_call_reduction/runs",  # 5회차: 실제 3초마다 판독
                            ("ai100_b120w448_v4f_e3", "dev_b120w448_v4f_e3", "lock_b120w448_v4f_e3"))]
DENS = (1, 2, 4, 6, 8, 12)
TOL = 2.0
SEED = 20261102

_full_rows = lab.luna_rows
SIM = {}


def _rows(vid, kind="b18"):
    return SIM[vid] if kind == "sim" else _full_rows(vid, kind)


lab.luna_rows = _rows  # lab.luna_change·zeroshot.luna_text_change가 이 함수를 거친다


# ---------- 자료 ----------

def ai100_split():
    sel = json.loads((A370 / "selection_ai100.json").read_text(encoding="utf-8"))
    src = {v: sel["clip_meta"][v]["source_key"] for v in sel["videos"]}
    groups = sorted(set(src.values()))
    random.Random(SEED).shuffle(groups)
    dev_g = set(groups[:len(groups) // 2])
    dev = sorted(v for v in src if src[v] in dev_g)
    test = sorted(v for v in src if src[v] not in dev_g)
    return {"ai100_dev": dev, "ai100_test": test}


def clips(split):
    if split == "ai100_real":
        return {v: None for v in json.loads((HERE / "selection_ai100_real.json").read_text(encoding="utf-8"))["videos"]}
    if split.startswith("ai100"):
        return {v: None for v in ai100_split()[split]}
    return lab.dataset("dev" if split == "ek_dev" else "locked")


# ---------- 읽을 초 고르기 ----------

def akey(r):
    return f"{r.get('verb')}|{r.get('object')}"


def uniform(n, k):
    return set(range(0, n, k)) | {n - 1}


def s1_strength(v, n):
    return sc.zn(sc.cos_change(lab.emb(ri.B16, v), 3))[:n]


def peaks(v, n, k):
    budget = math.ceil(n / k)
    r = uniform(n, 2 * k)
    s = s1_strength(v, n)
    m = max(0, (budget - len(r)) // 2)
    for t in lab.pick(s, m, gap=2, dur=n):  # 경계 t = i-0.5 → 초 i-1, i
        i = int(t + 0.5)
        r |= {i - 1, i}
    return r


def refine(v, n, rows, K, use_s1, level="action"):
    """K초마다 읽고, 이웃 판독이 다른 구간만 다시 읽는다. 반환 (읽은 초, 라운드 수).
    level="object"(2회차 추가): 대상(object)이 바뀐 구간만 다시 읽는다. 대상 빈 값은 '없음'으로 비교한다."""
    full = ev.dense(rows, n)
    key = [akey(r) for r in full] if level == "action" else [r.get("object") or "" for r in full]
    read = uniform(n, K)
    s = s1_strength(v, n) if use_s1 else None
    pts = sorted(read)
    todo = [(a, b) for a, b in zip(pts, pts[1:]) if key[a] != key[b] and b - a > 1]
    rounds = 1
    first = set(todo)
    while todo:
        rounds += 1
        nxt = []
        for a, b in todo:
            if use_s1 and (a, b) in first:
                i = a + 1 + int(np.argmax(s[a + 1:b + 1]))  # 초 i-1→i 경계가 가장 강한 곳
                probe = [p for p in (i - 1, i) if a < p < b]
            else:
                probe = [(a + b) // 2]
            read |= set(probe)
            seg = sorted({a, b, *probe})
            nxt += [(x, y) for x, y in zip(seg, seg[1:]) if key[x] != key[y] and y - x > 1]
        todo = nxt
    return read, rounds


def its(v, n, k, alpha):
    """3회차(BOLT 역변환 샘플링): S1 강도를 0~1로 바꿔 alpha제곱한 분포에서 같은 간격 분위수 초를 읽는다. alpha=0이면 균등."""
    budget = math.ceil(n / k)
    s = s1_strength(v, n)
    s = (s - s.min()) / (s.max() - s.min() + 1e-9)
    w = (s + 1e-3) ** alpha
    cdf = np.cumsum(w) / w.sum()
    r = {int(min(n - 1, np.searchsorted(cdf, (j + 0.5) / budget))) for j in range(budget)} | {0, n - 1}
    return r


def fill_s1(v, n, rows, read):
    """3회차(Timestamp 방식 채우기): 이웃 판독 a<b의 라벨이 다르면 바뀜을 a~b 사이 S1 최고점에 둔다. 같으면 a 라벨로 채운다."""
    byt = {int(r["t"]): r for r in ev.dense(rows, n)}
    s = s1_strength(v, n)
    pts = sorted(t for t in read if t in byt)
    out = [None] * n
    for t in range(0, pts[0]):
        out[t] = byt[pts[0]]
    for a, b in zip(pts, pts[1:]):
        cut = b
        if akey(byt[a]) != akey(byt[b]) and b - a > 1:
            cut = a + 1 + int(np.argmax(s[a + 1:b + 1]))
        for t in range(a, b):
            out[t] = byt[a] if t < cut else byt[b]
    for t in range(pts[-1], n):
        out[t] = byt[pts[-1]]
    return [{**r, "t": t} for t, r in enumerate(out)]


CONFIGS = {f"U{k}": ("U", k) for k in (2, 3, 4, 6, 8)}
CONFIGS.update({f"P{k}": ("P", k) for k in (2, 3, 4, 6, 8)})
CONFIGS.update({f"R{K}": ("R", K) for K in (4, 8, 16)})
CONFIGS.update({f"RS{K}": ("RS", K) for K in (4, 8, 16)})
CONFIGS.update({f"RO{K}": ("RO", K) for K in (4, 6, 8, 12, 16)})  # 2회차: 대상 바뀜만 다시 읽기
CONFIGS.update({f"RSO{K}": ("RSO", K) for K in (4, 6, 8, 12, 16)})
CONFIGS.update({f"I{k}a{a}": ("I", (k, a)) for k in (3, 4, 6) for a in (-1, -0.5, 0.5, 1, 2)})  # 3회차, 음수 alpha는 4회차(S1이 약한 곳을 더 읽기)
FILL_S1 = {"U", "I", "P"}  # 이름 끝에 F를 붙이면 S1 채우기(예: U4F)


def choose(cfg, v, n, rows):
    kind, p = CONFIGS[cfg.rstrip("F")] if cfg.endswith("F") else CONFIGS[cfg]
    if kind == "I":
        return its(v, n, *p), 1
    if kind == "U":
        return uniform(n, p), 1
    if kind == "P":
        return peaks(v, n, p), 1
    return refine(v, n, rows, p, kind in ("RS", "RSO"), "object" if kind in ("RO", "RSO") else "action")


# ---------- 측정 ----------

def picks(s, n):
    return {d: lab.pick(s, max(1, round(d * n / 60)), dur=n) for d in DENS}


def run(split, cfgs, real_kind=None):
    data = clips(split)
    base = {}
    for v in data:
        s = ri.lfuse(v, ("b120f",))
        base[v] = (s, len(s), _full_rows(v, "b120f"))
    out = {}
    for cfg in cfgs:
        tp = {d: [0, 0, 0] for d in DENS}
        agree = {"action": [0, 0], "object": [0, 0]}
        nread = ntot = 0
        rounds = []
        scores = {}
        for v, (s_full, n, rows) in base.items():
            if cfg == "full":
                s_red, read, rd = s_full, set(range(n)), 1
            elif cfg.startswith("real:"):
                s_red, read, rd = ri.lfuse(v, (cfg[5:],)), {int(r["t"]) for r in _full_rows(v, cfg[5:])}, 1
                SIM[v] = _full_rows(v, cfg[5:])
            else:
                read, rd = choose(cfg, v, n, rows)
                byt = {int(r["t"]): r for r in ev.dense(rows, n)}
                SIM[v] = fill_s1(v, n, rows, read) if cfg.endswith("F") else [byt[t] for t in sorted(read) if t in byt]
                s_red = ri.lfuse(v, ("sim",))
            scores[v] = s_red
            nread += len([t for t in read if t < n]); ntot += n; rounds.append(rd)
            pf, pr = picks(s_full, n), picks(s_red, n)
            for d in DENS:
                tp[d][0] += len(match_boundaries(pr[d], pf[d], TOL)); tp[d][1] += len(pr[d]); tp[d][2] += len(pf[d])
            if cfg != "full":
                fr = ev.dense(rows, n); rr = ev.dense(SIM[v], n)
                for lv in agree:
                    kf, kr = ev.keys(fr, lv), ev.keys(rr, lv)
                    agree[lv][0] += sum(a == b for a, b in zip(kf, kr)); agree[lv][1] += min(len(kf), len(kr))
        f1 = {d: round(2 * a / (b + c), 4) if b + c else 0.0 for d, (a, b, c) in tp.items()}
        row = dict(split=split, cfg=cfg, clips=len(base), r=round(nread / ntot, 4), rounds_max=max(rounds),
                   rounds_mean=round(float(np.mean(rounds)), 2), fid_b=round(float(np.mean(list(f1.values()))), 4), fid_by_d=f1,
                   label_agree={lv: round(a / b, 4) if b else 1.0 for lv, (a, b) in agree.items()})
        if split.startswith("ek"):
            summ, _ = lab.curve(scores, data, with_random=False)
            row["human"] = summ
        out[cfg] = row
        print(json.dumps({k: row[k] for k in ("cfg", "r", "rounds_max", "fid_b", "label_agree")} | ({"human_main": row["human"]["main"]} if "human" in row else {}), ensure_ascii=False), flush=True)
    return out


def main():
    split = sys.argv[1]
    cfgs = sys.argv[2:] or list(CONFIGS)
    if cfgs == ["fill"]:  # 3회차: 한 번에 읽는 방식에 S1 채우기
        cfgs = [c + "F" for c in CONFIGS if CONFIGS[c][0] in FILL_S1]
    t0 = time.time()
    res = run(split, cfgs)
    rd = HERE / "runs"
    rd.mkdir(exist_ok=True)
    name = f"sim_{split}{'_' + '_'.join(c.replace(':', '-') for c in sys.argv[2:]) if sys.argv[2:] else ''}.json"
    (rd / name).write_text(json.dumps(dict(split=split, seconds=round(time.time() - t0, 1), results=res), ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", rd / name, round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()
