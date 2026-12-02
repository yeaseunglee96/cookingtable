"""마디 1-마 집계. 정의는 PREREG.md 4·5절. 교차 확인 식·Opus 호출은 ../20261112_S15P31E109-564_ingredient_fix/score_locked.py(1-잠-1에서 복사된 것)를 그대로 불러 쓴다.

WORK(저장소 밖, 환경 변수):
  locked/segments.json, locked/frames/1280/      (볼륨 s15p31e109-564-locked/)
  ek11/frames/1280/                              (볼륨 s15p31e109-524-ingr/frames5.tar)
  prior/{locked_judge,lora_judge,selflist_judge,svcinput_judge,ingfix_judge}/verify_opus.jsonl   (앞 마디들의 Opus 답, 다시 부르지 않음)
  prior/locked_read_ga/{list,pick_1280}.jsonl   (1-잠-1 포드 실행)
  prior/ingfix_out/{locked,ek11}/{list,pick_bl}.jsonl   (1-라 포드 실행의 기준선)
  out/runs/{locked,ek11}/{b1..,o1..}/{list,pick_bl}.jsonl, run.json   (이 마디 포드 판독, 볼륨 s15p31e109-564-rerun/out/runs/)
  judge/   (이 마디의 새 Opus 답)

python score_rerun.py fetch    볼륨에서 이 마디 판독을 받는다
python score_rerun.py status   새로 부를 교차 확인 수만 센다(답은 열지 않는다)
python score_rerun.py call     교차 확인(PREREG 5절의 순서와 줄이는 규칙). 1,500회·05:30 상한
python score_rerun.py score    results.json, results.md (judge/results_full.json에 이름이 든 상세)
python score_rerun.py sync     WORK/judge/를 볼륨 s15p31e109-564-rerun/judge/에 올린다
python score_rerun.py publish  11편 중 사람 라벨이 있는 8편의 판독만 runs/ek11/에 쓴다
"""
import collections as CC, itertools as IT, json, os, pathlib, statistics as ST, sys, time

ME = pathlib.Path(__file__).resolve().parent
FIX = ME.parent / "20261112_S15P31E109-564_ingredient_fix"
sys.path.insert(0, str(FIX))
import score_locked as S  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다

WORK = S.WORK; JUD = S.JUD; PRI = WORK / "prior"; OUT = WORK / "out/runs"
BUDGET = int(os.environ.get("OPUS_BUDGET", "1500"))
CUT = 1450   # 새 교차 확인이 이보다 많으면 줄이는 규칙(PREREG 5절)을 쓴다
MAIN = {"locked": 5, "ek11": 3}           # 조건마다 통계에 넣는 실행 수(같은 서버)
RELOAD = {"locked": 6, "ek11": 4}         # 모델을 다시 올린 뒤의 실행 번호(따로 적음)
PRIOR_RUNS = {"locked": {"P_jam1": (PRI / "locked_read_ga/list.jsonl", PRI / "locked_read_ga/pick_1280.jsonl"),
                         "P_ra": (PRI / "ingfix_out/locked/list.jsonl", PRI / "ingfix_out/locked/pick_bl.jsonl")},
              "ek11": {"P_ra": (PRI / "ingfix_out/ek11/list.jsonl", PRI / "ingfix_out/ek11/pick_bl.jsonl")}}
PRIOR_DESC = {"P_jam1": "1-잠-1 포드 zmi03b8uuzahpd(RTX 4090) 채택했던 방식", "P_ra": "1-라 포드 evhlw4cidris3d(RTX 4090) 기준선 bl"}


def ds_info(ds):
    if ds == "locked":
        SEG = S.SEGS(); clips = S.CLIPS()
        units = CC.defaultdict(list)
        for c in S.sel():
            units[c["source_key"]].append(c["clip"])
        fr = lambda c, t: WORK / "locked/frames/1280" / c / f"{t:05d}.jpg"
        return dict(SEG=SEG, clips=clips, units=dict(units), fr=fr, hidden=set(clips))
    J = json.loads((S.READ / "pod/jobs.json").read_text(encoding="utf-8"))
    clips = S.ALL11
    SEG = {c: [(j["a"], j["b"]) for j in sorted((j for j in J["jobs"] if j["clip"] == c), key=lambda j: j["seg"])] for c in clips}
    fr = lambda c, t: WORK / "ek11/frames/1280" / c / f"{t:05d}.jpg"
    return dict(SEG=SEG, clips=clips, units={c: [c] for c in clips}, fr=fr, hidden=S.HIDDEN11)


