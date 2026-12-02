"""시험 3: 영상별 경계 수 규칙이 구간 내용 품질로 이어지는가(모델 호출 없음). python segment_quality.py → runs/segment_quality.json
대상 경계 수로 나눈 예측 구간에 Luna 대상 이름 다수결을 붙여, 같은 대상이 이어지는 EK100 사람 구간과 비교한다.
M1 굵은 단계 경계 F(±2초), M2 구간 이름 일치율, M3 구간 F1@10·25·50과 편집 점수, M4 단계 수 오차. 고정 대상 8 대 규칙 대상 (0, 0.75).
"""
import collections, csv, json, pathlib, random, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import density_cv as dc  # noqa: E402
from density_cv import B, lab  # noqa: E402
import ek_eval  # noqa: E402
from ek_eval import annotations, match_boundaries, gt_boundaries  # noqa: E402

OBJ_FIX, OBJ_RULE = 8, (0, .75); SEED = 20261109; N = 2000
trn = pathlib.Path(r"C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work/luna_train_b120"); lab.LUNA_RUNS["trn"] = [(str(trn.parent), (trn.name,))]
cmap = {}
for fn in ("EPIC_100_train.csv", "EPIC_100_validation.csv"):  # 명사 분류표 파일이 로컬에 없어 주석 CSV의 noun → noun_class로 만든다
    for r in csv.DictReader((ek_eval.EK_DATA / fn).open(encoding="utf-8")):
        parts = r["noun"].lower().split(":"); cid = str(r["noun_class"])
        cmap.setdefault(" ".join(parts), cid); cmap.setdefault(" ".join(reversed(parts)), cid); cmap.setdefault(parts[0], cid)


def cls(name):
    n = (name or "").lower().strip().replace("-", " ")
    return cmap.get(n) or (cmap.get(n.split()[-1]) if n else None)


