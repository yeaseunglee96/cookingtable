"""S15P31E109-428 사후 채점: 동작 묶음 사전(lexicon.json)으로 정답 라벨과 판독 라벨이 같은 단계인지 초마다 센다(모델 호출 0).

라벨 한 줄 → (동작 묶음, 대상). 동작은 사전의 첫 동사, 대상은 그 뒤 첫 명사구의 마지막 낱말이다.
- 동작 일치: 두 라벨의 동작 묶음이 같다(broad·미매칭은 맞다고 치지 않는다).
- 단계 일치: 동작 일치이고 대상이 "다름"이 아니다(한쪽이 모름이면 통과).
- 정답 동작이 broad·미매칭인 초는 판정 불가로 분모에서 뺀다.
짧은 구간 재현율: 4초 미만 정답 구간 중 한 초라도 단계 일치(또는 동작 일치)한 비율.
실행: python score_lex.py runs/test  → <run>/lex/{per_clip.csv, summary.csv, verdict.json, review_sample.csv}
"""
import csv
import json
import pathlib
import random
import re
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import coverage as C  # noqa: E402
import score as SC  # noqa: E402

LEX = json.loads((HERE / "lexicon.json").read_text(encoding="utf-8"))
VG = {w: g for g, ws in LEX["groups"].items() for w in ws}
BROAD, STOP, ART, UNK = set(LEX["broad"]), set(LEX["stop_words"]), set(LEX["articles"]), set(LEX["unknown_object"])
ADJ = {"small", "large", "big", "mixing", "fresh", "whole", "empty", "clean", "dirty", "hot", "cold", "final", "first", "second", "new", "seasoned", "boiled", "fried", "minced", "diced", "shredded", "soaked", "peeled", "washed"}
SAME = {w: grp[0] for grp in LEX["object_same"] for w in grp}
OBROAD, CONT = set(LEX["object_broad"]), set(LEX["containers"])
ADV = {"further", "finely", "carefully", "slowly", "quickly", "again", "continue", "continuing", "still", "then", "turn", "begin", "beginning", "start", "starting"}
SEED, B = 20261105, 2000


def singular(w):
    if len(w) > 3 and w.endswith("es") and w[-3] in "sxz":
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def parse(label):
    tok = re.findall(r"[a-z][a-z\-]*", str(label).lower())
    # 과거분사(arranged·placed·chopped)는 -ing 꼴로 바꿔 사전에서 찾는다
    tok = [t[:-2] + "ing" if t.endswith("ed") and t not in VG and t[:-2] + "ing" in VG else t for t in tok]
    i = next((j for j, t in enumerate(tok) if t in VG or t in BROAD), None)
    if i is None:
        return None, None
    v = tok[i]
    verb = "broad" if v in BROAD else VG[v]
    after = tok[i + 1:]
    # 대상은 동사 뒤가 기본이고, 동사 뒤가 비었을 때만 앞("Fish resting on board")을 쓴다
    rest = after if after and after[0] not in STOP else [t for t in tok[:i] if t not in ADV]
    if i == 0 and v == "deep" and rest[:1] == ["frying"]:
        rest = rest[1:]
    np_ = []
    for t in rest:
        if t in STOP:
            break
        np_.append(t)
    np_ = [t for t in np_ if t not in ART and t not in VG and t not in BROAD]
    if np_ and (singular(np_[-1]) in UNK or np_[-1] in UNK):
        return verb, None  # 머리 낱말이 뭉뚱그린 말(food·ingredient·substance…)이면 대상 모름
    np_ = [t for t in np_ if t not in ADJ and t not in UNK]
    if not np_:
        return verb, None
    words = tuple(SAME.get(w, w) for w in (singular(t) for t in np_))
    two = " ".join(np_[-2:])
    return verb, words + ((SAME[two],) if two in SAME else ())


def obj_rel(go, po):
    """같음 / 모름 / 다름. 낱말이 겹치면 같음, 한쪽이 상위어·그릇·도구뿐이면 모름."""
    if go is None or po is None:
        return "모름"
    if set(go) & set(po):
        return "같음"
    if go[-1] in OBROAD or po[-1] in OBROAD or (go[-1] in CONT) != (po[-1] in CONT):
        return "모름"
    return "다름"


def judge(ref, pred):
    gv, go = parse(ref)
    pv, po = parse(pred)
    if gv in (None, "broad"):
        return None  # 판정 불가
    verb = gv == pv
    obj = obj_rel(go, po)
    stage = verb if LEX.get("stage_rule") == "verb_only" else verb and obj != "다름"  # v1.2: 사람 확인 뒤 대상 비교를 뺌
    return dict(verb=verb, stage=stage, obj=obj, pv=pv)


def ref_ps(c):
    n = c["n"]
    lab = [""] * n
    for s, e, l in c["segs_l"]:
        for t in range(int(s), min(int(np.ceil(e)), n)):
            lab[t] = l
    for t in range(n):
        if not lab[t]:
            lab[t] = lab[t - 1] if t else next(x for x in lab if x)
    return lab


