# S1 실험 Python 코드 전체 보관본

이 문서는 작성 시점의 `outputs/*.py`와 `work/*.py` **64개 파일**의 전체 소스를 담는다.
방법론별 실행 순서와 결과 파일은 [코드 안내서](s1_method_code_index.md)를 먼저 본다.
`outputs/`는 재현용으로 정리된 코드이고, `work/`는 원형·초기 실험·시각 검토·집계 보조 코드다.
같은 실험의 두 버전이 모두 들어 있을 수 있다. SHA-256은 원본 파일 바이트 기준이다.
모델 가중치, 영상, CSV, NPY, JSON은 이 문서에 포함하지 않는다.

## outputs/: 26개 파일

| 번호 | 파일 | 줄 수 | SHA-256 앞 12자리 |
|---:|---|---:|---|
| 1 | [boundary_eval.py](../outputs/boundary_eval.py) | 50 | `7b257d4b4e8c` |
| 2 | [evaluate_s1_change_only.py](../outputs/evaluate_s1_change_only.py) | 68 | `affdf41de27d` |
| 3 | [evaluate_s1_multiscale.py](../outputs/evaluate_s1_multiscale.py) | 73 | `20b2526e4fc2` |
| 4 | [reproduce_6fps_frame_difference.py](../outputs/reproduce_6fps_frame_difference.py) | 85 | `382d77ff443a` |
| 5 | [reproduce_adaptive_sampling.py](../outputs/reproduce_adaptive_sampling.py) | 125 | `d46d04c5db3a` |
| 6 | [reproduce_budgeted_boundary_test.py](../outputs/reproduce_budgeted_boundary_test.py) | 139 | `f51ac5f25390` |
| 7 | [reproduce_clip_gpu_runtime_check.py](../outputs/reproduce_clip_gpu_runtime_check.py) | 57 | `6b6696ac235a` |
| 8 | [reproduce_clip_recipe.py](../outputs/reproduce_clip_recipe.py) | 116 | `bd2c747bad59` |
| 9 | [reproduce_dinov3_base_kts.py](../outputs/reproduce_dinov3_base_kts.py) | 131 | `1ac7dfbd9afe` |
| 10 | [reproduce_fast_frame_diff.py](../outputs/reproduce_fast_frame_diff.py) | 55 | `9bc5b1d76efe` |
| 11 | [reproduce_flow_boundary.py](../outputs/reproduce_flow_boundary.py) | 102 | `9a2ae186e768` |
| 12 | [reproduce_flowgebd_matched_input_diff.py](../outputs/reproduce_flowgebd_matched_input_diff.py) | 57 | `49904e3afb4c` |
| 13 | [reproduce_flowgebd_paper_near.py](../outputs/reproduce_flowgebd_paper_near.py) | 221 | `c773bdee4f0c` |
| 14 | [reproduce_flowgebd_pt_fn_pilot.py](../outputs/reproduce_flowgebd_pt_fn_pilot.py) | 251 | `3fcb85fd3d46` |
| 15 | [reproduce_fusion_boundary.py](../outputs/reproduce_fusion_boundary.py) | 181 | `5df1f77e13ec` |
| 16 | [reproduce_hoi_proxy.py](../outputs/reproduce_hoi_proxy.py) | 162 | `fb9055cbb75a` |
| 17 | [reproduce_kts.py](../outputs/reproduce_kts.py) | 105 | `6b131d7dde72` |
| 18 | [reproduce_kts_fps_ablation.py](../outputs/reproduce_kts_fps_ablation.py) | 125 | `cbee0d19e8e8` |
| 19 | [reproduce_labeled_s1_benchmark.py](../outputs/reproduce_labeled_s1_benchmark.py) | 228 | `dacd95ffc332` |
| 20 | [reproduce_local_similarity_boundary.py](../outputs/reproduce_local_similarity_boundary.py) | 113 | `3d211aa5ebac` |
| 21 | [reproduce_local_timestamp_refinement.py](../outputs/reproduce_local_timestamp_refinement.py) | 223 | `318b75b2c835` |
| 22 | [reproduce_ordered_recipe_alignment_test.py](../outputs/reproduce_ordered_recipe_alignment_test.py) | 110 | `fb0edc16fd7b` |
| 23 | [reproduce_pelt.py](../outputs/reproduce_pelt.py) | 134 | `d6e8308f3002` |
| 24 | [reproduce_s1_multiscale_test.py](../outputs/reproduce_s1_multiscale_test.py) | 106 | `bc50561e0947` |
| 25 | [reproduce_s1_synthesis_metrics.py](../outputs/reproduce_s1_synthesis_metrics.py) | 47 | `756c60d1850f` |
| 26 | [reproduce_short_action_rescue.py](../outputs/reproduce_short_action_rescue.py) | 132 | `974697cf7be3` |

### outputs/boundary_eval.py

SHA-256: `7b257d4b4e8c4a9aadfb6a01a0448d66f942ad0604dbbf66c93e819df07cec2a`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Numerical boundary segmentation and one-to-one timestamp evaluation."""
from functools import lru_cache

import numpy as np

GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]


def kts(features, n_boundaries, min_length=3):
    gram = features @ features.T
    n = len(features)
    prefix = np.zeros((n+1, n+1), dtype=np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    def score(i, j):
        return (prefix[j, j]-prefix[i, j]-prefix[j, i]+prefix[i, i])/(j-i)
    m = n_boundaries+1
    dp = np.full((m+1, n+1), -np.inf)
    back = np.full((m+1, n+1), -1, dtype=int)
    dp[0, 0] = 0
    for s in range(1, m+1):
        for j in range(s*min_length, n+1):
            for i in range((s-1)*min_length, j-min_length+1):
                value = dp[s-1, i]+score(i, j)
                if value > dp[s, j]:
                    dp[s, j], back[s, j] = value, i
    starts, j = [], n
    for s in range(m, 0, -1):
        j = int(back[s, j])
        starts.append(j)
    return sorted(x for x in starts if x > 0)


def metrics(pred, tol=3):
    gt, pred = tuple(sorted(GT)), tuple(sorted(pred))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0, ())
        options = [solve(i+1, j), solve(i, j+1)]
        err = abs(gt[i]-pred[j])
        if err <= tol:
            n, e, pairs = solve(i+1, j+1)
            options.append((n+1, e+err, ((gt[i], pred[j], err),)+pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    n, _, pairs = solve(0, 0)
    matches = [{"gt": g, "candidate": p, "error_s": e} for g, p, e in pairs]
    return {"recall": n/len(gt), "matched": n, "total_gt": len(gt),
            "median_error_s": float(np.median([x["error_s"] for x in matches])) if matches else None,
            "matches": matches,
            "missed_gt": sorted(set(gt)-{x[0] for x in pairs})}
~~~~

</details>

### outputs/evaluate_s1_change_only.py

SHA-256: `affdf41de27dc884cff3180c87ecd178af6e085248ae892b4d9e392ad40eabcc`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Boundary-only S1 audit; no action names or semantic matches are scored."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEW = json.loads((ROOT / "s1_multiscale_results.json").read_text(encoding="utf-8"))
FLOW = json.loads((ROOT / "flow_boundary_results.json").read_text(encoding="utf-8"))
OLD = json.loads((ROOT.parent / "outputs" / "fast_frame_diff_evaluation.json").read_text(encoding="utf-8"))
KTS = json.loads((ROOT / "kts_results.json").read_text(encoding="utf-8"))

# Provisional visually observable transition starts, including changes excluded
# from the earlier 11-action target list. Derived from the user's time ranges
# and an earlier caption-free visual review; not a blinded independent label set.
BOUNDARIES = [5, 13, 18, 23, 29, 40, 47, 53, 58, 71, 75, 79, 84, 93, 104, 111, 124]


def match(pred, tolerance=1.5):
    pred = sorted(float(x) for x in pred)
    gt = BOUNDARIES

    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i + 1, j), solve(i, j + 1)]
        error = abs(gt[i] - pred[j])
        if error <= tolerance:
            n, total, pairs = solve(i + 1, j + 1)
            options.append((n + 1, total + error, ((gt[i], pred[j], error),) + pairs))
        return max(options, key=lambda x: (x[0], -x[1]))

    n, error, pairs = solve(0, 0)
    matched_gt = {x[0] for x in pairs}
    return {
        "matched": n, "total_boundaries": len(gt), "recall": n / len(gt),
        "candidate_count": len(pred), "provisional_precision": n / len(pred),
        "mean_abs_error_s": error / n if n else None,
        "missed_boundary_s": [x for x in gt if x not in matched_gt],
        "matches": [{"boundary_s": a, "candidate_s": b, "error_s": e} for a, b, e in pairs],
    }


res = {
    "purpose": "S1 time-of-change retrieval only; action names ignored",
    "boundary_annotation_status": "provisional, single-reviewer, not exhaustive or independent",
    "reference_boundary_s": BOUNDARIES,
    "tolerance_s": 1.5,
    "selection_used_reference": False,
    "by_budget": {},
}
for k in (12, 16, 20):
    cond = NEW["conditions"][str(k)]
    flow = (FLOW["conditions"][str(k)]["candidates_s"] if str(k) in FLOW["conditions"]
            else OLD["conditions"][f"full_flow_{k}"]["candidates_s"])
    methods = {
        "frame_difference": cond["fast_s"],
        "difference_plus_slow": cond["hybrid_s"],
        "optical_flow": flow,
    }
    if k in (12, 20):
        methods["clip_kts"] = KTS["conditions"][f"kts_{k}"]["candidates_s"]
    res["by_budget"][str(k)] = {name: match(candidates) for name, candidates in methods.items()}
    for name, value in res["by_budget"][str(k)].items():
        print(k, name, value["matched"], value["missed_boundary_s"])

(ROOT / "s1_change_only_evaluation.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
~~~~

</details>

### outputs/evaluate_s1_multiscale.py

SHA-256: `20b2526e4fc200adf450741c15d1e28ae167b63e9884295ec88edfb50ababc30`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Evaluate locked S1 candidates against prior single-reviewer visual anchors."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "s1_multiscale_results.json").read_text(encoding="utf-8"))
KTS = json.loads((ROOT / "kts_results.json").read_text(encoding="utf-8"))
FLOW = json.loads((ROOT / "flow_boundary_results.json").read_text(encoding="utf-8"))
PREVIOUS = json.loads((ROOT.parent / "outputs" / "fast_frame_diff_evaluation.json").read_text(encoding="utf-8"))

# Approximate visible starts from the earlier caption-excluded visual audit.
# Ingredient identity is not asserted from the images alone.
ANCHORS = {
    "기름 바르기": 18, "예열 전 뚜껑 닫기": 23, "고기 올리기": 40,
    "첫 양념": 47, "둘째 양념": 53, "첫 굽기 전 뚜껑 닫기": 58,
    "양면 팬 뒤집기": 71, "뒤집은 면 첫 양념": 79,
    "뒤집은 면 둘째 양념": 84, "둘째 굽기 전 뚜껑 닫기": 93,
    "조리 후 뚜껑 열기": 104,
}


def evaluate(candidates, tolerance=1.5):
    gt = list(ANCHORS.items())
    pred = sorted(float(t) for t in candidates)

    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        choices = [solve(i + 1, j), solve(i, j + 1)]
        err = abs(gt[i][1] - pred[j])
        if err <= tolerance:
            n, total, pairs = solve(i + 1, j + 1)
            choices.append((n + 1, total + err, ((gt[i][0], gt[i][1], pred[j], err),) + pairs))
        return max(choices, key=lambda item: (item[0], -item[1]))

    count, total_error, pairs = solve(0, 0)
    found = {p[0] for p in pairs}
    return {
        "matched": count, "total": len(gt), "recall": count / len(gt),
        "candidate_count": len(pred), "target_precision": count / len(pred),
        "mean_abs_anchor_error_s": total_error / count if count else None,
        "missed": [name for name in ANCHORS if name not in found],
        "pairs": [{"action": name, "anchor_s": a, "candidate_s": b, "error_s": e}
                  for name, a, b, e in pairs],
    }


result = {
    "scope": "S1 candidate retrieval only; not VLM semantic accuracy or S4 final boundaries",
    "ground_truth": "single-reviewer approximate visible onsets from previous caption-excluded audit",
    "tolerance_s": 1.5,
    "selection_did_not_use_anchors": True,
    "conditions": {},
}
for n in (12, 16, 20):
    block = DATA["conditions"][str(n)]
    flow_candidates = (FLOW["conditions"][str(n)]["candidates_s"] if str(n) in FLOW["conditions"]
                       else PREVIOUS["conditions"][f"full_flow_{n}"]["candidates_s"])
    result["conditions"][str(n)] = {
        "fast_difference": evaluate(block["fast_s"]),
        "fast_plus_slow_quota": evaluate(block["hybrid_s"]),
        "optical_flow": evaluate(flow_candidates),
    }
    if n in (12, 20):
        result["conditions"][str(n)]["clip_kts"] = evaluate(
            KTS["conditions"][f"kts_{n}"]["candidates_s"])
    for name, score in result["conditions"][str(n)].items():
        print(n, name, score["matched"], score["missed"], round(score["mean_abs_anchor_error_s"], 2))

(ROOT / "s1_multiscale_evaluation.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
~~~~

</details>

### outputs/reproduce_6fps_frame_difference.py

SHA-256: `382d77ff443a156d505c37e5c8657b61ff5c9f08c58e67d8a4ba0c31c2248e1c`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Label-blind 6fps vs prior 4fps S1 frame-difference experiment.

Only the sampling rate changes from the matched-input 4fps experiment.
ROI, 160x160 preprocessing, difference energy, scoring, and 3s NMS match it.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "outputs"))
from reproduce_labeled_s1_benchmark import diff_energy, peak_score, ranked_peaks
from reproduce_flowgebd_pt_fn_pilot import match
from reproduce_flowgebd_paper_near import ROOT, decode

FPS = 6
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "frame_difference_6fps_results.json"


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {
        "fps": FPS, "roi": "(26,14,275,169) after scale 320x180",
        "grayscale_input": "same 160x160 ROI as matched-input 4fps run; no extra blur",
        "difference": "abs pixel diff >20; mean of top 4 of 4x4 tile change fractions",
        "scoring": "0.5 normalized energy + 0.5 normalized positive onset against past 1s median",
        "selection": "local peaks, rank by score, 3-second minimum gap",
        "budget_candidates_per_min": [2, 4, 8],
        "labels_used_for_selection": False}, "videos": []}
    for block in source["videos"]:
        start = time.perf_counter()
        # The source collection may be regrouped under a participant folder.
        # Resolve the exact filename rather than assuming its parent directory.
        matches = [p for p in ROOT.rglob(block["video"]) if p.is_file()]
        if len(matches) != 1:
            raise RuntimeError(f"expected one source video, found {len(matches)}: {block['video']}")
        video = matches[0]
        frames = decode(video, fps=FPS)
        energy = np.array([0.] + [diff_energy(frames[i], frames[i-1])
                                  for i in range(1, len(frames))])
        times = np.arange(len(frames)) / FPS
        score = peak_score(energy, FPS)
        rank = ranked_peaks(times, score)
        candidates = {}
        for rate in (2, 4, 8):
            count = block["by_budget"][str(rate)]["candidate_count"]
            if len(rank) < count:
                raise RuntimeError(f"insufficient peaks: {video.name}, {rate}/min")
            candidates[str(rate)] = sorted(round(float(times[i]), 3) for i in rank[:count])
        item = {"video": block["video"], "frames": len(frames),
                "runtime_s": time.perf_counter()-start, "candidates_s": candidates}
        result["videos"].append(item)
        DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("done", block["video"], len(frames), round(item["runtime_s"], 1), flush=True)
    # All prediction lists have been written before any labels are used.
    for item, block in zip(result["videos"], source["videos"]):
        labels = block["label_boundary_s"]
        item["label_boundary_s"] = labels
        item["metrics"] = {rate: {str(t): match(labels, pred, t)
                                  for t in (.5, 1., 3.)}
                           for rate, pred in item["candidates_s"].items()}
    totals = {"labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
              "frames": sum(v["frames"] for v in result["videos"]),
              "runtime_s": sum(v["runtime_s"] for v in result["videos"])}
    for rate in ("2", "4", "8"):
        totals[rate] = {"candidates": sum(len(v["candidates_s"][rate]) for v in result["videos"])}
        for tol in (.5, 1., 3.):
            matches = [p for v in result["videos"]
                       for p in v["metrics"][rate][str(tol)]["matches"]]
            totals[rate][str(tol)] = {"found": len(matches),
                "recall": len(matches)/totals["labels"],
                "matched_mae_s": float(np.mean([p["error_s"] for p in matches])) if matches else None}
    result["totals"] = totals
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TOTAL", json.dumps(totals, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_adaptive_sampling.py

SHA-256: `d46d04c5db3a137a7c82c38956116c20e5008baa984489f7dc852234573a8155`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Retrospective frame-budget pilot using caption-excluded, cached CLIP features.

The selector sees only features at indices it requests. Ground truth is used
only after candidate selection. This is NOT the trained AdaFrame policy.
"""
import json
from pathlib import Path

import numpy as np

from reproduce_kts import GT, kts

ROOT = Path(__file__).parent
FEATURES = np.load(ROOT / 'clip_masked_1fps.npy').astype(np.float64)
TIMES = np.arange(3, 134)
assert len(FEATURES) == len(TIMES)


def adaptive_indices(budget):
    # A fixed 8-second overview. Each later frame bisects the interval with
    # the largest visual change and uncertainty from its unexplored length.
    selected = set(range(0, len(TIMES), 8)) | {len(TIMES)-1}
    trace = []
    while len(selected) < budget:
        pairs = list(zip(sorted(selected)[:-1], sorted(selected)[1:]))
        options = []
        for a, b in pairs:
            gap = b-a
            if gap <= 1:
                continue
            distance = max(0., 1. - float(FEATURES[a] @ FEATURES[b]))
            # Length floor explores seemingly stable intervals as well,
            # since a short transient could occur between similar endpoints.
            priority = distance * np.sqrt(gap) + 0.02 * gap
            options.append((priority, gap, -a, a, b))
        _, _, _, a, b = max(options)
        mid = (a+b)//2
        selected.add(mid)
        trace.append({'observed_s': int(TIMES[mid]),
                      'parent_interval_s': [int(TIMES[a]),int(TIMES[b])]})
    return sorted(selected),trace


def uniform_indices(budget):
    raw = np.rint(np.linspace(0, len(TIMES)-1, budget)).astype(int)
    assert len(set(raw)) == budget
    return sorted(raw)


def proposals(indices, count, min_gap_s=3):
    # A change is localized to an observed pair; use its temporal midpoint.
    adjacent=[]
    for a,b in zip(indices[:-1],indices[1:]):
        distance=max(0.,1.-float(FEATURES[a]@FEATURES[b]))
        candidate=int(np.rint((TIMES[a]+TIMES[b])/2))
        adjacent.append((distance,candidate,int(TIMES[a]),int(TIMES[b])))
    chosen=[]
    scored=[]
    for score,t,a,b in sorted(adjacent,key=lambda x:-x[0]):
        if all(abs(t-c)>=min_gap_s for c in chosen):
            chosen.append(t)
            scored.append({'candidate_s':t,'visual_distance':score,
                           'observed_interval_s':[a,b]})
        if len(chosen)==count:
            break
    return sorted(chosen),scored


def metrics(pred, tol=3):
    # Maximize the number of one-to-one matches, then minimize total error.
    # This avoids losing a match when two nearby events share a candidate.
    from functools import lru_cache
    gt=tuple(sorted(GT)); pred=tuple(sorted(pred))
    @lru_cache(None)
    def solve(i,j):
        if i==len(gt) or j==len(pred): return (0,0,())
        options=[solve(i+1,j),solve(i,j+1)]
        err=abs(gt[i]-pred[j])
        if err<=tol:
            n,e,pairs=solve(i+1,j+1)
            options.append((n+1,e+err,((gt[i],pred[j],err),)+pairs))
        return max(options,key=lambda x:(x[0],-x[1]))
    n,error,pairs=solve(0,0)
    matches=[{'gt':g,'candidate':p,'error_s':e} for g,p,e in pairs]
    return {'recall':n/len(gt),'matched':n,'total_gt':len(gt),
            'median_error_s':float(np.median([x['error_s'] for x in matches])) if matches else None,
            'matches':matches,'missed_gt':sorted(set(gt)-{x[0] for x in pairs})}


