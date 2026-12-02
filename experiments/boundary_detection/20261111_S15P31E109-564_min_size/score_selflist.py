"""마디 4-3 채점. 정의는 PREREG.md 5·6절.

마디 4-2의 score_selflist.py를 복사했다. 채점 식(measure·boot·gold·ref_sets 등)은 고치지 않았고, 바꾼 것은 방식 이름 다섯(s448~s896),
방식별 고르기 답 파일(pick_<크기>), 목록 파일(다섯 방식이 같은 read_min/list.jsonl), 이전 확인 답을 찾는 위치(4-2 답 추가),
비교 쌍(각 크기 − s896), 표 머리말, "쓸 수 있는 가장 작은 크기" 계산(PREREG 6절의 읽는 법 그대로)뿐이다.
WORK/out/read_min/{list,pick_<크기>}.jsonl 은 볼륨 s15p31e109-564-minsize/out/read_min/ 에서 받는다.
4-2의 확인 답·분류는 WORK/ref/svcinput_judge/(볼륨 s15p31e109-564-svcinput/judge/ 또는 그 마디 WORK/runs/)에 둔다.

--- 아래는 4-2 원문 ---
마디 4-2 채점. 정의는 PREREG.md 5절.

마디 1-다-3의 score_selflist.py를 복사했다. 채점 식은 고치지 않았고, 바꾼 것은 방식 이름 셋(base·web·phone), 방식별 고르기 답 파일
(pick_896·pick_480·pick_1280), 이전 확인 답을 찾는 위치(1-다-3 답 추가), 표 머리말·비교 쌍뿐이다.
WORK/out/read_<base|web|phone>/{list,pick_<폭>}.jsonl 은 볼륨 s15p31e109-564-svcinput/out/ 에서 받는다.
1-다-3의 확인 답·분류는 WORK/ref/selflist_judge/(볼륨 s15p31e109-564-selflist/judge/ 또는 그 마디 WORK/runs/)에 둔다.

--- 아래는 1-다-3 원문 ---
1-다-1의 score_lora.py와 같은 식(공개 주석 대조, 없는 재료 호출, Opus 교차 확인, 이웃 구간 비교)을 쓴다.
score_lora.py는 회사 PC에만 있던 폴더(drafts/)를 읽으므로, 같은 식을 이 파일에 옮기고 입력을 저장소·Runpod 볼륨에서 읽게 바꿨다.
옮긴 식이 같은 값을 내는지는 `check`가 1-심 (b)·(a)·(c)의 저장된 결과와 영상별로 대조한다.

python score_selflist.py check      옮긴 식 대조(모델 호출 없음)
python score_selflist.py plan       새로 부를 호출 수만 센다
python score_selflist.py classify   새 이름 분류(Opus, 글자만)
python score_selflist.py call       교차 확인과 이웃 구간 비교(Opus)
python score_selflist.py score      results.md, results.json
python score_selflist.py publish    가림 영상 3편 답을 뺀 사본을 runs/에 쓴다

WORK(저장소 밖 폴더, 환경 변수)에 둘 것: out/read_<base|ga|na>/{list,pick_896}.jsonl(볼륨 s15p31e109-564-selflist/out/),
frames/1280/<클립>/<초>.jpg(볼륨 s15p31e109-524-ingr/frames5.tar), ref/(볼륨에서 받은 앞 마디 판독 전체·목록·확인 답, README 6절).
EKF: EPIC-KITCHENS-100 공개 주석 EPIC_100_train.csv 경로.
"""
import base64, csv, json, os, pathlib, random, re, subprocess, sys, threading, time, collections as CC
from concurrent.futures import ThreadPoolExecutor

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
WORK = pathlib.Path(os.environ["WORK"])
EKF = pathlib.Path(os.environ["EKF"])
READ = BD / "20261111_S15P31E109-524_ingredient_readers"
FJ = BD / "20261111_S15P31E109-564_fixed_judges"
LORA = BD / "20261111_S15P31E109-564_ingredient_lora"
SELF = BD / "20261101_S15P31E109-371_ek100_stable_view/selection_stable_all.json"
OUT = WORK / "runs"; OUT.mkdir(parents=True, exist_ok=True)
P = {k: (FJ / "prompts" / f"{k}.txt").read_text(encoding="utf-8").strip() for k in ("system", "verify", "same", "classify")}

