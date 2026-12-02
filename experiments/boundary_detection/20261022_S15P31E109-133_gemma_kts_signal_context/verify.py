"""Audit exclusions, normalization, selection, matching and label-free CPU replay."""
import argparse
import ast
import pathlib
import subprocess
import numpy as np
import torch
import core_snapshot as c
import run as experiment
from predict import infer
from signals import feature_channels, prefix_stats, segment_cost, kts_cuts

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def greedy(pred,ref,tol):
    a=b=tp=0;pred=sorted(pred);ref=sorted(ref)
    while a<len(pred) and b<len(ref):
        if pred[a]<ref[b]-tol-1e-9:a+=1
        elif ref[b]<pred[a]-tol-1e-9:b+=1
        else:tp+=1;a+=1;b+=1
    return tp,len(pred)-tp,len(ref)-tp


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();out=HERE/'runs'/a.run
    torch.set_num_threads(4)
    cfg=c.read(HERE/'config.yaml');protocol=c.read(out/'protocol.json');freeze=c.read(out/'selection_freeze.json')
    for name,h in protocol['source_hashes'].items():
        assert c.sha(HERE/name)==c.sha(out/'source'/name)==h
    for name,h in freeze['checkpoints'].items():assert c.sha(out/name)==h
    assert c.sha(out/'protocol.json')==freeze['protocol_sha256']
    assert c.sha(out/'validation_results.json')==freeze['validation_results_sha256']
    assert freeze['test_forward_count_before_freeze']==0
    training,split,receipts,audit=experiment.load_data(cfg)
    assert receipts==protocol['input_receipts']
    assert audit['reviewed_true_segments']==451
    byid={i['id']:i for s in split for i in split[s]}
    trainids={i['id'] for i in split['train']};validids={i['id'] for i in split['validation']};testids={i['id'] for i in split['test']}
    curves=np.load(out/'signal_curves.npz');oof=np.load(out/'oof_scores.npz')
    for i in split['train']:
        np.testing.assert_array_equal(oof[i['id']],curves['tcn__'+i['id']])
    for s in split:
        for i in split[s]:
            np.testing.assert_array_equal(i['times'],curves['times__'+i['id']])
            for arm in cfg['arms']:
                i['x'][arm]=feature_channels(curves['tcn__'+i['id']],curves['kts__'+i['id']],arm)
    fitfiles=list(out.rglob('receipt.json'));assert len(fitfiles)==18
    for receipt_path in fitfiles:
        r=c.read(receipt_path);tr={v for v in r['train_ids']};va=set(r['validation_ids']);path=receipt_path.relative_to(out).as_posix()
        assert tr<=trainids and not tr&testids and not va&testids
        if path.startswith('base_oof/'):
            fold=int(receipt_path.parents[1].name.removeprefix('fold'))
            auditfold=c.read(out/'oof_audit.json')['folds'][fold]
            assert tr==set(auditfold['train_ids']) and va==tr
            assert not {byid[v]['group'] for v in tr}&{byid[v]['group'] for v in auditfold['held_ids']}
            assert r['best_step']==400
        elif path.startswith('base_full/'):
            assert tr==trainids and va==trainids and r['best_step']==400
        else:
            assert tr==trainids and va==validids
            best=min(r['history'],key=lambda v:v['validation_bce'])
            assert best['step']==r['best_step'] and best['validation_bce']==r['best_validation_bce']
        ck=torch.load(receipt_path.parent/'best.pt',map_location='cpu',weights_only=False)
        # Preserve original training order; accumulation roundoff depends on order.
        joined=np.concatenate([byid[v]['x'][r['arm']][byid[v]['mask']] for v in r['train_ids']])
        np.testing.assert_array_equal(joined.mean(0),ck['mean'])
        np.testing.assert_array_equal(np.maximum(joined.std(0),.01),ck['std'])
    # Independently compare our prefix-feature DP with historical Gram-matrix DP.
    historical=ROOT/'experiments/boundary_detection/20261020_s1bench_unified/s1bench/methods.py'
    tree=ast.parse(historical.read_text(encoding='utf-8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='kts_boundaries')
    namespace={'np':np};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(historical),'exec'),namespace)
    rng=np.random.default_rng(133)
    for _ in range(20):
        e=rng.normal(size=(25,7));pfx,q=prefix_stats(e)
        for k in [1,2,3]:
            old=list(map(int,namespace['kts_boundaries'](e,k)));new=kts_cuts(e,[k])[k]
            objective=lambda cuts:sum(float(segment_cost(pfx,q,x,y)) for x,y in zip([0,*cuts],[*cuts,25]))
            assert abs(objective(old)-objective(new))<1e-8
    valscores=np.load(out/'validation_scores.npz')
    vmap={m:{i['id']:valscores[m+'__'+i['id']] for i in split['validation']} for m in freeze['thresholds']}
    thresholds,grid=experiment.choose_thresholds(split['validation'],vmap,cfg)
    assert thresholds==freeze['thresholds'] and grid==c.read(out/'validation_grid.json')
    primary=[v for v in c.read(out/'validation_results.json') if v['policy']=='threshold' and v['tolerance']==1]
    assert sorted(primary,key=lambda r:(-r['f1'],r['fp'],r['method']))[0]['method']==freeze['selected_method']
    matching_rows=0
    for splitname in ['validation','test']:
        pred=c.read(out/f'{splitname}_predictions.json');rows=c.read(out/f'{splitname}_results.json')
        for r in pred:
            expected=greedy(r['times'],byid[r['id']]['bounds'],r['tolerance'])
            assert expected==(r['tp'],r['fp'],r['fn']);matching_rows+=1
        for r in rows:
            subset=[v for v in pred if all(v[k]==r[k] for k in ['method','policy','tolerance'])]
            totals=[sum(v[k] for v in subset) for k in ['tp','fp','fn']]
            assert c.metric(*totals)=={k:r[k] for k in c.metric(*totals)}
    # Inference accepts label-free aligned caches only. No CSV/review/cohort read by infer().
    aligned=out/'label_free_inputs';aligned.mkdir(exist_ok=False)
    testscores=np.load(out/'test_scores.npz');maximum=0.;replayed=0
    for i in split['test']:
        receipt=next(r for r in receipts if r['id']==i['id'])
        with np.load(ROOT/receipt['gemma_path'],allow_pickle=False) as z:
            path=aligned/(i['id']+'.npz');np.savez_compressed(path,frames=z['frames'][:len(i['times'])],timestamps=z['timestamps'][:len(i['times'])])
        t,ss,events,cuts=infer(out,path,i['duration_s'],'cpu')
        for m,s in ss.items():
            err=float(np.max(np.abs(s-testscores[m+'__'+i['id']])))
            maximum=max(maximum,err);assert err<1e-5,(i['id'],m,err)
            ref=next(v['times'] for v in c.read(out/'test_predictions.json') if v['id']==i['id'] and v['method']==m and v['policy']=='threshold' and v['tolerance']==1)
            assert events[m]==ref
        replayed+=1
    tests=subprocess.run([__import__('sys').executable,str(HERE/'tests.py')],capture_output=True,text=True)
    (out/'tests.log').write_text(tests.stdout+tests.stderr,encoding='utf-8');assert tests.returncode==0
    c.dump(out/'verification.json',dict(status='PASS',utc=c.now(),source_and_checkpoint_hashes=True,all_input_hashes_unchanged=True,
           individually_reviewed_true_segments=451,source_group_exclusion=True,normalizers_recomputed=18,
           validation_selection_reproduced=True,independent_greedy_matching_rows=matching_rows,
           historical_gram_dp_equivalence_cases=60,label_free_cpu_replayed_videos=replayed,
           maximum_cpu_gpu_score_error=maximum,mathematical_tests=6,
           limitations='Independent calculations in same agent session; no independent human/agent review claimed',
           verification_source_sha256=c.sha(__file__),historical_kts_source_sha256=c.sha(historical)))
    print(c.read(out/'verification.json'))


if __name__=='__main__':main()
