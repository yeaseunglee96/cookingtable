"""Actual whole-interval energy preparation;no detector F1 evaluation."""
from datetime import datetime,timezone
import argparse
import hashlib
import itertools
import json
import math
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from segment_template_inputs import SegmentTemplateInputs
from segment_template_energy import interval_energies
from segment_path_decoder import decode
from relative_context import select_positive_candidates


def direct_weights(m,start,end):
    return np.asarray([max(0.,min(end,b)-max(start,a)) for a,b in zip(m.edges[:-1],m.edges[1:])])


def main(diagnostic_id):
    assert diagnostic_id in ['20261020_segment_templates_v1','20261020_segment_templates_v2','20261020_segment_templates_v3']
    out=HERE/'diagnostics'/diagnostic_id;out.mkdir(exist_ok=False)
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    cfg=json.loads((HERE/'config_segment_template_prep.json').read_text());archive=QueryScoreArchive(cfg['score_archive_run']);model=SegmentTemplateInputs(archive,cfg)
    normalizers=[];banks=[];independent_banks={};pools=[];old_arrays=zero_objectives=zero_exact=0
    for vid,m in sorted(model.moments.items()):
        record=model.receipt['records'][vid]
        with np.load(ROOT/record['source']) as z:raw=z['dino_mean'].astype(float)
        w=np.diff(m.edges);center=np.average(raw,axis=0,weights=w);scale=float(np.linalg.norm((raw-center)*np.sqrt(w[:,None]))/np.sqrt(m.duration))
        scale=scale if scale**2>1e-12 else 1.;normalized=(raw-center)/scale
        np.testing.assert_allclose(normalized,m.values,atol=2e-12,rtol=0)
        normalizers.append(dict(video_id=vid,variance=m.variance,scale=m.scale,center_sha256=hashlib.sha256(m.center.astype('<f8').tobytes()).hexdigest(),normalized_sha256=hashlib.sha256(m.values.astype('<f8').tobytes()).hexdigest()))
    for (f,vid),bank in sorted(model.banks.items()):
        assert model.folds[vid]!=f;m=model.moments[vid];centers=[]
        for start,end,actual in zip(bank['starts'],bank['ends'],bank['centroids']):
            w=direct_weights(m,start,end);center=np.sum(w[:,None]*m.values,axis=0)/(end-start)
            np.testing.assert_allclose(center,actual,atol=2e-11,rtol=0);centers.append(center)
        independent_banks[f,vid]=np.asarray(centers)
        banks.append(dict(fold=f,video_id=vid,templates=len(centers),durations=bank['durations'].tolist(),observation_starts=bank['starts'],observation_ends=bank['ends'],original_starts=bank['original_starts'],original_ends=bank['original_ends'],clipped_instances=bank['clipped_instances'],centroids_sha256=hashlib.sha256(bank['centroids'].astype('<f8').tobytes()).hexdigest()))
    for (f,vid),refs in sorted(model.references.items()):
        assert refs==sorted(r for r in model.items if model.folds[r]!=f and model.groups[r]!=model.groups[vid])
        assert all((f,r) not in model.banks for r in model.items if model.folds[r]==f)
        pools.append(dict(fold=f,video_id=vid,references=refs,prototype_count=sum(len(model.banks[f,r]['durations']) for r in refs)))
    for vid,item in sorted(model.items.items()):
        f=model.folds[vid];anchors=archive.anchors[f,vid];edges=np.r_[0,anchors,item['duration_s']];zeros=np.zeros((len(edges),len(edges)))
        for objective in cfg['base_objectives']:
            spec=dict(family='frozen_joint75',base_objective=objective);resolved=model.controls.resolved(f,spec);scores=model.controls.score(f,vid,spec)
            cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            expected=select_positive_candidates(anchors,scores,resolved['spacing_s'],resolved['score_floor'],cap)
            np.testing.assert_array_equal(expected,model.controls.expected[objective,vid]);old_arrays+=1
            path=decode(edges,scores-resolved['score_floor'],zeros,0.,resolved['spacing_s'],cap)
            value=float(np.sum([scores[np.searchsorted(anchors,t)]-resolved['score_floor'] for t in expected]))
            assert abs(value-path['objective'])<=1e-9;zero_objectives+=1;zero_exact+=int(np.array_equal(expected,path['times']))
    pilots=[]
    with threadpool_limits(limits=2):
        for f in sorted(set(model.folds.values())):
            vid=min(v for v in model.items if model.folds[v]==f);m=model.moments[vid];anchors=archive.anchors[f,vid];edges=np.r_[0,anchors,m.duration]
            c,d,sources=model.prototypes(f,vid);refs=model.references[f,vid]
            independent=np.concatenate([independent_banks[f,r] for r in refs]);np.testing.assert_allclose(c,independent,atol=2e-11,rtol=0)
            methods=[('query_sse',None,None,0.)]+[('reference_alpha'+str(a),c,d,a) for a in cfg['duration_weights']]
            spec=dict(family='frozen_joint75',base_objective='boundary_f1');resolved=model.controls.resolved(f,spec);scores=model.controls.score(f,vid,spec)
            cap=None if resolved['cap_per_min'] is None else math.ceil(m.duration/60*resolved['cap_per_min'])
            for method,templates,lengths,alpha in methods:
                energy=interval_energies(m,edges,templates,lengths,alpha);checks=[]
                for i,j in sorted(set([(0,len(edges)-1),(0,len(edges)//2),(1,2)])):
                    w=direct_weights(m,edges[i],edges[j]);duration=edges[j]-edges[i]
                    if templates is None:
                        center=np.sum(w[:,None]*m.values,axis=0)/duration;expected=float(w@np.sum((m.values-center)**2,axis=1)/60)
                    else:
                        residual=np.asarray([w@np.sum((m.values-center)**2,axis=1) for center in independent]);expected=float(np.min(residual+alpha*duration*np.log(duration/lengths)**2)/60)
                    error=abs(expected-energy[i,j]);assert error<=2e-9,(vid,method,i,j,error)
                    checks.append(dict(start=float(edges[i]),end=float(edges[j]),direct_energy=expected,maximum_error=error))
                paths=[]
                for weight in cfg['pilot_energy_weights']:
                    path=decode(edges,scores-resolved['score_floor'],energy,weight,resolved['spacing_s'],cap);ids=[0]+path['edge_indices']+[len(edges)-1]
                    value=sum(float(scores[i-1]-resolved['score_floor']) for i in path['edge_indices'])-weight*sum(float(energy[i,j]) for i,j in zip(ids,ids[1:]))
                    assert abs(value-path['objective'])<=1e-9 and (cap is None or len(path['times'])<=cap)
                    assert all(b-a>=resolved['spacing_s']-1e-9 for a,b in zip(path['times'],path['times'][1:]))
                    paths.append(dict(weight=weight,times=path['times'].tolist(),objective=path['objective']))
                upper=energy[np.triu_indices(len(edges),1)]
                pilots.append(dict(fold=f,video_id=vid,method=method,intervals=len(upper),energy_sha256=hashlib.sha256(upper.astype('<f8').tobytes()).hexdigest(),minimum=float(upper.min()),maximum=float(upper.max()),direct_checks=checks,paths=paths))
                print(json.dumps(dict(event='interval_pilot',fold=f,video_id=vid,method=method,intervals=len(upper))),flush=True)
    assert len(normalizers)==32 and len(banks)==96 and len(pools)==128 and len(pilots)==16 and old_arrays==zero_objectives==64
    for name,value in [('normalizers.json',normalizers),('training_banks.json',banks),('reference_pools.json',pools),('pilot_checks.json',pilots)]:dump(out/name,value)
    names=['segment_template_energy.py','segment_path_decoder.py','segment_template_inputs.py','probe_segment_templates.py','test_segment_templates.py','config_segment_template_prep.json','SEGMENT_TEMPLATE_PROTOCOL.md','run_segment_template_prep.py']
    proof=dict(status='passed_preparation_only',execution_code_commit=commit,completed_utc=datetime.now(timezone.utc).isoformat(),source_hashes={n:sha(HERE/n) for n in names},inputs=model.receipt,normalizers=32,training_case_banks=96,reference_pools=128,pilot_interval_tables=16,pilot_paths=32,direct_interval_checks=48,control_arrays_exact=64,zero_energy_control_objectives_exact=64,zero_energy_control_arrays_exact=zero_exact,detector_benchmark_run=False,model_calls=0,paid_calls=0,
        scope='Independent direct-frame overlap checks for all training centroids and48interval costs;full candidate DAG pilot,no F1 evaluation. Tiny exact all-path tests validate decoder. No new feature extraction,head or paid call. Whole-video moments use cached half-open sample cells,not exact physical events.',outputs={n:sha(out/n) for n in ['normalizers.json','training_banks.json','reference_pools.json','pilot_checks.json']})
    dump(out/'receipt.json',proof);(out/'README.md').write_text('# Whole-interval template preparation\n\nPreparation only:32normalizers,96training-only banks,128reference pools,16pilot interval tables and32paths.64old controls and zero-energy optimum objectives checked.48interval costs independently use direct fractional-frame subtraction. No detector benchmark or F1 improvement claimed. See receipt.json for source hashes,actual counts and limitations.\n',encoding='utf-8')
    print(json.dumps({k:proof[k] for k in ['status','pilot_interval_tables','direct_interval_checks','zero_energy_control_objectives_exact','zero_energy_control_arrays_exact','detector_benchmark_run']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--diagnostic-id',default='20261020_segment_templates_v1');main(parser.parse_args().diagnostic_id)
