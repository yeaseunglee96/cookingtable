"""마디 3-1(S15P31E109-563): 단계 묶기 첫 시험. 가지 (가) 규칙으로 합치기, (나) Luna가 단계를 바로 쓰기, 대조 합치지 않은 25구간.
채점은 마디 3-심-2의 고정 심판(../20261112_S15P31E109-563_step_judge_photo/judge_photo.py)을 고치지 않고 가져다 쓴다.

python step_grouping.py build        (가)와 대조(25구간)를 만든다(모델 호출 없음)
python step_grouping.py luna         (나): Luna에게 영상마다 1회(실패 시 1회만 재시도)
python step_grouping.py plan         채점 질문 목록과 새로 부를 수(이전 답 재사용 뒤)만 센다
python step_grouping.py frames       필요한 사진만 원본 영상에서 뽑는다(judge_photo.extract_frames 그대로)
python step_grouping.py call         Opus 심판 호출(끝난 질문은 건너뜀)
python step_grouping.py score        results.json, results.md, 저장소용 runs/ 사본(모델 호출 없음)

정의와 규칙은 PREREG.md. 입력·전체 답은 저장소 밖 LOCAL 폴더(이 PC의 local-data/s563_step_grouping_first, 같은 내용을 Runpod 볼륨에도 둠).
아직 사람이 초 단위 라벨을 붙이지 않은 3편(HIDDEN)의 모델 답(재료 답, Luna 단계, 묶기 경계 시각)은 저장소에 넣지 않는다.
"""
import collections as CC, concurrent.futures as cf, hashlib, json, os, pathlib, random, re, subprocess, sys, threading, time

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-563_step_judge_photo"))
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-563_step_judge"))
import judge_photo as JP  # noqa: E402  고정 심판: 질문 만들기·사진·Opus 호출·답 읽기·(영상, 묶기)별 집계
import judge_steps as J   # noqa: E402  사람 라벨 읽기, 단계 수(n_steps), mean, boot_ci

WS = J.WS
LOCAL = pathlib.Path(os.environ.get("S563_31_LOCAL", WS / "local-data" / "s563_step_grouping_first"))
GA = LOCAL / "ga"                                  # 볼륨 s15p31e109-564-selflist/out/read_ga/ 의 list.jsonl, pick_896.jsonl
RUNS = ME / "runs"; RUNS.mkdir(exist_ok=True)      # 저장소에 넣는 사본(HIDDEN은 집계·번호·예/아니오만)
FULL = LOCAL / "runs"; FULL.mkdir(parents=True, exist_ok=True)  # 전체 기록(저장소 밖)
TWO_B = "experiments/boundary_detection/20261107_ek100_2b_reading/runs/q_t4ep4_fp8_e3/{c}/labels.json"
CLIPS = sorted(JP.CLIPS)
HIDDEN = {"P27_103_s810", "P28_04_s15", "P37_102_s225"}
N = JP.N
SEED = 20261112
MIN_SEG = 6                 # 이 초 미만 구간은 앞 단계에 넣는다
MAX_NEW_CALLS = 700         # Opus 새 호출 상한
MAX_LUNA = 30
DEADLINE = "2026-11-12 05:30"
WORKERS = 4
AG = json.loads((ME / "action_groups.json").read_text(encoding="utf-8"))
VERB2G = {v: g for g, vs in AG["groups"].items() for v in vs}
AUX = AG["auxiliary_group"]
LUNA_PROMPT = (ME / "prompts" / "luna_steps.txt").read_text(encoding="utf-8")
LUNA_SYS = ("You label frames from cooking videos. Look only at the attached images and the user message. Do not run commands, do not use tools, "
            "do not read files. Reply with exactly the JSON the user asks for and nothing else.")


# ---------------- 입력 ----------------
def parse_obj(text):
    """524 common.parse_obj와 같은 방식: 응답의 object 값(소문자). 못 읽으면 ''."""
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


