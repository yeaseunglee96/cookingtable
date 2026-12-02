"""마디 3-3(S15P31E109-563): 단계 묶기 셋째 시험. 새로 묻지 않고, 마디 3-2에서 받은 216짝의 두 모델(2B, Luna) 답을 합친다.
가지 (가) 둘 다: 2B와 Luna가 모두 "같은 단계가 아니다"라고 한 짝만 경계. 가지 (나) 하나라도: 둘 중 하나라도 "아니다"면 경계.
묶기 규칙(6초 미만 단계 합치기)은 3-2의 pair_grouping.group_from_answers를 그대로 쓴다.
채점은 마디 3-심-2의 고정 심판(../20261112_S15P31E109-563_step_judge_photo/judge_photo.py)을 고치지 않고 가져다 쓴다.

python combine_grouping.py selftest    합치는 규칙만 만든 예시로 시험(모델 답·사람 라벨을 보지 않음)
python combine_grouping.py build       두 가지의 묶기를 만들고 경계 짝 수를 센다(모델 호출 없음)
python combine_grouping.py plan        채점 질문 목록과 새로 부를 수(이전 답 재사용 뒤)만 센다
python combine_grouping.py frames      필요한 사진만 원본 영상에서 뽑는다(judge_photo.extract_frames 그대로)
python combine_grouping.py call        Opus 심판 호출(끝난 질문은 건너뜀)
python combine_grouping.py score       results.json과 저장소용 runs/ 사본(모델 호출 없음)

정의와 규칙은 PREREG.md. 전체 기록은 저장소 밖 LOCAL 폴더(같은 내용을 Runpod 볼륨 s15p31e109-563-step-grouping-combine/에도 둠).
"""
import collections as CC, concurrent.futures as cf, hashlib, json, os, pathlib, random, sys, threading, time

ME = pathlib.Path(__file__).resolve().parent
PAIR = ME.parent / "20261112_S15P31E109-563_step_grouping_pair"
FIRST = ME.parent / "20261112_S15P31E109-563_step_grouping_first"
sys.path.insert(0, str(PAIR))
import pair_grouping as PG   # noqa: E402  3-2: 짝 목록, 두 모델 답 읽기, 묶기 규칙, 이전 심판 답
JP, J, SG = PG.JP, PG.J, PG.SG   # 고정 심판, 사람 라벨·n_steps·boot_ci, 3-1 도구

WS = J.WS
LOCAL = pathlib.Path(os.environ.get("S563_33_LOCAL", WS / "local-data" / "s563_step_grouping_combine"))
FULL = LOCAL / "runs"; FULL.mkdir(parents=True, exist_ok=True)
RUNS = ME / "runs"; RUNS.mkdir(exist_ok=True)
VOL_DIR = "s15p31e109-563-step-grouping-combine/"
CLIPS = PG.CLIPS
HIDDEN = PG.HIDDEN
SEED = 20261112
MAX_OPUS = 200             # Opus 새 호출 상한
DEADLINE = "2026-11-12 05:30"
WORKERS = 4
BRANCHES = ("both", "any")  # (가) 둘 다, (나) 하나라도
EXPECTED_CUT_PAIRS = {"both": 31, "any": 96}   # 장부에 적힌 짝 수(실제 수와 다르면 다르다고 적고 실제 수로 진행)


# ---------------- 합치기 ----------------
def combine(a2, al, how):
    """짝 하나의 두 답('yes'/'no'/None)을 합친다. None(읽지 못함)은 3-2 규칙대로 '아니오'로 본다.
    both: 둘 다 아니오면 'no'(경계), 아니면 'yes'. any: 하나라도 아니오면 'no', 아니면 'yes'."""
    n2, nl = (a2 or "no") == "no", (al or "no") == "no"
    cut = (n2 and nl) if how == "both" else (n2 or nl)
    return "no" if cut else "yes"


def answers():
    A2, AL = PG.answers_2b(), PG.answers_luna()
    keys = [(j["clip"], j["i"]) for j in PG.pair_jobs()]
    miss = [k for k in keys if k not in A2 or k not in AL]
    if miss:
        raise SystemExit(f"두 모델 답이 다 있지 않은 짝 {len(miss)}개. 일부 답으로 묶지 않는다(PREREG 2절)")
    return A2, AL, keys


