"""마디 1-심-3: 교차 확인 판 2 만들기. 정의는 PREREG.md. 2B는 새로 돌리지 않는다.

WORK(저장소 밖, 환경 변수, 기본 local-data/judgev2_work). 아래는 볼륨 f1fzlowvs2에서 받은 그대로의 경로다.
  s15p31e109-564-lock2errors/rows.json, errors_full.json   새 24클립 구간·이름·판 1 답·기준 목록(마디 1-사-2)
  s15p31e109-564-lock2/clips/<sha256>.mp4                   새 24클립 영상(사진을 뽑고 나면 지운다)
  s15p31e109-564-locked/out/segments.json, frames1s.tar      조정용 35클립 구간과 1초 사진(640x360)
  s15p31e109-564-ingfix-seq/out/runs/{locked,ek11}/r1/       마디 1-바의 2B 답(후보 nc, 기준선 bl)
  s15p31e109-ek2b/ek_frames.tar                              공개 1인칭 11편의 1초 사진(448x252)
  prior_v1/*.jsonl                                           앞 마디들의 판 1 Opus 답(35클립·11편 판 1 값을 같은 표본에서 다시 세는 데만)

python judge2.py prep      사진 준비: 24클립 1초 사진(1280) 뽑기, tar 풀기 → WORK/frames/<ds>/<clip>/<초:05d>.jpg
python judge2.py hands     (handvenv의 mediapipe로) 구간마다 손이 보이는 초 → WORK/hands.json
python judge2.py plan      물을 일 목록과 호출 수(답은 열지 않는다)
python judge2.py call A    단계 A: 24클립 후보 답 + 틀린 이름(판 1·판 2 두 가지)
python judge2.py call D    단계 D: 고른 가지로 24클립 기준선, 35클립 표본, 11편
python judge2.py score     results.json, results.md(이름 글자 없음), WORK/results_full.json(이름 있음)
"""
import base64, collections as CC, json, math, os, pathlib, random, re, subprocess, sys, tarfile, threading, time
from concurrent.futures import ThreadPoolExecutor

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
WS = BD.parents[2]
WORK = pathlib.Path(os.environ.get("WORK", WS / "local-data/judgev2_work"))
JUD = WORK / "judge"; JUD.mkdir(parents=True, exist_ok=True)
FR = WORK / "frames"
FJ = BD / "20261111_S15P31E109-564_fixed_judges/prompts"
SYS = (FJ / "system.txt").read_text(encoding="utf-8").strip()
VER1 = (FJ / "verify.txt").read_text(encoding="utf-8").strip()
assert VER1.startswith("This is one frame from a first-person cooking video.")
PR = json.loads((ME / "prompts.json").read_text(encoding="utf-8"))
VER_B = PR["v2b_verify"]; VER_A = PR["v2a_verify"]
assert VER_B == VER1.replace("from a first-person cooking video.", "from a cooking video.", 1)   # 1-사-2 call_after.py VER3와 같은 글자
CAP = int(os.environ.get("OPUS_BUDGET", "3000"))
SEED = 20261112
N35 = 500        # 35클립에서 뽑는 구간 수(PREREG 5절)
NWRONG = 150     # 틀린 이름을 묻는 구간 수(PREREG 4절 ②)
NAGREE = 200     # 판 1이 맞다고 한 구간에서 뽑는 수(PREREG 4절 ③)
LOCK = threading.Lock()

sys.path.insert(0, str(BD / "20261112_S15P31E109-564_ingredient_fix"))
os.environ.setdefault("TEMP", str(WORK))
_saved = os.environ.get("WORK"); os.environ["WORK"] = str(WORK / "_sl")
import score_locked as S  # noqa: E402  parse_obj, toks, canon, verdict, rows_of 만 쓴다
if _saved is None:
    os.environ.pop("WORK")
else:
    os.environ["WORK"] = _saved


def rep(a, b):
    return (a + b - 1) // 2