def main():
    result={'video':'U84grB8u_-k.mp4',
            'input':'cached CLIP ViT-B/32 image features at 1 fps, seconds 3..133, crop x=40:350 y=10:260; selector accesses only requested indices',
            'ground_truth_action_onsets_s':GT,
            'selection_used_ground_truth':False,
            'approach':'fixed 8-second overview then priority bisection; not the trained AdaFrame model',
            'conditions':{}}
    for frame_budget in [24,40,64]:
        adaptive,trace=adaptive_indices(frame_budget)
        uniform=uniform_indices(frame_budget)
        block={}
        for name,indices in [('adaptive',adaptive),('uniform',uniform)]:
            method={'observed_frame_count':len(indices),
                    'observed_s':[int(TIMES[i]) for i in indices]}
            if name=='adaptive': method['selection_trace']=trace
            for candidate_budget in [12,20]:
                pred,ranked=proposals(indices,candidate_budget)
                method[f'candidates_{candidate_budget}']={'candidates_s':pred,
                    'ranked_proposals':ranked,**metrics(pred)}
            block[name]=method
        result['conditions'][str(frame_budget)]=block
    for n in [12,20]:
        full=[int(TIMES[i]) for i in kts(FEATURES,n)]
        result[f'full_131_frame_kts_{n}']={'candidates_s':full,**metrics(full)}
    (ROOT/'adaptive_sampling_results.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for budget,block in result['conditions'].items():
        print('frames',budget)
        for name,cond in block.items():
            for n in [12,20]:
                c=cond[f'candidates_{n}']
                print(name,n,c['matched'],c['missed_gt'],c['candidates_s'])


if __name__=='__main__':
    main()
~~~~

</details>

### outputs/reproduce_budgeted_boundary_test.py

SHA-256: `f51ac5f2539009f40239eb194fd4bd8f61f38f1818779c736a83456214fae80c`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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
~~~~

</details>

### outputs/reproduce_clip_gpu_runtime_check.py

SHA-256: `6b6696ac235ab91d281ed912f3e910b3b182fbb178639dab1e817d411b7320e1`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Measure CLIP visual-feature latency under the DINO pilot's GPU settings."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
OUT = Path(__file__).parent


def main():
    cap = cv2.VideoCapture(str(VIDEO))
    images = []
    for t in range(3, 134):
        cap.set(cv2.CAP_PROP_POS_MSEC, t*1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        images.append(Image.fromarray(cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)))
    cap.release()
    model_id = "openai/clip-vit-base-patch32"
    processor = CLIPProcessor.from_pretrained(model_id, local_files_only=True)
    model = CLIPModel.from_pretrained(model_id, local_files_only=True).eval().to("cuda")
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    start = time.perf_counter()
    chunks = []
    for i in range(0, len(images), 4):
        inputs = processor(images=images[i:i+4], return_tensors="pt")
        inputs = {key: value.to("cuda") for key, value in inputs.items()}
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            feature = model.get_image_features(**inputs)
        if hasattr(feature, "pooler_output"):
            feature = feature.pooler_output
        feature = torch.nn.functional.normalize(feature.float(), dim=-1)
        chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    elapsed = time.perf_counter()-start
    fresh = np.concatenate(chunks)
    cached = np.load(OUT / "clip_masked_1fps.npy")
    cos = np.sum(fresh*cached, axis=1)/(np.linalg.norm(fresh, axis=1)*np.linalg.norm(cached, axis=1))
    result = {"clip_feature_extraction_s_excluding_model_loading": round(elapsed, 3),
              "clip_peak_allocated_gpu_mb": round(torch.cuda.max_memory_allocated()/1024**2, 1),
              "fresh_vs_cached_cosine_min": float(np.min(cos)),
              "fresh_vs_cached_cosine_mean": float(np.mean(cos)),
              "batch_size": 4, "amp": "float16", "frames": len(images)}
    (OUT / "clip_gpu_runtime_check.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_clip_recipe.py

SHA-256: `bd2c747bad597a08d7253511c3113320e58feb390cc8c1a1e3c9f6b7dc5edfe7`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free lightweight vision-language probe for the recipe-guided hypothesis.

Uses cached CLIP image embeddings from kts_experiment.py. No target timestamps are
used in candidate selection; they are read only in the evaluation section.
"""
import json
import time
from pathlib import Path

import numpy as np
import torch
from scipy.ndimage import gaussian_filter1d
from transformers import CLIPModel, CLIPTokenizerFast

ROOT = Path(__file__).parent
MODEL = 'openai/clip-vit-base-patch32'
SECONDS = np.arange(3, 134)
GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]

DISHES = {
    'steak': 'a top-down photo of a cooked beef steak in a frying pan',
    'fried_rice': 'a top-down photo of fried rice in a frying pan',
    'ramen': 'a top-down photo of ramen noodles in a cooking pot',
    'pancake': 'a top-down photo of a pancake in a frying pan',
    'omelette': 'a top-down photo of an omelette in a frying pan',
    'grilled_chicken': 'a top-down photo of grilled chicken breast in a frying pan',
    'salmon': 'a top-down photo of grilled salmon in a frying pan',
    'vegetables': 'a top-down photo of stir-fried vegetables in a frying pan',
}

# Generic visual stages for a pan-steak recipe. These contain no video times.
STAGES = {
    'empty_open_pan': 'a top-down photo of an empty open frying pan',
    'oil_poured': 'a top-down photo of a hand pouring oil into a frying pan',
    'raw_meat_added': 'a top-down photo of raw steak in an open frying pan',
    'seasoning_added': 'a top-down photo of a hand sprinkling seasoning over steak',
    'closed_pan': 'a top-down photo of a closed black double-sided frying pan',
    'browned_meat_visible': 'a top-down photo of browned cooked steak in an open frying pan',
    'steak_cutting': 'a top-down photo of a hand cutting cooked steak with a knife',
}

def text_features(model, tokenizer, labels):
    tokens=tokenizer(list(labels.values()),padding=True,truncation=True,return_tensors='pt')
    with torch.inference_mode():
        f=model.get_text_features(**tokens)
        if hasattr(f,'pooler_output'):
            f=f.pooler_output
        f=torch.nn.functional.normalize(f,dim=-1)
    return f.cpu().numpy().astype(np.float64)

def match(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for p in pred for g in GT if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for err,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p);matches.append({'gt':g,'candidate':p,'error_s':err})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'median_error_s':float(np.median([v['error_s'] for v in matches])) if matches else None,
            'missed_gt':sorted(set(GT)-used_g),'matches':sorted(matches,key=lambda x:x['gt'])}

def select_peaks(score,n,min_gap=3):
    # A fixed, label-free policy: strongest semantic-score changes first.
    order=np.argsort(score)[::-1]
    chosen=[]
    for i in order:
        t=int(SECONDS[i])
        if t < 5 or t > 131:
            continue
        if all(abs(t-x)>=min_gap for x in chosen):
            chosen.append(t)
        if len(chosen)==n:
            break
    return sorted(chosen)

def main():
    start=time.perf_counter()
    image=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
    assert image.shape[0]==len(SECONDS)
    model=CLIPModel.from_pretrained(MODEL,local_files_only=True).eval()
    tokenizer=CLIPTokenizerFast.from_pretrained(MODEL,local_files_only=True)
    dish_text=text_features(model,tokenizer,DISHES)
    stage_text=text_features(model,tokenizer,STAGES)
    # Only completed-food frames, well inside the cooking section. Selection is
    # determined by the last 20 seconds of cooking footage, not ground truth.
    final_idx=np.where((SECONDS>=114)&(SECONDS<=133))[0]
    dish_by_frame=image[final_idx] @ dish_text.T
    dish_sim=dish_by_frame.mean(axis=0)
    dish_prob=torch.softmax(torch.tensor(dish_sim*100),dim=0).numpy()
    ranked=sorted([{'dish':k,'similarity':float(dish_sim[j]),'softmax_within_options':float(dish_prob[j])}
                   for j,k in enumerate(DISHES)],key=lambda x:-x['similarity'])

    semantic=image @ stage_text.T
    smooth=gaussian_filter1d(semantic,sigma=1,axis=0)
    # Semantic change at t compares score vector around t; each text dimension
    # is centered and scaled before taking Euclidean distance.
    centered=smooth-smooth.mean(axis=0,keepdims=True)
    scaled=centered/(centered.std(axis=0,keepdims=True)+1e-6)
    change=np.zeros(len(SECONDS))
    change[1:-1]=np.linalg.norm(scaled[2:]-scaled[:-2],axis=1)
    result={'video':'U84grB8u_-k.mp4','model':MODEL,'vision_input':'same 3..133 s caption-excluded crop as KTS',
            'dish_rank_last_20s':ranked,
            'dish_frame_top1_counts_last_20s':{k:int(np.sum(np.argmax(dish_by_frame,axis=1)==j)) for j,k in enumerate(DISHES)},
            'stage_prompts':STAGES,'method':'CLIP text-stage score-vector change; sigma=1 s; nonmax gap 3 s',
            'candidate_selection_uses_gt':False,'runtime_s':None,'conditions':{},
            'stage_similarity_at_seconds':{str(t):{k:round(float(semantic[t-3,j]),4) for j,k in enumerate(STAGES)}
                                           for t in [15,40,50,60,75,90,110,120]}}
    for n in (12,20):
        pred=select_peaks(change,n)
        result['conditions'][f'clip_recipe_{n}']={'candidates_s':pred,**match(pred)}
    result['runtime_s']=round(time.perf_counter()-start,2)
    (ROOT/'clip_recipe_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'dish_rank':ranked[:4],'conditions':{k:{'candidates_s':v['candidates_s'],
          'matched':v['matched'],'missed_gt':v['missed_gt']} for k,v in result['conditions'].items()},
          'runtime_s':result['runtime_s']},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
~~~~

</details>

### outputs/reproduce_dinov3_base_kts.py

SHA-256: `1ac7dfbd9afe6f4f2dd4ce3fb8d480529e570a9dbd5db88c2a13a4b470ed86bc`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Compare DINOv3 ViT-B/16 with the existing CLIP/KTS steak-video baseline.

Run after the official gated Meta model is approved for this HF account.
Requires transformers >= 4.56 and a PyTorch environment with OpenCV.
Only the caption-excluded cooking crop is supplied to either encoder.
"""
import json
import sys
import time
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
LOCAL_DEPS = WORK / "dinov3_pydeps"
if LOCAL_DEPS.exists():
    sys.path.insert(0, str(LOCAL_DEPS))

import cv2
import numpy as np
import torch
from PIL import Image
from packaging.version import Version

from boundary_eval import GT, kts, metrics

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
MODEL_ID = "facebook/dinov3-vitb16-pretrain-lvd1689m"
TIMES = np.arange(3, 134)
BUDGETS = (12, 16, 20)


def cropped_frames():
    cap = cv2.VideoCapture(str(VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(VIDEO)
    images = []
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC, int(t) * 1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f"Frame at {t}s unavailable")
        # Same crop as the previous CLIP test: right captions and bottom timer
        # are outside x=40:350, y=10:260.
        images.append(Image.fromarray(cv2.cvtColor(frame[10:260, 40:350],
                                                      cv2.COLOR_BGR2RGB)))
    cap.release()
    return images


def extract(images):
    if Version(version("transformers")) < Version("4.56.0"):
        raise RuntimeError("DINOv3 requires transformers >= 4.56.0; update this environment first")
    from transformers import AutoImageProcessor, AutoModel
    try:
        processor = AutoImageProcessor.from_pretrained(MODEL_ID)
        model = AutoModel.from_pretrained(MODEL_ID).eval()
    except Exception as exc:
        if "gated" in str(exc).lower() or "403" in str(exc):
            raise RuntimeError(
                "Official DINOv3 Base access is required at "
                "https://huggingface.co/facebook/dinov3-vitb16-pretrain-lvd1689m"
            ) from exc
        raise
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()
    start = time.perf_counter()
    chunks = []
    for i in range(0, len(images), 4):
        x = processor(images=images[i:i+4], return_tensors="pt")
        x = {key: value.to(device) for key, value in x.items()}
        with torch.inference_mode():
            if device == "cuda":
                with torch.autocast("cuda", dtype=torch.float16):
                    output = model(**x)
            else:
                output = model(**x)
        vector = getattr(output, "pooler_output", None)
        if vector is None:
            vector = output.last_hidden_state[:, 0, :]
        vector = torch.nn.functional.normalize(vector.float(), dim=-1)
        chunks.append(vector.cpu().numpy())
    if device == "cuda":
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - start
    peak_mb = (torch.cuda.max_memory_allocated() / 1024**2) if device == "cuda" else None
    return np.concatenate(chunks).astype(np.float64), device, elapsed, peak_mb


def main():
    if not VIDEO.exists():
        raise FileNotFoundError(VIDEO)
    clip_path = WORK / "clip_masked_1fps.npy"
    if not clip_path.exists():
        raise FileNotFoundError(clip_path)
    images = cropped_frames()
    dino, device, elapsed, peak_mb = extract(images)
    np.save(WORK / "dinov3_base_masked_1fps.npy", dino.astype(np.float32))
    clip = np.load(clip_path).astype(np.float64)
    assert len(dino) == len(clip) == len(TIMES)
    result = {
        "video": str(VIDEO), "models": ["openai/clip-vit-base-patch32", MODEL_ID],
        "input": "same 131 caption-excluded 1fps cooking crops, x=40:350 y=10:260, t=3..133s",
        "ground_truth_action_onsets_s": GT,
        "selection_used_ground_truth": False,
        "dino_device": device,
        "dino_feature_extraction_s_excluding_model_download_and_loading": round(elapsed, 3),
        "dino_peak_allocated_gpu_mb": round(peak_mb, 1) if peak_mb is not None else None,
        "comparison_note": "CLIP vectors reused from prior test. DINO runtime cannot be directly compared to prior CLIP script runtime. Candidate metrics measure timestamp proximity, not semantic action identity.",
        "conditions": {},
    }
    for budget in BUDGETS:
        condition = {}
        for name, features in [("clip", clip), ("dinov3_base", dino)]:
            pred = [int(TIMES[i]) for i in kts(features, budget)]
            condition[name] = {"candidates_s": pred,
                               "plus_minus_1_s": metrics(pred, 1),
                               "plus_minus_3_s": metrics(pred, 3)}
        result["conditions"][str(budget)] = condition
    target = ROOT / "dinov3_base_vs_clip_kts_results.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(target)
    for n, block in result["conditions"].items():
        print(n, {name: x["plus_minus_3_s"]["matched"] for name, x in block.items()})


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_fast_frame_diff.py

SHA-256: `9bc5b1d76efe2c8ee5c59563e51a2756009f46cc23c478ee5effe4b3e5511140`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Fixed-rule exploratory test: frame difference instead of optical flow."""
import json, time
from pathlib import Path
import cv2
import numpy as np

VIDEO=r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT=Path(__file__).resolve().parent / "fast_frame_diff_results.json"
start=time.perf_counter()
cap=cv2.VideoCapture(VIDEO)
fps=cap.get(cv2.CAP_PROP_FPS)
step=6
times=[]; grays=[]; index=0
while True:
    ok,frame=cap.read()
    if not ok:break
    t=index/fps
    if 3<=t<=133 and index%step==0:
        crop=frame[10:260,40:350]
        g=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
        grays.append(cv2.GaussianBlur(g,(3,3),0))
        times.append(t)
    index+=1
cap.release()
times=np.asarray(times)
energy=np.zeros(len(times)); active=np.zeros(len(times))
for i in range(1,len(times)):
    delta=cv2.absdiff(grays[i],grays[i-1])
    binary=(delta>20).astype(np.float32)
    active[i]=binary.mean()
    patch=[float(p.mean()) for row in np.array_split(binary,4,axis=0)
           for p in np.array_split(row,4,axis=1)]
    energy[i]=np.mean(sorted(patch)[-4:])
onset=np.zeros(len(times))
for i in range(1,len(times)):
    onset[i]=max(0,energy[i]-np.median(energy[max(0,i-4):i]))
score=0.5*energy/(np.percentile(energy,90)+1e-9)+0.5*onset/(np.percentile(onset,90)+1e-9)
peaks=[i for i in range(1,len(times)-1) if score[i]>=score[i-1] and score[i]>=score[i+1]]
order=sorted(peaks,key=lambda i:(-score[i],times[i]))
chosen=[]
for i in order:
    if all(abs(times[i]-times[j])>=3 for j in chosen):chosen.append(i)
    if len(chosen)==20:break
runtime=time.perf_counter()-start
result={"method":"4.17fps 4x4 patch frame difference; top4 patch activity+onset; min3s peak gap",
        "video":VIDEO,"caption_text_used":False,"ground_truth_used_in_selection":False,
        "crop_xyxy":[40,10,350,260],"frame_stride":step,"sample_rate_fps":fps/step,
        "frames":len(times),"runtime_wall_s":runtime,
        "candidates_s":sorted(round(float(times[i]),2) for i in chosen),
        "ranked_selected_s": [round(float(times[i]),2) for i in chosen],
        "candidates_by_budget_s": {str(n): sorted(round(float(times[i]),2) for i in chosen[:n])
                                   for n in (12,16,20)},
        "top_peak_s": [round(float(times[i]),2) for i in order[:30]]}
OUT.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
~~~~

</details>

### outputs/reproduce_flow_boundary.py

SHA-256: `9a2ae186e7687e84e10605b405a7588e49803faaa388086e464b5fb011e1a4a3`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Motion-only boundary proposals on caption-excluded cooking pixels.

This is inspired by FlowGEBD's patchwise optical-flow idea, not a faithful
implementation of its Pixel Tracking / Flow Normalization ensemble.
No ground-truth timestamp enters candidate selection.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np

from reproduce_adaptive_sampling import GT, metrics

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT=Path(__file__).parent
STEP=6 # 25/6 = 4.167 fps
MIN_GAP_S=3


def frames():
    cap=cv2.VideoCapture(str(VIDEO))
    fps=cap.get(cv2.CAP_PROP_FPS)
    index=0
    times=[];gray=[]
    while True:
        ok,frame=cap.read()
        if not ok:break
        t=index/fps
        if 3<=t<=133 and index%STEP==0:
            # Excludes right-side instructional captions and bottom timer.
            crop=frame[10:260,40:350]
            gray.append(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY))
            times.append(t)
        index+=1
    cap.release()
    return np.asarray(times),gray


def motion_scores(times,gray):
    energy=np.zeros(len(gray))
    for i in range(1,len(gray)):
        flow=cv2.calcOpticalFlowFarneback(gray[i-1],gray[i],None,
                                         0.5,3,15,3,5,1.2,0)
        mag=cv2.magnitude(flow[:,:,0],flow[:,:,1])
        patch=[]
        # Patchwise high-percentile motion detects local hand or pan motion.
        for ys in np.array_split(np.arange(mag.shape[0]),4):
            for xs in np.array_split(np.arange(mag.shape[1]),4):
                patch.append(float(np.percentile(mag[np.ix_(ys,xs)],90)))
        energy[i]=float(np.mean(sorted(patch)[-4:]))
    onset=np.zeros_like(energy)
    for i in range(1,len(energy)):
        baseline=np.median(energy[max(0,i-4):i])
        onset[i]=max(0.,energy[i]-baseline)
    # Two label-free motion cues: burst magnitude and onset relative to the
    # preceding second. Percentile scaling prevents a large flip dominating.
    def scale(x):
        return np.clip(x/(np.percentile(x,90)+1e-9),0,3)
    score=0.5*scale(energy)+0.5*scale(onset)
    return energy,onset,score


def select(times,score,budget):
    # Pick local peaks before enforcing temporal diversity.
    peaks=[]
    for i in range(1,len(score)-1):
        if score[i]>=score[i-1] and score[i]>=score[i+1]:
            peaks.append(i)
    order=sorted(peaks,key=lambda i:(-score[i],times[i]))
    chosen=[]
    for i in order:
        if all(abs(times[i]-times[j])>=MIN_GAP_S for j in chosen):
            chosen.append(i)
        if len(chosen)==budget:break
    if len(chosen)<budget:raise RuntimeError('not enough peaks')
    return sorted(chosen,key=lambda i:times[i])


def main():
    start=time.perf_counter()
    times,gray=frames()
    energy,onset,score=motion_scores(times,gray)
    result={'video':str(VIDEO),'method':'patchwise dense optical-flow magnitude + motion onset; FlowGEBD-inspired proxy, not paper implementation',
            'input':f'frame stride {STEP} at 25 fps (~{25/STEP:.3f} fps), seconds 3..133, crop x=40:350 y=10:260',
            'analyzed_frames':len(times),'selection_used_ground_truth':False,
            'ground_truth_action_onsets_s':GT,'conditions':{},
            'signal':[{ 't_s':round(float(t),3),'energy':float(e),'onset':float(o),'score':float(s)}
                      for t,e,o,s in zip(times,energy,onset,score)]}
    for n in [12,20]:
        idx=select(times,score,n)
        pred=[round(float(times[i]),2) for i in idx]
        result['conditions'][str(n)]={'candidates_s':pred,**metrics(pred)}
    result['runtime_s']=round(time.perf_counter()-start,2)
    (OUT/'flow_boundary_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n,c in result['conditions'].items():
        print(n,c['matched'],c['missed_gt'],c['candidates_s'])
    print('runtime',result['runtime_s'])


if __name__=='__main__':main()
~~~~

</details>

### outputs/reproduce_flowgebd_matched_input_diff.py

SHA-256: `49904e3afb4cd3c1bc2041f558aa333aca9c40c3fb40c29745ceb87854910f3b`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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
~~~~

</details>

### outputs/reproduce_flowgebd_paper_near.py

SHA-256: `c773bdee4f0cadbb4496576a693ca2c0b7c2d910483af70984c7be38035192ae`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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
~~~~

</details>

### outputs/reproduce_flowgebd_pt_fn_pilot.py

SHA-256: `3fcb85fd3d4666357bf0f1518273c2ae6f9a151730d88bc455a804395e1006ad`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Label-blind, fixed-budget S1 pilot of FlowGEBD-inspired PT and FN.

This is an adaptation for long cooking videos, NOT a reproduction of the paper:
PT uses one full-ROI Lucas-Kanade call for all patch points, FN computes one
full-ROI Farneback field, and FN normalization uses a local 10-second window.
Labels enter only after all four videos' candidates have been written.
"""
from __future__ import annotations

import json
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "flowgebd_pt_fn_results.json"
SIZE = (320, 180)
ROI = (26, 14, 275, 169)
FPS = 4
GAP = 3.0
PT_THRESHOLD = 0.4
FN_THRESHOLD = 0.25
FN_WINDOW_S = 10
RNG_SEED = 20261015


def patches(width, height):
    """5x5 base patches and 4x4 centroid patches, fixed across videos."""
    rects = []
    xs = np.linspace(0, width, 6).round().astype(int)
    ys = np.linspace(0, height, 6).round().astype(int)
    for row in range(5):
        for col in range(5):
            rects.append((xs[col], ys[row], xs[col + 1], ys[row + 1]))
    mids_x = ((xs[:-1] + xs[1:]) / 2).round().astype(int)
    mids_y = ((ys[:-1] + ys[1:]) / 2).round().astype(int)
    for row in range(4):
        for col in range(4):
            rects.append((mids_x[col], mids_y[row], mids_x[col + 1], mids_y[row + 1]))
    return rects


def sample_points(rect, rng, n=20):
    x1, y1, x2, y2 = rect
    # Deterministic uniform random sampling, with a 2-pixel border for LK.
    if x2 - x1 <= 4 or y2 - y1 <= 4:
        return np.empty((0, 2), np.float32)
    xs = rng.uniform(x1 + 2, x2 - 2, n)
    ys = rng.uniform(y1 + 2, y2 - 2, n)
    return np.stack((xs, ys), axis=1).astype(np.float32)


def ranked_peaks(times, score, k, gap=GAP):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    inds.sort(key=lambda i: (-score[i], times[i]))
    picked = []
    for i in inds:
        if all(abs(times[i] - times[j]) >= gap for j in picked):
            picked.append(i)
        if len(picked) == k:
            break
    if len(picked) != k:
        raise RuntimeError(f"only {len(picked)} peaks for {k} candidates")
    return sorted(round(float(times[i]), 3) for i in picked)


def pt_update(prev, cur, states, rects, rng):
    lengths = [len(s) for s in states]
    if sum(lengths) == 0:
        return [sample_points(r, rng) for r in rects], np.ones(len(rects), np.float32)
    all_points = np.concatenate(states).reshape(-1, 1, 2)
    next_pts, status, _ = cv2.calcOpticalFlowPyrLK(
        prev, cur, all_points, None, winSize=(15, 15), maxLevel=2,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, 0.03))
    if next_pts is None:
        next_pts = all_points.copy()
        status = np.zeros((len(all_points), 1), np.uint8)
    flat = next_pts.reshape(-1, 2)
    status = status.reshape(-1).astype(bool)
    ratios = np.zeros(len(rects), np.float32)
    new_states = []
    start = 0
    for j, (length, rect) in enumerate(zip(lengths, rects)):
        end = start + length
        x1, y1, x2, y2 = rect
        p = flat[start:end]
        old = all_points[start:end, 0, :]
        disp = np.linalg.norm(p - old, axis=1)
        good = (status[start:end] & (p[:, 0] >= x1) & (p[:, 0] < x2)
                & (p[:, 1] >= y1) & (p[:, 1] < y2) & (disp > .03))
        # The reference set has 20 points until reseeding; surviving points
        # must remain a fraction of that original set, not of last frame's survivors.
        ratios[j] = good.sum() / 20
        if ratios[j] < PT_THRESHOLD:
            new_states.append(sample_points(rect, rng))
        else:
            new_states.append(p[good].astype(np.float32))
        start = end
    return new_states, ratios


def flow_patch_max(prev, cur, rects):
    flow = cv2.calcOpticalFlowFarneback(prev, cur, None, .5, 3, 15, 3, 5, 1.2, 0)
    mag = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    return np.array([np.max(mag[y1:y2, x1:x2]) for x1, y1, x2, y2 in rects], np.float32)


def stream_signals(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    assert proc.stdout is not None and proc.stderr is not None
    frame_bytes = SIZE[0] * SIZE[1] * 3
    x1, y1, x2, y2 = ROI
    rects = patches(x2 - x1, y2 - y1)
    rng = np.random.default_rng(RNG_SEED)
    states = None
    prev = None
    ratios, maxflow = [], []
    count = 0
    t0 = time.perf_counter()
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError("partial ffmpeg frame")
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        gray = cv2.GaussianBlur(cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY), (3, 3), 0)
        if prev is None:
            states = [sample_points(r, rng) for r in rects]
            ratios.append(np.ones(len(rects), np.float32))
            maxflow.append(np.zeros(len(rects), np.float32))
        else:
            states, rr = pt_update(prev, gray, states, rects, rng)
            ratios.append(rr)
            maxflow.append(flow_patch_max(prev, gray, rects))
        prev = gray
        count += 1
        if count % 1000 == 0:
            print(video.name, "frames", count, flush=True)
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(err)
    runtime = time.perf_counter() - t0
    return np.arange(count) / FPS, np.stack(ratios), np.stack(maxflow), runtime


def score_signals(ratios, maxflow):
    # PT: drops of retained-track ratio, with multi-patch support.
    drop = 1 - ratios
    pt_votes = (ratios < PT_THRESHOLD).sum(axis=1) / ratios.shape[1]
    pt_top = np.sort(drop, axis=1)[:, -3:].mean(axis=1)
    pt_score = .5 * pt_votes + .5 * pt_top

    # FN: paper's per-patch L2 normalization, adapted from whole 10-s clips
    # to a rolling 10-s window for these 3-8 minute videos.
    win = FN_WINDOW_S * FPS
    sq = np.square(maxflow.astype(np.float64))
    cs = np.vstack((np.zeros((1, sq.shape[1])), np.cumsum(sq, axis=0)))
    normed = np.zeros_like(maxflow, np.float64)
    for i in range(len(maxflow)):
        left, right = max(0, i - win // 2), min(len(maxflow), i + win // 2 + 1)
        normed[i] = maxflow[i] / (np.sqrt(cs[right] - cs[left]) + 1e-9)
    fn_votes = (normed > FN_THRESHOLD).sum(axis=1) / normed.shape[1]
    fn_top = np.sort(normed, axis=1)[:, -3:].mean(axis=1)
    fn_score = .5 * fn_votes + .5 * fn_top
    return pt_score, fn_score, {"pt_trigger_frames": int((pt_votes > 0).sum()),
                                "fn_trigger_frames": int((fn_votes > 0).sum())}


def match(gt, pred, tol):
    gt, pred = tuple(sorted(gt)), tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0., ()
        choices = [dp(i + 1, j), dp(i, j + 1)]
        error = abs(gt[i] - pred[j])
        if error <= tol:
            n, err, pairs = dp(i + 1, j + 1)
            choices.append((n + 1, err + error, ((i, j, error),) + pairs))
        return max(choices, key=lambda x: (x[0], -x[1]))
    n, err, pairs = dp(0, 0)
    return {"found": n, "total": len(gt), "recall": n / len(gt),
            "mean_error_s": err / n if n else None,
            "missed_s": [gt[i] for i in range(len(gt)) if i not in {p[0] for p in pairs}],
            "matches": [{"label_s": gt[i], "candidate_s": pred[j], "error_s": e}
                        for i, j, e in pairs]}


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"video_count": 4, "fps": FPS, "roi_xyxy_after_320x180_resize": ROI,
              "patches": "5x5 base plus 4x4 centroidal", "pt_points_per_patch": 20,
              "pt_threshold": PT_THRESHOLD, "fn_threshold": FN_THRESHOLD,
              "fn_window_s": FN_WINDOW_S, "min_gap_s": GAP,
              "budget_candidates_per_min": 4, "label_used_to_select_candidates": False,
              "paper_reproduction": False,
              "adaptations": ["shared full-ROI LK and Farneback fields instead of per-patch calculation",
                              "rolling 10-second rather than full-video FN normalization",
                              "continuous patch scores ranked to the same fixed candidate budget"]},
              "videos": []}
    for block in source["videos"]:
        video = ROOT / Path(block["video"]).stem / block["video"]
        times, ratios, maxflow, runtime = stream_signals(video)
        pt, fn, triggers = score_signals(ratios, maxflow)
        count = block["by_budget"]["4"]["candidate_count"]
        predictions = {"pt": ranked_peaks(times, pt, count),
                       "fn": ranked_peaks(times, fn, count)}
        result["videos"].append({"video": block["video"], "frames": len(times),
                                 "duration_s": block["duration_s"], "runtime_pt_fn_joint_s": runtime,
                                 "candidate_count": count, "trigger_counts": triggers,
                                 "methods": {key: {"candidates_s": val} for key, val in predictions.items()}})
        DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("done", block["video"], "runtime", round(runtime, 1), flush=True)
    # Every prediction list is fixed before labels are read.
    for pred_block, original in zip(result["videos"], source["videos"]):
        gt = original["label_boundary_s"]
        pred_block["label_boundary_s"] = gt
        for item in pred_block["methods"].values():
            item["metrics"] = {str(tol): match(gt, item["candidates_s"], tol)
                               for tol in (.5, 1, 3)}
    result["totals"] = {"labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
                         "candidates": sum(v["candidate_count"] for v in result["videos"]),
                         "frames": sum(v["frames"] for v in result["videos"]),
                         "runtime_pt_fn_joint_s": sum(v["runtime_pt_fn_joint_s"] for v in result["videos"])}
    for name in ("pt", "fn"):
        result["totals"][name] = {}
        for tol in (.5, 1, 3):
            key = str(tol)
            matched = [p for v in result["videos"] for p in v["methods"][name]["metrics"][key]["matches"]]
            result["totals"][name][key] = {"found": len(matched),
                                          "recall": len(matched) / result["totals"]["labels"],
                                          "matched_mae_s": float(np.mean([p["error_s"] for p in matched])) if matched else None}
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("totals", json.dumps(result["totals"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_fusion_boundary.py

SHA-256: `5df1f77e13ec4be089b5e78fe6d7e0c3a02e70867e0ace1140601fe3dbd10af7`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Fixed-rule fusion of KTS, optical-flow, and object-crop appearance cues.

The fusion rule does not use ground truth. CLIP state cue is an appearance
proxy, not a trained object-state-change model. No external VLM is called.
"""
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from reproduce_adaptive_sampling import GT, metrics
from reproduce_kts import kts

ROOT=Path(__file__).parent
VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
TIMES=np.arange(3,134)


def crop_features():
    cap=cv2.VideoCapture(str(VIDEO))
    images=[]
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,int(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame {t} missing')
        # The object-centric pan interior is in the left caption-free area.
        rgb=cv2.cvtColor(frame[35:245,85:330],cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
    cap.release()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inputs=processor(images=images[i:i+16],return_tensors='pt')
            vec=model.get_image_features(**inputs)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    return np.concatenate(features).astype(np.float64)


def state_scores(features):
    score=np.zeros(len(features))
    # Compare 3-second pre/post views, leaving out the boundary frame.
    for i in range(3,len(features)-3):
        pre=features[i-3:i].mean(axis=0)
        post=features[i+1:i+4].mean(axis=0)
        score[i]=max(0.,1.-float(pre@post/(np.linalg.norm(pre)*np.linalg.norm(post))))
    return score


def top_peaks(times,score,n=20,gap=3):
    local=[i for i in range(1,len(score)-1) if score[i]>=score[i-1] and score[i]>=score[i+1]]
    chosen=[]
    for i in sorted(local,key=lambda i:-score[i]):
        t=float(times[i])
        if all(abs(t-c[0])>=gap for c in chosen):chosen.append((t,float(score[i])))
        if len(chosen)==n:break
    return chosen


def kts_ranked(features):
    times=[int(TIMES[i]) for i in kts(features,20)]
    ranked=[]
    for t in times:
        i=t-int(TIMES[0]);a=max(0,i-2);b=min(len(features)-1,i+2)
        score=max(0.,1.-float(features[a]@features[b]))
        ranked.append((float(t),score))
    return sorted(ranked,key=lambda x:-x[1])


def fused_ranked(streams):
    # Reciprocal ranks make heterogeneous signals comparable without
    # choosing weights using the video's labels. Nearby proposals vote for
    # one temporal cluster; consensus receives a small fixed bonus.
    pool=[]
    for source,ranked in streams.items():
        for rank,(t,raw) in enumerate(ranked,1):
            pool.append({'t':float(t),'source':source,'rank':rank,
                         'weight':1./(rank+2),'raw':float(raw)})
    pool.sort(key=lambda x:x['t'])
    clusters=[]
    for item in pool:
        if clusters and item['t']-clusters[-1][-1]['t']<=2:
            clusters[-1].append(item)
        else:clusters.append([item])
    scored=[]
    for items in clusters:
        by_source={}
        for item in items:
            s=item['source']
            if s not in by_source or item['weight']>by_source[s]['weight']:
                by_source[s]=item
        votes=list(by_source.values())
        value=max(v['weight'] for v in votes)+0.4*sum(v['weight'] for v in votes)
        t=sum(v['t']*v['weight'] for v in votes)/sum(v['weight'] for v in votes)
        scored.append({'t_s':round(t,2),'fusion_score':value,
                       'sources':sorted(by_source),'items':votes})
    return sorted(scored,key=lambda x:-x['fusion_score'])


def choose(ranked,n,gap=3):
    selected=[]
    for item in ranked:
        if all(abs(item['t_s']-v['t_s'])>=gap for v in selected):
            selected.append(item)
        if len(selected)==n:break
    return sorted(selected,key=lambda x:x['t_s'])


def conservative_expand(base,streams,n,gap=3):
    # Keep the established 12 KTS boundaries and spend any extra budget on
    # novel motion / object-appearance proposals. This preserves the baseline.
    selected=[{'t_s':float(t),'sources':['kts']} for t in base]
    extras=[]
    for source in ['motion','object_appearance']:
        for rank,(t,raw) in enumerate(streams[source],1):
            extras.append((1./(rank+2),float(t),source))
    for _,t,source in sorted(extras,key=lambda x:-x[0]):
        if all(abs(t-v['t_s'])>=gap for v in selected):
            selected.append({'t_s':t,'sources':[source]})
        if len(selected)==n:break
    return sorted(selected,key=lambda x:x['t_s'])


def main():
    all_features=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
    cache=ROOT/'object_crop_clip_1fps.npy'
    if cache.exists():
        state_features=np.load(cache).astype(np.float64)
    else:
        state_features=crop_features()
        np.save(cache,state_features)
    state=state_scores(state_features)
    flow=json.loads((ROOT/'flow_boundary_results.json').read_text(encoding='utf-8'))
    flow_signal=flow['signal']
    flow_t=np.array([x['t_s'] for x in flow_signal])
    flow_s=np.array([x['score'] for x in flow_signal])
    streams={'kts':kts_ranked(all_features),
             'motion':top_peaks(flow_t,flow_s),
             'object_appearance':top_peaks(TIMES,state)}
    ranked=fused_ranked(streams)
    result={'video':str(VIDEO),'ground_truth_action_onsets_s':GT,
            'selection_used_ground_truth':False,
            'method':'fixed reciprocal-rank fusion of KTS, motion peaks, and pan-interior pre/post CLIP appearance; no trained OSC detector or VLM verification',
            'streams':{k:[{'t_s':t,'raw_score':s} for t,s in v] for k,v in streams.items()},
            'ranked_clusters':ranked,'conditions':{}}
    for n in [12,16,20]:
        selected=choose(ranked,n)
        pred=[v['t_s'] for v in selected]
        result['conditions'][str(n)]={'candidates_s':pred,
            'selected_clusters':selected,**metrics(pred)}
    kts12=[int(TIMES[i]) for i in kts(all_features,12)]
    result['conservative_expansion']={}
    for n in [16,20]:
        selected=conservative_expand(kts12,streams,n)
        pred=[v['t_s'] for v in selected]
        result['conservative_expansion'][str(n)]={'candidates_s':pred,
            'selected':selected,**metrics(pred)}
    for n in [12,16,20]:
        pred=[int(TIMES[i]) for i in kts(all_features,n)]
        result[f'kts_{n}']={'candidates_s':pred,**metrics(pred)}
    result['state_only']={}
    for n in [12,20]:
        pred=sorted(t for t,_ in streams['object_appearance'][:n])
        result['state_only'][str(n)]={'candidates_s':pred,**metrics(pred)}
    (ROOT/'fusion_boundary_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n,c in result['conditions'].items():print('fusion',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n in [12,16,20]:
        c=result[f'kts_{n}'];print('kts',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n,c in result['conservative_expansion'].items():
        print('conservative',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n,c in result['state_only'].items():
        print('state only',n,c['matched'],c['missed_gt'],c['candidates_s'])


if __name__=='__main__':main()
~~~~

</details>

### outputs/reproduce_hoi_proxy.py

SHA-256: `fb9055cbb75a867488454e40a30be8de956ae54930486d30016e4f40826398ae`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Training-free interaction proxy on caption-free cooking pixels.

This is an HOI-inspired pilot, NOT the pretrained HOI detector or sparse-label
training method of Sayed et al. All candidate selection is label-free. The
border-connected skin mask is filtered by temporal-median background change.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT=Path(__file__).parent
TIMES=np.arange(3,134)
GT=[14,24,39,46,52,57,70,78,83,88,104]
ROI=(slice(15,300),slice(45,335))

def load_frames():
    cap=cv2.VideoCapture(str(VIDEO))
    images=[]
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,float(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame {t} unavailable')
        # Original right-side captions and bottom-right timer lie outside this crop.
        images.append(frame[:352,:340].copy())
    cap.release()
    return images

def border_connected_skin(frame,background):
    ycc=cv2.cvtColor(frame,cv2.COLOR_BGR2YCrCb)
    cr=ycc[:,:,1];cb=ycc[:,:,2]
    color=(cr>=135)&(cr<=180)&(cb>=85)&(cb<=135)
    # The wooden countertop has skin-like color but is static. Reject pixels
    # close to their temporal median before looking for entering hands.
    changed=np.max(cv2.absdiff(frame,background),axis=2)>25
    raw=(color&changed).astype(np.uint8)
    raw=cv2.morphologyEx(raw,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    count,labels,stats,_=cv2.connectedComponentsWithStats(raw,8)
    h,w=raw.shape
    kept=np.zeros_like(raw)
    for i in range(1,count):
        x,y,bw,bh,area=stats[i]
        if area>=90 and (x<=2 or y<=2 or x+bw>=w-2 or y+bh>=h-2):
            kept[labels==i]=1
    return kept

def interaction_signal(images):
    background=np.median(np.stack(images),axis=0).astype(np.uint8)
    prev=None
    data=[]
    masks=[]
    for image in images:
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        mask=border_connected_skin(image,background)
        masks.append(mask)
        area=float(mask[ROI].mean())
        contact=float(area>0.003)
        if prev is None:
            hand_motion=pan_motion=0.0
        else:
            flow=cv2.calcOpticalFlowFarneback(prev,gray,None,0.5,3,15,3,5,1.2,0)
            mag=np.linalg.norm(flow,axis=2)
            sub=mag[ROI]
            hand=mask[ROI].astype(bool)
            hand_motion=float(np.mean(sub[hand])) if hand.any() else 0.0
            pan_motion=float(np.mean(np.clip(sub,0,20)))
        data.append([area,contact,hand_motion,pan_motion])
        prev=gray
    return np.asarray(data),masks

def score_signal(data):
    # Fixed robust normalization and smoothing; no GT used.
    area,contact,hand_motion,pan_motion=data.T
    def robust(x):
        return np.clip(x/(np.percentile(x,90)+1e-6),0,3)
    area_delta=np.abs(np.diff(area,prepend=area[0]))
    contact_delta=np.abs(np.diff(contact,prepend=contact[0]))
    hm=robust(hand_motion)
    pm=robust(pan_motion)
    score=1.3*robust(area_delta)+1.1*contact_delta+0.7*hm+1.0*pm
    score[:2]=0
    return score

def select(score,budget,min_gap=3):
    chosen=[]
    for i in np.argsort(score)[::-1]:
        t=int(TIMES[i])
        if all(abs(t-c)>=min_gap for c in chosen):chosen.append(t)
        if len(chosen)==budget:break
    return sorted(chosen)

def kts(features,budget,min_len=3):
    gram=features@features.T
    n=len(features)
    p=np.zeros((n+1,n+1),dtype=np.float64)
    p[1:,1:]=gram.cumsum(0).cumsum(1)
    def val(i,j):return (p[j,j]-p[i,j]-p[j,i]+p[i,i])/(j-i)
    m=budget+1
    dp=np.full((m+1,n+1),-np.inf);prev=np.full((m+1,n+1),-1,dtype=int)
    dp[0,0]=0
    for seg in range(1,m+1):
        for j in range(seg*min_len,n+1):
            values=[dp[seg-1,i]+val(i,j) for i in range((seg-1)*min_len,j-min_len+1)]
            a=int(np.argmax(values));i=(seg-1)*min_len+a
            dp[seg,j]=values[a];prev[seg,j]=i
    starts=[];j=n
    for seg in range(m,0,-1):
        i=int(prev[seg,j]);starts.append(i);j=i
    return sorted(int(TIMES[i]) for i in starts if i>0)

def evaluate(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    gs,ps,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in gs and p not in ps:
            gs.add(g);ps.add(p);matches.append({'gt_s':g,'candidate_s':p,'error_s':error})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'missed_gt_s':sorted(set(GT)-gs),'matches':sorted(matches,key=lambda x:x['gt_s'])}

def main():
    start=time.perf_counter()
    images=load_frames()
    data,masks=interaction_signal(images)
    signal=score_signal(data)
    proxy={str(n):select(signal,n) for n in [12,20]}
    # Same caption-free image pixels and 1-fps schedule for the KTS comparison.
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inp=processor(images=[Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB)) for f in images[i:i+16]],return_tensors='pt')
            vec=model.get_image_features(**inp)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    features=np.concatenate(features).astype(np.float64)
    np.save(OUT/'hoi_proxy_features.npy',features)
    result={'video':str(VIDEO),'duration_s':137.28,'input':'1 fps, seconds 3..133, crop x=0:340 y=0:352',
            'method':'temporal-median foreground-filtered border-connected skin + optical flow interaction proxy; not a trained HOI detector',
            'candidate_selection_used_ground_truth':False,
            'ground_truth_action_onsets_s':GT,'runtime_s':round(time.perf_counter()-start,2),'conditions':{},
            'signal_per_second':{str(int(t)):{'hand_area':float(v[0]),'contact_proxy':int(v[1]),
                                       'hand_motion':float(v[2]),'pan_motion':float(v[3]),'score':float(s)}
                                 for t,v,s in zip(TIMES,data,signal)}}
    for n in [12,20]:
        h=proxy[str(n)];k=kts(features,n)
        result['conditions'][str(n)]={'interaction_proxy':{'candidates_s':h,**evaluate(h)},
                                      'kts_same_input':{'candidates_s':k,**evaluate(k)}}
    (OUT/'hoi_proxy_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n in [12,20]:
        c=result['conditions'][str(n)]
        print(n,'HOI proxy',c['interaction_proxy']['matched'],c['interaction_proxy']['candidates_s'],
              'KTS',c['kts_same_input']['matched'],c['kts_same_input']['candidates_s'])
    print('runtime',result['runtime_s'])

if __name__=='__main__':main()
~~~~

</details>

### outputs/reproduce_kts.py

SHA-256: `6b131d7dde723d763821c2fc970bf09c118b8c788442f48492cc51516f1ab138`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-excluded CLIP/KTS boundary proposal experiment for one local cooking video."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO = Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT = Path(__file__).parent
MODEL = 'openai/clip-vit-base-patch32'
# Prespecified visible action onsets from the user's ranges. Passive cooking starts excluded.
GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]

def frames():
    cap = cv2.VideoCapture(str(VIDEO))
    images, seconds = [], []
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
    # Exclude the title card at the end; the cooking view continues through 133 s.
    for t in range(3, min(int(duration), 134)):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        # Pan and food only: removes right-side subtitles and bottom timer.
        rgb = cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
        seconds.append(t)
    cap.release()
    return images, seconds

def kts(features, n_boundaries, min_length=3):
    # Linear kernel on unit-normalized CLIP visual embeddings.
    gram = features @ features.T
    n = len(features)
    prefix = np.zeros((n+1,n+1), dtype=np.float64)
    prefix[1:,1:] = gram.cumsum(axis=0).cumsum(axis=1)
    def score(i,j):
        return (prefix[j,j]-prefix[i,j]-prefix[j,i]+prefix[i,i])/(j-i)
    m = n_boundaries + 1
    dp = np.full((m+1,n+1), -np.inf)
    back = np.full((m+1,n+1), -1, dtype=int)
    dp[0,0] = 0
    for s in range(1,m+1):
        for j in range(s*min_length,n+1):
            best = -np.inf
            arg = -1
            for i in range((s-1)*min_length,j-min_length+1):
                value = dp[s-1,i]+score(i,j)
                if value > best:
                    best,arg = value,i
            dp[s,j],back[s,j] = best,arg
    starts=[]
    j=n
    for s in range(m,0,-1):
        i=back[s,j]
        starts.append(i)
        j=i
    return sorted(starts[:-1])[1:] if starts[-1] != 0 else sorted(x for x in starts if x>0)

def metrics(pred, tol=3):
    # Maximum-cardinality greedy matching for equal tolerance windows.
    edges = sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p);matches.append({'gt':g,'candidate':p,'error_s':error})
    return {'recall':len(matches)/len(GT),'matched':len(matches),'total_gt':len(GT),
            'median_error_s':float(np.median([x['error_s'] for x in matches])) if matches else None,
            'matches':sorted(matches,key=lambda x:x['gt']),'missed_gt':sorted(set(GT)-used_g)}

def main():
    start=time.perf_counter()
    images,seconds=frames()
    processor=CLIPProcessor.from_pretrained(MODEL, local_files_only=True)
    model=CLIPModel.from_pretrained(MODEL, local_files_only=True).eval()
    batch_size=16
    feats=[]
    with torch.inference_mode():
        for i in range(0,len(images),batch_size):
            inputs=processor(images=images[i:i+batch_size], return_tensors='pt')
            f=model.get_image_features(**inputs)
            if hasattr(f,'pooler_output'):
                f=f.pooler_output
            f=torch.nn.functional.normalize(f,dim=-1)
            feats.append(f.cpu().numpy())
    arr=np.concatenate(feats).astype(np.float64)
    np.save(OUT/'clip_masked_1fps.npy',arr)
    results={'video':str(VIDEO),'duration_s':137.28,'sampling':f'1 fps {seconds[0]}..{seconds[-1]} s, crop x=40:350 y=10:260',
             'model':MODEL,'ground_truth_action_onsets_s':GT,'runtime_s':None,'conditions':{}}
    for budget in (12,20):
        idx=kts(arr,budget)
        pred=[seconds[i] for i in idx]
        results['conditions'][f'kts_{budget}']={'candidates_s':pred,**metrics(pred)}
        uniform=np.linspace(seconds[0],seconds[-1],budget+2)[1:-1]
        upred=[int(round(x)) for x in uniform]
        results['conditions'][f'uniform_{budget}']={'candidates_s':upred,**metrics(upred)}
    results['runtime_s']=round(time.perf_counter()-start,2)
    (OUT/'kts_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
~~~~

</details>

### outputs/reproduce_kts_fps_ablation.py

SHA-256: `cbee0d19e8e8fd4ab635d8b6ec33fb736d9778bbe620d48faa3e8d7e452f4bc3`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""KTS sampling-rate ablation with the same crop, candidate budgets, and GT.

Four FPS is extracted once; nested 0.5/1/2 FPS grids are subsets. The
minimum segment duration is 3 seconds where the grid permits; at 0.5 FPS it
rounds up to two samples, or 4 seconds.
"""
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel,CLIPProcessor

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
ROOT=Path(__file__).parent
GT=(14,24,39,46,52,57,70,78,83,88,104)
TIMES=np.arange(3,133.0001,.25)


def extract_features():
    images=[]
    cap=cv2.VideoCapture(str(VIDEO))
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,float(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame unavailable at {t:.2f}s')
        rgb=cv2.cvtColor(frame[10:260,40:350],cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
    cap.release()
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inputs=processor(images=images[i:i+16],return_tensors='pt')
            vec=model.get_image_features(**inputs)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    return np.concatenate(features).astype(np.float64)


def kts(features,n_boundaries,min_length):
    gram=features@features.T
    n=len(features)
    prefix=np.zeros((n+1,n+1),dtype=np.float64)
    prefix[1:,1:]=gram.cumsum(0).cumsum(1)
    m=n_boundaries+1
    dp=np.full((m+1,n+1),-np.inf)
    prev=np.full((m+1,n+1),-1,dtype=np.int32)
    dp[0,0]=0
    for seg in range(1,m+1):
        for j in range(seg*min_length,n+1):
            i=np.arange((seg-1)*min_length,j-min_length+1)
            within=(prefix[j,j]-prefix[i,j]-prefix[j,i]+prefix[i,i])/(j-i)
            values=dp[seg-1,i]+within
            index=int(np.argmax(values))
            dp[seg,j]=values[index]
            prev[seg,j]=i[index]
    ends=[];j=n
    for seg in range(m,0,-1):
        i=int(prev[seg,j]);ends.append(i);j=i
    assert j==0
    return sorted(i for i in ends if i>0)


def match(pred,tol):
    from functools import lru_cache
    gt=GT;pred=tuple(sorted(pred))
    @lru_cache(None)
    def rec(i,j):
        if i==len(gt) or j==len(pred):return 0,0,()
        choices=[rec(i+1,j),rec(i,j+1)]
        error=abs(gt[i]-pred[j])
        if error<=tol:
            n,e,pairs=rec(i+1,j+1)
            choices.append((n+1,e+error,((gt[i],pred[j],error),)+pairs))
        return max(choices,key=lambda v:(v[0],-v[1]))
    n,error,pairs=rec(0,0)
    return {'matched':n,'total':len(gt),'recall':n/len(gt),
            'missed_gt_s':sorted(set(gt)-{p[0] for p in pairs}),
            'matches':[{'gt_s':g,'candidate_s':round(float(p),2),'error_s':round(float(e),2)} for g,p,e in pairs]}


def main():
    started=time.perf_counter()
    cache=ROOT/'clip_4fps_masked.npy'
    if cache.exists():
        features=np.load(cache)
        extraction_s=None
    else:
        features=extract_features()
        np.save(cache,features)
        extraction_s=round(time.perf_counter()-started,2)
    assert len(features)==len(TIMES)
    result={'video':str(VIDEO),'crop':'x=40:350 y=10:260; subtitles and timer excluded',
            'ground_truth_s':GT,'ground_truth_used_in_selection':False,
            'grid':'3..133s inclusive at 4fps; lower rates are nested subsets',
            'candidate_budgets':[12,16,20],'min_segment_target_duration_s':3,
            'feature_extraction_4fps_s':extraction_s,'conditions':{}}
    for fps,stride in [(0.5,8),(1,4),(2,2),(4,1)]:
        subset=features[::stride]
        times=TIMES[::stride]
        minlen=max(1,math.ceil(3*fps))
        block={'frames':len(subset),'actual_min_segment_duration_s':minlen/fps,'conditions':{}}
        for budget in [12,16,20]:
            indices=kts(subset,budget,minlen)
            pred=[round(float(times[i]),2) for i in indices]
            block['conditions'][str(budget)]={'candidates_s':pred,
                'recall_pm1':match(pred,1),'recall_pm3':match(pred,3)}
        result['conditions'][str(fps)]=block
    result['total_runtime_s']=round(time.perf_counter()-started,2)
    (ROOT/'fps_ablation_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('extract4fps',extraction_s,'total',result['total_runtime_s'])
    for fps,block in result['conditions'].items():
        print('fps',fps,'frames',block['frames'])
        for budget,c in block['conditions'].items():
            print(' ',budget,'pm1',c['recall_pm1']['matched'],'pm3',c['recall_pm3']['matched'],
                  'miss',c['recall_pm3']['missed_gt_s'])


if __name__=='__main__':main()
~~~~

</details>

### outputs/reproduce_labeled_s1_benchmark.py

SHA-256: `dacd95ffc332d0028fb4d9914fb44daa22a528af3c1b9f09c6af5866ed1ea364`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""S1 change-point benchmark on locally labeled cooking videos.

The label CSV is opened only after all candidate lists have been generated.
Labels are provisional; this is an exploratory, not held-out, benchmark.
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
OUT = Path(__file__).resolve().parent / "labeled_s1_benchmark.json"
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SIZE = (320, 180)
ROI = (26, 14, 275, 169)  # common central cooking area, fixed for all videos
RATES_PER_MIN = (2, 4, 8)


def ranked_peaks(times, score, gap=3.0):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    ordered = sorted(inds, key=lambda i: (-score[i], times[i]))
    selected = []
    for i in ordered:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def peak_score(energy, frames_per_second):
    onset = np.zeros_like(energy)
    span = max(1, round(frames_per_second))
    for i in range(1, len(energy)):
        onset[i] = max(0., energy[i] - np.median(energy[max(0, i - span):i]))
    return (0.5 * energy / (np.percentile(energy, 90) + 1e-9)
            + 0.5 * onset / (np.percentile(onset, 90) + 1e-9))


def diff_energy(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def flow_energy(a, b):
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    magnitude = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    patches = [float(np.percentile(p, 90)) for row in np.array_split(magnitude, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def decode_and_compute(video):
    args = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
            "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    frame_bytes = SIZE[0] * SIZE[1] * 3
    times4, gray1, images1 = [], [], []
    fast4, flow4 = [], []
    prev4 = prev_flow = None
    t0 = time.perf_counter()
    i = 0
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError(f"partial frame from ffmpeg: {len(buf)} bytes")
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        x1, y1, x2, y2 = ROI
        crop = frame[y1:y2, x1:x2]
        gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3), 0)
        small = cv2.resize(gray, (128, 80))
        fast4.append(diff_energy(gray, prev4) if prev4 is not None else 0.)
        flow4.append(flow_energy(small, prev_flow) if prev_flow is not None else 0.)
        times4.append(i / 4.)
        if i % 4 == 0:
            gray1.append(gray)
            images1.append(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
        prev4, prev_flow = gray, small
        i += 1
    stderr = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(stderr)
    decode_s = time.perf_counter() - t0
    fast1 = np.zeros(len(gray1))
    for j in range(1, len(gray1)):
        fast1[j] = diff_energy(gray1[j], gray1[j-1])
    return np.asarray(times4), np.asarray(fast4), np.asarray(flow4), fast1, images1, decode_s


def clip_features(images, processor, model):
    t0 = time.perf_counter()
    chunks = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for i in range(0, len(images), 16):
            batch = processor(images=images[i:i+16], return_tensors="pt")
            batch = {k: v.to("cuda") for k, v in batch.items()}
            feature = model.get_image_features(**batch)
            if hasattr(feature, "pooler_output"):
                feature = feature.pooler_output
            feature = torch.nn.functional.normalize(feature.float(), dim=-1)
            chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    return np.concatenate(chunks).astype(np.float64), time.perf_counter() - t0


def kts_boundaries(features, k, min_len=3):
    n = len(features)
    gram = features @ features.T
    prefix = np.zeros((n + 1, n + 1), np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    # Segment cohesion for every i<j.
    cohesion = np.zeros((n + 1, n + 1), np.float64)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        cohesion[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int32)
    dp[0, 0] = 0.
    for segment in range(1, k + 2):
        for j in range(segment * min_len, n + 1):
            ii = np.arange((segment - 1) * min_len, j - min_len + 1)
            values = dp[segment - 1, ii] + cohesion[ii, j]
            best = int(np.argmax(values))
            dp[segment, j] = values[best]
            back[segment, j] = ii[best]
    j, result = n, []
    for segment in range(k + 1, 0, -1):
        j = int(back[segment, j])
        if j > 0:
            result.append(float(j))
    if len(result) != k:
        raise RuntimeError(f"KTS expected {k}, got {len(result)}")
    return sorted(result)


def match(boundaries, candidates, tolerance):
    gt = tuple(sorted(boundaries))
    pred = tuple(sorted(candidates))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i + 1, j), solve(i, j + 1)]
        err = abs(gt[i] - pred[j])
        if err <= tolerance:
            count, total, pairs = solve(i + 1, j + 1)
            options.append((count + 1, total + err, ((gt[i], pred[j], err),) + pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    count, err, pairs = solve(0, 0)
    return {"found": count, "total": len(gt), "recall": count / len(gt),
            "mean_error_s": err / count if count else None,
            "missed_s": [g for g in gt if g not in {p[0] for p in pairs}],
            "matches": [{"label_boundary_s": a, "candidate_s": b, "error_s": e}
                        for a, b, e in pairs]}


def main():
    label_files = sorted(ROOT.rglob("labels*.csv"))
    assert len(label_files) == 4, [str(x) for x in label_files]
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True)
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True).eval().to("cuda")
    result = {"design": {"fps_diff_flow": 4, "fps_clip_kts": 1,
              "roi_xyxy_after_320x180_resize": ROI,
              "rates_candidates_per_min": RATES_PER_MIN,
              "min_candidate_gap_s": 3, "kts_min_segment_s": 3,
              "tolerances_s": (1, 3, 5), "labels_used_for_candidate_selection": False},
              "videos": []}
    for label_file in label_files:
        video, = label_file.parent.glob("*.mp4")
        print("Processing", video.name, flush=True)
        times4, fast4, flow4, fast1, images1, decode_s = decode_and_compute(video)
        features, clip_s = clip_features(images1, processor, model)
        duration = len(times4) / 4
        times1 = np.arange(len(fast1), dtype=float)
        ranks = {
            "frame_difference_4fps": (times4, ranked_peaks(times4, peak_score(fast4, 4))),
            "frame_difference_1fps": (times1, ranked_peaks(times1, peak_score(fast1, 1))),
            "optical_flow_4fps": (times4, ranked_peaks(times4, peak_score(flow4, 4))),
        }
        # The labels are deliberately read after all signal/ranking computation.
        rows = list(csv.DictReader(label_file.open(encoding="utf-8-sig", newline="")))
        boundaries = [float(row["start_s"]) for row in rows[1:]]
        block = {"video": video.name, "label_file": label_file.name,
                 "duration_s": duration, "label_boundary_s": boundaries,
                 "label_count": len(rows), "frames_4fps": len(times4),
                 "runtime_decode_and_motion_s": decode_s,
                 "runtime_clip_features_s_excluding_load": clip_s,
                 "by_budget": {}}
        for rate in RATES_PER_MIN:
            k = round(rate * duration / 60)
            condition = {}
            for name, (times, rank) in ranks.items():
                if len(rank) < k:
                    raise RuntimeError(f"{video.name} {name}: {len(rank)} peaks < {k}")
                condition[name] = sorted(round(float(times[i]), 3) for i in rank[:k])
            t0 = time.perf_counter()
            condition["clip_kts_1fps"] = kts_boundaries(features, k)
            kts_s = time.perf_counter() - t0
            condition["uniform"] = [round(float(x), 3) for x in np.linspace(0, duration, k + 2)[1:-1]]
            block["by_budget"][str(rate)] = {"candidate_count": k, "kts_compute_s": kts_s,
                "methods": {name: {"candidates_s": candidates,
                                  "metrics": {str(tol): match(boundaries, candidates, tol)
                                              for tol in (1, 3, 5)}}
                            for name, candidates in condition.items()}}
        result["videos"].append(block)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Done", video.name, "labels", len(boundaries), "seconds", round(duration, 1), flush=True)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_local_similarity_boundary.py

SHA-256: `3d211aa5ebacc8850e51f2fd8df41bea3207df71f25f8941e2bcd02f5fa709e3`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Training-free local self-similarity boundary proxy inspired by UBoCo/DDM.

This is not a reproduction of UBoCo's trained encoder or DDM-Net.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from reproduce_labeled_s1_benchmark import ROOT, FFMPEG, ROI, match, ranked_peaks

OUT = Path(__file__).resolve().parent / "local_similarity_boundary_results.json"
BASE = json.loads((Path(__file__).resolve().parent / "labeled_s1_benchmark.json").read_text(encoding="utf-8"))


def frames_1fps(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=1,scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    frames = []
    t0 = time.perf_counter()
    size = 320 * 180 * 3
    while True:
        raw = process.stdout.read(size)
        if not raw:
            break
        if len(raw) != size:
            process.kill()
            raise RuntimeError("partial ffmpeg frame")
        frame = np.frombuffer(raw, np.uint8).reshape(180, 320, 3)
        x1, y1, x2, y2 = ROI
        rgb = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
        frames.append(Image.fromarray(rgb))
    error = process.stderr.read().decode("utf-8", errors="replace")
    if process.wait() != 0:
        raise RuntimeError(error)
    return frames, time.perf_counter() - t0


def features_for(images, processor, model):
    t0 = time.perf_counter()
    chunks = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for i in range(0, len(images), 16):
            inputs = processor(images=images[i:i+16], return_tensors="pt")
            inputs = {name: value.to("cuda") for name, value in inputs.items()}
            feature = model.get_image_features(**inputs)
            if hasattr(feature, "pooler_output"):
                feature = feature.pooler_output
            feature = torch.nn.functional.normalize(feature.float(), dim=-1)
            chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    return np.concatenate(chunks).astype(np.float64), time.perf_counter() - t0


def window_score(sim, width):
    n = len(sim)
    values = np.zeros(n)
    for t in range(width, n - width):
        left = sim[t-width:t, t-width:t]
        right = sim[t:t+width, t:t+width]
        # Exclude the identity diagonal when measuring same-side cohesion.
        same_left = (left.sum() - np.trace(left)) / (width * (width - 1))
        same_right = (right.sum() - np.trace(right)) / (width * (width - 1))
        cross = sim[t-width:t, t:t+width].mean()
        values[t] = max(0., (same_left + same_right) / 2 - cross)
    return values


def main():
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True)
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True).eval().to("cuda")
    result = {"method": "local within-side minus cross-side CLIP similarity at 3s and 8s; training-free proxy, not UBoCo/DDM-Net implementation",
              "label_used_for_candidate_selection": False, "fps": 1,
              "crop": list(ROI), "min_gap_s": 3, "videos": []}
    for baseline in BASE["videos"]:
        video = ROOT / baseline["video"].removesuffix(".mp4") / baseline["video"]
        print("Processing", video.name, flush=True)
        images, decode_s = frames_1fps(video)
        features, feature_s = features_for(images, processor, model)
        sim = features @ features.T
        components = [window_score(sim, w) for w in (3, 8)]
        # Fixed equal-weight multiscale aggregation; no labels used.
        score = sum(c / (np.percentile(c[c > 0], 90) + 1e-9) for c in components) / 2
        times = np.arange(len(score), dtype=float)
        ranked = ranked_peaks(times, score, gap=3)
        block = {"video": video.name, "frames": len(images),
                 "decode_s": decode_s, "feature_s_excluding_load": feature_s,
                 "by_budget": {}}
        for rate in (2, 4, 8):
            k = baseline["by_budget"][str(rate)]["candidate_count"]
            candidates = sorted(float(times[i]) for i in ranked[:k])
            block["by_budget"][str(rate)] = {
                "candidate_count": k, "candidates_s": candidates,
                "metrics": {str(tol): match(baseline["label_boundary_s"], candidates, tol)
                            for tol in (1, 3, 5)}}
        result["videos"].append(block)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Done", video.name, flush=True)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_local_timestamp_refinement.py

SHA-256: `318b75b2c8353a04e156ac3ea624b82bad95d9fdf0bcce28489426943e51a41e`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Label-blind local timestamp refinement of fixed 4 fps S1 candidates.

The source benchmark JSON supplies candidate times. Labels are loaded only
after all refinements are complete. This is an exploratory comparison against
provisional labels, not a trained or paper-reproduction model.
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
FFPROBE = FFMPEG.with_name("ffprobe.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "local_timestamp_refinement_results.json"
ROI = (26, 14, 275, 169)
SIZE = (320, 180)
LOCAL_RADIUS = 1.5


def source_fps(video):
    raw = subprocess.check_output([str(FFPROBE), "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "stream=avg_frame_rate",
                                   "-of", "default=noprint_wrappers=1:nokey=1", str(video)], text=True)
    return float(Fraction(raw.strip()))


def decode_candidate_windows(video, candidates):
    """One native-fps sequential decode, storing only local visual features."""
    fps = source_fps(video)
    command = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
               "-i", str(video), "-an", "-sn", "-vf", "scale=320:180",
               "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    assert proc.stdout is not None and proc.stderr is not None
    frame_bytes = SIZE[0] * SIZE[1] * 3
    windows = [[] for _ in candidates]
    j = 0
    frame_idx = 0
    decoded = kept = 0
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError("partial ffmpeg frame")
        t = frame_idx / fps
        frame_idx += 1
        decoded += 1
        while j < len(candidates) and t > candidates[j] + LOCAL_RADIUS:
            j += 1
        if j >= len(candidates):
            # Last candidate has passed, so there is no reason to decode further.
            proc.kill()
            break
        if t < candidates[j] - LOCAL_RADIUS:
            continue
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        x1, y1, x2, y2 = ROI
        gray = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (96, 64), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        feat = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        # A 3 s exclusion gap in the source benchmark makes these local windows disjoint.
        windows[j].append((t, gray, feat))
        kept += 1
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.poll() is None:
        proc.wait()
    if proc.returncode not in (0, -9, 1):
        raise RuntimeError(err)
    return windows, fps, decoded, kept


def top_patch_difference(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    vals = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
            for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(vals)[-4:]))


def normal(s):
    p = np.percentile(s, 90)
    return s / (p + 1e-6)


def refine_one(window, candidate, fps):
    if len(window) < 15:
        return candidate, {"reason": "too_few_frames"}
    t = np.array([x[0] for x in window])
    frames = [x[1] for x in window]
    feats = np.stack([x[2] for x in window])
    n = len(t)
    energy = np.zeros(n)
    for i in range(1, n):
        energy[i] = top_patch_difference(frames[i], frames[i - 1])
    # Coarse pass: 15 fps, before/after appearance + motion onset.
    step = 2 if fps > 20 else 1
    inds = np.arange(2, n - 2, step)
    energies = energy[inds]
    onset = np.array([max(0., energy[i] - np.median(energy[max(0, i - round(.5 * fps)):i]))
                      for i in inds])
    span = max(2, round(.4 * fps))
    context = np.array([np.mean(np.abs(np.median(feats[max(0, i - span):i], axis=0)
                                          - np.median(feats[i:min(n, i + span)], axis=0)))
                        for i in inds])
    score = .45 * normal(energies) + .35 * normal(onset) + .20 * normal(context)
    score *= np.exp(-.5 * ((t[inds] - candidate) / .8) ** 2)
    center = int(inds[np.argmax(score)])
    # Fine pass: native fps, first appreciable movement preceding the local peak.
    lo = max(1, center - round(.35 * fps))
    hi = min(n, center + round(.15 * fps) + 1)
    peak = int(lo + np.argmax(energy[lo:hi]))
    baseline = float(np.median(energy[max(0, lo - round(.3 * fps)):lo]))
    threshold = baseline + .35 * max(0., energy[peak] - baseline)
    start = peak
    for i in range(lo, peak + 1):
        if energy[i] >= threshold and (i + 1 > peak or energy[i + 1] >= threshold):
            start = i
            break
    refined = float(t[start])
    return refined, {"coarse_s": float(t[center]), "peak_s": float(t[peak]),
                     "baseline": baseline, "threshold": float(threshold),
                     "shift_s": refined - candidate}


def match(gt, pred, tol):
    gt = tuple(sorted(gt))
    pred = tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0., ()
        choices = [dp(i + 1, j), dp(i, j + 1)]
        err = abs(gt[i] - pred[j])
        if err <= tol:
            count, total, pairs = dp(i + 1, j + 1)
            choices.append((count + 1, total + err, ((i, j, err),) + pairs))
        return max(choices, key=lambda x: (x[0], -x[1]))
    return dp(0, 0)[2]


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"candidate_source": str(SOURCE), "budget_per_min": 4,
              "candidate_method": "frame_difference_4fps", "roi_xyxy_after_320x180_resize": ROI,
              "local_radius_s": LOCAL_RADIUS, "coarse_pass_fps": "native fps / 2",
              "fine_pass_fps": "native", "labels_used_in_refinement": False,
              "timestamp_method": "multi-scale local contrast plus first sustained difference",
              "caveat": "exploratory evaluation on provisional labels"}, "videos": []}
    for block in source["videos"]:
        video = ROOT / Path(block["video"]).stem / block["video"]
        candidates = block["by_budget"]["4"]["methods"]["frame_difference_4fps"]["candidates_s"]
        t0 = time.perf_counter()
        windows, fps, decoded, kept = decode_candidate_windows(video, candidates)
        refined_rows = []
        for cand, window in zip(candidates, windows):
            refined, details = refine_one(window, cand, fps)
            refined_rows.append({"candidate_s": cand, "refined_s": round(refined, 3), **details})
        runtime = time.perf_counter() - t0
        result["videos"].append({"video": block["video"], "fps": fps,
                                 "duration_s": block["duration_s"], "decoded_frames": decoded,
                                 "kept_frames": kept, "runtime_s": runtime,
                                 "candidate_count": len(candidates), "candidates": refined_rows})
        print("refined", block["video"], len(candidates), "runtime", round(runtime, 1), flush=True)
    # Labels become available only after every video has a complete prediction list.
    for target, source_video in zip(result["videos"], source["videos"]):
        gt = source_video["label_boundary_s"]
        before = [x["candidate_s"] for x in target["candidates"]]
        after = [x["refined_s"] for x in target["candidates"]]
        target["label_boundary_s"] = gt
        target["metrics"] = {}
        for tol in (.5, 1., 3.):
            a = match(gt, before, tol)
            b = match(gt, after, tol)
            target["metrics"][str(tol)] = {
                "before_found": len(a), "after_found": len(b),
                "before_mae_s": float(np.mean([x[2] for x in a])) if a else None,
                "after_mae_s": float(np.mean([x[2] for x in b])) if b else None}
        # Fixed original correspondence within 3 s, including predictions that drift beyond 3 s.
        fixed = match(gt, before, 3.)
        cases = []
        for gi, pi, old_err in fixed:
            new_err = abs(gt[gi] - after[pi])
            cases.append({"label_s": gt[gi], "before_s": before[pi], "after_s": after[pi],
                          "before_error_s": round(old_err, 3), "after_error_s": round(new_err, 3),
                          "delta_error_s": round(new_err - old_err, 3)})
        target["fixed_pair_cases"] = cases
    result["totals"] = {"videos": len(result["videos"]),
                         "labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
                         "candidates": sum(v["candidate_count"] for v in result["videos"]),
                         "runtime_s": sum(v["runtime_s"] for v in result["videos"]),
                         "decoded_frames": sum(v["decoded_frames"] for v in result["videos"]),
                         "kept_frames": sum(v["kept_frames"] for v in result["videos"])}
    for tol in (.5, 1., 3.):
        key = str(tol)
        result["totals"][key] = {"before_found": sum(v["metrics"][key]["before_found"] for v in result["videos"]),
                                 "after_found": sum(v["metrics"][key]["after_found"] for v in result["videos"])}
    fixed = [c for v in result["videos"] for c in v["fixed_pair_cases"]]
    result["totals"]["fixed_pairs_3s"] = {
        "count": len(fixed),
        "before_mae_s": float(np.mean([c["before_error_s"] for c in fixed])),
        "after_mae_s": float(np.mean([c["after_error_s"] for c in fixed])),
        "improved": sum(c["delta_error_s"] < -.05 for c in fixed),
        "worsened": sum(c["delta_error_s"] > .05 for c in fixed),
        "near_tie": sum(abs(c["delta_error_s"]) <= .05 for c in fixed)}
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", DEST, json.dumps(result["totals"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_ordered_recipe_alignment_test.py

SHA-256: `fb0edc16fd7bf2ea70e21cc50fa7c83b09066e8c31245a467ed7d41039044dad`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free monotone CLIP/text alignment pilot for a generic steak recipe.

This tests the sequence-prior idea, not StepFormer or Drop-DTW reproduction.
No ground-truth timestamps are used to build prompts or fit the alignment.
"""
import json
from pathlib import Path

import numpy as np
import torch
from transformers import CLIPModel, CLIPTokenizerFast

from boundary_eval import GT, kts, metrics

ROOT = Path(__file__).parent
DATA = ROOT if (ROOT / "clip_masked_1fps.npy").exists() else ROOT.parent / "work"
MODEL = "openai/clip-vit-base-patch32"
TIMES = np.arange(3, 134)
FEATURES = np.load(DATA / "clip_masked_1fps.npy").astype(np.float64)

# Generic recipe vocabulary fixed independently of this video's timestamps.
# It does not encode this video's pan-flip, lid, or repeat-seasoning sequence.
STAGES = [
    ("pan", "a photo of an empty frying pan heating on a stove"),
    ("oil", "a photo of someone pouring cooking oil into a frying pan"),
    ("meat", "a photo of raw steak being placed in a frying pan"),
    ("season", "a photo of someone seasoning a steak in a frying pan"),
    ("sear", "a photo of steak searing in a frying pan"),
    ("turn", "a photo of someone turning a steak over in a frying pan"),
    ("second_side", "a photo of steak searing on its other side in a frying pan"),
    ("finish", "a photo of cooked steak being sliced with a knife"),
]


def text_features():
    tokenizer = CLIPTokenizerFast.from_pretrained(MODEL, local_files_only=True)
    model = CLIPModel.from_pretrained(MODEL, local_files_only=True).eval()
    tokens = tokenizer([prompt for _, prompt in STAGES], padding=True,
                       truncation=True, return_tensors="pt")
    with torch.inference_mode():
        features = model.get_text_features(**tokens)
        if hasattr(features, "pooler_output"):
            features = features.pooler_output
        features = torch.nn.functional.normalize(features, dim=-1)
    return features.cpu().numpy().astype(np.float64)


def align(scores, min_len=2):
    """Viterbi monotone path with every step present and minimum occupancy."""
    n, m = scores.shape
    prefix = np.vstack([np.zeros(m), np.cumsum(scores, axis=0)])
    dp = np.full((m+1, n+1), -np.inf)
    back = np.full((m+1, n+1), -1, dtype=int)
    dp[0, 0] = 0
    for stage in range(1, m+1):
        for end in range(stage*min_len, n-(m-stage)*min_len+1):
            best, best_start = -np.inf, -1
            for start in range((stage-1)*min_len, end-min_len+1):
                value = dp[stage-1, start]+prefix[end, stage-1]-prefix[start, stage-1]
                if value > best:
                    best, best_start = value, start
            dp[stage, end], back[stage, end] = best, best_start
    ends = [n]
    end = n
    for stage in range(m, 0, -1):
        end = int(back[stage, end])
        if end < 0:
            raise RuntimeError("alignment failed")
        ends.append(end)
    starts = sorted(ends)[1:-1]
    return [int(TIMES[i]) for i in starts]


def main():
    texts = text_features()
    raw = FEATURES @ texts.T
    # Center each prompt and each frame. This is prompt-relative evidence,
    # not a supervised probability or fitted duration distribution.
    centered = raw-raw.mean(axis=0, keepdims=True)
    centered /= raw.std(axis=0, keepdims=True)+1e-6
    scores = centered-centered.mean(axis=1, keepdims=True)
    pred = align(scores)
    kts_pred = [int(TIMES[i]) for i in kts(FEATURES, len(pred))]
    uniform = [float(t) for t in np.linspace(6, 131, len(pred))]
    result = {"video": "U84grB8u_-k.mp4", "method": "generic recipe text CLIP similarities + forced monotone Viterbi alignment; not StepFormer/Drop-DTW",
              "selection_used_ground_truth": False,
              "inputs": "cached 131 cropped CLIP image frames at 1fps, CLIP text prompts; no subtitle/audio/OCR",
              "vlm_calls": 0, "stages": STAGES,
              "ground_truth_action_onsets_s": GT,
              "boundaries_by_stage": [{"stage_starting": STAGES[j+1][0], "t_s": t}
                                      for j, t in enumerate(pred)],
              "ordered_alignment": {"candidates_s": pred, "plus_minus_3_s": metrics(pred),
                                    "plus_minus_1_s": metrics(pred, 1)},
              "kts_same_count": {"candidates_s": kts_pred, "plus_minus_3_s": metrics(kts_pred),
                                 "plus_minus_1_s": metrics(kts_pred, 1)},
              "uniform_same_count": {"candidates_s": uniform, "plus_minus_3_s": metrics(uniform),
                                     "plus_minus_1_s": metrics(uniform, 1)},
              "similarity_at_selected_s": [{"t_s": t, "stage_scores":
                                            {name: round(float(raw[t-3, j]), 4)
                                             for j, (name, _) in enumerate(STAGES)}}
                                           for t in pred]}
    (ROOT / "ordered_recipe_alignment_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in ["ordered_alignment", "kts_same_count", "uniform_same_count"]:
        x = result[name]
        print(name, x["plus_minus_3_s"]["matched"], x["plus_minus_1_s"]["matched"], x["candidates_s"])


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_pelt.py

SHA-256: `d6e8308f30027b12810c3da9263643af1aa4404b9ef63d7167c96658cd9d195a`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""PELT on the same caption-excluded CLIP features used by the KTS pilot."""
import json
import time
from pathlib import Path

import numpy as np

ROOT=Path(__file__).parent
FEATURES=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
SECONDS=np.arange(3,134)
GT=[14,24,39,46,52,57,70,78,83,88,104]
assert len(FEATURES)==len(SECONDS)

def costs(features):
    n,d=features.shape
    sums=np.vstack([np.zeros((1,d)),np.cumsum(features,axis=0)])
    sq=np.r_[0,np.cumsum((features*features).sum(axis=1))]
    C=np.full((n+1,n+1),np.inf)
    for s in range(n):
        delta=sums[s+1:]-sums[s]
        lengths=np.arange(1,n-s+1)
        C[s,s+1:]=sq[s+1:]-sq[s]-(delta*delta).sum(axis=1)/lengths
    return C

C=costs(FEATURES)

def pelt(beta,min_length=3):
    n=len(FEATURES)
    F=np.full(n+1,np.inf)
    F[0]=-beta
    prev=np.full(n+1,-1,dtype=int)
    prune_at=np.full(n+1,n+1,dtype=int)
    for t in range(min_length,n+1):
        starts=np.asarray([s for s in range(t-min_length+1)
                           if np.isfinite(F[s]) and prune_at[s]>t],dtype=int)
        base=F[starts]+C[starts,t]
        ix=int(np.argmin(base))
        F[t]=base[ix]+beta
        prev[t]=starts[ix]
        # Prune only when t itself becomes a legal predecessor (after 3 frames).
        # For SSE, C(s,u) >= C(s,t)+C(t,u), so t dominates such an s.
        for s,v in zip(starts,base):
            if v >= F[t]-1e-10:
                prune_at[s]=min(prune_at[s],t+min_length)
    bounds=[]
    t=n
    while t>0:
        s=int(prev[t])
        if s>0: bounds.append(s)
        t=s
    return sorted(bounds),float(F[n])

def exact_dp(beta,min_length=3):
    n=len(FEATURES)
    F=np.full(n+1,np.inf);F[0]=-beta
    prev=np.full(n+1,-1,dtype=int)
    for t in range(min_length,n+1):
        values=F[:t-min_length+1]+C[:t-min_length+1,t]+beta
        prev[t]=int(np.argmin(values));F[t]=values[prev[t]]
    bounds=[];t=n
    while t>0:
        s=int(prev[t])
        if s>0:bounds.append(s)
        t=s
    return sorted(bounds),float(F[n])

def fixed_k(n_boundaries,min_length=3):
    # Fixed-number SSE DP. With a linear kernel this is KTS's objective.
    n=len(FEATURES);m=n_boundaries+1
    D=np.full((m+1,n+1),np.inf)
    B=np.full((m+1,n+1),-1,dtype=int)
    D[0,0]=0
    for parts in range(1,m+1):
        for t in range(parts*min_length,n+1):
            starts=np.arange((parts-1)*min_length,t-min_length+1)
            values=D[parts-1,starts]+C[starts,t]
            j=int(np.argmin(values))
            D[parts,t]=values[j]
            B[parts,t]=starts[j]
    starts=[];t=n
    for parts in range(m,0,-1):
        s=int(B[parts,t]);starts.append(s);t=s
    return sorted(s for s in starts if s>0)

def metrics(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p)
            matches.append({'gt':g,'candidate':p,'error_s':error})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'median_error_s':float(np.median([m['error_s'] for m in matches])) if matches else None,
            'missed_gt':sorted(set(GT)-used_g),'matches':sorted(matches,key=lambda m:m['gt'])}

def main():
    started=time.perf_counter()
    # Test the pruning implementation against unpruned exact DP independently of GT.
    for beta in [0.001,0.01,0.05,0.1,0.2,0.5,1.0,2.0]:
        p,ps=pelt(beta);q,qs=exact_dp(beta)
        assert abs(ps-qs)<1e-7,(beta,ps,qs)

    # Search penalty solely to hit a candidate budget; recall is never consulted.
    grid=np.r_[np.geomspace(1e-4,5,400),np.linspace(0.0001,1,400)]
    observed={}
    for beta in sorted(set(map(float,grid))):
        idx,_=pelt(beta)
        observed.setdefault(len(idx),(beta,idx))
    results={'video':'U84grB8u_-k.mp4','input':'same CLIP 1fps masked embeddings, 3..133 s',
             'cost':'within-segment squared Euclidean error','method':'PELT penalized segmentation',
             'minimum_segment_length_frames':3,
             'penalty_selection':'grid search for desired candidate count only; no GT used',
             'exact_dp_verified':True,'attainable_counts':sorted(observed),
             'runtime_s':None,'conditions':{}}
    for budget in [12,20]:
        actual=min(observed,key=lambda c:(abs(c-budget),c>budget))
        beta,idx=observed[actual]
        assert abs(pelt(beta)[1]-exact_dp(beta)[1])<1e-7
        pred=[int(SECONDS[i]) for i in idx]
        fixed=[int(SECONDS[i]) for i in fixed_k(actual)]
        results['conditions'][f'pelt_target_{budget}']={
            'target_candidates':budget,'actual_candidates':actual,'penalty':beta,
            'candidates_s':pred,**metrics(pred),
            'kts_same_budget':{'candidates_s':fixed,**metrics(fixed)}}
    results['runtime_s']=round(time.perf_counter()-started,2)
    (ROOT/'pelt_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'attainable_counts':results['attainable_counts'],
                      'conditions':{k:{'actual_candidates':v['actual_candidates'],'penalty':v['penalty'],
                                       'candidates_s':v['candidates_s'],'matched':v['matched'],
                                       'missed_gt':v['missed_gt'],'median_error_s':v['median_error_s']}
                                    for k,v in results['conditions'].items()},
                      'runtime_s':results['runtime_s']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
~~~~

</details>

### outputs/reproduce_s1_multiscale_test.py

SHA-256: `bc50561e094747c3c615da7d636c6344e9674ab66bdfb9f18e770f7519715be3`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free S1 ablation on the steak video; no labels enter selection."""
from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
OUT = Path(__file__).resolve().parent / "s1_multiscale_results.json"


def peaks(scores, times, gap=3.0):
    local = [i for i in range(1, len(scores) - 1)
             if scores[i] >= scores[i - 1] and scores[i] >= scores[i + 1]]
    ranked = sorted(local, key=lambda i: (-scores[i], times[i]))
    selected = []
    for i in ranked:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def main():
    tic = time.perf_counter()
    cap = cv2.VideoCapture(str(VIDEO))
    fps = cap.get(cv2.CAP_PROP_FPS)
    times, grays, colors = [], [], []
    frame_i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = frame_i / fps
        if frame_i % 6 == 0 and 3 <= t <= 133:
            # Right-hand captions and bottom timer are outside this crop.
            crop = frame[10:260, 40:350]
            gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3), 0)
            grays.append(gray)
            # Large low-frequency appearance changes, computed from the same frames.
            colors.append(cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2LAB), (24, 20)))
            times.append(t)
        frame_i += 1
    cap.release()
    times = np.asarray(times)
    n = len(times)

    # Published fast-difference baseline, unchanged.
    energy = np.zeros(n)
    for i in range(1, n):
        delta = cv2.absdiff(grays[i], grays[i - 1])
        binary = (delta > 20).astype(np.float32)
        patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
                   for p in np.array_split(row, 4, axis=1)]
        energy[i] = np.mean(sorted(patches)[-4:])
    onset = np.zeros(n)
    for i in range(1, n):
        onset[i] = max(0, energy[i] - np.median(energy[max(0, i - 4):i]))
    fast = 0.5 * energy / (np.percentile(energy, 90) + 1e-9)
    fast += 0.5 * onset / (np.percentile(onset, 90) + 1e-9)

    # Fixed 3-second before/after visual-state contrast. Temporal median avoids
    # treating one passing hand frame as a persistent state change.
    slow = np.zeros(n)
    radius = round(3 * fps / 6)
    for i in range(2 * radius, n - radius):
        before = np.median(np.asarray(colors[i - 2 * radius:i - radius], np.float32), axis=0)
        after = np.median(np.asarray(colors[i:i + radius], np.float32), axis=0)
        slow[i] = np.mean(np.abs(after - before))

    fast_order = peaks(fast, times)
    slow_order = peaks(slow, times)
    conditions = {}
    for budget in (12, 16, 20):
        fast_only = fast_order[:budget]
        # Fixed 3:1 quota: preserve most motion candidates; reserve a quarter
        # for persistent appearance changes. No GT or event labels are used.
        quota = budget // 4
        hybrid = fast_order[:budget - quota]
        for i in slow_order:
            if len(hybrid) == budget:
                break
            if all(abs(times[i] - times[j]) >= 3 for j in hybrid):
                hybrid.append(i)
        conditions[str(budget)] = {
            "fast_s": sorted(round(float(times[i]), 2) for i in fast_only),
            "hybrid_s": sorted(round(float(times[i]), 2) for i in hybrid),
            "slow_added_s": sorted(round(float(times[i]), 2) for i in hybrid[budget - quota:]),
        }
    result = {
        "video": str(VIDEO), "crop_xyxy": [40, 10, 350, 260],
        "fps_sampled": fps / 6, "frames_scanned": n,
        "label_used_in_selection": False, "caption_used": False,
        "fast": "4x4 patch frame difference + onset",
        "slow": "3-second before/after temporal-median LAB appearance contrast",
        "hybrid": "fixed 3:1 fast/slow candidate quota, min 3-second gap",
        "conditions": conditions, "runtime_total_s": time.perf_counter() - tic,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
~~~~

</details>

### outputs/reproduce_s1_synthesis_metrics.py

SHA-256: `756c60d1850fea7610900a663e789aa869602b5d90dc372c2bb180436e7ff017`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import json
from functools import lru_cache
from pathlib import Path

source = json.loads(Path('outputs/labeled_s1_benchmark.json').read_text(encoding='utf-8'))

def match(gt, pred, tol):
    gt, pred = tuple(sorted(gt)), tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0.
        a = dp(i + 1, j)
        b = dp(i, j + 1)
        best = max([a, b], key=lambda x: (x[0], -x[1]))
        e = abs(gt[i] - pred[j])
        if e <= tol:
            n, s = dp(i + 1, j + 1)
            best = max([best, (n + 1, s + e)], key=lambda x: (x[0], -x[1]))
        return best
    return dp(0, 0)

for rate in (2, 4, 8):
    names = source['videos'][0]['by_budget'][str(rate)]['methods'].keys()
    for name in names:
        row = {'budget': rate, 'method': name, 'candidates': 0}
        for tol in (.5, 1, 3):
            row[str(tol)] = [0, 0.]
        for v in source['videos']:
            c = v['by_budget'][str(rate)]['methods'][name]['candidates_s']
            row['candidates'] += len(c)
            for tol in (.5, 1, 3):
                n, err = match(v['label_boundary_s'], c, tol)
                row[str(tol)][0] += n
                row[str(tol)][1] += err
        row['mae3'] = round(row['3'][1]/row['3'][0], 3)
        print(row)

local = json.loads(Path('outputs/local_similarity_boundary_results.json').read_text(encoding='utf-8'))
for rate in (2, 4, 8):
    n05 = n1 = n3 = 0
    for v, orig in zip(local['videos'], source['videos']):
        c = v['by_budget'][str(rate)]['candidates_s']
        n05 += match(orig['label_boundary_s'], c, .5)[0]
        n1 += match(orig['label_boundary_s'], c, 1)[0]
        n3 += match(orig['label_boundary_s'], c, 3)[0]
    print('local_similarity', rate, n05, n1, n3)
~~~~

</details>

### outputs/reproduce_short_action_rescue.py

SHA-256: `974697cf7be31b16f40b1775b6f35beabaf2ec55c450da26cf840b21c57d8c53`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Exploratory short-motion rescue for the steak-video KTS candidate list.

Candidate selection never reads annotated event times. This is a localized
transient-motion proxy, not a trained hand, tool, HOI, or VLM classifier.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
BASE = json.loads((ROOT / "dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))
KTS16 = BASE["conditions"]["16"]["clip"]["candidates_s"]
KTS20 = BASE["conditions"]["20"]["clip"]["candidates_s"]
STEP_FRAMES = 6
EXCLUDE_NEAR_KTS_S = 1.0
MIN_NEW_GAP_S = 1.5
NEW_BUDGET = 4


def read_frames():
    cap = cv2.VideoCapture(str(VIDEO))
    if not cap.isOpened():
        raise FileNotFoundError(VIDEO)
    fps = cap.get(cv2.CAP_PROP_FPS)
    times, gray = [], []
    frame_index = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = frame_index / fps
        if 3 <= t <= 133 and frame_index % STEP_FRAMES == 0:
            # The subtitle column and bottom timer lie outside this crop.
            crop = frame[10:260, 40:350]
            # Central pan/hand interaction area; remove static outer rim.
            roi = crop[25:225, 25:285]
            gray.append(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY))
            times.append(t)
        frame_index += 1
    cap.release()
    return np.asarray(times), gray, fps


def scores(gray):
    n = len(gray)
    magnitude = np.zeros(n)
    active_fraction = np.zeros(n)
    for i in range(1, n):
        flow = cv2.calcOpticalFlowFarneback(
            gray[i - 1], gray[i], None, 0.5, 3, 15, 3, 5, 1.2, 0
        )
        mag = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
        magnitude[i] = np.percentile(mag, 90)
        active_fraction[i] = np.mean(mag > 1.5)

    onset = np.zeros(n)
    for i in range(1, n):
        onset[i] = max(0.0, magnitude[i] - np.median(magnitude[max(0, i - 4):i]))

    def scale(values):
        return np.clip(values / (np.percentile(values, 90) + 1e-9), 0, 3)

    # Prefer brief, localized changes over whole-pan displacement. The lower
    # occupancy factor rejects tiny flow noise on otherwise static frames.
    locality = np.minimum(active_fraction / 0.08, 1) * (1 - active_fraction) ** 2
    score = (0.5 * scale(magnitude) + 0.5 * scale(onset)) * locality
    return magnitude, active_fraction, onset, score


def select(times, score):
    peaks = [i for i in range(1, len(score) - 1)
             if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    peaks.sort(key=lambda i: (-score[i], times[i]))
    selected = []
    for i in peaks:
        t = float(times[i])
        if any(abs(t - b) < EXCLUDE_NEAR_KTS_S for b in KTS16):
            continue
        if any(abs(t - float(times[j])) < MIN_NEW_GAP_S for j in selected):
            continue
        selected.append(i)
        if len(selected) == NEW_BUDGET:
            break
    return selected, peaks


def main():
    start = time.perf_counter()
    times, gray, fps = read_frames()
    magnitude, active_fraction, onset, score = scores(gray)
    selected, peaks = select(times, score)
    elapsed = time.perf_counter() - start
    new = sorted(round(float(times[i]), 2) for i in selected)
    result = {
        "video": str(VIDEO),
        "method": "central-ROI sparse transient optical flow + KTS16 rescue",
        "caption_text_used": False,
        "ground_truth_used_in_selection": False,
        "sampled_frames": len(times),
        "sample_rate_fps": round(fps / STEP_FRAMES, 4),
        "roi_original_xyxy": [65, 35, 325, 235],
        "config": {"flow_threshold_px_per_step": 1.5, "active_fraction_floor": 0.08,
                   "exclude_near_kts_s": EXCLUDE_NEAR_KTS_S,
                   "min_new_gap_s": MIN_NEW_GAP_S, "new_budget": NEW_BUDGET},
        "kts16_candidates_s": KTS16,
        "new_candidates_s": new,
        "combined20_candidates_s": sorted(KTS16 + new),
        "comparison_kts20_candidates_s": KTS20,
        "new_candidate_details": [
            {"t_s": round(float(times[i]), 2), "score": float(score[i]),
             "magnitude_p90": float(magnitude[i]),
             "active_fraction": float(active_fraction[i])} for i in selected
        ],
        "top_peaks_before_kts_exclusion": [
            {"t_s": round(float(times[i]), 2), "score": float(score[i]),
             "active_fraction": float(active_fraction[i])} for i in peaks[:30]
        ],
        "runtime_wall_s": round(elapsed, 3),
    }
    out = ROOT / "short_action_rescue_results.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in
                      ["sampled_frames", "new_candidates_s", "combined20_candidates_s",
                       "comparison_kts20_candidates_s", "runtime_wall_s"]}, indent=2))


if __name__ == "__main__":
    main()
~~~~

</details>

## work/: 38개 파일

| 번호 | 파일 | 줄 수 | SHA-256 앞 12자리 |
|---:|---|---:|---|
| 1 | [adaptive_sampling_pilot.py](../work/adaptive_sampling_pilot.py) | 125 | `0b28eca6a73c` |
| 2 | [boundary_eval.py](../work/boundary_eval.py) | 50 | `7b257d4b4e8c` |
| 3 | [budgeted_boundary_test.py](../work/budgeted_boundary_test.py) | 139 | `f51ac5f25390` |
| 4 | [build_fast_diff_evaluation.py](../work/build_fast_diff_evaluation.py) | 59 | `faf1f4a2b3f7` |
| 5 | [build_semantic_experiment_metrics.py](../work/build_semantic_experiment_metrics.py) | 55 | `7c8c883560d6` |
| 6 | [build_short_action_rescue_evaluation.py](../work/build_short_action_rescue_evaluation.py) | 70 | `170d08925db5` |
| 7 | [clip_gpu_runtime_check.py](../work/clip_gpu_runtime_check.py) | 57 | `6b6696ac235a` |
| 8 | [clip_recipe_probe.py](../work/clip_recipe_probe.py) | 116 | `bd2c747bad59` |
| 9 | [eval_matched_flowgebd_diff.py](../work/eval_matched_flowgebd_diff.py) | 57 | `e85070cf8425` |
| 10 | [evaluate_s1_change_only.py](../work/evaluate_s1_change_only.py) | 68 | `affdf41de27d` |
| 11 | [evaluate_s1_multiscale.py](../work/evaluate_s1_multiscale.py) | 73 | `20b2526e4fc2` |
| 12 | [flow_boundary_pilot.py](../work/flow_boundary_pilot.py) | 102 | `996d2a172cfb` |
| 13 | [flowgebd_paper_near.py](../work/flowgebd_paper_near.py) | 213 | `df6db53e7a88` |
| 14 | [flowgebd_pt_fn_pilot.py](../work/flowgebd_pt_fn_pilot.py) | 251 | `3fcb85fd3d46` |
| 15 | [fps_ablation.py](../work/fps_ablation.py) | 125 | `cbee0d19e8e8` |
| 16 | [fusion_boundary_pilot.py](../work/fusion_boundary_pilot.py) | 181 | `eb905b63b099` |
| 17 | [hoi_mask_review.py](../work/hoi_mask_review.py) | 27 | `f18b41f7f64b` |
| 18 | [hoi_proxy_pilot.py](../work/hoi_proxy_pilot.py) | 162 | `fb9055cbb75a` |
| 19 | [inspect_labeled_videos.py](../work/inspect_labeled_videos.py) | 23 | `8741f5aa4f1f` |
| 20 | [kts_experiment.py](../work/kts_experiment.py) | 105 | `6b131d7dde72` |
| 21 | [labeled_s1_benchmark.py](../work/labeled_s1_benchmark.py) | 228 | `dacd95ffc332` |
| 22 | [local_similarity_boundary_pilot.py](../work/local_similarity_boundary_pilot.py) | 113 | `9f1834ae98bf` |
| 23 | [make_contact.py](../work/make_contact.py) | 27 | `46a13df3c99b` |
| 24 | [make_fast_diff_semantic_check.py](../work/make_fast_diff_semantic_check.py) | 23 | `f651d0063ab0` |
| 25 | [make_flow20_semantic_check.py](../work/make_flow20_semantic_check.py) | 27 | `772714a2c21e` |
| 26 | [make_fusion_review.py](../work/make_fusion_review.py) | 30 | `89c557124566` |
| 27 | [make_semantic_audit_sheets.py](../work/make_semantic_audit_sheets.py) | 36 | `337774e5b156` |
| 28 | [make_semantic_detail_sheets.py](../work/make_semantic_detail_sheets.py) | 29 | `f45dc5bf4b51` |
| 29 | [make_short_action_rescue_evidence.py](../work/make_short_action_rescue_evidence.py) | 30 | `1fc84d8019db` |
| 30 | [measure_semantic_experiment_cost.py](../work/measure_semantic_experiment_cost.py) | 62 | `b89aa6eff044` |
| 31 | [ordered_recipe_alignment_test.py](../work/ordered_recipe_alignment_test.py) | 110 | `fb0edc16fd7b` |
| 32 | [pelt_experiment.py](../work/pelt_experiment.py) | 134 | `d6e8308f3002` |
| 33 | [refine_boundary_timestamps.py](../work/refine_boundary_timestamps.py) | 223 | `318b75b2c835` |
| 34 | [remeasure_6fps_last_video.py](../work/remeasure_6fps_last_video.py) | 33 | `4bcec8efeccf` |
| 35 | [research_fast_diff.py](../work/research_fast_diff.py) | 55 | `9bc5b1d76efe` |
| 36 | [s1_multiscale_test.py](../work/s1_multiscale_test.py) | 106 | `bc50561e0947` |
| 37 | [summarize_labeled_s1.py](../work/summarize_labeled_s1.py) | 25 | `b8563118859a` |
| 38 | [summarize_s1_metrics.py](../work/summarize_s1_metrics.py) | 47 | `756c60d1850f` |

### work/adaptive_sampling_pilot.py

SHA-256: `0b28eca6a73c2f758690267f00c65e16b653e8ee17c12612f1bbcd171f278f66`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Retrospective frame-budget pilot using caption-excluded, cached CLIP features.

The selector sees only features at indices it requests. Ground truth is used
only after candidate selection. This is NOT the trained AdaFrame policy.
"""
import json
from pathlib import Path

import numpy as np

from kts_experiment import GT, kts

ROOT = Path(__file__).parent
FEATURES = np.load(ROOT / 'clip_masked_1fps.npy').astype(np.float64)
TIMES = np.arange(3, 134)
assert len(FEATURES) == len(TIMES)


def adaptive_indices(budget):
    # A fixed 8-second overview. Each later frame bisects the interval with
    # the largest visual change and uncertainty from its unexplored length.
    selected = set(range(0, len(TIMES), 8)) | {len(TIMES)-1}
    trace = []
    while len(selected) < budget:
        pairs = list(zip(sorted(selected)[:-1], sorted(selected)[1:]))
        options = []
        for a, b in pairs:
            gap = b-a
            if gap <= 1:
                continue
            distance = max(0., 1. - float(FEATURES[a] @ FEATURES[b]))
            # Length floor explores seemingly stable intervals as well,
            # since a short transient could occur between similar endpoints.
            priority = distance * np.sqrt(gap) + 0.02 * gap
            options.append((priority, gap, -a, a, b))
        _, _, _, a, b = max(options)
        mid = (a+b)//2
        selected.add(mid)
        trace.append({'observed_s': int(TIMES[mid]),
                      'parent_interval_s': [int(TIMES[a]),int(TIMES[b])]})
    return sorted(selected),trace


def uniform_indices(budget):
    raw = np.rint(np.linspace(0, len(TIMES)-1, budget)).astype(int)
    assert len(set(raw)) == budget
    return sorted(raw)


def proposals(indices, count, min_gap_s=3):
    # A change is localized to an observed pair; use its temporal midpoint.
    adjacent=[]
    for a,b in zip(indices[:-1],indices[1:]):
        distance=max(0.,1.-float(FEATURES[a]@FEATURES[b]))
        candidate=int(np.rint((TIMES[a]+TIMES[b])/2))
        adjacent.append((distance,candidate,int(TIMES[a]),int(TIMES[b])))
    chosen=[]
    scored=[]
    for score,t,a,b in sorted(adjacent,key=lambda x:-x[0]):
        if all(abs(t-c)>=min_gap_s for c in chosen):
            chosen.append(t)
            scored.append({'candidate_s':t,'visual_distance':score,
                           'observed_interval_s':[a,b]})
        if len(chosen)==count:
            break
    return sorted(chosen),scored


def metrics(pred, tol=3):
    # Maximize the number of one-to-one matches, then minimize total error.
    # This avoids losing a match when two nearby events share a candidate.
    from functools import lru_cache
    gt=tuple(sorted(GT)); pred=tuple(sorted(pred))
    @lru_cache(None)
    def solve(i,j):
        if i==len(gt) or j==len(pred): return (0,0,())
        options=[solve(i+1,j),solve(i,j+1)]
        err=abs(gt[i]-pred[j])
        if err<=tol:
            n,e,pairs=solve(i+1,j+1)
            options.append((n+1,e+err,((gt[i],pred[j],err),)+pairs))
        return max(options,key=lambda x:(x[0],-x[1]))
    n,error,pairs=solve(0,0)
    matches=[{'gt':g,'candidate':p,'error_s':e} for g,p,e in pairs]
    return {'recall':n/len(gt),'matched':n,'total_gt':len(gt),
            'median_error_s':float(np.median([x['error_s'] for x in matches])) if matches else None,
            'matches':matches,'missed_gt':sorted(set(gt)-{x[0] for x in pairs})}


def main():
    result={'video':'U84grB8u_-k.mp4',
            'input':'cached CLIP ViT-B/32 image features at 1 fps, seconds 3..133, crop x=40:350 y=10:260; selector accesses only requested indices',
            'ground_truth_action_onsets_s':GT,
            'selection_used_ground_truth':False,
            'approach':'fixed 8-second overview then priority bisection; not the trained AdaFrame model',
            'conditions':{}}
    for frame_budget in [24,40,64]:
        adaptive,trace=adaptive_indices(frame_budget)
        uniform=uniform_indices(frame_budget)
        block={}
        for name,indices in [('adaptive',adaptive),('uniform',uniform)]:
            method={'observed_frame_count':len(indices),
                    'observed_s':[int(TIMES[i]) for i in indices]}
            if name=='adaptive': method['selection_trace']=trace
            for candidate_budget in [12,20]:
                pred,ranked=proposals(indices,candidate_budget)
                method[f'candidates_{candidate_budget}']={'candidates_s':pred,
                    'ranked_proposals':ranked,**metrics(pred)}
            block[name]=method
        result['conditions'][str(frame_budget)]=block
    for n in [12,20]:
        full=[int(TIMES[i]) for i in kts(FEATURES,n)]
        result[f'full_131_frame_kts_{n}']={'candidates_s':full,**metrics(full)}
    (ROOT/'adaptive_sampling_results.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for budget,block in result['conditions'].items():
        print('frames',budget)
        for name,cond in block.items():
            for n in [12,20]:
                c=cond[f'candidates_{n}']
                print(name,n,c['matched'],c['missed_gt'],c['candidates_s'])


if __name__=='__main__':
    main()
~~~~

</details>

### work/boundary_eval.py

SHA-256: `7b257d4b4e8c4a9aadfb6a01a0448d66f942ad0604dbbf66c93e819df07cec2a`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Numerical boundary segmentation and one-to-one timestamp evaluation."""
from functools import lru_cache

import numpy as np

GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]


def kts(features, n_boundaries, min_length=3):
    gram = features @ features.T
    n = len(features)
    prefix = np.zeros((n+1, n+1), dtype=np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    def score(i, j):
        return (prefix[j, j]-prefix[i, j]-prefix[j, i]+prefix[i, i])/(j-i)
    m = n_boundaries+1
    dp = np.full((m+1, n+1), -np.inf)
    back = np.full((m+1, n+1), -1, dtype=int)
    dp[0, 0] = 0
    for s in range(1, m+1):
        for j in range(s*min_length, n+1):
            for i in range((s-1)*min_length, j-min_length+1):
                value = dp[s-1, i]+score(i, j)
                if value > dp[s, j]:
                    dp[s, j], back[s, j] = value, i
    starts, j = [], n
    for s in range(m, 0, -1):
        j = int(back[s, j])
        starts.append(j)
    return sorted(x for x in starts if x > 0)


def metrics(pred, tol=3):
    gt, pred = tuple(sorted(GT)), tuple(sorted(pred))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0, ())
        options = [solve(i+1, j), solve(i, j+1)]
        err = abs(gt[i]-pred[j])
        if err <= tol:
            n, e, pairs = solve(i+1, j+1)
            options.append((n+1, e+err, ((gt[i], pred[j], err),)+pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    n, _, pairs = solve(0, 0)
    matches = [{"gt": g, "candidate": p, "error_s": e} for g, p, e in pairs]
    return {"recall": n/len(gt), "matched": n, "total_gt": len(gt),
            "median_error_s": float(np.median([x["error_s"] for x in matches])) if matches else None,
            "matches": matches,
            "missed_gt": sorted(set(gt)-{x[0] for x in pairs})}
~~~~

</details>

### work/budgeted_boundary_test.py

SHA-256: `f51ac5f2539009f40239eb194fd4bd8f61f38f1818779c736a83456214fae80c`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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
~~~~

</details>

### work/build_fast_diff_evaluation.py

SHA-256: `faf1f4a2b3f7e49f71b9651ebae450750af24910175e90f80156f252daa64234`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "outputs"
diff = json.loads((out / "fast_frame_diff_results.json").read_text(encoding="utf-8"))
flow = json.loads((out / "flow_boundary_results.json").read_text(encoding="utf-8"))
clip = json.loads((out / "dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))

gt = [18, 23, 40, 47, 53, 58, 71, 79, 84, 93, 104]
diff_matches = {18:19.2,23:23.04,40:39.36,47:46.56,53:52.08,58:57.36,
                71:71.04,79:78.48,84:83.52,93:92.64,104:104.4}
flow_matches = {18:17.76,23:23.28,40:39.84,47:48.72,53:52.08,58:57.36,
                71:70.8,79:78.72,84:83.52,93:92.88,104:103.92}
kts_matches = {
    16:{23:24,40:40,47:47,58:58,71:71,79:79,93:93,104:105},
    20:{18:18,23:24,40:40,47:47,58:58,71:71,79:79,93:93,104:103},
}
flow20 = flow["conditions"]["20"]["candidates_s"]
score_at = {round(x["t_s"],2):x["score"] for x in flow["signal"]}
flow_ranked = sorted(flow20, key=lambda t:-score_at[round(t,2)])

conditions={}
for name,n,pred,matches in [
    *( ("fast_diff",n,diff["candidates_by_budget_s"][str(n)],diff_matches)
      for n in (12,16,20)),
    *( ("full_flow",n,sorted(flow_ranked[:n]),flow_matches)
      for n in (12,16,20)),
    *( ("clip_kts",n,clip["conditions"][str(n)]["clip"]["candidates_s"],kts_matches[n])
      for n in (16,20)),
]:
    visible={g:p for g,p in matches.items() if any(abs(float(p)-float(t))<.02 for t in pred)}
    tp=len(visible); precision=tp/n; recall=tp/len(gt)
    conditions[f"{name}_{n}"]={
        "candidates_s":pred,"candidate_count":n,
        "semantically_confirmed_target_events":tp,
        "target_event_recall":recall,"target_event_precision":precision,
        "target_event_f1":2*precision*recall/(precision+recall),
        "target_to_candidate_s":visible,
        "missed_target_onsets_approx_s":[g for g in gt if g not in visible],
    }

result={
    "video":diff["video"],
    "target_onsets_approx_s":gt,
    "audit_rule":"Action begins or is visibly ongoing within candidate +/-1s in caption-excluded cooking crop; distinct candidate per target",
    "single_video_exploratory":True,
    "detection_models_did_not_produce_action_labels":True,
    "independent_video_vlm_tested":False,
    "conditions":conditions,
    "runtime":{"fast_diff_median_s_three_sequential_runs":1.11,
               "full_flow_single_run_s":flow["runtime_s"],
               "both_methods_sampled_frames":542,
               "video_vlm_cost_measured":False},
}
(out/"fast_frame_diff_evaluation.json").write_text(
    json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
for key,value in conditions.items():
    print(key,value["semantically_confirmed_target_events"],"/11")
~~~~

</details>

### work/build_semantic_experiment_metrics.py

SHA-256: `7c8c883560d63c928e699fb2417be5eaae4ea2c47088063e868ba983666bf393`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
prior = json.loads((ROOT / "outputs/dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))
clip_runtime = json.loads((ROOT / "outputs/clip_gpu_runtime_check.json").read_text(encoding="utf-8"))
dino_runtime = prior
cost = json.loads((ROOT / "outputs/semantic_experiment_cost.json").read_text(encoding="utf-8"))

# Values below are the visually audited, distinct matches in
# outputs/semantic_boundary_audit.md. These are not model-produced labels.
audited = {
    "clip": {23: 24, 40: 40, 47: 47, 58: 58, 71: 71, 79: 79, 93: 93, 104: 105},
    "dinov3_base": {23: 24, 40: 40, 47: 47, 58: 58, 79: 79, 93: 93, 104: 103},
}
gt = [18, 23, 40, 47, 53, 58, 71, 79, 84, 93, 104]

models = {}
for name, matches in audited.items():
    candidates = prior["conditions"]["16"][name]["candidates_s"]
    tp = len(matches)
    precision = tp / len(candidates)
    recall = tp / len(gt)
    models[name] = {
        "candidates": len(candidates),
        "visually_confirmed_matches": tp,
        "target_event_precision": precision,
        "target_event_recall": recall,
        "target_event_f1": 2 * precision * recall / (precision + recall),
        "missed_target_onsets_approx_s": [t for t in gt if t not in matches],
        "confirmed_matches_approx_s": matches,
        "feature_extraction_s": clip_runtime["clip_feature_extraction_s_excluding_model_loading"] if name == "clip" else dino_runtime["dino_feature_extraction_s_excluding_model_download_and_loading"],
        "peak_allocated_gpu_mb": clip_runtime["clip_peak_allocated_gpu_mb"] if name == "clip" else dino_runtime["dino_peak_allocated_gpu_mb"],
        "kts_16_median_s": cost["kts_16_s"][name]["median_s"],
    }

result = {
    "video_s_approx": 137.28,
    "input_crops": 131,
    "sampling_fps": 1,
    "crop_xyxy": [40, 10, 350, 260],
    "target_onsets_visual_reannotation_approx_s": gt,
    "audit_rule": "Action visible in candidate +/-1s cooking-only crop; distinct one-to-one target matches",
    "metric_scope": "Precision/F1 relative to these 11 target events only; other valid actions among candidates count as non-target. Single video and one visual reviewer.",
    "decode_131_median_s": cost["decode_131_s"]["median_s"],
    "decode_scope": cost["decode_131_s"]["note"],
    "models": models,
    "independent_video_vlm_api_calls_measured": False,
    "vlm_token_or_money_cost_measured": False,
    "full_pipeline_wall_time_measured": False,
    "runtime_caveat": "Feature extraction measured once per model and excludes model load/decode; decode and KTS timed separately. Do not sum into a verified end-to-end latency.",
}
target = ROOT / "outputs/semantic_experiment_metrics.json"
target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(target)
~~~~

</details>

### work/build_short_action_rescue_evaluation.py

SHA-256: `170d08925db57c8e80e4c9d6529a2c2235e7510c89978940f6c6e03b53352c9e`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rescue = json.loads((ROOT / "outputs/short_action_rescue_results.json").read_text(encoding="utf-8"))
flow = json.loads((ROOT / "outputs/flow_boundary_results.json").read_text(encoding="utf-8"))
clip = json.loads((ROOT / "outputs/dinov3_base_vs_clip_kts_results.json").read_text(encoding="utf-8"))

targets = [18, 23, 40, 47, 53, 58, 71, 79, 84, 93, 104]
short_targets = [18, 53, 84]
# Candidate-to-action matches were independently checked in the caption-free
# cropped contact sheets. The proposed signals never read these labels.
audited = {
    "kts16": {23: 24, 40: 40, 47: 47, 58: 58, 71: 71, 79: 79, 93: 93, 104: 105},
    "kts20": {18: 18, 23: 24, 40: 40, 47: 47, 58: 58, 71: 71, 79: 79, 93: 93, 104: 103},
    "kts16_local_flow_plus4": {18: 17.52, 23: 24, 40: 40, 47: 47, 58: 58,
                                71: 71, 79: 79, 84: 83.28, 93: 93, 104: 105},
    "full_flow20_prior_method": {18: 17.76, 23: 23.28, 40: 39.84, 47: 48.72,
                                 53: 52.08, 58: 57.36, 71: 70.8, 79: 78.72,
                                 84: 83.52, 93: 92.88, 104: 103.92},
}
candidates = {
    "kts16": clip["conditions"]["16"]["clip"]["candidates_s"],
    "kts20": clip["conditions"]["20"]["clip"]["candidates_s"],
    "kts16_local_flow_plus4": rescue["combined20_candidates_s"],
    "full_flow20_prior_method": flow["conditions"]["20"]["candidates_s"],
}

conditions = {}
for name, matches in audited.items():
    pred = candidates[name]
    assert all(any(abs(float(c) - t) < 0.02 for c in pred) for t in matches.values())
    tp = len(matches)
    p, r = tp / len(pred), tp / len(targets)
    conditions[name] = {
        "candidate_count": len(pred),
        "candidate_times_s": pred,
        "confirmed_target_events": tp,
        "target_event_precision": p,
        "target_event_recall": r,
        "target_event_f1": 2 * p * r / (p + r),
        "short_action_recall": sum(t in matches for t in short_targets) / len(short_targets),
        "confirmed_matches_target_to_candidate_s": matches,
        "missed_targets_s": [t for t in targets if t not in matches],
    }

result = {
    "video": rescue["video"],
    "targets_approx_s": targets,
    "short_action_targets_approx_s": short_targets,
    "audit_rule": "Action begins or is visibly ongoing in candidate +/-1s caption-excluded cooking crop; one candidate per target",
    "single_video_exploratory": True,
    "semantic_labels_produced_by_detection_models": False,
    "independent_video_vlm_tested": False,
    "conditions": conditions,
    "runtime": {
        "local_flow_extra_pass_one_run_s": rescue["runtime_wall_s"],
        "local_flow_extra_pass_frames": rescue["sampled_frames"],
        "full_flow_prior_pass_one_run_s": flow["runtime_s"],
        "full_flow_prior_pass_frames": flow["analyzed_frames"],
        "clip_feature_extraction_separate_one_run_s": json.loads((ROOT / "outputs/clip_gpu_runtime_check.json").read_text(encoding="utf-8"))["clip_feature_extraction_s_excluding_model_loading"],
        "end_to_end_measured": False,
    },
}
out = ROOT / "outputs/short_action_rescue_evaluation.json"
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({name: {k: v for k, v in c.items() if k in
                   ("candidate_count", "confirmed_target_events", "target_event_recall",
                    "target_event_precision", "short_action_recall", "missed_targets_s")}
                  for name, c in conditions.items()}, indent=2))
~~~~

</details>

### work/clip_gpu_runtime_check.py

SHA-256: `6b6696ac235ab91d281ed912f3e910b3b182fbb178639dab1e817d411b7320e1`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Measure CLIP visual-feature latency under the DINO pilot's GPU settings."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
OUT = Path(__file__).parent


def main():
    cap = cv2.VideoCapture(str(VIDEO))
    images = []
    for t in range(3, 134):
        cap.set(cv2.CAP_PROP_POS_MSEC, t*1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        images.append(Image.fromarray(cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)))
    cap.release()
    model_id = "openai/clip-vit-base-patch32"
    processor = CLIPProcessor.from_pretrained(model_id, local_files_only=True)
    model = CLIPModel.from_pretrained(model_id, local_files_only=True).eval().to("cuda")
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    start = time.perf_counter()
    chunks = []
    for i in range(0, len(images), 4):
        inputs = processor(images=images[i:i+4], return_tensors="pt")
        inputs = {key: value.to("cuda") for key, value in inputs.items()}
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            feature = model.get_image_features(**inputs)
        if hasattr(feature, "pooler_output"):
            feature = feature.pooler_output
        feature = torch.nn.functional.normalize(feature.float(), dim=-1)
        chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    elapsed = time.perf_counter()-start
    fresh = np.concatenate(chunks)
    cached = np.load(OUT / "clip_masked_1fps.npy")
    cos = np.sum(fresh*cached, axis=1)/(np.linalg.norm(fresh, axis=1)*np.linalg.norm(cached, axis=1))
    result = {"clip_feature_extraction_s_excluding_model_loading": round(elapsed, 3),
              "clip_peak_allocated_gpu_mb": round(torch.cuda.max_memory_allocated()/1024**2, 1),
              "fresh_vs_cached_cosine_min": float(np.min(cos)),
              "fresh_vs_cached_cosine_mean": float(np.mean(cos)),
              "batch_size": 4, "amp": "float16", "frames": len(images)}
    (OUT / "clip_gpu_runtime_check.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
~~~~

</details>

### work/clip_recipe_probe.py

SHA-256: `bd2c747bad597a08d7253511c3113320e58feb390cc8c1a1e3c9f6b7dc5edfe7`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free lightweight vision-language probe for the recipe-guided hypothesis.

Uses cached CLIP image embeddings from kts_experiment.py. No target timestamps are
used in candidate selection; they are read only in the evaluation section.
"""
import json
import time
from pathlib import Path

import numpy as np
import torch
from scipy.ndimage import gaussian_filter1d
from transformers import CLIPModel, CLIPTokenizerFast

ROOT = Path(__file__).parent
MODEL = 'openai/clip-vit-base-patch32'
SECONDS = np.arange(3, 134)
GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]

DISHES = {
    'steak': 'a top-down photo of a cooked beef steak in a frying pan',
    'fried_rice': 'a top-down photo of fried rice in a frying pan',
    'ramen': 'a top-down photo of ramen noodles in a cooking pot',
    'pancake': 'a top-down photo of a pancake in a frying pan',
    'omelette': 'a top-down photo of an omelette in a frying pan',
    'grilled_chicken': 'a top-down photo of grilled chicken breast in a frying pan',
    'salmon': 'a top-down photo of grilled salmon in a frying pan',
    'vegetables': 'a top-down photo of stir-fried vegetables in a frying pan',
}

# Generic visual stages for a pan-steak recipe. These contain no video times.
STAGES = {
    'empty_open_pan': 'a top-down photo of an empty open frying pan',
    'oil_poured': 'a top-down photo of a hand pouring oil into a frying pan',
    'raw_meat_added': 'a top-down photo of raw steak in an open frying pan',
    'seasoning_added': 'a top-down photo of a hand sprinkling seasoning over steak',
    'closed_pan': 'a top-down photo of a closed black double-sided frying pan',
    'browned_meat_visible': 'a top-down photo of browned cooked steak in an open frying pan',
    'steak_cutting': 'a top-down photo of a hand cutting cooked steak with a knife',
}

def text_features(model, tokenizer, labels):
    tokens=tokenizer(list(labels.values()),padding=True,truncation=True,return_tensors='pt')
    with torch.inference_mode():
        f=model.get_text_features(**tokens)
        if hasattr(f,'pooler_output'):
            f=f.pooler_output
        f=torch.nn.functional.normalize(f,dim=-1)
    return f.cpu().numpy().astype(np.float64)

def match(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for p in pred for g in GT if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for err,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p);matches.append({'gt':g,'candidate':p,'error_s':err})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'median_error_s':float(np.median([v['error_s'] for v in matches])) if matches else None,
            'missed_gt':sorted(set(GT)-used_g),'matches':sorted(matches,key=lambda x:x['gt'])}

def select_peaks(score,n,min_gap=3):
    # A fixed, label-free policy: strongest semantic-score changes first.
    order=np.argsort(score)[::-1]
    chosen=[]
    for i in order:
        t=int(SECONDS[i])
        if t < 5 or t > 131:
            continue
        if all(abs(t-x)>=min_gap for x in chosen):
            chosen.append(t)
        if len(chosen)==n:
            break
    return sorted(chosen)

def main():
    start=time.perf_counter()
    image=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
    assert image.shape[0]==len(SECONDS)
    model=CLIPModel.from_pretrained(MODEL,local_files_only=True).eval()
    tokenizer=CLIPTokenizerFast.from_pretrained(MODEL,local_files_only=True)
    dish_text=text_features(model,tokenizer,DISHES)
    stage_text=text_features(model,tokenizer,STAGES)
    # Only completed-food frames, well inside the cooking section. Selection is
    # determined by the last 20 seconds of cooking footage, not ground truth.
    final_idx=np.where((SECONDS>=114)&(SECONDS<=133))[0]
    dish_by_frame=image[final_idx] @ dish_text.T
    dish_sim=dish_by_frame.mean(axis=0)
    dish_prob=torch.softmax(torch.tensor(dish_sim*100),dim=0).numpy()
    ranked=sorted([{'dish':k,'similarity':float(dish_sim[j]),'softmax_within_options':float(dish_prob[j])}
                   for j,k in enumerate(DISHES)],key=lambda x:-x['similarity'])

    semantic=image @ stage_text.T
    smooth=gaussian_filter1d(semantic,sigma=1,axis=0)
    # Semantic change at t compares score vector around t; each text dimension
    # is centered and scaled before taking Euclidean distance.
    centered=smooth-smooth.mean(axis=0,keepdims=True)
    scaled=centered/(centered.std(axis=0,keepdims=True)+1e-6)
    change=np.zeros(len(SECONDS))
    change[1:-1]=np.linalg.norm(scaled[2:]-scaled[:-2],axis=1)
    result={'video':'U84grB8u_-k.mp4','model':MODEL,'vision_input':'same 3..133 s caption-excluded crop as KTS',
            'dish_rank_last_20s':ranked,
            'dish_frame_top1_counts_last_20s':{k:int(np.sum(np.argmax(dish_by_frame,axis=1)==j)) for j,k in enumerate(DISHES)},
            'stage_prompts':STAGES,'method':'CLIP text-stage score-vector change; sigma=1 s; nonmax gap 3 s',
            'candidate_selection_uses_gt':False,'runtime_s':None,'conditions':{},
            'stage_similarity_at_seconds':{str(t):{k:round(float(semantic[t-3,j]),4) for j,k in enumerate(STAGES)}
                                           for t in [15,40,50,60,75,90,110,120]}}
    for n in (12,20):
        pred=select_peaks(change,n)
        result['conditions'][f'clip_recipe_{n}']={'candidates_s':pred,**match(pred)}
    result['runtime_s']=round(time.perf_counter()-start,2)
    (ROOT/'clip_recipe_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'dish_rank':ranked[:4],'conditions':{k:{'candidates_s':v['candidates_s'],
          'matched':v['matched'],'missed_gt':v['missed_gt']} for k,v in result['conditions'].items()},
          'runtime_s':result['runtime_s']},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
~~~~

</details>

### work/eval_matched_flowgebd_diff.py

SHA-256: `e85070cf8425b5f087d339673388c5d2b1d0e93327635d27a0b3ac97ae6ec4b0`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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
from flowgebd_paper_near import ROOT, decode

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
        video=ROOT/Path(v["video"]).stem/v["video"]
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
~~~~

</details>

### work/evaluate_s1_change_only.py

SHA-256: `affdf41de27dc884cff3180c87ecd178af6e085248ae892b4d9e392ad40eabcc`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Boundary-only S1 audit; no action names or semantic matches are scored."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEW = json.loads((ROOT / "s1_multiscale_results.json").read_text(encoding="utf-8"))
FLOW = json.loads((ROOT / "flow_boundary_results.json").read_text(encoding="utf-8"))
OLD = json.loads((ROOT.parent / "outputs" / "fast_frame_diff_evaluation.json").read_text(encoding="utf-8"))
KTS = json.loads((ROOT / "kts_results.json").read_text(encoding="utf-8"))

# Provisional visually observable transition starts, including changes excluded
# from the earlier 11-action target list. Derived from the user's time ranges
# and an earlier caption-free visual review; not a blinded independent label set.
BOUNDARIES = [5, 13, 18, 23, 29, 40, 47, 53, 58, 71, 75, 79, 84, 93, 104, 111, 124]


def match(pred, tolerance=1.5):
    pred = sorted(float(x) for x in pred)
    gt = BOUNDARIES

    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i + 1, j), solve(i, j + 1)]
        error = abs(gt[i] - pred[j])
        if error <= tolerance:
            n, total, pairs = solve(i + 1, j + 1)
            options.append((n + 1, total + error, ((gt[i], pred[j], error),) + pairs))
        return max(options, key=lambda x: (x[0], -x[1]))

    n, error, pairs = solve(0, 0)
    matched_gt = {x[0] for x in pairs}
    return {
        "matched": n, "total_boundaries": len(gt), "recall": n / len(gt),
        "candidate_count": len(pred), "provisional_precision": n / len(pred),
        "mean_abs_error_s": error / n if n else None,
        "missed_boundary_s": [x for x in gt if x not in matched_gt],
        "matches": [{"boundary_s": a, "candidate_s": b, "error_s": e} for a, b, e in pairs],
    }


