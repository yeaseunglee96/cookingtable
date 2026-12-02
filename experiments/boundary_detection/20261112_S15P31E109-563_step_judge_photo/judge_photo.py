"""마디 3-심-2(S15P31E109-563): 큰 모델(Opus)이 사진을 직접 보고 답하는 두 질문으로 단계 묶기를 재는 자.

python judge_photo.py plan            질문 목록과 호출 수만 센다(모델 호출 없음, 답을 보지 않음). runs/plan.json
python judge_photo.py frames          필요한 시점의 사진만 원본 영상에서 뽑는다(저장소 밖 FRAMES 폴더)
python judge_photo.py call main       Opus에 질문(끝난 질문은 건너뜀). runs/main.jsonl
python judge_photo.py call repeat     무작위 60건을 사진 순서를 뒤집어 한 번 더. runs/repeat.jsonl
python judge_photo.py score           results.json, results.md (모델 호출 없음)

정의는 PREREG.md. 사람 라벨은 앞 마디(3-심) 폴더의 label_sources.csv와 judge_steps.py로 커밋에서 읽고 저장소에 복사하지 않는다.
기록(runs/*.jsonl)에는 라벨 글자를 남기지 않는다(영상, 시각, 답만).
"""
import base64, collections as CC, concurrent.futures as cf, hashlib, json, os, pathlib, random, re, subprocess, sys, threading, time

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "20261112_S15P31E109-563_step_judge"))
import judge_steps as J  # noqa: E402  사람 라벨 읽기(load_label, stages, is_blank), GROUP, boot_ci, mean

REPO = J.REPO; WS = J.WS
RUNS = ME / "runs"; RUNS.mkdir(exist_ok=True)
VID = pathlib.Path(os.environ.get("S563_VIDEO_DIR", WS / "S15P31E109" / "video" / "ek100_review"))   # 원본 1280x720 영상(저장소 밖 작업 폴더의 LFS 실파일)
FRAMES = pathlib.Path(os.environ.get("S563_FRAMES", WS / "local-data" / "s563_photo_frames"))       # 뽑은 사진(저장소에 넣지 않음)
P = {k: (ME / "prompts" / f"{k}.txt").read_text(encoding="utf-8") for k in ("system", "boundary", "boundary_reversed", "within", "within_reversed")}

N = 180
OFF_B = (-6, -2, 2, 6)          # 경계 질문 사진 시점(초)
MIN_STAGE = 20                  # 단계 안 질문: 이 초 이상인 단계만
CAP_B, CAP_W = 12, 8            # 호출이 많을 때만: (영상, 묶기)당 경계·단계 최대 수
SEED, MAX_CALLS, N_REPEAT = 20261112, 900, 60
MODEL, EFFORT = "claude-opus-5-5", "medium"
DEADLINE = "2026-11-12 05:30"
WORKERS = 4

# 사진을 얻을 수 있는 영상(원본 1280x720, LFS 포인터의 sha256과 같은 실파일이 이 PC에 있는 것). PREREG.md 1절.
CLIPS = {
    "P02_109_s120": "98a444efcfb1", "P07_10_s1290": "5c6e04d4d1e5", "P15_02_s105": "86a1732e0c28",
    "P22_05_s510": "c1936c8b557a", "P27_103_s810": "543b4bb60789", "P28_04_s15": "ae28076ea83f",
    "P30_05_s375": "2be1eb9398ad", "P37_101_s705": "cf99b4357fe3", "P37_102_s225": "1b972ed2481b",
}


# ---------------- 묶기와 질문 ----------------
def labelings():
    """{clip: {묶기 이름: [[a, b, 이름 또는 '']]}}. 사람은 라벨러별, 대조는 whole·ten."""
    L = CC.defaultdict(dict)
    for r in J.sources():
        if r["clip"] in CLIPS:
            L[r["clip"]][r["labeler"]] = J.stages(J.load_label(r))
    for c in L:
        L[c]["@whole"] = [[0.0, float(N), "x"]]
        L[c]["@ten"] = [[float(s), float(min(N, s + J.CTRL_STEP)), "x"] for s in range(0, N, J.CTRL_STEP)]
    return L