def three(a, b):
    """(가) 구간을 셋으로 나눈 각 칸의 가운데 초. 겹치면 하나만 쓴다."""
    out = []
    for k in range(3):
        t = a + ((2 * k + 1) * (b - a)) // 6
        if t not in out:
            out.append(t)
    return out


def shown(nm, branch):
    if nm != "none":
        return nm
    return "nothing (nothing is being worked on in this segment)" if branch == "v2a" else "nothing (the hands are not handling anything)"


# ---------- 자료 ----------
def lock2_sel():
    return {c["clip"]: c for c in json.loads((BD / "20261112_S15P31E109-564_locked2_confirm/selection.json").read_text(encoding="utf-8"))["clips"]}


def data():
    """ds → 구간 목록 [dict(ds, clip, i, a, b, nc, bl, v1nc, v1bl)]"""
    D = {}
    rows = json.loads((WORK / "s15p31e109-564-lock2errors/rows.json").read_text(encoding="utf-8"))
    seg = {}
    for r in rows:
        s = seg.setdefault((r["clip"], r["i"]), dict(ds="lock2", clip=r["clip"], i=r["i"], a=r["a"], b=r["b"]))
        s[r["arm"]] = r["name"]; s["v1" + r["arm"]] = r["v"]; s["kind" + r["arm"]] = r["kind"]
    D["lock2"] = sorted(seg.values(), key=lambda s: (s["clip"], s["i"]))
    for ds, key in (("locked35", "locked"), ("ek11", "ek11")):
        p = {}
        for arm in ("nc", "bl"):
            for r in S.rows_of(WORK / f"s15p31e109-564-ingfix-seq/out/runs/{key}/r1/pick_{arm}.jsonl"):
                s = p.setdefault((r["clip"], r["seg"]), dict(ds=ds, clip=r["clip"], i=r["seg"], a=r["a"], b=r["b"]))
                s[arm] = S.parse_obj(r["text"]) if r.get("text") else ""
        D[ds] = sorted(p.values(), key=lambda s: (s["clip"], s["i"]))
    return D


def sample35(D):
    return sorted(random.Random(SEED).sample(D["locked35"], N35), key=lambda s: (s["clip"], s["i"]))


def wrong_jobs(D):
    """② 24클립 후보 답이 재료인 구간에서 150개를 뽑고, 그 클립 기준 목록(1-사-2에서 Opus가 사진 8장으로 만든 것)에서
    후보 이름과 낱말이 겹치지 않는 재료 하나를 고른다."""
    ref = json.loads((WORK / "s15p31e109-564-lock2errors/errors_full.json").read_text(encoding="utf-8"))["ref"]
    rng = random.Random(SEED)
    pool = [s for s in D["lock2"] if s.get("kindnc") == "ingredient"]
    out = []
    for s in rng.sample(pool, len(pool)):
        mine = S.canon(S.toks(s["nc"]))
        cand = sorted(x for x in ref.get(s["clip"], []) if not (S.canon(S.toks(x)) & mine))
        if cand:
            out.append(dict(s, wrong=rng.choice(cand)))
        if len(out) == NWRONG:
            break
    return out


def agree_set(D):
    yes = [s for s in D["lock2"] if s["v1nc"] == "yes"]
    return sorted(random.Random(SEED + 1).sample(yes, NAGREE), key=lambda s: (s["clip"], s["i"]))


# ---------- 사진 ----------
def fpath(ds, c, t):
    return FR / ds / c / f"{t:05d}.jpg"