res = {
    "purpose": "S1 time-of-change retrieval only; action names ignored",
    "boundary_annotation_status": "provisional, single-reviewer, not exhaustive or independent",
    "reference_boundary_s": BOUNDARIES,
    "tolerance_s": 1.5,
    "selection_used_reference": False,
    "by_budget": {},
}
for k in (12, 16, 20):
    cond = NEW["conditions"][str(k)]
    flow = (FLOW["conditions"][str(k)]["candidates_s"] if str(k) in FLOW["conditions"]
            else OLD["conditions"][f"full_flow_{k}"]["candidates_s"])
    methods = {
        "frame_difference": cond["fast_s"],
        "difference_plus_slow": cond["hybrid_s"],
        "optical_flow": flow,
    }
    if k in (12, 20):
        methods["clip_kts"] = KTS["conditions"][f"kts_{k}"]["candidates_s"]
    res["by_budget"][str(k)] = {name: match(candidates) for name, candidates in methods.items()}
    for name, value in res["by_budget"][str(k)].items():
        print(k, name, value["matched"], value["missed_boundary_s"])

(ROOT / "s1_change_only_evaluation.json").write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
~~~~

</details>

### work/evaluate_s1_multiscale.py

SHA-256: `20b2526e4fc200adf450741c15d1e28ae167b63e9884295ec88edfb50ababc30`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Evaluate locked S1 candidates against prior single-reviewer visual anchors."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "s1_multiscale_results.json").read_text(encoding="utf-8"))
KTS = json.loads((ROOT / "kts_results.json").read_text(encoding="utf-8"))
FLOW = json.loads((ROOT / "flow_boundary_results.json").read_text(encoding="utf-8"))
PREVIOUS = json.loads((ROOT.parent / "outputs" / "fast_frame_diff_evaluation.json").read_text(encoding="utf-8"))

