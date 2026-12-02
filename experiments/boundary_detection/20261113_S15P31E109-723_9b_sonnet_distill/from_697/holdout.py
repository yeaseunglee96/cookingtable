"""마디 1-카 채점. 정의는 PREREG.md 2~5절. Opus 호출·답 읽기는 ../20261112_S15P31E109-564_ingredient_fix/score_locked.py(1-자와 같은 함수)를 불러 쓰고,
후보의 선택지·답 읽기는 ../20261112_S15P31E109-564_repick/repick.py의 options·parse_choice·pick_na와 같은 식이다.

WORK(저장소 밖, 환경 변수):
  out/main/{free_nc,greedy,score}.jsonl, lists.json, run.json   포드 판독(볼륨 s15p31e109-697-holdout/out/main/)
  out/read_now/now.jsonl                                       포드 '지금' 판독(볼륨 …/out/read_now/)
  segments.json, jobs.json, selection.json                     포드 구간(볼륨 …/out/)
  frames/1280/<영상>/<초>.jpg, frames1s/<영상>/<초>.jpg         볼륨 …/frames_rep.tar, frames1s.tar
  judge/pick_opus.jsonl, calls.log                             이 마디의 Opus 답

python holdout.py fetch                 볼륨에서 판독·구간·사진을 받는다
python holdout.py check                 판독 확인(구간 수, 탐욕 답이 확률 1등과 같은가, 앞부분 토큰 불일치). 모델 호출 없음
python holdout.py pickcall [--max N]    후보: Opus가 구간마다 2B 선택지 가운데 하나를 고른다(끝난 구간 건너뜀, N회까지만)
python holdout.py score                 값·차이·95% 구간·영상별 값·사람끼리 차이·비용 → score.json (빠진 고르기가 있으면 채점하지 않음)
python holdout.py cases                 '맞지 않음' 사례 20개를 고정 시드로 뽑아 cases.json(사진 경로·사람 라벨·읽은 이름)
python holdout.py runs                  판독 이름(방식별 초 단위)을 저장소 runs/에 남긴다
python holdout.py sync                  WORK/judge/를 볼륨 s15p31e109-697-holdout/judge/에 올린다
"""
import collections as CC, json, os, pathlib, random, re, statistics as st, sys, tarfile, time

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
os.environ.setdefault("DEADLINE", "2026-11-13T07:50:00")
sys.path.insert(0, str(BD / "20261112_S15P31E109-564_ingredient_fix"))
import score_locked as S  # noqa: E402  WORK 환경 변수를 먼저 정해야 한다

WORK = S.WORK; JUD = S.JUD; OUT = WORK / "out"
BUDGET = int(os.environ.get("OPUS_BUDGET", "3000"))
VOL = "s15p31e109-697-holdout"
REPICK = json.loads((BD / "20261112_S15P31E109-564_repick/pod/prompts_repick.json").read_text(encoding="utf-8"))
NONE_SHOWN = "nothing (the hands are not handling anything)"
K = 5
SEED = 20261111
TABLE = json.loads((ME / "name_table.json").read_text(encoding="utf-8"))
LABELS = json.loads((ME / "labels.json").read_text(encoding="utf-8"))["videos"]
SETS = {"team16": [v for v, x in LABELS.items() if x["set"] == "team16"], "ek7": [v for v, x in LABELS.items() if x["set"] == "ek7"]}
ARMS = ("now", "base", "cand")


def rows(p):
    return S.rows_of(p) if pathlib.Path(p).exists() else []


def used():
    return sum(1 for r in rows(JUD / "calls.log") if r.get("who") == "opus")


