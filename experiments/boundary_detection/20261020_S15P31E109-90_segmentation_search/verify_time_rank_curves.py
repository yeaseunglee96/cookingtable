"""Scalar time-CDF reconstruction independent from producer vector ranks."""
import argparse
import gzip
import itertools
import json
import math
from pathlib import Path
import numpy as np
from search import HERE,sha,dump


def scalar_rank(anchors,raw,method):
    # np.interp is shared interpolation primitive;rank counting/window selection
    # below is independent scalar code,not the producer's searchsorted logic.
    grid=[j/4 for j in range(math.ceil(anchors[0]*4),math.floor(anchors[-1]*4)+1)]
    values=np.interp(grid,anchors,raw).tolist()
    radius={'global':math.inf,'local10':5,'local30':15}[method]
    result=[]
    for t,score in zip(anchors,raw):
        population=[v for u,v in zip(grid,values) if abs(u-t)<=radius]
        result.append(sum(1 if v<score else .5 if v==score else 0 for v in population)/len(population))
    return np.asarray(result)


def main(run):
    folder=HERE/'runs'/run;target=folder/'calibration_curve_validation.json';assert not target.exists()
    protocol=json.loads((folder/'protocol.json').read_text());cfg=protocol['config'];items={r['id']:r for r in protocol['inputs']}
    pools={(r['outer_fold'],r['video_id']):r['union_times_s'] for r in json.loads((folder/'proposal_pools.json').read_text())}
    seen=set();curves=0;positions=0;maximum_error=0.
    with gzip.open(folder/'calibration_curves.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['outer_fold'],r['video_id'],r['family'],r['profile_window_s'],r['negative_mode']
            assert key not in seen;seen.add(key)
            assert r['anchors']==pools[key[0],key[1]] and len(r['raw'])==len(r['anchors'])
            assert np.isfinite(r['raw']).all() and min(r['raw'])>=0 and max(r['raw'])<=1
            assert set(r['transforms'])==set(cfg['calibration_methods'])
            for method,values in r['transforms'].items():
                expected=scalar_rank(r['anchors'],r['raw'],method)
                error=float(np.max(abs(expected-np.asarray(values))))
                assert error<=1e-12,(key,method,error)
                maximum_error=max(maximum_error,error);positions+=len(expected);curves+=1
    expected=set(itertools.product(range(4),items,['profile_only','hybrid_boundary_f1','hybrid_interval_iou'],cfg['profile_windows_s'],cfg['negative_modes']))
    assert seen==expected and len(seen)==1536 and curves==4608
    dump(target,dict(status='passed',query_banks_checked=len(seen),calibrated_curves_checked=curves,candidate_positions_checked=positions,maximum_absolute_error=maximum_error,source_curves_sha256=sha(folder/'calibration_curves.jsonl.gz'),verifier_sha256=sha(Path(__file__)),scope='All saved query rank transforms independently reconstructed;does not independently rederive underlying exemplar distances or prove semantic correctness.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(status='passed',curves=curves,positions=positions,maximum_error=maximum_error)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
