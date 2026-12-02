"""Independent overlap/distance audit of all projected segment input views."""
from datetime import datetime, timezone
import json
import subprocess
import numpy as np
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from projected_segment_inputs import ProjectedSegmentInputs
from ordered_segment_energy import ordered_banks, prototypes, energies
from segment_template_energy import interval_energies

NAME = '20261021_projected_segments_v1'
SOURCES = ['projected_segment_inputs.py', 'probe_projected_segments.py',
           'PROJECTED_SEGMENT_PROTOCOL.md', 'segment_template_inputs.py',
           'segment_template_energy.py', 'ordered_segment_energy.py']


def overlaps(edges, starts, ends):
    return np.maximum(0., np.minimum(np.asarray(ends)[:, None], edges[None, 1:])
                      - np.maximum(np.asarray(starts)[:, None], edges[None, :-1]))


def main():
    out = HERE / 'diagnostics' / NAME
    out.mkdir(exist_ok=False)
    cfg = json.loads((HERE/'config_segment_path_search.json').read_text())
    cfg['feature_set'] = '20261020_dino_projected_set_states_v1'
    archive = QueryScoreArchive(cfg['score_archive_run'])
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in SOURCES}, config=cfg,
        media_and_gt_inputs=archive.protocol['inputs'], fold_by_video=archive.protocol['fold_by_video'],
        scope='Preparation only: no detector predictions, scores or F1.', paid_calls=0)
    dump(out/'protocol.json', protocol)
    rows=[]; views={}; worst=0.
    def check(a,b):
        nonlocal worst
        a,b=np.asarray(a),np.asarray(b)
        np.testing.assert_allclose(a,b,rtol=1e-9,atol=2e-10)
        worst=max(worst,float(np.max(np.abs(a-b))))
    with threadpool_limits(limits=1):
        for view in ['positioned','sorted','global_projected']:
            model=ProjectedSegmentInputs(archive,cfg,view); banks=ordered_banks(model)
            independent={}; halfbanks={}
            for vid,m in sorted(model.moments.items()):
                record=model.receipt['records'][vid]
                with np.load(ROOT/record['source']) as data: raw=data[view].astype(float)
                w=np.diff(m.edges); mean=np.average(raw,axis=0,weights=w)
                variance=np.average(np.sum((raw-mean)**2,axis=1),weights=w)
                scale=np.sqrt(variance) if variance>1e-12 else 1.
                x=(raw-mean)/scale;check(m.center,mean);check(m.scale,scale);check(m.values,x)
                independent[vid]=(m.edges,x)
                seg=model.items[vid]['segments']; starts=np.maximum(0,[s['start_s'] for s in seg]); ends=np.minimum(m.duration,[s['end_s'] for s in seg]);mid=(starts+ends)/2
                weights=overlaps(m.edges,starts,ends)
                centers=weights@x/weights.sum(axis=1)[:,None]
                halves=np.stack([overlaps(m.edges,starts,mid)@x/(mid-starts)[:,None],
                                 overlaps(m.edges,mid,ends)@x/(ends-mid)[:,None]],axis=1)
                halfbanks[vid]=(centers,halves)
                for fold in sorted(set(model.folds.values())):
                    refs=sorted(r for r in model.items if model.folds[r]!=fold and model.groups[r]!=model.groups[vid])
                    assert model.references[fold,vid]==refs
                    if model.folds[vid]==fold:continue
                    b=model.banks[fold,vid];check(b['centroids'],centers);check(banks[fold,vid],halves)
                    np.testing.assert_array_equal(b['durations'],[s['end_s']-s['start_s'] for s in seg])
                    assert b['original_starts']==[s['start_s'] for s in seg] and b['original_ends']==[s['end_s'] for s in seg]
            for vid,m in sorted(model.moments.items()):
                fold=model.folds[vid]; c,lengths,sources=model.prototypes(fold,vid); hc,hl=prototypes(model,banks,fold,vid)
                refs=model.references[fold,vid]
                check(c,np.concatenate([halfbanks[r][0] for r in refs]));check(hc,np.concatenate([halfbanks[r][1] for r in refs]));check(lengths,hl)
                edges,x=independent[vid]
                for s in [0.,m.duration/2,m.duration-2.]:
                    e=min(m.duration,s+1.75); mid=(s+e)/2
                    grid=np.unique([0.,s,e,m.duration]);i=int(np.searchsorted(grid,s));j=int(np.searchsorted(grid,e))
                    wholeweights=overlaps(edges,[s],[e])[0];wa=overlaps(edges,[s],[mid])[0];wb=overlaps(edges,[mid],[e])[0]
                    valid=wholeweights>0; xx=x[valid];ww=wholeweights[valid];aa=wa[valid];bb=wb[valid]
                    mu=np.average(xx,axis=0,weights=ww)
                    q=float(ww@cdist(xx,mu[None,:],metric='sqeuclidean')[:,0])/60
                    ma=np.average(xx,axis=0,weights=aa);mb=np.average(xx,axis=0,weights=bb)
                    qh=float(aa@cdist(xx,ma[None,:],metric='sqeuclidean')[:,0]+bb@cdist(xx,mb[None,:],metric='sqeuclidean')[:,0])/60
                    check(interval_energies(m,grid)[i,j],q);check(energies(m,grid)[i,j],qh)
                    for alpha in [0.,.25]:
                        penalty=alpha*(e-s)*np.log((e-s)/lengths)**2
                        ref=float(np.min(ww@cdist(xx,c,metric='sqeuclidean')+penalty))/60
                        half=float(np.min(aa@cdist(xx,hc[:,0],metric='sqeuclidean')+bb@cdist(xx,hc[:,1],metric='sqeuclidean')+penalty))/60
                        check(interval_energies(m,grid,c,lengths,alpha)[i,j],ref)
                        check(energies(m,grid,hc,lengths,alpha)[i,j],half)
                    rows.append(dict(view=view,video_id=vid,fold=fold,start_s=s,end_s=e,reference_templates=len(c),query_whole=q,query_halves=qh))
            views[view]=model.receipt
            print(json.dumps(dict(view=view,normalizers=32,banks=96,pools=128,diagnostic_intervals=96,maximum_absolute_error=worst)),flush=True)
    assert all(sha(HERE/n)==h for n,h in protocol['source_hashes'].items())
    dump(out/'interval_samples.json',rows);dump(out/'inputs.json',views)
    dump(out/'receipt.json',dict(status='passed_preparation_only',protocol_sha256=sha(out/'protocol.json'),
        source_hashes=protocol['source_hashes'],outputs={n:sha(out/n) for n in ['interval_samples.json','inputs.json']},
        views=3,normalizers_independently_checked=96,whole_banks=288,ordered_banks=288,reference_pools=384,
        diagnostic_intervals=len(rows),energy_checks=len(rows)*6,maximum_absolute_error=worst,
        detector_benchmark_run=False,paid_calls=0,new_encoder_forwards=0,new_trainable_heads=0))


if __name__=='__main__':main()