# ---------- 판독 읽기 ----------
def jobs():
    J = json.loads((OUT / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    return {(j["clip"], j["seg"]): j for j in J}


def segs():
    return json.loads((OUT / "segments.json").read_text(encoding="utf-8"))


def greedy():
    return {(r["clip"], r["seg"]): S.parse_obj(r["text"]) for r in rows(OUT / "main/greedy.jsonl")}


def ranked():
    """구간 → 후보 (이름, 확률) 확률 큰 순. 같으면 후보 순서(1-아 topk.py ranked 그대로)."""
    out = {}
    for r in rows(OUT / "main/score.jsonl"):
        items = list(r["cands"].items())
        order = sorted(range(len(items)), key=lambda i: (-items[i][1]["lp"], i))
        out[(r["clip"], r["seg"])] = [(items[i][0], items[i][1]["p"], items[i][1]["lp"]) for i in order]
    return out


def cands():
    """1-자 repick.py cands: 상위 5개에서 other를 뺀 것(순위 순서)."""
    return {k: [nm for nm, _, _ in v[:K] if nm != "other"] for k, v in ranked().items()}


def shown(nm):
    return NONE_SHOWN if nm == "none" else nm


def options(cs):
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


def pick_rows():
    out = {}
    for r in rows(JUD / "pick_opus.jsonl"):
        out.setdefault((r["key"][0], int(r["key"][1])), []).append(r)
    return out


def pick_cand():
    """후보 방식의 구간 이름. 선택지 하나면 그것. 세 번 불러도 맞는 답이 없으면 2B 확률 1등(fallback)."""
    C = cands(); R = pick_rows(); out = {}; fb = 0; single = 0; missing = 0
    for k, cs in C.items():
        if len(cs) == 1:
            out[k] = cs[0]; single += 1; continue
        rs = R.get(k, [])
        ok = [g for g in (parse_choice(r["text"], cs) for r in rs) if g]
        if ok:
            out[k] = ok[0]
        elif len(rs) >= 3:
            out[k] = cs[0]; fb += 1
        else:
            out[k] = None; missing += 1
    return out, dict(fallback=fb, single=single, missing=missing)


def now_names():
    """영상 → 읽은 장 [(초, 대상 이름)] 초 순서. 1-잠-1 score_locked.py now_names와 같다: 해석에 실패한 창(ok가 아님)은 버린다."""
    by = CC.defaultdict(list)
    for r in rows(OUT / "read_now/now.jsonl"):
        if not r["ok"]:
            continue
        for row in r["rows"]:
            by[r["clip"]].append((int(row["t"]), (row.get("object") or "").strip().lower()))
    return {c: sorted(v, key=lambda x: x[0]) for c, v in by.items()}


def per_second(arm, names_seg=None, nowd=None):
    """영상 → [초 t의 이름]. 영상 길이는 selection의 read_s."""
    sel = {c["clip"]: c for c in json.loads((OUT / "selection.json").read_text(encoding="utf-8"))["clips"]}
    SG = segs(); out = {}
    for v in LABELS:
        n = sel[v]["read_s"]; arr = [""] * n
        if arm == "now":
            # 1-잠-1 now_names 그대로: 초 t의 이름은 t 이하에서 마지막으로 읽은 장의 이름(첫 장 앞의 초는 첫 장 이름)
            rd = nowd.get(v, []); j = 0
            for t in range(n):
                while j + 1 < len(rd) and rd[j + 1][0] <= t:
                    j += 1
                arr[t] = rd[j][1] if rd else ""
        else:
            for i, (a, b) in enumerate(SG[v]):
                for t in range(a, min(b, n)):
                    arr[t] = names_seg.get((v, i)) or ""
        out[v] = arr
    return out


# ---------- 사람 라벨과 맞추기 ----------
def strip(s):
    return re.sub(r"\s*\d+(\.\d+)?$", "", s.strip())


def keys_of(vset, label):
    return TABLE["stages"][vset][strip(label)]


def hit(name, keys):
    nm = (name or "").strip().lower()
    if nm in ("", "none", "other"):
        return False
    return any(w in nm for k in keys for w in TABLE["keywords"][k])


def human_seconds(v):
    """라벨러 → {초 t: (라벨, 키 목록)}. 시각 t+0.5에 붙은 라벨. 키가 빈 단계도 넣되 채점에서 뺀다."""
    x = LABELS[v]; out = {}
    for who, rs in x["labels"].items():
        d = {}
        for r in rs:
            t0 = max(0, int(r["start_s"] - 0.5) - 1)
            for t in range(t0, int(r["end_s"]) + 1):
                if r["start_s"] <= t + 0.5 < r["end_s"]:
                    d[t] = (r["label"], keys_of(x["set"], r["label"]))
        out[who] = d
    return out


def tally(names):
    """영상 → (맞은 수, 분모 수, 한 명이라도 맞음 수, 한 명이라도 분모 수)."""
    res = {}
    for v in LABELS:
        H = human_seconds(v); arr = names[v]; h = d = 0; anyh = anyd = 0
        secs = set()
        for who, m in H.items():
            for t, (lab, ks) in m.items():
                if not ks or t >= len(arr):
                    continue
                d += 1; h += hit(arr[t], ks); secs.add(t)
        for t in secs:
            anyd += 1
            anyh += any(hit(arr[t], ks) for m in H.values() for tt, (lab, ks) in m.items() if tt == t and ks)
        res[v] = (h, d, anyh, anyd)
    return res


def ratio(T, vids):
    h = sum(T[v][0] for v in vids); d = sum(T[v][1] for v in vids)
    return h / d if d else float("nan")


def boot(Ta, Tb, vids):
    rng = random.Random(SEED); diffs = []
    for _ in range(2000):
        smp = [rng.choice(vids) for _ in vids]
        ha = sum(Ta[v][0] for v in smp); hb = sum(Tb[v][0] for v in smp); d = sum(Ta[v][1] for v in smp)
        diffs.append((ha - hb) / d if d else 0.0)
    diffs.sort()
    return [diffs[49], diffs[1949]]


def rater_disagree():
    """7편: 세 명 모두 재료 단계인 초 가운데 키 집합이 모두 같지는 않은 초의 비율. 참고: 두 명 이상 재료 단계인 초에서 짝별 공통 키 0인 짝의 비율."""
    allsame = notsame = 0; pairs = disjoint = 0; per = {}
    for v in SETS["ek7"]:
        H = human_seconds(v); whos = list(H); s_ns = s_all = 0
        ts = set().union(*[set(m) for m in H.values()])
        for t in ts:
            ks = [frozenset(H[w][t][1]) for w in whos if t in H[w] and H[w][t][1]]
            if len(ks) == 3:
                s_all += 1
                if len(set(ks)) > 1:
                    s_ns += 1
            for i in range(len(ks)):
                for j in range(i + 1, len(ks)):
                    pairs += 1; disjoint += not (ks[i] & ks[j])
        per[v] = dict(three_rater_seconds=s_all, not_same=s_ns)
        allsame += s_all; notsame += s_ns
    return dict(three_rater_seconds=allsame, not_same=notsame, ratio=notsame / allsame if allsame else None,
                pairs=pairs, disjoint_pairs=disjoint, disjoint_ratio=disjoint / pairs if pairs else None, per_video=per)


# ---------- 명령 ----------
def do_fetch():
    import boto3, winreg

    def g(n):
        v = os.environ.get(n)
        if v:
            return v
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"); return winreg.QueryValueEx(k, n)[0]
    s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=g("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=g("RUNPOD_S3_SECRET_KEY"))
    pg = s3.get_paginator("list_objects_v2")
    for page in pg.paginate(Bucket="f1fzlowvs2", Prefix=f"{VOL}/out/"):
        for o in page.get("Contents", []):
            rel = o["Key"][len(f"{VOL}/out/"):]
            p = OUT / rel; p.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file("f1fzlowvs2", o["Key"], str(p))
    for tname in ("frames_rep.tar", "frames1s.tar"):
        tp = WORK / tname
        s3.download_file("f1fzlowvs2", f"{VOL}/{tname}", str(tp))
        with tarfile.open(tp) as tf:
            tf.extractall(WORK)
        tp.unlink()
    print("받음", sum(1 for _ in OUT.rglob("*") if _.is_file()), "파일", flush=True)


def do_check():
    J = jobs(); G = greedy(); RK = ranked(); run = json.loads((OUT / "main/run.json").read_text(encoding="utf-8"))
    same = sum(1 for k in J if k in RK and G.get(k) == RK[k][0][0])
    nowr = rows(OUT / "read_now/now.jsonl")
    res = dict(segs=len(J), greedy=len(G), score=len(RK), greedy_eq_top1=same, prefix_mismatch=run.get("prefix_mismatch", 0), empty_lists=run.get("empty_lists"),
               now_windows=len(nowr), now_failed=sum(1 for r in nowr if not r.get("ok")),
               per_set={s: sum(1 for k in J if k[0] in SETS[s]) for s in SETS})
    (ME / "check.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


def do_pickcall(maxn):
    for attempt in range(3):
        C = cands(); R = pick_rows(); todo = []
        for k, cs in C.items():
            if len(cs) < 2:
                continue
            rs = R.get(k, [])
            if not any(parse_choice(r["text"], cs) for r in rs) and len(rs) <= attempt:
                todo.append(k)
        left = min(BUDGET - used(), maxn)
        todo = todo[:max(0, left)]
        print("고르기 부를 것", len(todo), "시도", attempt + 1, "누계", used(), time.strftime("%H:%M:%S"), flush=True)
        if not todo:
            return
        J = jobs()

        def bp(k):
            c, i = k; t = J[(c, i)]["t"]
            opts = "\n".join(f"- {shown(n)}" for n in options(C[k]))
            return [WORK / "frames/1280" / c / f"{t:05d}.jpg"], REPICK["PICK5"].format(options=opts)
        S.run(JUD / "pick_opus.jsonl", todo, bp, S.opus, lambda t: bool(t), int(os.environ.get("WORKERS", "6")))
        maxn -= len(todo)
        if maxn <= 0:
            return


def names_all():
    G = greedy(); P, pst = pick_cand()
    if pst["missing"]:
        raise SystemExit(f"고르기가 빠진 구간 {pst['missing']}개: 채점하지 않는다")
    return dict(now=per_second("now", nowd=now_names()), base=per_second("base", G), cand=per_second("cand", P)), G, P, pst


def do_score():
    N, G, P, pst = names_all()
    T = {a: tally(N[a]) for a in ARMS}
    res = dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), definition="값 = 사람 라벨이 붙은 초(재료 키가 있는 단계) 가운데 읽은 이름에 그 단계 재료 낱말이 든 초의 비율. 16편은 영상 합, 7편은 (라벨러, 초) 짝의 합")
    for s, vids in SETS.items():
        r = dict(videos=len(vids))
        for a in ARMS:
            r[a] = dict(hit=sum(T[a][v][0] for v in vids), den=sum(T[a][v][1] for v in vids), value=ratio(T[a], vids),
                        any_hit=sum(T[a][v][2] for v in vids), any_den=sum(T[a][v][3] for v in vids))
        r["cand_minus_base"] = dict(diff=r["cand"]["value"] - r["base"]["value"], ci95=boot(T["cand"], T["base"], vids))
        r["cand_minus_now"] = dict(diff=r["cand"]["value"] - r["now"]["value"], ci95=boot(T["cand"], T["now"], vids))
        r["base_minus_now"] = dict(diff=r["base"]["value"] - r["now"]["value"], ci95=boot(T["base"], T["now"], vids))
        r["per_video"] = {v: {a: dict(hit=T[a][v][0], den=T[a][v][1], value=(T[a][v][0] / T[a][v][1] if T[a][v][1] else None)) for a in ARMS} for v in vids}
        # 참고: none·other·빈 이름 초(분모 안)
        for a in ARMS:
            cnt = CC.Counter()
            for v in vids:
                for who, m in human_seconds(v).items():
                    for t, (lab, ks) in m.items():
                        if ks and t < len(N[a][v]):
                            nm = N[a][v][t]
                            cnt["none" if nm == "none" else "other" if nm == "other" else "empty" if not nm else "name"] += 1
            r[a]["answer_kinds"] = dict(cnt)
        res[s] = r
    s16, s7 = res["team16"], res["ek7"]
    res["criteria"] = dict(
        c1_cand_minus_base_ge_0_03=s16["cand_minus_base"]["diff"] >= 0.03,
        c2_cand_minus_now_ge_0_10=s16["cand_minus_now"]["diff"] >= 0.10,
        aux_ek7_cand_minus_base_ge_minus_0_01=s7["cand_minus_base"]["diff"] >= -0.01)
    res["criteria"]["all"] = all(res["criteria"].values())
    # 후보가 기준 방식과 다른 이름을 고른 구간
    ch = CC.Counter()
    for s, vids in SETS.items():
        for k in G:
            if k[0] in vids and P.get(k) != G.get(k):
                ch[s] += 1
    res["cand_changed_segments"] = dict(ch)
    res["segments"] = {s: sum(1 for k in G if k[0] in vids) for s, vids in SETS.items()}
    res["pick"] = pst
    res["rater_disagreement_ek7"] = rater_disagree()
    # 비용
    pk = rows(JUD / "pick_opus.jsonl"); cl = [r for r in rows(JUD / "calls.log") if r.get("who") == "opus"]
    secs = [r["s"] for r in pk if r.get("s") is not None]
    cost = sum((r.get("cost_usd") or 0) for r in pk)
    nseg = sum(res["segments"].values())
    res["cost"] = dict(opus_calls=len(cl), pick_rows=len(pk), cost_usd_list_price=round(cost, 3), segments=nseg,
                       calls_per_segment=round(len(pk) / nseg, 3) if nseg else None, usd_per_segment=round(cost / nseg, 4) if nseg else None,
                       median_s=round(st.median(secs), 1) if secs else None, workers=int(os.environ.get("WORKERS", "6")))
    (ME / "score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({s: {a: round(res[s][a]["value"], 4) for a in ARMS} for s in SETS}, ensure_ascii=False))
    print(json.dumps(res["criteria"]))


def do_cases():
    """세 방식이 '맞지 않음'으로 센 (방식, 영상, 이름 단위) 가운데 이름이 비지 않고 none·other가 아닌 것을 고정 시드로 20개."""
    N, G, P, pst = names_all(); J = jobs(); SG = segs()
    pool = []
    for a in ARMS:
        for v in LABELS:
            H = human_seconds(v)
            seen = set()
            for who, m in sorted(H.items()):
                for t, (lab, ks) in sorted(m.items()):
                    if not ks or t >= len(N[a][v]):
                        continue
                    nm = N[a][v][t]
                    if nm in ("", "none", "other") or hit(nm, ks):
                        continue
                    if a == "now":
                        unit = ("read", t - t % 3)
                        img = f"frames1s/{v}/{t - t % 3:05d}.jpg"
                    else:
                        i = next(i for i, (x, y) in enumerate(SG[v]) if x <= t < y)
                        unit = ("seg", i); img = f"frames/1280/{v}/{J[(v, i)]['t']:05d}.jpg"
                    key = (a, v, unit, nm, strip(lab))
                    if key in seen:
                        continue
                    seen.add(key)
                    pool.append(dict(arm=a, video=v, set=LABELS[v]["set"], unit=list(unit), name=nm, human_label=lab, who=who, keys=ks, image=img, second=t))
    rng = random.Random(20261112)
    pick = rng.sample(pool, min(20, len(pool)))
    (ME / "cases.json").write_text(json.dumps(dict(pool=len(pool), seed=20261112, cases=pick), ensure_ascii=False, indent=1), encoding="utf-8")
    print("후보 사례", len(pool), "뽑음", len(pick))


def do_runs():
    N, G, P, pst = names_all()
    d = ME / "runs"; d.mkdir(exist_ok=True)
    for a in ARMS:
        (d / f"{a}_per_second.json").write_text(json.dumps(N[a], ensure_ascii=False), encoding="utf-8")
    seg = {f"{c}#{i}": dict(base=G.get((c, i)), cand=P.get((c, i)), cands=cands().get((c, i))) for (c, i) in sorted(G)}
    (d / "segment_names.json").write_text(json.dumps(seg, ensure_ascii=False, indent=0), encoding="utf-8")
    print("runs 저장", len(seg))


def do_sync():
    import boto3, winreg

    def g(n):
        v = os.environ.get(n)
        if v:
            return v
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"); return winreg.QueryValueEx(k, n)[0]
    s3 = boto3.client("s3", endpoint_url="https://s3api-eu-ro-1.runpod.io/", region_name="EU-RO-1", aws_access_key_id=g("RUNPOD_S3_ACCESS_KEY"), aws_secret_access_key=g("RUNPOD_S3_SECRET_KEY"))
    for p in JUD.glob("*"):
        if p.is_file():
            s3.upload_file(str(p), "f1fzlowvs2", f"{VOL}/judge/{p.name}")
    print("올림", [p.name for p in JUD.glob("*")])


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "pickcall":
        mx = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 10 ** 9
        do_pickcall(mx)
    else:
        dict(fetch=do_fetch, check=do_check, score=do_score, cases=do_cases, runs=do_runs, sync=do_sync)[cmd]()
