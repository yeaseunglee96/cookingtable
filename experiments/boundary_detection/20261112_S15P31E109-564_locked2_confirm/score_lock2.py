"""마디 1-사 채점. 정의는 PREREG.md 3·4절. 식(답 읽기·교차 확인 판정·구간 이름·부트스트랩·Opus 호출)은
../20261112_S15P31E109-564_ingredient_fix/score_locked.py(1-바가 불러 쓴 것과 같은 파일)를 그대로 불러 쓴다.

WORK(저장소 밖, 환경 변수):
  out/                 볼륨 s15p31e109-564-lock2confirm/out/ (segments.json, jobs.json, selection.json, clip_check.json, runs/lock2/r{1,2}/)
  frames/1280/         볼륨 s15p31e109-564-lock2confirm/frames_rep.tar 중 1280만
  judge/               이 마디의 Opus 답(verify_opus.jsonl), 분류(classify.json), 호출 기록(calls.log), 이름이 든 results_full.json

python score_lock2.py check      (실행 전, 모델 호출 없음) 같은 식이 1-바의 35클립 bl 821·nc 893과 차이 구간을 다시 내는지 확인 → check_step0.json
                                  CHECK_WORK에 1-바 입력을 둔다(이 파일 맨 아래 do_check 설명)
python score_lock2.py fetch      볼륨에서 판독·구간·사진(1280)을 받는다
python score_lock2.py status     새로 부를 호출 수만 센다(답은 열지 않는다)
python score_lock2.py classify   새 이름을 Opus가 글자만 보고 재료/그 밖으로 분류(도구 답 수를 세는 데만 씀)
python score_lock2.py call       교차 확인: nc → bl. 이 마디 Opus 2,000회 상한
python score_lock2.py score      results.json, results.md. **한 번만 돈다**(results.json이 있으면 멈춘다)
python score_lock2.py sync       WORK/judge/를 볼륨 s15p31e109-564-lock2confirm/judge/에 올린다
"""
import collections as CC, json, os, pathlib, sys, time

os.environ.setdefault("DEADLINE", "2026-11-13T09:00:00")   # 이 마디의 Opus 마감(한국 시간). score_locked.py 기본값(11/12 05:30)은 앞 마디의 것
ME = pathlib.Path(__file__).resolve().parent
FIX = ME.parent / "20261112_S15P31E109-564_ingredient_fix"
sys.path.insert(0, str(FIX)); sys.path.insert(0, str(ME / "pod"))
import score_locked as S  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다
from read_seq import parse_list as parse_list_keys  # noqa: E402,F401

WORK = S.WORK; JUD = S.JUD; OUTV = WORK / "out"; OUT = OUTV / "runs"
VOL = "s15p31e109-564-lock2confirm"
BUDGET = int(os.environ.get("OPUS_BUDGET", "2000"))
ARMS = {"nc": "후보: 1-바 방식 (다). 구간 자유 답(도구 금지 문장 뺌) → 두 구간 이상 나온 이름으로 목록 → 그 목록과 none에서 고르기",
        "bl": "기준선: 채택이 취소된 방식 그대로. 영상 목록(재료+도구) → 그 목록에서 고르기"}
STEPS = {"bl": ("list", "pick_bl"), "nc": ("free_nc", "pick_nc")}
RUNS = ("r1", "r2")


def sel():
    return json.loads((ME / "selection.json").read_text(encoding="utf-8"))["clips"]


def ds_info():
    SEG = {c: [tuple(x) for x in v] for c, v in json.loads((OUTV / "segments.json").read_text(encoding="utf-8")).items()}
    clips = [c["clip"] for c in sel()]
    units = CC.defaultdict(list); groups = CC.defaultdict(list); orient = CC.defaultdict(list)
    for c in sel():
        units[c["source_key"]].append(c["clip"]); groups[c["source_group"][-8:]].append(c["clip"])
        orient["세로" if c["height"] > c["width"] else "가로"].append(c["clip"])
    fr = lambda c, t: WORK / "frames/1280" / c / f"{t:05d}.jpg"
    return dict(SEG=SEG, clips=clips, units=dict(units), clip_units={c: [c] for c in clips}, groups=dict(groups), orient=dict(orient), fr=fr)


