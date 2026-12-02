"""마디 1-다-1 채점. 정의는 PREREG.md 5절. `1-심`의 judge.py를 불러 같은 호출·같은 단어 일치를 쓴다.

python score_lora.py plan            새로 부를 호출 수만 센다(모델 호출 없음)
python score_lora.py classify        새 이름 분류(Opus, 글자만)
python score_lora.py call            교차 확인과 이웃 구간 비교(Opus)
python score_lora.py score           results.md, results.json(모델 호출 없음)
python score_lora.py publish         가림 영상 답을 뺀 사본을 runs/에 쓴다

전체 답은 저장소에 올리지 않는 폴더(WORK)에 둔다. 사용자가 아직 라벨링하지 않은 영상 3편의 모델 답을 저장소와 화면에 내지 않기 위해서다.
"""
import json, os, pathlib, random, sys

ME = pathlib.Path(__file__).resolve().parent
WS = pathlib.Path(os.environ["WS"]) if os.environ.get("WS") else next(p for p in ME.parents if (p / "shared-data").is_dir())
WORK = pathlib.Path(os.environ.get("WORK", WS / "drafts/20261111_ingredient_lora"))
JD = pathlib.Path(os.environ.get("JUDGE_DIR", WS / "drafts/20261111_fixed_judges"))  # 판독 전체 답이 있는 1-심 사본. 저장소 판과 코드가 같다(공백 차이만)
sys.path.insert(0, str(JD))
import judge as J  # noqa: E402

ALL, HIDDEN, N, EMPTY = J.ALL, J.HIDDEN, J.N, J.EMPTY
ARMS = {"base": "학습 전 2B 재측정 (896픽셀 자유 답)", "A": "가지 A: 합의 구간만 학습", "B": "가지 B: 구간 전부를 Opus 답으로 학습"}
OUT = WORK / "runs"; OUT.mkdir(parents=True, exist_ok=True)
CHECKER = "opus"
BASE_A = next(a for a in J.ARMS if a[0] == "a")   # 1-심의 (a): 비교 대상이자 채점 코드가 같은 값을 내는지 대조하는 기준


def read_rows(arm):
    p = WORK / "out" / f"read_{arm}" / "free_896.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def names_of(arm):
    seg = {(r["clip"], r["seg"]): J.parse_obj(r["text"]) if r.get("text") else "" for r in read_rows(arm)}
    out = {}
    for c in ALL:
        names = []
        for i, (a, b) in enumerate(J.segments(c)):
            names += [seg.get((c, i), "")] * (b - a)
        out[c] = names
    return out


def arms():
    return {k: names_of(k) for k in ARMS}


def cached(path):
    return {tuple(json.loads(l)["key"]): json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if J.verdict(json.loads(l).get("text"))} if path.exists() else {}


def jobs(A):
    v, s = {}, {}
    for names in A.values():
        for c in ALL:
            sn = J.seg_names(names[c], c)
            for i, nm in enumerate(sn):
                if nm not in ("", "other"):
                    v[(CHECKER, c, i, nm)] = 1
            for i in range(len(sn) - 1):
                if sn[i] not in EMPTY and sn[i + 1] not in EMPTY and sn[i] != sn[i + 1]:
                    s[(CHECKER, c, i)] = 1
    return list(v), list(s)


def old_cache():
    return cached(J.OUT / "verify_opus.jsonl"), cached(J.OUT / "same_opus.jsonl")


def do_call(A):
    ov, os_ = old_cache()
    v, s = jobs(A)

    def bv(j):
        _, c, i, nm = j; a, b = J.segments(c)[i]
        shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
        return [J.frame(c, J.rep(a, b))], J.P["verify"].format(name=shown)

    def bs(j):
        _, c, i = j; sg = J.segments(c)
        return [J.frame(c, J.rep(*sg[i])), J.frame(c, J.rep(*sg[i + 1]))], J.P["same"].format()

    for _ in range(2):  # 판정을 읽지 못한 줄은 한 번 더 부른다
        J.run(OUT / "verify_opus.jsonl", [j for j in v if j not in ov], bv, J.opus)
        J.run(OUT / "same_opus.jsonl", [j for j in s if j not in os_], bs, J.opus)