# Approximate visible starts from the earlier caption-excluded visual audit.
# Ingredient identity is not asserted from the images alone.
ANCHORS = {
    "기름 바르기": 18, "예열 전 뚜껑 닫기": 23, "고기 올리기": 40,
    "첫 양념": 47, "둘째 양념": 53, "첫 굽기 전 뚜껑 닫기": 58,
    "양면 팬 뒤집기": 71, "뒤집은 면 첫 양념": 79,
    "뒤집은 면 둘째 양념": 84, "둘째 굽기 전 뚜껑 닫기": 93,
    "조리 후 뚜껑 열기": 104,
}


def evaluate(candidates, tolerance=1.5):
    gt = list(ANCHORS.items())
    pred = sorted(float(t) for t in candidates)

    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        choices = [solve(i + 1, j), solve(i, j + 1)]
        err = abs(gt[i][1] - pred[j])
        if err <= tolerance:
            n, total, pairs = solve(i + 1, j + 1)
            choices.append((n + 1, total + err, ((gt[i][0], gt[i][1], pred[j], err),) + pairs))
        return max(choices, key=lambda item: (item[0], -item[1]))

    count, total_error, pairs = solve(0, 0)
    found = {p[0] for p in pairs}
    return {
        "matched": count, "total": len(gt), "recall": count / len(gt),
        "candidate_count": len(pred), "target_precision": count / len(pred),
        "mean_abs_anchor_error_s": total_error / count if count else None,
        "missed": [name for name in ANCHORS if name not in found],
        "pairs": [{"action": name, "anchor_s": a, "candidate_s": b, "error_s": e}
                  for name, a, b, e in pairs],
    }


