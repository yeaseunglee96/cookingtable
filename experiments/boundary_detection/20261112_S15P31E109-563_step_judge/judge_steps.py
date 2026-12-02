"""마디 3-심(S15P31E109-563): 단계 묶기를 재는 자를 고정하고, 그 자로 사람끼리 값을 잰다.

python judge_steps.py call [main|swap]   Opus 판정(끝난 짝은 건너뜀). runs/judge_<main|swap>.jsonl
python judge_steps.py score              results.json, results.md (모델 호출 없음)
python judge_steps.py overlap            overlap.json (학습 자료 겹침 확인, 모델 호출 없음)
python judge_steps.py selftest           판정 없이 계산 코드가 도는지 확인(가짜 판정, 결과 파일을 쓰지 않음)

정의는 PREREG.md. 사람 라벨 파일은 저장소에 복사하지 않고 label_sources.csv의 커밋에서 `git show`로 읽는다.
판정 기록(runs/*.jsonl)에는 라벨 글자를 남기지 않고 번호(A1, B3)만 남긴다.
"""
import csv, json, os, pathlib, random, re, statistics as st, subprocess, sys, time, hashlib, collections as CC

ME = pathlib.Path(__file__).resolve().parent
REPO = ME.parents[2]
WS = REPO.parent                                     # 작업 폴더(저장소 바깥, 공개 주석이 있는 곳)
RUNS = ME / "runs"; RUNS.mkdir(exist_ok=True)
EKF = pathlib.Path(os.environ.get("EK_TRAIN_CSV", WS / "local-data" / "ek100_share_v1" / "data" / "EPIC_100_train.csv"))
MASTER = "d19222e17b51dc10cee4887330491cdaa2b4026b"   # 클립 시작 시각·겹침 확인 자료를 읽는 master 커밋
SELF = "experiments/boundary_detection/20261101_S15P31E109-371_ek100_stable_view/selection_stable_all.json"
P = {k: (ME / "prompts" / f"{k}.txt").read_text(encoding="utf-8") for k in ("system", "same_steps")}

N = 180                       # 클립 길이(초)
WIN = 8                       # 전이 보존 창(초)
BLANK = {"없음", "idle", "대기"}   # 내용 없는 사람 구간: 단계로 세지 않음
MIN_COUNT_S = 2.0             # 단계 수에서 뺄 짧은 조각(초 미만)
SHORT_S = 6.0                 # 보조 분석: 이보다 짧은 사람 단계를 분모에서 뺀 값
MIX_RUN = 6                   # 재료 섞임: 다른 명사가 이 초 이상 연속
CTRL_STEP = 10                # 대조군: 10초마다 자르기
BOOT, SEED = 2000, 20261112
MODEL, EFFORT = "claude-opus-5-5", "medium"
MAX_CALLS = 150
DEADLINE = "2026-11-12 05:30"

GROUP = {  # 조사 문서 node_3-0 ②의 묶음
    **{c: "dev6" for c in ["P02_109_s120", "P07_10_s1290", "P15_02_s105", "P22_05_s510", "P30_05_s375", "P37_101_s705"]},
    **{c: "pair2_extra3" for c in ["P02_112_s375", "P22_07_s495", "P27_103_s810", "P28_04_s15", "P37_102_s225"]},
    **{c: "confirm7" for c in ["P04_05_s450", "P05_08_s705", "P12_02_s465", "P20_01_s465", "P24_09_s495", "P26_117_s240", "P35_103_s30"]},
}
strip = lambda s: re.sub(r"\s*\d+(\.\d+)?$", "", s.strip())   # 524 trial524.py 58행과 같음(반복 번호 떼기)


# ---------------- 사람 라벨 ----------------
def git_show(commit, path):
    r = subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:{path}"], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"git show 실패 {commit}:{path}")
    return r.stdout.decode("utf-8-sig")


def sources():
    return list(csv.DictReader((ME / "label_sources.csv").open(encoding="utf-8-sig")))


def load_label(row):
    txt = git_show(row["commit"], row["path"])
    if row["kind"] == "project.json":
        segs = [(float(s["start_s"]), float(s["end_s"]), s["label"]) for s in json.loads(txt)["segments"]]
    else:
        segs = [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(txt.splitlines())]
    segs = sorted(segs)
    assert len(segs) == int(row["segments"]), (row["clip"], row["labeler"], len(segs))
    return segs


