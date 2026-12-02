"""마디 1-라 채점. 정의는 PREREG.md 3·5절. 식은 같은 폴더의 score_locked.py(1-잠-1, 브랜치 exp/S15P31E109-564-locked-score 4287dea47c에서 복사)를 그대로 불러 쓴다.

WORK(저장소 밖, 환경 변수):
  locked/segments.json, locked/frames/{448,1280}/   (볼륨 s15p31e109-564-locked/)
  ek11/frames/1280/                                  (볼륨 s15p31e109-524-ingr/frames5.tar)
  prior/locked_judge/{verify_opus.jsonl,classify.json,list_opus.jsonl,list_luna.jsonl,ref_rule.json}, prior/{selflist,svcinput,lora}_judge/, prior/items_opus.json
  prior/locked_read_ga/{list,pick_1280}.jsonl, prior/ek_read_ga/{list,pick_896}.jsonl   (앞 실행 대조용)
  out/{locked,ek11}/   (이 마디 포드 판독, 볼륨 s15p31e109-564-ingfix/out/)
  judge/               (이 마디의 새 Opus 답)

python score_fix.py fetch     볼륨에서 이 마디 판독(out/)을 받는다
python score_fix.py status    새로 부를 호출 수만 센다(답은 열지 않는다)
python score_fix.py classify  새 이름을 Opus가 글자만 보고 재료/그 밖으로 분류
python score_fix.py call      교차 확인: 35클립 ga2 → nb → bl → 11편(bl, ga2, nb). 2,500회·05:30 상한
python score_fix.py score     results.json, results.md (judge/results_full.json에 이름이 든 상세)
python score_fix.py sync      WORK/judge/를 볼륨 s15p31e109-564-ingfix/judge/에 올린다
python score_fix.py publish   11편 가운데 사람 라벨이 있는 8편의 판독만 runs/에 쓴다
"""
import collections as CC, json, os, pathlib, sys, time

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME)); sys.path.insert(0, str(ME / "pod"))
import score_locked as S  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다
from read_fix import parse_list as parse_list_keys  # noqa: E402

WORK = S.WORK; JUD = S.JUD; PRI = WORK / "prior"; OUT = WORK / "out"
BUDGET = int(os.environ.get("OPUS_BUDGET", "2500"))
ARMS = {"bl": "기준선: 1-잠-1 채택했던 방식 그대로(목록 전체에서 고르기)", "ga2": "가지 (가): 도구 빼기(목록의 ingredients만)", "nb": "가지 (나): 구간 자유 답으로 만든 목록"}
PRIOR_YES = {"locked": 0.750, "ek11": 0.833}   # 장부에 적힌 앞 실행 값(ek11은 고르기 사진 896)


# ---------- 자료 ----------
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


def arm_names(ds, D):
    A = {}
    for k in ARMS:
        p = OUT / ds / f"pick_{k}.jsonl"
        if p.exists():
            A[k] = S.sparse_names(S.rows_of(p), D["SEG"], D["clips"])
    return A


def two_b_lists(ds):
    """방식별 2B 목록. bl·ga2는 같은 목록 답(bl은 전체, ga2는 ingredients만), nb는 포드가 만든 lists.json."""
    p = OUT / ds / "lists.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def ref_raw(ds, D):
    """기준 재료 목록 항목(글자). 35클립은 1-잠-1 정의 (가) Opus+Luna, 11편은 1-다-3과 같은 Opus+Luna(가림 3편은 Opus만)."""
    if ds == "locked":
        rule = json.loads((PRI / "locked_judge/ref_rule.json").read_text(encoding="utf-8"))
        out = {c: [] for c in D["clips"]}
        for who in ("opus",) + (("luna",) if rule["definition"].startswith("가") else ()):
            last = {}
            for r in S.rows_of(PRI / f"locked_judge/list_{who}.jsonl"):
                v = S.list_json(r.get("text") or "")
                if v is not None:
                    last[r["key"][0]] = v
            for c in out:
                out[c] += last[c]
        return out, rule["definition"]

    def lst(who):
        d = {}
        for r in S.rows_of(S.READ / "runs" / who / "list.jsonl"):
            t = r["text"]; j = json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
            d[r["clip"]] = [str(x).strip().lower() for x in j.get("ingredients") or [] if str(x).strip()]
        return d
    op, lu = lst("opus"), lst("luna"); vol = json.loads((PRI / "items_opus.json").read_text(encoding="utf-8"))
    return {c: (op[c] + lu.get(c, [])) if c in op else vol[c] for c in D["clips"]}, "Opus와 Luna 합집합(가림 3편은 Opus만, 1-다-3과 같음)"