def do_prep():
    import cv2
    from PIL import Image
    D = data(); sel = lock2_sel()
    need = CC.defaultdict(set)
    for s in D["lock2"]:
        need[s["clip"]] |= set(range(s["a"], s["b"]))
    for c, ts in sorted(need.items()):
        todo = sorted(t for t in ts if not fpath("lock2", c, t).exists())
        if not todo:
            continue
        cap = cv2.VideoCapture(str(WORK / "s15p31e109-564-lock2/clips" / f"{sel[c]['clip_sha256']}.mp4"))
        fps = cap.get(cv2.CAP_PROP_FPS)
        for t in todo:   # prep_lock2.py frames()와 같은 식: 초 t의 사진은 영상 시각 t+0.5초, 긴 변 1280(원본이 작으면 원본), LANCZOS, 품질 90
            cap.set(cv2.CAP_PROP_POS_FRAMES, round((t + 0.5) * fps))
            ok, fr = cap.read()
            assert ok, (c, t)
            im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
            r = min(1.0, 1280 / max(im.size))
            p = fpath("lock2", c, t); p.parent.mkdir(parents=True, exist_ok=True)
            (im if r == 1.0 else im.resize((round(im.width * r / 2) * 2, round(im.height * r / 2) * 2), Image.LANCZOS)).save(p, quality=90)
        cap.release(); print(c, len(todo), flush=True)
    for ds, tarp, strip in (("locked35", "s15p31e109-564-locked/frames1s.tar", "frames1s/"), ("ek11", "s15p31e109-ek2b/ek_frames.tar", "")):
        want = {s["clip"] for s in D[ds]}
        with tarfile.open(WORK / tarp) as tf:
            for m in tf:
                if not m.isfile() or not m.name.endswith(".jpg"):
                    continue
                rel = m.name[len(strip):] if m.name.startswith(strip) else m.name
                c, f = rel.split("/")[-2:]
                if c in want and not (FR / ds / c / f).exists():
                    (FR / ds / c).mkdir(parents=True, exist_ok=True); (FR / ds / c / f).write_bytes(tf.extractfile(m).read())
        print(ds, "풀기 끝", flush=True)


def do_hands():
    """handvenv(mediapipe 0.10.21)로 돌린다. 규칙(PREREG 3절): 구간의 모든 초 사진에서 MediaPipe Hands(static_image_mode=True,
    max_num_hands=2, model_complexity=1, min_detection_confidence=0.5)가 손을 하나라도 찾은 초 가운데 구간 가운데 초 rep(a,b)에 가장 가까운 초
    (같으면 앞선 초). 하나도 없으면 rep(a,b)."""
    import cv2
    import mediapipe as mp
    D = data(); out_p = WORK / "hands.json"
    out = json.loads(out_p.read_text(encoding="utf-8")) if out_p.exists() else {}
    det = mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2, model_complexity=1, min_detection_confidence=0.5)
    segs = D["lock2"] + sample35(D) + D["ek11"]
    for n, s in enumerate(segs):
        k = f"{s['ds']}|{s['clip']}|{s['i']}"
        if k in out:
            continue
        hit = []
        for t in range(s["a"], s["b"]):
            p = fpath(s["ds"], s["clip"], t)
            if not p.exists():
                continue
            im = cv2.imread(str(p))
            if max(im.shape[:2]) > 640:
                r = 640 / max(im.shape[:2]); im = cv2.resize(im, (round(im.shape[1] * r), round(im.shape[0] * r)), interpolation=cv2.INTER_AREA)
            res = det.process(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
            if res.multi_hand_landmarks:
                hit.append(t)
        c0 = rep(s["a"], s["b"])
        t = min(hit, key=lambda x: (abs(x - c0), x)) if hit else c0
        out[k] = dict(t=t, hand=bool(hit), n_hand_secs=len(hit), secs=s["b"] - s["a"])
        if n % 100 == 0:
            out_p.write_text(json.dumps(out), encoding="utf-8"); print(n, len(segs), flush=True)
    out_p.write_text(json.dumps(out), encoding="utf-8")
    print("끝", len(out), "손 찾은 구간", sum(v["hand"] for v in out.values()))


# ---------- 물을 일 ----------
def hands():
    return json.loads((WORK / "hands.json").read_text(encoding="utf-8"))


def job(branch, s, nm, tag):
    """key = (판, 자료, 클립, 구간, 이름). tag는 집계용이며 key에 넣지 않는다(같은 질문은 한 번만 부른다)."""
    return (branch, s["ds"], s["clip"], s["i"], nm), s, tag


def stage_jobs(stage, D, branch_d=None):
    J = {}
    def add(branch, s, nm, tag):
        if nm in ("", "other"):
            return
        k, s_, _ = job(branch, s, nm, tag); J.setdefault(k, (s_, set()))[1].add(tag)
    if stage == "A":
        for br in ("v2a", "v2b"):
            for s in D["lock2"]:
                add(br, s, s["nc"], "lock2_nc")
        for w in wrong_jobs(D):
            for br in ("v1", "v2a", "v2b"):
                add(br, w, w["wrong"], "wrong")
    else:
        br = branch_d
        for s in D["lock2"]:
            add(br, s, s["nc"], "lock2_nc"); add(br, s, s["bl"], "lock2_bl")
        for s in sample35(D):
            add(br, s, s["nc"], "locked35_nc"); add(br, s, s["bl"], "locked35_bl")
        for s in D["ek11"]:
            add(br, s, s["nc"], "ek11_nc"); add(br, s, s["bl"], "ek11_bl")
    return J


def build(key, s):
    br, ds, c, i, nm = key
    if br == "v1":
        return [fpath(ds, c, rep(s["a"], s["b"]))], VER1.format(name=shown(nm, "v1"))
    if br == "v2b":
        t = hands()[f"{ds}|{c}|{i}"]["t"]
        return [fpath(ds, c, t)], VER_B.format(name=shown(nm, "v2b"))
    ts = three(s["a"], s["b"])
    return [fpath(ds, c, t) for t in ts], VER_A.format(n=len(ts), name=shown(nm, "v2a"))


def opus(paths, prompt):
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg = {"type": "user", "message": {"role": "user", "content": content + [{"type": "text", "text": prompt}]}}
    r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--effort", "medium", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                        "--system-prompt", SYS, "--tools", "", "--setting-sources", "", "--no-session-persistence"],
                       input=json.dumps(msg) + "\n", text=True, encoding="utf-8", errors="replace", capture_output=True, cwd=str(JUD), shell=True)
    res = None
    for line in (r.stdout or "").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") == "result":
            res = e
    ok = bool(res and not res.get("is_error"))
    meta = dict(ok=ok, rc=r.returncode, cost_usd=(res or {}).get("total_cost_usd"), model=list(((res or {}).get("modelUsage") or {}).keys()),
                err="" if ok else (json.dumps(res)[:300] if res else (r.stderr or "")[-300:]))
    return ((res or {}).get("result") or "") if ok else "", meta