def main():
    run = (HERE / sys.argv[1]).resolve()
    out = run / "lex"
    out.mkdir(exist_ok=True)
    L = {c["key"]: c for c in C.load(gt_test=True)}
    keep = set(json.loads((HERE / "eval_clips.json").read_text(encoding="utf-8"))["clips"]) if run.name == "test" else None
    rows, pairs = [], {}
    for seg in sorted(run.glob("*/480p_b64_*/segments.json")):
        k, cond = seg.parts[-3], seg.parts[-2].replace("480p_b64_", "")
        if keep is not None and k not in keep:
            continue
        c = L[k]
        n = c["n"]
        ref = ref_ps(c)
        pred = SC.filled(json.loads(seg.read_text(encoding="utf-8")), n)[0]
        js = [judge(a, b) for a, b in zip(ref, pred)]
        ev = [j for j in js if j]
        short = hit = vhit = 0
        for s, e, _ in c["segs_l"]:
            a, b = int(s), min(int(np.ceil(e)), n)
            seg_j = [js[t] for t in range(a, b) if js[t]]
            if e - s < 4 and seg_j:
                short += 1
                hit += any(j["stage"] for j in seg_j)
                vhit += any(j["verb"] for j in seg_j)
        rows.append(dict(clip=k, cond=cond, seconds=n, eval_s=len(ev), verb=sum(j["verb"] for j in ev), stage=sum(j["stage"] for j in ev),
                         pred_broad=sum(j["pv"] == "broad" for j in ev), pred_unmatched=sum(j["pv"] is None for j in ev),
                         obj_unknown=sum(j["obj"] == "모름" for j in ev), short=short, short_hit=hit, short_vhit=vhit))
        if cond in ("U1", "U4"):
            for a, b, j in zip(ref, pred, js):
                if j:
                    pairs.setdefault((a, b), [j, 0])[1] += 1
    with (out / "per_clip.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    by = {}
    for r in rows:
        by.setdefault(r["cond"], {})[r["clip"]] = r
    summ = []
    for cond, d in sorted(by.items()):
        t = {k: sum(r[k] for r in d.values()) for k in rows[0] if k not in ("clip", "cond")}
        summ.append(dict(cond=cond, clips=len(d), eval_share=round(t["eval_s"] / t["seconds"], 3), verb_match=round(t["verb"] / t["eval_s"], 4),
                         stage_match=round(t["stage"] / t["eval_s"], 4), pred_broad=round(t["pred_broad"] / t["eval_s"], 4),
                         pred_unmatched=round(t["pred_unmatched"] / t["eval_s"], 4), obj_unknown=round(t["obj_unknown"] / t["eval_s"], 4),
                         short_recall=round(t["short_hit"] / max(1, t["short"]), 4), short_verb_recall=round(t["short_vhit"] / max(1, t["short"]), 4), short_n=t["short"]))
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0]))
        w.writeheader(); w.writerows(summ)
    rng = np.random.default_rng(SEED)

    def boot(a, b, num, den):
        cl = sorted(set(by.get(a, {})) & set(by.get(b, {})))
        if not cl:
            return None
        A = np.array([[by[a][k][num], by[a][k][den], by[b][k][num], by[b][k][den]] for k in cl], float)
        def d(x):
            return x[:, 0].sum() / max(1, x[:, 1].sum()) - x[:, 2].sum() / max(1, x[:, 3].sum())
        bs = [d(A[rng.integers(0, len(cl), len(cl))]) for _ in range(B)]
        return dict(diff=round(d(A), 4), ci95=[round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)], clips=len(cl))
    us = sorted((u for u in by if re.fullmatch(r"U\d+", u) and u != "U1"), key=lambda u: int(u[1:]))
    tests = [(f"{u} - U1", u, "U1") for u in us + (["U1r20"] if "U1r20" in by else [])]
    tests += [(f"{s} - {s.replace('S1', 'UC', 1)}", s, s.replace("S1", "UC", 1)) for s in by if s.startswith("S1") and s.replace("S1", "UC", 1) in by]
    # 13절: 간격 + S1 지점이 같은 간격만 쓴 것보다 나은가
    tests += [(f"{s} - U{s.split('_')[-1]}", s, f"U{s.split('_')[-1]}") for s in by if s.startswith("S1") and "_m0_" in s and f"U{s.split('_')[-1]}" in by]
    ver = {name: dict(stage=boot(a, b, "stage", "eval_s"), verb=boot(a, b, "verb", "eval_s"), short=boot(a, b, "short_hit", "short"), short_verb=boot(a, b, "short_vhit", "short")) for name, a, b in tests}
    (out / "verdict.json").write_text(json.dumps(ver, ensure_ascii=False, indent=1), encoding="utf-8")
    random.seed(SEED)
    items = sorted(pairs.items(), key=lambda x: -x[1][1])
    sample = []
    for kind in ("단계 일치", "동작만 일치·대상 다름", "동작 다름"):
        cand = [(a, b, j, n) for (a, b), (j, n) in items if n >= 3 and (
            (kind == "단계 일치" and j["stage"]) or (kind == "동작만 일치·대상 다름" and j["verb"] and not j["stage"]) or (kind == "동작 다름" and not j["verb"]))]
        sample += [(kind, a, b, n, parse(a), parse(b)) for a, b, j, n in random.sample(cand, min(15, len(cand)))]
    with (out / "review_sample.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["판정", "정답 라벨", "판독 라벨", "겹친 초", "정답 (동작, 대상)", "판독 (동작, 대상)", "사람 확인(맞음/틀림)"])
        for kind, a, b, n, pa, pb in sample:
            w.writerow([kind, a, b, n, f"{pa[0]}, {pa[1]}", f"{pb[0]}, {pb[1]}", ""])
    for s in summ:
        print(s)
    for k, v in ver.items():
        print(k, v)


if __name__ == "__main__":
    main()
