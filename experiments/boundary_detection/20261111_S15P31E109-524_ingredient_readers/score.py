"""재료 읽는 쪽 비교 시험 채점. 모델 호출 없음. 정의는 PREREG.md 4절.

python score.py   → results.json, results.md, errors.json(아직 라벨링 안 한 3편의 출력 내용은 넣지 않는다)
"""
import json, random, statistics as st
from common import *

FOOD = {"peach", "carrot", "onion", "potato", "skin:garlic", "courgette", "tomato", "ginger", "ball:dough", "dough", "flour", "oil", "end:onion", "garlic",
        "peeling", "peel", "skin", "rind", "coconut", "stick:carrot", "peel:onion", "carrot:diced", "bag:ginger"}
SYN = [{"courgette", "zucchini", "cucumber"}, {"peach", "plum", "nectarine", "apricot"}, {"potato", "yam"}, {"skin", "peel", "peeling", "rind", "husk", "shell"},
       {"trash", "bin", "compost", "can", "garbage", "waste"}, {"cooker", "stove", "hob", "burner", "cooktop"}, {"rag", "cloth", "towel"}, {"tap", "faucet", "sink"},
       {"container", "bowl", "tub", "box"}, {"pan", "skillet", "wok"}, {"mixer", "blender", "processor"}]
CANON = {w: min(g) for g in SYN for w in g}
EMPTY = {"", "none", "other"}


def canon(ts):
    return {CANON.get(t, t) for t in ts}


# 초별 정답: 그 초에 걸친 공개 주석 명사들
GOLD = {}
for c in ALL:
    ev = ek_events(c); rows = []
    for t in range(N):
        ns = [e["noun"] for e in ev if e["a"] < t + 1 and e["b"] > t]
        rows.append(ns)
    GOLD[c] = dict(sec=rows, all=set().union(*[toks(e["noun"]) for e in ev]))


def sparse(reader, arm):
    """구간 답 → 초별 이름. 파일이 없으면 None."""
    p = HERE / "runs" / reader / f"{arm}.jsonl"
    if not p.exists():
        return None
    seg = {}
    for l in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(l); seg[(r["clip"], r["seg"])] = parse_obj(r["text"]) if r.get("text") else ""
    out = {}
    for c in ALL:
        names = []
        for i, (a, b) in enumerate(segments(c)):
            names += [seg.get((c, i), "")] * (b - a)
        out[c] = names
    return out


def dense(folder, c):
    rows = sorted(json.loads((folder / c / "labels.json").read_text(encoding="utf-8")), key=lambda r: int(r["t"]))
    out = []; j = 0
    for t in range(N):
        while j + 1 < len(rows) and int(rows[j + 1]["t"]) <= t:
            j += 1
        out.append((rows[j].get("object") or "").strip().lower())
    return out


def pinned(names, c):
    """기존 촘촘한 판독을 같은 25구간 안에서 가장 많이 나온 이름 하나로 고정."""
    out = []
    for a, b in segments(c):
        cnt = CC.Counter(names[a:b]); best = max(cnt, key=lambda k: (cnt[k], -names[a:b].index(k)))
        out += [best] * (b - a)
    return out