ANS = JUD / "verify.jsonl"; LOG = JUD / "calls.log"


def used():
    return len(S.rows_of(LOG))


def answers():
    out = {}
    for r in S.rows_of(ANS):
        v = S.verdict(r.get("text"))
        if v:
            out[tuple(r["key"])] = v
    return out


def do_call(stage):
    D = data()
    br = None
    if stage == "D":
        br = json.loads((JUD / "chosen.json").read_text(encoding="utf-8"))["branch"]
    J = stage_jobs(stage, D, br)
    for attempt in range(2):   # 판정을 읽지 못한 줄은 한 번 더 부른다
        have = answers()
        todo = [(k, s) for k, (s, _) in J.items() if k not in have]
        print("단계", stage, "attempt", attempt, "전체", len(J), "남음", len(todo), "지금까지 호출", used(), flush=True)

        def one(ks):
            k, s = ks
            with LOCK:
                if used() >= CAP:
                    return
                with LOG.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(dict(key=list(k), at=time.strftime("%H:%M:%S"))) + "\n")
            paths, prompt = build(k, s)
            t0 = time.time(); text, meta = opus(paths, prompt)
            with LOCK, ANS.open("a", encoding="utf-8") as f:
                f.write(json.dumps(dict(key=list(k), text=text, s=round(time.time() - t0, 1), **meta), ensure_ascii=False) + "\n")
        with ThreadPoolExecutor(int(os.environ.get("WORKERS", "6"))) as ex:
            list(ex.map(one, todo))
    print("끝, 호출", used())