def run_ids(ds, with_prior=True):
    """이 마디 실행(있는 것만) + 앞 포드 실행. 순서: b1 o1 b2 o2 ... 재기동 b o, 앞 포드."""
    ids = []
    for n in range(1, RELOAD[ds] + 1):
        for m in "bo":
            if (OUT / ds / f"{m}{n}" / "run.json").exists():
                ids.append(f"{m}{n}")
    if with_prior:
        ids += [k for k, (a, b) in PRIOR_RUNS[ds].items() if a.exists() and b.exists()]
    return ids


def files(ds, rid):
    if rid.startswith("P_"):
        return PRIOR_RUNS[ds][rid]
    return OUT / ds / rid / "list.jsonl", OUT / ds / rid / "pick_bl.jsonl"


def load_run(ds, rid, D):
    lp, pp = files(ds, rid)
    lists = {r["clip"]: r["text"] for r in S.rows_of(lp)}
    rows = S.rows_of(pp)
    picks = {(r["clip"], r["seg"]): S.parse_obj(r["text"]) for r in rows}
    names = S.sparse_names(rows, D["SEG"], D["clips"])
    return dict(lists=lists, picks=picks, names=names)


def v_jobs_run(ds, rid, D, R=None):
    R = R or load_run(ds, rid, D); v = {}
    for c in D["clips"]:
        for i, nm in enumerate(S.seg_names(R["names"][c], D["SEG"][c])):
            if nm not in ("", "other"):
                v[(S.CHECKER, c, i, nm)] = 1
    return list(v)


def verify_cache():
    d = {}
    for p in (S.FJ / "runs/verify_opus.jsonl", S.LORA / "runs/verify_opus.jsonl", PRI / "lora_judge/verify_opus.jsonl", PRI / "selflist_judge/verify_opus.jsonl",
              PRI / "svcinput_judge/verify_opus.jsonl", PRI / "locked_judge/verify_opus.jsonl", PRI / "ingfix_judge/verify_opus.jsonl", JUD / "verify_opus.jsonl"):
        d.update(S.cached(p))
    return d


def call_order():
    """PREREG 5절: 35클립 b1 o1 … b5 o5 → 11편 b1 o1 … b3 o3 → 재기동 실행. 줄이는 규칙: 새 호출 합이 CUT을 넘으면 35클립은 실행 1·3·5만(두 조건 모두), 재기동 실행은 남는 호출이 있을 때만."""
    have = verify_cache(); order = []; need = {}
    for ds in ("locked", "ek11"):
        D = ds_info(ds)
        for rid in run_ids(ds, with_prior=False):
            js = [j for j in v_jobs_run(ds, rid, D) if j not in have]
            need[(ds, rid)] = js
    seen = set(); total = 0
    for k, js in need.items():
        for j in js:
            if j not in seen:
                seen.add(j); total += 1
    reduced = total > CUT
    main = [(ds, rid) for ds in ("locked", "ek11") for rid in run_ids(ds, False) if int(rid[1:]) <= MAIN[ds]]
    if reduced:
        main = [(ds, rid) for ds, rid in main if ds != "locked" or int(rid[1:]) in (1, 3, 5)]
    rel = [(ds, rid) for ds in ("locked", "ek11") for rid in run_ids(ds, False) if int(rid[1:]) == RELOAD[ds]]
    return main + rel, reduced, total, need


def do_status():
    order, reduced, total, need = call_order()
    out = dict(total_new_unique=total, reduced=reduced, per_run={f"{ds}/{rid}": len(js) for (ds, rid), js in need.items()})
    calls = S.rows_of(JUD / "calls.log")
    out["calls"] = dict(opus=len(calls), ok=sum(r["ok"] for r in calls), cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2))
    print(json.dumps(out, ensure_ascii=False, indent=1)); return out