def classify_table():
    d = S.classify_tables()
    for p in (PRI / "lora_judge/classify.json", PRI / "selflist_judge/classify.json", PRI / "svcinput_judge/classify.json", PRI / "locked_judge/classify.json", JUD / "classify.json"):
        if p.exists():
            d.update(json.loads(p.read_text(encoding="utf-8")))
    return d


def verify_cache():
    d = {}
    for p in (S.FJ / "runs/verify_opus.jsonl", S.LORA / "runs/verify_opus.jsonl", PRI / "lora_judge/verify_opus.jsonl", PRI / "selflist_judge/verify_opus.jsonl",
              PRI / "svcinput_judge/verify_opus.jsonl", PRI / "locked_judge/verify_opus.jsonl", JUD / "verify_opus.jsonl"):
        d.update(S.cached(p))
    return d


def v_jobs(A, D, keys):
    v = {}
    for k in keys:
        if k not in A:
            continue
        for c in D["clips"]:
            for i, nm in enumerate(S.seg_names(A[k][c], D["SEG"][c])):
                if nm not in ("", "other"):
                    v[(S.CHECKER, c, i, nm)] = 1
    return list(v)


ORDER = [("locked", ("ga2",)), ("locked", ("nb",)), ("locked", ("bl",)), ("ek11", ("bl", "ga2", "nb"))]


def need_classify():
    cls = classify_table(); names = set()
    for ds in ("locked", "ek11"):
        D = ds_info(ds); A = arm_names(ds, D); R, _ = ref_raw(ds, D); L = two_b_lists(ds)
        names |= {n for k in A for c in A[k] for n in A[k][c]} | {x for c in R for x in R[c]} | {x for k in L for c in L[k] for x in L[k][c]}
    return sorted(n for n in names - S.EMPTY if n not in cls)


def do_status():
    have = verify_cache(); out = {}
    for ds, keys in ORDER:
        D = ds_info(ds); A = arm_names(ds, D); v = v_jobs(A, D, keys)
        out[f"{ds}_{'+'.join(keys)}"] = dict(total=len(v), need=sum(j not in have for j in v))
    out["need_classify"] = len(need_classify())
    calls = S.rows_of(JUD / "calls.log")
    out["calls"] = dict(opus=len(calls), ok=sum(r["ok"] for r in calls), cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2))
    print(json.dumps(out, ensure_ascii=False, indent=1)); return out


def used():
    return len(S.rows_of(JUD / "calls.log"))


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
        for ds, keys in ORDER:
            D = ds_info(ds); A = arm_names(ds, D); SEG = D["SEG"]; fr = D["fr"]

            def bv(j, SEG=SEG, fr=fr):
                _, c, i, nm = j; a, b = SEG[c][i]
                shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
                return [fr(c, S.rep(a, b))], S.P["verify"].format(name=shown)
            have = verify_cache()
            todo = [j for j in v_jobs(A, D, keys) if j not in have]
            left = BUDGET - used()
            if left <= 0:
                print("호출 상한", BUDGET, "도달: 멈춤"); return
            todo = todo[:left]
            print(ds, keys, "부를 것", len(todo), time.strftime("%H:%M:%S"), flush=True)
            if todo:
                S.run(VP, todo, bv, S.opus, lambda t: bool(S.verdict(t)), workers)
            if S.past_deadline():
                print("마감(", S.DEADLINE, ") 지남: 새 호출 멈춤"); return


# ---------- 채점 ----------
W_ = lambda x: S.canon(S.toks(x))


