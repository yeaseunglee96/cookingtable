"""마디 1-잠-2: 잠근 채널 채점(1-잠-1)의 판독과 Opus 답을 원인별로 나눈다. 규칙은 ERRORS.md '나누는 규칙' 절(집계 전에 커밋 ba6efcdc2b).

새 판독·새 채점·모델 호출 없음. 식은 score_locked.py에서 가져다 쓴다(toks, canon, measure, ref_items, classify_table).

WORK=<1-잠-1 작업 폴더 사본(저장소 밖)> python errors.py
  → errors.json(집계·클립 번호·채널 짧은 식별자만. 재료 이름 글자 없음)
  → 이름이 든 상세는 WORK/judge/errors_full.json (저장소에 넣지 않는다)
"""
import collections as CC, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score_locked as S  # noqa: E402  (WORK 환경 변수를 먼저 정해야 한다)

SEG = S.SEGS(); A = S.arms(SEG); SEL = S.sel(); CL = [c["clip"] for c in SEL]
IDX = {c: i + 1 for i, c in enumerate(CL)}   # results.md 클립별 표의 번호(#1~#35)와 같게
META = {c["clip"]: c for c in SEL}
CH = {c["clip"]: c["source_group"][-8:] for c in SEL}
V = {k: S.verdict(r["text"]) for k, r in S.cached(S.JUD / "verify_opus.jsonl").items()}
cls = S.classify_table()
ref_raw, _ = S.ref_items()
REF = {c: sorted({x for x in ref_raw[c] if cls.get(x) == "ingredient"}) for c in CL}   # 기준 목록 항목(같은 글자는 하나)
REFSET = S.ref_sets(cls)                                                                # 심판이 쓰는 단어 집합
W = lambda x: S.canon(S.toks(x))
over = lambda x, ys: any(W(x) & W(y) for y in ys)


def lists(k):
    out = {}
    for r in S.rows_of(S.LOC / f"out/read_{k}/list.jsonl"):
        t = r.get("text") or ""; ing, tools = [], []
        try:
            d = json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
            for key, dst in (("ingredients", ing), ("tools", tools)):
                for x in d.get(key) or []:
                    x = str(x).strip().lower()
                    if x and x not in dst:
                        dst.append(x)
        except Exception:
            pass
        out[r["clip"]] = dict(ing=ing, tools=tools, full=S.parse_list(t))
    return out


L = {k: lists(k) for k in ("ga", "base")}
R = {k: S.measure(A[k], SEG, CL, V, {}, cls, REFSET) for k in A}


def overlap(k, c, with_tools=False):
    two = L[k][c]["ing"] + (L[k][c]["tools"] if with_tools else [])
    ref = REF[c]
    tp_p = sum(over(x, ref) for x in L[k][c]["ing"])
    tp_r = sum(over(x, two) for x in ref)
    return dict(n2b=len(L[k][c]["ing"]), nref=len(ref), p_hit=tp_p, r_hit=tp_r, missing_ref=len(ref) - tp_r)


# ---------- ① ----------
CATS = ["1 도구나 none", "2 자기 목록 밖 이름", "3 목록에 정답 없음(엄격)", "4 기준 재료 일부 빠짐", "5 다 있었는데 다른 것", "6 그 밖"]


def cat_of(k, c, nm):
    if nm == "none" or cls.get(nm) != "ingredient":
        return CATS[0]
    if k == "now":
        return CATS[5]
    if nm not in L[k][c]["full"]:
        return CATS[1]
    ov = overlap(k, c)
    if ov["nref"] == 0:
        return CATS[5]
    if ov["r_hit"] == 0:
        return CATS[2]
    if ov["missing_ref"] > 0:
        return CATS[3]
    return CATS[4]


