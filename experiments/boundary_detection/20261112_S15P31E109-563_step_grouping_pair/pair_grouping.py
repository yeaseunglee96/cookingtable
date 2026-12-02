"""마디 3-2(S15P31E109-563): 단계 묶기 둘째 시험. 이웃한 두 구간의 대표 사진을 함께 주고 "같은 단계인가"를 바로 묻는다.
가지 (가) 2B(학습 전 Qwen3.5-2B, 포드의 vLLM), 가지 (나) Luna(gpt-6-luna, codex CLI). 같은 지시문 prompts/pair.txt.
채점은 마디 3-심-2의 고정 심판(../20261112_S15P31E109-563_step_judge_photo/judge_photo.py)을 고치지 않고 가져다 쓴다.

python pair_grouping.py jobs        216개 짝 질문 목록과 사진을 만든다(모델 호출 없음)
python pair_grouping.py podprep     포드 입력(사진 tar, jobs.json, 코드)을 볼륨에 올린다
python pair_grouping.py fetch2b     포드가 볼륨에 쓴 2B 답을 받는다
python pair_grouping.py luna        가지 (나): 짝마다 Luna 1회(실패 시 1회 재시도), 동시 3개, 끝난 짝은 건너뜀
python pair_grouping.py build       두 가지의 답으로 묶기를 만든다(모델 호출 없음)
python pair_grouping.py plan        채점 질문 목록과 새로 부를 수(이전 답 재사용 뒤)만 센다
python pair_grouping.py frames      필요한 사진만 원본 영상에서 뽑는다(judge_photo.extract_frames 그대로)
python pair_grouping.py call        Opus 심판 호출(끝난 질문은 건너뜀)
python pair_grouping.py score       results.json, results.md 수치, 저장소용 runs/ 사본(모델 호출 없음)

정의와 규칙은 PREREG.md. 입력·전체 답은 저장소 밖 LOCAL 폴더(같은 내용을 Runpod 볼륨 s15p31e109-563-step-grouping-pair/에도 둠).
"""
import collections as CC, concurrent.futures as cf, hashlib, io, json, os, pathlib, random, re, sys, tarfile, threading, time

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-563_step_grouping_first"))
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-563_step_judge_photo"))
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-563_step_judge"))
import judge_photo as JP     # noqa: E402  고정 심판
import judge_steps as J      # noqa: E402  사람 라벨 읽기, n_steps, mean, boot_ci
import step_grouping as SG   # noqa: E402  3-1의 25구간 읽기(ga_segments), Luna 호출(luna_call)

WS = J.WS
LOCAL = pathlib.Path(os.environ.get("S563_32_LOCAL", WS / "local-data" / "s563_step_grouping_pair"))
FULL = LOCAL / "runs"; FULL.mkdir(parents=True, exist_ok=True)
RUNS = ME / "runs"; RUNS.mkdir(exist_ok=True)
VOL_DIR = "s15p31e109-563-step-grouping-pair/"
CLIPS = sorted(JP.CLIPS)
HIDDEN = SG.HIDDEN
N = JP.N
SEED = 20261112
MIN_STEP = 6               # 이 초 미만 단계는 앞 단계에 넣는다(맨 앞이면 뒤에)
MAX_OPUS = 600             # Opus 새 호출 상한
MAX_LUNA = 240             # Luna 호출 상한(재시도 포함)
LUNA_WORKERS = 3
DEADLINE = "2026-11-12 05:30"
WORKERS = 4
PROMPT = (ME / "prompts" / "pair.txt").read_text(encoding="utf-8")
PROMPT_SHA = hashlib.sha256(PROMPT.encode("utf-8")).hexdigest()
Q2B_MODEL, Q2B_REV = "Qwen/Qwen3.5-2B", "15852e8c16360a2fea060d615a32b45270f8a8fc"
FIRST = ME.parent / "20261112_S15P31E109-563_step_grouping_first"


# ---------------- 짝 질문 ----------------
def segments():
    return SG.ga_segments()   # {clip: [dict(seg, a, b, t, obj)]} 25구간, 시간 순(3-1과 같은 입력)


def pair_jobs():
    S = segments(); out = []
    for c in CLIPS:
        s = S[c]
        for i in range(len(s) - 1):
            out.append(dict(clip=c, i=i, t1=s[i]["t"], t2=s[i + 1]["t"], cut=s[i + 1]["a"]))
    return out