def have_runs(out=None):
    out = out or OUT / "lock2"
    return [r for r in RUNS if (out / r / "run.json").exists()]


def names_of(run, arm, D, out=None):
    return S.sparse_names(S.rows_of((out or OUT / "lock2") / run / f"pick_{arm}.jsonl"), D["SEG"], D["clips"])


def v_jobs(arm, D, out=None):
    v = {}
    for run in have_runs(out):
        A = names_of(run, arm, D, out)
        for c in D["clips"]:
            for i, nm in enumerate(S.seg_names(A[c], D["SEG"][c])):
                if nm not in ("", "other"):
                    v[(S.CHECKER, c, i, nm)] = 1
    return list(v)


def verify_cache():
    return S.cached(JUD / "verify_opus.jsonl")


def classify_table():
    d = S.classify_tables()   # 저장소의 앞 마디 분류표(이름 글자만 보고 나눈 것)
    if (JUD / "classify.json").exists():
        d.update(json.loads((JUD / "classify.json").read_text(encoding="utf-8")))
    return d


def need_classify(D):
    cls = classify_table(); names = set()
    for run in have_runs():
        for arm in ARMS:
            A = names_of(run, arm, D); names |= {n for c in A for n in A[c]}
    return sorted(n for n in names - S.EMPTY if n not in cls)


def used():
    return len(S.rows_of(JUD / "calls.log"))


def do_status():
    D = ds_info(); have = verify_cache(); out = {}; allnew = set()
    for arm in ARMS:
        v = v_jobs(arm, D); new = [j for j in v if j not in have]; allnew |= set(new)
        out[arm] = dict(total=len(v), need=len(new))
    out["need_unique"] = len(allnew); out["need_classify"] = len(need_classify(D)); out["runs"] = have_runs()
    out["segments"] = sum(len(v) for v in D["SEG"].values())
    calls = S.rows_of(JUD / "calls.log")
    out["calls"] = dict(opus=len(calls), ok=sum(r["ok"] for r in calls), cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2))
    print(json.dumps(out, ensure_ascii=False, indent=1)); return out


def do_classify():
    D = ds_info(); p = JUD / "classify.json"
    for _ in range(3):
        got = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        todo = [n for n in need_classify(D) if n not in got]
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
    print("분류 못 함", len(need_classify(D)))


def do_call(workers=int(os.environ.get("WORKERS", "6"))):
    VP = JUD / "verify_opus.jsonl"; D = ds_info(); SEG = D["SEG"]; fr = D["fr"]

    def bv(j):
        _, c, i, nm = j; a, b = SEG[c][i]
        shown = "nothing (the hands are not handling anything)" if nm == "none" else nm   # 1-바 score_seq.py do_call과 같음
        return [fr(c, S.rep(a, b))], S.P["verify"].format(name=shown)
    for _ in range(2):   # 판정을 읽지 못한 줄은 한 번 더 부른다
        for arm in ("nc", "bl"):
            have = verify_cache()
            todo = [j for j in v_jobs(arm, D) if j not in have]
            left = BUDGET - used()
            if left <= 0:
                print("호출 상한", BUDGET, "도달: 멈춤"); return
            todo = todo[:left]
            print(arm, "부를 것", len(todo), time.strftime("%H:%M:%S"), flush=True)
            if todo:
                S.run(VP, todo, bv, S.opus, lambda t: bool(S.verdict(t)), workers)
            if S.past_deadline():
                print("마감 지남: 새 호출 멈춤"); return


# ---------- 채점 ----------
def texts(p, key=("clip", "seg")):
    return {tuple(r[k] for k in key): r["text"] for r in S.rows_of(p)}