result = {
    "scope": "S1 candidate retrieval only; not VLM semantic accuracy or S4 final boundaries",
    "ground_truth": "single-reviewer approximate visible onsets from previous caption-excluded audit",
    "tolerance_s": 1.5,
    "selection_did_not_use_anchors": True,
    "conditions": {},
}
for n in (12, 16, 20):
    block = DATA["conditions"][str(n)]
    flow_candidates = (FLOW["conditions"][str(n)]["candidates_s"] if str(n) in FLOW["conditions"]
                       else PREVIOUS["conditions"][f"full_flow_{n}"]["candidates_s"])
    result["conditions"][str(n)] = {
        "fast_difference": evaluate(block["fast_s"]),
        "fast_plus_slow_quota": evaluate(block["hybrid_s"]),
        "optical_flow": evaluate(flow_candidates),
    }
    if n in (12, 20):
        result["conditions"][str(n)]["clip_kts"] = evaluate(
            KTS["conditions"][f"kts_{n}"]["candidates_s"])
    for name, score in result["conditions"][str(n)].items():
        print(n, name, score["matched"], score["missed"], round(score["mean_abs_anchor_error_s"], 2))

(ROOT / "s1_multiscale_evaluation.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
~~~~

</details>

### work/flow_boundary_pilot.py

SHA-256: `996d2a172cfb879fe1a8bef177ed637e0a52e6bd80918aa03705bc221ef286b0`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Motion-only boundary proposals on caption-excluded cooking pixels.

This is inspired by FlowGEBD's patchwise optical-flow idea, not a faithful
implementation of its Pixel Tracking / Flow Normalization ensemble.
No ground-truth timestamp enters candidate selection.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np

from adaptive_sampling_pilot import GT, metrics

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT=Path(__file__).parent
STEP=6 # 25/6 = 4.167 fps
MIN_GAP_S=3


def frames():
    cap=cv2.VideoCapture(str(VIDEO))
    fps=cap.get(cv2.CAP_PROP_FPS)
    index=0
    times=[];gray=[]
    while True:
        ok,frame=cap.read()
        if not ok:break
        t=index/fps
        if 3<=t<=133 and index%STEP==0:
            # Excludes right-side instructional captions and bottom timer.
            crop=frame[10:260,40:350]
            gray.append(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY))
            times.append(t)
        index+=1
    cap.release()
    return np.asarray(times),gray