def load_set():
    S = {}
    m = [json.loads(l) for l in (B / "20261102_S15P31E109-375_s1_strength/train_manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ann = annotations(sorted({c["video_id"] for c in m})); T = {}
    for c in m:
        if (trn / c["clip_id"] / "labels.json").exists() and (lab.WORK / "emb" / dc.ri.B16 / f"{c['clip_id']}.npy").exists():
            T[c["clip_id"]] = (c["video_id"], c["source_start_s"], float(c["dur_s"]), ann[c["video_id"]])
    S["train"] = (T, "trn")
    ld = lab.dataset("locked"); st = json.loads((B / "20261101_S15P31E109-371_ek100_stable_view/selection_stable_test.json").read_text(encoding="utf-8"))["clips"]
    src = {v: (st[v]["video_id"], st[v]["start_s"]) if v in st else (v, 0.0) for v in ld}; a2 = annotations(sorted({x[0] for x in src.values()}))
    S["locked"] = ({v: (src[v][0], src[v][1], ld[v]["duration"], a2[src[v][0]]) for v in ld}, "b120f")
    return S


def human_segments(acts, dur):
    segs = []
    for a in sorted(acts, key=lambda x: x["start"]):
        if segs and segs[-1][2] == a["noun_class"]:
            segs[-1][1] = max(segs[-1][1], a["stop"])
        else:
            segs.append([max(0.0, a["start"]), min(dur, a["stop"]), a["noun_class"]])
    return [(s, e, str(c)) for s, e, c in segs if e > s]


def pred_segments(p, rows, dur):
    edges = [0.0] + list(p) + [dur]; out = []
    for s, e in zip(edges, edges[1:]):
        names = [cls(r.get("object")) for r in rows if s <= int(r["t"]) + .5 < e]
        c = collections.Counter(names).most_common(1)[0][0] if names else None
        out.append((s, e, c))
    return out


def seg_f1(P, G, th):
    used = [False] * len(G); tp = 0
    for s, e, c in P:
        best, bi = 0, -1
        for i, (gs, ge, gc) in enumerate(G):
            if used[i] or gc != c:
                continue
            inter = min(e, ge) - max(s, gs); iou = inter / (max(e, ge) - min(s, gs)) if inter > 0 else 0
            if iou > best:
                best, bi = iou, i
        if best >= th:
            tp += 1; used[bi] = True
    return tp, len(P), len(G)


def edit(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1]


def compute(items, kind):
    out = {}
    for v, (vid, s0, dur, acts) in items.items():
        rel = [{**a, "start": a["start"] - s0, "stop": a["stop"] - s0} for a in acts if s0 <= a["start"] < s0 + dur]
        refs = gt_boundaries(rel, dur); x = dc.Vid(v, dict(duration=dur, refs=refs, participant=vid.split("_")[0]), kind)
        rows = lab.luna_rows(v, kind); G = human_segments(rel, dur); rec = {}
        if not G:
            continue
        for n, k in (("fixed", round(OBJ_FIX * x.m)), ("rule", round((OBJ_RULE[0] + OBJ_RULE[1] * x.rate["object"]) * x.m))):
            p = sorted(i - .5 for i in x.p[:max(1, min(k, len(x.p)))]); P = pred_segments(p, rows, dur); r = dict(m1=(len(match_boundaries(p, refs["object"], lab.TOL)), len(p), len(refs["object"])))
            ok = tot = 0
            for s, e, c in P:
                best = max(G, key=lambda g: min(e, g[1]) - max(s, g[0])); tot += 1; ok += best[2] == c and min(e, best[1]) - max(s, best[0]) > 0
            r["m2"] = (ok, tot); r["m3"] = {t: seg_f1(P, G, t) for t in (.1, .25, .5)}
            a, b = [q[2] for q in P], [q[2] for q in G]; r["edit"] = 1 - edit(a, b) / max(len(a), len(b)); r["m4"] = abs(len(P) - len(G)) / len(G)
            rec[n] = r
        out[v] = dict(rec, participant=x.x["participant"])
    return out


def stat(R, vs, n, key):
    if key == "m1":
        tp, k, g = [sum(R[v][n]["m1"][i] for v in vs) for i in range(3)]; return 2 * tp / (k + g)
    if key == "m2":
        return sum(R[v][n]["m2"][0] for v in vs) / sum(R[v][n]["m2"][1] for v in vs)
    if key.startswith("f"):
        t = float(key[1:]); tp, k, g = [sum(R[v][n]["m3"][t][i] for v in vs) for i in range(3)]; return 2 * tp / (k + g)
    return sum(R[v][n][key] for v in vs) / len(vs)


out = {}
for name, (items, kind) in load_set().items():
    R = compute(items, kind); vs = list(R); parts = {}
    for v in vs:
        parts.setdefault(R[v]["participant"], []).append(v)
    keys = list(parts); rng = random.Random(SEED); boots = [[u for _p in (rng.choice(keys) for _ in keys) for u in parts[_p]] for _ in range(N)]; res = dict(videos=len(vs), participants=len(parts))
    for key in ("m1", "m2", "f0.1", "f0.25", "f0.5", "edit", "m4"):
        a, b = stat(R, vs, "fixed", key), stat(R, vs, "rule", key); xs = sorted(stat(R, s, "rule", key) - stat(R, s, "fixed", key) for s in boots)
        res[key] = dict(fixed=round(a, 4), rule=round(b, 4), diff=round(b - a, 4), ci95=[round(xs[50], 4), round(xs[1949], 4)])
    res["verdict"] = "구간 내용으로 이어짐" if res["m1"]["ci95"][0] > 0 and res["m2"]["ci95"][0] > 0 else ("경계만 맞힘" if res["m1"]["diff"] > 0 and res["m2"]["diff"] < 0 else "판단 불가")
    out[name] = res; print(name, json.dumps(res, ensure_ascii=False), flush=True)
(HERE / "runs" / "segment_quality.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