def used():
    return len(S.rows_of(JUD / "calls.log"))


def do_call(workers=int(os.environ.get("WORKERS", "6"))):
    VP = JUD / "verify_opus.jsonl"
    order, reduced, total, _ = call_order()
    print("새 교차 확인(중복 뺀 합)", total, "줄이는 규칙", reduced, flush=True)
    (JUD / "call_plan.json").write_text(json.dumps(dict(order=[f"{a}/{b}" for a, b in order], reduced=reduced, total_new_unique=total), ensure_ascii=False), encoding="utf-8")
    for _ in range(2):   # 판정을 읽지 못한 줄은 한 번 더 부른다
        for ds, rid in order:
            D = ds_info(ds); SEG = D["SEG"]; fr = D["fr"]

            def bv(j, SEG=SEG, fr=fr):
                _, c, i, nm = j; a, b = SEG[c][i]
                shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
                return [fr(c, S.rep(a, b))], S.P["verify"].format(name=shown)
            have = verify_cache()
            todo = [j for j in v_jobs_run(ds, rid, D) if j not in have]
            left = BUDGET - used()
            if left <= 0:
                print("호출 상한", BUDGET, "도달: 멈춤"); return
            todo = todo[:left]
            print(ds, rid, "부를 것", len(todo), time.strftime("%H:%M:%S"), flush=True)
            if todo:
                S.run(VP, todo, bv, S.opus, lambda t: bool(S.verdict(t)), workers)
            if S.past_deadline():
                print("마감(", S.DEADLINE, ") 지남: 새 호출 멈춤"); return


# ---------- 집계 ----------
def sd(x):
    return ST.stdev(x) if len(x) > 1 else 0.0


