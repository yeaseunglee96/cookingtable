"""Unsupervised DINO/PELT baselines at unique observation budgets.

Preserve the previous native PELT detections, re-evaluate their paired observations,
and expose both a fixed-score S2 comparison and exact-native-count controls.
"""
import importlib.util
import argparse
import json
import math
import time
import numpy as np
import ruptures as rpt
from run import ROOT,HERE,sha,dump
from train_v2 import cohort_reports,boundary_hits


def load_references(video):
    refs=[]
    for ref in video['references']:
        assert sha(ROOT/ref['review_path'])==ref['review_sha256']
        bounds=sorted({t for s in ref['reviewed_segments'] for t in [s['start_s'],s['end_s']] if .001<t<video['duration_s']-.001})
        refs.append(dict(boundaries=np.asarray(bounds),review_path=ref['review_path'],in_dataset=ref['in_dataset']))
    return refs


def main(args):
    out=HERE/'runs'/args.run
    if out.exists():raise RuntimeError('Output exists')
    out.mkdir(parents=True)
    previous=ROOT/'experiments/boundary_detection/20261020_S15P31E109-90_paper_top10'
    old_run=previous/'runs/20261020_paper5_diff5_v1'
    spec=importlib.util.spec_from_file_location('pinned_task90_methods',previous/'methods.py')
    methods=importlib.util.module_from_spec(spec);spec.loader.exec_module(methods)
    cohort_path=HERE/args.cohort
    cohort=json.loads(cohort_path.read_text(encoding='utf-8'))
    inputs=sorted(cohort['videos'],key=lambda v:not any(r['in_dataset'] for r in v['references']))
    feature_receipts=HERE/args.feature_receipts
    reused_native=json.loads((HERE/args.reuse_native).read_text(encoding='utf-8')) if args.reuse_native else {}
    protocol=dict(jira='S15P31E109-91',status='running',source_sha256=sha(__file__),methods_sha256=sha(previous/'methods.py'),
                  selector_evaluator_sha256=sha(HERE/'train_v2.py'),cohort_sha256=sha(cohort_path),ruptures=rpt.__version__,
                  native_candidate_budgets_per_minute=[1,3,6,12],new_candidate_detection='Same Task90 native KernelCPD RBF, min_size=2, jump=1, 18 penalty bisections; labels/counts absent',
                  observations='For cut index i select clamped i-1 and i+1 on 2fps grid, deduplicate. Keep actual unique counts.',
                  fixed_score_adapter='RBF cuts across the four label-free native budgets weighted by inverse candidate budget, plus 1e-6 normalized DINO novelty as a tie/fill score; identical fixed S2 as learned models.',
                  native_exact_count_controls='Native selections are separately retained; learned S1 and uniform pairs can each be evaluated at precisely these per-video unique counts. No synthetic filler is inserted into native PELT.',
                  reused_detections='32 Task90 per-video native RBF detections, pinned by file hash. These are re-evaluations under A, not new model inference.',
                  new_detections='8 additional videos from pinned DINO extension',paid_calls=0)
    protocol['native_reuse']=dict(path=args.reuse_native,sha256=sha(HERE/args.reuse_native)) if args.reuse_native else None
    dump(out/'protocol.json',protocol)
    items=[];novelty_scores={};rbf_scores={};native={};receipts={}
    for video in inputs:
        waiting=0
        while True:
            fr=json.loads(feature_receipts.read_text(encoding='utf-8'))
            if video['id'] in fr:break
            if waiting>=3600:raise RuntimeError('Feature extraction wait timed out')
            if waiting%60==0:print(json.dumps(dict(waiting_for_feature=video['id'],seconds=waiting)),flush=True)
            time.sleep(5);waiting+=5
        rec=fr[video['id']];path=ROOT/rec['path'];assert sha(path)==rec['sha256']
        with np.load(path) as data:x=np.ascontiguousarray(data['dino_mean'],dtype=np.float64);times=data['times'].copy()
        nov=methods.novelty(x,10)
        old_path=old_run/'per_video_predictions'/(video['id']+'.json')
        started=time.perf_counter()
        if video['id'] in reused_native:
            predictions={b:s['cuts'] for b,s in reused_native[video['id']].items()}
            receipt=dict(reused=True,source=args.reuse_native,sha256=sha(HERE/args.reuse_native))
        elif old_path.exists():
            saved=json.loads(old_path.read_text(encoding='utf-8'))
            predictions=saved['predictions']['dino_pelt_rbf_budget']
            receipt=dict(reused=True,source=old_path.relative_to(ROOT).as_posix(),sha256=sha(old_path))
        else:
            algo=rpt.KernelCPD(kernel='rbf',min_size=2,jump=1).fit(x)
            predictions={};metadata={}
            for b in [1,3,6,12]:
                cap=math.ceil(video['duration_s']*b/60)
                indices,info=methods.budget_pelt(algo,cap,18)
                predictions[str(b)]=[i/2 for i in indices];metadata[str(b)]=info
            receipt=dict(reused=False,penalty_search=metadata,seconds=time.perf_counter()-started)
        score=np.zeros(len(times));native[video['id']]={}
        for budget,cut_times in predictions.items():
            indices=np.rint(np.asarray(cut_times)*2).astype(int)
            for i in indices:score[i]+=1/float(budget)
            selected=sorted({int(np.clip(j,0,len(times)-1)) for i in indices for j in [i-1,i+1]})
            native[video['id']][budget]=dict(cuts=cut_times,selected_indices=selected,selected_frames=len(selected),
                                             actual_fps=len(selected)/video['duration_s'])
        score+=1e-6*nov/max(float(nov.max()),1e-10)
        rbf_scores[video['id']]=score;novelty_scores[video['id']]=nov
        item=dict(id=video['id'],duration_s=video['duration_s'],times=times,references=load_references(video))
        items.append(item);receipts[video['id']]=dict(feature_sha256=rec['sha256'],detection=receipt)
        dump(out/'native_rbf_selections.json',native);dump(out/'receipts.json',receipts)
        print(json.dumps(dict(video=video['id'],completed=len(items),reused=receipt['reused'])),flush=True)
    summary={}
    for name,pred,options in [('uniform_frames',{},dict(uniform=True)),('uniform_pairs',{},dict(uniform_pairs=True)),
                              ('dino_novelty',novelty_scores,{}),('dino_pelt_rbf_persistence',rbf_scores,{})]:
        summary[name]=cohort_reports(items,pred,details=True,**options)
    dump(out/'summary.json',summary)
    np.savez_compressed(out/'dino_novelty_scores.npz',**novelty_scores)
    np.savez_compressed(out/'rbf_persistence_scores.npz',**rbf_scores)
    assert sha(__file__)==protocol['source_sha256'] and sha(previous/'methods.py')==protocol['methods_sha256']
    assert sha(HERE/'train_v2.py')==protocol['selector_evaluator_sha256']
    protocol.update(status='completed',videos=len(items));dump(out/'protocol.json',protocol)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',default='20261020_nonlearned_dino_rbf_v1')
    p.add_argument('--cohort',default='runs/20261020_cohort_audit_v1/cohort.json')
    p.add_argument('--feature-receipts',default='runs/20261020_dino40_extension_v1/receipts.json');p.add_argument('--reuse-native')
    main(p.parse_args())