def motion_scores(times,gray):
    energy=np.zeros(len(gray))
    for i in range(1,len(gray)):
        flow=cv2.calcOpticalFlowFarneback(gray[i-1],gray[i],None,
                                         0.5,3,15,3,5,1.2,0)
        mag=cv2.magnitude(flow[:,:,0],flow[:,:,1])
        patch=[]
        # Patchwise high-percentile motion detects local hand or pan motion.
        for ys in np.array_split(np.arange(mag.shape[0]),4):
            for xs in np.array_split(np.arange(mag.shape[1]),4):
                patch.append(float(np.percentile(mag[np.ix_(ys,xs)],90)))
        energy[i]=float(np.mean(sorted(patch)[-4:]))
    onset=np.zeros_like(energy)
    for i in range(1,len(energy)):
        baseline=np.median(energy[max(0,i-4):i])
        onset[i]=max(0.,energy[i]-baseline)
    # Two label-free motion cues: burst magnitude and onset relative to the
    # preceding second. Percentile scaling prevents a large flip dominating.
    def scale(x):
        return np.clip(x/(np.percentile(x,90)+1e-9),0,3)
    score=0.5*scale(energy)+0.5*scale(onset)
    return energy,onset,score


def select(times,score,budget):
    # Pick local peaks before enforcing temporal diversity.
    peaks=[]
    for i in range(1,len(score)-1):
        if score[i]>=score[i-1] and score[i]>=score[i+1]:
            peaks.append(i)
    order=sorted(peaks,key=lambda i:(-score[i],times[i]))
    chosen=[]
    for i in order:
        if all(abs(times[i]-times[j])>=MIN_GAP_S for j in chosen):
            chosen.append(i)
        if len(chosen)==budget:break
    if len(chosen)<budget:raise RuntimeError('not enough peaks')
    return sorted(chosen,key=lambda i:times[i])


def main():
    start=time.perf_counter()
    times,gray=frames()
    energy,onset,score=motion_scores(times,gray)
    result={'video':str(VIDEO),'method':'patchwise dense optical-flow magnitude + motion onset; FlowGEBD-inspired proxy, not paper implementation',
            'input':f'frame stride {STEP} at 25 fps (~{25/STEP:.3f} fps), seconds 3..133, crop x=40:350 y=10:260',
            'analyzed_frames':len(times),'selection_used_ground_truth':False,
            'ground_truth_action_onsets_s':GT,'conditions':{},
            'signal':[{ 't_s':round(float(t),3),'energy':float(e),'onset':float(o),'score':float(s)}
                      for t,e,o,s in zip(times,energy,onset,score)]}
    for n in [12,20]:
        idx=select(times,score,n)
        pred=[round(float(times[i]),2) for i in idx]
        result['conditions'][str(n)]={'candidates_s':pred,**metrics(pred)}
    result['runtime_s']=round(time.perf_counter()-start,2)
    (OUT/'flow_boundary_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n,c in result['conditions'].items():
        print(n,c['matched'],c['missed_gt'],c['candidates_s'])
    print('runtime',result['runtime_s'])


if __name__=='__main__':main()
~~~~

</details>

### work/flowgebd_paper_near.py

SHA-256: `df6db53e7a880c36dd121a42281b62321164ea035b45c6dadd91bc4d98bb3b2d`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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


def decode(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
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
        video = ROOT / Path(v["video"]).stem / v["video"]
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
~~~~

</details>

### work/flowgebd_pt_fn_pilot.py

SHA-256: `3fcb85fd3d4666357bf0f1518273c2ae6f9a151730d88bc455a804395e1006ad`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Label-blind, fixed-budget S1 pilot of FlowGEBD-inspired PT and FN.

This is an adaptation for long cooking videos, NOT a reproduction of the paper:
PT uses one full-ROI Lucas-Kanade call for all patch points, FN computes one
full-ROI Farneback field, and FN normalization uses a local 10-second window.
Labels enter only after all four videos' candidates have been written.
"""
from __future__ import annotations

import json
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "flowgebd_pt_fn_results.json"
SIZE = (320, 180)
ROI = (26, 14, 275, 169)
FPS = 4
GAP = 3.0
PT_THRESHOLD = 0.4
FN_THRESHOLD = 0.25
FN_WINDOW_S = 10
RNG_SEED = 20261015


def patches(width, height):
    """5x5 base patches and 4x4 centroid patches, fixed across videos."""
    rects = []
    xs = np.linspace(0, width, 6).round().astype(int)
    ys = np.linspace(0, height, 6).round().astype(int)
    for row in range(5):
        for col in range(5):
            rects.append((xs[col], ys[row], xs[col + 1], ys[row + 1]))
    mids_x = ((xs[:-1] + xs[1:]) / 2).round().astype(int)
    mids_y = ((ys[:-1] + ys[1:]) / 2).round().astype(int)
    for row in range(4):
        for col in range(4):
            rects.append((mids_x[col], mids_y[row], mids_x[col + 1], mids_y[row + 1]))
    return rects


def sample_points(rect, rng, n=20):
    x1, y1, x2, y2 = rect
    # Deterministic uniform random sampling, with a 2-pixel border for LK.
    if x2 - x1 <= 4 or y2 - y1 <= 4:
        return np.empty((0, 2), np.float32)
    xs = rng.uniform(x1 + 2, x2 - 2, n)
    ys = rng.uniform(y1 + 2, y2 - 2, n)
    return np.stack((xs, ys), axis=1).astype(np.float32)


def ranked_peaks(times, score, k, gap=GAP):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    inds.sort(key=lambda i: (-score[i], times[i]))
    picked = []
    for i in inds:
        if all(abs(times[i] - times[j]) >= gap for j in picked):
            picked.append(i)
        if len(picked) == k:
            break
    if len(picked) != k:
        raise RuntimeError(f"only {len(picked)} peaks for {k} candidates")
    return sorted(round(float(times[i]), 3) for i in picked)


def pt_update(prev, cur, states, rects, rng):
    lengths = [len(s) for s in states]
    if sum(lengths) == 0:
        return [sample_points(r, rng) for r in rects], np.ones(len(rects), np.float32)
    all_points = np.concatenate(states).reshape(-1, 1, 2)
    next_pts, status, _ = cv2.calcOpticalFlowPyrLK(
        prev, cur, all_points, None, winSize=(15, 15), maxLevel=2,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 12, 0.03))
    if next_pts is None:
        next_pts = all_points.copy()
        status = np.zeros((len(all_points), 1), np.uint8)
    flat = next_pts.reshape(-1, 2)
    status = status.reshape(-1).astype(bool)
    ratios = np.zeros(len(rects), np.float32)
    new_states = []
    start = 0
    for j, (length, rect) in enumerate(zip(lengths, rects)):
        end = start + length
        x1, y1, x2, y2 = rect
        p = flat[start:end]
        old = all_points[start:end, 0, :]
        disp = np.linalg.norm(p - old, axis=1)
        good = (status[start:end] & (p[:, 0] >= x1) & (p[:, 0] < x2)
                & (p[:, 1] >= y1) & (p[:, 1] < y2) & (disp > .03))
        # The reference set has 20 points until reseeding; surviving points
        # must remain a fraction of that original set, not of last frame's survivors.
        ratios[j] = good.sum() / 20
        if ratios[j] < PT_THRESHOLD:
            new_states.append(sample_points(rect, rng))
        else:
            new_states.append(p[good].astype(np.float32))
        start = end
    return new_states, ratios


def flow_patch_max(prev, cur, rects):
    flow = cv2.calcOpticalFlowFarneback(prev, cur, None, .5, 3, 15, 3, 5, 1.2, 0)
    mag = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    return np.array([np.max(mag[y1:y2, x1:x2]) for x1, y1, x2, y2 in rects], np.float32)


def stream_signals(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    assert proc.stdout is not None and proc.stderr is not None
    frame_bytes = SIZE[0] * SIZE[1] * 3
    x1, y1, x2, y2 = ROI
    rects = patches(x2 - x1, y2 - y1)
    rng = np.random.default_rng(RNG_SEED)
    states = None
    prev = None
    ratios, maxflow = [], []
    count = 0
    t0 = time.perf_counter()
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError("partial ffmpeg frame")
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        gray = cv2.GaussianBlur(cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY), (3, 3), 0)
        if prev is None:
            states = [sample_points(r, rng) for r in rects]
            ratios.append(np.ones(len(rects), np.float32))
            maxflow.append(np.zeros(len(rects), np.float32))
        else:
            states, rr = pt_update(prev, gray, states, rects, rng)
            ratios.append(rr)
            maxflow.append(flow_patch_max(prev, gray, rects))
        prev = gray
        count += 1
        if count % 1000 == 0:
            print(video.name, "frames", count, flush=True)
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(err)
    runtime = time.perf_counter() - t0
    return np.arange(count) / FPS, np.stack(ratios), np.stack(maxflow), runtime


def score_signals(ratios, maxflow):
    # PT: drops of retained-track ratio, with multi-patch support.
    drop = 1 - ratios
    pt_votes = (ratios < PT_THRESHOLD).sum(axis=1) / ratios.shape[1]
    pt_top = np.sort(drop, axis=1)[:, -3:].mean(axis=1)
    pt_score = .5 * pt_votes + .5 * pt_top

    # FN: paper's per-patch L2 normalization, adapted from whole 10-s clips
    # to a rolling 10-s window for these 3-8 minute videos.
    win = FN_WINDOW_S * FPS
    sq = np.square(maxflow.astype(np.float64))
    cs = np.vstack((np.zeros((1, sq.shape[1])), np.cumsum(sq, axis=0)))
    normed = np.zeros_like(maxflow, np.float64)
    for i in range(len(maxflow)):
        left, right = max(0, i - win // 2), min(len(maxflow), i + win // 2 + 1)
        normed[i] = maxflow[i] / (np.sqrt(cs[right] - cs[left]) + 1e-9)
    fn_votes = (normed > FN_THRESHOLD).sum(axis=1) / normed.shape[1]
    fn_top = np.sort(normed, axis=1)[:, -3:].mean(axis=1)
    fn_score = .5 * fn_votes + .5 * fn_top
    return pt_score, fn_score, {"pt_trigger_frames": int((pt_votes > 0).sum()),
                                "fn_trigger_frames": int((fn_votes > 0).sum())}


def match(gt, pred, tol):
    gt, pred = tuple(sorted(gt)), tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0., ()
        choices = [dp(i + 1, j), dp(i, j + 1)]
        error = abs(gt[i] - pred[j])
        if error <= tol:
            n, err, pairs = dp(i + 1, j + 1)
            choices.append((n + 1, err + error, ((i, j, error),) + pairs))
        return max(choices, key=lambda x: (x[0], -x[1]))
    n, err, pairs = dp(0, 0)
    return {"found": n, "total": len(gt), "recall": n / len(gt),
            "mean_error_s": err / n if n else None,
            "missed_s": [gt[i] for i in range(len(gt)) if i not in {p[0] for p in pairs}],
            "matches": [{"label_s": gt[i], "candidate_s": pred[j], "error_s": e}
                        for i, j, e in pairs]}


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"video_count": 4, "fps": FPS, "roi_xyxy_after_320x180_resize": ROI,
              "patches": "5x5 base plus 4x4 centroidal", "pt_points_per_patch": 20,
              "pt_threshold": PT_THRESHOLD, "fn_threshold": FN_THRESHOLD,
              "fn_window_s": FN_WINDOW_S, "min_gap_s": GAP,
              "budget_candidates_per_min": 4, "label_used_to_select_candidates": False,
              "paper_reproduction": False,
              "adaptations": ["shared full-ROI LK and Farneback fields instead of per-patch calculation",
                              "rolling 10-second rather than full-video FN normalization",
                              "continuous patch scores ranked to the same fixed candidate budget"]},
              "videos": []}
    for block in source["videos"]:
        video = ROOT / Path(block["video"]).stem / block["video"]
        times, ratios, maxflow, runtime = stream_signals(video)
        pt, fn, triggers = score_signals(ratios, maxflow)
        count = block["by_budget"]["4"]["candidate_count"]
        predictions = {"pt": ranked_peaks(times, pt, count),
                       "fn": ranked_peaks(times, fn, count)}
        result["videos"].append({"video": block["video"], "frames": len(times),
                                 "duration_s": block["duration_s"], "runtime_pt_fn_joint_s": runtime,
                                 "candidate_count": count, "trigger_counts": triggers,
                                 "methods": {key: {"candidates_s": val} for key, val in predictions.items()}})
        DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("done", block["video"], "runtime", round(runtime, 1), flush=True)
    # Every prediction list is fixed before labels are read.
    for pred_block, original in zip(result["videos"], source["videos"]):
        gt = original["label_boundary_s"]
        pred_block["label_boundary_s"] = gt
        for item in pred_block["methods"].values():
            item["metrics"] = {str(tol): match(gt, item["candidates_s"], tol)
                               for tol in (.5, 1, 3)}
    result["totals"] = {"labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
                         "candidates": sum(v["candidate_count"] for v in result["videos"]),
                         "frames": sum(v["frames"] for v in result["videos"]),
                         "runtime_pt_fn_joint_s": sum(v["runtime_pt_fn_joint_s"] for v in result["videos"])}
    for name in ("pt", "fn"):
        result["totals"][name] = {}
        for tol in (.5, 1, 3):
            key = str(tol)
            matched = [p for v in result["videos"] for p in v["methods"][name]["metrics"][key]["matches"]]
            result["totals"][name][key] = {"found": len(matched),
                                          "recall": len(matched) / result["totals"]["labels"],
                                          "matched_mae_s": float(np.mean([p["error_s"] for p in matched])) if matched else None}
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("totals", json.dumps(result["totals"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
~~~~

</details>

### work/fps_ablation.py

SHA-256: `cbee0d19e8e8fd4ab635d8b6ec33fb736d9778bbe620d48faa3e8d7e452f4bc3`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""KTS sampling-rate ablation with the same crop, candidate budgets, and GT.

Four FPS is extracted once; nested 0.5/1/2 FPS grids are subsets. The
minimum segment duration is 3 seconds where the grid permits; at 0.5 FPS it
rounds up to two samples, or 4 seconds.
"""
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel,CLIPProcessor

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
ROOT=Path(__file__).parent
GT=(14,24,39,46,52,57,70,78,83,88,104)
TIMES=np.arange(3,133.0001,.25)


def extract_features():
    images=[]
    cap=cv2.VideoCapture(str(VIDEO))
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,float(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame unavailable at {t:.2f}s')
        rgb=cv2.cvtColor(frame[10:260,40:350],cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
    cap.release()
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inputs=processor(images=images[i:i+16],return_tensors='pt')
            vec=model.get_image_features(**inputs)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    return np.concatenate(features).astype(np.float64)


def kts(features,n_boundaries,min_length):
    gram=features@features.T
    n=len(features)
    prefix=np.zeros((n+1,n+1),dtype=np.float64)
    prefix[1:,1:]=gram.cumsum(0).cumsum(1)
    m=n_boundaries+1
    dp=np.full((m+1,n+1),-np.inf)
    prev=np.full((m+1,n+1),-1,dtype=np.int32)
    dp[0,0]=0
    for seg in range(1,m+1):
        for j in range(seg*min_length,n+1):
            i=np.arange((seg-1)*min_length,j-min_length+1)
            within=(prefix[j,j]-prefix[i,j]-prefix[j,i]+prefix[i,i])/(j-i)
            values=dp[seg-1,i]+within
            index=int(np.argmax(values))
            dp[seg,j]=values[index]
            prev[seg,j]=i[index]
    ends=[];j=n
    for seg in range(m,0,-1):
        i=int(prev[seg,j]);ends.append(i);j=i
    assert j==0
    return sorted(i for i in ends if i>0)


def match(pred,tol):
    from functools import lru_cache
    gt=GT;pred=tuple(sorted(pred))
    @lru_cache(None)
    def rec(i,j):
        if i==len(gt) or j==len(pred):return 0,0,()
        choices=[rec(i+1,j),rec(i,j+1)]
        error=abs(gt[i]-pred[j])
        if error<=tol:
            n,e,pairs=rec(i+1,j+1)
            choices.append((n+1,e+error,((gt[i],pred[j],error),)+pairs))
        return max(choices,key=lambda v:(v[0],-v[1]))
    n,error,pairs=rec(0,0)
    return {'matched':n,'total':len(gt),'recall':n/len(gt),
            'missed_gt_s':sorted(set(gt)-{p[0] for p in pairs}),
            'matches':[{'gt_s':g,'candidate_s':round(float(p),2),'error_s':round(float(e),2)} for g,p,e in pairs]}


def main():
    started=time.perf_counter()
    cache=ROOT/'clip_4fps_masked.npy'
    if cache.exists():
        features=np.load(cache)
        extraction_s=None
    else:
        features=extract_features()
        np.save(cache,features)
        extraction_s=round(time.perf_counter()-started,2)
    assert len(features)==len(TIMES)
    result={'video':str(VIDEO),'crop':'x=40:350 y=10:260; subtitles and timer excluded',
            'ground_truth_s':GT,'ground_truth_used_in_selection':False,
            'grid':'3..133s inclusive at 4fps; lower rates are nested subsets',
            'candidate_budgets':[12,16,20],'min_segment_target_duration_s':3,
            'feature_extraction_4fps_s':extraction_s,'conditions':{}}
    for fps,stride in [(0.5,8),(1,4),(2,2),(4,1)]:
        subset=features[::stride]
        times=TIMES[::stride]
        minlen=max(1,math.ceil(3*fps))
        block={'frames':len(subset),'actual_min_segment_duration_s':minlen/fps,'conditions':{}}
        for budget in [12,16,20]:
            indices=kts(subset,budget,minlen)
            pred=[round(float(times[i]),2) for i in indices]
            block['conditions'][str(budget)]={'candidates_s':pred,
                'recall_pm1':match(pred,1),'recall_pm3':match(pred,3)}
        result['conditions'][str(fps)]=block
    result['total_runtime_s']=round(time.perf_counter()-started,2)
    (ROOT/'fps_ablation_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('extract4fps',extraction_s,'total',result['total_runtime_s'])
    for fps,block in result['conditions'].items():
        print('fps',fps,'frames',block['frames'])
        for budget,c in block['conditions'].items():
            print(' ',budget,'pm1',c['recall_pm1']['matched'],'pm3',c['recall_pm3']['matched'],
                  'miss',c['recall_pm3']['missed_gt_s'])


if __name__=='__main__':main()
~~~~

</details>

### work/fusion_boundary_pilot.py

SHA-256: `eb905b63b099a1bd9b8f57040e2536cb4798fd6fce8b11604a5197b1ed4e1c09`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Fixed-rule fusion of KTS, optical-flow, and object-crop appearance cues.

The fusion rule does not use ground truth. CLIP state cue is an appearance
proxy, not a trained object-state-change model. No external VLM is called.
"""
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from adaptive_sampling_pilot import GT, metrics
from kts_experiment import kts

ROOT=Path(__file__).parent
VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
TIMES=np.arange(3,134)


def crop_features():
    cap=cv2.VideoCapture(str(VIDEO))
    images=[]
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,int(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame {t} missing')
        # The object-centric pan interior is in the left caption-free area.
        rgb=cv2.cvtColor(frame[35:245,85:330],cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
    cap.release()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inputs=processor(images=images[i:i+16],return_tensors='pt')
            vec=model.get_image_features(**inputs)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    return np.concatenate(features).astype(np.float64)


def state_scores(features):
    score=np.zeros(len(features))
    # Compare 3-second pre/post views, leaving out the boundary frame.
    for i in range(3,len(features)-3):
        pre=features[i-3:i].mean(axis=0)
        post=features[i+1:i+4].mean(axis=0)
        score[i]=max(0.,1.-float(pre@post/(np.linalg.norm(pre)*np.linalg.norm(post))))
    return score


def top_peaks(times,score,n=20,gap=3):
    local=[i for i in range(1,len(score)-1) if score[i]>=score[i-1] and score[i]>=score[i+1]]
    chosen=[]
    for i in sorted(local,key=lambda i:-score[i]):
        t=float(times[i])
        if all(abs(t-c[0])>=gap for c in chosen):chosen.append((t,float(score[i])))
        if len(chosen)==n:break
    return chosen


def kts_ranked(features):
    times=[int(TIMES[i]) for i in kts(features,20)]
    ranked=[]
    for t in times:
        i=t-int(TIMES[0]);a=max(0,i-2);b=min(len(features)-1,i+2)
        score=max(0.,1.-float(features[a]@features[b]))
        ranked.append((float(t),score))
    return sorted(ranked,key=lambda x:-x[1])


def fused_ranked(streams):
    # Reciprocal ranks make heterogeneous signals comparable without
    # choosing weights using the video's labels. Nearby proposals vote for
    # one temporal cluster; consensus receives a small fixed bonus.
    pool=[]
    for source,ranked in streams.items():
        for rank,(t,raw) in enumerate(ranked,1):
            pool.append({'t':float(t),'source':source,'rank':rank,
                         'weight':1./(rank+2),'raw':float(raw)})
    pool.sort(key=lambda x:x['t'])
    clusters=[]
    for item in pool:
        if clusters and item['t']-clusters[-1][-1]['t']<=2:
            clusters[-1].append(item)
        else:clusters.append([item])
    scored=[]
    for items in clusters:
        by_source={}
        for item in items:
            s=item['source']
            if s not in by_source or item['weight']>by_source[s]['weight']:
                by_source[s]=item
        votes=list(by_source.values())
        value=max(v['weight'] for v in votes)+0.4*sum(v['weight'] for v in votes)
        t=sum(v['t']*v['weight'] for v in votes)/sum(v['weight'] for v in votes)
        scored.append({'t_s':round(t,2),'fusion_score':value,
                       'sources':sorted(by_source),'items':votes})
    return sorted(scored,key=lambda x:-x['fusion_score'])


def choose(ranked,n,gap=3):
    selected=[]
    for item in ranked:
        if all(abs(item['t_s']-v['t_s'])>=gap for v in selected):
            selected.append(item)
        if len(selected)==n:break
    return sorted(selected,key=lambda x:x['t_s'])


def conservative_expand(base,streams,n,gap=3):
    # Keep the established 12 KTS boundaries and spend any extra budget on
    # novel motion / object-appearance proposals. This preserves the baseline.
    selected=[{'t_s':float(t),'sources':['kts']} for t in base]
    extras=[]
    for source in ['motion','object_appearance']:
        for rank,(t,raw) in enumerate(streams[source],1):
            extras.append((1./(rank+2),float(t),source))
    for _,t,source in sorted(extras,key=lambda x:-x[0]):
        if all(abs(t-v['t_s'])>=gap for v in selected):
            selected.append({'t_s':t,'sources':[source]})
        if len(selected)==n:break
    return sorted(selected,key=lambda x:x['t_s'])


def main():
    all_features=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
    cache=ROOT/'object_crop_clip_1fps.npy'
    if cache.exists():
        state_features=np.load(cache).astype(np.float64)
    else:
        state_features=crop_features()
        np.save(cache,state_features)
    state=state_scores(state_features)
    flow=json.loads((ROOT/'flow_boundary_results.json').read_text(encoding='utf-8'))
    flow_signal=flow['signal']
    flow_t=np.array([x['t_s'] for x in flow_signal])
    flow_s=np.array([x['score'] for x in flow_signal])
    streams={'kts':kts_ranked(all_features),
             'motion':top_peaks(flow_t,flow_s),
             'object_appearance':top_peaks(TIMES,state)}
    ranked=fused_ranked(streams)
    result={'video':str(VIDEO),'ground_truth_action_onsets_s':GT,
            'selection_used_ground_truth':False,
            'method':'fixed reciprocal-rank fusion of KTS, motion peaks, and pan-interior pre/post CLIP appearance; no trained OSC detector or VLM verification',
            'streams':{k:[{'t_s':t,'raw_score':s} for t,s in v] for k,v in streams.items()},
            'ranked_clusters':ranked,'conditions':{}}
    for n in [12,16,20]:
        selected=choose(ranked,n)
        pred=[v['t_s'] for v in selected]
        result['conditions'][str(n)]={'candidates_s':pred,
            'selected_clusters':selected,**metrics(pred)}
    kts12=[int(TIMES[i]) for i in kts(all_features,12)]
    result['conservative_expansion']={}
    for n in [16,20]:
        selected=conservative_expand(kts12,streams,n)
        pred=[v['t_s'] for v in selected]
        result['conservative_expansion'][str(n)]={'candidates_s':pred,
            'selected':selected,**metrics(pred)}
    for n in [12,16,20]:
        pred=[int(TIMES[i]) for i in kts(all_features,n)]
        result[f'kts_{n}']={'candidates_s':pred,**metrics(pred)}
    result['state_only']={}
    for n in [12,20]:
        pred=sorted(t for t,_ in streams['object_appearance'][:n])
        result['state_only'][str(n)]={'candidates_s':pred,**metrics(pred)}
    (ROOT/'fusion_boundary_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n,c in result['conditions'].items():print('fusion',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n in [12,16,20]:
        c=result[f'kts_{n}'];print('kts',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n,c in result['conservative_expansion'].items():
        print('conservative',n,c['matched'],c['missed_gt'],c['candidates_s'])
    for n,c in result['state_only'].items():
        print('state only',n,c['matched'],c['missed_gt'],c['candidates_s'])


if __name__=='__main__':main()
~~~~

</details>

### work/hoi_mask_review.py

SHA-256: `f18b41f7f64bcafe9ae258a320df134ff1a8eac1e536ba7a9c029839436d3095`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
from hoi_proxy_pilot import VIDEO,border_connected_skin,load_frames

times=[10,20,30,40,50,60,70,80,90,100,110,120]
cap=cv2.VideoCapture(str(VIDEO))
background=np.median(np.stack(load_frames()),axis=0).astype(np.uint8)
thumbs=[]
for t in times:
    cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
    ok,frame=cap.read()
    if not ok:continue
    crop=frame[:352,:340].copy()
    mask=border_connected_skin(crop,background).astype(bool)
    overlay=crop.copy()
    overlay[mask]=(0.4*overlay[mask]+0.6*np.array([0,255,0])).astype(np.uint8)
    rgb=cv2.cvtColor(overlay,cv2.COLOR_BGR2RGB)
    thumbs.append((t,Image.fromarray(rgb).resize((340,352))))
cap.release()
sheet=Image.new('RGB',(1360,((len(thumbs)+3)//4)*375),'white')
d=ImageDraw.Draw(sheet)
for i,(t,im) in enumerate(thumbs):
    x=(i%4)*340;y=(i//4)*375
    sheet.paste(im,(x,y));d.text((x+5,y+353),f'{t//60:02d}:{t%60:02d}',fill='black')
sheet.save(Path(__file__).parent/'hoi_proxy_skin_review.jpg',quality=90)
~~~~

</details>

### work/hoi_proxy_pilot.py

SHA-256: `fb9055cbb75a867488454e40a30be8de956ae54930486d30016e4f40826398ae`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Training-free interaction proxy on caption-free cooking pixels.

This is an HOI-inspired pilot, NOT the pretrained HOI detector or sparse-label
training method of Sayed et al. All candidate selection is label-free. The
border-connected skin mask is filtered by temporal-median background change.
"""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT=Path(__file__).parent
TIMES=np.arange(3,134)
GT=[14,24,39,46,52,57,70,78,83,88,104]
ROI=(slice(15,300),slice(45,335))

def load_frames():
    cap=cv2.VideoCapture(str(VIDEO))
    images=[]
    for t in TIMES:
        cap.set(cv2.CAP_PROP_POS_MSEC,float(t*1000))
        ok,frame=cap.read()
        if not ok:raise RuntimeError(f'frame {t} unavailable')
        # Original right-side captions and bottom-right timer lie outside this crop.
        images.append(frame[:352,:340].copy())
    cap.release()
    return images

def border_connected_skin(frame,background):
    ycc=cv2.cvtColor(frame,cv2.COLOR_BGR2YCrCb)
    cr=ycc[:,:,1];cb=ycc[:,:,2]
    color=(cr>=135)&(cr<=180)&(cb>=85)&(cb<=135)
    # The wooden countertop has skin-like color but is static. Reject pixels
    # close to their temporal median before looking for entering hands.
    changed=np.max(cv2.absdiff(frame,background),axis=2)>25
    raw=(color&changed).astype(np.uint8)
    raw=cv2.morphologyEx(raw,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    count,labels,stats,_=cv2.connectedComponentsWithStats(raw,8)
    h,w=raw.shape
    kept=np.zeros_like(raw)
    for i in range(1,count):
        x,y,bw,bh,area=stats[i]
        if area>=90 and (x<=2 or y<=2 or x+bw>=w-2 or y+bh>=h-2):
            kept[labels==i]=1
    return kept

def interaction_signal(images):
    background=np.median(np.stack(images),axis=0).astype(np.uint8)
    prev=None
    data=[]
    masks=[]
    for image in images:
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        mask=border_connected_skin(image,background)
        masks.append(mask)
        area=float(mask[ROI].mean())
        contact=float(area>0.003)
        if prev is None:
            hand_motion=pan_motion=0.0
        else:
            flow=cv2.calcOpticalFlowFarneback(prev,gray,None,0.5,3,15,3,5,1.2,0)
            mag=np.linalg.norm(flow,axis=2)
            sub=mag[ROI]
            hand=mask[ROI].astype(bool)
            hand_motion=float(np.mean(sub[hand])) if hand.any() else 0.0
            pan_motion=float(np.mean(np.clip(sub,0,20)))
        data.append([area,contact,hand_motion,pan_motion])
        prev=gray
    return np.asarray(data),masks

def score_signal(data):
    # Fixed robust normalization and smoothing; no GT used.
    area,contact,hand_motion,pan_motion=data.T
    def robust(x):
        return np.clip(x/(np.percentile(x,90)+1e-6),0,3)
    area_delta=np.abs(np.diff(area,prepend=area[0]))
    contact_delta=np.abs(np.diff(contact,prepend=contact[0]))
    hm=robust(hand_motion)
    pm=robust(pan_motion)
    score=1.3*robust(area_delta)+1.1*contact_delta+0.7*hm+1.0*pm
    score[:2]=0
    return score

def select(score,budget,min_gap=3):
    chosen=[]
    for i in np.argsort(score)[::-1]:
        t=int(TIMES[i])
        if all(abs(t-c)>=min_gap for c in chosen):chosen.append(t)
        if len(chosen)==budget:break
    return sorted(chosen)

def kts(features,budget,min_len=3):
    gram=features@features.T
    n=len(features)
    p=np.zeros((n+1,n+1),dtype=np.float64)
    p[1:,1:]=gram.cumsum(0).cumsum(1)
    def val(i,j):return (p[j,j]-p[i,j]-p[j,i]+p[i,i])/(j-i)
    m=budget+1
    dp=np.full((m+1,n+1),-np.inf);prev=np.full((m+1,n+1),-1,dtype=int)
    dp[0,0]=0
    for seg in range(1,m+1):
        for j in range(seg*min_len,n+1):
            values=[dp[seg-1,i]+val(i,j) for i in range((seg-1)*min_len,j-min_len+1)]
            a=int(np.argmax(values));i=(seg-1)*min_len+a
            dp[seg,j]=values[a];prev[seg,j]=i
    starts=[];j=n
    for seg in range(m,0,-1):
        i=int(prev[seg,j]);starts.append(i);j=i
    return sorted(int(TIMES[i]) for i in starts if i>0)

def evaluate(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    gs,ps,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in gs and p not in ps:
            gs.add(g);ps.add(p);matches.append({'gt_s':g,'candidate_s':p,'error_s':error})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'missed_gt_s':sorted(set(GT)-gs),'matches':sorted(matches,key=lambda x:x['gt_s'])}

def main():
    start=time.perf_counter()
    images=load_frames()
    data,masks=interaction_signal(images)
    signal=score_signal(data)
    proxy={str(n):select(signal,n) for n in [12,20]}
    # Same caption-free image pixels and 1-fps schedule for the KTS comparison.
    model=CLIPModel.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32',local_files_only=True)
    features=[]
    with torch.inference_mode():
        for i in range(0,len(images),16):
            inp=processor(images=[Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB)) for f in images[i:i+16]],return_tensors='pt')
            vec=model.get_image_features(**inp)
            if hasattr(vec,'pooler_output'):vec=vec.pooler_output
            features.append(torch.nn.functional.normalize(vec,dim=-1).cpu().numpy())
    features=np.concatenate(features).astype(np.float64)
    np.save(OUT/'hoi_proxy_features.npy',features)
    result={'video':str(VIDEO),'duration_s':137.28,'input':'1 fps, seconds 3..133, crop x=0:340 y=0:352',
            'method':'temporal-median foreground-filtered border-connected skin + optical flow interaction proxy; not a trained HOI detector',
            'candidate_selection_used_ground_truth':False,
            'ground_truth_action_onsets_s':GT,'runtime_s':round(time.perf_counter()-start,2),'conditions':{},
            'signal_per_second':{str(int(t)):{'hand_area':float(v[0]),'contact_proxy':int(v[1]),
                                       'hand_motion':float(v[2]),'pan_motion':float(v[3]),'score':float(s)}
                                 for t,v,s in zip(TIMES,data,signal)}}
    for n in [12,20]:
        h=proxy[str(n)];k=kts(features,n)
        result['conditions'][str(n)]={'interaction_proxy':{'candidates_s':h,**evaluate(h)},
                                      'kts_same_input':{'candidates_s':k,**evaluate(k)}}
    (OUT/'hoi_proxy_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for n in [12,20]:
        c=result['conditions'][str(n)]
        print(n,'HOI proxy',c['interaction_proxy']['matched'],c['interaction_proxy']['candidates_s'],
              'KTS',c['kts_same_input']['matched'],c['kts_same_input']['candidates_s'])
    print('runtime',result['runtime_s'])

if __name__=='__main__':main()
~~~~

</details>

### work/inspect_labeled_videos.py

SHA-256: `8741f5aa4f1f6c891ffaca41cb481668d39a1393b943e088602260c7a309229f`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
from PIL import Image, ImageDraw

ROOT=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video')
videos=[next(p.parent.glob('*.mp4')) for p in ROOT.rglob('labels*.csv')]
sheet=Image.new('RGB',(1200,len(videos)*250),'white')
d=ImageDraw.Draw(sheet)
for row,video in enumerate(videos):
    cap=cv2.VideoCapture(str(video))
    duration=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
    for col,frac in enumerate((.1,.5,.9)):
        t=duration*frac
        cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
        ok,frame=cap.read()
        if not ok: continue
        h,w=frame.shape[:2]
        frame=cv2.cvtColor(cv2.resize(frame,(380,214)),cv2.COLOR_BGR2RGB)
        x,y=col*400,row*250
        sheet.paste(Image.fromarray(frame),(x,y))
        d.text((x+3,y+218),f'{video.parent.name[:24]} {t:.1f}s',fill='black')
    cap.release()
sheet.save(Path(__file__).parent/'labeled_video_contact.jpg',quality=90)
~~~~

</details>

### work/kts_experiment.py

SHA-256: `6b131d7dde723d763821c2fc970bf09c118b8c788442f48492cc51516f1ab138`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-excluded CLIP/KTS boundary proposal experiment for one local cooking video."""
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

VIDEO = Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4')
OUT = Path(__file__).parent
MODEL = 'openai/clip-vit-base-patch32'
# Prespecified visible action onsets from the user's ranges. Passive cooking starts excluded.
GT = [14, 24, 39, 46, 52, 57, 70, 78, 83, 88, 104]

def frames():
    cap = cv2.VideoCapture(str(VIDEO))
    images, seconds = [], []
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
    # Exclude the title card at the end; the cooking view continues through 133 s.
    for t in range(3, min(int(duration), 134)):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        # Pan and food only: removes right-side subtitles and bottom timer.
        rgb = cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)
        images.append(Image.fromarray(rgb))
        seconds.append(t)
    cap.release()
    return images, seconds

def kts(features, n_boundaries, min_length=3):
    # Linear kernel on unit-normalized CLIP visual embeddings.
    gram = features @ features.T
    n = len(features)
    prefix = np.zeros((n+1,n+1), dtype=np.float64)
    prefix[1:,1:] = gram.cumsum(axis=0).cumsum(axis=1)
    def score(i,j):
        return (prefix[j,j]-prefix[i,j]-prefix[j,i]+prefix[i,i])/(j-i)
    m = n_boundaries + 1
    dp = np.full((m+1,n+1), -np.inf)
    back = np.full((m+1,n+1), -1, dtype=int)
    dp[0,0] = 0
    for s in range(1,m+1):
        for j in range(s*min_length,n+1):
            best = -np.inf
            arg = -1
            for i in range((s-1)*min_length,j-min_length+1):
                value = dp[s-1,i]+score(i,j)
                if value > best:
                    best,arg = value,i
            dp[s,j],back[s,j] = best,arg
    starts=[]
    j=n
    for s in range(m,0,-1):
        i=back[s,j]
        starts.append(i)
        j=i
    return sorted(starts[:-1])[1:] if starts[-1] != 0 else sorted(x for x in starts if x>0)

def metrics(pred, tol=3):
    # Maximum-cardinality greedy matching for equal tolerance windows.
    edges = sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p);matches.append({'gt':g,'candidate':p,'error_s':error})
    return {'recall':len(matches)/len(GT),'matched':len(matches),'total_gt':len(GT),
            'median_error_s':float(np.median([x['error_s'] for x in matches])) if matches else None,
            'matches':sorted(matches,key=lambda x:x['gt']),'missed_gt':sorted(set(GT)-used_g)}

def main():
    start=time.perf_counter()
    images,seconds=frames()
    processor=CLIPProcessor.from_pretrained(MODEL, local_files_only=True)
    model=CLIPModel.from_pretrained(MODEL, local_files_only=True).eval()
    batch_size=16
    feats=[]
    with torch.inference_mode():
        for i in range(0,len(images),batch_size):
            inputs=processor(images=images[i:i+batch_size], return_tensors='pt')
            f=model.get_image_features(**inputs)
            if hasattr(f,'pooler_output'):
                f=f.pooler_output
            f=torch.nn.functional.normalize(f,dim=-1)
            feats.append(f.cpu().numpy())
    arr=np.concatenate(feats).astype(np.float64)
    np.save(OUT/'clip_masked_1fps.npy',arr)
    results={'video':str(VIDEO),'duration_s':137.28,'sampling':f'1 fps {seconds[0]}..{seconds[-1]} s, crop x=40:350 y=10:260',
             'model':MODEL,'ground_truth_action_onsets_s':GT,'runtime_s':None,'conditions':{}}
    for budget in (12,20):
        idx=kts(arr,budget)
        pred=[seconds[i] for i in idx]
        results['conditions'][f'kts_{budget}']={'candidates_s':pred,**metrics(pred)}
        uniform=np.linspace(seconds[0],seconds[-1],budget+2)[1:-1]
        upred=[int(round(x)) for x in uniform]
        results['conditions'][f'uniform_{budget}']={'candidates_s':upred,**metrics(upred)}
    results['runtime_s']=round(time.perf_counter()-start,2)
    (OUT/'kts_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
~~~~

</details>

### work/labeled_s1_benchmark.py

SHA-256: `dacd95ffc332d0028fb4d9914fb44daa22a528af3c1b9f09c6af5866ed1ea364`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""S1 change-point benchmark on locally labeled cooking videos.

The label CSV is opened only after all candidate lists have been generated.
Labels are provisional; this is an exploratory, not held-out, benchmark.
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
OUT = Path(__file__).resolve().parent / "labeled_s1_benchmark.json"
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
SIZE = (320, 180)
ROI = (26, 14, 275, 169)  # common central cooking area, fixed for all videos
RATES_PER_MIN = (2, 4, 8)


def ranked_peaks(times, score, gap=3.0):
    inds = [i for i in range(1, len(score) - 1)
            if score[i] >= score[i - 1] and score[i] >= score[i + 1]]
    ordered = sorted(inds, key=lambda i: (-score[i], times[i]))
    selected = []
    for i in ordered:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def peak_score(energy, frames_per_second):
    onset = np.zeros_like(energy)
    span = max(1, round(frames_per_second))
    for i in range(1, len(energy)):
        onset[i] = max(0., energy[i] - np.median(energy[max(0, i - span):i]))
    return (0.5 * energy / (np.percentile(energy, 90) + 1e-9)
            + 0.5 * onset / (np.percentile(onset, 90) + 1e-9))


def diff_energy(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def flow_energy(a, b):
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    magnitude = cv2.magnitude(flow[:, :, 0], flow[:, :, 1])
    patches = [float(np.percentile(p, 90)) for row in np.array_split(magnitude, 4, axis=0)
               for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(patches)[-4:]))


def decode_and_compute(video):
    args = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
            "-i", str(video), "-an", "-sn", "-vf", "fps=4,scale=320:180",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    frame_bytes = SIZE[0] * SIZE[1] * 3
    times4, gray1, images1 = [], [], []
    fast4, flow4 = [], []
    prev4 = prev_flow = None
    t0 = time.perf_counter()
    i = 0
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError(f"partial frame from ffmpeg: {len(buf)} bytes")
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        x1, y1, x2, y2 = ROI
        crop = frame[y1:y2, x1:x2]
        gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3), 0)
        small = cv2.resize(gray, (128, 80))
        fast4.append(diff_energy(gray, prev4) if prev4 is not None else 0.)
        flow4.append(flow_energy(small, prev_flow) if prev_flow is not None else 0.)
        times4.append(i / 4.)
        if i % 4 == 0:
            gray1.append(gray)
            images1.append(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
        prev4, prev_flow = gray, small
        i += 1
    stderr = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(stderr)
    decode_s = time.perf_counter() - t0
    fast1 = np.zeros(len(gray1))
    for j in range(1, len(gray1)):
        fast1[j] = diff_energy(gray1[j], gray1[j-1])
    return np.asarray(times4), np.asarray(fast4), np.asarray(flow4), fast1, images1, decode_s


def clip_features(images, processor, model):
    t0 = time.perf_counter()
    chunks = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for i in range(0, len(images), 16):
            batch = processor(images=images[i:i+16], return_tensors="pt")
            batch = {k: v.to("cuda") for k, v in batch.items()}
            feature = model.get_image_features(**batch)
            if hasattr(feature, "pooler_output"):
                feature = feature.pooler_output
            feature = torch.nn.functional.normalize(feature.float(), dim=-1)
            chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    return np.concatenate(chunks).astype(np.float64), time.perf_counter() - t0


def kts_boundaries(features, k, min_len=3):
    n = len(features)
    gram = features @ features.T
    prefix = np.zeros((n + 1, n + 1), np.float64)
    prefix[1:, 1:] = gram.cumsum(axis=0).cumsum(axis=1)
    # Segment cohesion for every i<j.
    cohesion = np.zeros((n + 1, n + 1), np.float64)
    for j in range(min_len, n + 1):
        ii = np.arange(0, j - min_len + 1)
        cohesion[ii, j] = (prefix[j, j] - prefix[ii, j] - prefix[j, ii] + prefix[ii, ii]) / (j - ii)
    dp = np.full((k + 2, n + 1), -np.inf)
    back = np.full((k + 2, n + 1), -1, np.int32)
    dp[0, 0] = 0.
    for segment in range(1, k + 2):
        for j in range(segment * min_len, n + 1):
            ii = np.arange((segment - 1) * min_len, j - min_len + 1)
            values = dp[segment - 1, ii] + cohesion[ii, j]
            best = int(np.argmax(values))
            dp[segment, j] = values[best]
            back[segment, j] = ii[best]
    j, result = n, []
    for segment in range(k + 1, 0, -1):
        j = int(back[segment, j])
        if j > 0:
            result.append(float(j))
    if len(result) != k:
        raise RuntimeError(f"KTS expected {k}, got {len(result)}")
    return sorted(result)


def match(boundaries, candidates, tolerance):
    gt = tuple(sorted(boundaries))
    pred = tuple(sorted(candidates))
    @lru_cache(None)
    def solve(i, j):
        if i == len(gt) or j == len(pred):
            return (0, 0., ())
        options = [solve(i + 1, j), solve(i, j + 1)]
        err = abs(gt[i] - pred[j])
        if err <= tolerance:
            count, total, pairs = solve(i + 1, j + 1)
            options.append((count + 1, total + err, ((gt[i], pred[j], err),) + pairs))
        return max(options, key=lambda x: (x[0], -x[1]))
    count, err, pairs = solve(0, 0)
    return {"found": count, "total": len(gt), "recall": count / len(gt),
            "mean_error_s": err / count if count else None,
            "missed_s": [g for g in gt if g not in {p[0] for p in pairs}],
            "matches": [{"label_boundary_s": a, "candidate_s": b, "error_s": e}
                        for a, b, e in pairs]}


def main():
    label_files = sorted(ROOT.rglob("labels*.csv"))
    assert len(label_files) == 4, [str(x) for x in label_files]
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True)
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True).eval().to("cuda")
    result = {"design": {"fps_diff_flow": 4, "fps_clip_kts": 1,
              "roi_xyxy_after_320x180_resize": ROI,
              "rates_candidates_per_min": RATES_PER_MIN,
              "min_candidate_gap_s": 3, "kts_min_segment_s": 3,
              "tolerances_s": (1, 3, 5), "labels_used_for_candidate_selection": False},
              "videos": []}
    for label_file in label_files:
        video, = label_file.parent.glob("*.mp4")
        print("Processing", video.name, flush=True)
        times4, fast4, flow4, fast1, images1, decode_s = decode_and_compute(video)
        features, clip_s = clip_features(images1, processor, model)
        duration = len(times4) / 4
        times1 = np.arange(len(fast1), dtype=float)
        ranks = {
            "frame_difference_4fps": (times4, ranked_peaks(times4, peak_score(fast4, 4))),
            "frame_difference_1fps": (times1, ranked_peaks(times1, peak_score(fast1, 1))),
            "optical_flow_4fps": (times4, ranked_peaks(times4, peak_score(flow4, 4))),
        }
        # The labels are deliberately read after all signal/ranking computation.
        rows = list(csv.DictReader(label_file.open(encoding="utf-8-sig", newline="")))
        boundaries = [float(row["start_s"]) for row in rows[1:]]
        block = {"video": video.name, "label_file": label_file.name,
                 "duration_s": duration, "label_boundary_s": boundaries,
                 "label_count": len(rows), "frames_4fps": len(times4),
                 "runtime_decode_and_motion_s": decode_s,
                 "runtime_clip_features_s_excluding_load": clip_s,
                 "by_budget": {}}
        for rate in RATES_PER_MIN:
            k = round(rate * duration / 60)
            condition = {}
            for name, (times, rank) in ranks.items():
                if len(rank) < k:
                    raise RuntimeError(f"{video.name} {name}: {len(rank)} peaks < {k}")
                condition[name] = sorted(round(float(times[i]), 3) for i in rank[:k])
            t0 = time.perf_counter()
            condition["clip_kts_1fps"] = kts_boundaries(features, k)
            kts_s = time.perf_counter() - t0
            condition["uniform"] = [round(float(x), 3) for x in np.linspace(0, duration, k + 2)[1:-1]]
            block["by_budget"][str(rate)] = {"candidate_count": k, "kts_compute_s": kts_s,
                "methods": {name: {"candidates_s": candidates,
                                  "metrics": {str(tol): match(boundaries, candidates, tol)
                                              for tol in (1, 3, 5)}}
                            for name, candidates in condition.items()}}
        result["videos"].append(block)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Done", video.name, "labels", len(boundaries), "seconds", round(duration, 1), flush=True)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
~~~~

</details>

### work/local_similarity_boundary_pilot.py

SHA-256: `9f1834ae98bf8f0f2b6ab9dfae6f2b76f873278491ade4bc6e95ccdd58ae9eeb`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Training-free local self-similarity boundary proxy inspired by UBoCo/DDM.

This is not a reproduction of UBoCo's trained encoder or DDM-Net.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from labeled_s1_benchmark import ROOT, FFMPEG, ROI, match, ranked_peaks

OUT = Path(__file__).resolve().parent / "local_similarity_boundary_results.json"
BASE = json.loads((Path(__file__).resolve().parent / "labeled_s1_benchmark.json").read_text(encoding="utf-8"))


def frames_1fps(video):
    cmd = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(video), "-an", "-sn", "-vf", "fps=1,scale=320:180",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    frames = []
    t0 = time.perf_counter()
    size = 320 * 180 * 3
    while True:
        raw = process.stdout.read(size)
        if not raw:
            break
        if len(raw) != size:
            process.kill()
            raise RuntimeError("partial ffmpeg frame")
        frame = np.frombuffer(raw, np.uint8).reshape(180, 320, 3)
        x1, y1, x2, y2 = ROI
        rgb = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)
        frames.append(Image.fromarray(rgb))
    error = process.stderr.read().decode("utf-8", errors="replace")
    if process.wait() != 0:
        raise RuntimeError(error)
    return frames, time.perf_counter() - t0


def features_for(images, processor, model):
    t0 = time.perf_counter()
    chunks = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for i in range(0, len(images), 16):
            inputs = processor(images=images[i:i+16], return_tensors="pt")
            inputs = {name: value.to("cuda") for name, value in inputs.items()}
            feature = model.get_image_features(**inputs)
            if hasattr(feature, "pooler_output"):
                feature = feature.pooler_output
            feature = torch.nn.functional.normalize(feature.float(), dim=-1)
            chunks.append(feature.cpu().numpy())
    torch.cuda.synchronize()
    return np.concatenate(chunks).astype(np.float64), time.perf_counter() - t0


def window_score(sim, width):
    n = len(sim)
    values = np.zeros(n)
    for t in range(width, n - width):
        left = sim[t-width:t, t-width:t]
        right = sim[t:t+width, t:t+width]
        # Exclude the identity diagonal when measuring same-side cohesion.
        same_left = (left.sum() - np.trace(left)) / (width * (width - 1))
        same_right = (right.sum() - np.trace(right)) / (width * (width - 1))
        cross = sim[t-width:t, t:t+width].mean()
        values[t] = max(0., (same_left + same_right) / 2 - cross)
    return values


def main():
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True)
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32", local_files_only=True).eval().to("cuda")
    result = {"method": "local within-side minus cross-side CLIP similarity at 3s and 8s; training-free proxy, not UBoCo/DDM-Net implementation",
              "label_used_for_candidate_selection": False, "fps": 1,
              "crop": list(ROI), "min_gap_s": 3, "videos": []}
    for baseline in BASE["videos"]:
        video = ROOT / baseline["video"].removesuffix(".mp4") / baseline["video"]
        print("Processing", video.name, flush=True)
        images, decode_s = frames_1fps(video)
        features, feature_s = features_for(images, processor, model)
        sim = features @ features.T
        components = [window_score(sim, w) for w in (3, 8)]
        # Fixed equal-weight multiscale aggregation; no labels used.
        score = sum(c / (np.percentile(c[c > 0], 90) + 1e-9) for c in components) / 2
        times = np.arange(len(score), dtype=float)
        ranked = ranked_peaks(times, score, gap=3)
        block = {"video": video.name, "frames": len(images),
                 "decode_s": decode_s, "feature_s_excluding_load": feature_s,
                 "by_budget": {}}
        for rate in (2, 4, 8):
            k = baseline["by_budget"][str(rate)]["candidate_count"]
            candidates = sorted(float(times[i]) for i in ranked[:k])
            block["by_budget"][str(rate)] = {
                "candidate_count": k, "candidates_s": candidates,
                "metrics": {str(tol): match(baseline["label_boundary_s"], candidates, tol)
                            for tol in (1, 3, 5)}}
        result["videos"].append(block)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Done", video.name, flush=True)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
~~~~

</details>

### work/make_contact.py

SHA-256: `46a13df3c99b8dbb6a3ce442a6378c652a3c775b4104868b5508da65479708de`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
from PIL import Image, ImageDraw

src = r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4'
out = Path(__file__).parent
cap = cv2.VideoCapture(src)
times = list(range(5, 134, 5))
thumbs = []
for t in times:
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, frame = cap.read()
    if not ok:
        continue
    # Keep only the cooking area. Right-side captions and the lower timer are excluded.
    crop = cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)
    im = Image.fromarray(crop).resize((300, 242))
    thumbs.append((t, im))
sheet = Image.new('RGB', (1200, ((len(thumbs)+3)//4)*264), 'white')
draw = ImageDraw.Draw(sheet)
for j, (t, im) in enumerate(thumbs):
    x = (j%4)*300
    y = (j//4)*264
    sheet.paste(im, (x,y))
    draw.text((x+5,y+243), f'{t//60:02d}:{t%60:02d}', fill='black')
sheet.save(out/'contact_masked.jpg', quality=90)
print(out/'contact_masked.jpg')
~~~~

</details>

### work/make_fast_diff_semantic_check.py

SHA-256: `f651d0063ab01805b44b89b9028d54ae9c733bde2fc822894cfc32d2c09cc7a2`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO=r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
PAIRS=[(18,19.2),(23,23.04),(40,39.36),(47,46.56),(53,52.08),
       (58,57.36),(71,71.04),(79,78.48),(84,83.52),(93,92.64),(104,104.4)]
OUT=Path("outputs")
cap=cv2.VideoCapture(VIDEO);fps=cap.get(cv2.CAP_PROP_FPS)
font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf",16)
for page in range(2):
    rows=PAIRS[page*6:(page+1)*6]
    sheet=Image.new("RGB",(310*4,280*len(rows)),"white");draw=ImageDraw.Draw(sheet)
    for ri,(target,t) in enumerate(rows):
        for ci,dt in enumerate([-.5,0,.5,1]):
            tt=t+dt;cap.set(cv2.CAP_PROP_POS_FRAMES,round(tt*fps))
            ok,frame=cap.read()
            if not ok:raise RuntimeError(tt)
            crop=frame[10:260,40:350];x,y=ci*310,ri*280
            sheet.paste(Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)),(x,y+30))
            draw.text((x+4,y+4),f"target {target}s / {tt:.2f}s",fill="black",font=font)
    sheet.save(OUT/f"fast_diff_semantic_evidence_{page+1}.jpg",quality=94)
cap.release()
~~~~

</details>

### work/make_flow20_semantic_check.py

SHA-256: `772714a2c21e71645e695052c75b3fad9ceee874c5241e28dd901522d818cb8c`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
PAIRS = [(18,17.76),(23,23.28),(40,39.84),(47,48.72),(53,52.08),
         (58,57.36),(71,70.8),(79,78.72),(84,83.52),(93,92.88),(104,103.92)]
OUT = Path("work/semantic_sheets")
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)
for page in range(2):
    rows = PAIRS[page*6:(page+1)*6]
    sheet = Image.new("RGB", (310*4, 280*len(rows)), "white")
    draw = ImageDraw.Draw(sheet)
    for ri, (target,t) in enumerate(rows):
        for ci,dt in enumerate([-.5,0,.5,1]):
            tt=t+dt
            cap.set(cv2.CAP_PROP_POS_FRAMES,round(tt*fps))
            ok,fr=cap.read()
            if not ok: raise RuntimeError(tt)
            crop=fr[10:260,40:350]
            x,y=ci*310,ri*280
            sheet.paste(Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)),(x,y+30))
            draw.text((x+4,y+4),f"target {target}s / {tt:.2f}s",fill="black",font=font)
    sheet.save(OUT/f"flow20_check_{page+1}.jpg",quality=94)
cap.release()
~~~~

</details>

### work/make_fusion_review.py

SHA-256: `89c5571245668acc4207389364e76a37f518c0a750c50b3f29bd0ecb98a4b796`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free four-frame contact sheets for qualitative clip review."""
import json
from pathlib import Path

import cv2
from PIL import Image,ImageDraw

ROOT=Path(__file__).parent
VIDEO=r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4'
d=json.loads((ROOT/'fusion_boundary_results.json').read_text(encoding='utf8'))
times=d['conditions']['20']['candidates_s']
cap=cv2.VideoCapture(VIDEO)
for sheet_num in range(4):
    group=times[sheet_num*5:(sheet_num+1)*5]
    sheet=Image.new('RGB',(1240,5*286),'white')
    draw=ImageDraw.Draw(sheet)
    for row,t in enumerate(group):
        draw.text((5,row*286+3),f'Candidate {sheet_num*5+row+1}: {t:.2f}s',fill='black')
        for col,offset in enumerate([-1.,-.25,.5,1.25]):
            sample=max(0,t+offset)
            cap.set(cv2.CAP_PROP_POS_MSEC,sample*1000)
            ok,frame=cap.read()
            if not ok:continue
            crop=frame[10:260,40:350]
            rgb=cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)
            im=Image.fromarray(rgb)
            sheet.paste(im,(col*310,row*286+20))
            draw.text((col*310+4,row*286+271),f'{sample:.2f}s',fill='black')
    sheet.save(ROOT/f'fusion_review_{sheet_num+1}.jpg',quality=90)
cap.release()
~~~~

</details>

### work/make_semantic_audit_sheets.py

SHA-256: `337774e5b156d46c0a2be242c742e1ac5d37124570edf3877e8b227c7cc8f7ac`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont


VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT = Path("work/semantic_sheets")
OUT.mkdir(parents=True, exist_ok=True)
CANDIDATES = [13, 24, 30, 40, 47, 50, 58, 71, 75, 79, 82, 87, 93, 103, 105, 106, 111, 112, 124, 128]
OFFSETS = [-2, -1, 0, 1, 2]
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)


def frame_at(t):
    cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps))
    ok, frame = cap.read()
    if not ok:
        raise RuntimeError(t)
    crop = frame[10:260, 40:350]
    return Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))