def do_plan():
    D = data()
    print({ds: len(v) for ds, v in D.items()})
    A = stage_jobs("A", D); Dj = stage_jobs("D", D, "v2a")
    print("단계 A 호출", len(A), CC.Counter(k[0] for k in A))
    print("단계 D 호출(한 가지)", len(Dj), CC.Counter(t for _, ts in Dj.values() for t in ts))
    print("틀린 이름 구간", len(wrong_jobs(D)), "③ 표본", len(agree_set(D)), "35클립 표본", len(sample35(D)))
    miss = 0
    for k, (s, _) in list(A.items()) + list(Dj.items()):
        if k[0] == "v2b" and not (WORK / "hands.json").exists():
            continue
        miss += sum(not pathlib.Path(p).exists() for p in build(k, s)[0])
    print("없는 사진", miss)


# ---------- 채점 ----------
def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((c - h) / d, 3), round((c + h) / d, 3)]


def tally(vs):
    c = CC.Counter(vs); n = len(vs)
    return dict(n=n, yes=c["yes"], no=c["no"], unsure=c["unsure"], blank=n - c["yes"] - c["no"] - c["unsure"],
                yes_rate=round(c["yes"] / n, 3) if n else None, unsure_rate=round(c["unsure"] / n, 3) if n else None,
                yes_ci95=wilson(c["yes"], n), unsure_ci95=wilson(c["unsure"], n))


def prior_v1():
    """앞 마디들의 판 1 답(같은 지시문·같은 1280 대표 사진). key = (opus, clip, i, name)."""
    out = {}
    for p in sorted((WORK / "prior_v1").glob("*.jsonl")):
        for r in S.rows_of(p):
            v = S.verdict(r.get("text"))
            if v and len(r["key"]) == 4:
                out[tuple(r["key"])] = v
    return out


