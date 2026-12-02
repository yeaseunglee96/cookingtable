"""Independent saved-output checks using sparse maximum bipartite matching."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from run import sha, dump


def validate(out):
    p=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    pred=json.loads((out/'predictions.json').read_text(encoding='utf-8'))
    with (out/'per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    refs={i['id']:i for i in p['inputs']}
    checks=0
    for r in rows:
        truth=np.array([v['time_s'] for v in refs[r['video_id']]['boundaries']])
        cand=np.array(pred[r['video_id']][r['method']][r['budget_per_minute']])
        tolerances=np.array([v['adaptive_tol_s'] for v in refs[r['video_id']]['boundaries']]) if r['tolerance_s']=='adaptive' else float(r['tolerance_s'])
        feasible=np.abs(truth[:,None]-cand[None,:])<=np.broadcast_to(tolerances,(len(truth),))[:,None]+1e-9
        matched=maximum_bipartite_matching(csr_matrix(feasible),perm_type='column')
        count=int((matched>=0).sum())
        assert count==int(r['tp']),r
        assert int(r['n_ref'])==len(truth) and int(r['n_pred'])==len(cand)
        assert abs(float(r['f1'])-2*count/max(1,len(truth)+len(cand)))<1e-12
        checks+=1
    with (out/'aggregate_scores.csv').open(encoding='utf-8-sig',newline='') as f:
        aggregates=list(csv.DictReader(f))
    for a in aggregates:
        group=[r for r in rows if all(r[k]==a[k] for k in ['method','budget_per_minute','tolerance_s'])]
        for key in ['tp','fp','fn','n_pred','n_ref']:
            assert sum(int(r[key]) for r in group)==int(a[key])
    for item in p['inputs']:
        from run import ROOT
        assert sha(ROOT/item['label'])==item['label_sha256']
    result=dict(status='passed',independently_checked_conditions=checks,aggregate_rows=len(aggregates),
                independent_algorithm='scipy sparse maximum bipartite matching, versus Hungarian in runner',reference_hashes_unchanged=True,
                validator_sha256=sha(Path(__file__)))
    dump(out/'independent_validation.json',result)
    print(json.dumps(result))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('run_path',type=Path);validate(ap.parse_args().run_path)
