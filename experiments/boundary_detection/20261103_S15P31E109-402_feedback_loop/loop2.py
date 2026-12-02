"""피드백 루프 2판: 위에서 아래로(td2) vs 아래에서 위로(bu) (S15P31E109-402). 정의는 preregistration.md 「2판 추가 등록」.

  python loop2.py run td2|bu [클립 ...]   → runs/<RUN>_<방식>/<클립>/result.json  (RUN 기본 dev10_v2)
  python loop2.py score                   → runs/<RUN>_compare.json

1판 loop.py의 KTS·Luna 호출·구간 라벨·맥락 분석을 그대로 가져다 쓰고, 1판에서 고친 네 가지
(걸렸다 확인 호출, 30% 상한 제거, 맥락 분석 2회 일치, 끝 합치기)와 아래에서 위로 방식을 더한다.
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
from loop import CFG, HERE, Clip, kts, renumber, same

RUN = os.environ.get("LOOP_RUN", "dev10_v2")
CFG2 = dict(coarse_d=2, fine_d=8, min_len=CFG["min_len"], max_steps=3, max_rounds=3, ctx_votes=2, group_batch=150)
PROMPT_VERIFY = (HERE / "prompt_verify.txt").read_text(encoding="utf-8")
PROMPT_GROUP = (HERE / "prompt_group.txt").read_text(encoding="utf-8")


def lab(sg) -> str:
    return f"{sg.get('verb', '')} {sg.get('object', '')}".strip() + f" ({sg.get('desc', '')})"


# ---------- 1판에서 고친 공통 부품 ----------

def stable_ctx(c: Clip, units: list[dict], tag: str) -> dict:
    """맥락 분석 2회. 같은 유형·겹치는 id로 두 번 다 나온 문제만 남긴다."""
    a, b = c.context(units, tag + "a"), c.context(units, tag + "b")
    keep = [p for p in a["problems"] if any(q["type"] == p["type"] and set(q["ids"]) & set(p["ids"]) for q in b["problems"])]
    return dict(recipe=a.get("recipe", []), problems=keep, raw=[a["problems"], b["problems"]])


def verify(c: Clip, cases: list[dict], tag: str) -> dict:
    if not cases:
        return {}
    text = "\n\n".join(f"case {x['case']}: problem = {x['why']}\n  original {x['s']}-{x['e']} s: {x['parent']}\n  parts: " +
                       "; ".join(f"{s['s']}-{s['e']} s {lab(s)}" for s in x["subs"]) for x in cases)
    ans = c.call(f"verify_{tag}", PROMPT_VERIFY.replace("{CASES}", text), [])
    rows = (ans or {}).get("results", []) if isinstance(ans, dict) else []
    return {int(r["case"]): bool(r.get("fixed")) for r in rows if isinstance(r, dict) and "case" in r}


def step_down(c: Clip, targets: list[dict], tag: str, review: list) -> dict:
    """targets(구간 dict, 'why' 포함)를 KTS 경계 1→2→3개로 점진 재분할. 확인 호출이 '고쳤다'고 한 것만 {id: 작은 구간들}로 돌려준다."""
    pending, accepted = {t["id"]: t for t in targets}, {}
    for k in range(1, CFG2["max_steps"] + 1):
        trial = []
        for i, sg in list(pending.items()):
            local = kts(c.feats[sg["s"]:sg["e"]], k, CFG2["min_len"])
            if len(local) < k:  # 더 나눌 수 없음
                review.append(dict(s=sg["s"], e=sg["e"], reason="too_short", why=sg["why"]))
                del pending[i]
                continue
            ed = [sg["s"]] + [sg["s"] + x for x in local] + [sg["e"]]
            trial.append((i, [dict(s=a, e=b2, id=1000 * (len(trial) + 1) + j + 1) for j, (a, b2) in enumerate(zip(ed[:-1], ed[1:]))]))
        if not trial:
            break
        c.label([s for _, subs in trial for s in subs], f"{tag}k{k}")
        cases = [dict(case=n + 1, why=pending[i]["why"], s=pending[i]["s"], e=pending[i]["e"], parent=lab(pending[i]), subs=subs)
                 for n, (i, subs) in enumerate(trial) if any(not same(a, b2) for a, b2 in zip(subs[:-1], subs[1:]))]
        ok = verify(c, cases, f"{tag}k{k}")
        for n, (i, subs) in enumerate(trial):
            if ok.get(n + 1):
                accepted[i] = (k, subs)
                pending.pop(i)
    for i, sg in pending.items():
        review.append(dict(s=sg["s"], e=sg["e"], reason="no_signal", why=sg["why"]))
    return accepted


def merge_same(segs: list[dict]) -> list[dict]:
    out = []
    for sg in segs:
        if out and same(out[-1], sg) and sg.get("verb"):
            out[-1] = dict(out[-1], e=sg["e"])
        else:
            out.append(dict(sg))
    return renumber(out)


def base(c: Clip, d: int, tag: str) -> list[dict]:
    k = max(1, round(d * c.n / 60))
    ed = [0] + kts(c.feats, k, CFG2["min_len"]) + [c.n]
    segs = renumber([dict(s=a, e=b) for a, b in zip(ed[:-1], ed[1:])])
    c.label(segs, tag)
    return segs


def why_of(probs, types) -> dict:
    out = {}
    for p in probs:
        if p["type"] in types:
            for i in p["ids"]:
                out.setdefault(i, f"{p['type']}: {p.get('why', '')}")
    return out


# ---------- 위에서 아래로 2판 ----------

def run_td2(c: Clip) -> dict:
    segs = base(c, CFG2["coarse_d"], "base")
    base_b = [s["s"] for s in segs[1:]]
    ctx = ctx0 = stable_ctx(c, segs, "r0")
    review, rounds = [], []
    for r in range(1, CFG2["max_rounds"] + 1):
        probs = ctx["problems"]
        if not probs:
            break
        byid = {s["id"]: s for s in segs}
        review += [dict(s=byid[i]["s"], e=byid[i]["e"], reason="order", why=p.get("why", "")) for p in probs if p["type"] == "order" for i in p["ids"]]
        merge_ids = {i for p in probs if p["type"] == "redundant" for i in p["ids"]}
        why = why_of(probs, ("missing", "mixed"))
        targets = [dict(byid[i], why=w) for i, w in why.items() if byid[i]["e"] - byid[i]["s"] >= 2 * CFG2["min_len"]]
        acc = step_down(c, targets, f"r{r}", review)
        new, merged = [], 0
        for sg in segs:
            if sg["id"] in acc:
                new += [dict(x, id=None) for x in merge_same(acc[sg["id"]][1])]  # 원래 구간 번호와 겹치지 않게
            elif sg["id"] in merge_ids and new and new[-1].get("id") in merge_ids and same(new[-1], sg):
                new[-1] = dict(new[-1], e=sg["e"]); merged += 1
            else:
                new.append(sg)
        rounds.append(dict(round=r, problems=probs, split={str(i): dict(k=k, into=len(s)) for i, (k, s) in acc.items()}, merged=merged))
        if not acc and not merged:
            break
        segs = renumber(new)
        ctx = stable_ctx(c, segs, f"r{r}")
    final = merge_same(segs)
    b = [s["s"] for s in final[1:]]
    return dict(coarse=b, fine=b, base=base_b, segments=final, ctx0=ctx0, ctx=ctx, rounds=rounds, review=review)


# ---------- 아래에서 위로 ----------

def group(c: Clip, fine: list[dict], tag: str, extra: str = "") -> list[list[dict]]:
    """작은 구간들을 레시피 단계로 묶는다. 돌려주는 값은 단계마다 작은 구간 dict 목록."""
    steps, prev = [], ""
    for i in range(0, len(fine), CFG2["group_batch"]):
        part = fine[i:i + CFG2["group_batch"]]
        lines = "\n".join(f"{j + 1} | {s['s']}-{s['e']} | {s.get('verb', '')} {s.get('object', '')} | {s.get('desc', '')}" for j, s in enumerate(part))
        body = (PROMPT_GROUP.replace("{SEGMENTS}", lines).replace("{EXTRA}", (" " + extra) if extra else "")
                .replace("{PREV}", f"The previous part of the video ended with the step: {prev}\n" if prev else ""))
        ans = c.call(f"group_{tag}", body, [])
        rows = sorted([r for r in ((ans or {}).get("steps", []) if isinstance(ans, dict) else []) if isinstance(r, dict) and "first" in r],
                      key=lambda r: int(r["first"]))
        starts = sorted({1} | {int(r["first"]) for r in rows if 1 <= int(r["first"]) <= len(part)})  # 빈 곳 없이: 시작점만 믿는다
        names = {int(r["first"]): str(r.get("name", "")) for r in rows}
        for a, b in zip(starts, starts[1:] + [len(part) + 1]):
            steps.append(dict(name=names.get(a, ""), segs=part[a - 1:b - 1]))
        prev = steps[-1]["name"] if steps else ""
    return steps


def units(steps) -> list[dict]:
    return [dict(id=n + 1, s=st["segs"][0]["s"], e=st["segs"][-1]["e"], verb="", object="", desc=st["name"], mixed=False)
            for n, st in enumerate(steps)]


def run_bu(c: Clip) -> dict:
    fine = base(c, CFG2["fine_d"], "base")
    base_fine = [s["s"] for s in fine[1:]]
    steps = group(c, fine, "base")
    noloop = [st["segs"][0]["s"] for st in steps[1:]]
    ctx = ctx0 = stable_ctx(c, units(steps), "r0")
    review, rounds = [], []
    for r in range(1, CFG2["max_rounds"] + 1):
        probs = ctx["problems"]
        if not probs:
            break
        U = {u["id"]: u for u in units(steps)}
        review += [dict(s=U[i]["s"], e=U[i]["e"], reason="order", why=p.get("why", "")) for p in probs if p["type"] == "order" for i in p["ids"]]
        red = {i for p in probs if p["type"] == "redundant" for i in p["ids"]}
        mixed = why_of(probs, ("mixed",))
        missing = why_of(probs, ("missing",))
        # 빠진 단계: 그 단계 안 가장 긴 작은 구간을 점진 재분할
        targets = []
        for i, w in missing.items():
            seg = max(steps[i - 1]["segs"], key=lambda s: s["e"] - s["s"])
            if seg["e"] - seg["s"] >= 2 * CFG2["min_len"]:
                targets.append(dict(seg, id=i, why=w))
        acc = step_down(c, targets, f"r{r}", review)
        new, changed = [], 0
        for n, st in enumerate(steps, 1):
            if n in acc:
                k, subs = acc[n]
                tgt = max(st["segs"], key=lambda s: s["e"] - s["s"])
                segs2 = [x for s in st["segs"] for x in (subs if s is tgt else [s])]
                new += group(c, segs2, f"r{r}miss{n}"); changed += 1
            elif n in mixed and len(st["segs"]) >= 2:
                g = group(c, st["segs"], f"r{r}mix{n}", "These segments were judged to contain two or more recipe steps; split them into at least 2 steps.")
                new += g if len(g) >= 2 else [st]; changed += len(g) >= 2
            elif n in red and new and (n - 1) in red:  # 맥락 분석이 같은 단계라고 짚은 이웃 단계는 합친다
                new[-1] = dict(name=new[-1]["name"], segs=new[-1]["segs"] + st["segs"]); changed += 1
            else:
                new.append(st)
        rounds.append(dict(round=r, problems=probs, missing_split=sorted(acc), changed=changed))
        if not changed:
            break
        steps = new
        ctx = stable_ctx(c, units(steps), f"r{r}")
    fine_final = [s for st in steps for s in st["segs"]]
    return dict(coarse=[st["segs"][0]["s"] for st in steps[1:]], fine=[s["s"] for s in fine_final[1:]],
                base=base_fine, coarse_noloop=noloop, steps=[dict(name=st["name"], s=st["segs"][0]["s"], e=st["segs"][-1]["e"],
                                                                   n_fine=len(st["segs"])) for st in steps],
                ctx0=ctx0, ctx=ctx, rounds=rounds, review=review)


def run_clip(method: str, v: str) -> dict:
    out = HERE / "runs" / f"{RUN}_{method}" / v
    if (out / "result.json").exists():
        return json.loads((out / "result.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    c, t0 = Clip(v, out), time.monotonic()
    res = (run_td2 if method == "td2" else run_bu)(c)
    wall = time.monotonic() - t0
    res.update(clip=v, method=method, n=c.n, cfg=CFG2, calls=c.calls, luna_calls=len(c.calls),
               luna_wait_s=round(sum(x["elapsed_s"] for x in c.calls), 1), wall_s=round(wall, 1), sec_per_10min=round(wall / c.n * 600, 1))
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(method, v, f"n={c.n} 듬성 {len(res['coarse'])} 자세히 {len(res['fine'])}, 문제 {len(res['ctx0']['problems'])}→{len(res['ctx']['problems'])}, "
                     f"호출 {len(c.calls)}, {res['wall_s']}s", flush=True)
    return res


# ---------- 채점 ----------

def score():
    refs = json.loads((L.F5 / "runs/ref/reference_boundaries.json").read_text(encoding="utf-8"))["clips"]
    R = {m: {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in (HERE / "runs" / f"{RUN}_{m}").glob("ai100-*/result.json")}
         for m in ("td2", "bu")}
    vids = sorted(set(R["td2"]) & set(R["bu"]))
    h = lambda xs: [x - 0.5 for x in xs]
    preds, rows = {}, {}
    for v in vids:
        feats = np.load(L.EMB / f"{v}.npy").astype(np.float64)
        n = refs[v]["n"]
        k2, k8 = (kts(feats, max(1, round(d * len(feats) / 60)), CFG2["min_len"]) for d in (2, 8))
        P = {"kts_d2": (k2, k2), "kts_d8": (k8, k8),
             "td2": (R["td2"][v]["coarse"], R["td2"][v]["fine"]),
             "bu": (R["bu"][v]["coarse"], R["bu"][v]["fine"]),
             "bu_noloop": (R["bu"][v]["coarse_noloop"], R["bu"][v]["base"])}
        for name in ("td2", "bu"):  # 같은 개수 전체 KTS 대조
            co, fi = P[name]
            P[f"{name}_samek"] = (kts(feats, len(co), CFG2["min_len"]), kts(feats, len(fi), CFG2["min_len"]))
        row = {}
        for name, (co, fi) in P.items():
            for layer, pred, d in (("coarse", co, "2"), ("fine", fi, "8")):
                ref, p = refs[v]["by_d"][d], h(pred)
                tp = L.match(p, ref)
                rng = random.Random(f"20261103|{v}|{d}|{len(p)}")
                rnd = float(np.mean([L.match(sorted(rng.uniform(1, n - 1) for _ in p), ref) for _ in range(200)]))
                row[f"{name}|{layer}"] = (tp, len(p), len(ref), rnd)
        for m in ("td2", "bu"):
            row[f"{m}|meta"] = dict(p0=len(R[m][v]["ctx0"]["problems"]), p1=len(R[m][v]["ctx"]["problems"]), calls=R[m][v]["luna_calls"],
                                     wall=R[m][v]["wall_s"], sec10=R[m][v]["sec_per_10min"], review=len(R[m][v]["review"]))
        rows[v] = row
    def agg(keys, vs):
        tp = sum(rows[v][keys][0] for v in vs); p = sum(rows[v][keys][1] for v in vs); r = sum(rows[v][keys][2] for v in vs)
        rd = sum(rows[v][keys][3] for v in vs)
        return dict(f1=round(2 * tp / (p + r), 4) if p + r else 0.0, rand_f1=round(2 * rd / (p + r), 4) if p + r else 0.0, k=p, nref=r)
    names = sorted({k.split("|")[0] for k in rows[vids[0]] if not k.endswith("meta")})
    table = {nm: {ly: agg(f"{nm}|{ly}", vids) for ly in ("coarse", "fine")} for nm in names}
    rng = np.random.default_rng(20261103)
    diffs = {}
    for a, b in (("td2", "td2_samek"), ("bu", "bu_samek"), ("bu", "td2"), ("bu", "bu_noloop"), ("td2", "kts_d2"), ("bu", "kts_d8")):
        for ly in ("coarse", "fine"):
            bs = []
            for _ in range(2000):
                s = [vids[i] for i in rng.integers(0, len(vids), len(vids))]
                bs.append(agg(f"{a}|{ly}", s)["f1"] - agg(f"{b}|{ly}", s)["f1"])
            diffs[f"{a} - {b} | {ly}"] = dict(v=round(table[a][ly]["f1"] - table[b][ly]["f1"], 4), ci=[round(x, 4) for x in np.percentile(bs, [2.5, 97.5])])
    meta = {m: dict(pass_before=sum(rows[v][f"{m}|meta"]["p0"] == 0 for v in vids), pass_after=sum(rows[v][f"{m}|meta"]["p1"] == 0 for v in vids),
                    problems_before=sum(rows[v][f"{m}|meta"]["p0"] for v in vids), problems_after=sum(rows[v][f"{m}|meta"]["p1"] for v in vids),
                    calls=sum(rows[v][f"{m}|meta"]["calls"] for v in vids), review=sum(rows[v][f"{m}|meta"]["review"] for v in vids),
                    sec_per_10min_mean=round(float(np.mean([rows[v][f"{m}|meta"]["sec10"] for v in vids])), 1),
                    sec_per_10min_max=round(float(np.max([rows[v][f"{m}|meta"]["sec10"] for v in vids])), 1)) for m in ("td2", "bu")}
    out = dict(run=RUN, clips=len(vids), table=table, diffs=diffs, meta=meta,
               per_clip={v: {k: (list(x) if isinstance(x, tuple) else x) for k, x in rows[v].items()} for v in vids})
    (HERE / "runs" / f"{RUN}_compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(dict(table=table, diffs=diffs, meta=meta), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        m = sys.argv[2]
        vids = sys.argv[3:] or L.CLIPS
        with ThreadPoolExecutor(int(os.environ.get("LOOP_WORKERS", "3"))) as pool:
            list(pool.map(lambda v: run_clip(m, v), vids))
    elif sys.argv[1] == "score":
        score()