def is_blank(name):
    return name.strip().lower() in BLANK


def stages(segs):
    """반복 번호를 떼고 같은 이름이 이어지면 합친다(524 q3_bench L2). [a, b, 이름]. 빈 구간도 순서 유지를 위해 남긴다."""
    out = []
    for a, b, l in segs:
        k = strip(l)
        if out and out[-1][2] == k:
            out[-1][1] = b
        else:
            out.append([a, b, k])
    return out


def names(segs):
    """번호 뗀, 빈 구간이 아닌 이름. 처음 나온 순서, 중복 없음."""
    seen = []
    for a, b, l in segs:
        k = strip(l)
        if not is_blank(k) and k not in seen:
            seen.append(k)
    return seen


def all_labels():
    L = CC.defaultdict(dict)
    for r in sources():
        L[r["clip"]][r["labeler"]] = load_label(r)
    return L


def pairs(L):
    """같은 영상의 라벨러 짝(순서 없음). 목록 A = label_sources.csv에서 먼저 나온 라벨러."""
    out = []
    for c in sorted(L):
        who = list(L[c])
        for i in range(len(who)):
            for j in range(i + 1, len(who)):
                out.append((c, who[i], who[j]))
    return out


# ---------------- Opus 판정 ----------------
def build_prompt(na, nb):
    la = "\n".join(f"A{i + 1}. {n}" for i, n in enumerate(na))
    lb = "\n".join(f"B{i + 1}. {n}" for i, n in enumerate(nb))
    return P["same_steps"].format(list_a=la, list_b=lb)


def parse(text, na, nb):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    ida = [f"A{i + 1}" for i in range(len(na))]; idb = {f"B{i + 1}" for i in range(len(nb))}
    if set(d) != set(ida):
        return None
    cells = {}
    for a in ida:
        v = d[a] if isinstance(d[a], dict) else None
        if v is None:
            return None
        same = set(v.get("same") or []); uns = set(v.get("unsure") or [])
        if not (same | uns) <= idb:
            return None
        for b in sorted(idb):
            cells[f"{a}|{b}"] = "unsure" if b in uns else ("same" if b in same else "different")
    return cells


def opus(prompt):
    args = ["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--output-format", "json", "--system-prompt", P["system"].strip(),
            "--tools", "", "--setting-sources", "", "--no-session-persistence"]
    cwd = pathlib.Path(os.environ.get("TEMP", "C:/Windows/Temp")) / "s563_lean_cwd"; cwd.mkdir(exist_ok=True)
    t0 = time.time()
    r = subprocess.run(args, input=prompt, text=True, encoding="utf-8", capture_output=True, cwd=cwd, timeout=900)
    try:
        res = json.loads(r.stdout)
    except json.JSONDecodeError:
        return "", dict(rc=r.returncode, err=(r.stdout + r.stderr)[-400:], s=round(time.time() - t0, 1))
    meta = dict(rc=r.returncode, s=round(time.time() - t0, 1), is_error=res.get("is_error"), cost_usd=res.get("total_cost_usd"),
                models=list((res.get("modelUsage") or {}).keys()), usage=res.get("usage"))
    if res.get("is_error"):
        meta["err"] = str(res.get("result"))[-400:]
        return "", meta
    return res.get("result") or "", meta


def calls_used():
    n = 0
    for f in RUNS.glob("judge_*.jsonl"):
        n += sum(1 for _ in f.open(encoding="utf-8"))
    return n


