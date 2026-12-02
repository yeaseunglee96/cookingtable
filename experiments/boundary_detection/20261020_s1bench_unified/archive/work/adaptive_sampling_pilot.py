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