def score(pred):
    per = {}; absent_names = CC.Counter()
    for c in ALL:
        g = GOLD[c]; names = pred[c]; n = ok = fn = fok = sok = wob = 0
        for t in range(N):
            ns = g["sec"][t]
            if not ns:
                continue
            gt = set().union(*[toks(x) for x in ns]); pt = toks(names[t]) if names[t] not in EMPTY else set()
            hit = bool(pt & gt)
            n += 1; ok += hit; sok += bool(canon(pt) & canon(gt))
            if any(x in FOOD for x in ns):
                fn += 1; fok += hit
            if t + 1 < N and set(ns) & set(g["sec"][t + 1]) and names[t] != names[t + 1]:
                wob += 1
        ab_sec = sum(1 for t in range(N) if names[t] not in EMPTY and not (toks(names[t]) & g["all"]))
        ab_seg = 0
        for a, b in segments(c):
            for nm in set(names[a:b]):
                if nm not in EMPTY and not (toks(nm) & g["all"]):
                    ab_seg += 1; absent_names[nm if c not in HIDDEN else "(가림)"] += 1
        per[c] = dict(syn_acc=sok / n, n=n, ok=ok, food_n=fn, food_ok=fok, syn_ok=sok, wobble=wob, absent_sec=ab_sec, absent_seg=ab_seg,
                      empty_sec=sum(1 for t in range(N) if names[t] in EMPTY), kinds=len(set(names) - EMPTY))
    tot = {k: sum(per[c][k] for c in ALL) for k in per[ALL[0]] if k != "syn_acc"}
    tot.update(acc=tot["ok"] / tot["n"], food_acc=tot["food_ok"] / tot["food_n"], syn_acc=tot["syn_ok"] / tot["n"], clip_mean=st.mean(per[c]["ok"] / per[c]["n"] for c in ALL))
    return dict(total=tot, per={c: dict(per[c], acc=per[c]["ok"] / per[c]["n"]) for c in ALL}, absent_names=dict(absent_names.most_common()))


ARMS = {}  # 표시 이름 -> 초별 이름
REF = [("참고 2B 기본 1초 판독(기존)", RUNS2B / "base_e1"), ("참고 2B 서빙 후보 3초 판독(기존)", RUNS2B / "q_t4ep4_fp8_e3"),
       ("참고 2B 1초 학생 판독(기존)", RUNS2B / "t6ep1_e1"), ("참고 Luna 1초 판독(기존)", LUNA1S)]
for nm, folder in REF:
    d = {c: dense(folder, c) for c in ALL}
    ARMS[nm] = d; ARMS[nm + " → 구간 고정"] = {c: pinned(d[c], c) for c in ALL}
READERS = [("qwen2b", "2B"), ("qwen27b", "27B"), ("luna", "Luna"), ("opus", "Opus")]
for folder, nm in READERS:
    for arm, label in (("free_448", "자유 448"), ("free_896", "자유 896"), ("free_1280", "자유 1280"), ("pick_448", "목록 448"), ("pick_1280", "목록 1280")):
        s = sparse(folder, arm)
        if s:
            ARMS[f"{nm} {label}"] = s

for arm, label in (("pickopus_448", "448"), ("pickopus_1280", "1280")):  # 결과를 본 뒤 더한 갈래: Opus가 만든 목록에서 2B가 고른다
    s = sparse("qwen2b_opuslist", arm)
    if s:
        ARMS[f"2B Opus목록 {label}"] = s

SIZES = (448, 672, 896, 1120, 1280)  # 추가 시험: 2B 사진 크기 5단계(RTX 4090에서 다시 읽음)
for w in SIZES:
    for arm, label in ((f"free_{w}", "자유"), (f"pick_{w}", "목록")):
        s = sparse("qwen2b_sizes", arm)
        if s:
            ARMS[f"2B크기 {label} {w}"] = s

RES = {k: score(v) for k, v in ARMS.items()}


def boot(a, b, n=2000, seed=20261111):
    """영상 단위 부트스트랩: 초 합산 정확도 차이 a-b의 95% 구간."""
    rng = random.Random(seed); ds = []
    for _ in range(n):
        cs = [rng.choice(ALL) for _ in ALL]
        f = lambda r: sum(r["per"][c]["ok"] for c in cs) / sum(r["per"][c]["n"] for c in cs)
        ds.append(f(RES[a]) - f(RES[b]))
    ds.sort()
    return ds[int(.025 * n)], ds[int(.975 * n)]


L = ["# 채점 결과 (score.py가 만든 파일)", "",
     "정답: EPIC-KITCHENS-100 공개 사람 주석의 명사. 분모: 주석이 있는 초(11편). 맞은 비율은 높을수록, 흔들림·영상에 없는 이름은 낮을수록 좋다.", "",
     "| 읽는 쪽·조건 | 맞은 초/전체 초 | 맞은 비율 | 영상별 평균 | 재료 초만(맞은/전체) | 비슷한 말 허용 | 흔들림(회) | 영상에 없는 이름(구간/초) | 빈 답·none·other(초) | 이름 종류(영상 합) |", "|---|---|---|---|---|---|---|---|---|---|"]
