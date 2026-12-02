"""Reconstruct completed W32 scores,then audit raw candidate ranking without tuning."""
import argparse
from datetime import datetime,timezone
import gzip
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table
from context_transfer import context
from context_neighbor_pool import nearest_k_squared,pooled_ratio
from spatial_context_input import attach_spatial
from proposal_context import source_support,mix_score,select_weighted_candidates
from boundary_ranking import ranking_curve


def main(diagnostic):
    source=HERE/'runs/20261020_wave32_proposal_context32'
    assert json.loads((source/'proposal_membership_validation.json').read_text(encoding='utf-8'))['status']=='passed'
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'));items=protocol['inputs'];cfg=protocol['config']
    selected={r['fold']:r for r in json.loads((source/'selected_by_fold.json').read_text(encoding='utf-8')) if r['objective']=='boundary_f1'}
    assert len(selected)==4 and len(items)==32
    out=HERE/'diagnostics'/diagnostic;out.mkdir(exist_ok=False)
    deps=['search.py','context_transfer.py','context_neighbor_pool.py','spatial_context_input.py','proposal_context.py','boundary_ranking.py']
    receipt=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        execution_source_sha256=sha(Path(__file__)),dependencies={name:sha(HERE/name) for name in deps},
        source_run=source.name,source_protocol_sha256=sha(source/'protocol.json'),source_predictions_sha256=sha(source/'predictions.jsonl.gz'),
        input_metadata={name:sha(source/name) for name in ['selected_by_fold.json','proposal_pools.json','exemplar_banks.json','reference_pools.json','proposal_membership_validation.json']},
        scope='Fixed W32 main-F1 selected-score reconstruction and raw-candidate ranking diagnosis. No new detector,threshold tuning,model call or independent final test.',new_encoder_forwards=0,paid_calls=0)
    dump(out/'protocol.json',receipt)
    data={};classic={};old=json.loads((SNAPSHOT/'feature_receipts.json').read_text(encoding='utf-8'))
    for item in items:
        vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256']
        r=protocol['feature_receipts'][vid];assert sha(ROOT/r['source'])==r['sha256']
        with np.load(ROOT/r['source']) as cache:data[vid]={key:cache[key].copy() for key in cache.files}
        r=old[vid];assert sha(ROOT/r['source'])==r['sha256']
        with np.load(ROOT/r['source']) as cache:classic[vid]=base.signals({key:cache[key].copy() for key in cache.files})['hsv_full']
    spatial=attach_spatial(data,items,cfg)
    assert spatial['records']==protocol['spatial_features']['records']
    pools={(r['outer_fold'],r['video_id']):r for r in json.loads((source/'proposal_pools.json').read_text(encoding='utf-8'))}
    banks={(r['outer_fold'],r['video_id'],r['window_s'],r['negative_mode']):r for r in json.loads((source/'exemplar_banks.json').read_text(encoding='utf-8'))}
    refs={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in json.loads((source/'reference_pools.json').read_text(encoding='utf-8'))}
    expected={}
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);fold=protocol['fold_by_video'][r['video_id']]
            if r['config_id']==selected[fold]['config_id']:
                assert r['video_id'] not in expected;expected[r['video_id']]=r['times_s']
    assert len(expected)==32
    descriptor={};records=[];checks=[]
    by_id={item['id']:item for item in items}
    def vectors(vid,encoder,window):
        key=vid,encoder,window
        if key not in descriptor:descriptor[key]=context(data[vid][encoder],window,'transition')
        return descriptor[key]
    with threadpool_limits(limits=2):
        for item in items:
            vid=item['id'];fold=protocol['fold_by_video'][vid];spec=selected[fold]['configuration']
            encoder=spec['encoder'];window=spec['window_s'];mode=spec['negative_mode'];pairs=[]
            for ref in refs[fold,vid]:
                assert protocol['fold_by_video'][ref]!=fold and by_id[ref]['source_group']!=item['source_group']
                bank=banks[fold,ref,window,mode];q=vectors(vid,encoder,window);r=vectors(ref,encoder,window)
                pairs.append((nearest_k_squared(q,r[bank['positive_indices']],3),nearest_k_squared(q,r[bank['background_indices']],3)))
            score=pooled_ratio(pairs,3);pool=pools[fold,vid];anchors=np.asarray(pool['union_times_s'],float)
            template=np.interp(anchors,data[vid]['times'],score)
            hsv=np.interp(anchors,data[vid]['times'],base.rank(classic[vid]))
            votes=source_support(anchors,[(r['source'],r['times_s']) for r in pool['sources']],cfg['support_radius_s'])
            mixed=mix_score(template,hsv,votes,spec['mixture'])
            cap=None if spec['cap_per_min'] is None else math.ceil(item['duration_s']/60*spec['cap_per_min'])
            predicted=select_weighted_candidates(anchors,mixed,spec['spacing_s'],spec['score_floor'],cap)
            np.testing.assert_array_equal(predicted,expected[vid])
            checks.append(dict(video_id=vid,fold=fold,config_id=selected[fold]['config_id'],candidate_count=len(anchors),saved_selected_timestamps_exact=True))
            records.extend(dict(video_id=vid,time_s=float(t),score=float(s),template_score=float(a),hsv_rank=float(h),support_fraction=float(v)) for t,s,a,h,v in zip(anchors,mixed,template,hsv,votes))
            print(json.dumps(dict(event='selected_score_reconstructed',video_id=vid,completed=len(checks),candidates=len(anchors))),flush=True)
    assert len(records)==6807 and len({(r['video_id'],r['time_s']) for r in records})==6807
    truth={item['id']:[b['time_s'] for b in item['boundaries']] for item in items};assert sum(map(len,truth.values()))==419
    curve,ap=ranking_curve(records,truth);other,independent_ap=ranking_curve(records,truth,True)
    assert curve==other and ap==independent_ap
    equal_curve,equal_ap=ranking_curve([dict(r,score=0.) for r in records],truth)
    video=[]
    for item in items:
        vid=item['id'];rows=[r for r in records if r['video_id']==vid]
        one,one_ap=ranking_curve(rows,{vid:truth[vid]});other,other_ap=ranking_curve(rows,{vid:truth[vid]},True)
        assert one==other and one_ap==other_ap
        density=len(truth[vid])/item['duration_s']*60
        video.append(dict(video_id=vid,source_group=item['source_group'],density_per_min=density,
            density_bucket='sparse' if density<2 else 'middle' if density<4 else 'dense',
            average_precision=one_ap,candidates=len(rows),n_ref=len(truth[vid]),max_one_to_one_coverage=one[-1]['recall']))
    slices=[dict(density_bucket=bucket,videos=len([r for r in video if r['density_bucket']==bucket]),
        mean_video_average_precision=float(np.mean([r['average_precision'] for r in video if r['density_bucket']==bucket]))) for bucket in ['sparse','middle','dense']]
    table(out/'candidate_scores.csv',records);table(out/'precision_recall.csv',curve);table(out/'per_video.csv',video);table(out/'density_slices.csv',slices)
    dump(out/'score_reconstruction_validation.json',dict(status='passed',videos=32,selected_timestamp_arrays_exact=32,candidate_scores=6807,checks=checks,
        scope='Reconstructed original W32 selected score rule and exact saved DP output for every video;not new model inference.'))
    summary=dict(status='passed',pooled_one_to_one_ap=ap,macro_video_one_to_one_ap=float(np.mean([r['average_precision'] for r in video])),
        all_equal_score_one_to_one_ap=equal_ap,maximum_one_to_one_recall=curve[-1]['recall'],covered_reference_boundaries=curve[-1]['tp'],
        global_threshold_groups=len(curve),independent_solvers='SciPy sparse maximum bipartite matching and NetworkX Hopcroft-Karp at every threshold group',
        density_slices=slices,source_reconstruction_sha256=sha(out/'score_reconstruction_validation.json'),new_encoder_forwards=0,paid_calls=0,
        warning='All-points precision-envelope AP on raw candidates before spacing/caps;duplicates compete. Pooled fold-selected scores are not cross-video calibrated. AP is not F1 or new detector performance;no GT-derived threshold deployed.')
    assert sha(Path(__file__))==receipt['execution_source_sha256'] and all(sha(HERE/name)==digest for name,digest in receipt['dependencies'].items())
    dump(out/'validation.json',summary)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams['svg.hashsalt']='boundary-ranking-90-v1'
    fig,ax=plt.subplots(figsize=(8,5))
    ax.step([0]+[r['recall'] for r in curve],[curve[0]['precision_envelope']]+[r['precision_envelope'] for r in curve],where='pre',label=f'Raw candidate envelope AP {ap:.1%}')
    ax.scatter([equal_curve[-1]['recall']],[equal_curve[-1]['precision']],label='All scores equal on same candidates',marker='x')
    ax.set(xlabel='One-to-one recall (+/-1s)',ylabel='One-to-one precision',xlim=(0,1),ylim=(0,1),title='W32 fixed score rules; raw frozen proposals; development-exposed')
    ax.legend();fig.tight_layout();fig.savefig(out/'precision_recall.svg',metadata={'Date':None});fig.savefig(out/'precision_recall.png',dpi=140);plt.close(fig)
    lines=['# W32 fixed-candidate ranking diagnosis','',summary['warning'],'',
        f'Pooled one-to-one AP: {ap:.2%};mean video AP: {summary["macro_video_one_to_one_ap"]:.2%};all-equal-score AP on same universe: {equal_ap:.2%}.',
        f'Candidate coverage is{curve[-1]["tp"]}/419 references,not a deployable detector result. Original32 selected DP timestamp arrays reproduced exactly. No new encoder forward or paid call.',
        '', '| Human density | Videos | Mean video AP |','|---|---:|---:|']
    for row in slices:lines.append(f'| {row["density_bucket"]} | {row["videos"]} | {row["mean_video_average_precision"]:.2%} |')
    lines+=['','![Raw candidate precision-recall envelope](precision_recall.svg)','',
        'Every exact score tie is included as one threshold group. Every threshold TP count was independently matched by two algorithms. Uncovered GT stays in the recall denominator. Labels and tolerance unchanged.','',
        'This adds a ranking diagnostic to precision/recall/F1,density slices,FP/minute and symmetric IoU. It cannot replace actual selected-boundary evaluation,prove semantic detail is bad,or establish independent generalization. No semantic class AP is inferred from boundary-only outputs.','',
        '[All candidate scores](candidate_scores.csv),[threshold curves](precision_recall.csv),[per-video AP](per_video.csv),[reconstruction evidence](score_reconstruction_validation.json),[matching validation](validation.json).']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8');print(json.dumps(summary))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--diagnostic',required=True);args=parser.parse_args()
    target=HERE/'diagnostics'/args.diagnostic;existed=target.exists()
    try:main(args.diagnostic)
    except Exception as error:
        if not existed and target.exists():dump(target/'execution_failure.json',dict(status='failed_partial_diagnostic_preserved',exception_type=type(error).__name__,message=str(error),new_encoder_forwards=0,paid_calls=0))
        raise
