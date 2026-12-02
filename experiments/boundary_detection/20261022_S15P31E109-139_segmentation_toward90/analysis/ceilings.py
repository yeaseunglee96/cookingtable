import csv, glob, sys
import numpy as np
from pathlib import Path
R = Path(__file__).resolve().parents[4]  # 저장소 루트
U = R / "experiments/boundary_detection/20261020_s1bench_unified"
sys.path.insert(0, str(U))
from s1bench.evaluate import match
from s1bench.methods import kts_boundaries
man = {r["video_id"]: r for r in csv.DictReader((R / "Dataset/manifest.csv").open(encoding="utf-8"))}
rb = {}
for p in glob.glob(str(U / "references/spreadsheet/labels/*.csv")):
    v = "sha256-" + Path(p).stem.rsplit("__", 1)[1]
    rows = [(float(r["start_s"]), float(r["end_s"]), r["label"]) for r in csv.DictReader(open(p, encoding="utf-8-sig"))]
    rb[v] = sorted({round(s, 3) for s, _, _ in rows[1:] if s > 0})
def ds(v):
    with (R / man[v]["annotation_path"]).open(encoding="utf-8-sig") as f:
        iv = sorted((float(r["start_s"]), float(r["end_s"])) for r in csv.DictReader(f))
    return sorted({round(s, 3) for s, _ in iv[1:]})
vids = [v for v in rb if v in man]
def f1(gts, preds, tol):
    f = n = t = 0
    for g, p in zip(gts, preds):
        r = match(g, p, tol); f += r["found"]; t += r["total"]; n += len(p)
    P, Rc = f / n, f / t
    return P, Rc, 2 * P * Rc / (P + Rc)
print("videos", len(vids), "robotable", sum(len(rb[v]) for v in vids), "dataset", sum(len(ds(v)) for v in vids))
for tol in (1, 2, 3, 5):
    print(f"human agreement tol {tol}: Dataset as pred vs Robotable GT P/R/F1 = %.3f/%.3f/%.3f" % f1([rb[v] for v in vids], [ds(v) for v in vids], tol))
# 오라클 개수 KTS (Gemma / CLIP)
F = U / "runs/20261019_unified/features"
for tag in ("egemma2_280tok_full_1fps_fp32", "clip_vitb32_roi_1fps"):
    preds = []
    for v in vids:
        x = np.load(F / f"{v}.{tag}.npz")["frames"].astype(np.float64)
        x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-9
        preds.append(kts_boundaries(x, len(rb[v])))
    for tol in (2, 3, 5):
        print(f"oracle-count KTS {tag[:6]} tol {tol}: %.3f/%.3f/%.3f" % f1([rb[v] for v in vids], preds, tol))