def do_score():
    V = {k: S.verdict(r["text"]) for k, r in verify_cache().items()}
    res = dict(datasets={}, scored_at=time.strftime("%Y-%m-%d %H:%M:%S")); full = {}
    for ds in ("locked", "ek11"):
        D = ds_info(ds); clips = D["clips"]; nseg = sum(len(v) for v in D["SEG"].values())
        ids = run_ids(ds)
        RUN = {rid: load_run(ds, rid, D) for rid in ids}
        per = {}
        for rid in ids:
            miss = sum(j not in V for j in v_jobs_run(ds, rid, D, RUN[rid]))
            m = S.measure(RUN[rid]["names"], D["SEG"], clips, V, {}, {}, {c: set() for c in clips}, D["hidden"])
            rj = OUT / ds / rid / "run.json"
            rec = json.loads(rj.read_text(encoding="utf-8")) if rj.exists() else {}
            per[rid] = dict(judged=(miss == 0), missing_verdicts=miss, yes=m["total"]["yes"], segs=m["total"]["segs"],
                            yes_rate=(m["total"]["yes"] / m["total"]["segs"]) if miss == 0 else None,
                            wall_s=rec.get("wall_s"), list_wall_s=(rec.get("list") or {}).get("wall_s"), pick_wall_s=(rec.get("pick_bl") or {}).get("wall_s"),
                            prefix_cache_reset=rec.get("prefix_cache_reset"), tag=rec.get("tag"),
                            per_clip_yes={c: m["per"][c]["yes"] for c in clips})

        def same(a, b):
            la, lb = RUN[a]["lists"], RUN[b]["lists"]; pa, pb = RUN[a]["picks"], RUN[b]["picks"]
            return dict(list_same=sum(la.get(c) == lb.get(c) for c in clips), pick_same=sum(pa.get(k) == pb.get(k) for k in pb))

        def allsame(group):
            ls = sum(len({RUN[r]["lists"].get(c) for r in group}) == 1 for c in clips)
            keys = list(RUN[group[0]]["picks"])
            ps = sum(len({RUN[r]["picks"].get(k) for r in group}) == 1 for k in keys)
            return dict(list_all_same=ls, pick_all_same=ps)
        cond = {}
        for m in "bo":
            g = [f"{m}{n}" for n in range(1, MAIN[ds] + 1) if f"{m}{n}" in RUN]
            vals = [per[r]["yes_rate"] for r in g if per[r]["yes_rate"] is not None]
            pairs = {f"{a}-{b}": same(a, b) for a, b in IT.combinations(g, 2)}
            cond[m] = dict(runs=g, judged_runs=[r for r in g if per[r]["yes_rate"] is not None], yes_rates=vals,
                           mean=(ST.mean(vals) if vals else None), range=((max(vals) - min(vals)) if vals else None), sd=(sd(vals) if vals else None),
                           sd_population=(ST.pstdev(vals) if vals else None), pairs=pairs, all=allsame(g) if g else None,
                           pair_list_same_min=min((p["list_same"] for p in pairs.values()), default=None), pair_pick_same_min=min((p["pick_same"] for p in pairs.values()), default=None),
                           wall_s=[per[r]["wall_s"] for r in g])
            rr = f"{m}{RELOAD[ds]}"
            if rr in RUN:
                cond[m]["reload"] = dict(run=rr, yes_rate=per[rr]["yes_rate"], vs_runs={r: same(r, rr) for r in g}, vs_run1=same(g[0], rr) if g else None)
        cross = {}
        if "b1" in RUN and "o1" in RUN:
            cross["b1-o1"] = same("b1", "o1")
            cross["all_b_and_o"] = allsame([r for r in RUN if r[0] in "bo" and int(r[1:]) <= MAIN[ds]])
        for p in PRIOR_RUNS[ds]:
            if p in RUN:
                cross[f"{p}-b1"] = same(p, "b1") if "b1" in RUN else None
                cross[f"{p}-o1"] = same(p, "o1") if "o1" in RUN else None
        if "P_jam1" in RUN and "P_ra" in RUN:
            cross["P_jam1-P_ra"] = same("P_jam1", "P_ra")
        # 목록이 실행 사이에 바뀐 클립(이 포드 + 앞 포드 전체)에서의 맞다 수 범위
        allr = [r for r in RUN if per[r]["yes_rate"] is not None]
        changed = [c for c in clips if len({RUN[r]["lists"].get(c) for r in allr}) > 1]
        idx = {c: i + 1 for i, c in enumerate(clips)}
        lbl = (lambda c: f"#{idx[c]}") if ds == "locked" else (lambda c: c if c not in S.HIDDEN11 else "(가림)" + c[-4:])
        res["datasets"][ds] = dict(segments=nseg, clips=len(clips), runs={r: {k: v for k, v in per[r].items() if k != "per_clip_yes"} for r in ids}, conditions=cond, cross=cross,
                                   clips_list_changed_any=[lbl(c) for c in changed],
                                   per_clip_yes_changed={lbl(c): {r: per[r]["per_clip_yes"][c] for r in allr} for c in changed},
                                   prior_desc={p: PRIOR_DESC[p] for p in PRIOR_RUNS[ds] if p in RUN})
        full[ds] = {lbl(c): {r: RUN[r]["lists"].get(c) for r in ids} for c in changed}
    # 읽는 법(PREREG 6절) — 35클립 기준
    L = res["datasets"]["locked"]["conditions"]
    o, b = L.get("o"), L.get("b")
    rule = {}
    if o and o["all"] is not None:
        lists_ok = o["all"]["list_all_same"] == res["datasets"]["locked"]["clips"] and len(o["runs"]) == MAIN["locked"]
        range_ok = o["range"] is not None and len(o["yes_rates"]) >= 2 and o["range"] <= 0.005
        rule["single_lists_all_same"] = lists_ok; rule["single_range_le_0005"] = range_ok
        rule["sentence"] = "A" if (lists_ok and range_ok) else "B"
        rule["batch_sd"] = b["sd"] if b else None
        rule["three_sd_batch"] = (3 * b["sd"]) if b and b["sd"] is not None else None
        rule["single_judged_runs"] = len(o["yes_rates"])
    res["reading_rule_locked"] = rule
    E = res["datasets"]["ek11"]["conditions"]
    if E.get("o") and E["o"]["all"] is not None:
        res["reading_rule_ek11"] = dict(single_lists_all_same=E["o"]["all"]["list_all_same"] == 11, single_range=E["o"]["range"], batch_sd=E["b"]["sd"] if E.get("b") else None,
                                        three_sd_batch=(3 * E["b"]["sd"]) if E.get("b") and E["b"]["sd"] is not None else None)
    calls = S.rows_of(JUD / "calls.log")
    res["usage"] = dict(opus_calls=len(calls), opus_ok=sum(r["ok"] for r in calls), opus_cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2),
                        first=time.strftime("%H:%M:%S", time.localtime(min(r["t"] for r in calls))) if calls else None,
                        last=time.strftime("%H:%M:%S", time.localtime(max(r["t"] for r in calls))) if calls else None)
    pl = JUD / "call_plan.json"
    res["call_plan"] = json.loads(pl.read_text(encoding="utf-8")) if pl.exists() else None
    (ME / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (JUD / "results_full.json").write_text(json.dumps(dict(res, changed_list_texts=full), ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(res)


def f3(x):
    return "미완" if x is None else f"{x:.3f}"


def f4(x):
    return "미완" if x is None else f"{x:.4f}"


def write_md(res):
    M = ["# 마디 1-마 결과 (score_rerun.py가 만든 파일)", "",
         "- **교차 확인**: 한 실행의 전체 구간 가운데 Opus(`claude-opus-5-5`, medium)가 1280픽셀 구간 대표 사진 1장과 2B가 고른 이름을 보고 '맞다'고 답한 구간 수 / 구간 수. 사람 정답이 아니다.",
         "- **목록 같음**: 두 실행에서 클립의 목록 답(2B가 낸 글자 전체)이 글자 하나까지 같은 클립 수. **고르기 같음**: 고른 이름(답에서 읽은 `object`)이 같은 구간 수.",
         "- `b`=묶음(한 단계의 요청 전체를 한꺼번에), `o`=하나씩(동시 요청 1). 번호 1~5(11편은 1~3)는 같은 서버에서 차례로 돈 실행, 6(11편은 4)은 모델을 다시 올린 뒤의 실행. `P_*`는 앞 마디의 다른 포드 실행.", ""]
    for ds, title in (("locked", "35클립(구간 1,095개)"), ("ek11", "공개 요리 영상 11편(구간 275개)")):
        d = res["datasets"][ds]; nc = d["clips"]; ns = d["segments"]
        M += [f"## {title}", "", "| 조건 | 실행별 교차 확인 | 평균 | 최대−최소 | 표준편차(표본) | 실행 짝마다 목록 같음(최소) | 고르기 같음(최소) | 모두 같은 목록 / 고르기 | 한 실행 시간(초) |", "|---|---|---|---|---|---|---|---|---|"]
        for m, nm in (("b", "묶음"), ("o", "하나씩")):
            c = d["conditions"].get(m)
            if not c:
                continue
            rates = ", ".join(f"{r} {f3(d['runs'][r]['yes_rate'])}" for r in c["runs"])
            al = c["all"] or {}
            M.append(f"| {nm} | {rates} | {f4(c['mean'])} | {f4(c['range'])} | {f4(c['sd'])} | {c['pair_list_same_min']}/{nc} | {c['pair_pick_same_min']}/{ns} | {al.get('list_all_same')}/{nc} / {al.get('pick_all_same')}/{ns} | {', '.join(str(w) for w in c['wall_s'])} |")
        M += ["", "재기동(모델을 다시 올린 뒤) 실행:", ""]
        for m in "bo":
            c = d["conditions"].get(m)
            if c and c.get("reload"):
                r = c["reload"]
                M.append(f"- `{r['run']}`: 교차 확인 {f3(r['yes_rate'])}, 같은 서버 실행 1과 목록 같음 {r['vs_run1']['list_same']}/{nc}, 고르기 같음 {r['vs_run1']['pick_same']}/{ns}")
        M += ["", "조건 사이·앞 포드와의 비교(목록 같음 / 고르기 같음):", ""]
        for k, v in d["cross"].items():
            if v is None:
                continue
            if "list_all_same" in v:
                M.append(f"- {k}(이 포드의 두 조건 전체 실행): 모두 같은 목록 {v['list_all_same']}/{nc}, 고르기 {v['pick_all_same']}/{ns}")
            else:
                M.append(f"- {k}: 목록 {v['list_same']}/{nc}, 고르기 {v['pick_same']}/{ns}")
        for p, desc in d["prior_desc"].items():
            M.append(f"- `{p}` = {desc}, 교차 확인 {f3(d['runs'][p]['yes_rate'])}")
        M += ["", f"실행 사이에 목록이 한 번이라도 바뀐 클립: {', '.join(d['clips_list_changed_any']) or '없음'}", ""]
        if d["per_clip_yes_changed"]:
            rs = list(next(iter(d["per_clip_yes_changed"].values())))
            M += ["| 클립 | " + " | ".join(rs) + " |", "|---|" + "---|" * len(rs)]
            for c, v in d["per_clip_yes_changed"].items():
                M.append(f"| {c} | " + " | ".join(str(v[r]) for r in rs) + " |")
            M.append("")
    r = res.get("reading_rule_locked") or {}
    M += ["## 읽는 법(PREREG 6절, 35클립)", "",
          f"- 하나씩 {MAIN['locked']}번의 목록 35개가 모두 글자까지 같은가: **{r.get('single_lists_all_same')}**; 교차 확인 최대−최소 ≤ 0.005: **{r.get('single_range_le_0005')}**(교차 확인을 받은 실행 {r.get('single_judged_runs')}개)",
          f"- 적용 문장: **{r.get('sentence')}** (A = 하나씩 보내면 흔들림이 없어진다, B = 보내는 방식으로는 없어지지 않는다)",
          f"- 묶음의 표준편차 {f4(r.get('batch_sd'))}, 그 3배 {f4(r.get('three_sd_batch'))}", ""]
    u = res["usage"]
    M += [f"Opus 호출(이 마디): {u['opus_calls']}회(성공 {u['opus_ok']}), 정가 환산 {u['opus_cost_usd_equiv']}달러(구독, 실지출 0), {u['first']}~{u['last']}. 호출 계획 {res['call_plan']}. 집계 {res['scored_at']}."]
    (ME / "results.md").write_text("\n".join(M) + "\n", encoding="utf-8")
    print("\n".join(M))


def s3():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    return s3vol


def do_fetch():
    v = s3(); n = 0
    kw = dict(Bucket=v.B, Prefix="s15p31e109-564-rerun/out/runs/")
    while True:
        r = v.s3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            rel = o["Key"][len("s15p31e109-564-rerun/out/runs/"):]
            p = OUT / rel; p.parent.mkdir(parents=True, exist_ok=True)
            v.s3.download_file(v.B, o["Key"], str(p)); n += 1
        if not r.get("IsTruncated"):
            break
        kw["ContinuationToken"] = r["NextContinuationToken"]
    print("받은 파일", n)


def do_sync():
    v = s3(); n = 0
    for p in JUD.iterdir():
        if p.is_file():
            v.s3.upload_file(str(p), v.B, f"s15p31e109-564-rerun/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


def do_publish():
    """11편 중 사람 라벨이 있는 8편의 판독만 runs/ek11/<실행>/에 둔다(가림 3편과 35클립은 넣지 않는다)."""
    for rid in run_ids("ek11", with_prior=False):
        dst = ME / "runs/ek11" / rid; dst.mkdir(parents=True, exist_ok=True)
        for f in ("list.jsonl", "pick_bl.jsonl"):
            rows = [r for r in S.rows_of(OUT / "ek11" / rid / f) if r["clip"] not in S.HIDDEN11]
            (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print("runs/ek11에 씀(8편)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dict(fetch=do_fetch, status=do_status, call=do_call, score=do_score, sync=do_sync, publish=do_publish)[sys.argv[1]]()
