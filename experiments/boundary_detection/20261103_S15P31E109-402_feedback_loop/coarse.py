"""3판: 아래에서 위로의 듬성 층(레시피 단계 경계) 고르는 방법 비교 (S15P31E109-402). 정의는 preregistration.md 「3판 추가 등록」.

  python coarse.py run [클립 ...]   2판 bu의 작은 구간·라벨을 복원해 후보별 듬성 경계와 레시피 판정 → runs/<RUN>/<클립>/result.json
  python coarse.py score            → runs/<RUN>/results.json

새 라벨 호출은 없다. Luna는 group_hint 묶기와 맥락 분석(후보마다 2회)에만 쓴다.
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import loop as L
import loop2 as L2
from loop import HERE, Clip, kts, renumber

RUN = os.environ.get("LOOP_RUN", "dev10_v3_coarse")
SRC = HERE / "runs" / "dev10_v2_bu"
CANDS = ("kts_d2", "rank", "group_v2_fill", "group_hint", "group_hint_fill")
HINT = ("Each line also shows change=high/mid/low: how much the picture changes at the START of that segment compared with the "
        "segment before it. Recipe steps usually start where the change is high. Aim for about {K} steps in this part.")


def restore(v: str, feats: np.ndarray) -> list[dict]:
    """2판 bu의 기본 작은 구간(KTS 분당 8개)과 그 라벨(label_base 답, 재시도 포함 마지막 답 우선)."""
    k = max(1, round(L2.CFG2["fine_d"] * len(feats) / 60))
    ed = [0] + kts(feats, k, L2.CFG2["min_len"]) + [len(feats)]
    segs = renumber([dict(s=a, e=b) for a, b in zip(ed[:-1], ed[1:])])
    got = {}
    for d in sorted((SRC / v / "calls").glob("*_label_base")):
        ans = json.loads((d / "answer.json").read_text(encoding="utf-8"))
        for r in (ans or {}).get("segments", []) if isinstance(ans, dict) else []:
            got[int(r["id"])] = r
    for sg in segs:
        r = got.get(sg["id"], {})
        sg.update(verb=str(r.get("verb", "")), object=str(r.get("object", "")).lower().strip(), desc=str(r.get("desc", "")))
    assert [s["s"] for s in segs[1:]] == json.loads((SRC / v / "result.json").read_text(encoding="utf-8"))["base"], v
    return segs


def scores(feats: np.ndarray, segs: list[dict]) -> np.ndarray:
    """작은 경계 i(segs[i]의 시작, i≥1)의 점수 = 임베딩 변화 백분위 + 동사 바뀜 + 대상 바뀜."""
    m = np.stack([feats[s["s"]:s["e"]].mean(0) for s in segs])
    m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
    emb = 1 - (m[1:] * m[:-1]).sum(1)
    pct = emb.argsort().argsort() / max(1, len(emb) - 1)
    verb = np.array([segs[i]["verb"] != segs[i - 1]["verb"] for i in range(1, len(segs))], float)
    obj = np.array([segs[i]["object"] != segs[i - 1]["object"] for i in range(1, len(segs))], float)
    return pct + verb + obj  # 길이 len(segs)-1, 인덱스 j ↔ segs[j+1] 시작


def fill(idx: set[int], sc: np.ndarray, K: int) -> list[int]:
    """경계 집합(작은 구간 번호, 1부터)을 점수로 K개에 맞춘다."""
    idx = set(idx)
    if len(idx) > K:
        idx = set(sorted(idx, key=lambda i: -sc[i - 1])[:K])
    for i in sorted(range(1, len(sc) + 1), key=lambda i: -sc[i - 1]):
        if len(idx) >= K:
            break
        idx.add(i)
    return sorted(idx)


def group_hint(c: Clip, segs: list[dict], sc: np.ndarray, K: int) -> set[int]:
    q1, q2 = np.quantile(sc, [1 / 3, 2 / 3]) if len(sc) else (0, 0)
    tag = lambda i: "start" if i == 0 else ("high" if sc[i - 1] >= q2 else "mid" if sc[i - 1] >= q1 else "low")
    out, prev, B = set(), "", L2.CFG2["group_batch"]
    for b in range(0, len(segs), B):
        part = segs[b:b + B]
        lines = "\n".join(f"{j + 1} | {s['s']}-{s['e']} | {s['verb']} {s['object']} | {s['desc']} | change={tag(b + j)}" for j, s in enumerate(part))
        kk = max(1, round(K * len(part) / len(segs)))
        body = (L2.PROMPT_GROUP.replace("{SEGMENTS}", lines).replace("{EXTRA}", " " + HINT.replace("{K}", str(kk)))
                .replace("{PREV}", f"The previous part of the video ended with the step: {prev}\n" if prev else "")
                .replace("Each line: id | start-end seconds | verb object | description.",
                         "Each line: id | start-end seconds | verb object | description | change."))
        ans = c.call("group_hint", body, [])
        rows = sorted([r for r in ((ans or {}).get("steps", []) if isinstance(ans, dict) else []) if isinstance(r, dict) and "first" in r],
                      key=lambda r: int(r["first"]))
        firsts = {int(r["first"]) for r in rows if 1 <= int(r["first"]) <= len(part)}
        out |= {b + f - 1 for f in firsts if b + f - 1 >= 1}
        if b > 0:
            out.add(b)  # 묶음 사이 경계는 항상 단계 경계(2판과 같은 처리)
        prev = str(rows[-1].get("name", "")) if rows else ""
    return out


def to_units(segs: list[dict], idx: list[int], names: dict | None = None) -> list[dict]:
    ed = [0] + idx + [len(segs)]
    us = []
    for n, (a, b) in enumerate(zip(ed[:-1], ed[1:]), 1):
        inner = segs[a:b]
        lab = []
        for s in inner:
            t = f"{s['verb']} {s['object']}".strip()
            if t and t not in lab:
                lab.append(t)
        desc = (names or {}).get(a) or "; ".join(lab[:4])
        us.append(dict(id=n, s=inner[0]["s"], e=inner[-1]["e"], verb="", object="", desc=desc, mixed=False))
    return us


def run_clip(v: str) -> dict:
    out = HERE / "runs" / RUN / v
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    c, t0 = Clip(v, out), time.monotonic()
    segs = restore(v, c.feats)
    sc = scores(c.feats, segs)
    K = max(1, round(2 * c.n / 60))
    starts = {s["s"]: i for i, s in enumerate(segs)}
    v2 = json.loads((SRC / v / "result.json").read_text(encoding="utf-8"))
    g2 = {starts[t] for t in v2["coarse_noloop"] if t in starts}
    names2 = {starts[st["s"]]: st["name"] for st in v2["steps"] if st["s"] in starts}
    gh = group_hint(c, segs, sc, K)
    cand = {"rank": fill(set(), sc, K), "group_v2_fill": fill(g2, sc, K), "group_hint": sorted(gh), "group_hint_fill": fill(gh, sc, K)}
    k2 = kts(c.feats, K, L2.CFG2["min_len"])
    res = dict(clip=v, n=c.n, K=K, cand={k: [segs[i]["s"] for i in idx] for k, idx in cand.items()}, kts_d2=k2, ctx={})
    for name, idx in cand.items():
        res["ctx"][name] = L2.stable_ctx(c, to_units(segs, idx, names2 if name == "group_v2_fill" else None), name)
    # kts_d2 단계 설명은 KTS 경계에 가장 가까운 작은 구간 경계로 맞춰 만든다(판정용)
    near = sorted({min(range(1, len(segs)), key=lambda i: abs(segs[i]["s"] - t)) for t in k2})
    res["ctx"]["kts_d2"] = L2.stable_ctx(c, to_units(segs, near), "kts_d2")
    res.update(calls=c.calls, luna_calls=len(c.calls), wall_s=round(time.monotonic() - t0, 1))
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(v, f"K={K} " + " ".join(f"{k}:{len(x)}개/문제{len(res['ctx'][k]['problems'])}" for k, x in res["cand"].items()),
          f"kts_d2 문제{len(res['ctx']['kts_d2']['problems'])}, 호출 {len(c.calls)}, {res['wall_s']}s", flush=True)
    return res


def score():
    refs = json.loads((L.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    R = {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in (HERE / "runs" / RUN).glob("ai100-*/result.json")}
    vids = sorted(R)
    rows = {}
    for v in vids:
        n, ref = refs[v]["n"], refs[v]["by_d"]["2"]
        P = dict(R[v]["cand"], kts_d2=R[v]["kts_d2"])
        rows[v] = {}
        for name, pred in P.items():
            p = [x - 0.5 for x in pred]
            rng = random.Random(f"20261103|{v}|2|{len(p)}")
            rnd = float(np.mean([L.match(sorted(rng.uniform(1, n - 1) for _ in p), ref) for _ in range(200)]))
            rows[v][name] = (L.match(p, ref), len(p), len(ref), rnd, len(R[v]["ctx"][name]["problems"]))
    agg = lambda nm, vs: (lambda tp, k, r, rd: dict(f1=round(2 * tp / (k + r), 4), rand_f1=round(2 * rd / (k + r), 4), k=k, nref=r))(
        *(sum(rows[v][nm][i] for v in vs) for i in range(4)))
    names = ("kts_d2",) + CANDS
    table = {nm: dict(agg(nm, vids), recipe_pass=sum(rows[v][nm][4] == 0 for v in vids), problems=sum(rows[v][nm][4] for v in vids)) for nm in names}
    rng = np.random.default_rng(20261103)
    diffs = {}
    for a in CANDS:
        for b in ("kts_d2", "group_v2_fill"):
            if a == b:
                continue
            bs = []
            for _ in range(2000):
                s = [vids[i] for i in rng.integers(0, len(vids), len(vids))]
                bs.append(agg(a, s)["f1"] - agg(b, s)["f1"])
            diffs[f"{a} - {b}"] = dict(v=round(table[a]["f1"] - table[b]["f1"], 4), ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])
    out = dict(run=RUN, clips=len(vids), table=table, diffs=diffs, luna_calls=sum(R[v]["luna_calls"] for v in vids),
               per_clip={v: {k: list(x) for k, x in rows[v].items()} for v in vids})
    (HERE / "runs" / RUN / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(table=table, diffs=diffs, luna_calls=out["luna_calls"]), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "3"))) as pool:
            list(pool.map(run_clip, sys.argv[2:] or L.CLIPS))
    elif sys.argv[1] == "score":
        score()
