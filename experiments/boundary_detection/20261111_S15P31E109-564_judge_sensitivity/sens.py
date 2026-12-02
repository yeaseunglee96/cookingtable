"""마디 1-심-2: 교차 확인 심판이 틀린 이름을 가려내는지 잰다. 정의는 PREREG.md.

python sens.py plan            물을 이름을 뽑아 runs/items.json에 쓰고 수만 센다(모델 호출 없음)
python sens.py call opus|luna  심판 호출. 이미 답을 읽은 항목은 건너뛴다(이어서 돌릴 수 있음)
python sens.py score           results.md, results.json(모델 호출 없음)

호출·지시문·사진은 마디 1-심의 judge.py를 그대로 불러 쓴다. 키는 다루지 않는다(각 CLI의 로그인 사용).
"""
import hashlib, json, pathlib, random, sys

ME = pathlib.Path(__file__).resolve().parent
FJ = next(p for p in (ME.parent / "20261111_fixed_judges", ME.parent / "20261111_S15P31E109-564_fixed_judges") if p.exists())
sys.path.insert(0, str(FJ))
_argv = sys.argv; sys.argv = ["judge"]
import judge as J  # noqa: E402
sys.argv = _argv
from common import ALL, HIDDEN, segments, rep, toks, ek_events  # noqa: E402

SEED = 20261111
OUT = ME / "runs"; OUT.mkdir(exist_ok=True)
ITEMS = OUT / "items.json"
# 영상 목록에 없는 재료 이름의 후보. 어떤 모델의 출력에서도 가져오지 않고 미리 적었다.
POOL = ["apple", "banana", "bread", "broccoli", "cabbage", "carrot", "cheese", "chicken", "cucumber", "egg",
        "fish", "garlic", "lemon", "mushroom", "onion", "orange", "potato", "rice", "spinach", "tomato"]
KINDS = ("ga", "na", "da")
KOR = dict(ga="(가) 1-심에서 맞다고 답한 이름", na="(나) 같은 영상 목록의 다른 재료", da="(다) 그 영상 목록에 없는 재료")


def ct(name):
    return J.canon(toks(name))


def rng(*key):
    return random.Random(f"{SEED}:" + ":".join(map(str, key)))


def build():
    """구간마다 (가)(나)(다) 이름을 고른다. 입력이 같으면 항상 같은 결과가 나온다."""
    cls = json.loads((FJ / "runs" / "classify.json").read_text(encoding="utf-8"))
    yes = {}
    for l in (FJ / "runs" / "verify_opus.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l); _, c, i, nm = r["key"]
        if J.verdict(r["text"]) == "yes":
            yes.setdefault((c, i), set()).add(nm)
    items = []
    for c in ALL:
        ev = ek_events(c)
        video_nouns = J.canon(set().union(*[toks(e["noun"]) for e in ev])) if ev else set()
        ref = sorted({x for who in ("opus", "luna") for x in J.list_items(who, c, "ingredients") if cls.get(x) == "ingredient"})
        ref_tokens = set().union(*[ct(x) for x in ref]) if ref else set()
        for i, (a, b) in enumerate(segments(c)):
            nouns = J.canon(set().union(*[toks(e["noun"]) for e in ev if e["a"] < b and e["b"] > a] or [set()]))
            names = sorted(yes.get((c, i), ()))
            ingr = [n for n in names if cls.get(n) == "ingredient"]
            anch = [n for n in ingr if ct(n) & nouns]
            tier, pool = (("anchored", anch) if anch else ("ingredient", ingr) if ingr else ("non_ingredient", names) if names else ("no_yes", []))
            ga = rng(c, i, "ga").choice(pool) if pool else None
            na = None
            if tier in ("anchored", "ingredient"):
                cand = [x for x in ref if not (ct(x) & ct(ga)) and not (ct(x) & nouns)]
                na = rng(c, i, "na").choice(cand) if cand else None
            cand = [x for x in POOL if not (ct(x) & ref_tokens) and not (ct(x) & video_nouns) and not (ga and ct(x) & ct(ga))]
            da = rng(c, i, "da").choice(cand) if cand else None
            items.append(dict(clip=c, seg=i, t=rep(a, b), tier=tier, ga=ga, na=na, da=da))
    return items


def jobs(items, who):
    return [(who, r["clip"], r["seg"], k, r[k]) for r in items for k in KINDS if r[k]]


def do_call(who):
    items = json.loads(ITEMS.read_text(encoding="utf-8"))
    ask = dict(opus=J.opus, luna=J.luna)[who]
    t = {(r["clip"], r["seg"]): r["t"] for r in items}

    def b(j):
        _, c, i, _, nm = j
        return [J.frame(c, t[(c, i)])], J.P["verify"].format(name="nothing (the hands are not handling anything)" if nm == "none" else nm)

    for _ in range(2):  # 답을 읽지 못한 항목은 한 번 더 부른다
        J.run(OUT / f"ask_{who}.jsonl", jobs(items, who), b, ask)


def answers(who):
    p = OUT / f"ask_{who}.jsonl"
    if not p.exists():
        return {}, []
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]
    return {tuple(r["key"]): J.verdict(r["text"]) for r in rows}, rows


