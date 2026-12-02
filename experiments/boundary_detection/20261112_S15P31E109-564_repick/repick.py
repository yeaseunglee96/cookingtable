"""마디 1-자 채점. 정의는 PREREG.md. 2B 후보·확률·(다) 답은 마디 1-아(../20261112_S15P31E109-564_topk_smooth/topk.py)의 것을 그대로 읽고,
Opus 호출·답 읽기·부트스트랩 식은 ../20261112_S15P31E109-564_ingredient_fix/score_locked.py를 불러 쓴다.

WORK(저장소 밖, 환경 변수. 구성은 README.md):
  locked/{jobs.json, frames/1280/}   ek11/{jobs.json, frames/1280/}
  prior/verify_<마디>.jsonl          앞 마디들의 Opus 교차 확인 답(1-아 답은 verify_topk.jsonl). 다시 부르지 않는다
  prior/seq_r1/<자료>/pick_nc.jsonl  1-바 r1 방식 (다)의 고르기 답
  out/main/<자료>/{greedy,score}.jsonl   마디 1-아 포드 판독(볼륨 s15p31e109-564-topk/out/main/)
  out/yesno/<자료>/yesno.jsonl        이 마디 가지 (가) 포드 판독(볼륨 s15p31e109-564-repick/out/main/)
  judge/                              이 마디의 새 답(verify_opus.jsonl, pick_opus.jsonl, verify_luna.jsonl, calls.log)

python repick.py cands      1-아 확률 순위에서 구간별 후보(상위 5개에서 other를 뺀 것)를 WORK/cands/cands_<자료>.json으로 쓴다(잠가 둔 클립의 이름 글자라 저장소에 넣지 않고 볼륨 code/에만 올린다)
python repick.py fetch      볼륨에서 가지 (가) 포드 판독을 받는다
python repick.py check      가지 (가) 판독 확인(후보 수, 앞부분 토큰 불일치). 모델 호출 없음
python repick.py pickcall   가지 (나): Opus가 구간마다 후보 가운데 하나를 고른다
python repick.py vercall    두 가지가 고른 이름 가운데 아직 확인 안 된 (구간, 이름)을 Opus로 교차 확인한다(판 1)
python repick.py lunacall   가지 (나)가 (다)와 다른 이름을 고른 구간에서 두 이름을 Luna로 교차 확인한다
python repick.py rs11call   덧붙인 가지 (다) 순위로 이어 붙이기: 11편에서 alpha 네 값의 이름을 Opus로 확인
python repick.py rspick     11편으로 alpha 하나를 정해 alpha.json에 고정
python repick.py rs35call   고정한 alpha를 35클립에 한 번 적용한 이름의 Opus 확인
python repick.py score      값과 판정 재료(score.json)
python repick.py sync       WORK/judge/를 볼륨 s15p31e109-564-repick/judge/에 올린다
"""
import collections as CC, json, os, pathlib, re, subprocess, sys, time

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
sys.path.insert(0, str(BD / "20261112_S15P31E109-564_topk_smooth"))
os.environ.setdefault("DEADLINE", "2026-11-13T09:00:00")
import topk as TK  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다
S = TK.S

WORK = TK.WORK; JUD = TK.JUD; YN = WORK / "out/yesno"
BUDGET = int(os.environ.get("OPUS_BUDGET", "3000"))     # Opus 구독 호출 상한(고르기 + 교차 확인, 실패 재호출 포함)
LUNA_BUDGET = int(os.environ.get("LUNA_BUDGET", "800"))
PR = json.loads((ME / "pod/prompts_repick.json").read_text(encoding="utf-8"))
NONE_SHOWN = "nothing (the hands are not handling anything)"
BASE = TK.BASE   # (다): 35클립 893/1,095, 11편 222/275
DSS = ("locked", "ek11")
TK.PRIORS = TK.PRIORS + ["topk"]   # 1-아의 Opus 답(prior/verify_topk.jsonl)
TK.BUDGET = BUDGET
TK.used = lambda: used("opus")   # 상한은 Opus 호출(고르기 + 교차 확인)만 센다


def shown(nm):
    return NONE_SHOWN if nm == "none" else nm


