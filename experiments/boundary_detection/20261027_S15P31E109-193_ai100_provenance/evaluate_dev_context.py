"""Predeclared label-derived boundary diagnostic on the fixed exposed120s source.

No inference, threshold fit, semantic label normalization or provider benchmark.
The personal-human references are evaluation-only and never enter AGY inputs.
"""
import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from audit_candidate_support import counts
from prepare_context import HERE, WS, dump, sha
from dev_context_pilot import ROOT, VIDEO, DEVELOPMENT_ID, read

FROZEN=WS/'S15P31E109/experiments/boundary_detection/20261026_S15P31E109-193_human_dev/runs/frozen_v3'


def prepare():
    path=ROOT/'evaluation-protocol.json'
    if path.exists():
        assert read(path)['code_sha256']==sha(Path(__file__))
        return
    dump(path,{'created_at':datetime.now(timezone.utc).isoformat(),'task':'S15P31E109-193',
        'source_sha256':VIDEO,'development_id':DEVELOPMENT_ID,'code_sha256':sha(Path(__file__)),
        'reference_results_sha256':sha(FROZEN/'results.json'),
        'reference_protocol_sha256':sha(FROZEN/'protocol.json'),
        'evaluator_sha256':sha(FROZEN/'source/05_ai50_evaluate.py'),
        'feature_mask_sha256':sha(FROZEN/'features'/(DEVELOPMENT_ID+'.npz')),
        'primary_tolerance_s':3,'secondary_tolerances_s':[1,5],
        'prediction_rule':'Every exact adjacent English-label string change, at nominal target_time_s, only where the unchanged frozen evaluation mask permits it. No synonym merge, confidence threshold, NMS or output cap.',
        'reference_rule':'Original frozen personal-human shared internal interval edges including identical-text joins. Same cached baseline/mobile predictions and original maximum-cardinality evaluator.',
        'quality_scope':'Boundary-location agreement with exposed personal-human references only; not semantic/recipe accuracy, new human review or an independent heldout/provider benchmark.',
        'FP_scope':'FP means unmatched relative to this reference boundary policy; not proof that a visible brief event was fabricated.',
        'selection':'Next member of preexisting duration-selected dev3; previous control/reference outputs already exposed. No blind or causalprompt-ablation claim.',
        'completion_gate':'All120schema/frameSHA/originalPTS/actualJPEG/context receipts and native complete status required before scoring. Never treat partialcoverage as whole-video evaluation.',
        'new_model_calls':0,'new_fits':0,'timing_scope':'Local saved-output metric computation only; generation clocks remain separately measured.'})


def evaluate():
    prepare();protocol=read(ROOT/'evaluation-protocol.json')
    assert sha(FROZEN/'results.json')==protocol['reference_results_sha256']
    assert sha(FROZEN/'features'/(DEVELOPMENT_ID+'.npz'))==protocol['feature_mask_sha256']
    native=read(ROOT/'contextual-label-draft.json');audit=read(ROOT/'audit-final.json')
    assert native['status']=='complete' and audit['status']=='PASS'
    assert audit['validated_samples']==audit['image_tool_receipts']==120
    assert native['source']['video_sha256']==VIDEO and native['human_reviewed'] is False
    saved=read(FROZEN/'results.json')
    controls={m:next(x for x in saved[m]['per_clip'] if x['id']==DEVELOPMENT_ID) for m in ('baseline','mobile')}
    refs=controls['baseline']['references_s'];assert refs==controls['mobile']['references_s']
    with np.load(FROZEN/'features'/(DEVELOPMENT_ID+'.npz'),allow_pickle=False) as z:
        times=z['timestamps_s'].copy();mask=z['evaluation_mask'].astype(bool)
    observations=native['observations']
    assert len(observations)==len(times)==len(mask)==120
    assert np.allclose(times,[x['normalized_pts_time_s'] for x in observations],atol=1e-6,rtol=0)
    proposed=[i for i in range(1,120) if observations[i]['label']!=observations[i-1]['label']]
    prediction=[float(observations[i]['target_time_s']) for i in proposed if mask[i]]
    tree=ast.parse((FROZEN/'source/05_ai50_evaluate.py').read_text(encoding='utf-8'))
    functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('match_boundaries','counts_metric')]
    scope={};exec(compile(ast.Module(body=functions,type_ignores=[]),'<pinned-original-matching>','exec'),scope)
    methods={m:controls[m]['predictions_s'] for m in controls}
    methods['contextual_exact_label_grid']=prediction
    results={};checks=0
    for method,pred in methods.items():
        metrics={}
        for tolerance in (1,3,5):
            pair=scope['match_boundaries'](pred,refs,tolerance)
            actual={'tp':len(pair),'fp':len(pred)-len(pair),'fn':len(refs)-len(pair)}
            assert counts(pred,refs,tolerance)==actual;checks+=1
            metrics[str(tolerance)]=scope['counts_metric'](actual['tp'],actual['fp'],actual['fn'])
            if method in controls:assert metrics[str(tolerance)]==controls[method]['metrics'][str(tolerance)]
        results[method]={'predictions_s':pred,'metrics':metrics,'prediction_count':len(pred)}
    dump(ROOT/'boundary-diagnostic.json',{'created_at':datetime.now(timezone.utc).isoformat(),
        'protocol_sha256':sha(ROOT/'evaluation-protocol.json'),'native_draft_sha256':sha(ROOT/'contextual-label-draft.json'),
        'references_s':refs,'reference_count':len(refs),'methods':results,
        'raw_exact_label_change_indices':proposed,'masked_out_indices':[i for i in proposed if not mask[i]],
        'independent_maxmatching_checks':checks,'historical_controls_reproduced':True,
        'source_and_mask_timestamps_match':True,'new_inferences_for_evaluation':0,
        'adopted':False,'quality_scope':protocol['quality_scope'],
        'limitations':['Different prediction counts/representation/provider identity not established: descriptive agreement, not causal model superiority.',
                       'One exposed120s source; do not pool with different-prompt107s as an independent final score.',
                       'No interpretation of unmatched boundaries as false ingredients or fake cooking events.']})
    print({m:r['metrics']['3'] for m,r in results.items()})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','evaluate'])
    command=parser.parse_args().command
    prepare() if command=='prepare' else evaluate()
