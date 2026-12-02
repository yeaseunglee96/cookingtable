"""Nested group-excluded base scores -> numeric temporal signal learning."""
import argparse
import copy
import pathlib
import subprocess
import time
import traceback
import numpy as np
import torch
import core_snapshot as c
from signals import kts_signals, feature_channels, threshold_events

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def load_data(cfg):
    training = c.read(ROOT / cfg['base_protocol'])['config']
    items, receipts, _, audit = c.load_inputs(training)
    source = c.read(ROOT / cfg['split_source'])
    byid = {i['id']: i for i in items}; split = {s: [] for s in ['train', 'validation', 'test']}
    for v in source['videos']:
        i = byid[v['id']]; r = next(r for r in receipts if r['id'] == i['id'])
        assert i['group'] == v['source_group'] and r['oid'] == v['oid']
        assert r['review_sha256'] == v['review_sha256'] and r['csv_sha256'] == v['csv_sha256']
        np.testing.assert_array_equal(i['bounds'], v['boundaries'])
        split[v['split']].append(i)
    assert [len(split[s]) for s in split] == [22, 4, 6]
    assert [sum(len(i['bounds']) for i in split[s]) for s in split] == [289, 84, 46]
    groups = {s: {i['group'] for i in v} for s, v in split.items()}
    assert not any(groups[a] & groups[b] for a,b in [('train','validation'),('train','test'),('validation','test')])
    return training, split, receipts, audit


def base_fit(train, held, seed, training, out):
    # A fixed final step is used. Only TRAIN labels enter even the diagnostic BCE.
    cfg = dict(training, validation_every=training['steps'])
    model, mean, std, receipt = c.fit(train, train, 'gemma', seed, cfg, out, 'cuda')
    assert receipt['best_step'] == cfg['steps']
    scores = c.predict(model, held, 'gemma', mean, std, 'cuda')
    del model
    return scores, receipt


def evaluate(items, scores, cfg, thresholds=None, include_fixed=True, cuts=None):
    rows, predictions = [], []
    for method, ss in scores.items():
        modes = ['threshold'] + (['fixed4'] if include_fixed else [])
        for policy in modes:
            for tol in cfg['tolerances_s']:
                totals = np.zeros(3, dtype=int)
                for i in items:
                    if policy == 'threshold':
                        pred = threshold_events(i['times'], ss[i['id']], i['duration_s'], thresholds[method], cfg['nms_s'])
                    else:
                        pred = c.candidates(i['times'], ss[i['id']], i['duration_s'], 4)
                    m = c.counts(pred, i['bounds'], tol); totals += m
                    predictions.append(dict(method=method, policy=policy, tolerance=tol, id=i['id'],
                                            times=pred.tolist(), **c.metric(*m)))
                rows.append(dict(method=method, policy=policy, tolerance=tol, **c.metric(*map(int, totals))))
    if cuts is not None:
        for tol in cfg['tolerances_s']:
            totals = np.zeros(3, dtype=int)
            for i in items:
                pred = np.array(cuts[i['id']]['4'])
                m = c.counts(pred, i['bounds'], tol); totals += m
                predictions.append(dict(method='kts_dp', policy='fixed4', tolerance=tol, id=i['id'],times=pred.tolist(), **c.metric(*m)))
            rows.append(dict(method='kts_dp', policy='fixed4', tolerance=tol, **c.metric(*map(int, totals))))
    return rows, predictions


def choose_thresholds(items, scores, cfg):
    chosen, grid = {}, []
    for method, ss in scores.items():
        options = []
        for threshold in cfg['thresholds']:
            totals = np.zeros(3, dtype=int)
            for i in items:
                pred = threshold_events(i['times'], ss[i['id']], i['duration_s'], threshold, cfg['nms_s'])
                totals += c.counts(pred, i['bounds'], 1)
            row = dict(method=method, threshold=threshold, **c.metric(*map(int, totals)))
            options.append(row); grid.append(row)
        best = sorted(options, key=lambda r: (-r['f1'], r['fp'], -r['threshold']))[0]
        chosen[method] = best['threshold']
    return chosen, grid