for page in range(0, len(CANDIDATES), 4):
    sheet = Image.new("RGB", (310 * len(OFFSETS), 280 * 4), "white")
    draw = ImageDraw.Draw(sheet)
    for row, candidate in enumerate(CANDIDATES[page : page + 4]):
        for col, offset in enumerate(OFFSETS):
            t = candidate + offset
            sheet.paste(frame_at(t), (310 * col, 280 * row + 30))
            draw.text((310 * col + 6, 280 * row + 4), f"candidate {candidate}s / frame {t}s", fill="black", font=font)
    sheet.save(OUT / f"sheet_{page // 4 + 1}.jpg", quality=94)

cap.release()
~~~~

</details>

### work/make_semantic_detail_sheets.py

SHA-256: `f45dc5bf4b51d7270e8f057f95e6095822a4e07e71791f4b12b2fd44ce6e91c6`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT = Path("work/semantic_sheets")
OUT.mkdir(parents=True, exist_ok=True)
RANGES = [(12, 24, .5), (28, 33, .5), (45, 58, .5), (70, 95, 1), (102, 108, .5)]
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 17)

for idx, (start, stop, step) in enumerate(RANGES, 1):
    times = [start + k * step for k in range(int(round((stop - start) / step)) + 1)]
    columns = 5
    rows = (len(times) + columns - 1) // columns
    sheet = Image.new("RGB", (310 * columns, 278 * rows), "white")
    draw = ImageDraw.Draw(sheet)
    for i, t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps))
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        crop = frame[10:260, 40:350]
        x, y = i % columns * 310, i // columns * 278
        sheet.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (x, y + 28))
        draw.text((x + 5, y + 3), f"{t:.1f}s", fill="black", font=font)
    sheet.save(OUT / f"detail_{idx}.jpg", quality=95)
cap.release()
~~~~

</details>

### work/make_short_action_rescue_evidence.py

SHA-256: `1fc84d8019db622dd1d7eacee0efc54077c9ebb06f12ba5c5d59f311f5277757`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT = Path("outputs")
WINDOWS = {
    "oil_17_52": [16.5 + .25 * i for i in range(11)],
    "pepper_83_28": [82.5 + .25 * i for i in range(11)],
    "first_pepper_missed": [52.0 + .25 * i for i in range(13)],
}
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)
for name, times in WINDOWS.items():
    columns = 5
    rows = (len(times) + columns - 1) // columns
    sheet = Image.new("RGB", (310 * columns, 278 * rows), "white")
    draw = ImageDraw.Draw(sheet)
    for i, t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps))
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        crop = frame[10:260, 40:350]
        x, y = (i % columns) * 310, (i // columns) * 278
        sheet.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (x, y + 28))
        draw.text((x + 5, y + 3), f"{t:.2f}s", fill="black", font=font)
    sheet.save(OUT / f"short_action_{name}.jpg", quality=94)
cap.release()
~~~~

</details>

### work/measure_semantic_experiment_cost.py

SHA-256: `b89aa6eff0445ea0448c947959f9fbeb54ce1312c7509edcd520233c4ed49905`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import json
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outputs"))
from boundary_eval import kts

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"

decode_times = []
for _ in range(3):
    cap = cv2.VideoCapture(VIDEO)
    start = time.perf_counter()
    for t in range(3, 134):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        _crop = frame[10:260, 40:350]
    decode_times.append(time.perf_counter() - start)
    cap.release()

kts_times = {}
for name, path in {
    "clip": ROOT / "work/clip_masked_1fps.npy",
    "dinov3_base": ROOT / "work/dinov3_base_masked_1fps.npy",
}.items():
    features = np.load(path).astype(np.float64)
    kts(features, 16)
    runs = []
    for _ in range(5):
        start = time.perf_counter()
        kts(features, 16)
        runs.append(time.perf_counter() - start)
    kts_times[name] = {
        "median_s": round(statistics.median(runs), 4),
        "min_s": round(min(runs), 4),
        "max_s": round(max(runs), 4),
        "runs": 5,
    }

result = {
    "decode_131_s": {
        "median_s": round(statistics.median(decode_times), 4),
        "min_s": round(min(decode_times), 4),
        "max_s": round(max(decode_times), 4),
        "runs": 3,
        "note": "OpenCV seek+read+crop, no PIL conversion or model preprocessing",
    },
    "kts_16_s": kts_times,
    "note": "Cached features; Python KTS implementation; CPU wall time",
}
(ROOT / "outputs/semantic_experiment_cost.json").write_text(
    json.dumps(result, indent=2), encoding="utf-8"
)
print(json.dumps(result, indent=2))
~~~~

</details>

### work/ordered_recipe_alignment_test.py

SHA-256: `fb0edc16fd7bf2ea70e21cc50fa7c83b09066e8c31245a467ed7d41039044dad`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free monotone CLIP/text alignment pilot for a generic steak recipe.