N = 180
JOBS = json.loads((READ / "pod/jobs.json").read_text(encoding="utf-8"))
ALL = ["P02_109_s120", "P02_112_s375", "P07_10_s1290", "P15_02_s105", "P22_05_s510", "P22_07_s495",
       "P27_103_s810", "P28_04_s15", "P30_05_s375", "P37_101_s705", "P37_102_s225"]
HIDDEN = {"P27_103_s810", "P28_04_s15", "P37_102_s225"}   # 사용자가 아직 라벨링하지 않은 영상: 답 글자는 저장소·보고서에 내지 않는다(점수만)
SEG = {c: [(j["a"], j["b"]) for j in sorted((j for j in JOBS["jobs"] if j["clip"] == c), key=lambda j: j["seg"])] for c in ALL}
SIZES = (448, 560, 672, 784, 896)
_HW = {448: 252, 560: 315, 672: 378, 784: 441, 896: 504}
ARMS = {f"s{n}": f"고르기 {n}x{_HW[n]} (휴대폰 사진을 긴 변 {n}으로 줄여 품질 75), 목록 448" for n in SIZES}
PICKW = {f"s{n}": n for n in SIZES}   # 방식별 고르기 답 파일 pick_<크기>.jsonl (모두 read_min/ 안)
RD = "read_min"
SELFL = BD / "20261111_S15P31E109-564_lora_self_list"
SVC = BD / "20261111_S15P31E109-564_service_input"
CHECKER = "opus"

# ---------- common.py·judge.py와 같은 정의 ----------
SYN = [{"courgette", "zucchini", "cucumber"}, {"peach", "plum", "nectarine", "apricot"}, {"potato", "yam"}, {"skin", "peel", "peeling", "rind", "husk", "shell"},
       {"trash", "bin", "compost", "can", "garbage", "waste"}, {"cooker", "stove", "hob", "burner", "cooktop"}, {"rag", "cloth", "towel"}, {"tap", "faucet", "sink"},
       {"container", "bowl", "tub", "box"}, {"pan", "skillet", "wok"}, {"mixer", "blender", "processor"}]
CANON = {w: min(g) for g in SYN for w in g}
EMPTY = {"", "none", "other"}


def segments(c):
    return SEG[c]


def rep(a, b):
    return (a + b - 1) // 2


def toks(s):
    out = set()
    for w in re.split(r"[:\s_\-/]+", (s or "").lower()):
        if w:
            out.add(w[:-1] if w.endswith("s") and len(w) > 3 else w)
    return out


def canon(ts):
    return {CANON.get(t[:-1] if t.endswith("oe") else t, t[:-1] if t.endswith("oe") else t) for t in ts}


def parse_obj(text):
    if not text:
        return ""
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        try:
            v = json.loads(m.group(0)).get("object")
            if isinstance(v, str):
                return v.strip().lower()
        except Exception:
            pass
    m = re.search(r'"object"\s*:\s*"([^"]*)"', text)
    return m.group(1).strip().lower() if m else ""


def parse_list(text):
    out = []
    try:
        d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
        for k in ("ingredients", "tools"):
            for x in d.get(k) or []:
                x = str(x).strip().lower()
                if x and x not in out:
                    out.append(x)
    except Exception:
        pass
    return out