def boundaries(stg):
    """내용 있는 단계끼리 바뀌는 시각(앞 단계 끝)을 반올림한 초. 사진 시점이 0~179초 안에 들어오는 것만."""
    out = []
    for x, y in zip(stg, stg[1:]):
        if J.is_blank(x[2]) or J.is_blank(y[2]):
            continue
        tau = int(round(x[1]))
        if tau + OFF_B[0] >= 0 and tau + OFF_B[-1] <= N - 1:
            out.append(tau)
    return sorted(set(out))


def within_points(stg):
    """내용 있는 20초 이상 단계마다 (25% 지점, 75% 지점)을 반올림한 초."""
    out = []
    for a, b, k in stg:
        if J.is_blank(k) or b - a < MIN_STAGE:
            continue
        out.append((int(round(a + .25 * (b - a))), min(N - 1, int(round(a + .75 * (b - a))))))
    return sorted(set(out))


def items_for(L, capped):
    """{(clip, 묶기): {"B": [tau...], "W": [(t1, t2)...]}}. capped이면 묶기마다 경계 12·단계 8개로 고르게 뽑는다."""
    out = {}
    for c in sorted(L):
        for w in L[c]:
            b, wp = boundaries(L[c][w]), within_points(L[c][w])
            if capped:
                rb = random.Random(f"{SEED}|{c}|{w}|B"); rw = random.Random(f"{SEED}|{c}|{w}|W")
                b = sorted(rb.sample(b, CAP_B)) if len(b) > CAP_B else b
                wp = sorted(rw.sample(wp, CAP_W)) if len(wp) > CAP_W else wp
            out[(c, w)] = {"B": b, "W": wp}
    return out


def qkey(kind, c, t):
    return f"{kind}|{c}|{t}" if kind == "B" else f"{kind}|{c}|{t[0]}-{t[1]}"


def questions(items):
    """같은 (영상, 시점 묶음)은 한 번만. 반환: 정렬된 질문 키 목록."""
    qs = set()
    for (c, w), d in items.items():
        qs |= {qkey("B", c, t) for t in d["B"]} | {qkey("W", c, t) for t in d["W"]}
    return sorted(qs)


def plan_items():
    L = labelings()
    full = items_for(L, capped=False); q = questions(full)
    capped = len(q) + N_REPEAT > MAX_CALLS
    items = items_for(L, capped=True) if capped else full
    q = questions(items)
    if len(q) + N_REPEAT > MAX_CALLS:
        raise SystemExit(f"표본 규칙을 적용해도 {len(q)}+{N_REPEAT}회로 상한 {MAX_CALLS}회를 넘는다. PREREG.md에 더 줄이는 규칙을 먼저 적을 것")
    return L, items, q, capped


def repeat_set(q):
    return sorted(random.Random(SEED).sample(q, min(N_REPEAT, len(q))))


def times_of(key):
    kind, c, t = key.split("|")
    if kind == "B":
        tau = int(t); return c, [tau + o for o in OFF_B]
    a, b = t.split("-"); return c, [int(a), int(b)]


# ---------------- 사진 ----------------
def frame_path(c, t):
    return FRAMES / c / f"{t:03d}.jpg"


def extract_frames(q):
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    need = sorted({(c, t) for k in q for c, ts in [times_of(k)] for t in ts})
    for c in sorted({c for c, _ in need}):
        h = hashlib.sha256((VID / f"{c}.mp4").read_bytes()).hexdigest()
        assert h.startswith(CLIPS[c]), (c, h[:12])
    made = 0
    for c, t in need:
        p = frame_path(c, t)
        if p.exists():
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(VID / f"{c}.mp4"), "-frames:v", "1", "-q:v", "2", "-y", str(p)], check=True)
        made += 1
    from PIL import Image
    sizes = CC.Counter(Image.open(frame_path(c, t)).size for c, t in need)
    print("필요한 사진", len(need), "새로 뽑음", made, "크기", dict(sizes))