def same_runs(arm, out=None):
    out = out or OUT / "lock2"
    if len(have_runs(out)) < 2:
        return None
    o = {}
    for st in STEPS[arm]:
        a = texts(out / "r1" / f"{st}.jsonl"); b = texts(out / "r2" / f"{st}.jsonl")
        o[st] = [sum(a.get(k) == b[k] for k in b), len(b)]
    if arm == "nc":
        la = json.loads((out / "r1/lists.json").read_text(encoding="utf-8"))["nc"]; lb = json.loads((out / "r2/lists.json").read_text(encoding="utf-8"))["nc"]
        o["lists"] = [sum(la.get(c) == lb[c] for c in lb), len(lb)]
    o["all_same"] = all(v[0] == v[1] for v in o.values())
    return o


def avg_R(Rs, clips):
    return dict(per={c: dict(yes=sum(R["per"][c]["yes"] for R in Rs) / len(Rs), segs=Rs[0]["per"][c]["segs"]) for c in clips})


def score_core(D, V, cls, out=None):
    """두 방식의 교차 확인 값·차이·95% 구간. 재료 기준 목록이 없으므로 없는 재료 칸은 0으로 두고 쓰지 않는다(PREREG 3절)."""
    clips = D["clips"]; SEG = D["SEG"]; runs = have_runs(out)
    noref = {c: set() for c in clips}
    MR = {run: {arm: S.measure(names_of(run, arm, D, out), SEG, clips, V, {}, cls, noref) for arm in ARMS} for run in runs}
    res = dict(segments=sum(len(v) for v in SEG.values()), clips=len(clips), units=len(D["units"]), runs=runs, arms={})
    RB = {}
    for arm in ARMS:
        sr = same_runs(arm, out); use_mean = bool(sr) and not sr["all_same"]
        RB[arm] = avg_R([MR[r][arm] for r in runs], clips) if use_mean else MR[runs[0]][arm]
        per_run = {}
        for run in runs:
            t = MR[run][arm]["total"]
            seg_nm = [nm for c in clips for nm in S.seg_names(names_of(run, arm, D, out)[c], SEG[c])]
            tool = sum(1 for nm in seg_nm if nm not in S.EMPTY and cls.get(nm) != "ingredient")
            nonec = sum(1 for nm in seg_nm if nm == "none")
            sub = lambda cs, a=arm, r=run: [sum(MR[r][a]["per"][c]["yes"] for c in cs), sum(MR[r][a]["per"][c]["segs"] for c in cs)]
            per_run[run] = dict(yes=t["yes"], segs=t["segs"], yes_rate=t["yes_rate"], no=t["no"], unsure=t["unsure"], blank=t["blank"],
                                none_segs=nonec, other_segs=t["other"], empty_segs=t["empty"], tool_segs=tool, tool_or_none_segs=tool + nonec,
                                unclassified=t["unclassified"],
                                by_group={g: sub(cs) for g, cs in D["groups"].items()}, by_orient={g: sub(cs) for g, cs in D.get("orient", {}).items()},
                                per_clip={c: [MR[run][arm]["per"][c]["yes"], MR[run][arm]["per"][c]["segs"]] for c in clips})
        rates = [per_run[r]["yes_rate"] for r in runs]
        res["arms"][arm] = dict(desc=ARMS[arm], runs_same=sr, value_is_mean_of_runs=use_mean, value=(sum(rates) / len(rates)) if use_mean else rates[0],
                                run_diff=(rates[1] - rates[0]) if len(rates) > 1 else None, per_run=per_run)
    R = {"nc": RB["nc"], "bl": RB["bl"]}
    res["diff_nc_minus_bl"] = res["arms"]["nc"]["value"] - res["arms"]["bl"]["value"]
    res["ci95_by_original"] = list(S.boot_by(R, "nc", "bl", D["units"], 2000, 20261111))
    res["ci95_by_clip"] = list(S.boot_by(R, "nc", "bl", D["clip_units"], 2000, 20261111))
    return res


