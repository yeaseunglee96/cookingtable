"""Audit actual native objectives using independent Gram costs and unpruned DP.

ruptures 1.1.10's native Gaussian kernel clips scaled distances through float32,
including the diagonal. Reconstruct that actual backend rather than silently
substituting the CostRbf Python class (whose diagonal equals one).
"""
import argparse
import json
from pathlib import Path
import time
import numpy as np
import ruptures as rpt
from scipy.spatial.distance import pdist,squareform
from prepare import HERE,ROOT,sha,dump


def costs_from_gram(gram,min_size=2):
    n=len(gram)
    diag=np.r_[0,np.diag(gram).cumsum()]
    sums=np.pad(gram,((1,0),(1,0))).cumsum(0).cumsum(1)
    costs=np.full((n+1,n+1),np.inf)
    for end in range(min_size,n+1):
        start=np.arange(end-min_size+1)
        block=sums[end,end]-sums[start,end]-sums[end,start]+sums[start,start]
        costs[start,end]=diag[end]-diag[start]-block/(end-start)
    return costs


def objective(costs,boundaries,penalty=0):
    edges=[0,*boundaries,len(costs)-1]
    return sum(costs[a,b] for a,b in zip(edges,edges[1:]))+penalty*len(boundaries)


def penalized_optimum(costs,penalty,min_size=2):
    n=len(costs)-1
    best=np.full(n+1,np.inf);best[0]=-penalty
    for end in range(min_size,n+1):
        best[end]=np.min(best[:end-min_size+1]+costs[:end-min_size+1,end])+penalty
    return best[n]


def fixed_count_optima(costs,max_changes,min_size=2):
    n=len(costs)-1
    previous=costs[0,:].copy()
    result={0:previous[n]}
    for segments in range(2,max_changes+2):
        current=np.full(n+1,np.inf)
        for end in range(segments*min_size,n+1):
            start=(segments-1)*min_size
            stop=end-min_size+1
            current[end]=np.min(previous[start:stop]+costs[start:stop,end])
        previous=current
        result[segments-1]=current[n]
    return result


def ready_inputs(items,out):
    pending={i['id']:i for i in items}
    started=last=0.
    started=time.monotonic()
    while pending:
        receipts=json.loads((out/'feature_receipts.json').read_text(encoding='utf-8'))
        available=[ident for ident in pending if ident in receipts and (out/'per_video_predictions'/(ident+'.json')).exists()]
        if not available:
            if (out/'feature_failure.json').exists() or time.monotonic()-started>10800:
                raise RuntimeError('Waiting for producer failed')
            if time.monotonic()-last>60:
                print(json.dumps(dict(event='optimizer_waiting',remaining=len(pending))),flush=True)
                last=time.monotonic()
            time.sleep(5)
            continue
        ident=available[0]
        yield pending.pop(ident),receipts[ident]


def main(run_id,limit=None):
    out=HERE/'runs'/run_id
    frozen=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    source_sha256=sha(Path(__file__))
    rows=[]
    native=Path(rpt.__file__).parent/'detection/_detection'
    backends={p.name:sha(p) for p in native.iterdir() if p.name in ('kernels.c','ekcpd_computation.c','ekcpd_pelt_computation.c') or p.suffix=='.pyd'}
    items=frozen['inputs'][:limit] if limit else frozen['inputs']
    for item,record in ready_inputs(items,out):
        ident=item['id']
        x=np.asarray(np.load(ROOT/record['path'])['dino_mean'],dtype=np.float64)
        saved=json.loads((out/'per_video_predictions'/(ident+'.json')).read_text(encoding='utf-8'))
        linear=costs_from_gram(x@x.T)
        max_changes=max(m['cap'] for m in saved['penalty_search'].values())
        fixed=fixed_count_optima(linear,max_changes)
        distances=pdist(x,metric='sqeuclidean')
        median=float(np.median(distances));gamma=1/median if median else 1.
        # Native kernels.c clip(float) returns float, and clips diagonal too.
        scaled=np.asarray(squareform(distances)*gamma,dtype=np.float32)
        gram=np.exp(-np.clip(scaled,np.float32(.01),np.float32(100)).astype(np.float64))
        rbf=costs_from_gram(gram)
        for bs,meta in saved['penalty_search'].items():
            cap=meta['cap']
            b=[round(t*2) for t in saved['predictions']['dino_kts_linear'][bs]]
            delta=float(objective(linear,b)-fixed[cap])
            assert abs(delta)<1e-6,(ident,'KTS',delta)
            rows.append(dict(video_id=ident,method='dino_kts_linear',budget=int(bs),objective_delta=delta))
            for method,key,costs in [('dino_pelt_l2_budget','pelt_l2',linear),('dino_pelt_rbf_budget','pelt_rbf',rbf)]:
                penalty=meta[key]['chosen_penalty']
                b=[round(t*2) for t in saved['predictions'][method][bs]]
                optimum=penalized_optimum(costs,penalty)
                delta=float(objective(costs,b,penalty)-optimum)
                assert abs(delta)<1e-5,(ident,method,delta)
                rows.append(dict(video_id=ident,method=method,budget=int(bs),objective_delta=delta))
        print(json.dumps(dict(event='optimizer_audited',video_id=ident)),flush=True)
    assert source_sha256==sha(Path(__file__))
    result=dict(status='passed_partial' if limit else 'passed',checks=len(rows),expected_checks=len(items)*4*3,
                auditor_source_sha256=source_sha256,
                max_objective_difference=max(abs(r['objective_delta']) for r in rows),backend_sha256=backends,
                gaussian_backend='exp(-clip(float32(gamma*squared_distance),0.01,100)), diagonal included; actual ruptures 1.1.10 native behavior',
                independent_algorithm='Full unpruned scalar-segment-cost DP; fixed-count kernel DP independently recomputed',rows=rows)
    assert len(rows)==len(items)*12
    dump(out/('partial_optimizer_validation.json' if limit else 'independent_optimizer_validation.json'),result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','backend_sha256')}),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--limit',type=int);a=p.parse_args();main(a.run_id,a.limit)
