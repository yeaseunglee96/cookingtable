"""Prespecified Gemma-only extension: reuse two frozen seeds, add three."""
import argparse
import hashlib
import json
import pathlib
import platform
import subprocess
import time

import numpy as np
import torch
import core_snapshot as c

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def check_base(base):
    hashes = c.read(base / 'artifact_hashes.json')
    assert all((base / n).is_file() and c.sha(base / n) == h for n, h in hashes.items())
    protocol = c.read(base / 'protocol.json')
    assert c.sha(HERE / 'core_snapshot.py') == protocol['source_sha256']
    assert c.read(base / 'verification.json')['status'] == 'passed'
    return protocol, hashes


def load_reused(base, seeds):
    scores, models = {}, []
    for seed in seeds:
        scores[seed] = {}
        for fold in range(4):
            folder = base / 'gemma' / f'fold{fold}_seed{seed}'
            rec = c.read(folder / 'receipt.json')
            assert c.sha(folder / 'best.pt') == rec['checkpoint_sha256']
            assert c.sha(folder / 'test_scores.npz') == rec['test_scores_sha256']
            with np.load(folder / 'test_scores.npz') as z:
                assert set(z.files).isdisjoint(scores[seed])
                scores[seed].update({k: z[k].copy() for k in z.files})
            models.append(dict(seed=seed, fold=fold, origin='reused', directory=folder.relative_to(ROOT).as_posix(),
                               receipt_sha256=c.sha(folder / 'receipt.json'), checkpoint_sha256=rec['checkpoint_sha256'],
                               scores_sha256=rec['test_scores_sha256']))
    return scores, models


