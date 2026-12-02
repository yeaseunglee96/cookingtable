"""마디 1-아 채점. 정의는 PREREG.md 4~6절. Opus 호출·답 읽기·부트스트랩 식은 ../20261112_S15P31E109-564_ingredient_fix/score_locked.py를 불러 쓴다.

WORK(저장소 밖, 환경 변수. 구성은 README.md 4절):
  locked/{jobs.json, frames/1280/}   ek11/{jobs.json, frames/1280/}
  prior/verify_<마디>.jsonl          앞 마디들의 Opus 교차 확인 답(볼륨 s15p31e109-564-*/judge/). 다시 부르지 않는다
  prior/seq_r1/<자료>/pick_nc.jsonl  1-바 r1 방식 (다)의 고르기 답(글자 비교와 (다) 값)
  out/main/<자료>/{greedy,score}.jsonl  이 마디 포드 판독(볼륨 s15p31e109-564-topk/out/main/)
  judge/                             이 마디의 새 Opus 답(verify_opus.jsonl, calls.log)

python topk.py fetch     볼륨에서 포드 판독을 받는다
python topk.py check     포드 판독 확인(탐욕 답이 1-바와 같은가, 앞부분 토큰 불일치, 1등과 탐욕 답이 같은가). 모델 호출 없음
python topk.py s1call    1단계 Opus 교차 확인(순위 1 → 2 → … 5, 앞 순위가 '맞다'면 멈춤)
python topk.py s1score   1단계 천장 값과 판정(stage1.json). '자리 없음'이면 여기서 끝
python topk.py s2call11  2단계: 11편에서 벌점 후보마다 이어 붙인 이름의 Opus 확인
python topk.py s2pick    2단계: 11편으로 벌점 값 하나를 정해 lambda.json에 고정
python topk.py s2call35  2단계: 고정한 벌점을 35클립에 한 번 적용한 이름의 Opus 확인
python topk.py s2score   2단계 값과 판정(stage2.json)
python topk.py report    results.json, results.md
python topk.py sync      WORK/judge/를 볼륨 s15p31e109-564-topk/judge/에 올린다
"""
import collections as CC, json, math, os, pathlib, sys, time

ME = pathlib.Path(__file__).resolve().parent
FIX = ME.parent / "20261112_S15P31E109-564_ingredient_fix"
os.environ.setdefault("DEADLINE", "2026-11-13T09:00:00")
sys.path.insert(0, str(FIX))
import score_locked as S  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다

WORK = S.WORK; JUD = S.JUD; PRI = WORK / "prior"; OUT = WORK / "out/main"
BUDGET = int(os.environ.get("OPUS_BUDGET", "2500"))
K = 5
LAMBDAS = [0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0]
BASE = {"locked": (893, 1095), "ek11": (222, 275)}   # 1-바 r1 방식 (다)의 교차 확인(맞다 구간 / 구간)
PRIORS = ["locked", "ingfix", "rerun", "ingfix-seq", "lora", "selflist", "svcinput"]
UNSEEN = ("", "other")   # 확인하지 않는 답(맞다로 세지 않음)


def ds_info(ds):
    J = json.loads((WORK / ds / "jobs.json").read_text(encoding="utf-8"))
    jobs = sorted(J["jobs"], key=lambda j: (j["clip"], j["seg"]))
    for j in jobs:
        assert j["t"] == S.rep(j["a"], j["b"]), "구간 대표 초가 rep(a, b)와 다르다"
    if ds == "locked":
        clips = S.CLIPS()
        units = CC.defaultdict(list)
        for c in S.sel():
            units[c["source_key"]].append(c["clip"])
        units = dict(units)
    else:
        clips = S.ALL11; units = {c: [c] for c in clips}
    segs = {c: [j for j in jobs if j["clip"] == c] for c in clips}
    for c in clips:
        assert [j["seg"] for j in segs[c]] == list(range(len(segs[c]))), "구간 번호가 0부터 이어지지 않는다"
    return dict(clips=clips, segs=segs, units=units, fr=lambda c, t: WORK / ds / "frames/1280" / c / f"{t:05d}.jpg")


def rows(p):
    return S.rows_of(p)


def greedy(ds):
    return {(r["clip"], r["seg"]): S.parse_obj(r["text"]) for r in rows(OUT / ds / "greedy.jsonl")}


def prior_nc(ds):
    return {(r["clip"], r["seg"]): r["text"] for r in rows(PRI / "seq_r1" / ds / "pick_nc.jsonl")}


