"""Prelaunch real-cache controls, direct-distance costs and scalar path checks."""
import json
import subprocess
import numpy as np
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from projected_path_model import ProjectedPaths
from projected_path_grid import configurations
from segment_path_decoder import decode
from ordered_segment_energy import prototypes


def weight(edges,s,e):
    return np.maximum(0,np.minimum(e,edges[1:])-np.maximum(s,edges[:-1]))


def main():
    out=HERE/'diagnostics/20261021_projected_path_adapter_v1';out.mkdir(exist_ok=False)
    cfg=json.loads((HERE/'config_projected_path_search.json').read_text())
    archive=QueryScoreArchive(cfg['score_archive_run']); model=ProjectedPaths(archive,cfg)
    controls=0; samples=[]; paths=0
    for item in archive.protocol['inputs']:
        fold=archive.protocol['fold_by_video'][item['id']]
        for objective in cfg['base_objectives']:
            times,_=model.predict(fold,item,dict(family='frozen_joint75',base_objective=objective))
            np.testing.assert_array_equal(times,model.expected[objective,item['id']]);controls+=1
    # Choose solely by archived anchor count for bounded prelaunch runtime, not labels/results.
    vid=min(model.inputs.items,key=lambda v:(len(archive.anchors[archive.protocol['fold_by_video'][v],v]),v))
    item=model.inputs.items[vid];fold=archive.protocol['fold_by_video'][vid]
    with threadpool_limits(limits=2):
        for view in cfg['views']:
            inputs=model.views[view];m=inputs.moments[vid]
            c,d=prototypes(inputs,model.ordered[view],fold,vid)
            for kind in cfg['interval_kinds']:
                family=view+'/'+kind;cost,digest=model.energy(fold,vid,family);n=len(model.edges)
                for i,j in [(0,1),(n//2,n//2+1),(n-2,n-1)]:
                    s,e=model.edges[[i,j]];mid=(s+e)/2
                    ww=weight(m.edges,s,e);aa=weight(m.edges,s,mid);bb=weight(m.edges,mid,e)
                    valid=ww>0;x=m.values[valid];ww,aa,bb=ww[valid],aa[valid],bb[valid]
                    if kind=='query_whole':
                        center=np.average(x,axis=0,weights=ww)
                        direct=float(ww@cdist(x,center[None,:],metric='sqeuclidean')[:,0])/60
                    elif kind=='query_halves':
                        a=np.average(x,axis=0,weights=aa);b=np.average(x,axis=0,weights=bb)
                        direct=float(aa@cdist(x,a[None,:],metric='sqeuclidean')[:,0]+bb@cdist(x,b[None,:],metric='sqeuclidean')[:,0])/60
                    else:
                        alpha=0. if kind.endswith('_a0') else .25
                        direct=float(np.min(aa@cdist(x,c[:,0],metric='sqeuclidean')+bb@cdist(x,c[:,1],metric='sqeuclidean')+alpha*(e-s)*np.log((e-s)/d)**2))/60
                    np.testing.assert_allclose(cost[i,j],direct,rtol=1e-9,atol=2e-10)
                    samples.append(dict(family=family,i=i,j=j,production=float(cost[i,j]),direct=direct,table_sha256=digest))
                for objective in cfg['base_objectives']:
                    spec=dict(family='segment_path',energy_family=family,base_objective=objective,
                              energy_weight=.3,score_floor=.5,spacing_s=1.,cap_per_min=None)
                    times,witness=model.predict(fold,item,spec)
                    scores=model.controls.score(fold,vid,dict(family='frozen_joint75',base_objective=objective))
                    scalar=decode(model.edges,scores-.5,cost,.3,1.,None)
                    np.testing.assert_array_equal(times,scalar['times'])
                    assert abs(witness['objective']-scalar['objective'])<1e-9;paths+=1
    assert controls==64 and len(samples)==36 and paths==24 and len(configurations(cfg))==884
    dump(out/'direct_cost_samples.json',samples)
    names=['projected_path_model.py','projected_path_grid.py','projected_segment_inputs.py',
           'segment_path_model.py','segment_path_fast.py','probe_projected_path_adapter.py',
           'config_projected_path_search.json','PROJECTED_PATH_SEARCH_PROTOCOL.md']
    proof=dict(status='passed',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},config_sha256=sha(HERE/'config_projected_path_search.json'),
        inputs=model.receipt,control_arrays_exact=controls,direct_cost_samples_checked=len(samples),
        pilot_video_id=vid,pilot_fold=fold,pilot_tables=12,scalar_fast_path_arrays_exact=paths,
        direct_cost_samples_sha256=sha(out/'direct_cost_samples.json'),configurations=884,
        detector_metrics_computed=False,paid_calls=0)
    dump(out/'receipt.json',proof)
    print(json.dumps({k:proof[k] for k in ['status','control_arrays_exact','direct_cost_samples_checked','scalar_fast_path_arrays_exact','configurations','detector_metrics_computed']}),flush=True)


if __name__=='__main__':main()