def build():
    A2, AL, keys = answers()
    S = PG.segments(); out = {}; cut_pairs = {}
    for how in BRANCHES:
        cut_pairs[how] = sum(combine(A2[k], AL[k], how) == "no" for k in keys)
    for c in CLIPS:
        d = {}
        for how in BRANCHES:
            ans = {i: combine(A2[(c, i)], AL[(c, i)], how) for i in range(24)}
            d[how] = PG.group_from_answers(S[c], ans)
            d[how + "_answers"] = ans
        out[c] = d
    (FULL / "groupings.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    chk = {how: dict(expected=EXPECTED_CUT_PAIRS[how], actual=cut_pairs[how], same=EXPECTED_CUT_PAIRS[how] == cut_pairs[how]) for how in BRANCHES}
    unread = dict(two_b=sum(A2[k] is None for k in keys), luna=sum(AL[k] is None for k in keys))
    info = dict(n_pairs=len(keys), cut_pairs=chk, unreadable=unread,
                steps={c: {how: len(out[c][how]) for how in BRANCHES} for c in CLIPS})
    (FULL / "build.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k != "steps"}, ensure_ascii=False))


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
    """같은 (영상, 사진 시점) 질문의 이전 답: 3-2가 모은 것(3-심-2 첫 판정 + 3-1 새 답) + 3-2의 새 답
    (저장소 밖 전체 기록 local-data/s563_step_grouping_pair/runs/judge_main.jsonl과 저장소 사본 중 번호로 바꾸지 않은 것).
    다시 묻기(repeat)는 쓰지 않는다."""
    A = dict(PG.old_answers())
    for f in (PG.FULL / "judge_main.jsonl", PAIR / "runs" / "judge_main.jsonl"):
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


def score():
    L, M, human, model, q, new, capped = plan_new()
    A = old_answers(); A.update(new_answers())
    missing = [k for k in q if k not in A]
    if missing:
        raise SystemExit(f"답이 없는 질문 {len(missing)}개. 일부 답으로 결과를 내지 않는다(PREREG 4절)")
    items = dict(human); items.update(model)
    rows = JP.rate_rows(items, A)
    hum_steps = {c: J.mean([J.n_steps(L[c][w]) for w in L[c] if not w.startswith("@")]) for c in CLIPS}
    build_info = json.loads((FULL / "build.json").read_text(encoding="utf-8"))
    res = dict(run_at=time.strftime("%Y-%m-%d %H:%M:%S"), judge_model=JP.MODEL, judge_effort=JP.EFFORT, clips=CLIPS, capped=capped,
               n_questions_model=len(q), n_reused=len(q) - len(new), n_new=len(new), build=build_info)
    S = {}
    for kind in ("human",) + BRANCHES:
        d = {}
        for m in ("boundary", "within"):
            pc = JP.per_clip(rows, kind, m)
            R = [r for r in rows if r["kind"] == kind and r["metric"] == m]
            d[m] = dict(mean_clip=round(J.mean(pc.values()), 4) if pc else None, ci95=ci(pc) if pc else None, yes=sum(r["yes"] for r in R),
                        n=sum(r["n"] for r in R), unsure=sum(r["unsure"] for r in R), n_clip=len(pc), per_clip={c: round(v, 4) for c, v in sorted(pc.items())})
        if kind == "human":
            d["steps"] = dict(mean=round(J.mean(hum_steps.values()), 3), per_clip={c: round(v, 2) for c, v in hum_steps.items()})
        else:
            sc = {c: J.n_steps(M[c]["@" + kind]) for c in CLIPS}
            ratio = {c: sc[c] / hum_steps[c] for c in sc}
            d["steps"] = dict(mean=round(J.mean(sc.values()), 3), per_clip=sc, ratio_mean_clip=round(J.mean(ratio.values()), 4), ratio_ci95=ci(ratio),
                              ratio_per_clip={c: round(v, 3) for c, v in ratio.items()},
                              ratio_of_means=round(J.mean(sc.values()) / J.mean([hum_steps[c] for c in sc]), 4))
            d["no_boundary_clips"] = sorted(c for c in CLIPS if not JP.boundaries(M[c]["@" + kind]))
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
    first = json.loads((FIRST / "results.json").read_text(encoding="utf-8"))["summary"]["main"]
    pair = json.loads((PAIR / "results.json").read_text(encoding="utf-8"))["summary"]["main"]
    pick = lambda T: {k: dict(boundary=T[k]["boundary"]["mean_clip"], within=T[k]["within"]["mean_clip"],
                               steps_ratio=T[k]["steps"].get("ratio_mean_clip")) for k in T}
    res["node_3_1"], res["node_3_2"] = pick(first), pick(pair)
    meta = [json.loads(l) for l in (FULL / "judge_main.jsonl").open(encoding="utf-8")] if (FULL / "judge_main.jsonl").exists() else []
    res["opus_calls"] = dict(total=len(meta), ok=sum(m.get("ok", False) for m in meta), first=min((m["at"] for m in meta), default=None),
                             last=max((m["at"] for m in meta), default=None), cost_usd_reported=round(sum(m.get("cost_usd") or 0 for m in meta), 2),
                             models=sorted({x for m in meta for x in (m.get("models") or [])}))
    res["answers_new"] = dict(CC.Counter(f"{k[0]}:{v}" for k, v in new_answers().items()))
    (ME / "results.json").write_text(json.dumps(dict(summary=res, rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    export_repo_runs(M)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:9000])


def export_repo_runs(M):
    """저장소용 사본. HIDDEN 3편은 묶기 경계 시각을 넣지 않고(합친 짝 답의 예/아니오만), 판정 기록의 시각은 번호로 바꾼다."""
    G = json.loads((FULL / "groupings.json").read_text(encoding="utf-8"))
    vis = {}
    for c in CLIPS:
        if c in HIDDEN:
            vis[c] = {k: v for k, v in G[c].items() if k.endswith("_answers")}
            vis[c]["note"] = "아직 사람 라벨이 없는 영상: 묶기 경계 시각을 넣지 않음(짝 번호별 합친 답만)"
        else:
            vis[c] = G[c]
    (RUNS / "groupings_visible.json").write_text(json.dumps(vis, ensure_ascii=False, indent=1), encoding="utf-8")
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
    """만든 예시로 합치는 규칙만 시험한다(모델 답·사람 라벨을 보지 않음)."""
    T = [("yes", "yes"), ("yes", "no"), ("no", "yes"), ("no", "no"), (None, "yes"), (None, "no"), ("yes", None), (None, None)]
    assert [combine(a, b, "both") for a, b in T] == ["yes", "yes", "yes", "no", "yes", "no", "yes", "no"]
    assert [combine(a, b, "any") for a, b in T] == ["yes", "no", "no", "no", "no", "no", "no", "no"]
    segs = [dict(a=a, b=b) for a, b in zip([0, 3, 10, 30, 33, 60, 100, 104], [3, 10, 30, 33, 60, 100, 104, 180])]
    a2 = {0: "no", 1: "no", 2: "yes", 3: "no", 4: "yes", 5: "no", 6: "no"}
    al = {0: "yes", 1: "no", 2: "yes", 3: "yes", 4: "yes", 5: "no", 6: "yes"}
    g = PG.group_from_answers(segs, {i: combine(a2[i], al[i], "both") for i in range(7)})
    assert g == [[0.0, 10.0, "x"], [10.0, 100.0, "x"], [100.0, 180.0, "x"]], g
    g = PG.group_from_answers(segs, {i: combine(a2[i], al[i], "any") for i in range(7)})
    # 경계 3,10,33,100,104 → [100,104]는 4초라 앞 단계에, 맨 앞 [0,3]은 뒤와 합침
    assert g == [[0.0, 10.0, "x"], [10.0, 33.0, "x"], [33.0, 104.0, "x"], [104.0, 180.0, "x"]], g
    print("selftest 통과")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"build": build, "plan": plan, "frames": frames, "call": do_call, "score": score, "selftest": selftest}.get(cmd, lambda: print(__doc__))()
