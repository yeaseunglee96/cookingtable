"""dev 13편을 로보터블 정답 시트로 다시 채점 (투입 사건 + 전체 경계)."""
import csv, glob, json, re, sys
from collections import defaultdict
from pathlib import Path
R = Path(__file__).resolve().parents[4]  # 저장소 루트
BD = R / "experiments/boundary_detection"
U = BD / "20261020_s1bench_unified"
sys.path.insert(0, str(BD / "20261021_adding_event_toward90")); sys.path.insert(0, str(U))
import evaluate as E
from s1bench.evaluate import match

KO = {"팽이버섯": "enoki mushroom", "깨소금": "sesame salt", "파마산치즈": "parmesan cheese", "파마산가루": "parmesan",
      "치즈가루": "cheese powder", "분말가루": "powder", "치킨스톡": "chicken stock", "식용유": "oil", "오일": "oil",
      "베이컨": "bacon", "대파": "green onion", "양파": "onion", "마늘": "garlic", "새우": "shrimp", "우유": "milk",
      "치즈": "cheese", "버섯": "mushroom", "고추": "chili pepper", "후추": "pepper", "고기": "meat", "소스": "sauce",
      "간장": "soy sauce", "김치": "kimchi", "어묵": "fish cake", "분말": "powder", "소금": "salt", "밥": "rice",
      "면": "noodles", "물": "water", "잎": "leaves", "파": "green onion"}
ADD = re.compile(r"투입|넣|붓|부어")
def english(label):
    s, out = re.sub(r"투입|넣기|넣고|넣어서|넣|끓이기|찢어서|삶은|미상", " ", label), []
    for k in sorted(KO, key=len, reverse=True):
        if k in s:
            out.append(KO[k]); s = s.replace(k, " ")
    return "Adding " + (" and ".join(out) if out else "ingredients")
SEASON = r"소금|후추|간장|깨소금|분말|치즈|파마산|치킨스톡|잎|고추"
LIQ = r"식용유|오일|물|소스|우유"
def etype(l):
    if re.search(SEASON, l): return "seasoning"
    if re.search(LIQ, l) and not re.search(r"밥|면|고기|양파|김치|베이컨|버섯|마늘|새우|어묵", l): return "liquid"
    return "solid"

man = {r["video_id"]: r for r in csv.DictReader((R / "Dataset/manifest.csv").open(encoding="utf-8"))}
sheets = {}
for p in glob.glob(str(U / "references/spreadsheet/labels/*.csv")):
    vid = "sha256-" + Path(p).stem.rsplit("__", 1)[1]
    if vid in man:
        sheets[vid] = [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(open(p, encoding="utf-8-sig"))]
vids = sorted(sheets)
mins = sum(float(man[v]["duration_s"]) for v in vids) / 60
def dataset_labels(v):
    with (R / man[v]["annotation_path"]).open(encoding="utf-8-sig", newline="") as f:
        return [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(f)]

GT_ADD = {"robotable": {v: [{"start_s": s, "end_s": e, "label": english(l), "ko": l} for s, e, l in sheets[v] if ADD.search(l)] for v in vids},
          "dataset": {v: E.gt_events(dataset_labels(v)) for v in vids}}
GT_B = {"robotable": {v: sorted({round(s, 3) for s, _, _ in sheets[v][1:] if s > 0}) for v in vids},
        "dataset": {v: sorted({round(s, 3) for s, _, _ in sorted(dataset_labels(v))[1:]}) for v in vids}}
print(f"videos {len(vids)}, {mins:.1f} min")
for k in GT_ADD:
    print(f"  {k}: add events {sum(map(len, GT_ADD[k].values()))}, boundaries {sum(map(len, GT_B[k].values()))}")
t = defaultdict(int)
for v in vids:
    for g in GT_ADD["robotable"][v]: t[etype(g["ko"])] += 1
print("  robotable add by type", dict(t))
if "--show" in sys.argv:
    for v in vids[:2]:
        for g in GT_ADD["robotable"][v]: print("   ", v, g["start_s"], g["end_s"], g["ko"], "->", g["label"])

# 예측
P = defaultdict(dict)
v3 = json.load(open(BD / "20261021_adding_event_v3_global/runs/dev_v3/result.json", encoding="utf-8"))
V3 = ["b1_default", "a05_low", "g05", "g025", "ens_a05_g05", "ens_a05_g025"]
for m in V3:
    for vv in v3["methods"][m]["videos"]:
        if vv["video_id"] in sheets:
            P[m][vv["video_id"]] = [{"time_s": r["pred_s"], "ingredient": r["pred_ingredient"]} for r in vv["rows"] if r["pred_s"] is not None] + \
                                   [{"time_s": p["time_s"], "ingredient": p["ingredient"]} for p in vv["unassigned_predictions"]]