def stat(pairs):
    """pairs: (영상, 답). 맞다 비율과 영상 단위 부트스트랩 95% 구간."""
    n = len(pairs); y = sum(v == "yes" for _, v in pairs); no = sum(v == "no" for _, v in pairs); u = sum(v == "unsure" for _, v in pairs)
    by = {}
    for c, v in pairs:
        by.setdefault(c, []).append(v == "yes")
    clips = sorted(by); r = random.Random(SEED); ds = []
    for _ in range(2000):
        cs = [r.choice(clips) for _ in clips]
        ds.append(sum(sum(by[c]) for c in cs) / sum(len(by[c]) for c in cs))
    ds.sort()
    return dict(n=n, clips=len(clips), yes=y, no=no, unsure=u, missing=n - y - no - u, yes_rate=y / n if n else None, unsure_rate=u / n if n else None, lo=ds[50] if n else None, hi=ds[1949] if n else None, per_clip={c: [sum(by[c]), len(by[c])] for c in clips})


def score():
    items = json.loads(ITEMS.read_text(encoding="utf-8"))
    R = {}
    prior_luna = {}
    for l in (FJ / "runs" / "verify_luna.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l); prior_luna[(r["key"][1], r["key"][2], r["key"][3])] = J.verdict(r["text"])
    for who in ("opus", "luna"):
        A, rows = answers(who)
        if not A:
            continue
        res = dict(calls=len(rows), cost_usd=round(sum(r.get("cost_usd") or 0 for r in rows), 2) if any(r.get("cost_usd") for r in rows) else None, models=sorted({m for r in rows for m in (r.get("model") or [])}))
        for k in KINDS:
            res[k] = stat([(r["clip"], A.get((who, r["clip"], r["seg"], k, r[k]), "")) for r in items if r[k]])
            res[k + "_anchored"] = stat([(r["clip"], A.get((who, r["clip"], r["seg"], k, r[k]), "")) for r in items if r[k] and r["tier"] == "anchored"])
        if who == "opus":  # 1-심에서 모두 맞다였으므로 맞다가 아닌 답이 바뀐 답이다
            g = [A.get((who, r["clip"], r["seg"], "ga", r["ga"]), "") for r in items if r["ga"]]
            res["flip"] = dict(n=len(g), changed=sum(v != "yes" for v in g), rate=sum(v != "yes" for v in g) / len(g))
        else:
            g = [A.get((who, r["clip"], r["seg"], "ga", r["ga"]), "") for r in items if r["ga"] and prior_luna.get((r["clip"], r["seg"], r["ga"])) == "yes"]
            res["flip"] = dict(n=len(g), changed=sum(v != "yes" for v in g), rate=sum(v != "yes" for v in g) / len(g) if g else None)
        R[who] = res
    tiers = {t: sum(r["tier"] == t for r in items) for t in ("anchored", "ingredient", "non_ingredient", "no_yes")}
    na = R["opus"]["na"]["yes_rate"]
    reading = "이 심판은 같은 영상 안 재료 혼동을 가려내지 못한다" if na >= .30 else "(나)가 0.30 아래: 미리 정한 문구에 해당하지 않는다"
    L = ["# 심판 민감도 결과 (sens.py가 만든 파일)", "",
         "값은 그 이름을 물었을 때 확인 모델이 \"맞다\"고 답한 구간의 비율이다. (가)는 높을수록, (나)(다)는 낮을수록 심판이 잘 가려낸다는 뜻이다. 95% 구간은 영상 단위 부트스트랩 2,000회다.", "",
         f"표본 구간 275개의 (가) 종류: 공개 주석과 겹치는 재료 {tiers['anchored']}, 그 밖의 재료 {tiers['ingredient']}, 재료 아닌 이름 {tiers['non_ingredient']}, 맞다고 답한 이름 없음 {tiers['no_yes']}", ""]
    for who, res in R.items():
        L += [f"## 확인 모델 {who} (호출 {res['calls']}회, " + (f"정가 환산 {res['cost_usd']}달러)" if res["cost_usd"] is not None else "금액 표시 없음)"), "", "| 물은 이름 | 표본 | 분모(구간) | 영상 수 | 맞다 | 아니다 | 판단 불가 | 맞다 비율 | 95% 구간 | 판단 불가 비율 |", "|---|---|---|---|---|---|---|---|---|---|"]
        for k in KINDS:
            for suf, lab in (("", "전체"), ("_anchored", "(가)가 공개 주석과 겹치는 구간")):
                s = res[k + suf]
                if s["n"]:
                    L.append(f"| {KOR[k]} | {lab} | {s['n']} | {s['clips']} | {s['yes']} | {s['no']} | {s['unsure']} | {s['yes_rate']:.3f} | {s['lo']:.3f}~{s['hi']:.3f} | {s['unsure_rate']:.3f} |")
        f = res["flip"]
        L += ["", f"(가)를 다시 물었을 때 맞다가 아닌 답으로 바뀐 구간: {f['changed']}/{f['n']}" + (f" = {f['rate']:.3f}" if f["n"] else ""), ""]
    L += ["## 읽는 법 적용", "", f"Opus의 (나) 맞다 비율 {na:.3f}: {reading}", "", "## 영상별 맞다 수/분모 (Opus, `*` 아직 라벨링 안 한 영상, 점수만)", "", "| 물은 이름 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
    for k in KINDS:
        pc = R["opus"][k]["per_clip"]
        L.append(f"| {k} | " + " | ".join(f"{pc[c][0]}/{pc[c][1]}" if c in pc else "-" for c in ALL) + " |")
    # 결과를 본 뒤 더한 집계(호출 없음): 1-심에서 읽는 쪽이 실제로 낸 재료 이름에 Opus가 맞다고 한 비율을, 공개 주석과 겹치는지로 나눠 본다
    cls = json.loads((FJ / "runs" / "classify.json").read_text(encoding="utf-8")); seen = {"overlap": [], "no_overlap": []}
    evs = {c: ek_events(c) for c in ALL}
    for l in (FJ / "runs" / "verify_opus.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l); _, c, i, nm = r["key"]; a, b = segments(c)[i]
        nouns = J.canon(set().union(*[toks(e["noun"]) for e in evs[c] if e["a"] < b and e["b"] > a] or [set()]))
        if cls.get(nm) == "ingredient" and nouns:
            seen["overlap" if J.canon(toks(nm)) & nouns else "no_overlap"].append((c, J.verdict(r["text"])))
    real = {k: stat(v) for k, v in seen.items()}
    L += ["", "## 보조(결과를 본 뒤 더함): 읽는 쪽이 실제로 낸 재료 이름에 Opus가 맞다고 한 비율", "", "분모는 1-심에서 Opus가 확인한 (구간, 재료 이름) 가운데 그 구간에 공개 주석이 있는 것이다.", "", "| 이름과 공개 주석 | 분모 | 맞다 | 아니다 | 판단 불가 | 맞다 비율 | 95% 구간 |", "|---|---|---|---|---|---|---|"]
    for k, lab in (("overlap", "겹침"), ("no_overlap", "겹치지 않음")):
        x = real[k]; L.append(f"| {lab} | {x['n']} | {x['yes']} | {x['no']} | {x['unsure']} | {x['yes_rate']:.3f} | {x['lo']:.3f}~{x['hi']:.3f} |")
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (ME / "results.json").write_text(json.dumps(dict(models=R, tiers=tiers, reading=reading, posthoc_real_names=real), ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1]
    if cmd == "plan":
        it = build(); ITEMS.write_text(json.dumps(it, ensure_ascii=False, indent=0), encoding="utf-8")
        print("구간", len(it), {k: sum(1 for r in it if r[k]) for k in KINDS}, {t: sum(r["tier"] == t for r in it) for t in ("anchored", "ingredient", "non_ingredient", "no_yes")})
        print("가림 제외 영상별 (나) 수", {c.split("_s")[0]: sum(1 for r in it if r["clip"] == c and r["na"]) for c in ALL})
        print("items 해시", hashlib.sha256(ITEMS.read_bytes()).hexdigest()[:16])
        for r in [x for x in it if x["clip"] not in HIDDEN][::25]:
            print(r)
    elif cmd == "call":
        do_call(sys.argv[2])
    elif cmd == "score":
        score()
