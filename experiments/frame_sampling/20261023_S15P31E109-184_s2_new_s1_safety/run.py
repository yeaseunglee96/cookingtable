"""S2 sampling rule grid with new S1 candidates (S15P31E109-184). Oracle S3, no model calls.

Rules: floor grid every F s + S1 safety frames + bisection of disagreeing neighbours down to S s.
The oracle reads the company-sheet label text at each time, so repeated labels on both sides of a
short step hide it, as in S15P31E109-94's label_text condition. S4 puts a boundary in the middle of
two neighbouring reads with different states.

    python experiments/frame_sampling/20261023_S15P31E109-184_s2_new_s1_safety/run.py --run 20261023_v1
"""
import argparse
import bisect
import csv
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/reports"))
from benchmark_style import match_one_to_one  # noqa: E402


def load_yaml(p):
    """config.yaml is written in JSON form (valid YAML), so the standard library can read it."""
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_videos(cfg):
    ref = ROOT / cfg["references"]
    videos = {}
    with open(ref / "manifest.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows = list(csv.DictReader(open(ref / r["labels_csv"], encoding="utf-8-sig")))
            segs = [(float(x["start_s"]), float(x["end_s"]), x["label"].strip()) for x in rows]
            vid = "sha256-" + r["video_oid12"]
            videos[vid] = {"sheet": r["sheet"], "duration": float(r["video_duration_s"]), "segs": segs,
                           "truth": [s[0] for s in segs[1:]], "labels_sha256": sha(ref / r["labels_csv"])}
    return videos


def load_s1(cfg, videos):
    out = {}
    for name, src in cfg["s1_sources"].items():
        if name == "none":
            out[name] = {v: [] for v in videos}
        elif name == "truth":
            out[name] = {v: list(d["truth"]) for v, d in videos.items()}
        elif "file" in src:
            pv = json.load(open(ROOT / src["file"], encoding="utf-8"))["per_video"]
            out[name] = {v: [float(t) for t in pv[v][src["key"]]] for v in videos if v in pv}
        else:
            got = {}
            for p in (ROOT / src["dir"]).glob("*.json"):
                c = json.load(open(p, encoding="utf-8"))
                if c["video_id"] in videos:
                    got[c["video_id"]] = [float(t) for t in c["methods"][src["method"]][src["budget"]]]
            out[name] = got
    return out


def state_at(segs, t):
    """Label of the last segment that starts at or before t (gaps keep the previous label)."""
    starts = [s[0] for s in segs]
    i = bisect.bisect_right(starts, t) - 1
    return segs[max(i, 0)][2]


def snap(t, grid, dur):
    return min(max(round(t / grid) * grid, 0.0), dur - grid)


def simulate(seg, dur, cands, floor, safety, stop, grid, err=0.0, rng=None, smoothing=False):
    reads = {}
    labels = sorted({s[2] for s in seg})

    def read(t):
        if t not in reads:
            s = state_at(seg, t)
            if err and rng.random() < err:
                s = rng.choice([x for x in labels if x != s] or [s])
            reads[t] = s

    t = 0.0
    while t < dur:
        read(snap(t, grid, dur)); t += floor
    read(snap(dur, grid, dur))
    offs = {"none": [], "c0": [0], "pm1": [-1, 0, 1], "pm2": [-2, -1, 0, 1, 2]}[safety]
    for c in cands:
        for o in offs:
            read(snap(c + o, grid, dur))
    while True:  # bisection
        ts = sorted(reads)
        new = [snap((a + b) / 2, grid, dur) for a, b in zip(ts, ts[1:])
               if reads[a] != reads[b] and b - a > stop]
        new = [x for x in new if x not in reads]
        if not new:
            break
        for x in new:
            read(x)
    ts = sorted(reads)
    st = [reads[x] for x in ts]
    if smoothing:
        st = [st[0]] + [st[i - 1] if st[i - 1] == st[i + 1] != st[i] else st[i] for i in range(1, len(st) - 1)] + [st[-1]]
    pred = [(a + b) / 2 for a, b, sa, sb in zip(ts, ts[1:], st, st[1:]) if sa != sb]
    return len(reads), pred


def score(truth, pred, tols):
    out = {}
    for tol in tols:
        hit, missed = match_one_to_one(truth, pred, tol)
        out[tol] = (len(truth) - len(missed), len(hit))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    cfg = load_yaml(HERE / "config.yaml")
    videos = load_videos(cfg)
    s1 = load_s1(cfg, videos)
    outdir = HERE / "runs" / a.run
    outdir.mkdir(parents=True, exist_ok=True)
    tols, grid = cfg["tolerances"], cfg["grid_s"]
    sets = {"all15": sorted(videos), "ivn9": sorted(s1["ivn"])}
    rows, per_video = [], []
    for set_name, vids in sets.items():
        mins = sum(videos[v]["duration"] for v in vids) / 60
        for src in s1:
            if any(v not in s1[src] for v in vids):
                continue
            for floor in cfg["floor_s"]:
                for safety in cfg["safety"]:
                    if (src == "none") != (safety == "none"):
                        continue
                    for stop in cfg["stop_s"]:
                        frames, truth_n, found, hits, pred_n = 0, 0, {t: 0 for t in tols}, {t: 0 for t in tols}, 0
                        for v in vids:
                            d = videos[v]
                            n, pred = simulate(d["segs"], d["duration"], s1[src][v], floor, safety, stop, grid)
                            sc = score(d["truth"], pred, tols)
                            frames += n; truth_n += len(d["truth"]); pred_n += len(pred)
                            for t in tols:
                                found[t] += sc[t][0]; hits[t] += sc[t][1]
                            if set_name == "all15":
                                per_video.append({"s1": src, "floor": floor, "safety": safety, "stop": stop, "video": v,
                                                  "sheet": d["sheet"], "frames": n, "truth": len(d["truth"]), "found_5": sc[5][0]})
                        row = {"set": set_name, "s1": src, "floor": floor, "safety": safety, "stop": stop,
                               "frames_per_min": round(frames / mins, 2), "truth": truth_n, "pred": pred_n}
                        for t in tols:
                            row[f"recall_{t}"] = round(found[t] / truth_n, 4)
                            row[f"precision_{t}"] = round(hits[t] / max(pred_n, 1), 4)
                        rows.append(row)
    # robustness: random misreads on a few rules, mean over seeds
    er = cfg["error"]
    robust = []
    for src, floor, safety, stop in [("none", 8, "none", 1), ("tcn", 8, "c0", 1), ("tcn", 8, "pm2", 1), ("tcn", 16, "c0", 1), ("ivn", 8, "c0", 1)]:
        vids = sets["all15"] if src != "ivn" else sets["ivn9"]
        mins = sum(videos[v]["duration"] for v in vids) / 60
        rec, prec, fpm = [], [], []
        for seed in er["seeds"]:
            rng = random.Random(seed)
            frames, truth_n, found, hit, pred_n = 0, 0, 0, 0, 0
            for v in vids:
                d = videos[v]
                n, pred = simulate(d["segs"], d["duration"], s1[src][v], floor, safety, stop, grid, er["rate"], rng, er["smoothing"])
                sc = score(d["truth"], pred, [5])
                frames += n; truth_n += len(d["truth"]); pred_n += len(pred); found += sc[5][0]; hit += sc[5][1]
            rec.append(found / truth_n); prec.append(hit / max(pred_n, 1)); fpm.append(frames / mins)
        robust.append({"set": "ivn9" if src == "ivn" else "all15", "s1": src, "floor": floor, "safety": safety, "stop": stop,
                       "frames_per_min": round(sum(fpm) / len(fpm), 2), "recall_5_mean": round(sum(rec) / len(rec), 4),
                       "recall_5_min": round(min(rec), 4), "recall_5_max": round(max(rec), 4),
                       "precision_5_mean": round(sum(prec) / len(prec), 4)})

    def write(name, data):
        with open(outdir / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader(); w.writerows(data)
    write("results.csv", rows)
    write("per_video.csv", per_video)
    write("robust.csv", robust)
    s1_files = {k: (str(Path(v["file"])) if "file" in v else v.get("dir")) for k, v in cfg["s1_sources"].items()}
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", str(HERE)], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    json.dump({"jira": "S15P31E109-184", "run": a.run, "git_head": head, "git_dirty_paths": [x for x in dirty if x],
               "config_sha256": sha(HERE / "config.yaml"), "run_py_sha256": sha(__file__), "s1_sources": s1_files,
               "videos": {v: {"sheet": d["sheet"], "duration_s": d["duration"], "boundaries": len(d["truth"]),
                              "labels_sha256": d["labels_sha256"]} for v, d in videos.items()},
               "s1_counts": {k: {v: len(c) for v, c in m.items()} for k, m in s1.items()},
               "model_calls": 0}, open(outdir / "protocol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", outdir, len(rows), "rows")


if __name__ == "__main__":
    main()