def jobs():
    J2 = pair_jobs()
    SG.JP_extract([("F", j["clip"], t) for j in J2 for t in (j["t1"], j["t2"])])
    (FULL / "jobs.json").write_text(json.dumps(dict(prompt=PROMPT, prompt_sha256=PROMPT_SHA, jobs=J2), ensure_ascii=False, indent=1), encoding="utf-8")
    print("짝 질문", len(J2), "영상", len({j["clip"] for j in J2}), "사진", len({(j["clip"], t) for j in J2 for t in (j["t1"], j["t2"])}))


def parse(text):
    """{"same_step": "yes"|"no"} → 'yes'/'no'. 예/아니오로 읽히지 않으면 None(묶기에서는 '아니오'로 본다, PREREG 3절)."""
    for m in re.finditer(r"\{[^{}]*\}", text or "", re.S):
        try:
            v = json.loads(m.group(0)).get("same_step")
        except Exception:
            continue
        v = str(v).strip().lower()
        if v in ("yes", "no"):
            return v
    m = re.search(r'"same_step"\s*:\s*"(yes|no)"', (text or "").lower())
    return m.group(1) if m else None


# ---------------- 포드(2B) ----------------
def s3():
    import boto3, winreg
    from botocore.config import Config

    def env(n):
        v = os.environ.get(n)
        if v:
            return v
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, n)[0]
    return boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=env("RUNPOD_S3_ACCESS_KEY"),
                        aws_secret_access_key=env("RUNPOD_S3_SECRET_KEY"), config=Config(retries={"max_attempts": 5}))


def podprep():
    J2 = json.loads((FULL / "jobs.json").read_text(encoding="utf-8"))
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for c, t in sorted({(j["clip"], t) for j in J2["jobs"] for t in (j["t1"], j["t2"])}):
            tf.add(str(JP.frame_path(c, t)), arcname=f"frames/{c}/{t:03d}.jpg")
    cl = s3(); B = "f1fzlowvs2"
    cl.put_object(Bucket=B, Key=VOL_DIR + "frames.tar", Body=buf.getvalue())
    cl.put_object(Bucket=B, Key=VOL_DIR + "code/jobs.json", Body=json.dumps(J2, ensure_ascii=False).encode("utf-8"))
    for f in ("read_pair.py", "start.sh"):
        cl.put_object(Bucket=B, Key=VOL_DIR + "code/" + f, Body=(ME / "pod" / f).read_bytes())
    print("올림: frames.tar", len(buf.getvalue()), "바이트, code/jobs.json, code/read_pair.py, code/start.sh")


def fetch2b():
    cl = s3(); B = "f1fzlowvs2"; d = LOCAL / "pod"; d.mkdir(exist_ok=True)
    r = cl.list_objects_v2(Bucket=B, Prefix=VOL_DIR)
    for o in r.get("Contents", []):
        k = o["Key"][len(VOL_DIR):]
        if k.startswith(("out/", "logs/")) or k in ("boot.log", "DONE"):
            p = d / k; p.parent.mkdir(parents=True, exist_ok=True); cl.download_file(B, o["Key"], str(p)); print("받음", k, o["Size"])


def answers_2b():
    f = LOCAL / "pod" / "out" / "pair_2b.jsonl"
    A = {}
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l); A[(r["clip"], r["i"])] = parse(r["text"])
    return A


