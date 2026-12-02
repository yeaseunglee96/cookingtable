"""마디 1-바 채점. 정의는 PREREG.md 4·5절. 식은 ../20261112_S15P31E109-564_ingredient_fix/의 score_locked.py(1-잠-1에서 복사된 것)와 score_fix.py(1-라)를 그대로 불러 쓴다.

WORK(저장소 밖, 환경 변수):
  locked/segments.json, locked/frames/1280/      (볼륨 s15p31e109-564-locked/)
  ek11/frames/1280/                              (볼륨 s15p31e109-524-ingr/frames5.tar)
  prior/{locked_judge,lora_judge,selflist_judge,svcinput_judge,ingfix_judge,rerun_judge}/   (앞 마디들의 Opus 답·분류, 다시 부르지 않음)
  prior/items_opus.json                          (11편 가림 3편 기준 목록)
  prior/ingfix_out/{locked,ek11}/                (1-라 포드 판독, 한꺼번에 보낸 것. 글자 비교용)
  prior/rerun_o1/{locked,ek11}/{list,pick_bl}.jsonl   (1-마 하나씩 보낸 실행 o1. 기준선 글자 비교용)
  out/runs/{locked,ek11}/r{1,2}/                 (이 마디 포드 판독, 볼륨 s15p31e109-564-ingfix-seq/out/runs/)
  judge/                                         (이 마디의 새 Opus 답)

python score_seq.py fetch     볼륨에서 이 마디 판독을 받는다
python score_seq.py status    새로 부를 호출 수만 센다(답은 열지 않는다)
python score_seq.py classify  새 이름을 Opus가 글자만 보고 재료/그 밖으로 분류
python score_seq.py call      교차 확인: 35클립 nc → nb → ga2 → bl, 그다음 11편 nc → nb → ga2 → bl. 1,500회·05:30 상한
python score_seq.py score     results.json, results.md (judge/results_full.json에 이름이 든 상세)
python score_seq.py sync      WORK/judge/를 볼륨 s15p31e109-564-ingfix-seq/judge/에 올린다
python score_seq.py publish   11편 가운데 사람 라벨이 있는 8편의 판독만 runs/에 쓴다
"""
import collections as CC, json, os, pathlib, random, sys, time

ME = pathlib.Path(__file__).resolve().parent
FIX = ME.parent / "20261112_S15P31E109-564_ingredient_fix"
sys.path.insert(0, str(FIX)); sys.path.insert(0, str(ME / "pod"))
import score_locked as S  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다
from read_seq import parse_list as parse_list_keys  # noqa: E402

WORK = S.WORK; JUD = S.JUD; PRI = WORK / "prior"; OUT = WORK / "out/runs"
BUDGET = int(os.environ.get("OPUS_BUDGET", "1500"))
ARMS = {"bl": "기준선: 채택했던 방식 그대로(목록 전체에서 고르기)", "ga2": "방식 (가): 도구 빼기(목록의 ingredients만)",
        "nb": "방식 (나): 구간 자유 답(도구 금지)으로 만든 목록", "nc": "방식 (다): 구간 자유 답(도구 금지 문장 뺌)으로 만든 목록"}
RUNS = ("r1", "r2")
STEPS = {"bl": ("list", "pick_bl"), "ga2": ("list", "pick_ga2"), "nb": ("free_nb", "pick_nb"), "nc": ("free_nc", "pick_nc")}
ORDER = [("locked", "nc"), ("locked", "nb"), ("locked", "ga2"), ("locked", "bl"), ("ek11", "nc"), ("ek11", "nb"), ("ek11", "ga2"), ("ek11", "bl")]


def ds_info(ds):
    if ds == "locked":
        SEG = S.SEGS(); clips = S.CLIPS()
        units = CC.defaultdict(list); groups = CC.defaultdict(list)
        for c in S.sel():
            units[c["source_key"]].append(c["clip"]); groups[c["source_group"][-8:]].append(c["clip"])
        fr = lambda c, t: WORK / "locked/frames/1280" / c / f"{t:05d}.jpg"
        return dict(SEG=SEG, clips=clips, units=dict(units), groups=dict(groups), fr=fr, hidden=set(clips))
    J = json.loads((S.READ / "pod/jobs.json").read_text(encoding="utf-8"))
    clips = S.ALL11
    SEG = {c: [(j["a"], j["b"]) for j in sorted((j for j in J["jobs"] if j["clip"] == c), key=lambda j: j["seg"])] for c in clips}
    fr = lambda c, t: WORK / "ek11/frames/1280" / c / f"{t:05d}.jpg"
    return dict(SEG=SEG, clips=clips, units={c: [c] for c in clips}, groups={c: [c] for c in clips}, fr=fr, hidden=S.HIDDEN11)