def cands(ds):
    """구간 → 후보 이름(1-아 확률 순위 상위 5개에서 other를 뺀 것, 순위 순서)."""
    return {k: [nm for nm, _, _ in v[:TK.K] if nm != "other"] for k, v in TK.ranked(ds).items()}


def base_names(ds):
    return TK.greedy(ds)   # 1-아가 1-바 r1과 글자까지 같음을 확인한 탐욕 답 = (다)


def used(who):
    return sum(1 for r in TK.rows(JUD / "calls.log") if r.get("who") == who)


# ---------- 가지 (가) ----------
def yesno(ds):
    d = CC.defaultdict(dict)
    for r in TK.rows(YN / ds / "yesno.jsonl"):
        d[(r["clip"], r["seg"])][r["cand"]] = r
    return d


def pick_ga(ds):
    """'예' 확률이 가장 큰 후보. 같으면 1-아 순위가 높은 쪽."""
    C = cands(ds); Y = yesno(ds); out = {}
    for k, cs in C.items():
        best = None
        for nm in cs:
            p = Y[k][nm]["p_yes"]
            if best is None or p > best[0] + 1e-12:
                best = (p, nm)
        out[k] = best[1]
    return out


# ---------- 가지 (나) ----------
def options(cs):
    """보여 줄 선택지: 이름은 알파벳 순서, none은 맨 뒤(2B 순위를 드러내지 않는다)."""
    return sorted(n for n in cs if n != "none") + (["none"] if "none" in cs else [])


def parse_choice(text, cs):
    m = None
    for g in re.finditer(r"\{[^{}]*\}", text or "", re.S):
        try:
            v = json.loads(g.group(0)).get("choice")
            if isinstance(v, str):
                m = v
        except Exception:
            pass
    if m is None:
        return ""
    v = m.strip().lower().strip(" -\"'.")
    for nm in cs:
        if v == shown(nm).lower():
            return nm
    return ""


def pick_rows(ds):
    C = cands(ds); out = {}
    for r in TK.rows(JUD / "pick_opus.jsonl"):
        k = (r["key"][1], int(r["key"][2]))
        if r["key"][0] == ds and k in C:
            out.setdefault(k, []).append(r)
    return out


def pick_na(ds):
    """Opus가 고른 이름. 세 번 불러도 선택지 글자와 맞는 답이 없으면 1-아 순위 1등(fallback으로 센다)."""
    C = cands(ds); R = pick_rows(ds); out = {}; fb = 0
    for k, cs in C.items():
        got = [parse_choice(r["text"], cs) for r in R.get(k, [])]
        ok = [g for g in got if g]
        if ok:
            out[k] = ok[0]
        else:
            out[k] = cs[0]; fb += 1
    return out, fb


def do_pickcall():
    for attempt in range(3):
        todo = []
        for ds in DSS:
            C = cands(ds); R = pick_rows(ds)
            for k, cs in C.items():
                rs = R.get(k, [])
                if not any(parse_choice(r["text"], cs) for r in rs) and len(rs) <= attempt:
                    todo.append((ds, k[0], k[1]))
        left = BUDGET - used("opus")
        todo = todo[:max(0, left)]
        print("고르기 부를 것", len(todo), "시도", attempt + 1, time.strftime("%H:%M:%S"), flush=True)
        if not todo:
            return
        D = {ds: TK.ds_info(ds) for ds in DSS}; Cs = {ds: cands(ds) for ds in DSS}

        def bp(j):
            ds, c, i = j; t = D[ds]["segs"][c][i]["t"]
            opts = "\n".join(f"- {shown(n)}" for n in options(Cs[ds][(c, i)]))
            return [D[ds]["fr"](c, t)], PR["PICK5"].format(options=opts)
        S.run(JUD / "pick_opus.jsonl", todo, bp, S.opus, lambda t: bool(t), int(os.environ.get("WORKERS", "6")))


# ---------- 덧붙인 가지 (다) 순위로 이어 붙이기 (PREREG 9절) ----------
ALPHAS = [0.0, 0.25, 0.5, 1.0]