# ---------------- Opus ----------------
def opus(paths, prompt):
    content = []
    for i, p in enumerate(paths):
        content.append({"type": "text", "text": f"사진 {i + 1}"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(p.read_bytes()).decode()}})
    content.append({"type": "text", "text": prompt})
    msg = {"type": "user", "message": {"role": "user", "content": content}}
    args = ["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--system-prompt", P["system"].strip(), "--tools", "", "--setting-sources", "", "--no-session-persistence"]
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "s563_lean_cwd"; cwd.mkdir(exist_ok=True)
    t0 = time.time()
    try:
        r = subprocess.run(args, input=json.dumps(msg) + "\n", text=True, encoding="utf-8", capture_output=True, cwd=cwd, timeout=900)
    except subprocess.TimeoutExpired:
        return "", dict(rc=-1, err="timeout", s=round(time.time() - t0, 1))
    res = None
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    meta = dict(rc=r.returncode, s=round(time.time() - t0, 1))
    if not res or res.get("is_error"):
        meta["err"] = (json.dumps(res, ensure_ascii=False)[:400] if res else (r.stdout + r.stderr)[-400:])
        return "", meta
    meta.update(cost_usd=res.get("total_cost_usd"), models=list((res.get("modelUsage") or {}).keys()), usage=res.get("usage"))
    return res.get("result") or "", meta


def parse(text):
    m = re.search(r"\{.*?\}", text or "", re.S)
    if not m:
        return None
    try:
        a = json.loads(m.group(0)).get("answer")
    except (json.JSONDecodeError, AttributeError):
        return None
    a = (a or "").strip()
    return {"예": "yes", "아니오": "no", "판단 불가": "unsure", "판단불가": "unsure"}.get(a)


def calls_used():
    return sum(sum(1 for _ in f.open(encoding="utf-8")) for f in RUNS.glob("*.jsonl") if f.stem in ("main", "repeat"))


def do_call(mode):
    _, _, q, _ = plan_items()
    todo_keys = q if mode == "main" else repeat_set(q)
    out = RUNS / f"{mode}.jsonl"
    done = {json.loads(l)["key"] for l in out.open(encoding="utf-8") if json.loads(l).get("ok")} if out.exists() else set()
    todo = [k for k in todo_keys if k not in done]
    print(mode, "전체", len(todo_keys), "남음", len(todo), flush=True)
    lock = threading.Lock(); pause = threading.Event(); stop = threading.Event()

    def one(k):
        if stop.is_set():
            return
        while pause.is_set():
            time.sleep(30)
        with lock:
            if time.strftime("%Y-%m-%d %H:%M") >= DEADLINE:
                stop.set(); print("마감 시각", DEADLINE, "지남. 멈춤", flush=True); return
            if calls_used() >= MAX_CALLS:
                stop.set(); print("호출 상한", MAX_CALLS, "도달. 멈춤", flush=True); return
        c, ts = times_of(k); kind = k[0]
        paths = [frame_path(c, t) for t in ts]
        rev = mode == "repeat"
        if rev:
            paths = paths[::-1]
        prompt = P[("boundary" if kind == "B" else "within") + ("_reversed" if rev else "")]
        text, meta = opus(paths, prompt)
        ans = parse(text)
        row = dict(key=k, mode=mode, ok=ans is not None, answer=ans, at=time.strftime("%Y-%m-%d %H:%M:%S"),
                   prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(), **meta)
        if ans is None:
            row["raw_tail"] = (text or "")[-200:]
        with lock:
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(k, ans or "실패", meta.get("s"), "초", flush=True)
        if ans is None:
            err = (meta.get("err") or "").lower()
            if any(w in err for w in ("limit", "usage", "rate", "429", "overloaded")):
                if not pause.is_set():
                    pause.set(); print("사용 한도로 보임. 10분 기다림", flush=True); time.sleep(600); pause.clear()

    with cf.ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(one, todo))
    n_ok = sum(1 for l in out.open(encoding="utf-8") if json.loads(l).get("ok")) if out.exists() else 0
    print(mode, "성공 줄", n_ok, "/", len(todo_keys), "누적 호출", calls_used())