def have_runs(ds):
    return [r for r in RUNS if (OUT / ds / r / "run.json").exists()]


def names_of(ds, run, arm, D):
    return S.sparse_names(S.rows_of(OUT / ds / run / f"pick_{arm}.jsonl"), D["SEG"], D["clips"])


def lists_of(ds, run):
    """방식별 2B 목록(정밀도·재현율용). bl·ga2는 같은 목록 답의 ingredients 칸(1-라 score_fix.py와 같음), nb·nc는 포드가 만든 lists.json."""
    L = json.loads((OUT / ds / run / "lists.json").read_text(encoding="utf-8"))
    ing = {r["clip"]: parse_list_keys(r["text"], ("ingredients",)) for r in S.rows_of(OUT / ds / run / "list.jsonl")}
    return {"bl": ing, "ga2": ing, "nb": L["nb"], "nc": L["nc"]}


# 앞 마디의 기준 목록·분류·답 모음은 score_fix.py와 같은 식을 쓴다(그 파일의 PRI는 같은 WORK/prior다)
import score_fix as F  # noqa: E402


def classify_table():
    d = F.classify_table()
    for p in (PRI / "ingfix_judge/classify.json", JUD / "classify.json"):
        if p.exists():
            d.update(json.loads(p.read_text(encoding="utf-8")))
    return d


def verify_cache():
    d = F.verify_cache()
    for p in (PRI / "ingfix_judge/verify_opus.jsonl", PRI / "rerun_judge/verify_opus.jsonl", JUD / "verify_opus.jsonl"):
        d.update(S.cached(p))
    return d


def v_jobs(ds, arm, D):
    v = {}
    for run in have_runs(ds):
        A = names_of(ds, run, arm, D)
        for c in D["clips"]:
            for i, nm in enumerate(S.seg_names(A[c], D["SEG"][c])):
                if nm not in ("", "other"):
                    v[(S.CHECKER, c, i, nm)] = 1
    return list(v)


def need_classify():
    cls = classify_table(); names = set()
    for ds in ("locked", "ek11"):
        D = ds_info(ds); R, _ = F.ref_raw(ds, D)
        names |= {x for c in R for x in R[c]}
        for run in have_runs(ds):
            for arm in ARMS:
                A = names_of(ds, run, arm, D); names |= {n for c in A for n in A[c]}
            L = lists_of(ds, run); names |= {x for k in L for c in L[k] for x in L[k][c]}
    return sorted(n for n in names - S.EMPTY if n not in cls)


def used():
    return len(S.rows_of(JUD / "calls.log"))


def do_status():
    have = verify_cache(); out = {}; allnew = set()
    for ds, arm in ORDER:
        D = ds_info(ds); v = v_jobs(ds, arm, D); new = [j for j in v if j not in have]
        allnew |= set(new)
        out[f"{ds}_{arm}"] = dict(total=len(v), need=len(new))
    out["need_unique"] = len(allnew)
    out["need_classify"] = len(need_classify())
    out["runs"] = {ds: have_runs(ds) for ds in ("locked", "ek11")}
    calls = S.rows_of(JUD / "calls.log")
    out["calls"] = dict(opus=len(calls), ok=sum(r["ok"] for r in calls), cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2))
    print(json.dumps(out, ensure_ascii=False, indent=1)); return out


