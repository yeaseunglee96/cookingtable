"""Evaluate the existing 4fps frame-difference recipe on exact FlowGEBD inputs."""
import json
import sys
import time
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
from reproduce_labeled_s1_benchmark import diff_energy, peak_score, ranked_peaks
from reproduce_flowgebd_pt_fn_pilot import match
from reproduce_flowgebd_paper_near import decode, find_video

SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "flowgebd_matched_input_diff.json"


def main():
    src = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design":{"fps":4,"roi":"same as FlowGEBD paper-near run",
             "grayscale_input":"same 160x160 resized ROI, no extra blur",
             "difference":"threshold 20, top 4 of 4x4 tile activity, previous benchmark",
             "ranking":"previous benchmark onset score, local maxima, 3-second NMS",
             "labels_used_for_selection":False},"videos":[]}
    for v in src["videos"]:
        start=time.perf_counter()
        video=find_video(v["video"])
        frames=decode(video)
        signal=np.array([0.]+[diff_energy(frames[i],frames[i-1])
                               for i in range(1,len(frames))])
        times=np.arange(len(frames))/4
        ranks=ranked_peaks(times,peak_score(signal,4))
        count=v["by_budget"]["4"]["candidate_count"]
        candidates=sorted(round(float(times[i]),3) for i in ranks[:count])
        result["videos"].append({"video":v["video"],"frames":len(frames),
                                 "runtime_s":time.perf_counter()-start,
                                 "candidates_s":candidates})
        DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print("done",v["video"],flush=True)
    for item,v in zip(result["videos"],src["videos"]):
        item["label_boundary_s"]=v["label_boundary_s"]
        item["metrics"]={str(t):match(v["label_boundary_s"],item["candidates_s"],t)
                          for t in (.5,1.,3.)}
    result["totals"]={"labels":sum(len(v["label_boundary_s"]) for v in result["videos"]),
                      "candidates":sum(len(v["candidates_s"]) for v in result["videos"]),
                      "runtime_s":sum(v["runtime_s"] for v in result["videos"])}
    for t in (.5,1.,3.):
        matched=[p for v in result["videos"] for p in v["metrics"][str(t)]["matches"]]
        result["totals"][str(t)]={"found":len(matched),"recall":len(matched)/result["totals"]["labels"],
            "matched_mae_s":float(np.mean([x["error_s"] for x in matched])) if matched else None}
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("TOTAL",result["totals"],flush=True)


if __name__=="__main__":
    main()
