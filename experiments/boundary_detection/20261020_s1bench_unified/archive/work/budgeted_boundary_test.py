"""One-video, caption-excluded boundary proposal test.

This is a fixed, untrained AKS/T*-inspired selector, not either paper's model.
It uses cached visual embeddings and motion scores; no VLM is invoked.
"""
import json
from pathlib import Path

import numpy as np

from boundary_eval import GT, kts, metrics

ROOT = Path(__file__).parent
DATA = ROOT if (ROOT / "clip_masked_1fps.npy").exists() else ROOT.parent / "work"
TIMES = np.arange(3, 134)
FEATURES = np.load(DATA / "clip_masked_1fps.npy").astype(np.float64)
FLOW = json.loads((DATA / "flow_boundary_results.json").read_text(encoding="utf-8"))["signal"]
FLOW_T = np.asarray([row["t_s"] for row in FLOW])
FLOW_S = np.asarray([row["score"] for row in FLOW])


def local_visual(t):
    i = int(round(t)) - 3
    a, b = max(0, i-2), min(len(FEATURES)-1, i+2)
    return max(0.0, 1.0-float(FEATURES[a] @ FEATURES[b]))


def local_motion(t):
    mask = np.abs(FLOW_T-t) <= 1.0
    return float(FLOW_S[mask].max()) if mask.any() else 0.0


def peaks(n=32):
    ids = [i for i in range(1, len(FLOW_S)-1)
           if FLOW_S[i] >= FLOW_S[i-1] and FLOW_S[i] >= FLOW_S[i+1]]
    chosen = []
    for i in sorted(ids, key=lambda i: (-FLOW_S[i], FLOW_T[i])):
        t = float(FLOW_T[i])
        if 5 <= t <= 131 and all(abs(t-FLOW_T[j]) >= 2 for j in chosen):
            chosen.append(i)
        if len(chosen) == n:
            break
    return [float(FLOW_T[i]) for i in chosen]


def pool():
    # The budget and weights below are fixed before examining outcomes.
    # Cluster nearby proposals so two sensors do not consume two slots.
    sources = [(float(TIMES[i]), "kts") for i in kts(FEATURES, 32)]
    sources += [(t, "motion") for t in peaks()]
    sources += [(float(t), "uniform") for t in np.linspace(7, 129, 16)]
    sources.sort()
    clusters = []
    for t, source in sources:
        if clusters and t-clusters[-1][-1][0] <= 1.0:
            clusters[-1].append((t, source))
        else:
            clusters.append([(t, source)])
    vvals = np.asarray([local_visual(np.mean([x[0] for x in c])) for c in clusters])
    mvals = np.asarray([local_motion(np.mean([x[0] for x in c])) for c in clusters])
    vscale, mscale = np.percentile(vvals, 90)+1e-9, np.percentile(mvals, 90)+1e-9
    result = []
    for c, v, m in zip(clusters, vvals, mvals):
        src = sorted(set(x[1] for x in c))
        # One calibrated score for every candidate; mild KTS prior and
        # a motion boost retain motion-only proposals without dominating.
        score = (0.55*min(v/vscale, 1.5) + 0.35*min(m/mscale, 1.5)
                 + 0.10*('kts' in src))
        result.append({"t_s": round(float(np.mean([x[0] for x in c])), 3),
                       "sources": src, "visual": float(v), "motion": float(m),
                       "score": float(score)})
    return result


def select(candidates, budget, coverage=False):
    chosen = []
    while len(chosen) < budget:
        eligible = [c for c in candidates if c not in chosen and
                    all(abs(c["t_s"]-x["t_s"]) >= 3 for x in chosen)]
        if not eligible:
            raise RuntimeError("candidate pool exhausted")
        def priority(c):
            if not coverage:
                return c["score"]
            # Penalize proposals in already observed neighborhoods and
            # reward coverage of long gaps. This is a fixed diversity term.
            distance = min([abs(c["t_s"]-x["t_s"]) for x in chosen] or [20])
            return c["score"] + 0.25*min(distance/20, 1)
        chosen.append(max(eligible, key=lambda c: (priority(c), -c["t_s"])))
    return sorted(chosen, key=lambda c: c["t_s"])


def refine(candidates):
    # A cheap, no-VLM localization attempt. Keep separate from coarse scores.
    out = []
    for c in candidates:
        center = c["t_s"]
        neighborhood = np.where(np.abs(FLOW_T-center) <= 1.0)[0]
        if len(neighborhood):
            i = max(neighborhood, key=lambda i: FLOW_S[i])
            t = round(float(FLOW_T[i]), 2)
        else:
            t = center
        out.append(t)
    return sorted(out)


def main():
    candidates = pool()
    results = {"video": "U84grB8u_-k.mp4", "selection_used_ground_truth": False,
               "input": "cached 1fps cropped CLIP embeddings (131 frames), cropped 4.17fps optical flow (542 frames); no subtitle/audio/OCR",
               "method": "fixed score of visual change and motion, KTS/motion/uniform pool, optional coverage term, optional 1s motion refinement",
               "vlm_calls": 0, "preprocessing_cost": "131 CLIP embeddings + 542 optical-flow frames; reused cache, no fresh timing",
               "ground_truth_action_onsets_s": GT, "conditions": {},
               "candidate_pool": candidates}
    for n in [8, 12, 16, 20]:
        result = {}
        for coverage in [False, True]:
            chosen = select(candidates, n, coverage)
            coarse = [c["t_s"] for c in chosen]
            name = "coverage" if coverage else "score_only"
            result[name] = {"candidates_s": coarse, "selected": chosen,
                            "coarse": metrics(coarse),
                            "motion_refined_s": refine(chosen),
                            "motion_refined": metrics(refine(chosen))}
        kts_pred = [int(TIMES[i]) for i in kts(FEATURES, n)]
        uniform = [float(t) for t in np.linspace(6, 131, n)]
        result["kts"] = {"candidates_s": kts_pred, **metrics(kts_pred)}
        result["uniform"] = {"candidates_s": uniform, **metrics(uniform)}
        results["conditions"][str(n)] = result
    (ROOT / "budgeted_boundary_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    for n, block in results["conditions"].items():
        print(n, {key: value.get("coarse", value)["matched"]
                  for key, value in block.items()})


if __name__ == "__main__":
    main()