def load_answers(mode):
    f = RUNS / f"{mode}.jsonl"; A = {}
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            if r.get("ok"):
                A[r["key"]] = r["answer"]
    return A


# ---------------- 채점 ----------------
def rate_rows(items, A):
    """(영상, 묶기)마다 경계 맞음·단계 안 같음의 분자/분모와 판단 불가 수."""
    rows = []
    for (c, w), d in sorted(items.items()):
        kind = "human" if not w.startswith("@") else w[1:]
        for metric, ks in (("boundary", [qkey("B", c, t) for t in d["B"]]), ("within", [qkey("W", c, t) for t in d["W"]])):
            ans = [A.get(k) for k in ks]
            n = len(ans); miss = sum(a is None for a in ans)
            rows.append(dict(clip=c, who=w, kind=kind, metric=metric, n=n, yes=sum(a == "yes" for a in ans), no=sum(a == "no" for a in ans),
                             unsure=sum(a == "unsure" for a in ans), missing=miss, rate=(sum(a == "yes" for a in ans) / n) if n else float("nan")))
    return rows


def per_clip(rows, kind, metric):
    pc = CC.defaultdict(list)
    for r in rows:
        if r["kind"] == kind and r["metric"] == metric and r["n"]:
            pc[r["clip"]].append(r["rate"])
    return {c: J.mean(v) for c, v in pc.items()}


def summ(rows, kind, metric, rng):
    pc = per_clip(rows, kind, metric)
    R = [r for r in rows if r["kind"] == kind and r["metric"] == metric]
    n = sum(r["n"] for r in R)
    if not pc:
        return dict(applicable=False, n_questions=n)
    return dict(applicable=True, mean_clip=round(J.mean(pc.values()), 4), ci95_clip=J.boot_ci(pc, rng), n_clip=len(pc),
                yes=sum(r["yes"] for r in R), n=n, unsure=sum(r["unsure"] for r in R), missing=sum(r["missing"] for r in R),
                pooled=round(sum(r["yes"] for r in R) / n, 4) if n else None, unsure_rate=round(sum(r["unsure"] for r in R) / n, 4) if n else None,
                per_clip={c: round(v, 4) for c, v in sorted(pc.items())})


def diff(rows, kind, metric, rng):
    h, x = per_clip(rows, "human", metric), per_clip(rows, kind, metric)
    pc = {c: h[c] - x[c] for c in h if c in x}
    if not pc:
        return None
    d = J.mean(pc.values()); ci = J.boot_ci(pc, rng)
    return dict(diff=round(d, 4), ci95=ci, n_clip=len(pc), meets=bool(d >= 0.15 and ci[0] > 0))