def do_call(mode):
    """mode main: 목록 A = 먼저 나온 라벨러. swap: A와 B를 바꿔 한 번 더(판정 흔들림 확인)."""
    L = all_labels(); out = RUNS / f"judge_{mode}.jsonl"
    done = set()
    if out.exists():
        for l in out.open(encoding="utf-8"):
            r = json.loads(l)
            if r.get("ok"):
                done.add(tuple(r["key"]))
    todo = [p for p in pairs(L) if p not in done]
    print(mode, "남은 짝", len(todo), flush=True)
    fails = CC.Counter()
    for c, x, y in todo:
        if time.strftime("%Y-%m-%d %H:%M") >= DEADLINE:
            print("Opus 호출 마감 시각", DEADLINE, "지남. 멈춤"); return
        if calls_used() >= MAX_CALLS:
            print("호출 상한", MAX_CALLS, "도달. 멈춤"); return
        a, b = (x, y) if mode == "main" else (y, x)
        na, nb = names(L[c][a]), names(L[c][b])
        prompt = build_prompt(na, nb)
        text, meta = opus(prompt)
        cells = parse(text, na, nb)
        row = dict(key=[c, x, y], mode=mode, list_a=a, list_b=b, n_a=len(na), n_b=len(nb), ok=cells is not None, cells=cells,
                   prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(), at=time.strftime("%Y-%m-%d %H:%M:%S"), **meta)
        if cells is None:
            row["raw_tail"] = re.sub(r"[가-힣]", "?", (text or "")[-200:])   # 라벨 글자를 남기지 않음
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(c, a, "→", b, "ok" if cells else "실패", meta.get("s"), "초", flush=True)
        if cells is None:
            fails[(c, x, y)] += 1
            err = (meta.get("err") or "").lower()
            if "limit" in err or "usage" in err or "rate" in err:
                print("사용 한도로 보임. 10분 기다린 뒤 이어감", flush=True); time.sleep(600)
    print(mode, "이번 실패", sum(fails.values()))


def load_eq(mode):
    """{(clip, x, y): {(name_x, name_y): verdict}} — x, y는 짝의 순서(label_sources.csv 순)."""
    L = all_labels(); out = {}
    f = RUNS / f"judge_{mode}.jsonl"
    if not f.exists():
        return out
    for l in f.open(encoding="utf-8"):
        r = json.loads(l)
        if not r.get("ok"):
            continue
        c, x, y = r["key"]; a, b = r["list_a"], r["list_b"]
        na, nb = names(L[c][a]), names(L[c][b])
        m = {}
        for k, v in r["cells"].items():
            ia, ib = k.split("|")
            n1, n2 = na[int(ia[1:]) - 1], nb[int(ib[1:]) - 1]
            m[(n1, n2) if a == x else (n2, n1)] = v
        out[(c, x, y)] = m       # 같은 짝이 여러 번 ok면 마지막 것(정상이면 한 번뿐)
    return out


# ---------------- 지표 ----------------
def per_sec(segs):
    """초 t -> 이름 또는 None. 524 q3_bench per_sec와 같이 경계를 반올림한다."""
    out = [None] * N
    for a, b, k in segs:
        for t in range(int(round(a)), min(N, int(round(b)))):
            out[t] = k
    return out


class Eq:
    """예측 이름 p와 기준 이름 r이 같은 뜻인가. 판정표에 없는 칸은 다름으로 세고 수를 기록한다."""

    def __init__(self, table, pred_is_x, unsure_same=False):
        self.t, self.px, self.us = table, pred_is_x, unsure_same
        self.missing = 0

    def __call__(self, p, r):
        if p is None or is_blank(p):
            return False
        key = (p, r) if self.px else (r, p)
        v = self.t.get(key)
        if v is None:
            self.missing += 1; return False
        return v == "same" or (self.us and v == "unsure")


def score_dir(pred, ref, eq, short_skip=False):
    """pred, ref: 구간 [a,b,이름](번호 합친 것). 반환: 단계 생존·전이 보존 분자/분모."""
    ps = per_sec(pred)
    L2 = [s for s in ref]
    st_ = [s for s in L2 if not is_blank(s[2]) and not (short_skip and s[1] - s[0] < SHORT_S)]
    surv = []
    for a, b, k in st_:
        ts = range(int(a), min(N, int(b)))
        surv.append(bool(ts) and st.mean(eq(ps[t], k) for t in ts) >= .5)
    tr = []
    for x, y in zip(L2, L2[1:]):
        if is_blank(x[2]) or is_blank(y[2]):
            continue
        if short_skip and (x[1] - x[0] < SHORT_S or y[1] - y[0] < SHORT_S):
            continue
        tau = x[1]
        bef = [ps[t] for t in range(max(int(x[0]), int(tau) - WIN), int(tau)) if t < N]
        aft = [ps[t] for t in range(int(tau) + 1, min(int(y[1]), int(tau) + WIN + 1, N))]
        ok_b = st.mean(eq(p, x[2]) for p in bef) >= .5 if bef else False
        ok_a = st.mean(eq(p, y[2]) for p in aft) >= .5 if aft else False
        tr.append(ok_b and ok_a)
    return dict(surv=sum(surv), n_stage=len(surv), trans=sum(tr), n_trans=len(tr))


