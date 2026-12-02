import csv, json, re, sys
from collections import defaultdict
from pathlib import Path
R = Path(__file__).resolve().parents[4]  # 저장소 루트
BD = R / "experiments/boundary_detection"
sys.path.insert(0, str(BD / "20261021_adding_event_toward90"))
import evaluate as E

SEASONING = (r"소금|후추|설탕|간장|깨소금|분말|가루|치즈|파마산|치킨스톡|잎|고추|season|salt|pepper|sesame|cheese|"
             r"parmesan|greens|garnish|drizzle|flakes|scallion|soysauce|peppercorn")
LIQUID = r"식용유|오일|물|소스|우유|oil|water|milk|sauce|broth"
SOLID = r"rice|egg|noodle|meat|vegetable|onion|pork|shrimp|ham|chicken|면|밥|고기|양파|김치|베이컨|버섯"
def etype(label):
    full = label.lower().replace(" ", "")
    if re.search(SEASONING, full): return "seasoning"
    if re.search(LIQUID, full) and not re.search(SOLID, full): return "liquid"
    return "solid"

txt = (BD / "20261021_adding_event_v3_global/split.yaml").read_text(encoding="utf-8")
SPL = sys.argv[1] if len(sys.argv) > 1 else "dev"
RUN = sys.argv[2] if len(sys.argv) > 2 else "dev_v3"
dev = re.findall(r"sha256-[0-9a-f]+", txt.split("\nholdout:")[0 if SPL == "dev" else 1])
man = {r["video_id"]: r for r in csv.DictReader((R / "Dataset/manifest.csv").open(encoding="utf-8"))}
gts, dur = {}, 0.0
for v in dev:
    with (R / man[v]["annotation_path"]).open(encoding="utf-8-sig", newline="") as f:
        lab = [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(f)]
    gts[v] = E.gt_events(lab)
    dur += float(man[v]["duration_s"])
mins = dur / 60

preds = defaultdict(lambda: defaultdict(list))
for r in csv.DictReader((BD / "20261020_s1bench_unified/data/candidates.csv").open(encoding="utf-8-sig")):
    if r["video_id"] in gts:
        preds[(r["method_id"], r["budget_per_min"])][r["video_id"]].append(float(r["time_s"]))
s1 = [("egemma_kts_1fps", "2"), ("egemma_kts_1fps", "4"), ("egemma_kts_1fps", "8"), ("clip_kts_1fps", "4"),
      ("e109_pmsc_full_w5", "4"), ("e109_hsv_tw5", "4"), ("frame_difference_4fps_160", "4"), ("uniform", "4"), ("uniform", "8")]
v3 = json.load(open(BD / "20261021_adding_event_v3_global/runs" / RUN / "result.json", encoding="utf-8"))
for m in ["b1_default", "a05_low", "g05", "g025", "ens_a05_g05", "ens_a05_g025"]:
    for vv in v3["methods"][m]["videos"]:
        ts = [r["pred_s"] for r in vv["rows"] if r["pred_s"] is not None] + [p["time_s"] for p in vv["unassigned_predictions"]]
        preds[(m, "v3")][vv["video_id"]] = ts

print(f"dev videos {len(dev)}, minutes {mins:.1f}, adding GT {sum(map(len, gts.values()))}")
cnt = defaultdict(int)
for g in gts.values():
    for e in g: cnt[etype(e["label"])] += 1
print("GT by type", dict(cnt))
print(f"{'method':28s} {'/min':>5s} | win±1 recall (all solid liquid season) | near±3 recall | outside%")
for key in s1 + [(m, "v3") for m in ["b1_default", "a05_low", "g05", "g025", "ens_a05_g05", "ens_a05_g025"]]:
    n = hit = near = outside = 0
    th, tn = defaultdict(int), defaultdict(int)
    for v in dev:
        ps = preds[key].get(v, [])
        n += len(ps)
        ev = E.evaluate([{"time_s": t, "ingredient": f"q{i}"} for i, t in enumerate(ps)], gts[v])
        hit += ev["time_hits"]; outside += ev["outside_predictions"]
        for g, row in zip(gts[v], ev["rows"]):
            t = etype(g["label"]); tn[t] += 1; th[t] += row["time_hit"]
            near += any(abs(p - g["start_s"]) <= 3 for p in ps)
    N = sum(tn.values())
    print(f"{key[0]+'@'+key[1]:28s} {n/mins:5.2f} | {hit/N:.3f}  {th['solid']/max(tn['solid'],1):.3f} {th['liquid']/max(tn['liquid'],1):.3f} {th['seasoning']/max(tn['seasoning'],1):.3f} | {near/N:.3f} | {outside/max(n,1):.2f}")
