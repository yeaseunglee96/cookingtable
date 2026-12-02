"""마디 1-잠-1 채점. 정의는 PREREG.md 3·4절(이 파일은 그 문서를 고치지 않고 따른다).

식은 1-다-3의 `20261111_S15P31E109-564_lora_self_list/score_selflist.py`에서 공개 주석 부분만 빼고 옮겼다
(toks 57~62행, canon 65~66행, SYN 41~45행, verdict 124~127행, measure 322~349행, boot 380~386행, Opus 호출 232~250행).
옮긴 식이 같은 값을 내는지는 `check`가 1-다-3 판독 전체(가림 영상 포함)로 영상별 대조한다(PREREG 6-2절 단계 0).

python score_locked.py check       1-다-3 재현 대조(모델 호출 없음). ga 없는 재료 4회·맞다 229, base 6회·220
python score_locked.py status      잠근 클립 작업이 몇 개 남았는지 개수만 센다(답은 열지 않는다)
python score_locked.py lists       기준 재료 목록: codex 로그인 확인 → Opus 목록 35 + (로그인 시) Luna 목록 35 → 정의 (가)/(나) 결정
python score_locked.py classify    새 이름을 Opus가 글자만 보고 재료/그 밖으로 분류
python score_locked.py call        교차 확인 ga·base → now → 이웃 구간 확인(Opus). 05:30(DEADLINE) 뒤에는 새 호출을 하지 않는다
python score_locked.py score       results.md, results.json (한 번만 돌린다)
python score_locked.py sync        WORK/judge/를 볼륨 s15p31e109-564-locked/judge/에 올린다

WORK(저장소 밖): ref/(단계 0 입력, 볼륨에서 받음), locked/(segments.json·jobs.json·cut_check.json, out/read_{base,ga,now}/, frames/{448,1280}/), judge/(Opus·Luna 답)
"""
import base64, collections as CC, datetime as DT, json, os, pathlib, random, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
WORK = pathlib.Path(os.environ.get("WORK", ME / "work"))
READ = BD / "20261111_S15P31E109-524_ingredient_readers"
FJ = BD / "20261111_S15P31E109-564_fixed_judges"
LORA = BD / "20261111_S15P31E109-564_ingredient_lora"
SELFL = BD / "20261111_S15P31E109-564_lora_self_list"
TEACH = BD / "20261111_S15P31E109-564_ingredient_teacher"
P = {k: (FJ / "prompts" / f"{k}.txt").read_text(encoding="utf-8").strip() for k in ("system", "verify", "same", "classify")}
LOC = WORK / "locked"
JUD = WORK / "judge"; JUD.mkdir(parents=True, exist_ok=True)
CHECKER = "opus"
DEADLINE = DT.datetime.fromisoformat(os.environ.get("DEADLINE", "2026-11-12T05:30:00"))   # 한국 시간(이 PC 시계). Opus 구독 호출 마감

# ---------- score_selflist.py와 같은 정의 ----------
SYN = [{"courgette", "zucchini", "cucumber"}, {"peach", "plum", "nectarine", "apricot"}, {"potato", "yam"}, {"skin", "peel", "peeling", "rind", "husk", "shell"},
       {"trash", "bin", "compost", "can", "garbage", "waste"}, {"cooker", "stove", "hob", "burner", "cooktop"}, {"rag", "cloth", "towel"}, {"tap", "faucet", "sink"},
       {"container", "bowl", "tub", "box"}, {"pan", "skillet", "wok"}, {"mixer", "blender", "processor"}]
CANON = {w: min(g) for g in SYN for w in g}
EMPTY = {"", "none", "other"}
_src = (SELFL / "score_selflist.py").read_text(encoding="utf-8")
assert eval(re.search(r"^SYN = (\[.*?\])\nCANON", _src, re.S | re.M).group(1)) == SYN, "score_selflist.py의 묶음과 다르다"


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


def list_json(text):
    """기준 목록 응답이 '해석 가능한 JSON'인가(PREREG 3절): 첫 { 부터 JSON 객체로 읽히고 ingredients가 목록이면 그 목록, 아니면 None."""
    try:
        d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
    except Exception:
        return None
    if not isinstance(d, dict) or not isinstance(d.get("ingredients"), list):
        return None
    return [str(x).strip().lower() for x in d["ingredients"] if str(x).strip()]


def verdict(text):
    m = re.search(r'"verdict"\s*:\s*"(\w+)"', text or "")
    return m.group(1).lower() if m else ""


def rows_of(p):
    p = pathlib.Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def cached(path):
    out = {}
    for r in rows_of(path):
        if verdict(r.get("text")):
            out[tuple(r["key"])] = r
    return out


# ---------- 채점 식(score_selflist.py measure에서 공개 주석만 뺌) ----------
def seg_names(names, sg):
    return [names[rep(a, b)] for a, b in sg]