def q1(k):
    tab = {v: {cat: dict(n=0, picked_in_ref=0) for cat in CATS} for v in ("no", "unsure")}
    full = []
    for c in CL:
        for i, nm in enumerate(S.seg_names(A[k][c], SEG[c])):
            v = V.get((S.CHECKER, c, i, nm), "") if nm not in ("", "other") else ""
            if v not in ("no", "unsure"):
                continue
            cat = cat_of(k, c, nm); inref = bool(W(nm) & REFSET[c])
            tab[v][cat]["n"] += 1; tab[v][cat]["picked_in_ref"] += inref
            full.append(dict(clip=c, idx=IDX[c], seg=i, name=nm, verdict=v, cat=cat, in_ref=inref))
    by_clip = CC.Counter((f["idx"], f["cat"][0]) for f in full)
    return tab, full, {f"#{i}": {cat[0]: by_clip[(i, cat[0])] for cat in CATS if by_clip[(i, cat[0])]} for i in range(1, len(CL) + 1) if any(by_clip[(i, cat[0])] for cat in CATS)}


# ---------- ② ----------
def q2(k):
    tot = yes = nocheck = 0; per = CC.Counter(); per_yes = CC.Counter(); vcount = CC.Counter()
    for c in CL:
        n = A[k][c]
        for i, (a, b) in enumerate(SEG[c]):
            repn = n[S.rep(a, b)]
            for nm in set(n[a:b]) - S.EMPTY:
                if cls.get(nm) == "ingredient" and not (W(nm) & REFSET[c]):
                    tot += 1; per[IDX[c]] += 1
                    if nm != repn:
                        nocheck += 1; vcount["교차 확인 없음"] += 1; continue
                    v = V.get((S.CHECKER, c, i, nm), "") or "판정 없음"
                    vcount[v] += 1
                    if v == "yes":
                        yes += 1; per_yes[IDX[c]] += 1
    return dict(absent=tot, absent_yes=yes, absent_by_verdict=dict(vcount), absent_minus_yes=tot - yes, ref_per_clip=round((tot - yes) / len(CL), 2),
                per_clip_absent={f"#{i}": per[i] for i in sorted(per)}, per_clip_absent_yes={f"#{i}": per_yes[i] for i in sorted(per_yes)},
                check_equals_score_locked=tot == R[k]["total"]["absent"])


# ---------- ③ ----------
def q3():
    ch = CC.defaultdict(list)
    for c in CL:
        ch[CH[c]].append(c)
    rate = lambda k, cs: round(sum(R[k]["per"][c]["yes"] for c in cs) / sum(R[k]["per"][c]["segs"] for c in cs), 3)
    by_ch = {g: dict(clips=len(cs), segs=sum(len(SEG[c]) for c in cs), **{k: rate(k, cs) for k in R}) for g, cs in ch.items()}
    rows = []
    for c in CL:
        m = META[c]; p = R["ga"]["per"][c]; o = overlap("ga", c); ob = overlap("base", c)
        rows.append(dict(idx=IDX[c], ch=CH[c], src=m["source_key"][-6:], dur=round(m["duration_s"], 1), segs=len(SEG[c]), wh=f'{m["width"]}x{m["height"]}', crop=m.get("crop_xywh"),
                         ga=round(p["yes"] / p["segs"], 3), base=round(R["base"]["per"][c]["yes"] / p["segs"], 3), now=round(R["now"]["per"][c]["yes"] / p["segs"], 3),
                         ga_no=p["no"], ga_unsure=p["unsure"], ga_none=p["none"], ga_absent=p["absent"], ga_kinds=p["kinds"],
                         n2b=o["n2b"], nref=o["nref"], ga_prec=o["p_hit"], ga_rec=o["r_hit"], base_n2b=ob["n2b"], base_rec=ob["r_hit"]))
    low = sorted(rows, key=lambda r: (r["ga"], -r["segs"], r["idx"]))[:5]
    lowset = {r["idx"] for r in low}

    def avg(rs, f):
        return round(sum(r[f] for r in rs) / max(1, len(rs)), 2)
    feats = ["dur", "segs", "n2b", "nref", "ga_none", "ga_unsure", "ga_absent", "ga_kinds"]
    cmp_ = {g: {f: avg(rs, f) for f in feats} for g, rs in (("low5", low), ("rest30", [r for r in rows if r["idx"] not in lowset]))}
    for g, rs in (("low5", low), ("rest30", [r for r in rows if r["idx"] not in lowset])):
        cmp_[g]["rec_sum"] = f'{sum(r["ga_rec"] for r in rs)}/{sum(r["nref"] for r in rs)}'
        cmp_[g]["prec_sum"] = f'{sum(r["ga_prec"] for r in rs)}/{sum(r["n2b"] for r in rs)}'
        cmp_[g]["wh"] = dict(CC.Counter(r["wh"] for r in rs)); cmp_[g]["ch"] = dict(CC.Counter(r["ch"] for r in rs)); cmp_[g]["src"] = len({r["src"] for r in rs})
    return by_ch, rows, [r["idx"] for r in low], cmp_