def rank_smooth(ds, alpha):
    """w(n, t) = 6 - 순위(상위 5개, other·none 포함, 없으면 0). 점수(n, t) = w(n, t) + alpha * (w(n, t-1) + w(n, t+1)), 같은 클립 안의 앞뒤만.
    구간 t 자신의 상위 5개 안에서 점수가 가장 큰 이름. 같으면 원래 순위가 높은 쪽."""
    D = TK.ds_info(ds); RK = TK.ranked(ds); out = {}
    for c in D["clips"]:
        n = len(D["segs"][c])
        W = [{nm: 6 - r for r, (nm, _, _) in enumerate(RK[(c, i)][:TK.K], start=1)} for i in range(n)]
        for i in range(n):
            best = None
            for nm, w in W[i].items():   # 순위 순서로 돈다(dict는 넣은 순서)
                sc = w + alpha * ((W[i - 1].get(nm, 0) if i > 0 else 0) + (W[i + 1].get(nm, 0) if i + 1 < n else 0))
                if best is None or sc > best[0] + 1e-12:
                    best = (sc, nm)
            out[(c, i)] = best[1]
    return out


def do_rs11call():
    TK.call("ek11", [j for a in ALPHAS for j in TK.jobs_for("ek11", rank_smooth("ek11", a))])


