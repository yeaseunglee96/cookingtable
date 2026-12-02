"""Replace wall time inflated by workstation suspension; verify identical predictions."""
import json
import sys
import time
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
from reproduce_6fps_frame_difference import DEST, FPS, SOURCE
from reproduce_labeled_s1_benchmark import diff_energy, peak_score, ranked_peaks
from reproduce_flowgebd_paper_near import decode, find_video

src = json.loads(SOURCE.read_text(encoding="utf-8"))
result = json.loads(DEST.read_text(encoding="utf-8"))
block = src["videos"][-1]
item = result["videos"][-1]
start = time.perf_counter()
frames = decode(find_video(block["video"]), fps=FPS)
energy = np.array([0.] + [diff_energy(frames[i],frames[i-1])
                          for i in range(1,len(frames))])
times = np.arange(len(frames))/FPS
rank = ranked_peaks(times, peak_score(energy,FPS))
for rate in (2,4,8):
    count = block["by_budget"][str(rate)]["candidate_count"]
    candidate = sorted(round(float(times[i]),3) for i in rank[:count])
    assert candidate == item["candidates_s"][str(rate)], rate
item["runtime_s"] = time.perf_counter()-start
result["totals"]["runtime_s"] = sum(v["runtime_s"] for v in result["videos"])
result["design"]["timing_note"] = "Fourth video wall time remeasured after workstation suspension; candidates confirmed identical."
DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
print("remeasured",item["runtime_s"],"total",result["totals"]["runtime_s"],flush=True)