S1 = ["egemma_kts_1fps@2", "egemma_kts_1fps@4", "egemma_kts_1fps@8", "clip_kts_1fps@4", "e109_hsv_tw5@4", "e109_pmsc_full_w5@4",
      "frame_difference_4fps_160@4", "uniform@4"]
tmp = defaultdict(lambda: defaultdict(list))
for r in csv.DictReader((U / "data/candidates.csv").open(encoding="utf-8-sig")):
    if r["video_id"] in sheets:
        tmp[f"{r['method_id']}@{r['budget_per_min']}"][r["video_id"]].append(float(r["time_s"]))
for k in S1:
    P[k] = {v: [{"time_s": t, "ingredient": f"q{i}"} for i, t in enumerate(tmp[k][v])] for v in vids}
P["egemma_kts@2+ens_a05_g025"] = {v: [{"time_s": t, "ingredient": f"q{i}"} for i, t in
                                     enumerate(sorted({x["time_s"] for x in P["egemma_kts_1fps@2"][v] + P["ens_a05_g025"][v]}))] for v in vids}

print("\n## 재료 투입 (창 [start-1, end+1], 일대일; cat/strict는 v3만 의미 있음)")
print(f"{'method':28s} {'/min':>5s} | ROBOTABLE time  cat   strict solid liquid season prec_out | DATASET time  cat   prec_out")
for m in S1 + V3:
    line = f"{m:28s} {sum(len(P[m][v]) for v in vids)/mins:5.2f} |"
    for ref in ("robotable", "dataset"):
        n = hit = cat = st = inside = outside = 0
        th, tn = defaultdict(int), defaultdict(int)
        for v in vids:
            ev = E.evaluate(P[m][v], GT_ADD[ref][v])
            n += ev["pred"]; hit += ev["time_hits"]; cat += ev["category_ok"]; st += ev["strict_ok"]; outside += ev["outside_predictions"]
            if ref == "robotable":
                for g, row in zip(GT_ADD[ref][v], ev["rows"]):
                    tn[etype(g["ko"])] += 1; th[etype(g["ko"])] += row["time_hit"]
        N = sum(len(GT_ADD[ref][v]) for v in vids)
        po = cat / (cat + outside) if m in V3 and cat + outside else hit / (hit + outside)
        if ref == "robotable":
            line += f" {hit/N:.3f} {cat/N:.3f} {st/N:.3f} {th['solid']/tn['solid']:.3f} {th['liquid']/tn['liquid']:.3f} {th['seasoning']/tn['seasoning']:.3f} {po:.3f} |"
        else:
            line += f" {hit/N:.3f} {cat/N:.3f} {po:.3f}"
    print(line)

print("\n## 전체 경계 (일대일 매칭)")
print(f"{'method':28s} {'/min':>5s} | ROBOTABLE P/R/F1 ±5s  F1±3s near3 | DATASET F1±5s F1±3s")
for m in S1 + V3 + ["egemma_kts@2+ens_a05_g025"]:
    line = f"{m:28s} {sum(len(P[m][v]) for v in vids)/mins:5.2f} |"
    for ref in ("robotable", "dataset"):
        res = {}
        n = sum(len({round(x['time_s'], 1) for x in P[m][v]}) for v in vids)
        for tol in (3.0, 5.0):
            f = tt = 0
            for v in vids:
                r = match(GT_B[ref][v], sorted({round(x["time_s"], 1) for x in P[m][v]}), tol); f += r["found"]; tt += r["total"]
            p, rc = f / n, f / tt; res[tol] = (p, rc, 2 * p * rc / (p + rc) if p + rc else 0)
        near = sum(any(abs(x["time_s"] - g) <= 3 for x in P[m][v]) for v in vids for g in GT_B[ref][v]) / sum(len(GT_B[ref][v]) for v in vids)
        line += (f" {res[5][0]:.3f}/{res[5][1]:.3f}/{res[5][2]:.3f} {res[3][2]:.3f} {near:.3f} |" if ref == "robotable"
                 else f" {res[5][2]:.3f} {res[3][2]:.3f}")
    print(line)

if "--miss" in sys.argv:
    print("\n## ens_a05_g025: 시간은 맞고 재료(카테고리) 불일치")
    for v in vids:
        ev = E.evaluate(P["ens_a05_g025"][v], GT_ADD["robotable"][v])
        for g, r in zip(GT_ADD["robotable"][v], ev["rows"]):
            if r["time_hit"] and not r["category_ok"]:
                print(f"   {man[v]['dish']:6s} {g['start_s']:6.0f} {g['ko']:22s} -> GT '{g['label']}' | pred '{r['pred_ingredient']}' @{r['pred_s']}")