def n_steps(segs):
    return sum(1 for a, b, k in segs if not is_blank(k) and b - a >= MIN_COUNT_S)


def ctrl_whole(partner):
    tot = CC.Counter()
    for a, b, k in partner:
        if not is_blank(k):
            tot[k] += b - a
    return [[0.0, float(N), tot.most_common(1)[0][0]]]


def ctrl_ten(partner):
    out = []
    for s in range(0, N, CTRL_STEP):
        e = min(N, s + CTRL_STEP); tot = CC.Counter()
        for a, b, k in partner:
            o = min(b, e) - max(a, s)
            if o > 0 and not is_blank(k):
                tot[k] += o
        out.append([float(s), float(e), tot.most_common(1)[0][0] if tot else "없음"])
    return out


# ---------------- 재료 섞임(공개 주석) ----------------
def ek_noun_secs():
    sel = json.loads(git_show(MASTER, SELF))["clips"]
    rows = CC.defaultdict(list)
    with EKF.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[r["video_id"]].append(r)

    def sec(t):
        h, m, s = t.split(":"); return int(h) * 3600 + int(m) * 60 + float(s)
    out = {}
    for c in GROUP:
        v, s0 = sel[c]["video_id"], sel[c]["start_s"]
        ev = [(sec(r["start_timestamp"]) - s0, sec(r["stop_timestamp"]) - s0, int(r["noun_class"])) for r in rows[v]]
        ev = [e for e in ev if e[1] > 0 and e[0] < N]
        per = []
        for t in range(N):
            best, bo = None, 0
            for a, b, n in ev:
                o = min(t + 1, b) - max(t, a)
                if o > 0 and (o > bo or (o == bo and best and a > best[0])):
                    best, bo = (a, b, n), o
            per.append(best[2] if best else None)
        out[c] = per
    return out


def mixed(segs, noun):
    """단계마다: 공개 주석 초의 최빈 명사 말고 다른 명사가 MIX_RUN초 이상 연속이면 섞임. (섞인 수, 분모)."""
    mix = den = 0
    for a, b, k in segs:
        if is_blank(k):
            continue
        ts = list(range(int(a), min(N, int(b))))
        ns = [noun[t] for t in ts]
        cnt = CC.Counter(n for n in ns if n is not None)
        if not cnt:
            continue
        den += 1; top = cnt.most_common(1)[0][0]
        hit, run, prev = False, 0, None
        for n in ns:
            if n is None or n == top:
                run, prev = 0, None
                continue
            run = run + 1 if n == prev else 1
            prev = n
            hit = hit or run >= MIX_RUN
        mix += hit
    return mix, den


# ---------------- 집계 ----------------
def mean(x):
    x = [v for v in x if v == v]
    return st.mean(x) if x else float("nan")


def boot_ci(per_clip, rng):
    cl = list(per_clip)
    if not cl:
        return [float("nan")] * 2
    ms = []
    for _ in range(BOOT):
        s = [per_clip[rng.choice(cl)] for _ in cl]
        ms.append(mean(s))
    ms = sorted(m for m in ms if m == m)
    return [round(ms[int(.025 * len(ms))], 4), round(ms[int(.975 * len(ms)) - 1], 4)]


def compute(L, table, unsure_same=False, short_skip=False, drop=()):
    """순서 있는 짝(기준 r, 예측 p)마다 사람끼리·대조 둘의 값. 반환: 행 목록."""
    rows = []
    for (c, x, y), tab in table.items():
        for ref_w, pred_w in ((x, y), (y, x)):
            if ref_w in drop or pred_w in drop:
                continue
            ref, partner = stages(L[c][ref_w]), stages(L[c][pred_w])
            pred_is_x = pred_w == x
            for kind, pred in (("human", partner), ("whole", ctrl_whole(partner)), ("ten", ctrl_ten(partner))):
                eq = Eq(tab, pred_is_x, unsure_same)
                s = score_dir(pred, ref, eq, short_skip)
                np_ = len(pred) if kind == "ten" else n_steps(pred)
                rows.append(dict(clip=c, group=GROUP[c], ref=ref_w, pred=pred_w, kind=kind, **s,
                                 surv_rate=s["surv"] / s["n_stage"] if s["n_stage"] else float("nan"),
                                 trans_rate=s["trans"] / s["n_trans"] if s["n_trans"] else float("nan"),
                                 count_ratio=np_ / n_steps(ref), missing=eq.missing))
    return rows