def _sec(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


_EK = None


def ek_events(c):
    global _EK
    sel = json.loads(SELF.read_text(encoding="utf-8"))["clips"]
    if _EK is None:
        _EK = CC.defaultdict(list)
        for r in csv.DictReader(open(EKF, encoding="utf-8")):
            _EK[r["video_id"]].append(r)
    v = sel[c]["video_id"]; s = sel[c]["start_s"]; out = []
    for r in _EK[v]:
        a = _sec(r["start_timestamp"]) - s; b = _sec(r["stop_timestamp"]) - s
        if b > 0 and a < 180:
            out.append(dict(a=a, b=b, noun=r["noun"]))
    return out


def seg_names(names, c):
    return [names[rep(a, b)] for a, b in segments(c)]


def verdict(text):
    m = re.search(r'"verdict"\s*:\s*"(\w+)"', text or "")
    return m.group(1).lower() if m else ""


# ---------- 읽은 답 ----------
def rows_of(p):
    return [json.loads(l) for l in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def dense_from(rows):
    seg = {(r["clip"], r["seg"]): parse_obj(r["text"]) if r.get("text") else "" for r in rows}
    out = {}
    for c in ALL:
        names = []
        for i, (a, b) in enumerate(segments(c)):
            names += [seg.get((c, i), "")] * (b - a)
        out[c] = names
    return out


def arm_rows(k):
    return rows_of(WORK / "out" / RD / f"pick_{PICKW[k]}.jsonl")


def arm_lists(k):
    return {r["clip"]: parse_list(r["text"]) for r in rows_of(WORK / "out" / RD / "list.jsonl")}


def arms():
    return {k: dense_from(arm_rows(k)) for k in ARMS if (WORK / "out" / RD / f"pick_{PICKW[k]}.jsonl").exists()}


# 대조용 1-심 판독(볼륨 사본, 가림 영상 포함 전체)
OLD = {"b": WORK / "ref/qwen2b_sizes/pick_896.jsonl", "a": WORK / "ref/qwen2b_sizes/free_896.jsonl", "c": WORK / "ref/pickopus_1280.jsonl"}


# ---------- 기준 재료 목록(없는 재료 심판) ----------
def ref_items():
    """영상별 (Opus 목록 + Luna 목록)의 ingredients. 저장소 사본은 가림 영상 3편이 빠져 있어, 그 3편은 볼륨 items_opus.json(Opus 목록의 재료+도구)만 쓴다(PREREG 5절)."""
    def lst(who):
        d = {}
        for r in rows_of(READ / "runs" / who / "list.jsonl"):
            t = r["text"]; j = json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
            d[r["clip"]] = [str(x).strip().lower() for x in j.get("ingredients") or [] if str(x).strip()]
        return d
    op, lu = lst("opus"), lst("luna")
    vol = json.loads((WORK / "ref/items_opus.json").read_text(encoding="utf-8"))
    out, src = {}, {}
    for c in ALL:
        if c in op:
            out[c] = op[c] + lu.get(c, []); src[c] = "opus+luna(저장소)"
        else:
            out[c] = vol[c]; src[c] = "opus 재료+도구(볼륨 items_opus.json), luna 없음"
    return out, src


def classify_table():
    d = {}
    for p in (FJ / "runs/classify.json", LORA / "runs/classify.json", WORK / "ref/lora_judge/classify.json", SELFL / "runs/classify.json", WORK / "ref/selflist_judge/classify.json", SVC / "runs/classify.json", WORK / "ref/svcinput_judge/classify.json", OUT / "classify.json"):
        if p.exists():
            d.update(json.loads(p.read_text(encoding="utf-8")))
    return d


def ref_sets(cls):
    items, _ = ref_items()
    return {c: canon(set().union(*[toks(x) for x in items[c] if cls.get(x) == "ingredient"] or [set()])) for c in ALL}


# ---------- 확인 답 캐시 ----------
def cached(path):
    out = {}
    if pathlib.Path(path).exists():
        for l in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                if verdict(r.get("text")):
                    out[tuple(r["key"])] = r
    return out


def caches(kind):
    d = {}
    for p in (FJ / f"runs/{kind}_opus.jsonl", LORA / f"runs/{kind}_opus.jsonl", WORK / f"ref/lora_judge/{kind}_opus.jsonl", SELFL / f"runs/{kind}_opus.jsonl", WORK / f"ref/selflist_judge/{kind}_opus.jsonl", SVC / f"runs/{kind}_opus.jsonl", WORK / f"ref/svcinput_judge/{kind}_opus.jsonl", OUT / f"{kind}_opus.jsonl"):
        d.update(cached(p))
    return d


def jobs(A):
    v, s = {}, {}
    for names in A.values():
        for c in ALL:
            sn = seg_names(names[c], c)
            for i, nm in enumerate(sn):
                if nm not in ("", "other"):
                    v[(CHECKER, c, i, nm)] = 1
            for i in range(len(sn) - 1):
                if sn[i] not in EMPTY and sn[i + 1] not in EMPTY and sn[i] != sn[i + 1]:
                    s[(CHECKER, c, i)] = 1
    return list(v), list(s)


# ---------- Opus 호출(judge.py와 같은 방식) ----------
CWD = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "claude_judge_cwd"; CWD.mkdir(exist_ok=True)
LOCK = threading.Lock()


def opus(paths, prompt):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", P["system"], "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", capture_output=True, cwd=CWD, shell=True)
    res = None
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    with LOCK, (OUT / "opus_calls.log").open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(t=time.time(), ok=bool(res and not res.get("is_error")), cost_usd=(res or {}).get("total_cost_usd"))) + "\n")
    if not res or res.get("is_error"):
        return "", dict(rc=r.returncode, err=(json.dumps(res)[:300] if res else r.stderr[-300:]))
    return res.get("result") or "", dict(rc=0, err="", cost_usd=res.get("total_cost_usd"), model=list((res.get("modelUsage") or {}).keys()))