def all_names(A):
    return sorted({n for names in A.values() for c in ALL for n in names[c]} - EMPTY)


def classify_table():
    d = json.loads((J.OUT / "classify.json").read_text(encoding="utf-8"))
    p = OUT / "classify.json"
    if p.exists():
        d.update(json.loads(p.read_text(encoding="utf-8")))
    return d


def do_classify(A):
    p = OUT / "classify.json"
    got = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    old = json.loads((J.OUT / "classify.json").read_text(encoding="utf-8"))
    names = [n for n in all_names(A) if n not in old]
    for _ in range(3):
        todo = [n for n in names if n not in got]
        if not todo:
            break
        for k in range(0, len(todo), 100):
            text, meta = J.opus([], J.P["classify"].format(names="\n".join(todo[k:k + 100])))
            d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
            got.update({str(a).strip().lower(): b for a, b in d.items() if b in ("ingredient", "other")})
            print("분류", len(got), meta.get("cost_usd"), flush=True)
        p.write_text(json.dumps(got, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print("새 이름", len(names), "분류 못 함", sum(1 for n in names if n not in got))


# 공개 주석 대조: 앞 마디 score.py와 같은 식. 그 파일은 불러오면 채점을 시작해서 식을 옮겼고, 아래 reproduce()로 같은 값이 나오는지 대조한다.
def gold():
    G = {}
    for c in ALL:
        ev = J.ek_events(c)
        G[c] = [[e["noun"] for e in ev if e["a"] < t + 1 and e["b"] > t] for t in range(N)]
    return G


def public(names, G):
    per = {}
    for c in ALL:
        n = ok = 0
        for t in range(N):
            if not G[c][t]:
                continue
            gt = set().union(*[J.toks(x) for x in G[c][t]])
            pt = J.toks(names[c][t]) if names[c][t] not in EMPTY else set()
            n += 1; ok += bool(pt & gt)
        per[c] = (ok, n)
    return per


def reproduce(G, V, S, cls, ref):
    """1-심 (a)를 이 파일의 식으로 다시 재서 1-심 결과 파일 값과 같은지 본다."""
    prior = json.loads((JD / "results.json").read_text(encoding="utf-8"))["arms"]["a"]["total"]
    r = measure(BASE_A[2], G, V, S, cls, ref)["total"]
    for f in ("ok", "n", "yes", "no", "unsure", "blank", "absent", "changes", "diff", "same"):
        assert r[f] == prior[f], (f, r[f], prior[f])
    return prior


def measure(names, G, V, S, cls, ref):
    pub = public(names, G); per = {}; absent_names = J.CC.Counter()
    for c in ALL:
        n = names[c]; sg = J.segments(c); s = J.seg_names(n, c)
        changes = sum(1 for a, b in sg for t in range(a, b - 1) if n[t] != n[t + 1])
        diff = same = 0
        for i in range(len(s) - 1):
            if s[i] not in EMPTY and s[i + 1] not in EMPTY and s[i] != s[i + 1]:
                diff += 1; same += S.get((CHECKER, c, i)) == "same"
        absent = 0
        for a, b in sg:
            for nm in set(n[a:b]) - EMPTY:
                if cls.get(nm) == "ingredient" and not (J.canon(J.toks(nm)) & ref[c]):
                    absent += 1; absent_names[nm if c not in HIDDEN else "(가림)"] += 1
        v = [V.get((CHECKER, c, i, nm), "") if nm not in ("", "other") else "" for i, nm in enumerate(s)]
        per[c] = dict(changes=changes, diff=diff, same=same, absent=absent, yes=v.count("yes"), no=v.count("no"), unsure=v.count("unsure"), blank=v.count(""), segs=len(s), ok=pub[c][0], n=pub[c][1],
                      none=sum(x == "none" for x in s), other=sum(x == "other" for x in s), empty=sum(x == "" for x in s), kinds=len(set(s) - EMPTY), ingredient=sum(cls.get(x) == "ingredient" for x in s))
    t = {f: sum(per[c][f] for c in ALL) for f in per[ALL[0]]}
    t.update(yes_rate=t["yes"] / t["segs"], yes_of_decided=t["yes"] / max(1, t["yes"] + t["no"]), absent_per_clip=t["absent"] / len(ALL), acc=t["ok"] / t["n"])
    return dict(total=t, per=per, absent_names=dict(absent_names.most_common()))


def boot(R, x, y, field, den, n=2000, seed=20261111):
    rng = random.Random(seed); ds = []
    for _ in range(n):
        cs = [rng.choice(ALL) for _ in ALL]
        f = lambda k: sum(R[k]["per"][c][field] for c in cs) / sum(R[k]["per"][c][den] for c in cs)
        ds.append(f(x) - f(y))
    ds.sort(); return ds[int(.025 * n)], ds[int(.975 * n)]


def do_score(A):
    cls = classify_table(); G = gold()
    ov, os_ = old_cache()
    V = {k: J.verdict(r["text"]) for k, r in ov.items()}; S = {k: J.verdict(r["text"]) for k, r in os_.items()}
    V.update({k: J.verdict(r["text"]) for k, r in cached(OUT / "verify_opus.jsonl").items()})
    S.update({k: J.verdict(r["text"]) for k, r in cached(OUT / "same_opus.jsonl").items()})
    ref = {}
    for c in ALL:
        items = [x for who in ("opus", "luna") for x in J.list_items(who, c, "ingredients") if cls.get(x) == "ingredient"]
        ref[c] = J.canon(set().union(*[J.toks(x) for x in items])) if items else set()
    prior = reproduce(G, V, S, cls, ref)
    R = {k: measure(A[k], G, V, S, cls, ref) for k in ARMS}
    R["a"] = measure(BASE_A[2], G, V, S, cls, ref)
    label = dict(ARMS, a="참고: 1-심 (a) 2B 896픽셀 자유 답 (앞 실행, 판정 비교 대상)")
    raw = {}
    for k in ARMS:
        rows = read_rows(k)
        raw[k] = dict(rows=len(rows), empty_text=sum(not (r.get("text") or "").strip() for r in rows), unparsed=sum(not J.parse_obj(r.get("text") or "") for r in rows))
    C = {}
    for k in ("A", "B"):
        t = R[k]["total"]
        C[k] = dict(public_ge_0668=t["acc"] >= .668, absent_lt_1=t["absent_per_clip"] < 1, cross_ge_0801=t["yes_rate"] >= .811 - .01,
                    node1_changes_lt_27=t["changes"] < 27, node1_cross_ge_0889=t["yes_rate"] >= .889, node1_cross_ge_luna=t["yes_rate"] >= .800 - .01)
    B = {f"{x}-{y}": dict(public=boot(R, x, y, "ok", "n"), cross=boot(R, x, y, "yes", "segs")) for x, y in (("A", "base"), ("B", "base"), ("B", "A"), ("A", "a"), ("B", "a"))}
    L = ["# 마디 1-다-1 결과 (score_lora.py가 만든 파일)", "",
         "- 공개 주석 대조: EPIC-KITCHENS 사람 주석이 있는 1,746초 가운데 이름이 맞은 초의 비율. 높을수록 좋다. none·other·빈 답은 틀림.",
         "- 없는 재료 호출: 영상별 재료 목록(Opus·Luna 합집합)에 없는 재료를 부른 (구간, 이름) 수, 11편 합과 영상당 평균. 낮을수록 좋다.",
         "- 교차 확인: 275구간 가운데 Opus가 사진과 이름을 보고 맞다고 답한 구간의 비율. 높을수록 좋다. 정답을 사람이 만든 것이 아니라 다른 모델의 판단이다.",
         "- 이름 바뀜: 구간 안에서 이웃한 두 초의 이름이 다른 횟수. 구간마다 한 번만 읽으므로 정의상 0이다.",
         "- 보조: 이웃한 두 구간의 이름이 다른 곳 수 / 그 가운데 Opus가 같은 재료라고 답한 곳 수. 뒤의 수가 낮을수록 좋다.", "",
         "| 방식 | 공개 주석 대조 | 없는 재료(회, 영상당) | 교차 확인 | 맞다/아니다/판단 불가/이름 없음 | 맞다/(맞다+아니다) | 이름 바뀜 | 보조 | none 구간 | other 구간 | 빈 답 구간 | 재료 답 구간 | 이름 종류(영상 합) |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k in ("a", "base", "A", "B"):
        t = R[k]["total"]
        L.append(f"| {label[k]} | {t['ok']}/{t['n']} = {t['acc']:.3f} | {t['absent']} ({t['absent_per_clip']:.2f}) | {t['yes_rate']:.3f} | {t['yes']}/{t['no']}/{t['unsure']}/{t['blank']} | {t['yes_of_decided']:.3f} | {t['changes']} | {t['diff']}/{t['same']} | {t['none']} | {t['other']} | {t['empty']} | {t['ingredient']} | {t['kinds']} |")
    L += ["", "판독 줄 수와 빈 답: " + ", ".join(f"{k} 줄 {v['rows']}, 빈 글 {v['empty_text']}, 해석 못 함 {v['unparsed']}" for k, v in raw.items()), "",
          "## 기준별 충족 여부 (판정은 조율 세션이 한다)", "", "| 가지 | 공개 주석 ≥ 0.668 | 없는 재료 영상당 < 1 | 교차 확인 ≥ 0.801 | (마디 1) 이름 바뀜 < 27 | (마디 1) 교차 확인 ≥ 0.889 | (마디 1) 교차 확인 ≥ Luna−0.01 |", "|---|---|---|---|---|---|---|"]
    for k, c in C.items():
        L.append(f"| {k} | {c['public_ge_0668']} | {c['absent_lt_1']} | {c['cross_ge_0801']} | {c['node1_changes_lt_27']} | {c['node1_cross_ge_0889']} | {c['node1_cross_ge_luna']} |")
    L += ["", "## 차이 (앞 − 뒤, 영상 단위 부트스트랩 2,000회 95% 구간)", ""]
    for key, b in B.items():
        x, y = key.split("-"); tx, ty = R[x]["total"], R[y]["total"]
        L.append(f"- {x} − {y}: 공개 주석 {tx['acc'] - ty['acc']:+.3f} ({b['public'][0]:+.3f}~{b['public'][1]:+.3f}), 교차 확인 {tx['yes_rate'] - ty['yes_rate']:+.3f} ({b['cross'][0]:+.3f}~{b['cross'][1]:+.3f})")
    L += ["", "## 영상별 공개 주석 맞은 비율 (`*` 아직 라벨링 안 한 영상, 점수만)", "", "| 방식 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
    for k in ("base", "A", "B"):
        L.append(f"| {k} | " + " | ".join(f"{R[k]['per'][c]['ok'] / R[k]['per'][c]['n']:.2f}" for c in ALL) + " |")
    L += ["", "## 없는 재료로 센 이름 (구간 수, 가림 = 아직 라벨링 안 한 영상)", ""]
    for k in ("base", "A", "B"):
        L.append(f"- {k}: " + (", ".join(f"{a} {b}" for a, b in R[k]["absent_names"].items()) or "없음"))
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (ME / "results.json").write_text(json.dumps(dict(arms=R, criteria=C, boot=B, raw=raw, reproduced_1sim_a=dict(ok=prior["ok"], n=prior["n"], yes=prior["yes"], absent=prior["absent"])), ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(L))


def do_publish(A):
    """가림 영상 3편의 줄을 뺀 사본만 저장소 runs/에 둔다."""
    dst = ME / "runs"; dst.mkdir(exist_ok=True)
    for k in ARMS:
        rows = [r for r in read_rows(k) if r["clip"] not in HIDDEN]
        (dst / f"read_{k}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for f in ("verify_opus.jsonl", "same_opus.jsonl"):
        rows = [r for r in cached(OUT / f).values() if r["key"][1] not in HIDDEN]
        (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    seen = {n for names in A.values() for c in ALL if c not in HIDDEN for n in names[c]}
    new = json.loads((OUT / "classify.json").read_text(encoding="utf-8"))
    (dst / "classify.json").write_text(json.dumps({a: b for a, b in new.items() if a in seen}, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print("저장소 사본 작성", dst)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1]
    A = arms()
    if cmd == "plan":
        ov, os_ = old_cache(); v, s = jobs(A)
        print("교차 확인 전체", len(v), "새로", sum(j not in ov for j in v), "이웃 구간 전체", len(s), "새로", sum(j not in os_ for j in s), "이름", len(all_names(A)))
    else:
        dict(classify=do_classify, call=do_call, score=do_score, publish=do_publish)[cmd](A)