def list_overlap(lst, ref):
    tp_p = sum(any(W_(x) & W_(y) for y in ref) for x in lst)
    tp_r = sum(any(W_(x) & W_(y) for y in lst) for x in ref)
    return dict(n2b=len(lst), nref=len(ref), p_hit=tp_p, r_hit=tp_r)


def boot(R, x, y, units, n=2000, seed=20261111):
    return S.boot_by(R, x, y, units, n, seed)


def score_ds(ds, V, cls):
    D = ds_info(ds); A = arm_names(ds, D); clips = D["clips"]; SEG = D["SEG"]
    raw, ref_def = ref_raw(ds, D)
    REF = {c: sorted({x for x in raw[c] if cls.get(x) == "ingredient"}) for c in clips}
    refset = {c: S.canon(set().union(*[S.toks(x) for x in REF[c]] or [set()])) for c in clips}
    R = {k: S.measure(A[k], SEG, clips, V, {}, cls, refset, D["hidden"]) for k in A}
    idx = {c: i + 1 for i, c in enumerate(clips)}
    L = two_b_lists(ds)
    lists = {"bl": {c: parse_list_keys(r["text"], ("ingredients",)) for r in S.rows_of(OUT / ds / "list.jsonl") for c in [r["clip"]]}, "nb": L.get("nb", {})}
    lists["ga2"] = lists["bl"]
    out = dict(ref_definition=ref_def, segments=sum(len(v) for v in SEG.values()), clips=len(clips), arms={})
    for k in A:
        t = R[k]["total"]
        seg_nm = [nm for c in clips for nm in S.seg_names(A[k][c], SEG[c])]
        tool = sum(1 for nm in seg_nm if nm not in S.EMPTY and cls.get(nm) != "ingredient")
        nonec = sum(1 for nm in seg_nm if nm == "none")
        ov = {c: list_overlap(lists[k].get(c, []), REF[c]) for c in clips}
        P_ = sum(o["p_hit"] for o in ov.values()); N2 = sum(o["n2b"] for o in ov.values()); RH = sum(o["r_hit"] for o in ov.values()); NR = sum(o["nref"] for o in ov.values())
        full = [c for c in clips if REF[c] and ov[c]["r_hit"] == ov[c]["nref"]]
        zero = [c for c in clips if REF[c] and ov[c]["r_hit"] == 0]
        part = [c for c in clips if REF[c] and c not in full and c not in zero]
        sub = lambda cs: [sum(R[k]["per"][c]["yes"] for c in cs), sum(R[k]["per"][c]["segs"] for c in cs)]
        out["arms"][k] = dict(desc=ARMS[k], yes=t["yes"], segs=t["segs"], yes_rate=t["yes_rate"], no=t["no"], unsure=t["unsure"], blank=t["blank"],
                              absent=t["absent"], absent_per_clip=t["absent_per_clip"], none_segs=nonec, other_segs=t["other"], empty_segs=t["empty"],
                              tool_segs=tool, tool_or_none_segs=tool + nonec, unclassified=t["unclassified"],
                              list_precision=[P_, N2], list_recall=[RH, NR], list_items_per_clip=round(N2 / len(clips), 2), list_empty=sum(1 for c in clips if not lists[k].get(c)),
                              clips_list_has_all_ref=len(full), clips_list_has_none_ref=len(zero), clips_list_has_some_ref=len(part),
                              yes_by_list_state=dict(all=sub(full), some=sub(part), none=sub(zero)),
                              by_group={g: sub(cs) for g, cs in D["groups"].items()},
                              per_clip={f"#{idx[c]}": [R[k]["per"][c]["yes"], R[k]["per"][c]["segs"], R[k]["per"][c]["absent"]] for c in clips})
    for k in ("ga2", "nb"):
        if k in R and "bl" in R:
            d = R[k]["total"]["yes_rate"] - R["bl"]["total"]["yes_rate"]
            out["arms"][k]["diff_vs_bl"] = d; out["arms"][k]["ci95_vs_bl"] = list(boot(R, k, "bl", D["units"]))
    full_names = {k: R[k]["absent_names"] for k in R}
    return out, full_names, R