def do_classify():
    p = JUD / "classify.json"
    for _ in range(3):
        got = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        todo = [n for n in need_classify() if n not in got]
        if not todo or S.past_deadline() or used() >= BUDGET:
            break
        for k in range(0, len(todo), 100):
            text, meta = S.opus([], S.P["classify"].format(names="\n".join(todo[k:k + 100])))
            try:
                d = json.JSONDecoder().raw_decode(text[text.index("{"):])[0]
            except ValueError:
                continue
            got.update({str(a).strip().lower(): b for a, b in d.items() if b in ("ingredient", "other")})
        p.write_text(json.dumps(got, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print("분류 못 함", len(need_classify()))


def do_call(workers=int(os.environ.get("WORKERS", "6"))):
    VP = JUD / "verify_opus.jsonl"
    for _ in range(2):   # 판정을 읽지 못한 줄은 한 번 더 부른다
        for ds, arm in ORDER:
            D = ds_info(ds); SEG = D["SEG"]; fr = D["fr"]

            def bv(j, SEG=SEG, fr=fr):
                _, c, i, nm = j; a, b = SEG[c][i]
                shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
                return [fr(c, S.rep(a, b))], S.P["verify"].format(name=shown)
            have = verify_cache()
            todo = [j for j in v_jobs(ds, arm, D) if j not in have]
            left = BUDGET - used()
            if left <= 0:
                print("호출 상한", BUDGET, "도달: 멈춤"); return
            todo = todo[:left]
            print(ds, arm, "부를 것", len(todo), time.strftime("%H:%M:%S"), flush=True)
            if todo:
                S.run(VP, todo, bv, S.opus, lambda t: bool(S.verdict(t)), workers)
            if S.past_deadline():
                print("마감(", S.DEADLINE, ") 지남: 새 호출 멈춤"); return


# ---------- 채점 ----------
def texts(p, key=("clip", "seg")):
    return {tuple(r[k] for k in key): r["text"] for r in S.rows_of(p)}


def same_runs(ds, arm):
    """두 실행의 답이 글자까지 같은가: 그 방식에 쓰인 단계 파일(목록 또는 자유 답, 고르기)의 답 글자와, 포드가 만든 목록(lists.json의 그 방식)."""
    if len(have_runs(ds)) < 2:
        return None
    out = {}
    for st in STEPS[arm]:
        a = texts(OUT / ds / "r1" / f"{st}.jsonl"); b = texts(OUT / ds / "r2" / f"{st}.jsonl")
        out[st] = [sum(a.get(k) == b[k] for k in b), len(b)]
    la = json.loads((OUT / ds / "r1/lists.json").read_text(encoding="utf-8"))[arm]; lb = json.loads((OUT / ds / "r2/lists.json").read_text(encoding="utf-8"))[arm]
    out["lists"] = [sum(la.get(c) == lb[c] for c in lb), len(lb)]
    out["all_same"] = all(v[0] == v[1] for v in out.values())
    return out


def avg_R(Rs, clips):
    """두 실행의 클립별 맞다 수 평균(두 실행이 다를 때 부트스트랩에 쓴다)."""
    return dict(per={c: dict(yes=sum(R["per"][c]["yes"] for R in Rs) / len(Rs), segs=Rs[0]["per"][c]["segs"]) for c in clips})


def list_overlap(lst, ref):
    return F.list_overlap(lst, ref)


def score_ds(ds, V, cls):
    D = ds_info(ds); clips = D["clips"]; SEG = D["SEG"]; runs = have_runs(ds)
    raw, ref_def = F.ref_raw(ds, D)
    REF = {c: sorted({x for x in raw[c] if cls.get(x) == "ingredient"}) for c in clips}
    refset = {c: S.canon(set().union(*[S.toks(x) for x in REF[c]] or [set()])) for c in clips}
    idx = {c: i + 1 for i, c in enumerate(clips)}
    MR = {run: {arm: S.measure(names_of(ds, run, arm, D), SEG, clips, V, {}, cls, refset, D["hidden"]) for arm in ARMS} for run in runs}
    out = dict(ref_definition=ref_def, segments=sum(len(v) for v in SEG.values()), clips=len(clips), runs=runs, arms={})
    RB = {}   # 부트스트랩·차이에 쓰는 값: 두 실행이 같으면 r1, 다르면 두 실행 평균
    for arm in ARMS:
        sr = same_runs(ds, arm)
        use_mean = bool(sr) and not sr["all_same"]
        RB[arm] = avg_R([MR[r][arm] for r in runs], clips) if use_mean else MR[runs[0]][arm]
        per_run = {}
        for run in runs:
            t = MR[run][arm]["total"]
            seg_nm = [nm for c in clips for nm in S.seg_names(names_of(ds, run, arm, D)[c], SEG[c])]
            tool = sum(1 for nm in seg_nm if nm not in S.EMPTY and cls.get(nm) != "ingredient")
            nonec = sum(1 for nm in seg_nm if nm == "none")
            L = lists_of(ds, run)[arm]
            ov = {c: list_overlap(L.get(c, []), REF[c]) for c in clips}
            P_ = sum(o["p_hit"] for o in ov.values()); N2 = sum(o["n2b"] for o in ov.values()); RH = sum(o["r_hit"] for o in ov.values()); NR = sum(o["nref"] for o in ov.values())
            full = [c for c in clips if REF[c] and ov[c]["r_hit"] == ov[c]["nref"]]
            zero = [c for c in clips if REF[c] and ov[c]["r_hit"] == 0]
            part = [c for c in clips if REF[c] and c not in full and c not in zero]
            sub = lambda cs, a=arm, r=run: [sum(MR[r][a]["per"][c]["yes"] for c in cs), sum(MR[r][a]["per"][c]["segs"] for c in cs)]
            per_run[run] = dict(yes=t["yes"], segs=t["segs"], yes_rate=t["yes_rate"], no=t["no"], unsure=t["unsure"], blank=t["blank"],
                                absent=t["absent"], absent_per_clip=t["absent_per_clip"], none_segs=nonec, other_segs=t["other"], empty_segs=t["empty"],
                                tool_segs=tool, tool_or_none_segs=tool + nonec, unclassified=t["unclassified"],
                                list_precision=[P_, N2], list_recall=[RH, NR], list_items_per_clip=round(N2 / len(clips), 2), list_empty=sum(1 for c in clips if not L.get(c)),
                                clips_list_has_all_ref=len(full), clips_list_has_none_ref=len(zero), clips_list_has_some_ref=len(part),
                                yes_by_list_state=dict(all=sub(full), some=sub(part), none=sub(zero)),
                                by_group={g: sub(cs) for g, cs in D["groups"].items()},
                                per_clip={f"#{idx[c]}": [MR[run][arm]["per"][c]["yes"], MR[run][arm]["per"][c]["segs"], MR[run][arm]["per"][c]["absent"]] for c in clips})
        rates = [per_run[r]["yes_rate"] for r in runs]
        value = (sum(rates) / len(rates)) if use_mean else rates[0]
        out["arms"][arm] = dict(desc=ARMS[arm], runs_same=sr, value_is_mean_of_runs=use_mean, value=value,
                                run_diff=(rates[1] - rates[0]) if len(rates) > 1 else None, per_run=per_run)
    for arm in ("ga2", "nb", "nc"):
        R = {arm: RB[arm], "bl": RB["bl"]}
        out["arms"][arm]["diff_vs_bl"] = out["arms"][arm]["value"] - out["arms"]["bl"]["value"]
        out["arms"][arm]["ci95_vs_bl"] = list(S.boot_by(R, arm, "bl", D["units"], 2000, 20261111))
    return out, {run: {arm: MR[run][arm]["absent_names"] for arm in ARMS} for run in runs}


def prior_compare():
    """1-라(한꺼번에 보냄) 값과 판독 글자, 1-마 하나씩 실행 o1과 기준선 글자 비교."""
    o = {}
    fix = json.loads((FIX / "results.json").read_text(encoding="utf-8"))
    for ds in ("locked", "ek11"):
        D = ds_info(ds); clips = D["clips"]
        o[ds] = dict(ra_values={k: a["yes_rate"] for k, a in fix["datasets"][ds]["arms"].items()})
        r1 = OUT / ds / "r1"
        po = PRI / "rerun_o1" / ds
        if (po / "list.jsonl").exists():
            a = texts(po / "list.jsonl"); b = texts(r1 / "list.jsonl")
            pa = texts(po / "pick_bl.jsonl"); pb = texts(r1 / "pick_bl.jsonl")
            o[ds]["bl_vs_1ma_o1"] = dict(list_same_text=[sum(a.get(k) == b[k] for k in b), len(b)], pick_same_text=[sum(pa.get(k) == pb[k] for k in pb), len(pb)])
        pr = PRI / "ingfix_out" / ds
        if pr.exists():
            cmp_ = {}
            for st in ("list", "pick_bl", "pick_ga2", "free_nb", "pick_nb"):
                if (pr / f"{st}.jsonl").exists():
                    a = texts(pr / f"{st}.jsonl"); b = texts(r1 / f"{st}.jsonl")
                    cmp_[st] = [sum(a.get(k) == b[k] for k in b), len(b)]
            La = json.loads((pr / "lists.json").read_text(encoding="utf-8")); Lb = json.loads((r1 / "lists.json").read_text(encoding="utf-8"))
            cmp_["lists_nb"] = [sum(La["nb"].get(c) == Lb["nb"][c] for c in clips), len(clips)]
            o[ds]["r1_vs_1ra_batch_text"] = cmp_
    return o


def do_score():
    cls = classify_table(); V = {k: S.verdict(r["text"]) for k, r in verify_cache().items()}
    miss = {}
    for ds, arm in ORDER:
        D = ds_info(ds); miss[f"{ds}_{arm}"] = sum(j not in V for j in v_jobs(ds, arm, D))
    miss["unclassified"] = len(need_classify())
    miss["runs_missing"] = sum(2 - len(have_runs(ds)) for ds in ("locked", "ek11"))
    print("빠진 것", miss)
    if any(miss.values()) and "--partial-ok" not in sys.argv:
        print("채점하지 않음: 빠진 호출이나 실행이 있다"); sys.exit(2)
    res = dict(missing=miss, datasets={}); full = {}
    for ds in ("locked", "ek11"):
        res["datasets"][ds], full[ds] = score_ds(ds, V, cls)
    Lk, Ek = res["datasets"]["locked"]["arms"], res["datasets"]["ek11"]["arms"]
    crit = {}
    for k in ("ga2", "nb", "nc"):
        c1 = Lk[k]["value"] >= 0.790
        c2 = Lk[k]["diff_vs_bl"] >= 0.03 and Lk[k]["ci95_vs_bl"][0] > 0
        c3 = Ek[k]["value"] >= 0.790
        crit[k] = dict(c1_locked_ge_0790=c1, c2_locked_diff_ge_003_and_ci_low_gt_0=c2, c3_ek11_ge_0790=c3, passed=c1 and c2 and c3)
    res["criteria"] = crit
    res["prior_compare"] = prior_compare()
    res["pod_summary"] = {ds: {r: json.loads((OUT / ds / r / "run.json").read_text(encoding="utf-8")) for r in have_runs(ds)} for ds in ("locked", "ek11")}
    calls = S.rows_of(JUD / "calls.log")
    res["usage"] = dict(opus_calls=len(calls), opus_ok=sum(r["ok"] for r in calls), opus_cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2),
                        first=time.strftime("%H:%M:%S", time.localtime(min(r["t"] for r in calls))) if calls else None,
                        last=time.strftime("%H:%M:%S", time.localtime(max(r["t"] for r in calls))) if calls else None)
    res["scored_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ME / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (JUD / "results_full.json").write_text(json.dumps(dict(res, absent_names=full), ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(res)


def f3(x):
    return f"{x:.3f}"


def write_md(res):
    L = ["# 마디 1-바 결과 (score_seq.py가 만든 파일)", "",
         "- 모든 2B 요청을 **하나씩 차례로** 보냈다(동시 요청 1). 같은 포드에서 두 번(`r1`, `r2`) 돌렸다.",
         "- **교차 확인**: 그 방식의 전체 구간 가운데 Opus(`claude-opus-5-5`, medium)가 1280픽셀 구간 대표 사진 1장과 고른 이름을 보고 '맞다'고 답한 구간의 비율(맞다 구간 수 / 구간 수). 사람 정답이 아니라 다른 모델의 판단이다.",
         "- **값**: 두 실행의 답이 글자까지 같으면 `r1`의 값, 다르면 두 실행의 평균(그리고 차이를 함께 적음).",
         "- **없는 재료 호출**(참고값, 과하게 세는 자): (구간, 서로 다른 이름)마다 재료로 분류된 이름이 기준 재료 목록과 단어가 하나도 겹치지 않으면 1회.",
         "- **도구나 none 답 구간**: 고른 이름이 `none`이거나, 재료가 아니라고 분류된 이름(도구·그릇 등)인 구간 수.",
         "- **2B 목록 정밀도/재현율**: 정밀도 = 2B 목록 항목 가운데 기준 목록 항목과 단어가 겹치는 것의 수 / 2B 목록 항목 수. 재현율 = 기준 목록 항목 가운데 2B 목록과 겹치는 것의 수 / 기준 목록 항목 수. `bl`·`ga2`는 같은 목록 답의 재료 칸, `nb`·`nc`는 구간 답으로 만든 목록 전체.", ""]
    for ds, title in (("locked", "잠가 두었던 채널 35클립(구간 1,095개, 이제 조정용 자료)"), ("ek11", "공개 요리 영상 11편(EPIC-KITCHENS, 1인칭, 구간 275개)")):
        d = res["datasets"][ds]; pc = res["prior_compare"][ds]
        L += [f"## {title}", "", f"기준 재료 목록 정의: {d['ref_definition']}. 구간 {d['segments']}개, 클립 {d['clips']}개. 실행 {', '.join(d['runs'])}.", "",
              "| 방식 | 교차 확인 값 | r1 맞다/구간 | r2 맞다/구간 | 두 실행 글자 같음 | 기준선과의 차이 (95% 구간) | 1-라(한꺼번에) 값과의 차이 | 없는 재료(합) | 도구 답 / none 답 / other | 목록 정밀도 | 재현율 | 다 담은/일부/못 담은 클립 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for k, a in d["arms"].items():
            r1 = a["per_run"]["r1"]; r2 = a["per_run"].get("r2")
            sr = a["runs_same"]
            srs = "-" if sr is None else ("**같음**" if sr["all_same"] else "다름: " + ", ".join(f"{st} {v[0]}/{v[1]}" for st, v in sr.items() if st != "all_same"))
            df = f"{a['diff_vs_bl']:+.3f} ({a['ci95_vs_bl'][0]:+.3f}~{a['ci95_vs_bl'][1]:+.3f})" if "diff_vs_bl" in a else "-"
            ra = pc["ra_values"].get(k)
            rad = f"{a['value'] - ra:+.3f} (1-라 {f3(ra)})" if ra is not None else "- (1-라에 없음)"
            L.append(f"| `{k}` {a['desc']} | **{a['value']:.4f}**{' (평균)' if a['value_is_mean_of_runs'] else ''} | {r1['yes']}/{r1['segs']} | {(str(r2['yes']) + '/' + str(r2['segs'])) if r2 else '-'} | {srs} | {df} | {rad} | {r1['absent']} | "
                     f"{r1['tool_segs']} / {r1['none_segs']} / {r1['other_segs']} | {r1['list_precision'][0]}/{r1['list_precision'][1]} = {r1['list_precision'][0] / max(1, r1['list_precision'][1]):.3f} | "
                     f"{r1['list_recall'][0]}/{r1['list_recall'][1]} = {r1['list_recall'][0] / max(1, r1['list_recall'][1]):.3f} | {r1['clips_list_has_all_ref']}/{r1['clips_list_has_some_ref']}/{r1['clips_list_has_none_ref']} |")
        unit = "원본 영상 16편 단위" if ds == "locked" else "영상 11편 단위"
        L += ["", f"차이의 95% 구간은 {unit} 부트스트랩 2,000회(시드 20261111). 없는 재료·도구 답·목록 값은 `r1` 기준(두 실행이 다르면 `results.json`의 `per_run`에 둘 다 있음).", ""]
        if "bl_vs_1ma_o1" in pc:
            b = pc["bl_vs_1ma_o1"]
            L.append(f"- 기준선 `r1`과 1-마 하나씩 실행 `o1`의 글자 비교: 목록 {b['list_same_text'][0]}/{b['list_same_text'][1]}, 고르기 {b['pick_same_text'][0]}/{b['pick_same_text'][1]}.")
        if "r1_vs_1ra_batch_text" in pc:
            L.append("- `r1`과 1-라(한꺼번에 보낸) 판독의 글자 같음: " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in pc["r1_vs_1ra_batch_text"].items()) + ".")
        L += ["", "목록 상태별 교차 확인(r1, 맞다/구간): " + "; ".join(
            f"`{k}` 다 담음 {a['per_run']['r1']['yes_by_list_state']['all'][0]}/{a['per_run']['r1']['yes_by_list_state']['all'][1]}, 일부 {a['per_run']['r1']['yes_by_list_state']['some'][0]}/{a['per_run']['r1']['yes_by_list_state']['some'][1]}, 못 담음 {a['per_run']['r1']['yes_by_list_state']['none'][0]}/{a['per_run']['r1']['yes_by_list_state']['none'][1]}" for k, a in d["arms"].items()), ""]
        gname = "채널(`source_group` 끝 8자)" if ds == "locked" else "영상"
        groups = list(d["arms"]["bl"]["per_run"]["r1"]["by_group"])
        L += [f"{gname}별 교차 확인(r1):", "", "| 방식 | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
        for k, a in d["arms"].items():
            L.append(f"| `{k}` | " + " | ".join(f"{v[0]}/{v[1]} = {v[0] / max(1, v[1]):.3f}" for v in a["per_run"]["r1"]["by_group"].values()) + " |")
        L.append("")
    L += ["## 통과 조건 (방식별, 셋 다 지켜야 통과. 통과해도 '채택'이 아니다. 판정은 조율 세션이 한다)", ""]
    for k, c in res["criteria"].items():
        Lk = res["datasets"]["locked"]["arms"][k]; Ek = res["datasets"]["ek11"]["arms"][k]
        L += [f"- `{k}`: ① 35클립 교차 확인 {Lk['value']:.4f} ≥ 0.790 → **{c['c1_locked_ge_0790']}**; ② 35클립 기준선과의 차이 {Lk['diff_vs_bl']:+.4f} ≥ +0.03 이고 95% 구간 아래 끝 {Lk['ci95_vs_bl'][0]:+.3f} > 0 → **{c['c2_locked_diff_ge_003_and_ci_low_gt_0']}**; "
              f"③ 11편 교차 확인 {Ek['value']:.4f} ≥ 0.790 → **{c['c3_ek11_ge_0790']}** ⇒ **{'통과' if c['passed'] else '못 넘음'}**"]
    L += ["", "## 클립별(35클립 #번호는 1-잠-1 results.md와 같다, r1): 맞다/구간, 없는 재료", "", "| # | " + " | ".join(res["datasets"]["locked"]["arms"]) + " |", "|---|" + "---|" * len(res["datasets"]["locked"]["arms"])]
    for n in res["datasets"]["locked"]["arms"]["bl"]["per_run"]["r1"]["per_clip"]:
        L.append(f"| {n} | " + " | ".join(f"{a['per_run']['r1']['per_clip'][n][0]}/{a['per_run']['r1']['per_clip'][n][1]}, {a['per_run']['r1']['per_clip'][n][2]}" for a in res["datasets"]["locked"]["arms"].values()) + " |")
    u = res["usage"]
    L += ["", f"Opus 호출(이 마디, 분류 포함): {u['opus_calls']}회(성공 {u['opus_ok']}), 정가 환산 {u['opus_cost_usd_equiv']}달러(구독이라 실지출 0), {u['first']}~{u['last']}. 빠진 것 {res['missing']}. 채점 {res['scored_at']}."]
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def s3():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    return s3vol


def do_fetch():
    v = s3(); n = 0; pre = "s15p31e109-564-ingfix-seq/out/runs/"
    kw = dict(Bucket=v.B, Prefix=pre)
    while True:
        r = v.s3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            p = OUT / o["Key"][len(pre):]; p.parent.mkdir(parents=True, exist_ok=True)
            v.s3.download_file(v.B, o["Key"], str(p)); n += 1
        if not r.get("IsTruncated"):
            break
        kw["ContinuationToken"] = r["NextContinuationToken"]
    print("받은 파일", n)


def do_sync():
    v = s3(); n = 0
    for p in JUD.iterdir():
        if p.is_file():
            v.s3.upload_file(str(p), v.B, f"s15p31e109-564-ingfix-seq/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


def do_publish():
    """11편 중 사람 라벨이 있는 8편의 판독만 runs/ek11/<실행>/에 둔다(가림 3편 P27_103·P28_04·P37_102와 35클립은 넣지 않는다)."""
    for run in have_runs("ek11"):
        dst = ME / "runs/ek11" / run; dst.mkdir(parents=True, exist_ok=True)
        for st in ("list", "pick_bl", "pick_ga2", "free_nb", "pick_nb", "free_nc", "pick_nc"):
            rows = [r for r in S.rows_of(OUT / "ek11" / run / f"{st}.jsonl") if r["clip"] not in S.HIDDEN11]
            (dst / f"{st}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        L = json.loads((OUT / "ek11" / run / "lists.json").read_text(encoding="utf-8"))
        (dst / "lists.json").write_text(json.dumps({k: {c: v for c, v in d.items() if c not in S.HIDDEN11} for k, d in L.items()}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("runs/ek11에 씀(8편)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dict(fetch=do_fetch, status=do_status, classify=do_classify, call=do_call, score=do_score, sync=do_sync, publish=do_publish)[sys.argv[1]]()
