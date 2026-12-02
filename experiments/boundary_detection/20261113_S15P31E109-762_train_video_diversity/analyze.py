"""마디 6-1 집계(모델 호출 없음). PREREG.md 5~8절.
python analyze.py <결과 폴더 raw> <재실행 결과 폴더 raw2> <출력 analysis.json>
같은 폴더의 clips.json, teacher_empty.json, recheck_pick.json을 읽고 tags.jsonl을 쓴다.
"""
import collections, json, pathlib, sys

ME = pathlib.Path(__file__).resolve().parent
raw, raw2, outp = (pathlib.Path(x) for x in sys.argv[1:4])
clips = json.loads((ME / "clips.json").read_text(encoding="utf-8"))["clips"]
TE = json.loads((ME / "teacher_empty.json").read_text(encoding="utf-8"))
pick = json.loads((ME / "recheck_pick.json").read_text(encoding="utf-8"))["clips"]
ONE = ["cuisine", "viewpoint", "hands_visible", "occlusion", "overlay_text", "edit_cuts", "brightness", "setting"]
MANY = ["actions", "ingredients", "tools"]
AX = ONE[:2] + MANY + ONE[2:]


def load(d):
    out = {}
    for p in d.glob("*.json"):
        x = json.loads(p.read_text(encoding="utf-8"))
        if "tags" in x:
            out[x["clip"]] = x
    return out


T = load(raw); T2 = load(raw2) if raw2.exists() else {}
calls1 = sum(x["attempt"] for x in T.values()) + sum(len(json.loads(p.read_text(encoding="utf-8"))["tries"]) for p in raw.glob("*.fail.json"))
fails = sorted(p.name.split(".")[0] for p in raw.glob("*.fail.json"))
models = collections.Counter(m for x in list(T.values()) + list(T2.values()) for m in x["meta"]["model"])
cost = round(sum(x["meta"].get("cost_usd_list") or 0 for x in list(T.values()) + list(T2.values())), 2)

# tags.jsonl
with open(ME / "tags.jsonl", "w", encoding="utf-8") as f:
    for c in clips:
        x = T.get(c["clip"])
        f.write(json.dumps(dict(clip=c["clip"], clip_sha256=c["clip_sha256"], bundle=c["bundle"], channel=c["channel"], trainable=c["trainable"],
                                locked=c["locked"], used_in=c["used_in"], tags=x["tags"] if x else None,
                                status="꼬리표 있음" if x else (c.get("status") if c["status"] != "분류 대상" else "분류 실패"),
                                reported_model=x["meta"]["model"] if x else None, requested_model="claude-sonnet-5-5 effort medium" if x else None,
                                attempts=x["attempt"] if x else None), ensure_ascii=False) + "\n")

R = {"n_list": len(clips), "n_target": sum(c["status"] == "분류 대상" for c in clips), "n_tagged": len(T), "coverage": round(len(T) / len(clips), 4),
     "fails": fails, "calls_first": calls1, "calls_recheck": len(T2), "reported_models": dict(models), "cost_usd_list_total": cost}

# 재실행 일치
agree = {}
both = [k for k in pick if k in T and k in T2]
for a in AX:
    v = []
    for k in both:
        x, y = T[k]["tags"][a], T2[k]["tags"][a]
        if a in MANY:
            sx, sy = set(x), set(y); v.append(len(sx & sy) / len(sx | sy) if sx | sy else 1.0)
        else:
            v.append(1.0 if x == y else 0.0)
    agree[a] = round(sum(v) / len(v), 3) if v else None
agree["idle_frames(±1)"] = round(sum(abs(T[k]["tags"]["idle_frames"] - T2[k]["tags"]["idle_frames"]) <= 1 for k in both) / len(both), 3) if both else None
R["recheck"] = dict(n=len(both), agree=agree)

cl = {c["clip"]: c for c in clips}


def idle_b(n):
    return "0-2" if n <= 2 else ("3-5" if n <= 5 else "6-12")


def vals(k, a):
    t = T[k]["tags"]
    if a == "idle_frames":
        return [idle_b(t[a])]
    v = t[a]
    return v if isinstance(v, list) else [v]


def dist(keys, a):
    keys = [k for k in keys if k in T]; c = collections.Counter(x for k in keys for x in vals(k, a))
    return {k: [n, round(n / len(keys), 3)] for k, n in c.most_common()} if keys else {}


def chan_share(keys):
    c = collections.Counter(cl[k]["channel"] or cl[k]["channel_key"] for k in keys); n = len(keys)
    top = c.most_common(3)
    return dict(n=n, channels=len(c), top1=[top[0][0], round(top[0][1] / n, 3)] if top else None,
                top3_share=round(sum(v for _, v in top) / n, 3) if n else None, top3=[[a, b] for a, b in top])


def tvd(k1, k2, a):
    # 총변동거리 = 두 분포의 비율 차이 절댓값 합의 절반(0~1). 여럿짜리 축은 "값이 나온 횟수"를 합이 1이 되게 나눈 분포로 견준다
    # (클립마다 값이 여러 개라 클립 비율 그대로는 합이 1을 넘기 때문. 결과를 보기 전 PREREG 6-3의 식을 여럿짜리 축에 맞춘 것)
    def p(keys):
        c = collections.Counter(x for k in keys if k in T for x in vals(k, a)); n = sum(c.values())
        return {x: v / n for x, v in c.items()} if n else {}
    d1, d2 = p(k1), p(k2)
    return round(sum(abs(d1.get(x, 0) - d2.get(x, 0)) for x in set(d1) | set(d2)) / 2, 3)