def do_score():
    if (ME / "results.json").exists():
        sys.exit("results.json이 이미 있다. 채점은 한 번만 한다")
    D = data(); V = answers(); H = hands(); P1 = prior_v1()
    g = lambda br, s, nm: "" if nm in ("", "other") else V.get((br, s["ds"], s["clip"], s["i"], nm), "")
    R = dict(definition="PREREG.md", calls=dict(log=used(), answered=len(V)))
    # ① 24클립 후보 답
    R["c1_unsure_lock2_nc"] = {br: tally([g(br, s, s["nc"]) for s in D["lock2"]]) for br in ("v2a", "v2b")}
    R["c1_unsure_lock2_nc"]["v1"] = tally([s["v1nc"] for s in D["lock2"]])
    # ② 틀린 이름
    W = wrong_jobs(D)
    R["c2_wrong_yes"] = {br: tally([g(br, w, w["wrong"]) for w in W]) for br in ("v1", "v2a", "v2b")}
    # ③ 판 1 맞다 200구간
    A = agree_set(D)
    R["c3_agree_on_v1_yes"] = {br: tally([g(br, s, s["nc"]) for s in A]) for br in ("v2a", "v2b")}
    crit = {}
    for br in ("v2a", "v2b"):
        c1 = R["c1_unsure_lock2_nc"][br]["unsure_rate"]; c2 = R["c2_wrong_yes"][br]["yes_rate"]; c3 = R["c3_agree_on_v1_yes"][br]["yes_rate"]
        crit[br] = dict(c1_unsure_lt_015=c1 is not None and c1 < 0.15, c2_wrong_yes_lt_010=c2 is not None and c2 < 0.10,
                        c3_agree_ge_090=c3 is not None and c3 >= 0.90)
        crit[br]["usable"] = all(crit[br].values())
    ok = [br for br in crit if crit[br]["usable"]]
    chosen = min(ok, key=lambda b: R["c1_unsure_lock2_nc"][b]["unsure_rate"]) if ok else None
    R["criteria"] = crit; R["chosen"] = chosen
    R["chosen_for_extras"] = json.loads((JUD / "chosen.json").read_text(encoding="utf-8")) if (JUD / "chosen.json").exists() else None
    # 함께 적을 것
    br = (R["chosen_for_extras"] or {}).get("branch")
    ex = {}
    if br:
        for ds, segs in (("lock2", D["lock2"]), ("locked35", sample35(D)), ("ek11", D["ek11"])):
            for arm in ("nc", "bl"):
                v2 = tally([g(br, s, s[arm]) for s in segs])
                if ds == "lock2":
                    v1 = tally([s["v1" + arm] for s in segs])
                else:
                    v1 = tally([P1.get(("opus", s["clip"], s["i"], s[arm]), "") if s[arm] not in ("", "other") else "" for s in segs])
                ex[f"{ds}_{arm}"] = dict(v2=v2, v1_same_segments=v1)
            n = len(segs)
            ex[f"{ds}_diff_nc_minus_bl"] = dict(v2=round((ex[f"{ds}_nc"]["v2"]["yes"] - ex[f"{ds}_bl"]["v2"]["yes"]) / n, 3),
                                                v1=round((ex[f"{ds}_nc"]["v1_same_segments"]["yes"] - ex[f"{ds}_bl"]["v1_same_segments"]["yes"]) / n, 3))
    R["extras"] = ex
    # 사진 고르기 기록
    hs = [H[f"{s['ds']}|{s['clip']}|{s['i']}"] for s in D["lock2"]]
    R["hands_lock2"] = dict(segments=len(hs), hand_found=sum(h["hand"] for h in hs))
    for ds, segs in (("locked35", sample35(D)), ("ek11", D["ek11"])):
        hs = [H[f"{s['ds']}|{s['clip']}|{s['i']}"] for s in segs]
        R[f"hands_{ds}"] = dict(segments=len(hs), hand_found=sum(h["hand"] for h in hs))
    # 판단 불가가 어떻게 바뀌었나(24클립 후보, 판 1 → 판 2)
    R["transition_lock2_nc"] = {b: dict(CC.Counter(f"{s['v1nc'] or '-'}→{g(b, s, s['nc']) or '-'}" for s in D["lock2"])) for b in ("v2a", "v2b")}
    calls = S.rows_of(ANS)
    R["usage"] = dict(calls=len(calls), ok=sum(1 for r in calls if r.get("ok")), cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2),
                      models=sorted({m for r in calls for m in (r.get("model") or [])}))
    R["scored_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ME / "results.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    full = dict(R, wrong=[dict(clip=w["clip"], i=w["i"], name=w["nc"], wrong=w["wrong"], **{b: g(b, w, w["wrong"]) for b in ("v1", "v2a", "v2b")}) for w in W])
    (WORK / "results_full.json").write_text(json.dumps(full, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: R[k] for k in ("criteria", "chosen")}, ensure_ascii=False, indent=1))


def do_choose():
    """단계 A가 끝난 뒤 ①②③만 세어 가지를 고른다(PREREG 6절). 둘 다 못 지키면 ①이 낮은 가지로 함께 적을 것을 잰다."""
    D = data(); V = answers()
    g = lambda br, s, nm: "" if nm in ("", "other") else V.get((br, s["ds"], s["clip"], s["i"], nm), "")
    W = wrong_jobs(D); A = agree_set(D); out = {}
    for br in ("v2a", "v2b"):
        c1 = tally([g(br, s, s["nc"]) for s in D["lock2"]])["unsure_rate"]
        c2 = tally([g(br, w, w["wrong"]) for w in W])["yes_rate"]
        c3 = tally([g(br, s, s["nc"]) for s in A])["yes_rate"]
        out[br] = dict(c1=c1, c2=c2, c3=c3, usable=c1 < 0.15 and c2 < 0.10 and c3 >= 0.90)
    ok = [b for b in out if out[b]["usable"]]
    branch = min(ok or list(out), key=lambda b: out[b]["c1"])
    res = dict(branch=branch, usable=bool(ok), stage_a=out, at=time.strftime("%H:%M:%S"))
    (JUD / "chosen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"prep": do_prep, "hands": do_hands, "plan": do_plan, "score": do_score, "choose": do_choose}.get(cmd, lambda: do_call(sys.argv[2]))()
