"""Actual verified-cache pilot:two sets of64controls,scalar fusions and utility optima."""
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from compare_runs import read_run
from multiscale_fusion_model import MultiscaleFusionBoundaries
from multiscale_fusion_grid import configurations
from multiscale_fusion_sources import source_names
from multiscale_score_fusion import RAW_VIEWS,FORMS,OPERATORS,channel_keys
from relative_context import select_positive_candidates
from verify_calibrated_selection import optimum


def sources():return source_names('probe_multiscale_fusion_adapter.py','multiscale_fusion_model.py','multiscale_fusion_grid.py','config_multiscale_fusion_search.json','config_gated_appearance_search.json','MULTISCALE_FUSION_SEARCH_PROTOCOL.md','MULTISCALE_FUSION_ADAPTER_PROTOCOL.md','MULTISCALE_SCORE_FUSION_PROTOCOL.md')


def main():
    out=HERE/'diagnostics/20261021_multiscale_fusion_adapter_v1';assert not out.exists();names=sources()
    for name in names:
        rel=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+rel],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',rel],cwd=ROOT).strip(),'Commit sources before actual pilot'
    hashes={n:sha(HERE/n) for n in names};cfgpath=HERE/'config_multiscale_fusion_search.json';cfg=json.loads(cfgpath.read_text(encoding='utf-8'))
    grid=HERE/'pipeline_receipts/20261021_multiscale_fusion_grid_v1.json';guard=json.loads(grid.read_text(encoding='utf-8'));assert guard['status']=='passed_grid_preparation_only' and guard['configurations']==10604
    assert all(sha(HERE/n)==h for n,h in guard['source_hashes'].items());assert len(configurations(cfg))==10604
    source=HERE/'runs'/cfg['source_run'];protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'));archive=QueryScoreArchive(protocol['config']['score_archive_run']);model=MultiscaleFusionBoundaries(archive,cfg)
    old_controls=selected_controls=0
    for item in archive.protocol['inputs']:
        fold=archive.protocol['fold_by_video'][item['id']]
        for objective in cfg['base_objectives']:
            spec=dict(family='frozen_joint75',base_objective=objective);resolved=model.resolved(fold,spec);cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            pred=select_positive_candidates(archive.anchors[fold,item['id']],model.score(fold,item['id'],spec),resolved['spacing_s'],resolved['score_floor'],cap)
            np.testing.assert_array_equal(pred,model.expected[objective,item['id']]);old_controls+=1
    _,items,selected,saved=read_run(source);configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    for row in selected:
        vid=row['video_id'];fold=archive.protocol['fold_by_video'][vid];spec=configs[row['config_id']];resolved=model.resolved(fold,spec);cap=None if resolved['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*resolved['cap_per_min'])
        pred=select_positive_candidates(archive.anchors[fold,vid],model.score(fold,vid,spec),resolved['spacing_s'],resolved['score_floor'],cap)
        np.testing.assert_array_equal(pred,saved[row['config_id'],vid]);selected_controls+=1
    rows=[];fusions=mixtures=paths=0;fusion_error=mixture_error=gap=0.
    choices=[(None,1.)]+list(itertools.product(cfg['base_objectives'],cfg['cue_weights']))
    for fold in range(4):
        vid=min(items,key=lambda v:(len(archive.anchors[fold,v]),v));anchors=archive.anchors[fold,vid]
        for raw,form,operator,pm,nm in itertools.product(RAW_VIEWS,FORMS,OPERATORS,cfg['positive_modes'],cfg['negative_modes']):
            keys=channel_keys(raw,form);channels=[model.candidate[fold,vid,view,width,pm,nm] for view,width in keys]
            fn={'mean':statistics.fmean,'median':statistics.median,'maximum':max}[operator];expected=np.asarray([fn([float(values[i]) for values in channels]) for i in range(len(anchors))])
            actual=model.cue(fold,vid,raw,form,operator,pm,nm);error=float(abs(actual-expected).max());assert error<=np.finfo(float).eps*len(keys);fusion_error=max(fusion_error,error);fusions+=1
            for objective,weight in choices:
                spec=dict(family='multiscale_fusion',raw_view=raw,form=form,operator=operator,positive_mode=pm,negative_mode=nm,base_objective=objective,cue_weight=weight,score_floor=.5,spacing_s=1.,cap_per_min=None)
                expected_score=expected if objective is None else (1-weight)*model.score(fold,vid,dict(family='frozen_joint75',base_objective=objective))+weight*expected
                score=model.score(fold,vid,spec);err=float(abs(score-expected_score).max());assert err<=1e-14;mixture_error=max(mixture_error,err);mixtures+=1
                pred=select_positive_candidates(anchors,score,1.,.5,None);utility=score-.5;indices=np.searchsorted(anchors,pred);actual_utility=float(utility[indices].sum());delta=abs(actual_utility-optimum(anchors,utility,1.,None));assert delta<=1e-9;gap=max(gap,delta);paths+=1
            rows.append(dict(fold=fold,video_id=vid,raw_view=raw,form=form,operator=operator,positive_mode=pm,negative_mode=nm,candidates=len(anchors),maximum_independent_fusion_error=error,score_sha256=hashlib.sha256(np.asarray(actual,dtype='<f8').tobytes()).hexdigest()))
    assert old_controls==selected_controls==64 and fusions==288 and mixtures==paths==2016 and len(rows)==288
    assert all(sha(HERE/n)==h for n,h in hashes.items())
    out.mkdir();dump(out/'pilot_checks.json',rows);dump(out/'receipt.json',dict(status='passed_adapter_preparation_only',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_hashes=hashes,config_sha256=sha(cfgpath),grid_receipt_sha256=sha(grid),inputs=model.receipt,old_control_arrays_exact=64,w59_selected_arrays_exact=64,full_candidate_fusions_checked=288,fixed_mixture_arrays_checked=2016,independent_decoder_optima_checked=2016,maximum_fusion_error=fusion_error,maximum_mixture_error=mixture_error,maximum_decoder_utility_gap=gap,pilot_checks_sha256=sha(out/'pilot_checks.json'),detector_metrics_computed=False,paid_calls=0,scope='Four label-blind minimum-anchor queries,all18cue forms/four positive-negative choices/seven fixed blends at1s-spacing0.5floor. Both64control sets exact. Source distances already verified separately;not GT performance or exhaustive postrun matching.'))
    print(json.dumps(dict(status='passed_adapter_preparation_only',old_controls=64,w59_controls=64,fusions=288,mixtures=2016,optima=2016)),flush=True)


if __name__=='__main__':main()