def run(path, todo, build, workers=4):
    t0 = time.time()

    def one(j):
        paths, prompt = build(j)
        t1 = time.time(); text, meta = opus(paths, prompt)
        row = dict(key=list(j), text=text, s=round(time.time() - t1, 2), **meta)
        with LOCK, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, todo))
    print(path.name, "호출", len(res), "읽지 못함", sum(1 for r in res if not verdict(r["text"])), "초", round(time.time() - t0), flush=True)


def frame(c, t):
    return WORK / "frames" / "1280" / c / f"{t:05d}.jpg"


def do_call(A):
    def bv(j):
        _, c, i, nm = j; a, b = segments(c)[i]
        shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
        return [frame(c, rep(a, b))], P["verify"].format(name=shown)

    def bs(j):
        _, c, i = j; sg = segments(c)
        return [frame(c, rep(*sg[i])), frame(c, rep(*sg[i + 1]))], P["same"].format()

    for _ in range(2):  # 판정을 읽지 못한 줄은 한 번 더 부른다
        v, s = jobs(A); cv, cs = caches("verify"), caches("same")
        run(OUT / "verify_opus.jsonl", [j for j in v if j not in cv], bv)
        run(OUT / "same_opus.jsonl", [j for j in s if j not in cs], bs)


def need_classify(A):
    cls = classify_table(); items, _ = ref_items()
    names = {n for names in A.values() for c in ALL for n in names[c]} | {x for c in ALL for x in items[c]}
    return sorted(n for n in names - EMPTY if n not in cls)