def measure(names, SEG, clips, V, S, cls, ref, hidden=()):
    per = {}; absent_names = CC.Counter()
    for c in clips:
        n = names[c]; sg = SEG[c]; s = seg_names(n, sg)
        changes = sum(1 for a, b in sg for t in range(a, b - 1) if n[t] != n[t + 1])
        diff = same = 0
        for i in range(len(s) - 1):
            if s[i] not in EMPTY and s[i + 1] not in EMPTY and s[i] != s[i + 1]:
                diff += 1; same += S.get((CHECKER, c, i)) == "same"
        absent = 0
        for a, b in sg:
            for nm in set(n[a:b]) - EMPTY:
                if cls.get(nm) == "ingredient" and not (canon(toks(nm)) & ref[c]):
                    absent += 1; absent_names[nm if c not in hidden else "(가림)"] += 1
        v = [V.get((CHECKER, c, i, nm), "") if nm not in ("", "other") else "" for i, nm in enumerate(s)]
        per[c] = dict(changes=changes, diff=diff, same=same, absent=absent, yes=v.count("yes"), no=v.count("no"), unsure=v.count("unsure"), blank=v.count(""), segs=len(s),
                      none=sum(x == "none" for x in s), other=sum(x == "other" for x in s), empty=sum(x == "" for x in s), kinds=len(set(s) - EMPTY),
                      ingredient=sum(cls.get(x) == "ingredient" for x in s), unclassified=sum(1 for x in set(s) - EMPTY if x not in cls))
    t = {f: sum(per[c][f] for c in clips) for f in per[clips[0]]}
    t.update(yes_rate=t["yes"] / t["segs"], yes_of_decided=t["yes"] / max(1, t["yes"] + t["no"]), absent_per_clip=t["absent"] / len(clips),
             absent_per_25seg=t["absent"] / t["segs"] * 25)
    return dict(total=t, per=per, absent_names=dict(absent_names.most_common()))


def sparse_names(rows, SEG, clips):
    """구간마다 한 번 읽은 답 → 초별 이름(구간 안은 같은 이름). score_selflist.py dense_from과 같다."""
    seg = {(r["clip"], r["seg"]): parse_obj(r["text"]) if r.get("text") else "" for r in rows}
    out = {}
    for c in clips:
        names = []
        for i, (a, b) in enumerate(SEG[c]):
            names += [seg.get((c, i), "")] * (b - a)
        out[c] = names
    return out


def classify_tables():
    d = {}
    for p in (FJ / "runs/classify.json", LORA / "runs/classify.json", WORK / "ref/lora_judge/classify.json", WORK / "ref/selflist_judge/classify.json"):
        if p.exists():
            d.update(json.loads(p.read_text(encoding="utf-8")))
    return d


# ---------- 단계 0: 1-다-3 재현 ----------
ALL11 = ["P02_109_s120", "P02_112_s375", "P07_10_s1290", "P15_02_s105", "P22_05_s510", "P22_07_s495",
         "P27_103_s810", "P28_04_s15", "P30_05_s375", "P37_101_s705", "P37_102_s225"]
HIDDEN11 = {"P27_103_s810", "P28_04_s15", "P37_102_s225"}


def do_check():
    J = json.loads((READ / "pod/jobs.json").read_text(encoding="utf-8"))
    SEG = {c: [(j["a"], j["b"]) for j in sorted((j for j in J["jobs"] if j["clip"] == c), key=lambda j: j["seg"])] for c in ALL11}

    def lst(who):
        d = {}
        for r in rows_of(READ / "runs" / who / "list.jsonl"):
            t = r["text"]; j = json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
            d[r["clip"]] = [str(x).strip().lower() for x in j.get("ingredients") or [] if str(x).strip()]
        return d
    op, lu = lst("opus"), lst("luna"); vol = json.loads((WORK / "ref/items_opus.json").read_text(encoding="utf-8"))
    items = {c: (op[c] + lu.get(c, [])) if c in op else vol[c] for c in ALL11}
    cls = classify_tables()
    ref = {c: canon(set().union(*[toks(x) for x in items[c] if cls.get(x) == "ingredient"] or [set()])) for c in ALL11}
    V, S = {}, {}
    for kind, D in (("verify", V), ("same", S)):
        for p in (FJ / f"runs/{kind}_opus.jsonl", LORA / f"runs/{kind}_opus.jsonl", WORK / f"ref/lora_judge/{kind}_opus.jsonl", WORK / f"ref/selflist_judge/{kind}_opus.jsonl"):
            D.update({k: verdict(r["text"]) for k, r in cached(p).items()})
    prior = json.loads((SELFL / "results.json").read_text(encoding="utf-8"))["arms"]
    rep_ = {}
    for k in ("ga", "base"):
        R = measure(sparse_names(rows_of(WORK / f"ref/selflist/read_{k}/pick_896.jsonl"), SEG, ALL11), SEG, ALL11, V, S, cls, ref, HIDDEN11)
        mism = []
        for c in ALL11:
            pk = c if c not in HIDDEN11 else "(가림)" + c[-4:]
            for f in ("absent", "yes", "no", "unsure", "blank", "segs", "diff", "same", "changes"):
                if R["per"][c][f] != prior[k]["per"][pk][f]:
                    mism.append((pk, f, R["per"][c][f], prior[k]["per"][pk][f]))
        rep_[k] = dict(absent=R["total"]["absent"], yes=R["total"]["yes"], prior_absent=prior[k]["total"]["absent"], prior_yes=prior[k]["total"]["yes"], mismatch=mism,
                       unclassified=R["total"]["unclassified"])
        print(k, "없는 재료", R["total"]["absent"], "(앞", prior[k]["total"]["absent"], ") 맞다", R["total"]["yes"], "(앞", prior[k]["total"]["yes"], ") 영상별 불일치", len(mism), mism[:6])
    rep_["passed"] = all(not rep_[k]["mismatch"] for k in ("ga", "base"))
    (ME / "check_step0.json").write_text(json.dumps(rep_, ensure_ascii=False, indent=1), encoding="utf-8")
    print("단계 0 통과" if rep_["passed"] else "단계 0 불일치")
    return rep_