AXI = AX + ["idle_frames"]
S = {"전체(꼬리표)": [c["clip"] for c in clips if c["clip"] in T],
     "학습 가능": [c["clip"] for c in clips if c["trainable"] and c["clip"] in T],
     "4-15": [c["clip"] for c in clips if "4-15" in c["used_in"]],
     "4-20절반": [c["clip"] for c in clips if "4-20절반" in c["used_in"]],
     "4-20전부": [c["clip"] for c in clips if "4-20전부" in c["used_in"]],
     "전부-절반": [c["clip"] for c in clips if "4-20전부" in c["used_in"] and "4-20절반" not in c["used_in"]]}
for b in sorted({c["bundle"] for c in clips}):
    S["묶음 " + b] = [c["clip"] for c in clips if c["bundle"] == b and c["clip"] in T]
R["dist"] = {s: {a: dist(k, a) for a in AXI} for s, k in S.items()}
R["channels"] = {s: chan_share(k) for s, k in S.items()}
R["tvd"] = {f"{p}|{q}": {a: tvd(S[p], S[q], a) for a in AXI} for p, q in
            (("전부-절반", "4-20절반"), ("4-20전부", "4-15"), ("4-20절반", "4-15"), ("학습 가능", "4-20전부"))}
R["tvd_channel_top1_diff"] = round(abs(R["channels"]["전부-절반"]["top1"][1] - R["channels"]["4-20절반"]["top1"][1]), 3)


# 선생 답 빈칸
def te(keys):
    rs = [TE[k] for k in keys if k in TE]
    rows = sum(r["rows"] for r in rs)
    nn = sum(r["rows"] - r["none_verb"] for r in rs)
    nv = sum(r["none_verb"] for r in rs); nv_empty = sum(r["empty"] - r["empty_not_none"] for r in rs)
    return dict(clips=len(rs), rows=rows, none_rows=nv,
                filled_when_idle=round((nv - nv_empty) / nv, 3) if nv else None, empty=round(sum(r["empty"] for r in rs) / rows, 3) if rows else None,
                none_verb=round(sum(r["none_verb"] for r in rs) / rows, 3) if rows else None,
                empty_when_acting=round(sum(r["empty_not_none"] for r in rs) / nn, 3) if nn else None)


R["teacher_by_set"] = {s: te(S[s]) for s in ("4-15", "4-20절반", "4-20전부", "전부-절반")}
tk = [k for k in TE if k in T]
R["teacher_by_bundle"] = {b: te([k for k in TE if cl[k]["bundle"] == b]) for b in sorted({cl[k]["bundle"] for k in TE})}
chs = collections.Counter(cl[k]["channel"] or cl[k]["channel_key"] for k in TE)
R["teacher_by_channel"] = {ch: te([k for k in TE if (cl[k]["channel"] or cl[k]["channel_key"]) == ch]) for ch, n in chs.most_common() if n >= 3}
R["teacher_by_tag"] = {a: {v: te([k for k in tk if v in vals(k, a)]) for v in dist(tk, a)} for a in AXI}

# (다) AI100 대 나머지, 손이 보이는 정도 x 쉬는 사진 칸으로 맞춤
strata = collections.defaultdict(lambda: {"ai": [], "ot": []})
for k in tk:
    s = (T[k]["tags"]["hands_visible"], idle_b(T[k]["tags"]["idle_frames"]))
    strata[s]["ai" if cl[k]["bundle"] == "AI100" else "ot"].append(k)
rows = []; num = den = num2 = 0
for s, g in sorted(strata.items()):
    a, o = te(g["ai"]), te(g["ot"])
    rows.append(dict(stratum=list(s), ai100=a, others=o))
    if a["rows"] and o["rows"]:
        num += (a["empty"] - o["empty"]) * a["rows"]; num2 += (a["empty_when_acting"] - o["empty_when_acting"]) * a["rows"]; den += a["rows"]
num3 = den3 = 0
for s_, g in strata.items():
    a, o = te(g["ai"]), te(g["ot"])
    if a.get("none_rows") and o.get("none_rows"):
        num3 += (a["filled_when_idle"] - o["filled_when_idle"]) * a["none_rows"]; den3 += a["none_rows"]
ai_all, ot_all = te([k for k in TE if cl[k]["bundle"] == "AI100"]), te([k for k in TE if cl[k]["bundle"] != "AI100"])
R["c_hyp"] = dict(raw_diff=round(ai_all["empty"] - ot_all["empty"], 3), raw_diff_acting=round(ai_all["empty_when_acting"] - ot_all["empty_when_acting"], 3),
                  matched_diff=round(num / den, 3) if den else None, matched_diff_acting=round(num2 / den, 3) if den else None,
                  raw_diff_filled_when_idle=round(ai_all["filled_when_idle"] - ot_all["filled_when_idle"], 3),
                  matched_diff_filled_when_idle=round(num3 / den3, 3) if den3 else None,
                  matched_rows_ai100=den, ai100_rows=ai_all["rows"], strata=rows)
outp.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: R[k] for k in ("n_list", "n_tagged", "coverage", "calls_first", "calls_recheck", "reported_models", "cost_usd_list_total", "recheck")}, ensure_ascii=False))
print("tvd", json.dumps(R["tvd"], ensure_ascii=False)); print("ch", json.dumps(R["channels"], ensure_ascii=False))
print("teacher", json.dumps(R["teacher_by_set"], ensure_ascii=False)); print("bundle", json.dumps(R["teacher_by_bundle"], ensure_ascii=False))
print("c_hyp", json.dumps({k: v for k, v in R["c_hyp"].items() if k != "strata"}, ensure_ascii=False))
