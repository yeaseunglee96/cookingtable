"""Independent real-data ordered half-template preparation,no detector metrics."""
from datetime import datetime,timezone
import hashlib
import json
import subprocess
import math
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from segment_template_inputs import SegmentTemplateInputs
from ordered_segment_energy import ordered_banks,prototypes,energies
from segment_path_decoder import decode
from probe_segment_templates import direct_weights


def main():
    out=HERE/'diagnostics/20261020_ordered_segments_v1';out.mkdir(exist_ok=False)
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    parent_path=HERE/'diagnostics/20261020_segment_templates_v3/receipt.json';parent=json.loads(parent_path.read_text())
    assert parent['status']=='passed_preparation_only' and not parent['detector_benchmark_run']
    assert all(sha(HERE/n)==h for n,h in parent['source_hashes'].items())
    assert all(sha(parent_path.parent/n)==h for n,h in parent['outputs'].items())
    cfg=json.loads((HERE/'config_segment_template_prep.json').read_text());archive=QueryScoreArchive(cfg['score_archive_run']);inputs=SegmentTemplateInputs(archive,cfg)
    assert inputs.receipt==parent['inputs']
    banks=ordered_banks(inputs);independent={};records=[]
    for (f,vid),values in sorted(banks.items()):
        b=inputs.banks[f,vid];m=inputs.moments[vid];expected=[]
        for start,end in zip(b['starts'],b['ends']):
            middle=(start+end)/2;row=[]
            for a,z in [(start,middle),(middle,end)]:
                w=direct_weights(m,a,z);row.append(np.sum(w[:,None]*m.values,axis=0)/(z-a))
            expected.append(row)
        independent[f,vid]=np.asarray(expected);np.testing.assert_allclose(values,independent[f,vid],atol=2e-11,rtol=0)
        records.append(dict(fold=f,video_id=vid,shape=list(values.shape),ordered_centroids_sha256=hashlib.sha256(values.astype('<f8').tobytes()).hexdigest()))
    pilots=[]
    with threadpool_limits(limits=2):
        for f in sorted(set(inputs.folds.values())):
            vid=min(v for v in inputs.items if inputs.folds[v]==f);m=inputs.moments[vid];anchors=archive.anchors[f,vid];edges=np.r_[0,anchors,m.duration]
            c,d=prototypes(inputs,banks,f,vid);direct=np.concatenate([independent[f,r] for r in inputs.references[f,vid]])
            np.testing.assert_allclose(c,direct,atol=2e-11,rtol=0)
            spec=dict(family='frozen_joint75',base_objective='boundary_f1');resolved=inputs.controls.resolved(f,spec);scores=inputs.controls.score(f,vid,spec)
            cap=None if resolved['cap_per_min'] is None else math.ceil(m.duration/60*resolved['cap_per_min'])
            for method,template,lengths,alpha in [('query_half_sse',None,None,0.)]+[('reference_halves_alpha'+str(a),c,d,a) for a in cfg['duration_weights']]:
                energy=energies(m,edges,template,lengths,alpha);checks=[]
                for i,j in sorted(set([(0,len(edges)-1),(0,len(edges)//2),(1,2)])):
                    start,end=edges[i],edges[j];mid=(start+end)/2;w1=direct_weights(m,start,mid);w2=direct_weights(m,mid,end);duration=end-start
                    if template is None:
                        c1=np.sum(w1[:,None]*m.values,axis=0)/(mid-start);c2=np.sum(w2[:,None]*m.values,axis=0)/(end-mid)
                        expected=float((w1@np.sum((m.values-c1)**2,axis=1)+w2@np.sum((m.values-c2)**2,axis=1))/60)
                    else:
                        residual=np.asarray([w1@np.sum((m.values-center[0])**2,axis=1)+w2@np.sum((m.values-center[1])**2,axis=1) for center in direct]);expected=float(np.min(residual+alpha*duration*np.log(duration/lengths)**2)/60)
                    error=abs(expected-energy[i,j]);assert error<=2e-9,(vid,method,error)
                    checks.append(dict(start=float(start),end=float(end),direct_energy=expected,error=error))
                paths=[]
                for weight in cfg['pilot_energy_weights']:
                    p=decode(edges,scores-resolved['score_floor'],energy,weight,resolved['spacing_s'],cap);ids=[0]+p['edge_indices']+[len(edges)-1]
                    value=sum(float(scores[i-1]-resolved['score_floor']) for i in p['edge_indices'])-weight*sum(float(energy[i,j]) for i,j in zip(ids,ids[1:]))
                    assert abs(value-p['objective'])<=1e-9
                    paths.append(dict(weight=weight,times=p['times'].tolist(),objective=p['objective']))
                upper=energy[np.triu_indices(len(edges),1)];pilots.append(dict(fold=f,video_id=vid,method=method,intervals=len(upper),energy_sha256=hashlib.sha256(upper.astype('<f8').tobytes()).hexdigest(),checks=checks,paths=paths))
                print(json.dumps(dict(event='ordered_interval_pilot',fold=f,video_id=vid,method=method,intervals=len(upper))),flush=True)
    assert len(records)==96 and len(pilots)==16
    dump(out/'ordered_banks.json',records);dump(out/'pilot_checks.json',pilots)
    names=['ordered_segment_energy.py','test_ordered_segments.py','SEGMENT_ORDER_EXTENSION.md','probe_ordered_segments.py','run_ordered_segment_prep.py']
    proof=dict(status='passed_preparation_only',execution_code_commit=commit,completed_utc=datetime.now(timezone.utc).isoformat(),parent_preparation_sha256=sha(parent_path),source_hashes={n:sha(HERE/n) for n in names},inputs=inputs.receipt,
        training_ordered_banks=96,training_ordered_template_instances=sum(r['shape'][0] for r in records),pilot_interval_tables=16,direct_interval_checks=48,pilot_paths=32,detector_benchmark_run=False,paid_calls=0,new_encoder_forwards=0,new_trainable_heads=0,
        scope='Fixed chronological halves,not action semantics. Every training centroid-half independently reconstructed;48sampled direct half-residual checks;all candidate intervals in4fixed query pilots. Upstream whole-span normalization/control checks linked,not counted as newly recomputed. No F1 evaluation.',outputs={n:sha(out/n) for n in ['ordered_banks.json','pilot_checks.json']})
    dump(out/'receipt.json',proof);(out/'README.md').write_text('# Ordered segment-template preparation\n\n96training-only half-template banks and16all-interval pilot tables checked;48direct interval cost samples. Synthetic reversal distinguishes fixed time order from whole-span occupancy. This is numerical preparation only,no detector F1 result or semantic-recognition claim. See receipt.json for provenance and limitations.\n',encoding='utf-8')
    print(json.dumps({k:proof[k] for k in ['status','training_ordered_banks','training_ordered_template_instances','pilot_interval_tables','direct_interval_checks','detector_benchmark_run']}),flush=True)


if __name__=='__main__':main()