# ---------- 잠근 클립 입력 ----------
def sel():
    return json.loads((ME / "selection.json").read_text(encoding="utf-8"))["clips"]


def CLIPS():
    return [c["clip"] for c in sel()]


def SEGS():
    return {c: [tuple(x) for x in v] for c, v in json.loads((LOC / "segments.json").read_text(encoding="utf-8")).items()}


def now_names(SEG):
    """read_ek.py 출력(창마다 rows) → 초별 이름. eval_2b.py convert(실패한 창은 버림)와 fixed_judges/judge.py dense(마지막으로 읽은 초의 이름이 이어짐)와 같다."""
    by = CC.defaultdict(list)
    for r in rows_of(LOC / "out/read_now/now.jsonl"):
        if not r["ok"]:
            continue
        for row in r["rows"]:
            by[r["clip"]].append(dict(t=int(row["t"]), object=(row.get("object") or "").strip().lower()))
    out = {}
    for c in SEG:
        rows = sorted(by.get(c, []), key=lambda x: x["t"]); n = SEG[c][-1][1]; names = []; j = 0
        for t in range(n):
            while j + 1 < len(rows) and rows[j + 1]["t"] <= t:
                j += 1
            names.append(rows[j]["object"] if rows else "")
        out[c] = names
    return out


ARMS = {"ga": "채택한 방식: 가지 A 어댑터 2B + 자기 목록, 고르기 사진 1280", "base": "대조군: 학습 전 2B + 자기 목록, 같은 사진", "now": "지금: 2B 서빙 후보 t4ep4 FP8, 448 8장 묶음 3초마다"}


def arms(SEG):
    A = {}
    for k in ("ga", "base"):
        p = LOC / f"out/read_{k}/pick_1280.jsonl"
        if p.exists():
            A[k] = sparse_names(rows_of(p), SEG, list(SEG))
    if (LOC / "out/read_now/now.jsonl").exists():
        A["now"] = now_names(SEG)
    return A


# ---------- 호출 ----------
CWD = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "claude_judge_cwd_locked"; CWD.mkdir(exist_ok=True)
LOCK = threading.Lock()
PAUSE = [0.0]
LIST_SYS = "You label frames from cooking videos. Look only at the attached images and the user message. Do not run commands, do not use tools, do not read files. Reply with exactly the JSON the user asks for and nothing else."   # 1-다-0 read_teacher.py SYS
LEAN = CWD / "list_lean_instructions.txt"; LEAN.write_text(LIST_SYS, encoding="utf-8")
CODEX = pathlib.Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai/codex/bin/codex.js"
LEAN_DISABLE = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation",
                "multi_agent", "plugins", "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool",
                "tool_suggest", "skill_search", "goals", "view_image", "hooks", "in_app_browser", "shell_snapshot")


def log_call(who, ok, meta):
    with LOCK, (JUD / "calls.log").open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(t=time.time(), who=who, ok=ok, cost_usd=meta.get("cost_usd"), usage=meta.get("usage"), err=(meta.get("err") or "")[:200])) + "\n")


def opus(paths, prompt, system=None):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", system or P["system"], "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", errors="replace", capture_output=True, cwd=CWD, shell=True)
    res = None
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    if not res or res.get("is_error"):
        meta = dict(rc=r.returncode, err=(json.dumps(res)[:300] if res else (r.stderr or "")[-300:]))
        log_call("opus", False, meta)
        return "", meta
    u = res.get("usage", {})
    meta = dict(rc=0, err="", cost_usd=res.get("total_cost_usd"), model=list((res.get("modelUsage") or {}).keys()),
                usage=dict(input=u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0), output=u.get("output_tokens")))
    log_call("opus", True, meta)
    return res.get("result") or "", meta