def do_score():
    if (ME / "results.json").exists():
        print("results.json이 이미 있다: 채점은 한 번만 한다(PREREG 4절). 멈춤"); sys.exit(3)
    D = ds_info(); cls = classify_table(); V = {k: S.verdict(r["text"]) for k, r in verify_cache().items()}
    miss = {arm: sum(j not in V for j in v_jobs(arm, D)) for arm in ARMS}
    miss["unclassified"] = len(need_classify(D)); miss["runs_missing"] = 2 - len(have_runs())
    print("빠진 것", miss)
    if any(miss.values()) and "--partial-ok" not in sys.argv:
        print("채점하지 않음: 빠진 호출이나 실행이 있다"); sys.exit(2)
    res = dict(missing=miss, lock2=score_core(D, V, cls))
    Lk = res["lock2"]; nc = Lk["arms"]["nc"]["value"]
    c1 = nc >= 0.790; c2 = Lk["diff_nc_minus_bl"] >= 0.03
    res["criteria"] = dict(c1_nc_ge_0790=c1, c2_nc_minus_bl_ge_003=c2, adopt=c1 and c2)
    idx = {c: f"#{i + 1}" for i, c in enumerate(D["clips"])}
    res["clip_index"] = idx
    res["pod_summary"] = {r: json.loads((OUT / "lock2" / r / "run.json").read_text(encoding="utf-8")) for r in have_runs()}
    calls = S.rows_of(JUD / "calls.log")
    res["usage"] = dict(opus_calls=len(calls), opus_ok=sum(r["ok"] for r in calls), opus_cost_usd_equiv=round(sum(r.get("cost_usd") or 0 for r in calls), 2),
                        first=time.strftime("%H:%M:%S", time.localtime(min(r["t"] for r in calls))) if calls else None,
                        last=time.strftime("%H:%M:%S", time.localtime(max(r["t"] for r in calls))) if calls else None)
    res["scored_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ME / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    names = {run: {arm: {c: S.seg_names(names_of(run, arm, D)[c], D["SEG"][c]) for c in D["clips"]} for arm in ARMS} for run in have_runs()}
    (JUD / "results_full.json").write_text(json.dumps(dict(res, names=names), ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(res)


def frac(v):
    return f"{v[0]:g}/{v[1]} = {v[0] / max(1, v[1]):.3f}"


def write_md(res):
    d = res["lock2"]; A = d["arms"]; c = res["criteria"]
    L = ["# 마디 1-사 결과 (score_lock2.py가 만든 파일, 채점 1회)", "",
         "- **교차 확인**: 구간 가운데 Opus(`claude-opus-5-5`, medium)가 1280픽셀 구간 대표 사진 1장과 그 방식이 고른 이름을 보고 '맞다'고 답한 구간의 비율(맞다 구간 수 / 구간 수). 사람 정답이 아니라 다른 모델의 판단이다. 높을수록 좋다.",
         "- **값**: 같은 포드에서 두 번(`r1`, `r2`) 돌린 답이 글자까지 같으면 `r1`의 값, 다르면 두 실행의 평균.",
         "- **도구 / none 답 구간**: 고른 이름이 재료가 아니라고 분류된 이름(도구·그릇 등, Opus가 이름 글자만 보고 분류)인 구간 수 / `none`인 구간 수.", "",
         f"자료: 마디 `5-1`의 새로 잠근 클립 {d['clips']}개(원본 영상 {d['units']}편 = 채널 {d['units']}개), 구간 {d['segments']}개. 실행 {', '.join(d['runs'])}.", "",
         "| 방식 | 교차 확인 값 | r1 맞다/구간 | r2 맞다/구간 | 두 실행 글자 같음 | 아니다 / 판단 불가 | 도구 답 / none 답 |", "|---|---|---|---|---|---|---|"]
    for k in ("nc", "bl"):
        a = A[k]; r1 = a["per_run"]["r1"]; r2 = a["per_run"].get("r2"); sr = a["runs_same"]
        srs = "-" if sr is None else ("**같음** (" + ", ".join(f"{st} {v[0]}/{v[1]}" for st, v in sr.items() if st != "all_same") + ")" if sr["all_same"] else "다름: " + ", ".join(f"{st} {v[0]}/{v[1]}" for st, v in sr.items() if st != "all_same"))
        L.append(f"| `{k}` {'후보' if k == 'nc' else '기준선'} | **{a['value']:.4f}**{' (평균)' if a['value_is_mean_of_runs'] else ''} | {r1['yes']}/{r1['segs']} | {(str(r2['yes']) + '/' + str(r2['segs'])) if r2 else '-'} | {srs} | {r1['no']} / {r1['unsure']} | {r1['tool_segs']} / {r1['none_segs']} |")
    L += ["", f"- **차이(후보 − 기준선)**: {res['lock2']['diff_nc_minus_bl']:+.4f}",
          f"- 95% 구간(원본 영상 {d['units']}편 단위 부트스트랩 2,000회, 시드 20261111): {d['ci95_by_original'][0]:+.3f} ~ {d['ci95_by_original'][1]:+.3f}",
          f"- 참고 95% 구간(클립 {d['clips']}개 단위): {d['ci95_by_clip'][0]:+.3f} ~ {d['ci95_by_clip'][1]:+.3f}", "",
          "## 채택 조건 (PREREG 4절, 둘 다 지켜야 채택)", "",
          f"- ① 후보 교차 확인 {A['nc']['value']:.4f} ≥ 0.790 → **{'지킴' if c['c1_nc_ge_0790'] else '못 지킴'}**",
          f"- ② 후보 − 기준선 {res['lock2']['diff_nc_minus_bl']:+.4f} ≥ +0.03(점 추정) → **{'지킴' if c['c2_nc_minus_bl_ge_003'] else '못 지킴'}**",
          f"- ⇒ **{'채택' if c['adopt'] else '채택 안 함'}** (판정은 조율 세션이 장부에 적는다)", "",
          "이미 아는 것(판정에 안 씀): 후보는 공개 1인칭 영상 11편에서 0.807로 기준선 0.847보다 낮다(마디 `1-바`).", ""]
    for title, key in (("채널(`source_group` 끝 8자, 채널마다 원본 1편)별 교차 확인(r1)", "by_group"), ("세로·가로 영상별 교차 확인(r1)", "by_orient")):
        gs = list(A["bl"]["per_run"]["r1"][key])
        L += [f"## {title}", "", "| 방식 | " + " | ".join(gs) + " |", "|---|" + "---|" * len(gs)]
        for k in ("nc", "bl"):
            L.append(f"| `{k}` | " + " | ".join(frac(A[k]["per_run"]["r1"][key][g]) for g in gs) + " |")
        L.append("")
    L += ["## 클립별(r1): 맞다/구간", "", "| 클립 | 후보 `nc` | 기준선 `bl` |", "|---|---|---|"]
    for cl, n in res["clip_index"].items():
        L.append(f"| {n} `{cl}` | {A['nc']['per_run']['r1']['per_clip'][cl][0]}/{A['nc']['per_run']['r1']['per_clip'][cl][1]} | {A['bl']['per_run']['r1']['per_clip'][cl][0]}/{A['bl']['per_run']['r1']['per_clip'][cl][1]} |")
    u = res["usage"]
    L += ["", f"Opus 호출(이 마디, 분류 포함): {u['opus_calls']}회(성공 {u['opus_ok']}), 정가 환산 {u['opus_cost_usd_equiv']}달러(구독이라 실지출 0), {u['first']}~{u['last']}. 빠진 것 {res['missing']}. 채점 {res['scored_at']}."]
    (ME / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


# ---------- 볼륨 ----------
def s3():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    return s3vol


def get_prefix(v, pre, dst):
    n = 0; kw = dict(Bucket=v.B, Prefix=pre)
    while True:
        r = v.s3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            p = dst / o["Key"][len(pre):]; p.parent.mkdir(parents=True, exist_ok=True)
            v.s3.download_file(v.B, o["Key"], str(p)); n += 1
        if not r.get("IsTruncated"):
            break
        kw["ContinuationToken"] = r["NextContinuationToken"]
    return n


def do_fetch():
    import tarfile
    v = s3()
    print("받은 파일", get_prefix(v, f"{VOL}/out/", OUTV))
    tp = WORK / "frames_rep.tar"; v.s3.download_file(v.B, f"{VOL}/frames_rep.tar", str(tp))
    with tarfile.open(tp) as t:
        ms = [m for m in t.getmembers() if m.name.startswith("frames/1280/") or m.name.startswith("./frames/1280/")]
        t.extractall(WORK, members=ms)
    tp.unlink(); print("사진 1280", len(ms))


def do_sync():
    v = s3(); n = 0
    for p in JUD.iterdir():
        if p.is_file():
            v.s3.upload_file(str(p), v.B, f"{VOL}/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


# ---------- 실행 전 재현 확인 ----------
def do_check():
    """CHECK_WORK(저장소 밖)에 1-바 입력을 두고, 이 파일의 score_core가 1-바 results.json의 35클립 bl·nc 값과 차이 구간을 다시 내는지 본다. 모델 호출 없음.
      CHECK_WORK/segments.json         볼륨 s15p31e109-564-locked/out/segments.json
      CHECK_WORK/runs/r1/{list,pick_bl,free_nc,pick_nc}.jsonl, lists.json, run.json   볼륨 s15p31e109-564-ingfix-seq/out/runs/locked/r1/ (r2도 같이)
      CHECK_WORK/judge/*.jsonl         볼륨 s15p31e109-564-{locked,ingfix,rerun,ingfix-seq}/judge/verify_opus.jsonl
    1-바는 이 밖에 저장소의 lora·selflist·svcinput 답도 합쳤지만 35클립 bl·nc의 (사진, 이름) 답은 위 네 곳에 다 있어야 한다(빠지면 missing으로 적는다)."""
    CW = pathlib.Path(os.environ["CHECK_WORK"])
    L = json.loads((ME.parent / "20261112_S15P31E109-564_locked_score/selection.json").read_text(encoding="utf-8"))["clips"]
    SEG = {c: [tuple(x) for x in v] for c, v in json.loads((CW / "segments.json").read_text(encoding="utf-8")).items()}
    units = CC.defaultdict(list); groups = CC.defaultdict(list)
    for c in L:
        units[c["source_key"]].append(c["clip"]); groups[c["source_group"][-8:]].append(c["clip"])
    clips = [c["clip"] for c in L]
    D = dict(SEG=SEG, clips=clips, units=dict(units), clip_units={c: [c] for c in clips}, groups=dict(groups))
    V = {}
    for p in sorted((CW / "judge").glob("*.jsonl")):
        V.update({k: S.verdict(r["text"]) for k, r in S.cached(p).items()})
    out = CW / "runs"
    miss = {arm: sum(j not in V for j in v_jobs(arm, D, out)) for arm in ARMS}
    res = score_core(D, V, {}, out)
    want = json.loads((ME.parent / "20261112_S15P31E109-564_ingredient_fix_seq/results.json").read_text(encoding="utf-8"))["datasets"]["locked"]["arms"]
    got = {k: [res["arms"][k]["per_run"]["r1"]["yes"], res["arms"][k]["per_run"]["r1"]["segs"]] for k in ARMS}
    exp = {k: [want[k]["per_run"]["r1"]["yes"], want[k]["per_run"]["r1"]["segs"]] for k in ARMS}
    ci_want = want["nc"]["ci95_vs_bl"]
    rep_ = dict(missing=miss, got=got, expected_1ba=exp, ci_got=res["ci95_by_original"], ci_expected_1ba=ci_want,
                runs_same={k: res["arms"][k]["runs_same"] for k in ARMS},
                passed=got == exp and all(abs(a - b) < 1e-9 for a, b in zip(res["ci95_by_original"], ci_want)))
    (ME / "check_step0.json").write_text(json.dumps(rep_, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep_, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dict(check=do_check, fetch=do_fetch, status=do_status, classify=do_classify, call=do_call, score=do_score, sync=do_sync)[sys.argv[1]]()