def summarize(rows, kind, key, rng, clips=None):
    R = [r for r in rows if r["kind"] == kind and (clips is None or r["clip"] in clips)]
    pc = CC.defaultdict(list)
    for r in R:
        pc[r["clip"]].append(r[key])
    per_clip = {c: mean(v) for c, v in pc.items()}
    vals = [r[key] for r in R if r[key] == r[key]]
    return dict(mean_clip=round(mean(per_clip.values()), 4), ci95_clip=boot_ci(per_clip, rng), mean_pair=round(mean(vals), 4),
                clip_min=round(min(v for v in per_clip.values() if v == v), 4), clip_max=round(max(v for v in per_clip.values() if v == v), 4),
                pair_min=round(min(vals), 4), pair_max=round(max(vals), 4), n_dir=len(R), n_clip=len(per_clip),
                per_clip={c: round(v, 4) for c, v in sorted(per_clip.items())})


def pooled(rows, kind, num, den):
    R = [r for r in rows if r["kind"] == kind]
    return dict(num=sum(r[num] for r in R), den=sum(r[den] for r in R), rate=round(sum(r[num] for r in R) / max(1, sum(r[den] for r in R)), 4))


def diff_ci(rows, kind, key, rng):
    """사람끼리 − 대조. 같은 (영상, 기준, 예측) 방향끼리 짝지어 영상 평균, 영상 부트스트랩."""
    H = {(r["clip"], r["ref"], r["pred"]): r[key] for r in rows if r["kind"] == "human"}
    pc = CC.defaultdict(list)
    for r in rows:
        if r["kind"] == kind:
            h = H[(r["clip"], r["ref"], r["pred"])]
            if h == h and r[key] == r[key]:
                pc[r["clip"]].append(h - r[key])
    per_clip = {c: mean(v) for c, v in pc.items()}
    d = mean(per_clip.values()); ci = boot_ci(per_clip, rng)
    return dict(diff=round(d, 4), ci95=ci, clearly_lower=bool(ci[0] > 0 and d >= 0.10))


