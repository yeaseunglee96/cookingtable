"""동사 채점(07:55 사용자 요청으로 덧붙인 측정, 모델 호출 없음). 표는 verb_table.json(판독 줄을 보기 전에 커밋).

값(높을수록 좋음):
  동사 맞음      = 사람 라벨이 붙은 초 가운데(표가 null인 단계 = 동작이 특정되지 않는 단계는 뺌) 그 초의 판독 줄 동사가 그 단계의 동사 묶음에 드는 초의 비율.
  동사·재료 둘 다 = 동사 분모이면서 재료 채점의 분모(이름 맞추기 표의 키가 있는 단계)인 초 가운데, 동사도 맞고 재료(4-7 채점 hit)도 맞은 초의 비율.
초 t의 판독 줄 = t 이하에서 마지막으로 읽은 줄(4-7 score.per_second, 재료 채점과 같은 규칙). 사람 라벨의 초는 4-7 채점의 human_seconds(시각 t+0.5에 붙은 라벨).
16편은 영상 합, 7편은 (라벨러, 초) 짝 합. 차이의 95% 구간은 4-7 채점의 boot(영상 단위 2,000회, 시드 20261111).
python score_verb.py   → score_verb.json, 틀린 사례 표본 verb_misses.json(시드 20261113, 판독 줄의 글은 동사·대상·설명만)
"""
import importlib.util, json, pathlib, random, subprocess, sys

ME = pathlib.Path(__file__).resolve().parent
BD = ME.parent
REPO = BD.parents[1]
spec = importlib.util.spec_from_file_location("score47", BD / "20261112_S15P31E109-701_apifree_pipeline/score.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
NS, LABELS, SETS = S.NS, S.LABELS, S.SETS
VT = {k: (set(x["verbs"]) if x["verbs"] else None) for k, x in json.loads((ME / "verb_table.json").read_text(encoding="utf-8"))["names"].items()}
strip = NS["strip"]
SRC = {
    "sonnet": BD / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1/c",
    "q27_base": BD / "20261112_S15P31E109-701_apifree_pipeline/runs/20261112_run1/b/seq",
    "q27_read": BD / "20261112_S15P31E109-716_27b_sonnet_distill/runs/20261112_run1/out_b/seq",
    # 판독 학습 27B의 4비트 판(마디 4-17·S15P31E109-725, 브랜치 exp/S15P31E109-725-27b-distill-quant). 커밋은 실행 때 고정해 score_verb.json에 적는다
    "q27_read_w4": "git:origin/exp/S15P31E109-725-27b-distill-quant:experiments/boundary_detection/20261113_S15P31E109-725_27b_distill_quant/runs/20261113_run1/w4/seq",
}


def load(src):
    if isinstance(src, pathlib.Path):
        return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in src.glob("*.json")}, None
    _, ref, path = src.split(":", 2)
    sha = subprocess.run(["git", "-C", str(REPO), "rev-parse", ref], capture_output=True, text=True).stdout.strip()
    if not sha:
        return {}, None
    names = subprocess.run(["git", "-C", str(REPO), "ls-tree", "--name-only", f"{sha}:{path}"], capture_output=True, text=True, encoding="utf-8").stdout.split()
    out = {}
    for n in names:
        if n.endswith(".json"):
            out[n[:-5]] = json.loads(subprocess.run(["git", "-C", str(REPO), "show", f"{sha}:{path}/{n}"], capture_output=True).stdout.decode("utf-8"))
    return out, sha


def tally(R, keep_miss=None):
    """영상 → [동사 맞음, 동사 분모, 둘 다 맞음, 둘 다 분모]."""
    T = {}
    for v in LABELS:
        r = R.get(v) or {}; n = r.get("seconds") or int(LABELS[v].get("duration_s") or 180)
        rows = r.get("readings") or []
        verb = S.per_second(rows, n, "verb"); obj = S.per_second(rows, n, "object")
        vh = vd = bh = bd = 0
        for who, m in NS["human_seconds"](v).items():
            for t, (lab, ks) in m.items():
                vs = VT.get(strip(lab))
                if vs is None or t >= n:
                    continue
                okv = verb[t] in vs
                vd += 1; vh += okv
                if ks:
                    bd += 1; bh += okv and NS["hit"](obj[t], ks)
                if keep_miss is not None and not okv:
                    keep_miss.append(dict(video=v, labeler_idx=list(LABELS[v]["labels"]).index(who), t=t, label=lab, allowed=sorted(vs), verb=verb[t], object=obj[t]))
        T[v] = [vh, vd, bh, bd]
    return T


def rate(T, vids, i):
    h = sum(T[v][i] for v in vids); d = sum(T[v][i + 1] for v in vids)
    return h / d if d else None


def boot(Ta, Tb, vids, i):
    rng = random.Random(20261111); out = []
    for _ in range(2000):
        smp = [rng.choice(vids) for _ in vids]
        d = sum(Ta[v][i + 1] for v in smp)
        out.append((sum(Ta[v][i] for v in smp) - sum(Tb[v][i] for v in smp)) / d if d else 0.0)
    out.sort(); return [out[49], out[1949]]


def main():
    res = dict(definition="score_verb.py 머리말", table="verb_table.json")
    T = {}; misses = {}
    for k, src in SRC.items():
        R, sha = load(src)
        if len(R) < 23:
            res[k] = dict(measured=False, found=len(R)); continue
        miss = []; T[k] = tally(R, miss); misses[k] = miss
        res[k] = dict(measured=True, source=str(src) if sha is None else f"{src} @ {sha}",
                      **{s: dict(verb=rate(T[k], vids, 0), verb_hit_den=[sum(T[k][v][0] for v in vids), sum(T[k][v][1] for v in vids)],
                                 both=rate(T[k], vids, 2), both_hit_den=[sum(T[k][v][2] for v in vids), sum(T[k][v][3] for v in vids)]) for s, vids in SETS.items()},
                      per_video={v: dict(verb=(T[k][v][0] / T[k][v][1] if T[k][v][1] else None), both=(T[k][v][2] / T[k][v][3] if T[k][v][3] else None), den=T[k][v][1]) for v in LABELS})
    for k in T:
        if k != "sonnet":
            res[k]["minus_sonnet"] = {s: dict(verb=[rate(T[k], vids, 0) - rate(T["sonnet"], vids, 0), boot(T[k], T["sonnet"], vids, 0)],
                                              both=[rate(T[k], vids, 2) - rate(T["sonnet"], vids, 2), boot(T[k], T["sonnet"], vids, 2)]) for s, vids in SETS.items()}
    (ME / "score_verb.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    rng = random.Random(20261113)
    smp = {k: rng.sample(m, min(20, len(m))) for k, m in misses.items() if k in ("sonnet", "q27_read")}
    (ME / "verb_misses.json").write_text(json.dumps(smp, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in SRC:
        x = res[k]
        if not x.get("measured"):
            print(k, "못 잼", x); continue
        print(k, {s: (round(x[s]["verb"], 4), round(x[s]["both"], 4)) for s in SETS},
              {s: {m: (round(a, 4), [round(c, 3) for c in b]) for m, (a, b) in d.items()} for s, d in (x.get("minus_sonnet") or {}).items()})


if __name__ == "__main__":
    main()