# ---------------- Luna ----------------
def luna():
    J2 = pair_jobs()
    out = FULL / "luna_pair.jsonl"
    lock = threading.Lock()
    rows = [json.loads(l) for l in out.open(encoding="utf-8")] if out.exists() else []
    tries = CC.Counter((r["clip"], r["i"]) for r in rows); ok = {(r["clip"], r["i"]) for r in rows if r["ok"]}
    state = dict(used=len(rows))
    todo = [j for j in J2 if (j["clip"], j["i"]) not in ok and tries[(j["clip"], j["i"])] < 2]
    print("짝", len(J2), "남음", len(todo), "지금까지 호출", state["used"], flush=True)

    def one(j):
        k = (j["clip"], j["i"])
        for _ in range(2 - tries[k]):
            with lock:
                if state["used"] >= MAX_LUNA or time.strftime("%Y-%m-%d %H:%M") >= DEADLINE:
                    print("Luna 상한 또는 마감 시각. 멈춤", flush=True); return
                state["used"] += 1
            text, meta = SG.luna_call([JP.frame_path(j["clip"], j["t1"]), JP.frame_path(j["clip"], j["t2"])], PROMPT)
            ans = parse(text)
            row = dict(clip=j["clip"], i=j["i"], t1=j["t1"], t2=j["t2"], ok=ans is not None, answer=ans, text=text, at=time.strftime("%Y-%m-%d %H:%M:%S"),
                       prompt_sha256=PROMPT_SHA, **meta)
            with lock:
                with out.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(j["clip"], j["i"], ans or "실패", meta.get("s"), "초", flush=True)
            if ans is not None:
                return
            err = (meta.get("err") or "").lower()
            if any(w in err for w in ("limit", "usage", "rate", "429")):
                print("사용 한도로 보임. 10분 기다림", flush=True); time.sleep(600)

    with cf.ThreadPoolExecutor(LUNA_WORKERS) as ex:
        list(ex.map(one, todo))
    rows = [json.loads(l) for l in out.open(encoding="utf-8")]
    print("Luna 호출", len(rows), "성공 짝", len({(r["clip"], r["i"]) for r in rows if r["ok"]}), "/", len(J2))


def answers_luna():
    f = FULL / "luna_pair.jsonl"; A = {}
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            if r["ok"] or (r["clip"], r["i"]) not in A:
                A[(r["clip"], r["i"])] = r["answer"]
    return A


# ---------------- 묶기 ----------------
def group_from_answers(segs, ans):
    """PREREG 3절. segs: 25구간, ans: 짝 i(구간 i와 i+1)의 답 'yes'/'no'/None. None은 '아니오'(경계).
    1) 예면 합치고 아니오면 구간 i+1의 시작에 경계. 2) 6초 미만 단계는 앞 단계에 넣는다. 맨 앞 단계가 6초 미만이면 뒤 단계와 합친다(6초 이상이 될 때까지)."""
    cuts = [segs[i + 1]["a"] for i in range(len(segs) - 1) if ans.get(i) != "yes"]
    e = [0] + cuts + [N]
    st = [[a, b] for a, b in zip(e, e[1:])]
    out = []
    for a, b in st:
        if out and (b - a) < MIN_STEP:
            out[-1][1] = b
        else:
            out.append([a, b])
    while len(out) > 1 and out[0][1] - out[0][0] < MIN_STEP:
        out[0][1] = out[1][1]; del out[1]
    return [[float(a), float(b), "x"] for a, b in out]