def do_classify(A):
    p = OUT / "classify.json"
    got = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    for _ in range(3):
        todo = [n for n in need_classify(A) if n not in got]
        if not todo:
            break
        for k in range(0, len(todo), 100):
            text, meta = opus([], P["classify"].format(names="\n".join(todo[k:k + 100])))
            try:
                d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
            except ValueError:
                continue
            got.update({str(a).strip().lower(): b for a, b in d.items() if b in ("ingredient", "other")})
        p.write_text(json.dumps(got, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print("분류 못 함", len(need_classify(A)))


# ---------- 채점 ----------
def gold():
    G = {}
    for c in ALL:
        ev = ek_events(c)
        G[c] = [[e["noun"] for e in ev if e["a"] < t + 1 and e["b"] > t] for t in range(N)]
    return G


def measure(names, G, V, S, cls, ref):
    per = {}; absent_names = CC.Counter()
    for c in ALL:
        n = names[c]; sg = segments(c); s = seg_names(n, c)
        ok = cnt = 0
        for t in range(N):
            if not G[c][t]:
                continue
            gt = set().union(*[toks(x) for x in G[c][t]])
            pt = toks(n[t]) if n[t] not in EMPTY else set()
            cnt += 1; ok += bool(pt & gt)
        changes = sum(1 for a, b in sg for t in range(a, b - 1) if n[t] != n[t + 1])
        diff = same = 0
        for i in range(len(s) - 1):
            if s[i] not in EMPTY and s[i + 1] not in EMPTY and s[i] != s[i + 1]:
                diff += 1; same += S.get((CHECKER, c, i)) == "same"
        absent = 0
        for a, b in sg:
            for nm in set(n[a:b]) - EMPTY:
                if cls.get(nm) == "ingredient" and not (canon(toks(nm)) & ref[c]):
                    absent += 1; absent_names[nm if c not in HIDDEN else "(가림)"] += 1
        v = [V.get((CHECKER, c, i, nm), "") if nm not in ("", "other") else "" for i, nm in enumerate(s)]
        per[c] = dict(changes=changes, diff=diff, same=same, absent=absent, yes=v.count("yes"), no=v.count("no"), unsure=v.count("unsure"), blank=v.count(""), segs=len(s), ok=ok, n=cnt,
                      none=sum(x == "none" for x in s), other=sum(x == "other" for x in s), empty=sum(x == "" for x in s), kinds=len(set(s) - EMPTY),
                      ingredient=sum(cls.get(x) == "ingredient" for x in s), unclassified=sum(1 for x in set(s) - EMPTY if x not in cls))
    t = {f: sum(per[c][f] for c in ALL) for f in per[ALL[0]]}
    t.update(yes_rate=t["yes"] / t["segs"], yes_of_decided=t["yes"] / max(1, t["yes"] + t["no"]), absent_per_clip=t["absent"] / len(ALL), acc=t["ok"] / t["n"])
    return dict(total=t, per=per, absent_names=dict(absent_names.most_common()))


def verdicts():
    V = {k: verdict(r["text"]) for k, r in caches("verify").items()}
    S = {k: verdict(r["text"]) for k, r in caches("same").items()}
    return V, S


def do_check():
    """옮긴 식이 1-심 results.json과 같은 값을 내는지 영상별로 대조한다. 공개 주석·없는 재료는 11편 전부,
    교차 확인은 저장소 캐시가 있는 보이는 영상 8편만(가림 3편의 1-심 확인 답은 회사 PC에만 있다)."""
    prior = json.loads((FJ / "results.json").read_text(encoding="utf-8"))["arms"]
    cls = classify_table(); ref = ref_sets(cls); G = gold(); V, S = verdicts()
    rep_ = {}
    for k, p in OLD.items():
        R = measure(dense_from(rows_of(p)), G, V, S, cls, ref)
        mism = []
        for c in ALL:
            fields = ("ok", "n", "absent", "changes") + (("yes", "no", "unsure", "blank") if c not in HIDDEN and k != "c" else ())
            for f in fields:
                if R["per"][c][f] != prior[k]["per"][c][f]:
                    mism.append((c if c not in HIDDEN else "(가림)" + c[-4:], f, R["per"][c][f], prior[k]["per"][c][f]))
        rep_[k] = dict(mismatch=mism, unclassified=R["total"]["unclassified"], total_ok=R["total"]["ok"], prior_ok=prior[k]["total"]["ok"], absent=R["total"]["absent"], prior_absent=prior[k]["total"]["absent"])
        print(k, "불일치", len(mism), mism[:10], "분류 안 된 이름", R["total"]["unclassified"], "공개", R["total"]["ok"], prior[k]["total"]["ok"], "없는 재료", R["total"]["absent"], prior[k]["total"]["absent"])
    _, src = ref_items()
    rep_["ref_source"] = {(c if c not in HIDDEN else "(가림)" + c[-4:]): s for c, s in src.items()}
    (OUT / "check.json").write_text(json.dumps(rep_, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep_


def boot(R, x, y, field, den, n=2000, seed=20261111):
    rng = random.Random(seed); ds = []
    for _ in range(n):
        cs = [rng.choice(ALL) for _ in ALL]
        f = lambda k: sum(R[k]["per"][c][field] for c in cs) / sum(R[k]["per"][c][den] for c in cs)
        ds.append(f(x) - f(y))
    ds.sort(); return ds[int(.025 * n)], ds[int(.975 * n)]


def do_score(A):
    chk = do_check()
    cls = classify_table(); ref = ref_sets(cls); G = gold(); V, S = verdicts()
    R = {k: measure(A[k], G, V, S, cls, ref) for k in A}
    prior_b = json.loads((FJ / "results.json").read_text(encoding="utf-8"))["arms"]["b"]["total"]
    raw = {}
    for k in A:
        rows = arm_rows(k); L_ = arm_lists(k)
        raw[k] = dict(rows=len(rows), empty_text=sum(not (r.get("text") or "").strip() for r in rows), unparsed=sum(not parse_obj(r.get("text") or "") for r in rows),
                      list_items_per_clip=round(sum(len(v) for v in L_.values()) / len(ALL), 2), list_empty=sum(1 for c in ALL if not L_.get(c)),
                      off_list=sum(1 for r in rows if parse_obj(r.get("text") or "") not in set(L_.get(r["clip"], [])) | EMPTY))
    C = {}
    for k in ARMS:
        if k not in R:
            continue
        t = R[k]["total"]
        C[k] = dict(public_ge_0684=t["acc"] >= .684, absent_lt_1=t["absent_per_clip"] < 1, cross_ge_0790=t["yes_rate"] >= .790,
                    passed=bool(t["acc"] >= .684 and t["absent_per_clip"] < 1 and t["yes_rate"] >= .790),
                    node1_changes_lt_27=t["changes"] < 27, node1_absent_lt_1=t["absent_per_clip"] < 1, node1_cross_ge_0889=t["yes_rate"] >= .889, node1_cross_ge_luna=t["yes_rate"] >= .800 - .01)
    pairs = [(f"s{n}", "s896") for n in SIZES if n != 896 and f"s{n}" in R and "s896" in R]
    prior_ga = json.loads((SELFL / "results.json").read_text(encoding="utf-8"))["arms"]["ga"]["total"]
    prior_phone = json.loads((SVC / "results.json").read_text(encoding="utf-8"))["arms"]["phone"]["total"]
    B = {f"{x}-{y}": dict(public=boot(R, x, y, "ok", "n"), cross=boot(R, x, y, "yes", "segs")) for x, y in pairs}
    # 읽는 법(PREREG 6절): 그 크기와 그보다 큰 모든 크기가 셋을 다 넘는 가장 작은 크기. 없으면 "줄이면 안 된다".
    smallest = None
    if all(f"s{n}" in C for n in SIZES):
        for n in SIZES:
            if all(C[f"s{m}"]["passed"] for m in SIZES if m >= n):
                smallest = n; break
    L = ["# 마디 4-3 결과 (score_selflist.py가 만든 파일)", "",
         "- 공개 주석 대조: EPIC-KITCHENS 사람 주석이 있는 1,746초 가운데 2B가 고른 이름이 주석 이름과 단어가 겹친 초의 비율. 높을수록 좋다. none·other·빈 답은 틀림.",
         "- 없는 재료 호출: 영상별 기준 재료 목록(Opus·Luna가 만든 목록의 합집합, 가림 영상 3편은 Opus 목록만)에 없는 재료를 부른 (구간, 이름) 수, 11편 합과 영상당 평균. 낮을수록 좋다.",
         "- 교차 확인: 275구간 가운데 Opus가 1280픽셀 사진과 이름을 보고 맞다고 답한 구간의 비율. 높을수록 좋다. 사람 정답이 아니라 다른 모델의 판단이다.",
         "- 이름 바뀜: 구간 안에서 이웃한 두 초의 이름이 다른 횟수. 구간마다 한 번만 읽으므로 정의상 0이다.",
         "- 보조: 이웃한 두 구간의 이름이 다른 곳 수 / 그 가운데 Opus가 같은 재료라고 답한 곳 수. 뒤의 수가 낮을수록 좋다.", "",
         "| 방식 | 공개 주석 대조 | 없는 재료(회, 영상당) | 교차 확인 | 맞다/아니다/판단 불가/이름 없음 | 맞다/(맞다+아니다) | 이름 바뀜 | 보조 | none 구간 | other 구간 | 재료 답 구간 | 이름 종류(영상 합) |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for nm, pb in (("참고: 1-심 (b) 학습 전 2B 896픽셀+2B 목록 (앞 실행)", prior_b), ("참고: 1-다-3 가지 (가) 896픽셀 (앞 실행, 채택 근거)", prior_ga), ("참고: 4-2 휴대폰 조건 고르기 1280x720 품질 15 (앞 실행)", prior_phone)):
        L.append(f"| {nm} | {pb['ok']}/{pb['n']} = {pb['acc']:.3f} | {pb['absent']} ({pb['absent_per_clip']:.2f}) | {pb['yes_rate']:.3f} | {pb['yes']}/{pb['no']}/{pb['unsure']}/{pb['blank']} | {pb['yes_of_decided']:.3f} | {pb['changes']} | {pb['diff']}/{pb['same']} | - | - | - | - |")
    for k in R:
        t = R[k]["total"]
        L.append(f"| {ARMS[k]} | {t['ok']}/{t['n']} = {t['acc']:.3f} | {t['absent']} ({t['absent_per_clip']:.2f}) | {t['yes_rate']:.3f} | {t['yes']}/{t['no']}/{t['unsure']}/{t['blank']} | {t['yes_of_decided']:.3f} | {t['changes']} | {t['diff']}/{t['same']} | {t['none']} | {t['other']} | {t['ingredient']} | {t['kinds']} |")
    L += ["", "판독 줄 수와 빈 답: " + "; ".join(f"{k} 줄 {v['rows']}, 빈 글 {v['empty_text']}, 해석 못 함 {v['unparsed']}, 목록 밖 답 {v['off_list']}, 영상당 목록 항목 {v['list_items_per_clip']}, 빈 목록 {v['list_empty']}" for k, v in raw.items()), "",
          "## 통과 기준별 충족 여부 (판정은 조율 세션이 한다)", "",
          "읽는 법에 따른 쓸 수 있는 가장 작은 크기(그 크기와 그보다 큰 모든 크기가 셋을 다 넘는 가장 작은 크기): "
          + (f"**긴 변 {smallest}픽셀**" if smallest else "**없음: 줄이면 안 된다(원래 크기로 넘겨야 한다)**"), "",
          "| 조건 | 공개 주석 ≥ 0.684 | 없는 재료 영상당 < 1 | 교차 확인 ≥ 0.790 | 셋 다 | (마디 1) 이름 바뀜 < 27 | (마디 1) 없는 재료 < 1 | (마디 1) 교차 확인 ≥ 0.889 | (마디 1) 교차 확인 ≥ Luna 0.800−0.01 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, c in C.items():
        L.append(f"| {k} | {c['public_ge_0684']} | {c['absent_lt_1']} | {c['cross_ge_0790']} | {c['passed']} | {c['node1_changes_lt_27']} | {c['node1_absent_lt_1']} | {c['node1_cross_ge_0889']} | {c['node1_cross_ge_luna']} |")
    L += ["", "## 차이 (앞 − 뒤, 영상 단위 부트스트랩 2,000회 95% 구간)", ""]
    for key, b in B.items():
        x, y = key.split("-"); tx, ty = R[x]["total"], R[y]["total"]
        L.append(f"- {x} − {y}: 공개 주석 {tx['acc'] - ty['acc']:+.3f} ({b['public'][0]:+.3f}~{b['public'][1]:+.3f}), 교차 확인 {tx['yes_rate'] - ty['yes_rate']:+.3f} ({b['cross'][0]:+.3f}~{b['cross'][1]:+.3f})")
    L += ["", "## 영상별 공개 주석 맞은 비율 (`*` 아직 라벨링 안 한 영상, 점수만)", "", "| 방식 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
    for k in R:
        L.append(f"| {k} | " + " | ".join(f"{R[k]['per'][c]['ok'] / R[k]['per'][c]['n']:.2f}" for c in ALL) + " |")
    L += ["", "## 영상별 없는 재료 호출 수", "", "| 방식 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
    for k in R:
        L.append(f"| {k} | " + " | ".join(str(R[k]['per'][c]['absent']) for c in ALL) + " |")
    L += ["", "## 없는 재료로 센 이름 (구간 수, 가림 = 아직 라벨링 안 한 영상)", ""]
    for k in R:
        L.append(f"- {k}: " + (", ".join(f"{a} {b}" for a, b in R[k]["absent_names"].items()) or "없음"))
    L += ["", "## 옮긴 채점 식 대조 (1-심 results.json과 영상별 비교)", ""]
    for k in OLD:
        L.append(f"- 1-심 ({k}): 불일치 {len(chk[k]['mismatch'])}건, 공개 주석 맞은 초 {chk[k]['total_ok']} (앞 실행 {chk[k]['prior_ok']}), 없는 재료 {chk[k]['absent']} (앞 실행 {chk[k]['prior_absent']})" + (f", 불일치 내용 {chk[k]['mismatch']}" if chk[k]["mismatch"] else ""))
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    pub = {k: dict(total=v["total"], per={(c if c not in HIDDEN else "(가림)" + c[-4:]): x for c, x in v["per"].items()}, absent_names=v["absent_names"]) for k, v in R.items()}
    (ME / "results.json").write_text(json.dumps(dict(arms=pub, criteria=C, smallest_usable=smallest, boot=B, raw=raw, check=chk, prior_1sim_b=prior_b, prior_1da3_ga=prior_ga, prior_42_phone=prior_phone), ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(L))


def do_publish(A):
    """가림 영상 3편의 줄을 뺀 사본만 저장소 runs/에 둔다."""
    dst = ME / "runs"; dst.mkdir(exist_ok=True)
    for f in [f"pick_{PICKW[k]}.jsonl" for k in A] + ["list.jsonl"]:
        rows = [r for r in rows_of(WORK / "out" / RD / f) if r["clip"] not in HIDDEN]
        (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for f in ("verify_opus.jsonl", "same_opus.jsonl"):
        rows = [r for r in cached(OUT / f).values() if r["key"][1] not in HIDDEN]
        (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    seen = {n for names in A.values() for c in ALL if c not in HIDDEN for n in names[c]}
    if (OUT / "classify.json").exists():
        new = json.loads((OUT / "classify.json").read_text(encoding="utf-8"))
        (dst / "classify.json").write_text(json.dumps({a: b for a, b in new.items() if a in seen}, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print("저장소 사본 작성", dst)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1]
    if cmd == "check":
        do_check(); sys.exit()
    A = arms()
    if cmd == "plan":
        v, s = jobs(A); cv, cs = caches("verify"), caches("same")
        print("방식", list(A), "교차 확인 전체", len(v), "새로", sum(j not in cv for j in v), "이웃 구간 전체", len(s), "새로", sum(j not in cs for j in s), "분류 필요", len(need_classify(A)))
    else:
        dict(classify=do_classify, call=do_call, score=do_score, publish=do_publish)[cmd](A)