def score():
    L = all_labels()
    T = load_eq("main"); Ts = load_eq("swap")
    allp = pairs(L)
    miss = [p for p in allp if p not in T]
    rng = random.Random(SEED)
    rows = compute(L, T)
    res = dict(run_at=time.strftime("%Y-%m-%d %H:%M:%S"), model=MODEL, effort=EFFORT, n_pairs=len(allp), n_pairs_judged=len(T), pairs_missing=[list(p) for p in miss],
               n_clips=len({c for c, _, _ in T}), missing_cells=sum(r["missing"] for r in rows))
    M = {}
    for kind in ("human", "whole", "ten"):
        M[kind] = {k: summarize(rows, kind, k, rng) for k in ("trans_rate", "surv_rate", "count_ratio")}
        M[kind]["pooled_trans"] = pooled(rows, kind, "trans", "n_trans")
        M[kind]["pooled_surv"] = pooled(rows, kind, "surv", "n_stage")
    res["main"] = M
    res["controls_vs_human"] = {kind: {k: diff_ci(rows, kind, k, rng) for k in ("trans_rate", "surv_rate")} for kind in ("whole", "ten")}
    # 단계 수 비율: 사람끼리 짝 가운데 0.7~1.5배 안의 비율
    cr = [r["count_ratio"] for r in rows if r["kind"] == "human"]
    res["human_count_ratio_in_0.7_1.5"] = round(sum(.7 <= v <= 1.5 for v in cr) / len(cr), 4)
    res["human_count_ratio_median"] = round(st.median(cr), 4)
    # 묶음별
    res["by_group"] = {g: {k: summarize(rows, "human", k, rng, {c for c in GROUP if GROUP[c] == g}) for k in ("trans_rate", "surv_rate")}
                       for g in ("dev6", "pair2_extra3", "confirm7")}
    res["by_11_7"] = {name: {k: summarize(rows, "human", k, rng, cl) for k in ("trans_rate", "surv_rate")}
                      for name, cl in (("11편", {c for c in GROUP if GROUP[c] != "confirm7"}), ("7편", {c for c in GROUP if GROUP[c] == "confirm7"}))}
    # 보조 분석(판정에 쓰지 않음)
    sens = {}
    for name, kw in (("판단불가를_같음으로", dict(unsure_same=True)), ("6초미만_사람단계_제외", dict(short_skip=True)), ("고지혁_제외", dict(drop=("고지혁",)))):
        rr = compute(L, T, **kw)
        sens[name] = {k: summarize(rr, "human", k, rng) for k in ("trans_rate", "surv_rate")}
        sens[name]["ten_trans"] = summarize(rr, "ten", "trans_rate", rng)["mean_clip"]
    res["sensitivity"] = sens
    # 판정 흔들림: 목록 순서를 바꿔 다시 물은 판정
    if Ts:
        agree = tot = 0; same_main = same_swap = 0
        for p, m in T.items():
            if p not in Ts:
                continue
            for k, v in m.items():
                w = Ts[p].get(k)
                if w is None:
                    continue
                tot += 1; agree += (v == "same") == (w == "same"); same_main += v == "same"; same_swap += w == "same"
        rs = compute(L, Ts)
        res["swap"] = dict(n_pairs=len(Ts), cells=tot, cell_agreement=round(agree / max(1, tot), 4), same_main=same_main, same_swap=same_swap,
                           human_trans=summarize(rs, "human", "trans_rate", rng)["mean_clip"], human_surv=summarize(rs, "human", "surv_rate", rng)["mean_clip"])
    # 판정 칸 집계
    vc = CC.Counter(v for m in T.values() for v in m.values()); res["cells"] = dict(vc)
    # 524 비교: dev6, 장효준·박재현
    res["dev6_vs_524"] = {k: summarize(rows, "human", k, rng, {c for c in GROUP if GROUP[c] == "dev6"})["mean_clip"] for k in ("trans_rate", "surv_rate")}
    res["dev6_vs_524"]["524_values"] = dict(trans_rate=0.75, surv_rate=0.85)
    # 재료 섞임
    if EKF.exists():
        noun = ek_noun_secs(); D = {}
        for c in L:
            for w, segs in L[c].items():
                D[f"{c}|{w}"] = mixed(stages(segs), noun[c])
            D[f"{c}|대조_전체"] = mixed([[0, N, "x"]], noun[c])
            D[f"{c}|대조_10초"] = mixed([[s, min(N, s + CTRL_STEP), "x"] for s in range(0, N, CTRL_STEP)], noun[c])
        def dsum(sel):
            pc = CC.defaultdict(list)
            for k, (m, d) in D.items():
                c, w = k.split("|")
                if sel(w) and d:
                    pc[c].append(m / d)
            per = {c: mean(v) for c, v in pc.items()}
            return dict(mean_clip=round(mean(per.values()), 4), ci95_clip=boot_ci(per, rng), clip_min=round(min(per.values()), 4), clip_max=round(max(per.values()), 4),
                        n_labelings=sum(len(v) for v in pc.values()), per_clip={c: round(v, 4) for c, v in sorted(per.items())})
        res["mix"] = dict(human=dsum(lambda w: not w.startswith("대조")), human_no_kojihyeok=dsum(lambda w: not w.startswith("대조") and w != "고지혁"),
                          whole=dsum(lambda w: w == "대조_전체"), ten=dsum(lambda w: w == "대조_10초"),
                          pooled_human=[sum(D[k][0] for k in D if not k.split("|")[1].startswith("대조")), sum(D[k][1] for k in D if not k.split("|")[1].startswith("대조"))],
                          ek_csv_sha256=hashlib.sha256(EKF.read_bytes()).hexdigest())
        # 짝별 차이(라벨러 X − Y)
        dd = []
        for c, x, y in allp:
            mx, dx = D[f"{c}|{x}"]; my, dy = D[f"{c}|{y}"]
            if dx and dy:
                dd.append(abs(mx / dx - my / dy))
        res["mix"]["pair_abs_diff_mean"] = round(mean(dd), 4)
    else:
        res["mix"] = "공개 주석 파일 없음: " + str(EKF)
    h = M["human"]
    res["proposal_node3"] = dict(
        trans_min=round(0.6 * h["trans_rate"]["mean_clip"], 4), surv_min=round(0.75 * h["surv_rate"]["mean_clip"], 4), count_ratio=[0.7, 1.5],
        mix_max=round(res["mix"]["human"]["mean_clip"] + 0.05, 4) if isinstance(res["mix"], dict) else None)
    (ME / "results.json").write_text(json.dumps(dict(summary=res, rows=rows), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1)[:6000])


