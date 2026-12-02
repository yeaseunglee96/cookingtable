"""All original controls and independent full-candidate pilot means/scores/optima."""
import json
import math
import subprocess
import numpy as np
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from motion_boundary_model import MotionBoundaries
from motion_boundary_grid import configurations
from relative_context import select_positive_candidates
from verify_calibrated_selection import optimum


def main():
    out=HERE/'diagnostics/20261021_motion_boundary_adapter_v1';out.mkdir(exist_ok=False)
    cfgpath=HERE/'config_motion_boundary_search.json';cfg=json.loads(cfgpath.read_text())
    archive=QueryScoreArchive(cfg['score_archive_run']);model=MotionBoundaries(archive,cfg)
    prep=HERE/'diagnostics'/cfg['preparation']
    banks={(r['outer_fold'],r['video_id']):r for r in json.loads((prep/'case_banks.json').read_text())}
    pools={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in json.loads((prep/'reference_pools.json').read_text())}
    controls=means_checked=scores_checked=paths=0;score_error=mean_error=gap=0.;rows=[]
    for item in archive.protocol['inputs']:
        f=archive.protocol['fold_by_video'][item['id']]
        for objective in cfg['base_objectives']:
            spec=dict(family='frozen_joint75',base_objective=objective);score=model.score(f,item['id'],spec);resolved=model.resolved(f,spec)
            cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            pred=select_positive_candidates(archive.anchors[f,item['id']],score,resolved['spacing_s'],resolved['score_floor'],cap)
            np.testing.assert_array_equal(pred,model.expected[objective,item['id']]);controls+=1
    with threadpool_limits(limits=2):
        for fold in range(4):
            vid=min(model.inputs.items,key=lambda v:(len(archive.anchors[fold,v]),v));anchors=archive.anchors[fold,vid];refs=pools[fold,vid]
            model.prepare_fold(fold,[model.inputs.items[vid]])
            for view in cfg['views']:
                for window in cfg['half_widths_s']:
                    q=model.inputs.query_features(fold,vid,view,window);record=model.records[fold,vid,view,window]
                    independent={};chunks={m:[] for m in ['exact','augmented','uniform','proposals']};ids=[];n=0
                    for ref in refs:
                        bank=banks[fold,ref]
                        for mode in ['exact','augmented']:
                            centers=bank['positive_times'] if mode=='exact' else bank['augmented_times']
                            chunks[mode].append(model.inputs.features(ref,view,window,centers))
                        ids.extend((np.asarray(bank['augmented_event_index'],int)+n).tolist());n+=len(bank['positive_times'])
                        for mode in ['uniform','proposals']:chunks[mode].append(model.inputs.features(ref,view,window,bank['negatives'][mode]))
                    for mode,parts in chunks.items():
                        values=np.concatenate(parts);distances=cdist(q,values,metric='sqeuclidean')
                        if mode=='augmented':
                            eventids=np.asarray(ids);distances=np.column_stack([distances[:,eventids==i].min(axis=1) for i in range(n)])
                        nearest=np.sort(distances,axis=1)[:,:min(3,distances.shape[1])].mean(axis=1)
                        name=('p_' if mode in ['exact','augmented'] else 'n_')+mode
                        np.testing.assert_allclose(nearest,record[name],atol=1e-9,rtol=0)
                        independent[name]=nearest;mean_error=max(mean_error,float(np.max(abs(nearest-record[name]))));means_checked+=1
                    for pm in cfg['positive_modes']:
                        for nm in cfg['negative_modes']:
                            expected=np.asarray([b/(a+b) if a+b>1e-12 else .5 for a,b in zip(independent['p_'+pm],independent['n_'+nm])])
                            actual=model.cues[fold,vid,view,window,pm,nm]
                            np.testing.assert_allclose(actual,expected,atol=2e-7,rtol=0)
                            err=float(np.max(abs(actual-expected)));score_error=max(score_error,err);scores_checked+=1
                            for base,weight in [(None,1.),('boundary_f1',.5)]:
                                spec=dict(family='motion_boundary',view=view,half_width_s=window,positive_mode=pm,negative_mode=nm,
                                    base_objective=base,cue_weight=weight,score_floor=.5,spacing_s=1.,cap_per_min=None)
                                score=model.score(fold,vid,spec);pred=select_positive_candidates(anchors,score,1.,.5,None)
                                utility=score-.5;indices=np.searchsorted(anchors,pred);actual_utility=float(utility[indices].sum())
                                delta=abs(actual_utility-optimum(anchors,utility,1.,None));assert delta<=1e-9;gap=max(gap,delta);paths+=1
                            rows.append(dict(fold=fold,video_id=vid,view=view,half_width_s=window,positive_mode=pm,negative_mode=nm,
                                candidates=len(anchors),maximum_independent_score_error=err))
    assert controls==64 and means_checked==scores_checked==288 and paths==576 and len(model.records)==72 and len(model.cues)==288
    assert len(configurations(cfg))==4556
    dump(out/'pilot_checks.json',rows)
    names=['probe_motion_boundary_adapter.py','motion_boundary_model.py','motion_boundary_grid.py',
        'config_motion_boundary_search.json','MOTION_BOUNDARY_SEARCH_PROTOCOL.md','motion_boundary_inputs.py',
        'motion_temporal_features.py','temporal_boundary_model.py','temporal_boundary_banks.py',
        'relative_context.py','proposal_context.py','verify_calibrated_selection.py']
    proof=dict(status='passed',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in names},config_sha256=sha(cfgpath),inputs=model.receipt,
        control_arrays_exact=controls,full_candidate_mean_arrays_checked=means_checked,full_candidate_score_arrays_checked=scores_checked,
        independent_decoder_optima_checked=paths,maximum_mean_error=mean_error,maximum_score_error=score_error,
        maximum_decoder_utility_gap=gap,configurations=4556,pilot_checks_sha256=sha(out/'pilot_checks.json'),
        detector_metrics_computed=False,paid_calls=0,
        scope='Label-blind minimum-anchor query per each outer fold/all18feature profiles;direct SciPy distances,independent event grouping/ratios and utility optimizer. Not GT performance or exhaustive postrun verification.')
    dump(out/'receipt.json',proof);print(json.dumps({k:v for k,v in proof.items() if k not in ['source_hashes','inputs','scope']}),flush=True)


if __name__=='__main__':main()