for k, r in RES.items():
    t = r["total"]
    L.append(f"| {k} | {t['ok']}/{t['n']} | {t['acc']:.3f} | {t['clip_mean']:.3f} | {t['food_ok']}/{t['food_n']} = {t['food_acc']:.3f} | {t['syn_acc']:.3f} | {t['wobble']} | {t['absent_seg']}/{t['absent_sec']} | {t['empty_sec']} | {t['kinds']} |")
L += ["", "## 영상별 맞은 비율", "", "| 읽는 쪽·조건 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
for k, r in RES.items():
    L.append(f"| {k} | " + " | ".join(f"{r['per'][c]['acc']:.2f}" for c in ALL) + " |")
L += ["", "## 영상별 맞은 비율 — 비슷한 말 허용(보조)", "", "| 읽는 쪽·조건 | " + " | ".join(c.split("_s")[0] + ("*" if c in HIDDEN else "") for c in ALL) + " |", "|---|" + "---|" * len(ALL)]
for k, r in RES.items():
    L.append(f"| {k} | " + " | ".join(f"{r['per'][c]['syn_acc']:.2f}" for c in ALL) + " |")
L += ["", "`*` 사용자가 아직 라벨링하지 않은 영상(출력 내용은 보이지 않고 점수만).", "", "## 짝 비교 (앞 − 뒤, 영상 단위 부트스트랩 2,000회 95% 구간, 앞이 높은 영상 수/11)", ""]
PAIRS = [("2B 자유 1280", "2B 자유 448"), ("2B 자유 896", "2B 자유 448"), ("27B 자유 448", "2B 자유 448"), ("27B 자유 1280", "2B 자유 1280"), ("Luna 자유 448", "2B 자유 448"),
         ("Opus 자유 448", "2B 자유 448"), ("Luna 자유 448", "27B 자유 448"), ("Opus 자유 448", "27B 자유 448"), ("Opus 자유 448", "Luna 자유 448"), ("Opus 자유 1280", "Luna 자유 1280"),
         ("27B 자유 1280", "27B 자유 448"), ("Luna 자유 1280", "Luna 자유 448"), ("Opus 자유 1280", "Opus 자유 448"),
         ("2B 목록 448", "2B 자유 448"), ("2B 목록 1280", "2B 자유 1280"), ("27B 목록 448", "27B 자유 448"), ("27B 목록 1280", "27B 자유 1280"),
         ("Luna 목록 448", "Luna 자유 448"), ("Luna 목록 1280", "Luna 자유 1280"), ("Opus 목록 1280", "Opus 자유 1280"),
         ("Luna 자유 448", "참고 2B 서빙 후보 3초 판독(기존)"), ("Opus 자유 448", "참고 2B 서빙 후보 3초 판독(기존)"), ("27B 자유 448", "참고 2B 서빙 후보 3초 판독(기존)"),
         ("Luna 자유 448", "참고 Luna 1초 판독(기존)"),
         # 아래 6개는 결과를 본 뒤 보고용으로 더한 비교다(정의는 그대로)
         ("27B 목록 1280", "2B 목록 1280"), ("Luna 목록 1280", "2B 목록 1280"), ("Opus 목록 1280", "2B 목록 1280"), ("Opus 목록 1280", "Luna 목록 1280"),
         ("2B 목록 1280", "참고 2B 서빙 후보 3초 판독(기존)"), ("2B 목록 1280", "참고 Luna 1초 판독(기존)"), ("Opus 목록 1280", "참고 Luna 1초 판독(기존)"),
         ("2B Opus목록 1280", "2B 목록 1280"), ("2B Opus목록 1280", "Opus 목록 1280"), ("2B Opus목록 1280", "참고 2B 서빙 후보 3초 판독(기존)"), ("2B Opus목록 1280", "참고 Luna 1초 판독(기존)"), ("2B Opus목록 448", "2B 목록 448"), ("참고 2B 서빙 후보 3초 판독(기존) → 구간 고정", "참고 2B 서빙 후보 3초 판독(기존)")]
PAIRS += [(f"2B크기 {k} {b}", f"2B크기 {k} {a}") for k in ("자유", "목록") for a, b in zip(SIZES, SIZES[1:])] + [(f"2B크기 {k} {b}", f"2B크기 {k} 448") for k in ("자유", "목록") for b in SIZES[2:]]
pairs = {}
for a, b in PAIRS:
    if a in RES and b in RES:
        lo, hi = boot(a, b); d = RES[a]["total"]["acc"] - RES[b]["total"]["acc"]
        win = sum(RES[a]["per"][c]["acc"] > RES[b]["per"][c]["acc"] for c in ALL); lose = sum(RES[a]["per"][c]["acc"] < RES[b]["per"][c]["acc"] for c in ALL)
        pairs[f"{a} − {b}"] = dict(diff=d, lo=lo, hi=hi, win=win, lose=lose)
        L.append(f"- {a} − {b}: {d:+.3f} ({lo:+.3f}~{hi:+.3f}), 앞이 높음 {win}편·낮음 {lose}편")
L += ["", "## 영상에 없는 이름으로 센 것 (구간 수, 가림 = 아직 라벨링 안 한 영상)", ""]
for k, r in RES.items():
    if not k.startswith("참고"):
        L.append(f"- {k}: " + (", ".join(f"{a} {b}" for a, b in r["absent_names"].items()) or "없음"))
if "2B크기 자유 448" in RES:
    L += ["", "## 추가 시험: 2B 사진 크기 5단계 (RTX 4090, vLLM)", "", "| 긴 변(픽셀) | 자유 답 맞은 초/전체 | 자유 답 비율 | 비슷한 말 허용 | 목록에서 고르기 맞은 초/전체 | 목록 비율 | 비슷한 말 허용 | 흔들림(자유/목록) | 이름 종류(자유/목록) |", "|---|---|---|---|---|---|---|---|---|"]
    for w in SIZES:
        f, k = RES[f"2B크기 자유 {w}"]["total"], RES[f"2B크기 목록 {w}"]["total"]
        L.append(f"| {w} | {f['ok']}/{f['n']} | {f['acc']:.3f} | {f['syn_acc']:.3f} | {k['ok']}/{k['n']} | {k['acc']:.3f} | {k['syn_acc']:.3f} | {f['wobble']}/{k['wobble']} | {f['kinds']}/{k['kinds']} |")
    L += ["", "앞 실행(RTX PRO 6000)과 답이 같은 구간 수(275구간 중): " + ", ".join(
        f"{lab} {w} {sum(1 for c in ALL for a, b in segments(c) if ARMS[f'2B크기 {lab} {w}'][c][a] == ARMS[f'2B {lab} {w}'][c][a])}" for lab in ("자유", "목록") for w in SIZES if f"2B {lab} {w}" in ARMS)]
(HERE / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
(HERE / "results.json").write_text(json.dumps(dict(arms=RES, pairs=pairs), ensure_ascii=False, indent=1), encoding="utf-8")

# 틀린 사례 후보: 라벨링이 끝난 8편에서, 구간 대표 초의 공개 주석과 각 읽는 쪽 답
err = []
for c in ALL:
    if c in HIDDEN:
        continue
    for i, (a, b) in enumerate(segments(c)):
        t = rep(a, b); ns = sorted({x for s in range(a, b) for x in GOLD[c]["sec"][s]})
        row = dict(clip=c, seg=i, a=a, b=b, t=t, gold_at_t=GOLD[c]["sec"][t], gold_in_seg=ns, read={})
        for k, v in ARMS.items():
            if not k.startswith("참고"):
                row["read"][k] = v[c][t]
        err.append(row)
(HERE / "errors.json").write_text(json.dumps(err, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n".join(L[:6 + len(RES)]))