def ranked(ds):
    """구간 → 후보 (이름, 확률) 확률 큰 순. 확률이 같으면 후보 순서(목록 순서, 그다음 none, other)."""
    out = {}
    for r in rows(OUT / ds / "score.jsonl"):
        items = list(r["cands"].items())
        order = sorted(range(len(items)), key=lambda i: (-items[i][1]["lp"], i))
        out[(r["clip"], r["seg"])] = [(items[i][0], items[i][1]["p"], items[i][1]["lp"]) for i in order]
    return out


def verify_cache():
    d = {}
    for p in [S.FJ / "runs/verify_opus.jsonl", S.LORA / "runs/verify_opus.jsonl"] + [PRI / f"verify_{n}.jsonl" for n in PRIORS] + [JUD / "verify_opus.jsonl"]:
        d.update(S.cached(p))
    return d


def V():
    return {k: S.verdict(r["text"]) for k, r in verify_cache().items()}


def key(c, i, nm):
    return (S.CHECKER, c, i, nm)


def used():
    return len(rows(JUD / "calls.log"))


def call(ds, todo, workers=int(os.environ.get("WORKERS", "6"))):
    D = ds_info(ds); have = verify_cache()
    todo = [j for j in dict.fromkeys(todo) if j not in have and j[3] not in UNSEEN]
    left = BUDGET - used()
    if left <= 0:
        print("호출 상한", BUDGET, "도달: 멈춤"); return 0
    todo = todo[:left]
    print(ds, "부를 것", len(todo), time.strftime("%H:%M:%S"), flush=True)

    def bv(j):
        _, c, i, nm = j; t = D["segs"][c][i]["t"]
        shown = "nothing (the hands are not handling anything)" if nm == "none" else nm
        return [D["fr"](c, t)], S.P["verify"].format(name=shown)
    if todo:
        S.run(JUD / "verify_opus.jsonl", todo, bv, S.opus, lambda t: bool(S.verdict(t)), workers)
    return len(todo)


# ---------- 확인 ----------
def do_check():
    out = {}
    for ds in ("locked", "ek11"):
        D = ds_info(ds); G = greedy(ds); P0 = prior_nc(ds); RK = ranked(ds)
        gt = {(r["clip"], r["seg"]): r["text"] for r in rows(OUT / ds / "greedy.jsonl")}
        run = json.loads((OUT / ds / "run.json").read_text(encoding="utf-8"))
        n = sum(len(v) for v in D["segs"].values())
        top1_eq = sum(1 for k, v in RK.items() if v[0][0] == G[k])
        g_in_cands = sum(1 for k, v in RK.items() if G[k] in [x[0] for x in v])
        g_rank = CC.Counter(next((r + 1 for r, x in enumerate(RK[k]) if x[0] == G[k]), 0) for k in RK)
        out[ds] = dict(segs=n, greedy_rows=len(G), score_rows=len(RK), greedy_same_text_as_1ba=sum(gt.get(k) == P0[k] for k in P0), of=len(P0),
                       prefix_mismatch=run.get("prefix_mismatch", 0), top1_equals_greedy=top1_eq, greedy_in_candidates=g_in_cands,
                       greedy_rank_hist=dict(sorted(g_rank.items())), cands_per_seg=round(sum(len(v) for v in RK.values()) / max(1, len(RK)), 2),
                       top1_p_mean=round(sum(v[0][1] for v in RK.values()) / max(1, len(RK)), 4), score_calls=run.get("score_calls"), wall_s=run.get("wall_s"))
    (ME / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1)); return out


# ---------- 1단계 ----------
def s1_state(ds, Vd):
    """구간마다: 1등 판정, 2~5등 가운데 '맞다'가 있는가, 아직 확인이 필요한 다음 이름."""
    D = ds_info(ds); RK = ranked(ds); st = {}
    for c in D["clips"]:
        for i, j in enumerate(D["segs"][c]):
            top = [x[0] for x in RK[(c, i)][:K]]
            vs = [Vd.get(key(c, i, nm), "") if nm not in UNSEEN else "-" for nm in top]
            need = None
            for r, (nm, v) in enumerate(zip(top, vs)):
                if v == "yes":
                    break
                if v == "":
                    need = key(c, i, nm); break
            st[(c, i)] = dict(top=top, v=vs, need=need, top1_yes=vs[0] == "yes", fix=vs[0] != "yes" and "yes" in vs[1:])
    return st


def do_s1call():
    for _ in range(K + 1):
        Vd = V(); todo = {ds: [s["need"] for s in s1_state(ds, Vd).values() if s["need"]] for ds in ("locked", "ek11")}
        if not any(todo.values()):
            print("1단계 확인 끝"); return
        for ds in ("locked", "ek11"):
            if todo[ds] and call(ds, todo[ds]) == 0 and used() >= BUDGET:
                return