def prior_compare():
    """기준선 재측정과 앞 실행의 글자 일치(목록 답, 고르기 답)."""
    o = {}
    for ds, pl, pp in (("locked", PRI / "locked_read_ga/list.jsonl", PRI / "locked_read_ga/pick_1280.jsonl"), ("ek11", PRI / "ek_read_ga/list.jsonl", PRI / "ek_read_ga/pick_896.jsonl")):
        a = {r["clip"]: r["text"] for r in S.rows_of(pl)}; b = {r["clip"]: r["text"] for r in S.rows_of(OUT / ds / "list.jsonl")}
        pa = {(r["clip"], r["seg"]): S.parse_obj(r["text"]) for r in S.rows_of(pp)}; pb = {(r["clip"], r["seg"]): S.parse_obj(r["text"]) for r in S.rows_of(OUT / ds / "pick_bl.jsonl")}
        o[ds] = dict(list_same_text=[sum(a.get(c) == b[c] for c in b), len(b)], pick_same_name=[sum(pa.get(k) == pb[k] for k in pb), len(pb)],
                     prior_pick_size=("1280" if ds == "locked" else "896"))
    return o


def do_score():
    cls = classify_table(); V = {k: S.verdict(r["text"]) for k, r in verify_cache().items()}
    miss = {}
    for ds, keys in ORDER:
        D = ds_info(ds); A = arm_names(ds, D)
        miss[f"{ds}_{'+'.join(keys)}"] = sum(j not in V for j in v_jobs(A, D, keys))
    miss["unclassified"] = len(need_classify())
    print("빠진 것", miss)
    if any(miss.values()) and "--partial-ok" not in sys.argv:
        print("채점하지 않음: 빠진 호출이 있다"); sys.exit(2)
    res = dict(missing=miss, datasets={}); full = {}
    for ds in ("locked", "ek11"):
        res["datasets"][ds], full[ds], _ = score_ds(ds, V, cls)
    Lk, Ek = res["datasets"]["locked"]["arms"], res["datasets"]["ek11"]["arms"]
    crit = {}
    for k in ("ga2", "nb"):
        c1 = Lk[k]["yes_rate"] >= 0.790
        c2 = Lk[k]["diff_vs_bl"] >= 0.03 and Lk[k]["ci95_vs_bl"][0] > 0
        c3 = Ek[k]["yes_rate"] >= 0.790
        crit[k] = dict(c1_locked_ge_0790=c1, c2_locked_diff_ge_003_and_ci_low_gt_0=c2, c3_ek11_ge_0790=c3, passed=c1 and c2 and c3)
    res["criteria"] = crit
    res["prior_values"] = PRIOR_YES; res["prior_compare"] = prior_compare()
    res["pod_summary"] = {ds: json.loads((OUT / ds / "summary.json").read_text(encoding="utf-8")) for ds in ("locked", "ek11")}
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
    L = ["# 마디 1-라 결과 (score_fix.py가 만든 파일)", "",
         "- **교차 확인**: 그 방식의 전체 구간 가운데 Opus(`claude-opus-5-5`, medium)가 1280픽셀 구간 대표 사진 1장과 고른 이름을 보고 '맞다'고 답한 구간의 비율(맞다 구간 수 / 구간 수). 사람 정답이 아니라 다른 모델의 판단이다.",
         "- **없는 재료 호출**(참고값, 과하게 세는 자): (구간, 서로 다른 이름)마다 재료로 분류된 이름이 기준 재료 목록과 단어가 하나도 겹치지 않으면 1회.",
         "- **도구나 none 답 구간**: 고른 이름이 `none`이거나, 재료가 아니라고 분류된 이름(도구·그릇 등)인 구간 수.",
         "- **2B 목록 정밀도/재현율**: 정밀도 = 2B 목록 항목 가운데 기준 목록 항목과 단어가 겹치는 것의 수 / 2B 목록 항목 수(재료 칸만). 재현율 = 기준 목록 항목 가운데 2B 목록과 겹치는 것의 수 / 기준 목록 항목 수. `bl`과 `ga2`는 같은 목록 답이다.", ""]
    for ds, title in (("locked", "잠가 두었던 채널 35클립(구간 1,095개, 이제 조정용 자료)"), ("ek11", "공개 요리 영상 11편(EPIC-KITCHENS, 1인칭, 구간 275개)")):
        d = res["datasets"][ds]
        L += [f"## {title}", "", f"기준 재료 목록 정의: {d['ref_definition']}. 구간 {d['segments']}개, 클립 {d['clips']}개.", "",
              "| 방식 | 교차 확인 | 맞다/아니다/판단 불가/부르지 않음 | 기준선과의 차이 (95% 구간) | 없는 재료(합, 클립당) | 도구 답 / none 답 / other | 2B 목록 정밀도 | 재현율 | 목록이 기준 재료를 다 담은/일부/하나도 못 담은 클립 |", "|---|---|---|---|---|---|---|---|---|"]
        for k, a in d["arms"].items():
            df = f"{a['diff_vs_bl']:+.3f} ({a['ci95_vs_bl'][0]:+.3f}~{a['ci95_vs_bl'][1]:+.3f})" if "diff_vs_bl" in a else "-"
            L.append(f"| `{k}` {a['desc']} | **{a['yes']}/{a['segs']} = {f3(a['yes_rate'])}** | {a['yes']}/{a['no']}/{a['unsure']}/{a['blank']} | {df} | {a['absent']} ({a['absent_per_clip']:.2f}) | {a['tool_segs']} / {a['none_segs']} / {a['other_segs']} | "
                     f"{a['list_precision'][0]}/{a['list_precision'][1]} = {a['list_precision'][0] / max(1, a['list_precision'][1]):.3f} | {a['list_recall'][0]}/{a['list_recall'][1]} = {a['list_recall'][0] / max(1, a['list_recall'][1]):.3f} | "
                     f"{a['clips_list_has_all_ref']}/{a['clips_list_has_some_ref']}/{a['clips_list_has_none_ref']} |")
        unit = "원본 영상 16편 단위" if ds == "locked" else "영상 11편 단위"
        L += ["", f"차이의 95% 구간은 {unit} 부트스트랩 2,000회(시드 20261111).", "", "목록 상태별 교차 확인(맞다/구간): " + "; ".join(
            f"`{k}` 다 담음 {a['yes_by_list_state']['all'][0]}/{a['yes_by_list_state']['all'][1]}, 일부 {a['yes_by_list_state']['some'][0]}/{a['yes_by_list_state']['some'][1]}, 못 담음 {a['yes_by_list_state']['none'][0]}/{a['yes_by_list_state']['none'][1]}" for k, a in d["arms"].items()), ""]
        gname = "채널(`source_group` 끝 8자)" if ds == "locked" else "영상"
        groups = list(next(iter(d["arms"].values()))["by_group"])
        L += [f"{gname}별 교차 확인:", "", "| 방식 | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
        for k, a in d["arms"].items():
            L.append(f"| `{k}` | " + " | ".join(f"{v[0]}/{v[1]} = {v[0] / max(1, v[1]):.3f}" for v in a["by_group"].values()) + " |")
        L.append("")
    L += ["## 통과 조건 (가지별, 셋 다 지켜야 통과. 통과해도 '채택'이 아니다. 판정은 조율 세션이 한다)", ""]
    for k, c in res["criteria"].items():
        Lk = res["datasets"]["locked"]["arms"][k]; Ek = res["datasets"]["ek11"]["arms"][k]
        L += [f"- `{k}`: ① 35클립 교차 확인 {Lk['yes_rate']:.4f} ≥ 0.790 → **{c['c1_locked_ge_0790']}**; ② 35클립 기준선과의 차이 {Lk['diff_vs_bl']:+.4f} ≥ +0.03 이고 95% 구간 아래 끝 {Lk['ci95_vs_bl'][0]:+.3f} > 0 → **{c['c2_locked_diff_ge_003_and_ci_low_gt_0']}**; "
              f"③ 11편 교차 확인 {Ek['yes_rate']:.4f} ≥ 0.790 → **{c['c3_ek11_ge_0790']}** ⇒ **{'통과' if c['passed'] else '못 넘음'}**"]
    pc = res["prior_compare"]
    L += ["", "## 기준선 재측정과 앞 실행", "",
          f"- 35클립: 앞 실행(1-잠-1 `ga`) 0.750, 이번 기준선 {f3(res['datasets']['locked']['arms']['bl']['yes_rate'])}. 목록 답 글자 일치 {pc['locked']['list_same_text'][0]}/{pc['locked']['list_same_text'][1]}, 고르기 이름 일치 {pc['locked']['pick_same_name'][0]}/{pc['locked']['pick_same_name'][1]}.",
          f"- 11편: 앞 실행(1-다-3 가지 (가), 고르기 사진 896) 0.833, 이번 기준선(고르기 사진 1280) {f3(res['datasets']['ek11']['arms']['bl']['yes_rate'])}. 목록 답 글자 일치 {pc['ek11']['list_same_text'][0]}/{pc['ek11']['list_same_text'][1]}, 고르기 이름 일치 {pc['ek11']['pick_same_name'][0]}/{pc['ek11']['pick_same_name'][1]}(사진 크기가 달라 같은 조건의 재실행이 아니다).",
          "", "## 클립별(35클립 #번호는 1-잠-1 results.md와 같다): 맞다/구간, 없는 재료", "", "| # | " + " | ".join(res["datasets"]["locked"]["arms"]) + " |", "|---|" + "---|" * len(res["datasets"]["locked"]["arms"])]
    for n in res["datasets"]["locked"]["arms"]["bl"]["per_clip"]:
        L.append(f"| {n} | " + " | ".join(f"{a['per_clip'][n][0]}/{a['per_clip'][n][1]}, {a['per_clip'][n][2]}" for a in res["datasets"]["locked"]["arms"].values()) + " |")
    u = res["usage"]
    L += ["", f"Opus 호출(이 마디, 분류 포함): {u['opus_calls']}회(성공 {u['opus_ok']}), 정가 환산 {u['opus_cost_usd_equiv']}달러(구독이라 실지출 0), {u['first']}~{u['last']}. 빠진 것 {res['missing']}. 채점 {res['scored_at']}."]
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def do_fetch():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    V = "s15p31e109-564-ingfix/out/"
    for ds in ("locked", "ek11"):
        (OUT / ds).mkdir(parents=True, exist_ok=True)
        for f in ("list.jsonl", "pick_bl.jsonl", "pick_ga2.jsonl", "free_nb.jsonl", "pick_nb.jsonl", "lists.json", "summary.json"):
            s3vol.s3.download_file(s3vol.B, V + f"{ds}/{f}", str(OUT / ds / f))
    print("판독 받음")


def do_sync():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    n = 0
    for p in JUD.iterdir():
        if p.is_file():
            s3vol.s3.upload_file(str(p), s3vol.B, f"s15p31e109-564-ingfix/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


def do_publish():
    """11편 중 사람 라벨이 있는 8편의 판독만 runs/에 둔다(가림 3편 P27_103·P28_04·P37_102와 35클립은 넣지 않는다)."""
    dst = ME / "runs/ek11"; dst.mkdir(parents=True, exist_ok=True)
    for f in ("list.jsonl", "pick_bl.jsonl", "pick_ga2.jsonl", "free_nb.jsonl", "pick_nb.jsonl"):
        rows = [r for r in S.rows_of(OUT / "ek11" / f) if r["clip"] not in S.HIDDEN11]
        (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    L = json.loads((OUT / "ek11/lists.json").read_text(encoding="utf-8"))
    (dst / "lists.json").write_text(json.dumps({k: {c: v for c, v in d.items() if c not in S.HIDDEN11} for k, d in L.items()}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("runs/ek11에 씀(8편)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dict(fetch=do_fetch, status=do_status, classify=do_classify, call=do_call, score=do_score, sync=do_sync, publish=do_publish)[sys.argv[1]]()