def do_rspick():
    Vd = TK.V(); rows_ = []
    for a in ALPHAS:
        nm = rank_smooth("ek11", a); m = TK.measure("ek11", nm, Vd)["total"]
        rows_.append(dict(alpha=a, yes=m["yes"], segs=m["segs"], yes_rate=m["yes_rate"], changes=m["changes"], missing=sum(1 for j in TK.jobs_for("ek11", nm) if j not in Vd)))
    assert not any(r["missing"] for r in rows_), "빠진 확인이 있다"
    best = max(rows_, key=lambda r: (r["yes"], -r["alpha"]))
    res = dict(rule="11편 교차 확인 맞다 수가 가장 큰 alpha, 같으면 작은 alpha", grid=rows_, chosen=best["alpha"], at=time.strftime("%Y-%m-%d %H:%M:%S"))
    (ME / "alpha.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def chosen_alpha():
    p = ME / "alpha.json"
    return json.loads(p.read_text(encoding="utf-8"))["chosen"] if p.exists() else None


def do_rs35call():
    TK.call("locked", TK.jobs_for("locked", rank_smooth("locked", chosen_alpha())))


# ---------- 교차 확인 ----------
def arms(ds):
    A = {"base": base_names(ds), "ga": pick_ga(ds)}
    if (JUD / "pick_opus.jsonl").exists():
        A["na"] = pick_na(ds)[0]
    if chosen_alpha() is not None:
        A["rs"] = rank_smooth(ds, chosen_alpha())
    return A


def do_vercall():
    for ds in DSS:
        todo = [j for nm in arms(ds).values() for j in TK.jobs_for(ds, nm)]
        TK.call(ds, todo)


LUNA_SYS = None


def luna(paths, prompt):
    global LUNA_SYS
    if LUNA_SYS is None:
        LUNA_SYS = S.CWD / "repick_luna_instructions.txt"; LUNA_SYS.write_text(S.P["system"], encoding="utf-8")
    args = ["node", str(S.CODEX), "exec", "-", "--skip-git-repo-check", "--ignore-user-config", "-m", "gpt-6-luna", "--json", "-c", f"model_instructions_file={LUNA_SYS}"]
    for f in S.LEAN_DISABLE:
        args += ["--disable", f]
    args += ["-i", ",".join(str(p) for p in paths)]
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", errors="replace", capture_output=True, cwd=S.CWD)
    ev = []
    for line in (r.stdout or "").splitlines():
        try:
            ev.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    msgs = [e["item"]["text"] for e in ev if e.get("item", {}).get("type") == "agent_message"]
    usage = next((e.get("usage") for e in ev if e.get("type") == "turn.completed"), None)
    err = "" if msgs else (" ".join(str(e) for e in ev if e.get("type") in ("error", "turn.failed")) + (r.stderr or ""))[-400:]
    meta = dict(usage=usage, rc=r.returncode, err=err)
    S.log_call("luna", bool(msgs), meta)
    return (msgs[-1] if msgs else ""), meta


def luna_V():
    return {tuple(k): S.verdict(r["text"]) for k, r in ((tuple(r["key"]), r) for r in TK.rows(JUD / "verify_luna.jsonl")) if S.verdict(r["text"])}


def luna_jobs(ds):
    A = arms(ds); out = []
    for k, nm in A["na"].items():
        if nm != A["base"][k]:
            for x in (A["base"][k], nm):
                if x not in TK.UNSEEN:
                    out.append(("luna", k[0], k[1], x))
    return out


def do_lunacall():
    have = luna_V()
    for ds in DSS:
        D = TK.ds_info(ds)
        todo = [j for j in dict.fromkeys(luna_jobs(ds)) if j not in have]
        todo = todo[:max(0, LUNA_BUDGET - used("luna"))]
        print(ds, "Luna 부를 것", len(todo), time.strftime("%H:%M:%S"), flush=True)

        def bv(j):
            _, c, i, nm = j; t = D["segs"][c][i]["t"]
            return [D["fr"](c, t)], S.P["verify"].format(name=shown(nm))
        if todo:
            S.run(JUD / "verify_luna.jsonl", todo, bv, luna, lambda t: bool(S.verdict(t)), int(os.environ.get("LUNA_WORKERS", "4")))


# ---------- 채점 ----------
def do_score():
    Vd = TK.V(); LV = luna_V(); res = dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), opus_calls=used("opus"), luna_calls=used("luna"))
    lo_line = {"locked": BASE["locked"][0] / BASE["locked"][1] + 0.03, "ek11": BASE["ek11"][0] / BASE["ek11"][1] - 0.01}
    for ds in DSS:
        D = TK.ds_info(ds); A = arms(ds); G = A["base"]; mg = TK.measure(ds, G, Vd)
        res[ds] = dict(base=mg["total"], unit=("원본 영상 16편" if ds == "locked" else "영상 11편"), cands_per_seg=sum(map(len, cands(ds).values())) / len(G))
        for arm in ("ga", "na", "rs"):
            if arm not in A:
                continue
            N = A[arm]; ma = TK.measure(ds, N, Vd)
            miss = sum(1 for j in TK.jobs_for(ds, N) if j not in Vd)
            yes = lambda nm, k: nm not in TK.UNSEEN and Vd.get(TK.key(k[0], k[1], nm)) == "yes"
            ch = [k for k in G if G[k] != N[k]]
            fixed = sum(1 for k in ch if not yes(G[k], k) and yes(N[k], k)); broken = sum(1 for k in ch if yes(G[k], k) and not yes(N[k], k))
            lo, hi = S.boot_by({"a": ma, "b": mg}, "a", "b", D["units"], 2000, 20261111)
            r = dict(missing=miss, after=ma["total"], diff=ma["total"]["yes_rate"] - mg["total"]["yes_rate"], ci95=[lo, hi], changed_segs=len(ch), fixed=fixed, broken=broken,
                     same_both_yes=sum(1 for k in ch if yes(G[k], k) and yes(N[k], k)), same_both_not=sum(1 for k in ch if not yes(G[k], k) and not yes(N[k], k)),
                     top1_kept=sum(1 for k in G if N[k] == cands(ds)[k][0]), pass_line=lo_line[ds], passes=ma["total"]["yes_rate"] >= lo_line[ds] - 1e-12,
                     erased_real=TK.erased_real_changes(ds, G, N, Vd), changes_after=ma["total"]["changes"], changes_before=mg["total"]["changes"])
            if arm == "ga":
                Y = yesno(ds)
                r["greedy_yes_share"] = sum(1 for k in Y for c in Y[k] if '"yes"' in Y[k][c]["greedy"]) / max(1, sum(len(v) for v in Y.values()))
                r["pyes_top_median"] = sorted(max(v["p_yes"] for v in Y[k].values()) for k in Y)[len(Y) // 2]
            if arm == "rs":
                r["alpha"] = chosen_alpha()
            if arm == "na":
                r["fallback"] = pick_na(ds)[1]
                lj = [j for j in luna_jobs(ds)]
                lmiss = sum(1 for j in lj if j not in LV)
                ly = lambda nm, k: nm not in TK.UNSEEN and LV.get(("luna", k[0], k[1], nm)) == "yes"
                per = {c: dict(yes=0, segs=len(D["segs"][c])) for c in D["clips"]}
                perb = {c: dict(yes=0, segs=len(D["segs"][c])) for c in D["clips"]}
                for k in ch:
                    per[k[0]]["yes"] += ly(N[k], k); perb[k[0]]["yes"] += ly(G[k], k)
                n = len(G); ya = sum(v["yes"] for v in per.values()); yb = sum(v["yes"] for v in perb.values())
                llo, lhi = S.boot_by({"a": {"per": per}, "b": {"per": perb}}, "a", "b", D["units"], 2000, 20261111)
                agree = [(Vd.get(TK.key(j[1], j[2], j[3])), LV.get(j)) for j in lj if j in LV]
                r["luna"] = dict(missing=lmiss, changed_segs=len(ch), yes_new_on_changed=ya, yes_base_on_changed=yb, diff=(ya - yb) / n, ci95=[llo, lhi],
                                 pairs=len(lj), opus_luna_same=sum(1 for a, b in agree if a == b), opus_luna_both=len(agree),
                                 fixed=sum(1 for k in ch if not ly(G[k], k) and ly(N[k], k)), broken=sum(1 for k in ch if ly(G[k], k) and not ly(N[k], k)))
            res[ds][arm] = r
    # (나)의 구간당 호출 비용(정가 환산, 구독이라 실지출 0)
    pk = TK.rows(JUD / "pick_opus.jsonl")
    cost = [r.get("cost_usd") for r in pk if r.get("cost_usd") is not None]
    secs = [r.get("s") for r in pk if r.get("s") is not None]
    res["na_cost"] = dict(calls=len(pk), segs=sum(len(cands(ds)) for ds in DSS), usd_list_price_total=sum(cost), usd_per_call=sum(cost) / max(1, len(cost)),
                          usd_per_seg=sum(cost) / sum(len(cands(ds)) for ds in DSS), sec_per_call_median=sorted(secs)[len(secs) // 2] if secs else None)
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def do_cands():
    for ds in DSS:
        C = cands(ds)
        (WORK / "cands").mkdir(exist_ok=True); (WORK / "cands" / f"cands_{ds}.json").write_text(json.dumps({f"{c}|{i}": v for (c, i), v in sorted(C.items())}, ensure_ascii=False), encoding="utf-8")
        print(ds, "구간", len(C), "후보", sum(map(len, C.values())), CC.Counter(map(len, C.values())))


def do_check():
    out = {}
    for ds in DSS:
        C = cands(ds); Y = yesno(ds); run = json.loads((YN / ds / "run.json").read_text(encoding="utf-8"))
        out[ds] = dict(segs=len(C), segs_read=len(Y), cands=sum(map(len, C.values())), rows=sum(len(v) for v in Y.values()),
                       all_cands_read=all(set(C[k]) == set(Y.get(k, {})) for k in C), prefix_mismatch=run.get("prefix_mismatch"), requests=run.get("requests"), wall_s=run.get("wall_s"))
    (ME / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def do_fetch():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    pre = "s15p31e109-564-repick/out/main/"; n = 0; kw = dict(Bucket=s3vol.B, Prefix=pre)
    while True:
        r = s3vol.s3.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            p = YN / o["Key"][len(pre):]; p.parent.mkdir(parents=True, exist_ok=True)
            s3vol.s3.download_file(s3vol.B, o["Key"], str(p)); n += 1
        if not r.get("IsTruncated"):
            break
        kw["ContinuationToken"] = r["NextContinuationToken"]
    print("받은 파일", n)


def do_sync():
    sys.path.insert(0, str(S.READ)); import s3vol  # noqa: E402
    n = 0
    for p in JUD.iterdir():
        if p.is_file():
            s3vol.s3.upload_file(str(p), s3vol.B, f"s15p31e109-564-repick/judge/{p.name}"); n += 1
    print("볼륨에 올림", n)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    dict(cands=do_cands, fetch=do_fetch, check=do_check, pickcall=do_pickcall, rs11call=do_rs11call, rspick=do_rspick, rs35call=do_rs35call, vercall=do_vercall, lunacall=do_lunacall, score=do_score, sync=do_sync)[sys.argv[1]]()