def report(out, cfg, fit_seconds):
    summary = c.read(out / 'summary.json')
    lines = ['# Gemma 비인과 TCN: 2seed → 5seed', '',
             '같은 개인 사람 검수32편/451구간/419경계,1fps,원본그룹4fold. 기존109는 읽기전용으로 재사용했다.', '',
             '| 예측 점수 평균에 사용한 seed | F1 ±1초 | F1 ±3초 | F1 ±5초 |', '|---|---:|---:|---:|']
    for name in ['gemma_2seed', 'gemma_5seed']:
        values = [next(r['f1'] for r in summary if r['method'] == name and r['rate'] == 4 and r['tolerance'] == t) for t in [1, 3, 5]]
        lines.append('| ' + name + ' | ' + ' | '.join(f'{100*v:.2f}%' for v in values) + ' |')
    main = {r['method']: r for r in summary if r['rate'] == 4 and r['tolerance'] == 1}
    left, right = main['gemma_2seed'], main['gemma_5seed']
    lines += ['', f"주지표 차이: {100*(right['f1']-left['f1']):+.4f}%p. 같은{left['tp']+left['fp']}개 후보에서 TP {left['tp']}→{right['tp']}, FP {left['fp']}→{right['fp']}, FN {left['fn']}→{right['fn']}.", '',
              '| 개별 seed | F1 ±1초 | P | R | TP |', '|---|---:|---:|---:|---:|']
    for seed in cfg['all_seeds']:
        r = main[f'gemma_seed{seed}']
        lines.append(f"| {seed} | {100*r['f1']:.2f}% | {100*r['precision']:.2f}% | {100*r['recall']:.2f}% | {r['tp']} |")
    individual = [main[f'gemma_seed{s}']['f1'] for s in cfg['all_seeds']]
    lines += ['', f'개별5seed F1 평균 {100*np.mean(individual):.2f}%, 표본표준편차 {100*np.std(individual,ddof=1):.2f}%p. 앙상블 F1과 개별 F1의 평균은 다르다.', '',
              '104·205의8개 기존모델은 재학습하지 않았다. 새306·407·508의12개모델을 각각400updates(총4800회)학습. 같은109동결코드·설정·입력·원본그룹분할·검증선택·후보순위. 결과를본뒤seed선별/제외/가중치튜닝없음.',
              f'추가12모델 fit/validation 경과합계 {fit_seconds:.3f}초. 전체영상인코더지연/전체작업경과가 아니다. 추론시TCN forward 수2→5,2.5배이며실제지연비율은미측정.',
              '새인코더추론/API/다운로드0. 기존캐시/라벨/개별reviewed플래그/109파일불변.',
              '기존32편은반복개발노출자료이며seed5는새영상의최종일반화/통계유의성을보장하지않는다. 이번요청은seed수확대비교이며학습률/구조/epoch튜닝이아니다.',
              '전체 예산/허용오차 결과는 summary.json, 영상별 비교는 paired_per_video.json. 실제 검증은 verification.json을 확인한다.',
              '로컬 미커밋·원격 미공유. source snapshot/hash로 실제 실행코드를 보존하며 기준Git SHA가새코드를포함한다는뜻은아니다.']
    (out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run', required=True)
    a = p.parse_args()
    assert pathlib.Path(a.run).name == a.run
    out = HERE / 'runs' / a.run
    out.mkdir(parents=True, exist_ok=False)
    cfg = c.read(HERE / 'config.yaml')
    base = ROOT / cfg['base_run']
    started = c.now()
    try:
        old, hashes = check_base(base)
        training = old['config']
        assert cfg['all_seeds'] == cfg['reused_seeds'] + cfg['added_seeds'] and len(set(cfg['all_seeds'])) == 5
        assert cfg['reused_seeds'] == training['seeds']
        items, inputs, folds, audit = c.load_inputs(training)
        assert inputs == old['inputs'] and folds == old['group_folds'] and audit == old['input_audit']
        protocol = dict(task=cfg['task'], started_utc=started, status='frozen_before_added_training', config=cfg,
                        training_config=training, group_folds=folds, inputs=inputs, input_audit=audit,
                        base_protocol_sha256=c.sha(base / 'protocol.json'), base_hashes_sha256=c.sha(base / 'artifact_hashes.json'),
                        base_artifact_hashes=hashes, source_sha256=c.sha(__file__), core_sha256=c.sha(HERE / 'core_snapshot.py'),
                        config_sha256=c.sha(HERE / 'config.yaml'), device=old['device'], torch=torch.__version__, numpy=np.__version__,
                        python=platform.python_version(), execution_git_sha=subprocess.check_output(['git', 'rev-parse', 'HEAD'],cwd=ROOT,text=True).strip(),
                        source_state='local uncommitted exact source snapshots; no Git publication', new_encoder_forwards=0, paid_calls=0)
        c.dump(out / 'protocol.json', protocol)
        (out / 'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
        (out / 'core_snapshot.py').write_bytes((HERE / 'core_snapshot.py').read_bytes())
        torch.set_num_threads(4)
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        assert torch.__version__ == old['torch'] and np.__version__ == old['numpy']
        scores, models = load_reused(base, cfg['reused_seeds'])
        fit_seconds, completed = 0., 0
        for seed in cfg['added_seeds']:
            scores[seed] = {}
            for fold in range(4):
                train = [i for i in items if folds[i['group']] not in [fold, (fold+1)%4]]
                val = [i for i in items if folds[i['group']] == (fold+1)%4]
                test = [i for i in items if folds[i['group']] == fold]
                directory = out / 'gemma' / f'fold{fold}_seed{seed}'
                model, mean, std, receipt = c.fit(train, val, 'gemma', seed, training, directory, old['device'])
                pred = c.predict(model, test, 'gemma', mean, std, old['device'])
                np.savez_compressed(directory / 'test_scores.npz', **pred)
                scores[seed].update(pred)
                receipt.update(fold=fold, test_ids=[i['id'] for i in test],test_scores_sha256=c.sha(directory / 'test_scores.npz'))
                c.dump(directory / 'receipt.json', receipt)
                models.append(dict(seed=seed, fold=fold, origin='new', directory=directory.relative_to(ROOT).as_posix(),
                                   receipt_sha256=c.sha(directory / 'receipt.json'), checkpoint_sha256=receipt['checkpoint_sha256'],scores_sha256=receipt['test_scores_sha256']))
                fit_seconds += receipt['elapsed_seconds']
                completed += 1
                c.dump(out / 'progress.json', dict(status='training', new_models=completed, total_new_models=12, seed=seed, fold=fold))
                print(json.dumps(dict(seed=seed,fold=fold,best_step=receipt['best_step'],seconds=receipt['elapsed_seconds'])),flush=True)
                del model
        all_scores = {f'gemma_seed{s}': scores[s] for s in cfg['all_seeds']}
        for count, seeds in [(2,cfg['reused_seeds']),(5,cfg['all_seeds'])]:
            all_scores[f'gemma_{count}seed'] = {i['id']: np.mean([scores[s][i['id']] for s in seeds],axis=0) for i in items}
        with np.load(base / 'oof_scores.npz') as old_scores:
            for i in items:
                np.testing.assert_array_equal(all_scores['gemma_2seed'][i['id']], old_scores['gemma__'+i['id']])
        np.savez_compressed(out / 'oof_scores.npz', **{m+'__'+vid:v for m,ss in all_scores.items() for vid,v in ss.items()})
        c.evaluate(items, all_scores, training, out)
        rows = c.read(out / 'per_video.json')
        paired = []
        for i in items:
            pair = {m: next(r for r in rows if r['method']==m and r['video_id']==i['id'] and r['rate']==4 and r['tolerance']==1) for m in ['gemma_2seed','gemma_5seed']}
            paired.append(dict(video_id=i['id'],source_group=i['group'],two=pair['gemma_2seed'],five=pair['gemma_5seed'],
                               f1_difference=pair['gemma_5seed']['f1']-pair['gemma_2seed']['f1']))
        c.dump(out / 'paired_per_video.json', paired)
        c.dump(out / 'model_manifest.json', models)
        report(out,cfg,fit_seconds)
        assert c.sha(__file__)==protocol['source_sha256'] and c.sha(HERE/'config.yaml')==protocol['config_sha256']
        check_base(base)
        c.dump(out / 'completion.json', dict(status='evaluation_complete_verification_pending',finished_utc=c.now(),new_models=12,reused_models=8,new_updates=4800,fit_validation_seconds=fit_seconds,base_artifacts_unchanged=True))
        c.dump(out / 'progress.json',dict(status='evaluation_complete_verification_pending',new_models=12))
    except Exception as e:
        import traceback
        c.dump(out/'failure.json',dict(at=c.now(),error_type=type(e).__name__,message=str(e),traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main()