# ---------- ④ ----------
def q4(k):
    per = {}; tp_p = n2b = tp_r = nref = tp_rt = 0; P = []; Rr = []; Rt = []
    for c in CL:
        o = overlap(k, c); ot = overlap(k, c, with_tools=True)
        per[f"#{IDX[c]}"] = [o["p_hit"], o["n2b"], o["r_hit"], o["nref"]]
        tp_p += o["p_hit"]; n2b += o["n2b"]; tp_r += o["r_hit"]; nref += o["nref"]; tp_rt += ot["r_hit"]
        if o["n2b"]:
            P.append(o["p_hit"] / o["n2b"])
        if o["nref"]:
            Rr.append(o["r_hit"] / o["nref"]); Rt.append(ot["r_hit"] / o["nref"])
    return dict(precision_pooled=f"{tp_p}/{n2b}={tp_p / max(1, n2b):.3f}", recall_pooled=f"{tp_r}/{nref}={tp_r / max(1, nref):.3f}",
                recall_with_tools_pooled=f"{tp_rt}/{nref}={tp_rt / max(1, nref):.3f}",
                precision_clip_mean=round(sum(P) / len(P), 3), recall_clip_mean=round(sum(Rr) / len(Rr), 3), recall_with_tools_clip_mean=round(sum(Rt) / len(Rt), 3),
                clips_empty_2b=sum(1 for c in CL if not L[k][c]["ing"]), clips_empty_ref=sum(1 for c in CL if not REF[c]),
                clips_recall_zero=sum(1 for c in CL if REF[c] and overlap(k, c)["r_hit"] == 0),
                clips_recall_full=sum(1 for c in CL if REF[c] and overlap(k, c)["missing_ref"] == 0),
                per_clip_prec_hit_n2b_rec_hit_nref=per)


def main():
    out = dict(rule_commit="ba6efcdc2b", arms=list(A), totals={k: {f: R[k]["total"][f] for f in ("segs", "yes", "no", "unsure", "blank", "absent", "none")} for k in R})
    full = {}
    out["q1"] = {}
    for k in A:
        tab, f, bc = q1(k); out["q1"][k] = dict(table=tab, by_clip=bc); full[k] = f
    out["q2"] = {k: q2(k) for k in A}
    by_ch, rows, low, cmp_ = q3()
    out["q3"] = dict(by_channel=by_ch, per_clip=rows, low5=low, low5_vs_rest=cmp_)
    out["q4"] = {k: q4(k) for k in ("ga", "base")}
    me = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(me, "errors.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    with open(S.JUD / "errors_full.json", "w", encoding="utf-8") as fh:
        json.dump(dict(rows=full, ref=REF, lists=L, absent_names={k: R[k]["absent_names"] for k in R}), fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "q3"}, ensure_ascii=False, indent=1)[:9000])
    print(json.dumps(dict(by_channel=by_ch, low5=low, cmp=cmp_), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