This tests the sequence-prior idea, not StepFormer or Drop-DTW reproduction.
No ground-truth timestamps are used to build prompts or fit the alignment.
"""
import json
from pathlib import Path

import numpy as np
import torch
from transformers import CLIPModel, CLIPTokenizerFast

from boundary_eval import GT, kts, metrics

ROOT = Path(__file__).parent
DATA = ROOT if (ROOT / "clip_masked_1fps.npy").exists() else ROOT.parent / "work"
MODEL = "openai/clip-vit-base-patch32"
TIMES = np.arange(3, 134)
FEATURES = np.load(DATA / "clip_masked_1fps.npy").astype(np.float64)

# Generic recipe vocabulary fixed independently of this video's timestamps.
# It does not encode this video's pan-flip, lid, or repeat-seasoning sequence.
STAGES = [
    ("pan", "a photo of an empty frying pan heating on a stove"),
    ("oil", "a photo of someone pouring cooking oil into a frying pan"),
    ("meat", "a photo of raw steak being placed in a frying pan"),
    ("season", "a photo of someone seasoning a steak in a frying pan"),
    ("sear", "a photo of steak searing in a frying pan"),
    ("turn", "a photo of someone turning a steak over in a frying pan"),
    ("second_side", "a photo of steak searing on its other side in a frying pan"),
    ("finish", "a photo of cooked steak being sliced with a knife"),
]


def text_features():
    tokenizer = CLIPTokenizerFast.from_pretrained(MODEL, local_files_only=True)
    model = CLIPModel.from_pretrained(MODEL, local_files_only=True).eval()
    tokens = tokenizer([prompt for _, prompt in STAGES], padding=True,
                       truncation=True, return_tensors="pt")
    with torch.inference_mode():
        features = model.get_text_features(**tokens)
        if hasattr(features, "pooler_output"):
            features = features.pooler_output
        features = torch.nn.functional.normalize(features, dim=-1)
    return features.cpu().numpy().astype(np.float64)


def align(scores, min_len=2):
    """Viterbi monotone path with every step present and minimum occupancy."""
    n, m = scores.shape
    prefix = np.vstack([np.zeros(m), np.cumsum(scores, axis=0)])
    dp = np.full((m+1, n+1), -np.inf)
    back = np.full((m+1, n+1), -1, dtype=int)
    dp[0, 0] = 0
    for stage in range(1, m+1):
        for end in range(stage*min_len, n-(m-stage)*min_len+1):
            best, best_start = -np.inf, -1
            for start in range((stage-1)*min_len, end-min_len+1):
                value = dp[stage-1, start]+prefix[end, stage-1]-prefix[start, stage-1]
                if value > best:
                    best, best_start = value, start
            dp[stage, end], back[stage, end] = best, best_start
    ends = [n]
    end = n
    for stage in range(m, 0, -1):
        end = int(back[stage, end])
        if end < 0:
            raise RuntimeError("alignment failed")
        ends.append(end)
    starts = sorted(ends)[1:-1]
    return [int(TIMES[i]) for i in starts]


def main():
    texts = text_features()
    raw = FEATURES @ texts.T
    # Center each prompt and each frame. This is prompt-relative evidence,
    # not a supervised probability or fitted duration distribution.
    centered = raw-raw.mean(axis=0, keepdims=True)
    centered /= raw.std(axis=0, keepdims=True)+1e-6
    scores = centered-centered.mean(axis=1, keepdims=True)
    pred = align(scores)
    kts_pred = [int(TIMES[i]) for i in kts(FEATURES, len(pred))]
    uniform = [float(t) for t in np.linspace(6, 131, len(pred))]
    result = {"video": "U84grB8u_-k.mp4", "method": "generic recipe text CLIP similarities + forced monotone Viterbi alignment; not StepFormer/Drop-DTW",
              "selection_used_ground_truth": False,
              "inputs": "cached 131 cropped CLIP image frames at 1fps, CLIP text prompts; no subtitle/audio/OCR",
              "vlm_calls": 0, "stages": STAGES,
              "ground_truth_action_onsets_s": GT,
              "boundaries_by_stage": [{"stage_starting": STAGES[j+1][0], "t_s": t}
                                      for j, t in enumerate(pred)],
              "ordered_alignment": {"candidates_s": pred, "plus_minus_3_s": metrics(pred),
                                    "plus_minus_1_s": metrics(pred, 1)},
              "kts_same_count": {"candidates_s": kts_pred, "plus_minus_3_s": metrics(kts_pred),
                                 "plus_minus_1_s": metrics(kts_pred, 1)},
              "uniform_same_count": {"candidates_s": uniform, "plus_minus_3_s": metrics(uniform),
                                     "plus_minus_1_s": metrics(uniform, 1)},
              "similarity_at_selected_s": [{"t_s": t, "stage_scores":
                                            {name: round(float(raw[t-3, j]), 4)
                                             for j, (name, _) in enumerate(STAGES)}}
                                           for t in pred]}
    (ROOT / "ordered_recipe_alignment_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for name in ["ordered_alignment", "kts_same_count", "uniform_same_count"]:
        x = result[name]
        print(name, x["plus_minus_3_s"]["matched"], x["plus_minus_1_s"]["matched"], x["candidates_s"])


if __name__ == "__main__":
    main()
~~~~

</details>

### work/pelt_experiment.py

SHA-256: `d6e8308f30027b12810c3da9263643af1aa4404b9ef63d7167c96658cd9d195a`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""PELT on the same caption-excluded CLIP features used by the KTS pilot."""
import json
import time
from pathlib import Path

import numpy as np

ROOT=Path(__file__).parent
FEATURES=np.load(ROOT/'clip_masked_1fps.npy').astype(np.float64)
SECONDS=np.arange(3,134)
GT=[14,24,39,46,52,57,70,78,83,88,104]
assert len(FEATURES)==len(SECONDS)

def costs(features):
    n,d=features.shape
    sums=np.vstack([np.zeros((1,d)),np.cumsum(features,axis=0)])
    sq=np.r_[0,np.cumsum((features*features).sum(axis=1))]
    C=np.full((n+1,n+1),np.inf)
    for s in range(n):
        delta=sums[s+1:]-sums[s]
        lengths=np.arange(1,n-s+1)
        C[s,s+1:]=sq[s+1:]-sq[s]-(delta*delta).sum(axis=1)/lengths
    return C

C=costs(FEATURES)

def pelt(beta,min_length=3):
    n=len(FEATURES)
    F=np.full(n+1,np.inf)
    F[0]=-beta
    prev=np.full(n+1,-1,dtype=int)
    prune_at=np.full(n+1,n+1,dtype=int)
    for t in range(min_length,n+1):
        starts=np.asarray([s for s in range(t-min_length+1)
                           if np.isfinite(F[s]) and prune_at[s]>t],dtype=int)
        base=F[starts]+C[starts,t]
        ix=int(np.argmin(base))
        F[t]=base[ix]+beta
        prev[t]=starts[ix]
        # Prune only when t itself becomes a legal predecessor (after 3 frames).
        # For SSE, C(s,u) >= C(s,t)+C(t,u), so t dominates such an s.
        for s,v in zip(starts,base):
            if v >= F[t]-1e-10:
                prune_at[s]=min(prune_at[s],t+min_length)
    bounds=[]
    t=n
    while t>0:
        s=int(prev[t])
        if s>0: bounds.append(s)
        t=s
    return sorted(bounds),float(F[n])

def exact_dp(beta,min_length=3):
    n=len(FEATURES)
    F=np.full(n+1,np.inf);F[0]=-beta
    prev=np.full(n+1,-1,dtype=int)
    for t in range(min_length,n+1):
        values=F[:t-min_length+1]+C[:t-min_length+1,t]+beta
        prev[t]=int(np.argmin(values));F[t]=values[prev[t]]
    bounds=[];t=n
    while t>0:
        s=int(prev[t])
        if s>0:bounds.append(s)
        t=s
    return sorted(bounds),float(F[n])

def fixed_k(n_boundaries,min_length=3):
    # Fixed-number SSE DP. With a linear kernel this is KTS's objective.
    n=len(FEATURES);m=n_boundaries+1
    D=np.full((m+1,n+1),np.inf)
    B=np.full((m+1,n+1),-1,dtype=int)
    D[0,0]=0
    for parts in range(1,m+1):
        for t in range(parts*min_length,n+1):
            starts=np.arange((parts-1)*min_length,t-min_length+1)
            values=D[parts-1,starts]+C[starts,t]
            j=int(np.argmin(values))
            D[parts,t]=values[j]
            B[parts,t]=starts[j]
    starts=[];t=n
    for parts in range(m,0,-1):
        s=int(B[parts,t]);starts.append(s);t=s
    return sorted(s for s in starts if s>0)

def metrics(pred,tol=3):
    edges=sorted((abs(p-g),g,p) for g in GT for p in pred if abs(p-g)<=tol)
    used_g,used_p,matches=set(),set(),[]
    for error,g,p in edges:
        if g not in used_g and p not in used_p:
            used_g.add(g);used_p.add(p)
            matches.append({'gt':g,'candidate':p,'error_s':error})
    return {'matched':len(matches),'total_gt':len(GT),'recall':len(matches)/len(GT),
            'median_error_s':float(np.median([m['error_s'] for m in matches])) if matches else None,
            'missed_gt':sorted(set(GT)-used_g),'matches':sorted(matches,key=lambda m:m['gt'])}

def main():
    started=time.perf_counter()
    # Test the pruning implementation against unpruned exact DP independently of GT.
    for beta in [0.001,0.01,0.05,0.1,0.2,0.5,1.0,2.0]:
        p,ps=pelt(beta);q,qs=exact_dp(beta)
        assert abs(ps-qs)<1e-7,(beta,ps,qs)

    # Search penalty solely to hit a candidate budget; recall is never consulted.
    grid=np.r_[np.geomspace(1e-4,5,400),np.linspace(0.0001,1,400)]
    observed={}
    for beta in sorted(set(map(float,grid))):
        idx,_=pelt(beta)
        observed.setdefault(len(idx),(beta,idx))
    results={'video':'U84grB8u_-k.mp4','input':'same CLIP 1fps masked embeddings, 3..133 s',
             'cost':'within-segment squared Euclidean error','method':'PELT penalized segmentation',
             'minimum_segment_length_frames':3,
             'penalty_selection':'grid search for desired candidate count only; no GT used',
             'exact_dp_verified':True,'attainable_counts':sorted(observed),
             'runtime_s':None,'conditions':{}}
    for budget in [12,20]:
        actual=min(observed,key=lambda c:(abs(c-budget),c>budget))
        beta,idx=observed[actual]
        assert abs(pelt(beta)[1]-exact_dp(beta)[1])<1e-7
        pred=[int(SECONDS[i]) for i in idx]
        fixed=[int(SECONDS[i]) for i in fixed_k(actual)]
        results['conditions'][f'pelt_target_{budget}']={
            'target_candidates':budget,'actual_candidates':actual,'penalty':beta,
            'candidates_s':pred,**metrics(pred),
            'kts_same_budget':{'candidates_s':fixed,**metrics(fixed)}}
    results['runtime_s']=round(time.perf_counter()-started,2)
    (ROOT/'pelt_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'attainable_counts':results['attainable_counts'],
                      'conditions':{k:{'actual_candidates':v['actual_candidates'],'penalty':v['penalty'],
                                       'candidates_s':v['candidates_s'],'matched':v['matched'],
                                       'missed_gt':v['missed_gt'],'median_error_s':v['median_error_s']}
                                    for k,v in results['conditions'].items()},
                      'runtime_s':results['runtime_s']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
~~~~

</details>

### work/refine_boundary_timestamps.py

SHA-256: `318b75b2c8353a04e156ac3ea624b82bad95d9fdf0bcce28489426943e51a41e`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Label-blind local timestamp refinement of fixed 4 fps S1 candidates.

The source benchmark JSON supplies candidate times. Labels are loaded only
after all refinements are complete. This is an exploratory comparison against
provisional labels, not a trained or paper-reproduction model.
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video")
FFMPEG = Path(r"C:\Users\SSAFY\miniforge3\envs\computer_vision\Library\bin\ffmpeg.exe")
FFPROBE = FFMPEG.with_name("ffprobe.exe")
SOURCE = BASE / "outputs" / "labeled_s1_benchmark.json"
DEST = BASE / "outputs" / "local_timestamp_refinement_results.json"
ROI = (26, 14, 275, 169)
SIZE = (320, 180)
LOCAL_RADIUS = 1.5


def source_fps(video):
    raw = subprocess.check_output([str(FFPROBE), "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "stream=avg_frame_rate",
                                   "-of", "default=noprint_wrappers=1:nokey=1", str(video)], text=True)
    return float(Fraction(raw.strip()))


def decode_candidate_windows(video, candidates):
    """One native-fps sequential decode, storing only local visual features."""
    fps = source_fps(video)
    command = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-threads", "2",
               "-i", str(video), "-an", "-sn", "-vf", "scale=320:180",
               "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=10**6)
    assert proc.stdout is not None and proc.stderr is not None
    frame_bytes = SIZE[0] * SIZE[1] * 3
    windows = [[] for _ in candidates]
    j = 0
    frame_idx = 0
    decoded = kept = 0
    while True:
        buf = proc.stdout.read(frame_bytes)
        if not buf:
            break
        if len(buf) != frame_bytes:
            proc.kill()
            raise RuntimeError("partial ffmpeg frame")
        t = frame_idx / fps
        frame_idx += 1
        decoded += 1
        while j < len(candidates) and t > candidates[j] + LOCAL_RADIUS:
            j += 1
        if j >= len(candidates):
            # Last candidate has passed, so there is no reason to decode further.
            proc.kill()
            break
        if t < candidates[j] - LOCAL_RADIUS:
            continue
        frame = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        x1, y1, x2, y2 = ROI
        gray = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (96, 64), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        feat = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
        # A 3 s exclusion gap in the source benchmark makes these local windows disjoint.
        windows[j].append((t, gray, feat))
        kept += 1
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.poll() is None:
        proc.wait()
    if proc.returncode not in (0, -9, 1):
        raise RuntimeError(err)
    return windows, fps, decoded, kept


def top_patch_difference(a, b):
    binary = (cv2.absdiff(a, b) > 20).astype(np.float32)
    vals = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
            for p in np.array_split(row, 4, axis=1)]
    return float(np.mean(sorted(vals)[-4:]))


def normal(s):
    p = np.percentile(s, 90)
    return s / (p + 1e-6)


def refine_one(window, candidate, fps):
    if len(window) < 15:
        return candidate, {"reason": "too_few_frames"}
    t = np.array([x[0] for x in window])
    frames = [x[1] for x in window]
    feats = np.stack([x[2] for x in window])
    n = len(t)
    energy = np.zeros(n)
    for i in range(1, n):
        energy[i] = top_patch_difference(frames[i], frames[i - 1])
    # Coarse pass: 15 fps, before/after appearance + motion onset.
    step = 2 if fps > 20 else 1
    inds = np.arange(2, n - 2, step)
    energies = energy[inds]
    onset = np.array([max(0., energy[i] - np.median(energy[max(0, i - round(.5 * fps)):i]))
                      for i in inds])
    span = max(2, round(.4 * fps))
    context = np.array([np.mean(np.abs(np.median(feats[max(0, i - span):i], axis=0)
                                          - np.median(feats[i:min(n, i + span)], axis=0)))
                        for i in inds])
    score = .45 * normal(energies) + .35 * normal(onset) + .20 * normal(context)
    score *= np.exp(-.5 * ((t[inds] - candidate) / .8) ** 2)
    center = int(inds[np.argmax(score)])
    # Fine pass: native fps, first appreciable movement preceding the local peak.
    lo = max(1, center - round(.35 * fps))
    hi = min(n, center + round(.15 * fps) + 1)
    peak = int(lo + np.argmax(energy[lo:hi]))
    baseline = float(np.median(energy[max(0, lo - round(.3 * fps)):lo]))
    threshold = baseline + .35 * max(0., energy[peak] - baseline)
    start = peak
    for i in range(lo, peak + 1):
        if energy[i] >= threshold and (i + 1 > peak or energy[i + 1] >= threshold):
            start = i
            break
    refined = float(t[start])
    return refined, {"coarse_s": float(t[center]), "peak_s": float(t[peak]),
                     "baseline": baseline, "threshold": float(threshold),
                     "shift_s": refined - candidate}


def match(gt, pred, tol):
    gt = tuple(sorted(gt))
    pred = tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0., ()
        choices = [dp(i + 1, j), dp(i, j + 1)]
        err = abs(gt[i] - pred[j])
        if err <= tol:
            count, total, pairs = dp(i + 1, j + 1)
            choices.append((count + 1, total + err, ((i, j, err),) + pairs))
        return max(choices, key=lambda x: (x[0], -x[1]))
    return dp(0, 0)[2]


def main():
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = {"design": {"candidate_source": str(SOURCE), "budget_per_min": 4,
              "candidate_method": "frame_difference_4fps", "roi_xyxy_after_320x180_resize": ROI,
              "local_radius_s": LOCAL_RADIUS, "coarse_pass_fps": "native fps / 2",
              "fine_pass_fps": "native", "labels_used_in_refinement": False,
              "timestamp_method": "multi-scale local contrast plus first sustained difference",
              "caveat": "exploratory evaluation on provisional labels"}, "videos": []}
    for block in source["videos"]:
        video = ROOT / Path(block["video"]).stem / block["video"]
        candidates = block["by_budget"]["4"]["methods"]["frame_difference_4fps"]["candidates_s"]
        t0 = time.perf_counter()
        windows, fps, decoded, kept = decode_candidate_windows(video, candidates)
        refined_rows = []
        for cand, window in zip(candidates, windows):
            refined, details = refine_one(window, cand, fps)
            refined_rows.append({"candidate_s": cand, "refined_s": round(refined, 3), **details})
        runtime = time.perf_counter() - t0
        result["videos"].append({"video": block["video"], "fps": fps,
                                 "duration_s": block["duration_s"], "decoded_frames": decoded,
                                 "kept_frames": kept, "runtime_s": runtime,
                                 "candidate_count": len(candidates), "candidates": refined_rows})
        print("refined", block["video"], len(candidates), "runtime", round(runtime, 1), flush=True)
    # Labels become available only after every video has a complete prediction list.
    for target, source_video in zip(result["videos"], source["videos"]):
        gt = source_video["label_boundary_s"]
        before = [x["candidate_s"] for x in target["candidates"]]
        after = [x["refined_s"] for x in target["candidates"]]
        target["label_boundary_s"] = gt
        target["metrics"] = {}
        for tol in (.5, 1., 3.):
            a = match(gt, before, tol)
            b = match(gt, after, tol)
            target["metrics"][str(tol)] = {
                "before_found": len(a), "after_found": len(b),
                "before_mae_s": float(np.mean([x[2] for x in a])) if a else None,
                "after_mae_s": float(np.mean([x[2] for x in b])) if b else None}
        # Fixed original correspondence within 3 s, including predictions that drift beyond 3 s.
        fixed = match(gt, before, 3.)
        cases = []
        for gi, pi, old_err in fixed:
            new_err = abs(gt[gi] - after[pi])
            cases.append({"label_s": gt[gi], "before_s": before[pi], "after_s": after[pi],
                          "before_error_s": round(old_err, 3), "after_error_s": round(new_err, 3),
                          "delta_error_s": round(new_err - old_err, 3)})
        target["fixed_pair_cases"] = cases
    result["totals"] = {"videos": len(result["videos"]),
                         "labels": sum(len(v["label_boundary_s"]) for v in result["videos"]),
                         "candidates": sum(v["candidate_count"] for v in result["videos"]),
                         "runtime_s": sum(v["runtime_s"] for v in result["videos"]),
                         "decoded_frames": sum(v["decoded_frames"] for v in result["videos"]),
                         "kept_frames": sum(v["kept_frames"] for v in result["videos"])}
    for tol in (.5, 1., 3.):
        key = str(tol)
        result["totals"][key] = {"before_found": sum(v["metrics"][key]["before_found"] for v in result["videos"]),
                                 "after_found": sum(v["metrics"][key]["after_found"] for v in result["videos"])}
    fixed = [c for v in result["videos"] for c in v["fixed_pair_cases"]]
    result["totals"]["fixed_pairs_3s"] = {
        "count": len(fixed),
        "before_mae_s": float(np.mean([c["before_error_s"] for c in fixed])),
        "after_mae_s": float(np.mean([c["after_error_s"] for c in fixed])),
        "improved": sum(c["delta_error_s"] < -.05 for c in fixed),
        "worsened": sum(c["delta_error_s"] > .05 for c in fixed),
        "near_tie": sum(abs(c["delta_error_s"]) <= .05 for c in fixed)}
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", DEST, json.dumps(result["totals"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
~~~~

</details>

### work/remeasure_6fps_last_video.py

SHA-256: `4bcec8efeccf6a69d2b0226a595d876b91616906ec1de3680c7a3fb466201ac9`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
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
~~~~

</details>

### work/research_fast_diff.py

SHA-256: `9bc5b1d76efe2c8ee5c59563e51a2756009f46cc23c478ee5effe4b3e5511140`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Fixed-rule exploratory test: frame difference instead of optical flow."""
import json, time
from pathlib import Path
import cv2
import numpy as np

VIDEO=r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT=Path(__file__).resolve().parent / "fast_frame_diff_results.json"
start=time.perf_counter()
cap=cv2.VideoCapture(VIDEO)
fps=cap.get(cv2.CAP_PROP_FPS)
step=6
times=[]; grays=[]; index=0
while True:
    ok,frame=cap.read()
    if not ok:break
    t=index/fps
    if 3<=t<=133 and index%step==0:
        crop=frame[10:260,40:350]
        g=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
        grays.append(cv2.GaussianBlur(g,(3,3),0))
        times.append(t)
    index+=1
cap.release()
times=np.asarray(times)
energy=np.zeros(len(times)); active=np.zeros(len(times))
for i in range(1,len(times)):
    delta=cv2.absdiff(grays[i],grays[i-1])
    binary=(delta>20).astype(np.float32)
    active[i]=binary.mean()
    patch=[float(p.mean()) for row in np.array_split(binary,4,axis=0)
           for p in np.array_split(row,4,axis=1)]
    energy[i]=np.mean(sorted(patch)[-4:])
onset=np.zeros(len(times))
for i in range(1,len(times)):
    onset[i]=max(0,energy[i]-np.median(energy[max(0,i-4):i]))
score=0.5*energy/(np.percentile(energy,90)+1e-9)+0.5*onset/(np.percentile(onset,90)+1e-9)
peaks=[i for i in range(1,len(times)-1) if score[i]>=score[i-1] and score[i]>=score[i+1]]
order=sorted(peaks,key=lambda i:(-score[i],times[i]))
chosen=[]
for i in order:
    if all(abs(times[i]-times[j])>=3 for j in chosen):chosen.append(i)
    if len(chosen)==20:break
runtime=time.perf_counter()-start
result={"method":"4.17fps 4x4 patch frame difference; top4 patch activity+onset; min3s peak gap",
        "video":VIDEO,"caption_text_used":False,"ground_truth_used_in_selection":False,
        "crop_xyxy":[40,10,350,260],"frame_stride":step,"sample_rate_fps":fps/step,
        "frames":len(times),"runtime_wall_s":runtime,
        "candidates_s":sorted(round(float(times[i]),2) for i in chosen),
        "ranked_selected_s": [round(float(times[i]),2) for i in chosen],
        "candidates_by_budget_s": {str(n): sorted(round(float(times[i]),2) for i in chosen[:n])
                                   for n in (12,16,20)},
        "top_peak_s": [round(float(times[i]),2) for i in order[:30]]}
OUT.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
~~~~

</details>

### work/s1_multiscale_test.py

SHA-256: `bc50561e094747c3c615da7d636c6344e9674ab66bdfb9f18e770f7519715be3`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
"""Caption-free S1 ablation on the steak video; no labels enter selection."""
from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np

VIDEO = Path(r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4")
OUT = Path(__file__).resolve().parent / "s1_multiscale_results.json"


def peaks(scores, times, gap=3.0):
    local = [i for i in range(1, len(scores) - 1)
             if scores[i] >= scores[i - 1] and scores[i] >= scores[i + 1]]
    ranked = sorted(local, key=lambda i: (-scores[i], times[i]))
    selected = []
    for i in ranked:
        if all(abs(times[i] - times[j]) >= gap for j in selected):
            selected.append(i)
    return selected


def main():
    tic = time.perf_counter()
    cap = cv2.VideoCapture(str(VIDEO))
    fps = cap.get(cv2.CAP_PROP_FPS)
    times, grays, colors = [], [], []
    frame_i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = frame_i / fps
        if frame_i % 6 == 0 and 3 <= t <= 133:
            # Right-hand captions and bottom timer are outside this crop.
            crop = frame[10:260, 40:350]
            gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (3, 3), 0)
            grays.append(gray)
            # Large low-frequency appearance changes, computed from the same frames.
            colors.append(cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2LAB), (24, 20)))
            times.append(t)
        frame_i += 1
    cap.release()
    times = np.asarray(times)
    n = len(times)

    # Published fast-difference baseline, unchanged.
    energy = np.zeros(n)
    for i in range(1, n):
        delta = cv2.absdiff(grays[i], grays[i - 1])
        binary = (delta > 20).astype(np.float32)
        patches = [float(p.mean()) for row in np.array_split(binary, 4, axis=0)
                   for p in np.array_split(row, 4, axis=1)]
        energy[i] = np.mean(sorted(patches)[-4:])
    onset = np.zeros(n)
    for i in range(1, n):
        onset[i] = max(0, energy[i] - np.median(energy[max(0, i - 4):i]))
    fast = 0.5 * energy / (np.percentile(energy, 90) + 1e-9)
    fast += 0.5 * onset / (np.percentile(onset, 90) + 1e-9)

    # Fixed 3-second before/after visual-state contrast. Temporal median avoids
    # treating one passing hand frame as a persistent state change.
    slow = np.zeros(n)
    radius = round(3 * fps / 6)
    for i in range(2 * radius, n - radius):
        before = np.median(np.asarray(colors[i - 2 * radius:i - radius], np.float32), axis=0)
        after = np.median(np.asarray(colors[i:i + radius], np.float32), axis=0)
        slow[i] = np.mean(np.abs(after - before))

    fast_order = peaks(fast, times)
    slow_order = peaks(slow, times)
    conditions = {}
    for budget in (12, 16, 20):
        fast_only = fast_order[:budget]
        # Fixed 3:1 quota: preserve most motion candidates; reserve a quarter
        # for persistent appearance changes. No GT or event labels are used.
        quota = budget // 4
        hybrid = fast_order[:budget - quota]
        for i in slow_order:
            if len(hybrid) == budget:
                break
            if all(abs(times[i] - times[j]) >= 3 for j in hybrid):
                hybrid.append(i)
        conditions[str(budget)] = {
            "fast_s": sorted(round(float(times[i]), 2) for i in fast_only),
            "hybrid_s": sorted(round(float(times[i]), 2) for i in hybrid),
            "slow_added_s": sorted(round(float(times[i]), 2) for i in hybrid[budget - quota:]),
        }
    result = {
        "video": str(VIDEO), "crop_xyxy": [40, 10, 350, 260],
        "fps_sampled": fps / 6, "frames_scanned": n,
        "label_used_in_selection": False, "caption_used": False,
        "fast": "4x4 patch frame difference + onset",
        "slow": "3-second before/after temporal-median LAB appearance contrast",
        "hybrid": "fixed 3:1 fast/slow candidate quota, min 3-second gap",
        "conditions": conditions, "runtime_total_s": time.perf_counter() - tic,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
~~~~

</details>

### work/summarize_labeled_s1.py

SHA-256: `b8563118859a5455fa79b78ca69368f18a4fba042be6c344e8e20ce94148c81b`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import csv
import json
from pathlib import Path

root = Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video')
data = json.loads((Path(__file__).parent/'labeled_s1_benchmark.json').read_text(encoding='utf-8'))
methods = list(data['videos'][0]['by_budget']['4']['methods'])

for rate in ('2','4','8'):
    print('RATE', rate, 'CANDIDATES', sum(v['by_budget'][rate]['candidate_count'] for v in data['videos']))
    for method in methods:
        print(method, *((tol, sum(v['by_budget'][rate]['methods'][method]['metrics'][tol]['found'] for v in data['videos'])) for tol in ('1','3')))

short = []
for video in data['videos']:
    label_path = root/video['video'].removesuffix('.mp4')/video['label_file']
    rows = list(csv.DictReader(label_path.open(encoding='utf-8-sig', newline='')))
    short += [(video, float(row['start_s'])) for row in rows[1:]
              if float(row['end_s']) - float(row['start_s']) < 5]
print('SHORT_BOUNDARIES', len(short))
for rate in ('2','4','8'):
    for method in methods:
        found = sum(t in {p['label_boundary_s'] for p in v['by_budget'][rate]['methods'][method]['metrics']['1']['matches']}
                    for v,t in short)
        print('SHORT',rate,method,found)
~~~~

</details>

### work/summarize_s1_metrics.py

SHA-256: `756c60d1850fea7610900a663e789aa869602b5d90dc372c2bb180436e7ff017`

<details>
<summary>전체 소스 펼치기</summary>

~~~~python
import json
from functools import lru_cache
from pathlib import Path

source = json.loads(Path('outputs/labeled_s1_benchmark.json').read_text(encoding='utf-8'))

def match(gt, pred, tol):
    gt, pred = tuple(sorted(gt)), tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0.
        a = dp(i + 1, j)
        b = dp(i, j + 1)
        best = max([a, b], key=lambda x: (x[0], -x[1]))
        e = abs(gt[i] - pred[j])
        if e <= tol:
            n, s = dp(i + 1, j + 1)
            best = max([best, (n + 1, s + e)], key=lambda x: (x[0], -x[1]))
        return best
    return dp(0, 0)

for rate in (2, 4, 8):
    names = source['videos'][0]['by_budget'][str(rate)]['methods'].keys()
    for name in names:
        row = {'budget': rate, 'method': name, 'candidates': 0}
        for tol in (.5, 1, 3):
            row[str(tol)] = [0, 0.]
        for v in source['videos']:
            c = v['by_budget'][str(rate)]['methods'][name]['candidates_s']
            row['candidates'] += len(c)
            for tol in (.5, 1, 3):
                n, err = match(v['label_boundary_s'], c, tol)
                row[str(tol)][0] += n
                row[str(tol)][1] += err
        row['mae3'] = round(row['3'][1]/row['3'][0], 3)
        print(row)

local = json.loads(Path('outputs/local_similarity_boundary_results.json').read_text(encoding='utf-8'))
for rate in (2, 4, 8):
    n05 = n1 = n3 = 0
    for v, orig in zip(local['videos'], source['videos']):
        c = v['by_budget'][str(rate)]['candidates_s']
        n05 += match(orig['label_boundary_s'], c, .5)[0]
        n1 += match(orig['label_boundary_s'], c, 1)[0]
        n3 += match(orig['label_boundary_s'], c, 3)[0]
    print('local_similarity', rate, n05, n1, n3)
~~~~

</details>