def ga_lists():
    out = {}
    for l in (GA / "list.jsonl").open(encoding="utf-8"):
        r = json.loads(l)
        m = re.search(r"\{.*\}", r["text"], re.S)
        d = json.loads(m.group(0)) if m else {}
        out[r["clip"]] = dict(ingredients=[x.strip().lower() for x in d.get("ingredients", [])], tools=[x.strip().lower() for x in d.get("tools", [])])
    return out


def ga_segments():
    """{clip: [dict(seg, a, b, t, obj)]} 25구간, 시간 순."""
    S = CC.defaultdict(list)
    for l in (GA / "pick_896.jsonl").open(encoding="utf-8"):
        r = json.loads(l)
        S[r["clip"]].append(dict(seg=r["seg"], a=r["a"], b=r["b"], t=r["t"], obj=parse_obj(r["text"])))
    for c in S:
        S[c].sort(key=lambda x: x["seg"])
        assert len(S[c]) == 25 and S[c][0]["a"] == 0 and S[c][-1]["b"] == N, c
        assert all(x["b"] == y["a"] for x, y in zip(S[c], S[c][1:])), c
    return S


def two_b(c):
    txt = subprocess.run(["git", "-C", str(J.REPO), "show", "origin/master:" + TWO_B.format(c=c)], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return [(r["t"], r.get("verb") or "none") for r in json.loads(txt)]


def group_of(verb):
    return VERB2G.get((verb or "none").strip().lower(), AG["unknown_group"])


def seg_action(seg, reads):
    """구간 [a, b) 안 3초 판독의 동작 묶음 다수결('보조' 제외). 동률이면 대표 사진 시점 t에 가장 가까운 판독의 묶음(그래도 같으면 앞선 것).
    '보조'만 있거나 판독이 없으면 None(동작 없음)."""
    inside = [(t, group_of(v)) for t, v in reads if seg["a"] <= t < seg["b"]]
    if not inside:
        t0 = min(reads, key=lambda r: (abs(r[0] - (seg["a"] + seg["b"]) / 2), r[0]))
        inside = [(t0[0], group_of(t0[1]))]
    cand = [(t, g) for t, g in inside if g != AUX]
    if not cand:
        return None
    cnt = CC.Counter(g for _, g in cand); top = max(cnt.values())
    tied = {g for g, n in cnt.items() if n == top}
    return min(((abs(t - seg["t"]), t, g) for t, g in cand if g in tied))[2]


# ---------------- 가지 (가): 규칙으로 합치기 ----------------
def merge_rule(segs, ingredients):
    """PREREG.md 2절의 규칙. segs: [dict(a, b, t, obj, act)]. 반환 [[a, b, 'x']] 단계 목록과 구간별 해석."""
    ing_set = set(ingredients)
    steps = []   # dict(a, b, ing, act)
    for s in segs:
        ing = s["obj"] if s["obj"] in ing_set else None        # 목록 밖·도구·none·other·못 읽음 → 재료 없음
        content = ing is not None and (s["b"] - s["a"]) >= MIN_SEG
        if not steps:
            steps.append(dict(a=s["a"], b=s["b"], ing=ing if content else None, act=s["act"] if content else None)); continue
        cur = steps[-1]
        if not content:                                      # 6초 미만이거나 재료 없음 → 앞 단계에 넣음
            cur["b"] = s["b"]; continue
        if cur["ing"] is None:                                # 맨 앞의 재료 없는 구간들은 뒤(첫 내용) 단계에 붙음
            cur.update(b=s["b"], ing=ing, act=s["act"]); continue
        same_act = cur["act"] is None or s["act"] is None or cur["act"] == s["act"]
        if ing == cur["ing"] and same_act:
            cur["b"] = s["b"]
            if cur["act"] is None:
                cur["act"] = s["act"]
            continue
        steps.append(dict(a=s["a"], b=s["b"], ing=ing, act=s["act"]))
    return [[float(x["a"]), float(x["b"]), "x"] for x in steps], steps


def build():
    lists, S = ga_lists(), ga_segments()
    out = {}
    for c in CLIPS:
        reads = two_b(c)
        segs = [dict(s, act=seg_action(s, reads)) for s in S[c]]
        ga, detail = merge_rule(segs, lists[c]["ingredients"])
        out[c] = dict(ga=ga, seg25=[[float(s["a"]), float(s["b"]), "x"] for s in segs],
                      segments=[dict(a=s["a"], b=s["b"], t=s["t"], obj=s["obj"], in_list=s["obj"] in lists[c]["ingredients"], act=s["act"]) for s in segs],
                      steps_detail=detail)
    (FULL / "groupings_ga.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("가지 (가) 단계 수", {c: len(out[c]["ga"]) for c in CLIPS})


# ---------------- 가지 (나): Luna ----------------
def luna_call(paths, prompt):
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "codex_lean_cwd_s563"; cwd.mkdir(exist_ok=True)
    lean = cwd / "lean_instructions.txt"; lean.write_text(LUNA_SYS, encoding="utf-8")
    codex = pathlib.Path(os.environ["APPDATA"]) / "npm/node_modules/@openai/codex/bin/codex.js"
    dis = ("apps", "browser_use", "browser_use_external", "browser_annotation_api", "computer_use", "image_generation", "multi_agent", "plugins",
           "remote_plugin", "shell_tool", "unified_exec", "unified_exec_tty", "sleep_tool", "tool_suggest", "skill_search", "goals", "view_image",
           "hooks", "in_app_browser", "shell_snapshot")
    args = ["node", str(codex), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", "gpt-6-luna", "--json", "-c", f"model_instructions_file={lean}"]
    for f in dis:
        args += ["--disable", f]
    args += ["-i", ",".join(str(p) for p in paths)]
    t0 = time.time()
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=cwd, timeout=1800)
    ev = []
    for line in r.stdout.splitlines():
        try:
            ev.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None)
    err = "" if msgs else (" ".join(str(e) for e in ev if e.get("type") in ("error", "turn.failed")) + r.stderr)[-400:]
    return (msgs[-1] if msgs else ""), dict(usage=usage, rc=r.returncode, err=err, s=round(time.time() - t0, 1))


def luna_parse(text):
    """{"steps": [{start, end}]} → 단계 목록 [[a, b, 'x']]. 경계 = 각 단계의 start(반올림한 초, 0<x<180). 빈틈은 앞 단계에, 겹침은 start 순으로."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        st = json.loads(m.group(0)).get("steps")
        cuts = sorted({int(round(float(s["start"]))) for s in st} | {0})
    except Exception:
        return None
    if not st:
        return None
    cuts = [x for x in cuts if 0 < x < N]
    e = [0] + cuts + [N]
    return [[float(a), float(b), "x"] for a, b in zip(e, e[1:])]


def luna_prompt(c, segs, lists):
    pieces = "\n".join(f"- frame {i + 1}: {s['t']} s (piece {s['a']}-{s['b']} s)" for i, s in enumerate(segs))
    return LUNA_PROMPT.format(n=len(segs), pieces=pieces, ingredients=", ".join(lists[c]["ingredients"]) or "(none listed)")


def luna():
    lists, S = ga_lists(), ga_segments()
    need = sorted({(c, s["t"]) for c in CLIPS for s in S[c]})
    JP_extract([("F", c, t) for c, t in need])
    out = FULL / "luna.jsonl"
    rows = [json.loads(l) for l in out.open(encoding="utf-8")] if out.exists() else []
    for c in CLIPS:
        mine = [r for r in rows if r["clip"] == c]
        if any(r["ok"] for r in mine) or len(mine) >= 2:
            continue
        if len(rows) >= MAX_LUNA:
            print("Luna 상한 도달"); break
        segs = S[c]; prompt = luna_prompt(c, segs, lists)
        paths = [JP.frame_path(c, s["t"]) for s in segs]
        for attempt in range(2 - len(mine)):
            text, meta = luna_call(paths, prompt)
            st = luna_parse(text)
            row = dict(clip=c, attempt=len(mine) + attempt + 1, ok=st is not None, at=time.strftime("%Y-%m-%d %H:%M:%S"), text=text, steps=st,
                       prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(), **meta)
            rows.append(row)
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(c, "성공" if st else "실패", meta.get("s"), "초", "단계", len(st) if st else None, flush=True)
            if st:
                break


def luna_groupings():
    f = FULL / "luna.jsonl"; G = {}
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            if r["ok"]:
                G[r["clip"]] = r["steps"]
    return G


def JP_extract(pairs):
    """judge_photo.extract_frames와 같은 ffmpeg 명령으로 (영상, 초) 사진을 뽑는다. pairs: [(_, clip, t)]."""
    need = sorted({(c, t) for _, c, t in pairs})
    qs = [f"W|{c}|{t}-{t}" for c, t in need]   # times_of가 [t, t]를 돌려주는 형식으로 넘겨 extract_frames를 그대로 씀
    JP.extract_frames(qs)


# ---------------- 채점 ----------------
def groupings():
    G = json.loads((FULL / "groupings_ga.json").read_text(encoding="utf-8"))
    LU = luna_groupings()
    M = {}
    for c in CLIPS:
        M[c] = {"@ga": G[c]["ga"], "@seg25": G[c]["seg25"]}
        if c in LU:
            M[c]["@luna"] = LU[c]
    return M


def all_items():
    L = JP.labelings()
    human = {k: v for k, v in JP.items_for(L, capped=False).items() if not k[1].startswith("@")}
    M = groupings()
    model = {}
    for c in CLIPS:
        for w, stg in M[c].items():
            model[(c, w)] = {"B": JP.boundaries(stg), "W": JP.within_points(stg)}
    return L, M, human, model


def old_answers():
    return JP.load_answers("main")     # 3-심-2의 runs/main.jsonl(첫 판정만, 다시 묻기 repeat는 쓰지 않음)


def new_answers():
    f = FULL / "judge_main.jsonl"; A = {}
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            if r.get("ok"):
                A[r["key"]] = r["answer"]
    return A


def cap_items(model):
    """새 질문이 상한을 넘을 때만: (영상, 묶기)마다 경계 12·단계 8개로 고르게 뽑는다(judge_photo.items_for와 같은 시드 규칙)."""
    out = {}
    for (c, w), d in model.items():
        rb = random.Random(f"{SEED}|{c}|{w}|B"); rw = random.Random(f"{SEED}|{c}|{w}|W")
        b = sorted(rb.sample(d["B"], JP.CAP_B)) if len(d["B"]) > JP.CAP_B else d["B"]
        wp = sorted(rw.sample(d["W"], JP.CAP_W)) if len(d["W"]) > JP.CAP_W else d["W"]
        out[(c, w)] = {"B": b, "W": wp}
    return out


def plan_new():
    L, M, human, model = all_items()
    old = old_answers()
    q = JP.questions(model); new = [k for k in q if k not in old]
    capped = len(new) > MAX_NEW_CALLS
    if capped:
        model = cap_items(model); q = JP.questions(model); new = [k for k in q if k not in old]
        if len(new) > MAX_NEW_CALLS:
            raise SystemExit("표본 규칙을 적용해도 상한을 넘는다")
    return L, M, human, model, q, new, capped


def plan():
    L, M, human, model, q, new, capped = plan_new()
    per = {f"{c}|{w}": dict(B=len(d["B"]), W=len(d["W"]), steps=len(M[c][w])) for (c, w), d in sorted(model.items())}
    out = dict(capped=capped, n_questions_model=len(q), n_reused=len(q) - len(new), n_new=len(new), by_kind_new=dict(CC.Counter(k[0] for k in new)),
               n_frames_new=len({(c, t) for k in new for c, ts in [JP.times_of(k)] for t in ts}),
               per_grouping={k: v for k, v in per.items()}, new_questions_sha256=hashlib.sha256("\n".join(new).encode()).hexdigest())
    (FULL / "plan.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "per_grouping"}, ensure_ascii=False, indent=1))
    return out


def calls_used():
    f = FULL / "judge_main.jsonl"
    return sum(1 for _ in f.open(encoding="utf-8")) if f.exists() else 0


def do_call():
    _, _, _, _, _, new, _ = plan_new()
    out = FULL / "judge_main.jsonl"
    done = set(new_answers())
    todo = [k for k in new if k not in done]
    print("새 질문", len(new), "남음", len(todo), flush=True)
    lock = threading.Lock(); pause = threading.Event(); stop = threading.Event()

    def one(k):
        if stop.is_set():
            return
        while pause.is_set():
            time.sleep(30)
        with lock:
            if time.strftime("%Y-%m-%d %H:%M") >= DEADLINE:
                stop.set(); print("마감 시각 지남. 멈춤", flush=True); return
            if calls_used() >= MAX_NEW_CALLS:
                stop.set(); print("호출 상한 도달. 멈춤", flush=True); return
        c, ts = JP.times_of(k)
        paths = [JP.frame_path(c, t) for t in ts]
        prompt = JP.P["boundary" if k[0] == "B" else "within"]
        text, meta = JP.opus(paths, prompt)
        ans = JP.parse(text)
        row = dict(key=k, mode="main", ok=ans is not None, answer=ans, at=time.strftime("%Y-%m-%d %H:%M:%S"),
                   prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(), **meta)
        if ans is None:
            row["raw_tail"] = (text or "")[-200:]
        with lock:
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(k.split("|")[0], k.split("|")[1], ans or "실패", meta.get("s"), "초", flush=True)
        if ans is None:
            err = (meta.get("err") or "").lower()
            if any(w in err for w in ("limit", "usage", "rate", "429", "overloaded")):
                if not pause.is_set():
                    pause.set(); print("사용 한도로 보임. 10분 기다림", flush=True); time.sleep(600); pause.clear()

    with cf.ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, todo))
    print("성공", len(set(new_answers()) & set(new)), "/", len(new), "누적 새 호출", calls_used())


def frames():
    _, _, _, _, _, new, _ = plan_new()
    JP.extract_frames(new)


def ci(pc):
    return J.boot_ci(pc, random.Random(SEED))


def score():
    L, M, human, model, q, new, capped = plan_new()
    old, nw = old_answers(), new_answers()
    A = dict(old); A.update(nw)
    missing = [k for k in q if k not in A]
    if missing:
        raise SystemExit(f"답이 없는 질문 {len(missing)}개. 일부 답으로 결과를 내지 않는다(PREREG 6절)")
    items = dict(human); items.update(model)
    rows = JP.rate_rows(items, A)
    kinds = ["human", "ga", "luna", "seg25"]
    res = dict(run_at=time.strftime("%Y-%m-%d %H:%M:%S"), judge_model=JP.MODEL, judge_effort=JP.EFFORT, clips=CLIPS, capped=capped,
               n_questions_model=len(q), n_reused=len(q) - len(new), n_new=len(new), luna_clips=sorted(c for c in CLIPS if "@luna" in M[c]))
    hum_steps = {c: J.mean([J.n_steps(L[c][w]) for w in L[c] if not w.startswith("@")]) for c in CLIPS}
    S = {}
    for kind in kinds:
        d = {}
        for m in ("boundary", "within"):
            pc = JP.per_clip(rows, kind, m)
            R = [r for r in rows if r["kind"] == kind and r["metric"] == m]
            n = sum(r["n"] for r in R); y = sum(r["yes"] for r in R)
            d[m] = dict(mean_clip=round(J.mean(pc.values()), 4) if pc else None, ci95=ci(pc) if pc else None, yes=y, n=n,
                        unsure=sum(r["unsure"] for r in R), n_clip=len(pc), per_clip={c: round(v, 4) for c, v in sorted(pc.items())})
        if kind == "human":
            sc = {c: hum_steps[c] for c in CLIPS}
            d["steps"] = dict(mean=round(J.mean(sc.values()), 3), per_clip={c: round(v, 2) for c, v in sc.items()})
        else:
            sc = {c: J.n_steps(M[c]["@" + kind]) for c in CLIPS if "@" + kind in M[c]}
            ratio = {c: sc[c] / hum_steps[c] for c in sc}
            d["steps"] = dict(mean=round(J.mean(sc.values()), 3) if sc else None, per_clip=sc,
                              ratio_mean_clip=round(J.mean(ratio.values()), 4) if ratio else None, ratio_ci95=ci(ratio) if ratio else None,
                              ratio_per_clip={c: round(v, 3) for c, v in ratio.items()},
                              ratio_of_means=round(J.mean(sc.values()) / J.mean([hum_steps[c] for c in sc]), 4) if sc else None)
            diffs = {}
            for m in ("boundary", "within"):
                h, x = JP.per_clip(rows, "human", m), JP.per_clip(rows, kind, m)
                pc = {c: x[c] - h[c] for c in h if c in x}
                diffs[m] = dict(diff_model_minus_human=round(J.mean(pc.values()), 4), ci95=ci(pc), n_clip=len(pc)) if pc else None
            d["diff_vs_human"] = diffs
            b, w, r = d["boundary"]["mean_clip"], d["within"]["mean_clip"], d["steps"]["ratio_mean_clip"]
            d["pass"] = dict(boundary_ge_0488=(b is not None and b >= 0.488), within_ge_0722=(w is not None and w >= 0.722),
                             steps_ratio_07_15=(r is not None and 0.7 <= r <= 1.5))
            d["pass"]["all_three"] = all(d["pass"].values())
        S[kind] = d
    res["main"] = S
    meta = [json.loads(l) for l in (FULL / "judge_main.jsonl").open(encoding="utf-8")] if (FULL / "judge_main.jsonl").exists() else []
    res["opus_calls"] = dict(total=len(meta), ok=sum(m.get("ok", False) for m in meta), first=min((m["at"] for m in meta), default=None),
                             last=max((m["at"] for m in meta), default=None), cost_usd_reported=round(sum(m.get("cost_usd") or 0 for m in meta), 2),
                             models=sorted({x for m in meta for x in (m.get("models") or [])}))
    lm = [json.loads(l) for l in (FULL / "luna.jsonl").open(encoding="utf-8")] if (FULL / "luna.jsonl").exists() else []
    res["luna_calls"] = dict(total=len(lm), ok=sum(r["ok"] for r in lm), usage=[dict(clip=("hidden" if r["clip"] in HIDDEN else r["clip"]), attempt=r["attempt"], ok=r["ok"], usage=r.get("usage"), s=r.get("s")) for r in lm])
    res["answers_new"] = dict(CC.Counter(f"{k[0]}:{v}" for k, v in nw.items()))
    (ME / "results.json").write_text(json.dumps(dict(summary=res, rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    export_repo_runs(M, nw, lm)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:6000])


def export_repo_runs(M, nw, lm):
    """저장소용 사본. HIDDEN 3편은 판정 기록의 시각을 번호로 바꾸고, 묶기·Luna 답·재료 답은 넣지 않는다."""
    vis = {c: {w: M[c][w] for w in M[c]} for c in CLIPS if c not in HIDDEN}
    G = json.loads((FULL / "groupings_ga.json").read_text(encoding="utf-8"))
    (RUNS / "groupings_visible.json").write_text(json.dumps(dict(groupings=vis, ga_segments={c: G[c]["segments"] for c in vis}), ensure_ascii=False, indent=1), encoding="utf-8")
    rows = [json.loads(l) for l in (FULL / "judge_main.jsonl").open(encoding="utf-8")] if (FULL / "judge_main.jsonl").exists() else []
    idx = {}
    with (RUNS / "judge_main.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            kind, c, t = r["key"].split("|")
            if c in HIDDEN:
                idx.setdefault((kind, c, t), len([1 for k in idx if k[0] == kind and k[1] == c]) + 1)
                r = dict(r, key=f"{kind}|{c}|#{idx[(kind, c, t)]}"); r.pop("raw_tail", None)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (RUNS / "luna_visible.jsonl").open("w", encoding="utf-8") as f:
        for r in lm:
            if r["clip"] in HIDDEN:
                r = dict(clip=r["clip"], attempt=r["attempt"], ok=r["ok"], at=r["at"], usage=r.get("usage"), s=r.get("s"), note="아직 사람 라벨이 없는 영상이라 답을 저장소에 넣지 않음")
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"build": build, "luna": luna, "plan": plan, "frames": frames, "call": do_call, "score": score}.get(cmd, lambda: print(__doc__))()