def score():
    L, items, q, capped = plan_items()
    A = load_answers("main"); R = load_answers("repeat")
    rng = random.Random(SEED)
    rows = rate_rows(items, A)
    res = dict(run_at=time.strftime("%Y-%m-%d %H:%M:%S"), model=MODEL, effort=EFFORT, clips=sorted(CLIPS), n_clips=len(L),
               excluded_clips=sorted(c for c in J.GROUP if c not in CLIPS), capped=capped, n_questions=len(q), n_answered=sum(k in A for k in q),
               labelings={c: sorted(L[c]) for c in sorted(L)})
    M = {}
    for kind in ("human", "whole", "ten"):
        M[kind] = {m: summ(rows, kind, m, rng) for m in ("boundary", "within")}
    res["main"] = M
    c5a = diff(rows, "ten", "boundary", rng); c5b = diff(rows, "whole", "within", rng)
    res["cond5"] = dict(ten_boundary=c5a, whole_within=c5b, usable=bool(c5a and c5b and c5a["meets"] and c5b["meets"]))
    # 보조: 사람 단계를 10초 단위로 잘랐을 때 전체 한 단계의 경계 맞음은 해당 없음(경계 없음), 10초 자르기의 단계 안 같음도 해당 없음(20초 이상 단계 없음)
    # 판단 불가를 예로 센 값(보조, 판정에 쓰지 않음)
    A2 = {k: ("yes" if v == "unsure" else v) for k, v in A.items()}
    rows2 = rate_rows(items, A2)
    res["aux_unsure_as_yes"] = {kind: {m: summ(rows2, kind, m, rng).get("mean_clip") for m in ("boundary", "within")} for kind in ("human", "whole", "ten")}
    # 다시 물었을 때 같은 답의 비율
    both = [k for k in R if k in A]
    res["repeat"] = dict(n=len(both), same=sum(A[k] == R[k] for k in both), rate=round(sum(A[k] == R[k] for k in both) / len(both), 4) if both else None,
                         by_kind={kd: dict(n=sum(k[0] == kd for k in both), same=sum(A[k] == R[k] for k in both if k[0] == kd)) for kd in "BW"},
                         pairs=dict(CC.Counter(f"{A[k]}->{R[k]}" for k in both)))
    res["answers"] = {kd: dict(CC.Counter(A[k] for k in q if k in A and k[0] == kd)) for kd in "BW"}
    # 7: 쓸 수 있으면 마디 3의 기준 제안(미리 정한 배수 0.8)
    if res["cond5"]["usable"]:
        hb, hw = M["human"]["boundary"]["mean_clip"], M["human"]["within"]["mean_clip"]
        res["proposal_node3"] = dict(boundary_min=round(0.8 * hb, 4), within_min=round(0.8 * hw, 4), factor=0.8,
                                     controls=dict(ten_boundary=M["ten"]["boundary"].get("mean_clip"), whole_within=M["whole"]["within"].get("mean_clip")))
    meta = [json.loads(l) for f in ("main", "repeat") if (RUNS / f"{f}.jsonl").exists() for l in (RUNS / f"{f}.jsonl").open(encoding="utf-8")]
    res["calls"] = dict(total=len(meta), ok=sum(m.get("ok", False) for m in meta), first=min((m["at"] for m in meta), default=None), last=max((m["at"] for m in meta), default=None),
                        cost_usd_reported=round(sum(m.get("cost_usd") or 0 for m in meta), 2), models=sorted({x for m in meta for x in (m.get("models") or [])}),
                        sec_median=sorted(m["s"] for m in meta)[len(meta) // 2] if meta else None)
    (ME / "results.json").write_text(json.dumps(dict(summary=res, rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1)[:8000])


def plan():
    L, items, q, capped = plan_items()
    cnt = CC.Counter(k[0] for k in q)
    per = {f"{c}|{w}": dict(B=len(d["B"]), W=len(d["W"])) for (c, w), d in sorted(items.items())}
    out = dict(clips=sorted(L), capped=capped, n_questions=len(q), by_kind=dict(cnt), repeat=N_REPEAT, planned_calls=len(q) + N_REPEAT,
               per_labeling=per, n_frames=len({(c, t) for k in q for c, ts in [times_of(k)] for t in ts}),
               questions_sha256=hashlib.sha256("\n".join(q).encode()).hexdigest(), repeat_sha256=hashlib.sha256("\n".join(repeat_set(q)).encode()).hexdigest())
    (RUNS / "plan.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "per_labeling"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "plan":
        plan()
    elif cmd == "frames":
        extract_frames(plan_items()[2])
    elif cmd == "call":
        do_call(sys.argv[2] if len(sys.argv) > 2 else "main")
    elif cmd == "score":
        score()
    else:
        print(__doc__)