def build():
    S = segments(); A2, AL = answers_2b(), answers_luna()
    out = {}
    for c in CLIPS:
        d = {}
        for name, A in (("pair2b", A2), ("pairluna", AL)):
            ans = {i: A.get((c, i)) for i in range(24)}
            if all(v is None for v in ans.values()) and not any((c, i) in A for i in range(24)):
                continue   # 그 가지의 답이 없는 영상(포드·Luna를 못 돌림)
            d[name] = group_from_answers(S[c], ans)
            d[name + "_answers"] = ans
        out[c] = d
    (FULL / "groupings.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("단계 수", {c: {k: len(v) for k, v in out[c].items() if not k.endswith("_answers")} for c in CLIPS})


# ---------------- 채점 ----------------
def groupings():
    G = json.loads((FULL / "groupings.json").read_text(encoding="utf-8"))
    return {c: {"@" + k: v for k, v in G[c].items() if not k.endswith("_answers")} for c in CLIPS}


def all_items():
    L = JP.labelings()
    human = {k: v for k, v in JP.items_for(L, capped=False).items() if not k[1].startswith("@")}
    M = groupings()
    model = {(c, w): {"B": JP.boundaries(stg), "W": JP.within_points(stg)} for c in CLIPS for w, stg in M[c].items()}
    return L, M, human, model


def old_answers():
    """같은 (영상, 사진 시점) 질문의 이전 답: 3-심-2 첫 판정(runs/main.jsonl)과 3-1의 새 답(저장소 runs/judge_main.jsonl 중 번호로 바꾸지 않은 6편 +
    저장소 밖 전체 기록 local-data/s563_step_grouping_first/runs/judge_main.jsonl). 다시 묻기(repeat)는 쓰지 않는다."""
    A = dict(JP.load_answers("main"))
    for f in (SG.FULL / "judge_main.jsonl", FIRST / "runs" / "judge_main.jsonl"):
        if f.exists():
            for l in f.open(encoding="utf-8"):
                r = json.loads(l)
                if r.get("ok") and "#" not in r["key"]:
                    A.setdefault(r["key"], r["answer"])
    return A


def new_answers():
    f = FULL / "judge_main.jsonl"; A = {}
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            if r.get("ok"):
                A[r["key"]] = r["answer"]
    return A


def plan_new():
    L, M, human, model = all_items()
    old = old_answers()
    q = JP.questions(model); new = [k for k in q if k not in old]
    capped = len(new) > MAX_OPUS
    if capped:
        model = SG.cap_items(model); q = JP.questions(model); new = [k for k in q if k not in old]
        if len(new) > MAX_OPUS:
            raise SystemExit("표본 규칙을 적용해도 상한을 넘는다")
    return L, M, human, model, q, new, capped


def plan():
    L, M, human, model, q, new, capped = plan_new()
    out = dict(capped=capped, n_questions_model=len(q), n_reused=len(q) - len(new), n_new=len(new), by_kind_new=dict(CC.Counter(k[0] for k in new)),
               per_grouping={f"{c}|{w}": dict(B=len(d["B"]), W=len(d["W"]), steps=len(M[c][w])) for (c, w), d in sorted(model.items())},
               new_questions_sha256=hashlib.sha256("\n".join(new).encode()).hexdigest())
    (FULL / "plan.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "per_grouping"}, ensure_ascii=False, indent=1))


def calls_used():
    f = FULL / "judge_main.jsonl"
    return sum(1 for _ in f.open(encoding="utf-8")) if f.exists() else 0


def frames():
    _, _, _, _, _, new, _ = plan_new()
    JP.extract_frames(new)


def do_call():
    _, _, _, _, _, new, _ = plan_new()
    out = FULL / "judge_main.jsonl"
    todo = [k for k in new if k not in set(new_answers())]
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
            if calls_used() >= MAX_OPUS:
                stop.set(); print("호출 상한 도달. 멈춤", flush=True); return
        c, ts = JP.times_of(k)
        prompt = JP.P["boundary" if k[0] == "B" else "within"]
        text, meta = JP.opus([JP.frame_path(c, t) for t in ts], prompt)
        ans = JP.parse(text)
        row = dict(key=k, mode="main", ok=ans is not None, answer=ans, at=time.strftime("%Y-%m-%d %H:%M:%S"),
                   prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(), **meta)
        if ans is None:
            row["raw_tail"] = (text or "")[-200:]
        with lock:
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(k.split("|")[0], k.split("|")[1], ans or "실패", meta.get("s"), "초", flush=True)
        if ans is None and any(w in (meta.get("err") or "").lower() for w in ("limit", "usage", "rate", "429", "overloaded")):
            if not pause.is_set():
                pause.set(); print("사용 한도로 보임. 10분 기다림", flush=True); time.sleep(600); pause.clear()

    with cf.ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, todo))
    print("성공", len(set(new_answers()) & set(new)), "/", len(new), "누적 새 호출", calls_used())


def ci(pc):
    return J.boot_ci(pc, random.Random(SEED))


def pair_stats():
    """두 가지의 짝 답 통계: '아니오' 비율(읽지 못함은 따로 셈), 두 모델의 답이 같은 비율(둘 다 읽힌 짝만, 그리고 읽지 못함을 아니오로 본 전체)."""
    A2, AL = answers_2b(), answers_luna()
    keys = [(j["clip"], j["i"]) for j in pair_jobs()]
    def st(A):
        got = [k for k in keys if k in A]
        v = [A[k] for k in got]
        return dict(n_pairs=len(keys), n_answered_rows=len(got), yes=v.count("yes"), no=v.count("no"), unreadable=sum(x is None for x in v),
                    no_rate_incl_unreadable=round((v.count("no") + sum(x is None for x in v)) / len(got), 4) if got else None,
                    no_rate_readable=round(v.count("no") / (v.count("yes") + v.count("no")), 4) if (v.count("yes") + v.count("no")) else None,
                    per_clip_no_rate={c: round(sum((A.get((c, i)) or "no") == "no" for i in range(24)) / 24, 4)
                                      for c in CLIPS if any((c, i) in A for i in range(24))})
    both = [k for k in keys if A2.get(k) in ("yes", "no") and AL.get(k) in ("yes", "no")]
    allk = [k for k in keys if k in A2 and k in AL]
    agree = dict(n_both_readable=len(both), same=sum(A2[k] == AL[k] for k in both),
                 rate=round(sum(A2[k] == AL[k] for k in both) / len(both), 4) if both else None,
                 n_all=len(allk), same_unreadable_as_no=sum((A2[k] or "no") == (AL[k] or "no") for k in allk),
                 rate_unreadable_as_no=round(sum((A2[k] or "no") == (AL[k] or "no") for k in allk) / len(allk), 4) if allk else None,
                 table=dict(CC.Counter(f"2b:{A2[k] or 'unreadable'}|luna:{AL[k] or 'unreadable'}" for k in allk)))
    return {"pair2b": st(A2), "pairluna": st(AL), "agreement": agree}