def s1_value(ds, Vd):
    D = ds_info(ds); st = s1_state(ds, Vd); G = greedy(ds)
    n = len(st); y1 = sum(s["top1_yes"] for s in st.values()); fx = sum(s["fix"] for s in st.values())
    gy = sum(Vd.get(key(c, i, G[(c, i)])) == "yes" for (c, i) in st if G[(c, i)] not in UNSEEN)
    # 탐욕 답 기준의 천장: 탐욕 답이 '맞다'가 아닌 구간 가운데 상위 5개 안에 '맞다'가 있는 구간
    gfix = sum(1 for (c, i), s in st.items() if not (G[(c, i)] not in UNSEEN and Vd.get(key(c, i, G[(c, i)])) == "yes") and "yes" in s["v"])
    missing = sum(1 for s in st.values() if s["need"])
    by_rank = CC.Counter(next(r + 1 for r, v in enumerate(s["v"]) if v == "yes") for s in st.values() if s["fix"])
    return dict(segs=n, top1_yes=y1, fixable=fx, ceiling=(y1 + fx) / n, greedy_yes=gy, greedy_value=gy / n,
                greedy_fixable=gfix, greedy_ceiling=(gy + gfix) / n, fix_found_at_rank=dict(sorted(by_rank.items())), missing=missing,
                top1_not_greedy=sum(1 for (c, i), s in st.items() if s["top"][0] != G[(c, i)]))