def luna(paths, prompt):
    args = ["node", str(CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", "gpt-6-luna", "--json", "-c", f"model_instructions_file={LEAN}"]
    for f in LEAN_DISABLE:
        args += ["--disable", f]
    args += ["-i", ",".join(str(p) for p in paths)]
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", errors="replace", capture_output=True, cwd=CWD)
    ev = []
    for line in (r.stdout or "").splitlines():
        try:
            ev.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None)
    err = "" if msgs else (" ".join(str(e) for e in ev if e.get("type") in ("error", "turn.failed")) + (r.stderr or ""))[-400:]
    meta = dict(usage=usage, rc=r.returncode, err=err)
    log_call("luna", bool(msgs), meta)
    return (msgs[-1] if msgs else ""), meta


def past_deadline():
    return DT.datetime.now() >= DEADLINE


def limited(meta):
    e = (meta.get("err") or "").lower()
    return any(w in e for w in ("limit", "rate", "quota", "overloaded", "429"))


def run(path, todo, build, ask, ok, workers):
    """끝난 줄(ok)은 다시 부르지 않는다. 한도에 걸리면 모든 일꾼이 10분 쉰다. 마감 뒤에는 새 호출을 하지 않는다."""
    t0 = time.time(); stats = CC.Counter()

    def one(j):
        while time.time() < PAUSE[0]:
            time.sleep(15)
        if past_deadline():
            stats["skipped_deadline"] += 1; return
        paths, prompt = build(j)
        t1 = time.time(); text, meta = ask(paths, prompt)
        row = dict(key=list(j), text=text, s=round(time.time() - t1, 2), **meta)
        with LOCK, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        stats["called"] += 1; stats["ok"] += bool(ok(text))
        if not text and limited(meta):
            with LOCK:
                PAUSE[0] = max(PAUSE[0], time.time() + 600)
            print("사용 한도로 보임, 10분 쉼", time.strftime("%H:%M:%S"), flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    print(path.name, dict(stats), "초", round(time.time() - t0), flush=True)


# ---------- 기준 재료 목록 ----------
def fr(w, c, t):
    return LOC / "frames" / str(w) / c / f"{t:05d}.jpg"


def list_prompt(n):
    src = (TEACH / "common.py").read_text(encoding="utf-8")
    m = re.search(r'^LIST = """(.*?)"""', src, re.S | re.M)
    return m.group(1).format(n=n)


def do_lists():
    SEG = SEGS(); clips = CLIPS()
    rule_p = JUD / "ref_rule.json"
    rule = json.loads(rule_p.read_text(encoding="utf-8")) if rule_p.exists() else {}
    if "codex_login_status" not in rule:
        r = subprocess.run(["codex", "login", "status"], capture_output=True, text=True, errors="replace", shell=True)
        rule["codex_login_status"] = ((r.stdout or "") + (r.stderr or "")).strip()[:200]
        rule["codex_logged_in"] = r.returncode == 0 and "logged in" in rule["codex_login_status"].lower()
        rule["checked_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        rule_p.write_text(json.dumps(rule, ensure_ascii=False, indent=1), encoding="utf-8")
    build = lambda j: ([fr(448, j[0], rep(a, b)) for a, b in SEG[j[0]]], list_prompt(len(SEG[j[0]])))
    whos = [("opus", lambda p, q: opus(p, q, LIST_SYS), 4)] + ([("luna", luna, 4)] if rule["codex_logged_in"] else [])
    for attempt in range(3):   # 클립마다 처음 + 최대 2번 다시
        for who, ask, w in whos:
            p = JUD / f"list_{who}.jsonl"
            done = {r["key"][0] for r in rows_of(p) if list_json(r.get("text") or "") is not None}
            tries = CC.Counter(r["key"][0] for r in rows_of(p))
            todo = [(c,) for c in clips if c not in done and tries[c] < 3]
            if todo:
                run(p, todo, build, ask, lambda t: list_json(t) is not None, w)
    got = {who: {r["key"][0] for r in rows_of(JUD / f"list_{who}.jsonl") if list_json(r.get("text") or "") is not None} for who in ("opus", "luna")}
    rule.update(opus_parsed=len(got["opus"]), luna_parsed=len(got["luna"]) if rule["codex_logged_in"] else 0)
    if len(got["opus"]) < len(clips):
        print("Opus 목록을 다 받지 못함", len(got["opus"]), "— 다시 돌린다"); rule_p.write_text(json.dumps(rule, ensure_ascii=False, indent=1), encoding="utf-8"); return
    rule["definition"] = "가: Opus와 Luna 합집합" if rule["codex_logged_in"] and len(got["luna"]) == len(clips) else "나: Opus만"
    rule["decided_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    rule_p.write_text(json.dumps(rule, ensure_ascii=False, indent=1), encoding="utf-8")
    print("기준 목록 정의", rule["definition"], "Opus", len(got["opus"]), "Luna", rule["luna_parsed"])


def ref_items():
    rule = json.loads((JUD / "ref_rule.json").read_text(encoding="utf-8"))
    use_luna = rule["definition"].startswith("가")
    out = {c: [] for c in CLIPS()}
    for who in ("opus",) + (("luna",) if use_luna else ()):
        last = {}
        for r in rows_of(JUD / f"list_{who}.jsonl"):
            v = list_json(r.get("text") or "")
            if v is not None:
                last[r["key"][0]] = v     # 해석 가능한 마지막 답(재시도 뒤의 답)
        for c in out:
            out[c] += last[c]
    return out, rule["definition"]


def classify_table():
    d = classify_tables()
    if (JUD / "classify.json").exists():
        d.update(json.loads((JUD / "classify.json").read_text(encoding="utf-8")))
    return d


def ref_sets(cls):
    items, _ = ref_items()
    return {c: canon(set().union(*[toks(x) for x in items[c] if cls.get(x) == "ingredient"] or [set()])) for c in items}


def need_classify(A):
    cls = classify_table(); items, _ = ref_items()
    names = {n for names in A.values() for c in names for n in names[c]} | {x for c in items for x in items[c]}
    return sorted(n for n in names - EMPTY if n not in cls)


def do_classify():
    SEG = SEGS(); A = arms(SEG)
    p = JUD / "classify.json"
    for _ in range(3):
        got = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        todo = [n for n in need_classify(A) if n not in got]
        if not todo or past_deadline():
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


# ---------- 교차 확인과 이웃 구간 ----------
def jobs(A, SEG, keys):
    v, s = {}, {}
    for k in keys:
        names = A[k]
        for c in SEG:
            sn = seg_names(names[c], SEG[c])
            for i, nm in enumerate(sn):
                if nm not in ("", "other"):
                    v[(CHECKER, c, i, nm)] = 1
            for i in range(len(sn) - 1):
                if sn[i] not in EMPTY and sn[i + 1] not in EMPTY and sn[i] != sn[i + 1]:
                    s[(CHECKER, c, i)] = 1
    return list(v), list(s)


def do_call(workers=int(os.environ.get("WORKERS", "4"))):
    SEG = SEGS(); A = arms(SEG)
    VP, SP = JUD / "verify_opus.jsonl", JUD / "same_opus.jsonl"

    def bv(j):
        _, c, i, nm = j; a, b = SEG[c][i]
        shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
        return [fr(1280, c, rep(a, b))], P["verify"].format(name=shown)

    def bs(j):
        _, c, i = j; sg = SEG[c]
        return [fr(1280, c, rep(*sg[i])), fr(1280, c, rep(*sg[i + 1]))], P["same"].format()

    order = [("verify", ("ga", "base")), ("verify", ("now",)), ("same", ("ga", "base", "now"))]
    for _ in range(2):   # 판정을 읽지 못한 줄은 한 번 더 부른다
        for kind, keys in order:
            keys = [k for k in keys if k in A]
            v, s = jobs(A, SEG, keys)
            path, todo, build = (VP, v, bv) if kind == "verify" else (SP, s, bs)
            have = cached(path)
            run(path, [j for j in todo if j not in have], build, opus, lambda t: bool(verdict(t)), workers)
            if past_deadline():
                print("마감(", DEADLINE, ") 지남: 새 호출 멈춤"); return


def do_status():
    SEG = SEGS(); A = arms(SEG); out = dict(arms=list(A), segs=sum(len(v) for v in SEG.values()))
    if (JUD / "ref_rule.json").exists():
        out["ref_rule"] = {k: v for k, v in json.loads((JUD / "ref_rule.json").read_text(encoding="utf-8")).items() if k != "codex_login_status"}
        out["need_classify"] = len(need_classify(A))
    cv, cs = cached(JUD / "verify_opus.jsonl"), cached(JUD / "same_opus.jsonl")
    for keys in (("ga", "base"), ("now",), ("ga", "base", "now")):
        keys = [k for k in keys if k in A]
        v, s = jobs(A, SEG, keys)
        out["verify_" + "+".join(keys)] = dict(total=len(v), done=sum(j in cv for j in v))
        out["same_" + "+".join(keys)] = dict(total=len(s), done=sum(j in cs for j in s))
    calls = rows_of(JUD / "calls.log")
    out["calls"] = {f"{w}_{'ok' if o else 'fail'}": n for (w, o), n in CC.Counter((r["who"], r["ok"]) for r in calls).items()}
    out["opus_cost_usd_equiv"] = round(sum(r.get("cost_usd") or 0 for r in calls if r["who"] == "opus"), 2)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return out


# ---------- 채점 ----------
def boot_by(R, x, y, units, n=2000, seed=20261111):
    """units: 표본 단위(원본 영상 또는 클립) → 그 단위의 클립 목록. 복원 추출 n회, '맞다 합 / 구간 합'의 차이."""
    rng = random.Random(seed); keys = list(units); ds = []
    for _ in range(n):
        cs = [c for _ in keys for c in units[rng.choice(keys)]]
        f = lambda k: sum(R[k]["per"][c]["yes"] for c in cs) / sum(R[k]["per"][c]["segs"] for c in cs)
        ds.append(f(x) - f(y))
    ds.sort(); return ds[int(.025 * n)], ds[int(.975 * n)]


def do_score(allow_without_now=False):
    SEG = SEGS(); A = arms(SEG); clips = CLIPS(); S_ = sel()
    assert set(A) >= {"ga", "base"}, "판독이 없다"
    V = {k: verdict(r["text"]) for k, r in cached(JUD / "verify_opus.jsonl").items()}
    S = {k: verdict(r["text"]) for k, r in cached(JUD / "same_opus.jsonl").items()}
    cls = classify_table(); ref = ref_sets(cls); _, ref_def = ref_items()
    # 완료 확인(채점은 한 번만 한다: 빠진 것이 있으면 채점하지 않고 멈춘다)
    miss = {}
    for keys in (("ga", "base"), ("now",)):
        keys = [k for k in keys if k in A]
        v, s = jobs(A, SEG, keys)
        miss["verify_" + "+".join(keys)] = sum(j not in V for j in v)
    miss["same"] = sum(j not in S for j in jobs(A, SEG, list(A))[1])
    miss["unclassified"] = len(need_classify(A))
    print("빠진 것", miss)
    if miss["verify_ga+base"] or miss["unclassified"] or ((miss.get("verify_now") or "now" not in A) and not allow_without_now):
        print("채점하지 않음: 빠진 호출이 있다"); sys.exit(2)
    R = {k: measure(A[k], SEG, clips, V, S, cls, ref) for k in A}
    src = CC.defaultdict(list); ch = CC.defaultdict(list)
    for c in S_:
        src[c["source_key"]].append(c["clip"]); ch[c["source_group"]].append(c["clip"])
    by_clip = {c: [c] for c in clips}
    ga, base = R["ga"]["total"], R["base"]["total"]
    d = ga["yes_rate"] - base["yes_rate"]
    b_src = boot_by(R, "ga", "base", src); b_clip = boot_by(R, "ga", "base", by_clip)
    A_ok = ga["absent_per_clip"] < 1.0; B_ok = ga["yes_rate"] >= 0.790; C_alt = d >= -0.01; C_base = b_src[0] > 0
    crit = dict(A_absent_per_clip_lt_1=A_ok, B_cross_ge_0790=B_ok, C_alt_diff_ge_minus001=C_alt, C_base_ci_low_gt_0=C_base,
                verdict_alt=("채택 유지" if (A_ok and B_ok and C_alt) else "채택 취소"), verdict_base=("채택 유지" if (A_ok and B_ok and C_base) else "채택 취소"),
                c_base_note=("대조군보다 낫다는 것까지 확인" if C_base else "유지하더라도 대조군보다 낫다는 근거는 없음"),
                base_meets_A=base["absent_per_clip"] < 1.0, base_meets_B=base["yes_rate"] >= 0.790)
    now_ok = "now" in R and not miss.get("verify_now")
    line3 = R["now"]["total"]["yes_rate"] + 0.10 if now_ok else 0.889
    node1 = dict(c1_note="ga·base는 구간마다 한 번 읽어 구간 안 이름 바뀜이 정의상 0. 이 기준으로는 갈리지 않음", c1_changes={k: R[k]["total"]["changes"] for k in R},
                 c1_aux={k: [R[k]["total"]["diff"], R[k]["total"]["same"]] for k in R}, c2_absent_lt_1=A_ok,
                 c3_line=("now " + f"{R['now']['total']['yes_rate']:.3f}" + " + 0.10" if now_ok else "영상 11편 고정선 0.889"), c3_line_value=line3,
                 c3_pass=ga["yes_rate"] >= line3 + 0.01, c3_border=(line3 <= ga["yes_rate"] < line3 + 0.01) or (line3 - 0.01 < ga["yes_rate"] < line3),
                 c3_luna_part=ga["yes_rate"] >= 0.790)
    biggest = max(ch, key=lambda g: len(ch[g]))
    rest = [c for c in clips if c not in set(ch[biggest])]
    sub = {k: dict(by_channel={g[-8:]: round(sum(R[k]["per"][c]["yes"] for c in cs) / sum(R[k]["per"][c]["segs"] for c in cs), 3) for g, cs in ch.items()},
                   without_biggest=round(sum(R[k]["per"][c]["yes"] for c in rest) / sum(R[k]["per"][c]["segs"] for c in rest), 3),
                   absent_without_biggest=sum(R[k]["per"][c]["absent"] for c in rest)) for k in R}
    raw = {}
    for k in ("ga", "base"):
        rows = rows_of(LOC / f"out/read_{k}/pick_1280.jsonl"); L_ = {r["clip"]: parse_list(r["text"]) for r in rows_of(LOC / f"out/read_{k}/list.jsonl")}
        raw[k] = dict(rows=len(rows), empty_text=sum(not (r.get("text") or "").strip() for r in rows), unparsed=sum(not parse_obj(r.get("text") or "") for r in rows),
                      list_items_per_clip=round(sum(len(v) for v in L_.values()) / len(clips), 2), list_empty=sum(1 for c in clips if not L_.get(c)),
                      off_list=sum(1 for r in rows if parse_obj(r.get("text") or "") not in set(L_.get(r["clip"], [])) | EMPTY))
    if "now" in A:
        nr = rows_of(LOC / "out/read_now/now.jsonl")
        raw["now"] = dict(windows=len(nr), failed=sum(not r["ok"] for r in nr))
    cut = json.loads((LOC / "cut_check.json").read_text(encoding="utf-8"))
    calls = rows_of(JUD / "calls.log")
    usage = dict(opus_calls=sum(r["who"] == "opus" for r in calls), opus_ok=sum(r["who"] == "opus" and r["ok"] for r in calls), luna_calls=sum(r["who"] == "luna" for r in calls),
                 opus_cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls if r["who"] == "opus"), 2))
    res = dict(arms={k: dict(total=v["total"], per=v["per"]) for k, v in R.items()}, diff_ga_base=d, ci_source16=b_src, ci_clip35=b_clip, criteria=crit, node1=node1, sub=sub, raw=raw,
               ref_definition=ref_def, segments=sum(len(v) for v in SEG.values()), cut_same_bytes=cut["same_bytes"], usage=usage, missing=miss, scored_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    (ME / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (JUD / "results_full.json").write_text(json.dumps(dict(res, absent_names={k: v["absent_names"] for k, v in R.items()}), ensure_ascii=False, indent=1), encoding="utf-8")
    L = ["# 마디 1-잠-1 결과 (score_locked.py가 만든 파일, 한 번만 실행)", "",
         f"- 잠근 채널 5개, 클립 35개(원본 16편), 구간 {res['segments']}개. 기준 재료 목록 정의: {ref_def}. 다시 자른 클립 중 바이트까지 같은 것 {cut['same_bytes']}/35.",
         "- 교차 확인: 그 방식의 전체 구간 중 Opus가 1280픽셀 대표 사진 1장과 이름을 보고 '맞다'고 답한 구간의 비율(사람 정답이 아니라 다른 모델의 판단). 높을수록 좋다.",
         "- 없는 재료 호출: (구간, 서로 다른 이름)마다 그 이름이 재료로 분류되고 기준 재료 목록과 단어가 하나도 겹치지 않으면 1회. 35클립 합과 클립당 평균. 낮을수록 좋다.",
         "- 이름 바뀜: 구간 안 이웃한 두 초의 이름이 다른 횟수. 보조: 이웃 구간 이름이 다른 곳 수 / 그중 Opus가 같은 재료라고 한 곳 수.", "",
         "| 방식 | 교차 확인 | 맞다/아니다/판단 불가/이름 없음 | 없는 재료(합, 클립당, 25구간당) | 이름 바뀜 | 보조 | none/other/빈 구간 | 이름 종류(클립 합) |", "|---|---|---|---|---|---|---|---|"]
    for k in R:
        t = R[k]["total"]
        L.append(f"| {ARMS[k]} | {t['yes_rate']:.3f} | {t['yes']}/{t['no']}/{t['unsure']}/{t['blank']} | {t['absent']} ({t['absent_per_clip']:.2f}, {t['absent_per_25seg']:.2f}) | {t['changes']} | {t['diff']}/{t['same']} | {t['none']}/{t['other']}/{t['empty']} | {t['kinds']} |")
    L += ["", "## 채택 판정 조건 (판정은 조율 세션이 한다)", "",
          f"- A `ga` 없는 재료 클립당 {ga['absent_per_clip']:.2f}회 < 1.00: **{A_ok}**",
          f"- B `ga` 교차 확인 {ga['yes_rate']:.4f} ≥ 0.790: **{B_ok}**",
          f"- C(대안, 채택 판정에 씀) `ga − base` 점 추정 {d:+.4f} ≥ -0.01: **{C_alt}** → 대안 판정 **{crit['verdict_alt']}**",
          f"- C(기본안, 함께 적음) 원본 16편 단위 95% 구간 {b_src[0]:+.3f}~{b_src[1]:+.3f}, 아래 끝 > 0: **{C_base}** → {crit['c_base_note']} (기본안 판정이었다면 {crit['verdict_base']})",
          f"- 참고: 클립 35개 단위 구간 {b_clip[0]:+.3f}~{b_clip[1]:+.3f}. `base`가 A를 지키는가 {crit['base_meets_A']}, B를 지키는가 {crit['base_meets_B']}",
          "", "## 마디 `1` 기준 셋을 잠근 클립에 적용 (채택 판정과 따로)", "",
          f"- (1) {node1['c1_note']}. 이름 바뀜 " + ", ".join(f"{k} {v}" for k, v in node1["c1_changes"].items()) + "; 보조(이름 다른 곳/같은 재료) " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in node1["c1_aux"].items()),
          f"- (2) 없는 재료 클립당 1번 아래: {A_ok}",
          f"- (3) 선 = {node1['c3_line']} = {line3:.3f}. `ga` ≥ 선 + 0.01: {node1['c3_pass']}, 경계(0.01 안쪽): {node1['c3_border']}. 뒷부분(Luna 11편 0.800, `ga` ≥ 0.790): {node1['c3_luna_part']}",
          "", "## 채널별 교차 확인과 가장 큰 채널(`rbQ2PeTg`, 16클립)을 뺀 값 (참고)", "", "| 방식 | " + " | ".join(sub["ga"]["by_channel"]) + " | 큰 채널 뺌 | 큰 채널 뺀 없는 재료 |", "|---|" + "---|" * (len(sub["ga"]["by_channel"]) + 2)]
    for k in R:
        L.append(f"| {k} | " + " | ".join(f"{v:.3f}" for v in sub[k]["by_channel"].values()) + f" | {sub[k]['without_biggest']:.3f} | {sub[k]['absent_without_biggest']} |")
    L += ["", "## 클립별 표 (맞다/구간, 없는 재료)", "", "| # | 클립 | 원본 | " + " | ".join(R) + " |", "|---|---|---|" + "---|" * len(R)]
    for i, c in enumerate(S_, 1):
        L.append(f"| {i} | {c['clip']} | {c['source_key']} | " + " | ".join(f"{R[k]['per'][c['clip']]['yes']}/{R[k]['per'][c['clip']]['segs']}, {R[k]['per'][c['clip']]['absent']}" for k in R) + " |")
    L += ["", "판독 줄 수와 형식: " + "; ".join(f"{k} " + ", ".join(f"{a} {b}" for a, b in v.items()) for k, v in raw.items()),
          f"", f"호출: Opus {usage['opus_calls']}회(성공 {usage['opus_ok']}, 정가 환산 {usage['opus_cost_usd_equiv']}달러, 구독이라 실지출 0), Luna {usage['luna_calls']}회. 빠진 것 {miss}"]
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def do_fetch(what):
    """PREREG 6-2절 단계 8: 볼륨에서 구간·사진(frames) 또는 판독(reads)만 받는다. 목록 단계는 판독을 받기 전에 끝낸다."""
    sys.path.insert(0, str(TEACH)); import s3vol, tarfile  # noqa: E402
    V = "s15p31e109-564-locked/"
    LOC.mkdir(parents=True, exist_ok=True)
    if what == "frames":
        for f in ("segments.json", "jobs.json", "cut_check.json", "now_manifest.json"):
            s3vol.s3.download_file(s3vol.B, V + "out/" + f, str(LOC / f))
        tp = LOC / "frames_rep.tar"
        s3vol.s3.download_file(s3vol.B, V + "frames_rep.tar", str(tp))
        with tarfile.open(tp) as t:
            t.extractall(LOC)
        tp.unlink()
        print("사진", sum(1 for _ in (LOC / "frames").rglob("*.jpg")))
    else:
        for k, fs in (("base", ("list.jsonl", "pick_1280.jsonl", "summary.json")), ("ga", ("list.jsonl", "pick_1280.jsonl", "summary.json")), ("now", ("now.jsonl", "summary.json"))):
            (LOC / f"out/read_{k}").mkdir(parents=True, exist_ok=True)
            for f in fs:
                s3vol.s3.download_file(s3vol.B, V + f"out/read_{k}/{f}", str(LOC / f"out/read_{k}/{f}"))
        print("판독 받음")


def do_sync():
    sys.path.insert(0, str(TEACH)); import s3vol  # noqa: E402
    n = 0
    for p in JUD.iterdir():
        if p.is_file():
            s3vol.s3.upload_file(str(p), s3vol.B, f"s15p31e109-564-locked/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1]
    dict(check=do_check, status=do_status, fetch=lambda: do_fetch(sys.argv[2]), lists=do_lists, classify=do_classify, call=do_call, sync=do_sync,
         score=lambda: do_score("--without-now" in sys.argv))[cmd]()