# ---------------- 겹침 확인 ----------------
def overlap():
    clips = sorted(GROUP); vid = {c: c.rsplit("_s", 1)[0] for c in clips}
    out = dict(master=MASTER, clips_video_ids=sorted(set(vid.values())))
    D = "experiments/boundary_detection/20261107_ek100_2b_reading"
    t375 = [json.loads(l) for l in git_show(MASTER, "experiments/boundary_detection/20261102_S15P31E109-375_s1_strength/train_manifest.jsonl").splitlines() if l.strip()]
    tluna = json.loads(git_show(MASTER, f"{D}/pod/train_ek_luna.json"))["windows"]
    more = [json.loads(l) for l in git_show(MASTER, f"{D}/train_more_manifest.jsonl").splitlines() if l.strip()]
    day9 = json.loads(git_show(MASTER, "experiments/frame_sampling/20261105_S15P31E109-435_small_vlm_diag/day9_lora/frames_manifest_final.json"))["clips"]
    test58 = json.loads(git_show(MASTER, f"{D}/pod/ek_manifest.json"))["clips"]
    trA = json.loads(git_show(MASTER, "experiments/boundary_detection/20261111_S15P31E109-564_ingredient_lora/train_A.json"))["windows"]
    v = set(vid.values())
    def ids(xs):
        return {x.rsplit("_s", 1)[0] if re.match(r"P\d\d_\d+_s\d+$", x) else x for x in xs}
    srcs = {
        "375_학습구간105(2B 2사이클 이후 학습의 EK 자료)": {r["video_id"] for r in t375},
        "train_ek_luna.json 창의 클립(git 판)": ids({w["clip"] for w in tluna}),
        "train_more_manifest(6사이클 이후 추가, T4에는 안 씀)": {r["video_id"] for r in more if r.get("ok")},
        "435_day9_AI100(2B 첫 LoRA의 학습 영상)": set(day9),
        "재료어댑터_train_A(1-다-3 가지 가)": ids({w["clip"] for w in trA}),
    }
    for k, s in srcs.items():
        out[k] = dict(n=len(s), overlap_video_ids=sorted(s & v), example=sorted(s)[:3])
    out["18편이_2B판독_시험58편에_드는가"] = {c: (c in test58 or vid[c] in test58) for c in clips}
    out["시험58편_가운데_18편과_원본이_같은_다른_클립"] = sorted(k for k in test58 if k not in clips and k.rsplit("_s", 1)[0] in v)
    (ME / "overlap.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def selftest():
    """가짜 판정(같은 문자열만 같음)으로 계산이 도는지 본다. 결과 파일은 쓰지 않는다."""
    L = all_labels(); T = {}
    for c, x, y in pairs(L):
        T[(c, x, y)] = {(a, b): ("same" if a == b else "different") for a in names(L[c][x]) for b in names(L[c][y])}
    rows = compute(L, T)
    print("행", len(rows), "판정표 없는 칸", sum(r["missing"] for r in rows))
    for kind in ("human", "whole", "ten"):
        print(kind, {k: round(mean(r[k] for r in rows if r["kind"] == kind), 3) for k in ("n_trans", "n_stage")})   # 분모만(값은 보지 않음)
    print("이름 수(라벨당) 최대", max(len(names(s)) for c in L for s in L[c].values()))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "call":
        do_call(sys.argv[2] if len(sys.argv) > 2 else "main")
    elif cmd == "score":
        score()
    elif cmd == "overlap":
        overlap()
    elif cmd == "selftest":
        selftest()
    else:
        print(__doc__)