def score():
    L, M, human, model, q, new, capped = plan_new()
    A = old_answers(); A.update(new_answers())
    missing = [k for k in q if k not in A]
    if missing:
        raise SystemExit(f"답이 없는 질문 {len(missing)}개. 일부 답으로 결과를 내지 않는다(PREREG 6절)")
    items = dict(human); items.update(model)
    rows = JP.rate_rows(items, A)
    hum_steps = {c: J.mean([J.n_steps(L[c][w]) for w in L[c] if not w.startswith("@")]) for c in CLIPS}
    kinds = ["human"] + sorted({w[1:] for c in CLIPS for w in M[c]})
    res = dict(run_at=time.strftime("%Y-%m-%d %H:%M:%S"), judge_model=JP.MODEL, judge_effort=JP.EFFORT, clips=CLIPS, capped=capped,
               n_questions_model=len(q), n_reused=len(q) - len(new), n_new=len(new), prompt_sha256=PROMPT_SHA,
               branch_clips={k: sorted(c for c in CLIPS if "@" + k in M[c]) for k in kinds if k != "human"})
    S = {}
    for kind in kinds:
        d = {}
        for m in ("boundary", "within"):
            pc = JP.per_clip(rows, kind, m)
            R = [r for r in rows if r["kind"] == kind and r["metric"] == m]
            d[m] = dict(mean_clip=round(J.mean(pc.values()), 4) if pc else None, ci95=ci(pc) if pc else None, yes=sum(r["yes"] for r in R),
                        n=sum(r["n"] for r in R), unsure=sum(r["unsure"] for r in R), n_clip=len(pc), per_clip={c: round(v, 4) for c, v in sorted(pc.items())})
        if kind == "human":
            d["steps"] = dict(mean=round(J.mean(hum_steps.values()), 3), per_clip={c: round(v, 2) for c, v in hum_steps.items()})
        else:
            sc = {c: J.n_steps(M[c]["@" + kind]) for c in CLIPS if "@" + kind in M[c]}
            ratio = {c: sc[c] / hum_steps[c] for c in sc}
            d["steps"] = dict(mean=round(J.mean(sc.values()), 3), per_clip=sc, ratio_mean_clip=round(J.mean(ratio.values()), 4), ratio_ci95=ci(ratio),
                              ratio_per_clip={c: round(v, 3) for c, v in ratio.items()},
                              ratio_of_means=round(J.mean(sc.values()) / J.mean([hum_steps[c] for c in sc]), 4))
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
    res["pair_answers"] = pair_stats()
    first = json.loads((FIRST / "results.json").read_text(encoding="utf-8"))["summary"]["main"]
    res["node_3_1"] = {k: dict(boundary=first[k]["boundary"]["mean_clip"], within=first[k]["within"]["mean_clip"],
                               steps_ratio=first[k]["steps"].get("ratio_mean_clip")) for k in first}
    meta = [json.loads(l) for l in (FULL / "judge_main.jsonl").open(encoding="utf-8")] if (FULL / "judge_main.jsonl").exists() else []
    res["opus_calls"] = dict(total=len(meta), ok=sum(m.get("ok", False) for m in meta), first=min((m["at"] for m in meta), default=None),
                             last=max((m["at"] for m in meta), default=None), cost_usd_reported=round(sum(m.get("cost_usd") or 0 for m in meta), 2),
                             models=sorted({x for m in meta for x in (m.get("models") or [])}))
    lm = [json.loads(l) for l in (FULL / "luna_pair.jsonl").open(encoding="utf-8")] if (FULL / "luna_pair.jsonl").exists() else []
    tok = CC.Counter()
    for r in lm:
        for k, v in (r.get("usage") or {}).items():
            if isinstance(v, (int, float)):
                tok[k] += v
    res["luna_calls"] = dict(total=len(lm), ok=sum(r["ok"] for r in lm), first=min((r["at"] for r in lm), default=None),
                             last=max((r["at"] for r in lm), default=None), usage_sum=dict(tok), sec_median=sorted(r["s"] for r in lm)[len(lm) // 2] if lm else None)
    sf = LOCAL / "pod" / "out" / "summary.json"
    res["pod_2b"] = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else None
    res["answers_new"] = dict(CC.Counter(f"{k[0]}:{v}" for k, v in new_answers().items()))
    (ME / "results.json").write_text(json.dumps(dict(summary=res, rows=[r for r in rows]), ensure_ascii=False, indent=1), encoding="utf-8")
    export_repo_runs(M)
    print(json.dumps({k: v for k, v in res.items() if k not in ("pair_answers",)}, ensure_ascii=False, indent=1)[:7000])
    print(json.dumps(res["pair_answers"], ensure_ascii=False, indent=1)[:3000])


def export_repo_runs(M):
    """저장소용 사본. HIDDEN 3편은 짝 답·묶기 경계 시각을 넣지 않고, 판정 기록의 시각은 번호로 바꾼다."""
    vis = {c: M[c] for c in CLIPS if c not in HIDDEN}
    (RUNS / "groupings_visible.json").write_text(json.dumps(vis, ensure_ascii=False, indent=1), encoding="utf-8")
    for src, dst in ((LOCAL / "pod" / "out" / "pair_2b.jsonl", "pair_2b_visible.jsonl"), (FULL / "luna_pair.jsonl", "pair_luna_visible.jsonl")):
        if not src.exists():
            continue
        with (RUNS / dst).open("w", encoding="utf-8") as f:
            for l in src.open(encoding="utf-8"):
                r = json.loads(l)
                if r["clip"] in HIDDEN:
                    r = {k: r[k] for k in ("clip", "i", "ok", "at", "usage", "s", "in_tokens", "out_tokens") if k in r}
                    r["answer"] = parse(json.loads(l).get("text")); r["note"] = "아직 사람 라벨이 없는 영상: 사진 시각과 답 글을 넣지 않음"
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    rows = [json.loads(l) for l in (FULL / "judge_main.jsonl").open(encoding="utf-8")] if (FULL / "judge_main.jsonl").exists() else []
    idx = {}
    with (RUNS / "judge_main.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            kind, c, t = r["key"].split("|")
            if c in HIDDEN:
                idx.setdefault((kind, c, t), len([1 for k in idx if k[0] == kind and k[1] == c]) + 1)
                r = dict(r, key=f"{kind}|{c}|#{idx[(kind, c, t)]}"); r.pop("raw_tail", None)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def selftest():
    """만든 예시 자료로 묶기 규칙만 시험한다(모델 답·사람 라벨을 보지 않음)."""
    segs = [dict(a=a, b=b) for a, b in zip([0, 3, 10, 30, 33, 60, 100, 104], [3, 10, 30, 33, 60, 100, 104, 180])]
    assert group_from_answers(segs, {i: "yes" for i in range(7)}) == [[0.0, 180.0, "x"]]
    g = group_from_answers(segs, {i: "no" for i in range(7)})
    # 단계 [0,3] [3,10] [10,30] [30,33] [33,60] [60,100] [100,104] [104,180] → 3초짜리는 앞에: [0,3]은 맨 앞이라 뒤와 합침 → [0,10]
    assert g == [[0.0, 10.0, "x"], [10.0, 33.0, "x"], [33.0, 60.0, "x"], [60.0, 104.0, "x"], [104.0, 180.0, "x"]], g
    g = group_from_answers(segs, {0: "yes", 1: None, 2: "yes", 3: "no", 4: "yes", 5: "yes", 6: "no"})
    assert g == [[0.0, 10.0, "x"], [10.0, 33.0, "x"], [33.0, 104.0, "x"], [104.0, 180.0, "x"]], g
    assert parse('{"same_step": "yes"}') == "yes" and parse(' ok {"same_step":"No"} ') == "no" and parse("yes") is None and parse("") is None
    print("selftest 통과")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"jobs": jobs, "podprep": podprep, "fetch2b": fetch2b, "luna": luna, "build": build, "plan": plan, "frames": frames, "call": do_call,
     "score": score, "selftest": selftest}.get(cmd, lambda: print(__doc__))()