def do_s1score():
    Vd = V(); res = {ds: s1_value(ds, Vd) for ds in ("locked", "ek11")}
    if any(r["missing"] for r in res.values()):
        print("빠진 확인이 있어 판정하지 않음", {k: v["missing"] for k, v in res.items()}); sys.exit(2)
    base = BASE["locked"][0] / BASE["locked"][1]
    res["gate"] = dict(base_locked=base, ceiling_locked=res["locked"]["ceiling"], diff=res["locked"]["ceiling"] - base,
                       room=res["locked"]["ceiling"] - base >= 0.03)
    res["opus_calls_so_far"] = used(); res["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ME / "stage1.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


# ---------- 2단계 ----------
def viterbi(cands, lam):
    """cands: 구간 순서대로 [(이름, 로그 확률)] (상위 5개, 확률은 후보 전체로 정규화한 값의 로그).
    점수 = Σ log p(이름_i) − lam × (이웃 구간의 이름이 다른 곳의 수). 점수가 가장 큰 이름의 줄. 같으면 앞 구간의 순위가 높은 쪽."""
    prev = {nm: (lp, [nm]) for nm, lp in cands[0]}
    order0 = [nm for nm, _ in cands[0]]
    for seg in cands[1:]:
        cur = {}
        for nm, lp in seg:
            best = None
            for pn in order0:
                s, path = prev[pn]
                v = s + lp - (lam if pn != nm else 0.0)
                if best is None or v > best[0] + 1e-12:
                    best = (v, path + [nm])
            cur[nm] = best
        prev = cur; order0 = [nm for nm, _ in seg]
    best = None
    for nm in order0:   # 마지막 구간: 점수가 가장 큰 끝 이름, 같으면 순위가 높은 쪽
        if best is None or prev[nm][0] > best[0] + 1e-12:
            best = prev[nm]
    return best[1]


def smooth(ds, lam):
    D = ds_info(ds); RK = ranked(ds); out = {}
    for c in D["clips"]:
        cs = [[(nm, math.log(max(p, 1e-300))) for nm, p, _ in RK[(c, i)][:K]] for i in range(len(D["segs"][c]))]
        for i, nm in enumerate(viterbi(cs, lam)):
            out[(c, i)] = nm
    return out


def jobs_for(ds, names):
    return [key(c, i, nm) for (c, i), nm in names.items() if nm not in UNSEEN]


def measure(ds, names, Vd):
    D = ds_info(ds); per = {}
    for c in D["clips"]:
        n = [names[(c, i)] for i in range(len(D["segs"][c]))]
        v = [Vd.get(key(c, i, nm), "") if nm not in UNSEEN else "" for i, nm in enumerate(n)]
        per[c] = dict(yes=v.count("yes"), no=v.count("no"), unsure=v.count("unsure"), blank=v.count(""), segs=len(n),
                      changes=sum(1 for i in range(len(n) - 1) if n[i] != n[i + 1]), none=n.count("none"), other=n.count("other"))
    t = {f: sum(per[c][f] for c in D["clips"]) for f in per[D["clips"][0]]}
    t["yes_rate"] = t["yes"] / t["segs"]
    return dict(total=t, per=per)


def erased_real_changes(ds, before, after, Vd):
    """탐욕 답에서 이웃 두 구간의 이름이 다르고 Opus가 두 이름 모두 '맞다'고 한 곳(실제로 다루는 것이 바뀐 곳) 가운데, 이어 붙인 뒤 두 구간의 이름이 같아진 곳."""
    D = ds_info(ds); real = erased = 0
    for c in D["clips"]:
        for i in range(len(D["segs"][c]) - 1):
            a, b = before[(c, i)], before[(c, i + 1)]
            if a != b and a not in UNSEEN and b not in UNSEEN and Vd.get(key(c, i, a)) == "yes" and Vd.get(key(c, i + 1, b)) == "yes":
                real += 1; erased += after[(c, i)] == after[(c, i + 1)]
    return dict(real_changes=real, erased=erased)


def do_s2call11():
    assert json.loads((ME / "stage1.json").read_text(encoding="utf-8"))["gate"]["room"], "1단계가 '자리 없음'이라 2단계를 하지 않는다"
    todo = [j for lam in LAMBDAS for j in jobs_for("ek11", smooth("ek11", lam))]
    call("ek11", todo)


def do_s2pick():
    Vd = V(); G = greedy("ek11"); rows_ = []
    for lam in LAMBDAS:
        nm = smooth("ek11", lam); m = measure("ek11", nm, Vd)["total"]
        miss = sum(1 for j in jobs_for("ek11", nm) if j not in Vd)
        rows_.append(dict(lam=lam, yes=m["yes"], segs=m["segs"], yes_rate=m["yes_rate"], changes=m["changes"], missing=miss))
    assert not any(r["missing"] for r in rows_), "빠진 확인이 있다"
    best = max(rows_, key=lambda r: (r["yes"], -r["lam"]))
    res = dict(rule="11편 교차 확인 맞다 수가 가장 큰 벌점, 같으면 작은 벌점", grid=rows_, chosen=best["lam"], greedy_changes=measure("ek11", G, Vd)["total"]["changes"],
               at=time.strftime("%Y-%m-%d %H:%M:%S"))
    (ME / "lambda.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def do_s2call35():
    lam = json.loads((ME / "lambda.json").read_text(encoding="utf-8"))["chosen"]
    call("locked", jobs_for("locked", smooth("locked", lam)))


def do_s2score():
    lam = json.loads((ME / "lambda.json").read_text(encoding="utf-8"))["chosen"]; Vd = V(); res = dict(lam=lam)
    for ds in ("locked", "ek11"):
        D = ds_info(ds); G = greedy(ds); A = smooth(ds, lam)
        miss = sum(1 for j in jobs_for(ds, A) + jobs_for(ds, G) if j not in Vd)
        mg, ma = measure(ds, G, Vd), measure(ds, A, Vd)
        R = {"after": ma, "before": mg}
        lo, hi = S.boot_by(R, "after", "before", D["units"], 2000, 20261111)
        res[ds] = dict(missing=miss, before=mg["total"], after=ma["total"], diff=ma["total"]["yes_rate"] - mg["total"]["yes_rate"], ci95=[lo, hi],
                       changed_segs=sum(1 for k in G if G[k] != A[k]), diff_vs_1ba=ma["total"]["yes_rate"] - BASE[ds][0] / BASE[ds][1],
                       **erased_real_changes(ds, G, A, Vd), unit=("원본 영상 16편" if ds == "locked" else "영상 11편"))
    L, E = res["locked"], res["ek11"]
    res["criteria"] = dict(c1_locked_ge_base_plus_003=L["after"]["yes_rate"] >= BASE["locked"][0] / BASE["locked"][1] + 0.03,
                           c2_ek11_not_below_base_minus_001=E["after"]["yes_rate"] >= BASE["ek11"][0] / BASE["ek11"][1] - 0.01)
    res["criteria"]["passed"] = all(res["criteria"].values())
    res["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ME / "stage2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def do_sync():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    n = 0
    for p in JUD.iterdir():
        if p.is_file():
            s3vol.s3.upload_file(str(p), s3vol.B, f"s15p31e109-564-topk/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


def do_fetch():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    pre = "s15p31e109-564-topk/out/main/"; n = 0; kw = dict(Bucket=s3vol.B, Prefix=pre)
    while True:
        r = s3vol.s3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            p = OUT / o["Key"][len(pre):]; p.parent.mkdir(parents=True, exist_ok=True)
            s3vol.s3.download_file(s3vol.B, o["Key"], str(p)); n += 1
        if not r.get("IsTruncated"):
            break
        kw["ContinuationToken"] = r["NextContinuationToken"]
    print("받은 파일", n)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dict(fetch=do_fetch, check=do_check, s1call=do_s1call, s1score=do_s1score, s2call11=do_s2call11, s2pick=do_s2pick, s2call35=do_s2call35,
         s2score=do_s2score, sync=do_sync)[sys.argv[1]]()