def save_scores(path, scores):
    np.savez_compressed(path, **{m+'__'+vid: v for m, ss in scores.items() for vid,v in ss.items()})


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--run', required=True); args=parser.parse_args()
    assert pathlib.Path(args.run).name == args.run
    out = HERE/'runs'/args.run; out.mkdir(parents=True, exist_ok=False)
    cfg = c.read(HERE/'config.yaml'); started=time.perf_counter()
    try:
        training, split, receipts, audit = load_data(cfg)
        training['steps'] = cfg['base_steps']
        assert torch.cuda.is_available()
        torch.set_num_threads(4); torch.backends.cudnn.benchmark=False; torch.backends.cudnn.deterministic=True
        torch.backends.cuda.matmul.allow_tf32=False; torch.backends.cudnn.allow_tf32=False
        manifest={s:[dict(id=i['id'],group=i['group'],samples=len(i['times']),boundaries=i['bounds'].tolist(),
                          duration_s=i['duration_s']) for i in v] for s,v in split.items()}
        c.dump(out/'split_manifest.json', manifest)
        sources=['run.py','signals.py','core_snapshot.py','config.yaml','plots.py','predict.py','tests.py']
        (out/'source').mkdir()
        source_hashes={}
        for name in sources:
            (out/'source'/name).write_bytes((HERE/name).read_bytes()); source_hashes[name]=c.sha(HERE/name)
        protocol=dict(task=cfg['task'],utc=c.now(),config=cfg,training_config=training,source_hashes=source_hashes,
                      split_source_sha256=c.sha(ROOT/cfg['split_source']),input_receipts=receipts,input_audit=audit,
                      git_sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                      code_state='local uncommitted snapshots; git SHA identifies repository only',
                      torch=torch.__version__,numpy=np.__version__,gpu=torch.cuda.get_device_name(0),
                      reference='individual reviewed:true personal labels; previously exposed development cohort',
                      paid_calls=0,new_encoder_forwards=0)
        c.dump(out/'protocol.json',protocol)
        groups=sorted({i['group'] for i in split['train']}); np.random.default_rng(cfg['oof_group_seed']).shuffle(groups)
        foldmap={g:j%cfg['oof_folds'] for j,g in enumerate(groups)}
        oof, fit_receipts, foldaudit = {}, [], []
        for fold in range(cfg['oof_folds']):
            train=[i for i in split['train'] if foldmap[i['group']] != fold]
            held=[i for i in split['train'] if foldmap[i['group']] == fold]
            assert not {i['group'] for i in train} & {i['group'] for i in held}
            seeds=[]
            for seed in cfg['seeds']:
                ss,r=base_fit(train,held,seed,training,out/'base_oof'/f'fold{fold}'/f'seed{seed}')
                seeds.append(ss);fit_receipts.append(r)
                print(f'OOF fold={fold} seed={seed} trained={len(train)} held={len(held)} seconds={r["elapsed_seconds"]:.2f}',flush=True)
            for i in held:oof[i['id']]=np.mean([ss[i['id']] for ss in seeds],axis=0)
            foldaudit.append(dict(fold=fold,train_ids=[i['id'] for i in train],held_ids=[i['id'] for i in held],
                                  train_groups=sorted({i['group'] for i in train}),held_groups=sorted({i['group'] for i in held}),checkpoint_selection='fixed400_train_only'))
        assert set(oof)=={i['id'] for i in split['train']}
        c.dump(out/'oof_audit.json',dict(fold_by_group=foldmap,folds=foldaudit))
        np.savez_compressed(out/'oof_scores.npz',**oof)
        full_val=[]
        for seed in cfg['seeds']:
            ss,r=base_fit(split['train'],split['validation'],seed,training,out/'base_full'/f'seed{seed}')
            full_val.append(ss);fit_receipts.append(r)
            print(f'Full base seed={seed} seconds={r["elapsed_seconds"]:.2f}',flush=True)
        valbase={i['id']:np.mean([ss[i['id']] for ss in full_val],axis=0) for i in split['validation']}
        base_scores={**oof,**valbase}; ks={}; kbaseline={}; cuts={};signal_start=time.perf_counter()
        for i in split['train']+split['validation']:
            ks[i['id']],kbaseline[i['id']],cuts[i['id']]=kts_signals(i['x']['gemma'][:,:768],i['times'],i['duration_s'],cfg)
        signal_seconds=time.perf_counter()-signal_start
        for s in ['train','validation']:
            for i in split[s]:
                for arm in cfg['arms']: i['x'][arm]=feature_channels(base_scores[i['id']],ks[i['id']],arm)
        valscores={'tcn_base':valbase,'kts_curve':{i['id']:kbaseline[i['id']] for i in split['validation']}}
        for arm in cfg['arms']:
            meta_cfg=dict(training,steps=cfg['context_steps'],width=cfg['context_width'],dilations=[] if arm=='fusion_point' else cfg['dilations'])
            predictions=[]
            for seed in cfg['seeds']:
                model,mean,std,r=c.fit(split['train'],split['validation'],arm,seed,meta_cfg,out/'meta'/arm/f'seed{seed}','cuda')
                fit_receipts.append(r); predictions.append(c.predict(model,split['validation'],arm,mean,std,'cuda'));del model
                print(f'Meta {arm} seed={seed} step={r["best_step"]} seconds={r["elapsed_seconds"]:.2f}',flush=True)
            valscores[arm]={i['id']:np.mean([ss[i['id']] for ss in predictions],axis=0) for i in split['validation']}
        thresholds,grid=choose_thresholds(split['validation'],valscores,cfg)
        valrows,valpred=evaluate(split['validation'],valscores,cfg,thresholds,cuts=cuts)
        primary=[r for r in valrows if r['policy']=='threshold' and r['tolerance']==1]
        selected=sorted(primary,key=lambda r:(-r['f1'],r['fp'],r['method']))[0]['method']
        selected_learned=sorted([r for r in primary if r['method'] in cfg['arms']],key=lambda r:(-r['f1'],r['fp'],r['method']))[0]['method']
        c.dump(out/'validation_grid.json',grid);c.dump(out/'validation_results.json',valrows);c.dump(out/'validation_predictions.json',valpred)
        save_scores(out/'validation_scores.npz',valscores)
        checkpoints={p.relative_to(out).as_posix():c.sha(p) for p in out.rglob('best.pt')}
        freeze=dict(utc=c.now(),thresholds=thresholds,selected_method=selected,selected_learned=selected_learned,
                    checkpoints=checkpoints,source_hashes=source_hashes,protocol_sha256=c.sha(out/'protocol.json'),
                    validation_results_sha256=c.sha(out/'validation_results.json'),test_forward_count_before_freeze=0,
                    statement='All methods, checkpoints, thresholds and family selection fixed before test base/meta forward')
        c.dump(out/'selection_freeze.json',freeze)
        freeze_sha=c.sha(out/'selection_freeze.json')
        # Only now run full base and meta on test. No further selection or refit.
        testbase_seeds=[];test_start=time.perf_counter()
        for seed in cfg['seeds']:
            ck=torch.load(out/'base_full'/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
            model=c.Head(len(ck['mean']),training).cuda();model.load_state_dict(ck['state_dict'])
            testbase_seeds.append(c.predict(model,split['test'],'gemma',ck['mean'],ck['std'],'cuda'));del model
        testbase={i['id']:np.mean([ss[i['id']] for ss in testbase_seeds],axis=0) for i in split['test']}
        for i in split['test']:
            ks[i['id']],kbaseline[i['id']],cuts[i['id']]=kts_signals(i['x']['gemma'][:,:768],i['times'],i['duration_s'],cfg)
            for arm in cfg['arms']:i['x'][arm]=feature_channels(testbase[i['id']],ks[i['id']],arm)
        testscores={'tcn_base':testbase,'kts_curve':{i['id']:kbaseline[i['id']] for i in split['test']}}
        for arm in cfg['arms']:
            meta_cfg=dict(training,dilations=[] if arm=='fusion_point' else cfg['dilations'])
            predictions=[]
            for seed in cfg['seeds']:
                ck=torch.load(out/'meta'/arm/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
                model=c.Head(len(ck['mean']),meta_cfg).cuda();model.load_state_dict(ck['state_dict'])
                predictions.append(c.predict(model,split['test'],arm,ck['mean'],ck['std'],'cuda'));del model
            testscores[arm]={i['id']:np.mean([ss[i['id']] for ss in predictions],axis=0) for i in split['test']}
        testrows,testpred=evaluate(split['test'],testscores,cfg,thresholds,cuts=cuts)
        c.dump(out/'test_results.json',testrows);c.dump(out/'test_predictions.json',testpred)
        save_scores(out/'test_scores.npz',testscores)
        np.savez_compressed(out/'signal_curves.npz',**{prefix+'__'+i['id']:arr for s in split for i in split[s]
            for prefix,arr in [('times',i['times']),('kts',ks[i['id']]),('tcn',base_scores.get(i['id'],testbase.get(i['id']))) ]})
        c.dump(out/'kts_cuts.json',cuts)
        assert freeze_sha==c.sha(out/'selection_freeze.json')
        assert all(c.sha(HERE/name)==h for name,h in source_hashes.items())
        c.dump(out/'completion.json',dict(status='complete_verification_pending',utc=c.now(),new_models=len(fit_receipts),
             updates=sum(r['steps'] for r in fit_receipts),fit_seconds=sum(r['elapsed_seconds'] for r in fit_receipts),
             train_validation_kts_seconds=signal_seconds,test_signals_inference_evaluation_seconds=time.perf_counter()-test_start,
             elapsed_seconds=time.perf_counter()-started,selection_freeze_sha256=freeze_sha,paid_calls=0,new_encoder_forwards=0))
        print('Training/evaluation complete',out,flush=True)
    except Exception as exc:
        c.dump(out/'failure.json',dict(utc=c.now(),error=str(exc),traceback=traceback.format_exc()));raise


if __name__=='__main__':main()
