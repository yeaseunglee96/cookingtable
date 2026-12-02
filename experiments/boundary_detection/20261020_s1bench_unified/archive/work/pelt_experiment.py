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
