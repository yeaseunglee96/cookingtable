"""Paper-near, label-blind FlowGEBD PT/FN evaluation on local cooking clips.

Independent implementation of Gothe et al. WACV 2024, not official code.
Ground truth is read only after all predictions are frozen in memory.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
from reproduce_flowgebd_pt_fn_pilot import match
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "flowgebd_paper_near_results.json"
FPS, CLIP_FRAMES = 4, 40
ROI = (26, 14, 275, 169)
PT_TH, FN_TH, CLUSTER_S = .4, .25, .5
POINTS = 20
SEED = 20261015


def patches():
    edges = np.linspace(0, 160, 6).round().astype(int)
    rects = [(edges[c], edges[r], edges[c+1], edges[r+1])
             for r in range(5) for c in range(5)]
    mids = ((edges[:-1] + edges[1:]) / 2).round().astype(int)
    rects += [(mids[c], mids[r], mids[c+1], mids[r+1])
              for r in range(4) for c in range(4)]
    return rects


def decode(video, fps=FPS):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", f"fps={fps},scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         bufsize=10**6)
    frames = []
    x1, y1, x2, y2 = ROI
    while True:
        buf = p.stdout.read(320 * 180 * 3)
        if not buf:
            break
        if len(buf) != 320 * 180 * 3:
            p.kill()
            raise RuntimeError("partial decoded frame")
        bgr = np.frombuffer(buf, np.uint8).reshape(180, 320, 3)[y1:y2, x1:x2]
        gray = cv2.cvtColor(cv2.resize(bgr, (160, 160)), cv2.COLOR_BGR2GRAY)
        frames.append(gray)
    err = p.stderr.read().decode("utf-8", errors="replace")
    if p.wait():
        raise RuntimeError(err)
    return frames


def find_video(filename):
    """Find one exact source file after parent folders have been reorganized."""
    matches = [p for p in ROOT.rglob(filename) if p.is_file()]
    if len(matches) != 1:
        raise RuntimeError(f"expected one source video, found {len(matches)}: {filename}")
    return matches[0]


def points(rng, h, w):
    xy = np.column_stack((rng.uniform(2, w - 2, POINTS),
                          rng.uniform(2, h - 2, POINTS)))
    return xy.astype(np.float32).reshape(-1, 1, 2)


def signals(frames, rects, rng):
    """Every patch gets its own LK and Farneback operation; reset per 10s clip."""
    n = len(frames)
    pt = np.zeros((n, len(rects)), np.float32)
    fn = np.zeros((n, len(rects)), np.float32)
    tpt = tfn = 0.
    for j, (x1, y1, x2, y2) in enumerate(rects):
        crops = [f[y1:y2, x1:x2] for f in frames]
        state = points(rng, y2-y1, x2-x1)
        for i in range(1, n):
            a, b = crops[i-1], crops[i]
            start = time.perf_counter()
            nxt, status, _ = cv2.calcOpticalFlowPyrLK(
                a, b, state, None, winSize=(9, 9), maxLevel=1,
                criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, .03))
            if nxt is None:
                nxt = state.copy()
                status = np.zeros((len(state), 1), np.uint8)
            xy = nxt.reshape(-1, 2)
            good = (status.reshape(-1).astype(bool) & (xy[:,0]>=0) & (xy[:,0]<b.shape[1])
                    & (xy[:,1]>=0) & (xy[:,1]<b.shape[0]))
            ratio = np.count_nonzero(good) / POINTS
            if ratio < PT_TH:
                pt[i,j] = 1. - ratio
                state = points(rng, y2-y1, x2-x1)
            else:
                state = nxt[good].reshape(-1,1,2).astype(np.float32)
            tpt += time.perf_counter() - start
            start = time.perf_counter()
            flow = cv2.calcOpticalFlowFarneback(a, b, None, .5, 2, 9, 2, 5, 1.2, 0)
            fn[i,j] = cv2.magnitude(flow[:,:,0], flow[:,:,1]).max()
            tfn += time.perf_counter() - start
    norm = np.linalg.norm(fn, axis=0)
    fn = np.divide(fn, norm[None,:], out=np.zeros_like(fn), where=norm[None,:]>0)
    fn[fn <= FN_TH] = 0
    return pt, fn, tpt, tfn


def temporal_clusters(frame_indices, frame_scores):
    """Group triggers within a bounded 0.5s span; take median timestamp."""
    if not len(frame_indices):
        return []
    out = []
    group = [int(frame_indices[0])]
    for idx in frame_indices[1:]:
        idx = int(idx)
        if (idx - group[0]) / FPS <= CLUSTER_S:
            group.append(idx)
        else:
            med = group[(len(group)-1)//2]
            out.append((med / FPS, max(float(frame_scores[k]) for k in group)))
            group = [idx]
    med = group[(len(group)-1)//2]
    out.append((med / FPS, max(float(frame_scores[k]) for k in group)))
    return out


def candidate_sets(frames, rng):
    rects = patches()
    raw = {"pt": [], "fn": [], "ensemble": []}
    execution = {"pt_compute_s": 0., "fn_compute_s": 0.}
    trigger = {"pt_frames": 0, "fn_frames": 0, "ensemble_frames": 0}
    for offset in range(0, len(frames), CLIP_FRAMES):
        clip = frames[offset:offset+CLIP_FRAMES]
        pt, fn, tpt, tfn = signals(clip, rects, rng)
        execution["pt_compute_s"] += tpt
        execution["fn_compute_s"] += tfn
        for name, a in (("pt", pt), ("fn", fn), ("ensemble", np.maximum(pt, fn))):
            score = np.count_nonzero(a, axis=1).astype(float) + np.max(a, axis=1)
            indices = np.flatnonzero(score>0)
            trigger[name+"_frames"] += len(indices)
            raw[name] += [(round(t+offset/FPS,3), s)
                          for t,s in temporal_clusters(indices, score)]
    return raw, execution, trigger


def fixed_budget(candidates, budget, gap=3.):
    ordered = sorted(candidates, key=lambda x: (-x[1], x[0]))
    kept = []
    for t, _ in ordered:
        if all(abs(t-u)>=gap for u in kept):
            kept.append(t)
        if len(kept)>=budget:
            break
    return sorted(kept)


def main():
    cv2.setNumThreads(1)
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"implementation": "independent paper-near adaptation",
        "paper_reproduction": False, "fps":FPS, "roi_xyxy_after_320x180_resize":ROI,
        "resize_roi_to": [160,160], "clip_length_s": 10,
        "patches": "25 grid plus 16 overlapping centroidal", "patchwise_flow":True,
        "pt_sampling": "20 deterministic uniform random points per patch",
        "pt_threshold":PT_TH, "fn_l2_normalization": "per patch per 10s clip",
        "fn_threshold":FN_TH, "temporal_cluster_max_span_s":CLUSTER_S,
        "budget_adapter": "rank clusters by number of triggering patches plus largest signal, 3s NMS",
        "labels_used_for_selection":False,
        "departures": ["central caption-free cooking ROI", "independent OpenCV parameters/code",
                       "non-overlapping 10s clips of long edited cooking videos",
                       "budget adapter is not in paper"]}, "videos": []}
    for v in source["videos"]:
        video = find_video(v["video"])
        start = time.perf_counter()
        frames = decode(video)
        raw, execution, trigger = candidate_sets(frames,np.random.default_rng(SEED))
        budget = v["by_budget"]["4"]["candidate_count"]
        methods = {}
        for name, arr in raw.items():
            methods[name] = {"raw_candidates_s":sorted(set(t for t,_ in arr)),
                             "budget_candidates_s":fixed_budget(arr,budget)}
        result["videos"].append({"video":v["video"],"frames":len(frames),
          "duration_s":v["duration_s"],"budget":budget,
          "runtime_s":time.perf_counter()-start,"compute_s":execution,
          "trigger":trigger,"methods":methods})
        DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print("done",v["video"],"frames",len(frames),"runtime",round(result["videos"][-1]["runtime_s"],1),flush=True)
    # Predictions frozen: now and only now read labels from the source object.
    for item, v in zip(result["videos"],source["videos"]):
        labels = v["label_boundary_s"]
        item["label_boundary_s"] = labels
        for method in item["methods"].values():
            method["metrics"] = {kind:{str(tol):match(labels,method[kind+"_candidates_s"],tol)
                                       for tol in (.5,1.,3.)}
                                 for kind in ("raw","budget")}
    totals = {"labels":sum(len(v["label_boundary_s"]) for v in result["videos"]),
              "runtime_s":sum(v["runtime_s"] for v in result["videos"])}
    for name in ("pt","fn","ensemble"):
        totals[name] = {}
        for kind in ("raw","budget"):
            count = sum(len(v["methods"][name][kind+"_candidates_s"]) for v in result["videos"])
            totals[name][kind] = {"candidates":count}
            for tol in (.5,1.,3.):
                ms = [p for v in result["videos"] for p in v["methods"][name]["metrics"][kind][str(tol)]["matches"]]
                totals[name][kind][str(tol)]={"found":len(ms),"recall":len(ms)/totals["labels"],
                   "matched_mae_s":float(np.mean([p["error_s"] for p in ms])) if ms else None}
    result["totals"]=totals
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("TOTAL",json.dumps(totals,ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
