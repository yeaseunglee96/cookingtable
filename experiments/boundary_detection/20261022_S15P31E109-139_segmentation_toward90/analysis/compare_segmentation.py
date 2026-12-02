import csv, json, re, sys
from collections import defaultdict
from pathlib import Path
R = Path(__file__).resolve().parents[4]  # 저장소 루트
BD = R / "experiments/boundary_detection"
U = BD / "20261020_s1bench_unified"
sys.path.insert(0, str(U))
from s1bench.evaluate import match

txt = (BD / "20261021_adding_event_v3_global/split.yaml").read_text(encoding="utf-8")
SPL = sys.argv[1] if len(sys.argv) > 1 else "dev"
RUN = sys.argv[2] if len(sys.argv) > 2 else "dev_v3"
dev = re.findall(r"sha256-[0-9a-f]+", txt.split("\nholdout:")[0 if SPL == "dev" else 1])
man = {r["video_id"]: r for r in csv.DictReader((R / "Dataset/manifest.csv").open(encoding="utf-8"))}
gt, durs = {}, {}
for v in dev:
    with (R / man[v]["annotation_path"]).open(encoding="utf-8-sig", newline="") as f:
        iv = sorted((float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(f))
    gt[v] = sorted({round(s, 3) for s, _, _ in iv[1:]})
    durs[v] = float(man[v]["duration_s"])
mins = sum(durs.values()) / 60
print(f"dev {len(dev)} videos, {mins:.1f} min, GT boundaries {sum(map(len, gt.values()))}")

P = defaultdict(lambda: defaultdict(list))
for r in csv.DictReader((U / "data/candidates.csv").open(encoding="utf-8-sig")):
    if r["video_id"] in gt:
        P[f"{r['method_id']}@{r['budget_per_min']}"][r["video_id"]].append(float(r["time_s"]))
v3 = json.load(open(BD / "20261021_adding_event_v3_global/runs" / RUN / "result.json", encoding="utf-8"))
V3 = ["b1_default", "a05_low", "g05", "g025", "ens_a05_g05", "ens_a05_g025"]
for m in V3:
    for vv in v3["methods"][m]["videos"]:
        P[m][vv["video_id"]] = sorted({round(t, 1) for t in [r["pred_s"] for r in vv["rows"] if r["pred_s"] is not None] +
                                       [p["time_s"] for p in vv["unassigned_predictions"]]})
for v in dev:  # 조합: Gemma KTS 분당 2 + v3 주 방법
    P["egemma_kts@2+ens_a05_g025"][v] = sorted(set(P["egemma_kts_1fps@2"][v]) | set(P["ens_a05_g025"][v]))

def score(name):
    out = {}
    n = sum(len(P[name][v]) for v in dev)
    for tol in (3.0, 5.0):
        f = t = 0
        for v in dev:
            r = match(gt[v], P[name][v], tol); f += r["found"]; t += r["total"]
        p, rc = f / max(n, 1), f / t
        out[tol] = (p, rc, 2 * p * rc / (p + rc) if p + rc else 0)
    near = sum(any(abs(c - g) <= 3 for c in P[name][v]) for v in dev for g in gt[v]) / sum(map(len, gt.values()))
    return n / mins, out, near

rows = ["uniform@2", "egemma_kts_1fps@2", "uniform@4", "egemma_kts_1fps@4", "ptt_rbf_pelt_budget@4", "clip_kts_1fps@4",
        "e109_pmsc_full_w5@4", "e109_hsv_tw5@4", "frame_difference_4fps_160@4", "egemma_kts_1fps@8"] + V3 + ["egemma_kts@2+ens_a05_g025"]
print(f"{'method':30s} {'/min':>5s} | P/R/F1 ±5s        | P/R/F1 ±3s        | near±3")
for name in rows:
    if name not in P: print("missing", name); continue
    pm, o, near = score(name)
    print(f"{name:30s} {pm:5.2f} | {o[5.0][0]:.3f}/{o[5.0][1]:.3f}/{o[5.0][2]:.3f} | {o[3.0][0]:.3f}/{o[3.0][1]:.3f}/{o[3.0][2]:.3f} | {near:.3f}")

# 실행 시간 (로그, dev 22편)
def logtimes(fn):
    d = defaultdict(dict)
    for line in (U / "runs/20261019_unified/logs" / fn).read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s+(sha256-[0-9a-f]+) (\S+) ([\d.]+)s$", line)
        if m and m.group(1) in gt: d[m.group(1)][m.group(2)] = float(m.group(3))
    return d
eg, cl, px = logtimes("unified_egemma_full.log"), logtimes("full_all_clip_recompute.log"), logtimes("local_default.log")
def tot(d, keys):
    s = sum(sum(d[v].get(k, 0) for k in keys) for v in dev); c = sum(all(k in d[v] for k in keys) for v in dev)
    return s, c
for label, d, keys in [("Gemma 특징추출+grouping+KTS (상한)", eg, ["egemma_grouping_1fps", "egemma_kts_1fps"]),
                       ("CLIP 특징추출+KTS", cl, ["clip_kts_1fps"]),
                       ("Frame diff 4fps160 (+uniform 첫 디코드, 상한)", px, ["uniform", "frame_difference_4fps_160"])]:
    cov = [v for v in dev if all(k in d[v] for k in keys)]; s = sum(d[v][k] for v in cov for k in keys); cm = sum(durs[v] for v in cov) / 60; print(f"{label}: {s:.0f}s over {len(cov)} videos ({cm:.1f} min) -> {s/cm:.1f} s per video-min")
for m in ["a05_low", "g025", "ens_a05_g025"]:
    s = v3["methods"][m]["summary"]; print(m, s["tokens_incl_views"], round(s["tokens_incl_views"] / mins), s["calls_incl_views"])
