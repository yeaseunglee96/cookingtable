"""Frozen-cache, matched noncausal TCN experiment; no encoder/provider calls."""
import argparse
import copy
import csv
import hashlib
import json
import os
import pathlib
import platform
import random
import subprocess
import time
from datetime import datetime, timezone

import numpy as np
import torch
from scipy.optimize import linear_sum_assignment
from torch import nn
from torch.nn import functional as F

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = ROOT / 'experiments/boundary_detection'
COHORT = BASE / '20261020_S15P31E109-105_s1_cross_benchmark/contract/cohort.json'
HUMAN = BASE / '20261020_S15P31E109-108_luna_teacher_student/student/datasets/human_v1'
GEMMA = BASE / '20261020_s1bench_unified/runs/20261019_unified/features'


def read(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def dump(p, x):
    p = pathlib.Path(p)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, p)


def now():
    return datetime.now(timezone.utc).isoformat()


class Head(nn.Module):
    def __init__(self, dim, cfg):
        super().__init__()
        self.input = nn.Conv1d(dim, cfg['width'], 1)
        self.layers = nn.ModuleList([nn.Conv1d(cfg['width'], cfg['width'], 3, padding=d, dilation=d)
                                     for d in cfg['dilations']])
        self.output = nn.Conv1d(cfg['width'], 1, 1)

    def forward(self, x):
        h = F.gelu(self.input(x))
        for layer in self.layers:
            h = h + F.gelu(layer(h))
        return self.output(h).squeeze(1)


def load_inputs(cfg):
    cohort = read(COHORT)['videos']
    hm = read(HUMAN / 'metadata.json')
    assert sha(HUMAN / 'data.npz') == hm['data_sha256']
    human = np.load(HUMAN / 'data.npz', allow_pickle=False)
    items, receipts, checked, rounded = [], [], 0, 0
    for v in cohort:
        vid = v['id']
        review = ROOT / v['review_path']
        label = ROOT / v['csv_path']
        assert sha(review) == v['review_sha256'] and sha(label) == v['csv_sha256']
        records = [s for a in read(review)['videos'] if a['sha256'].removeprefix('sha256:') == v['oid']
                   for s in a['annotation']['segments']]
        rows = list(csv.DictReader(label.open(encoding='utf-8-sig', newline='')))
        for s in rows:
            matches = [r for r in records if r.get('reviewed') is True and r['label'] == s['label']
                       and round(r['start_s'], 3) == float(s['start_s']) and round(r['end_s'], 3) == float(s['end_s'])]
            assert len(matches) == 1, (vid, s)
            checked += 1
            rounded += int(matches[0]['start_s'] != float(s['start_s']) or matches[0]['end_s'] != float(s['end_s']))
        times = human['times__' + vid].copy()
        mobile = human['x__' + vid].copy()
        assert mobile.shape == (len(times), 1152)
        p = GEMMA / ('sha256-' + vid + '.egemma2_280tok_full_1fps_fp32.npz')
        with np.load(p, allow_pickle=False) as z:
            raw = z['frames'].copy()
            gemma_times = z['timestamps'].copy()
            gemma_meta = {k: z[k].item() for k in ['revision', 'dtype', 'input', 'vision_token_cap']}
        assert raw.shape == (len(gemma_times), 768) and raw.dtype == np.float32
        # Compare shared nominal times without interpolation or original-cache edits.
        n = min(len(times), len(gemma_times))
        assert abs(len(times) - len(gemma_times)) <= 1
        np.testing.assert_array_equal(times[:n], gemma_times[:n])
        alignment = dict(mobile_original_samples=len(times), gemma_original_samples=len(gemma_times),
                         mobile_omitted_times=times[n:].tolist(), gemma_omitted_times=gemma_times[n:].tolist())
        times, mobile, raw = times[:n], mobile[:n], raw[:n]
        e = raw / np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-6)
        diff = np.concatenate([np.zeros_like(e[:1]), np.abs(e[1:] - e[:-1])])
        gemma = np.concatenate([e, diff], axis=1).astype(np.float32)
        bounds = np.asarray(v['boundaries'], dtype=np.float64)
        np.testing.assert_array_equal(bounds, np.unique([round(float(s['start_s']), 3) for s in rows[1:]]))
        y = (np.abs(times[:, None] - bounds[None, :]) <= cfg['target_radius_s'] + 1e-12).any(axis=1).astype(np.float32)
        mask = np.zeros(len(times), dtype=bool)
        for s in rows:
            mask |= (times >= float(s['start_s'])) & (times < float(s['end_s']))
        mask[[0, -1]] = False
        assert all(np.isfinite(a).all() for a in [mobile, gemma]) and mask.sum() > 0
        items.append(dict(id=vid, group=v['source_group'], duration_s=v['duration_s'], times=times,
                          bounds=bounds, y=y, mask=mask, x={'mobile': mobile, 'gemma': gemma}))
        receipts.append(dict(id=vid, oid=v['oid'], review_path=v['review_path'], review_sha256=sha(review),
                             csv_path=v['csv_path'], csv_sha256=sha(label), gemma_path=p.relative_to(ROOT).as_posix(),
                             gemma_sha256=sha(p), gemma_metadata=gemma_meta, samples=len(times), alignment=alignment))
    human.close()
    assert len(items) == 32 and checked == 451 and sum(len(i['bounds']) for i in items) == 419
    groups = sorted({i['group'] for i in items})
    rng = np.random.default_rng(cfg['fold_seed'])
    rng.shuffle(groups)
    folds = {g: j % 4 for j, g in enumerate(groups)}
    return items, receipts, folds, dict(reviewed_true_segments=checked, csv_rounding_segments=rounded,
                                       human_data_sha256=sha(HUMAN / 'data.npz'), cohort_sha256=sha(COHORT))


def normalize(item, arm, mean, std):
    return np.clip((item['x'][arm] - mean) / std, -10, 10).astype(np.float32)


def predict(model, items, arm, mean, std, device):
    model.eval()
    with torch.inference_mode():
        return {i['id']: torch.sigmoid(model(torch.from_numpy(normalize(i, arm, mean, std).T.copy())
                                             .unsqueeze(0).to(device)))[0].cpu().numpy() for i in items}


def fit(train, val, arm, seed, cfg, out, device):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    joined = np.concatenate([i['x'][arm][i['mask']] for i in train])
    mean, std = joined.mean(axis=0), np.maximum(joined.std(axis=0), .01)
    positive = sum(float(i['y'][i['mask']].sum()) for i in train)
    negative = sum(int(i['mask'].sum()) for i in train) - positive
    weight = min(30., negative / max(positive, 1))
    model = Head(len(mean), cfg).to(device)
    # Input dimensions differ; initialize every shared temporal/output layer identically.
    torch.manual_seed(seed + 10000)
    torch.cuda.manual_seed_all(seed + 10000)
    for layer in [*model.layers, model.output]:
        layer.reset_parameters()
    common_init = hashlib.sha256(b''.join(p.detach().cpu().numpy().tobytes()
                                          for layer in [*model.layers, model.output] for p in layer.parameters())).hexdigest()
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg['lr'], weight_decay=cfg['weight_decay'])
    prepared = [(torch.from_numpy(normalize(i, arm, mean, std).T.copy()).to(device),
                 torch.from_numpy(i['y']).to(device), torch.from_numpy(i['mask']).to(device)) for i in train]
    valid = [(torch.from_numpy(normalize(i, arm, mean, std).T.copy()).unsqueeze(0).to(device),
              torch.from_numpy(i['y']).to(device), torch.from_numpy(i['mask']).to(device)) for i in val]
    w = torch.tensor(weight, device=device)
    rng = np.random.default_rng(seed)
    order = hashlib.sha256()
    history, best, best_state = [], float('inf'), None
    start = time.perf_counter()
    for step in range(1, cfg['steps'] + 1):
        model.train()
        xs, ys, masks = [], [], []
        for _ in range(cfg['batch']):
            number = int(rng.integers(len(prepared)))
            x, y, m = prepared[number]
            begin = int(rng.integers(max(1, x.shape[1] - cfg['crop_samples'] + 1)))
            order.update(f'{number}:{begin};'.encode())
            end = begin + cfg['crop_samples']
            pad = max(0, end - len(y))
            xs.append(F.pad(x[:, begin:end], (0, pad)))
            ys.append(F.pad(y[begin:end], (0, pad)))
            masks.append(F.pad(m[begin:end], (0, pad)))
        logits, targets, m = model(torch.stack(xs)), torch.stack(ys), torch.stack(masks)
        loss = (F.binary_cross_entropy_with_logits(logits, targets, pos_weight=w, reduction='none') * m).sum() / m.sum().clamp_min(1)
        assert torch.isfinite(loss)
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), cfg['gradient_clip'])
        optimizer.step()
        if step % cfg['validation_every'] == 0:
            model.eval()
            with torch.inference_mode():
                values = [float(F.binary_cross_entropy_with_logits(model(x)[0][m], y[m], pos_weight=w).cpu()) for x, y, m in valid]
            value = float(np.mean(values))
            history.append(dict(step=step, train_crop_loss=float(loss.detach().cpu()), validation_bce=value))
            if value < best:
                best, best_step = value, step
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    model.eval()
    out.mkdir(parents=True)
    torch.save(dict(state_dict=best_state, mean=mean, std=std), out / 'best.pt')
    receipt = dict(arm=arm, seed=seed, steps=cfg['steps'], best_step=best_step, best_validation_bce=best,
                   history=history, parameters=sum(p.numel() for p in model.parameters()), input_dim=len(mean),
                   train_ids=[i['id'] for i in train], validation_ids=[i['id'] for i in val],
                   positive_weight=weight, sample_order_sha256=order.hexdigest(), elapsed_seconds=time.perf_counter() - start,
                   shared_initial_weights_sha256=common_init,
                   checkpoint_sha256=sha(out / 'best.pt'), device=device)
    dump(out / 'receipt.json', receipt)
    return model, mean, std, receipt


def candidates(times, score, duration, rate):
    interior = np.flatnonzero((times > 0) & (times < duration))
    interior = interior[(interior > 0) & (interior < len(score) - 1)]
    peaks = interior[(score[interior] >= score[interior - 1]) & (score[interior] > score[interior + 1])]
    rank = lambda a: sorted(a, key=lambda j: (-float(score[j]), float(times[j])))
    ordered = list(dict.fromkeys(rank(peaks) + rank(interior)))
    k = round(rate * duration / 60)
    return np.sort(times[ordered[:k]])


def counts(pred, ref, tol):
    if not len(pred) or not len(ref):
        return 0, len(pred), len(ref)
    distance = np.abs(pred[:, None] - ref[None, :])
    cost = np.where(distance <= tol + 1e-9, distance / (tol + 1) / (max(distance.shape) + 1), 1.)
    a, b = linear_sum_assignment(cost)
    tp = int(np.sum(distance[a, b] <= tol + 1e-9))
    return tp, len(pred) - tp, len(ref) - tp


def metric(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn, precision=tp / max(1, tp + fp), recall=tp / max(1, tp + fn),
                f1=2 * tp / max(1, 2 * tp + fp + fn))


def evaluate(items, all_scores, cfg, out):
    rows, summary, pred_records = [], [], []
    for name, scores in all_scores.items():
        for rate in cfg['rates_per_minute']:
            totals = {tol: [0, 0, 0] for tol in cfg['tolerances_s']}
            for i in items:
                pred = candidates(i['times'], scores[i['id']], i['duration_s'], rate)
                pred_records.append(dict(method=name, video_id=i['id'], rate=rate, times=pred.tolist()))
                for tol in totals:
                    m = counts(pred, i['bounds'], tol)
                    totals[tol] = [a + b for a, b in zip(totals[tol], m)]
                    rows.append(dict(method=name, video_id=i['id'], rate=rate, tolerance=tol, **metric(*m)))
            for tol, m in totals.items():
                summary.append(dict(method=name, rate=rate, tolerance=tol, **metric(*m)))
    dump(out / 'predictions.json', pred_records)
    dump(out / 'per_video.json', rows)
    dump(out / 'summary.json', summary)
    main = [r for r in summary if r['rate'] == 4 and r['tolerance'] == 1]
    lines = ['# 동일 비인과 TCN: Gemma / MobileNet', '',
             '로컬 미커밋·미공유 실행. 사람 개별 reviewed:true 32편/451구간/419경계. 기존 개발 노출 자료.', '',
             '| 임베딩 / seed | F1 ±1초 | P | R | TP | FP | FN |', '|---|---:|---:|---:|---:|---:|---:|']
    for r in main:
        lines.append(f"| {r['method']} | {100*r['f1']:.2f}% | {100*r['precision']:.2f}% | {100*r['recall']:.2f}% | {r['tp']} | {r['fp']} | {r['fn']} |")
    lines += ['', '분당4개 후보, 같은1fps/4개 원본그룹 fold/2개 seed/400회 업데이트; validation BCE로 checkpoint 선택.',
              '모든 원본그룹은 train/val/test 사이 분리. 두 군의 표준화와 class weight는 train만. 입력 차원 및 첫 projection 파라미터 수와 원래 인코더 입력조건은 다르다.',
              '기존105 MobileNet은 2fps/다른훈련자료/선택목적, 최근108은 AI단독라벨이므로 이번수치와 직접등치하지 않는다.',
              'Gemma가 우수해도 이32편의 개발OOF 결과이며 모델전체·새영상 일반화·인코더속도 우위는 입증하지 않는다.',
              '상세 protocol.json, summary.json, per_video.json, 각 checkpoint/receipt 및 별도 verification.json을 함께 확인한다.']
    (out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    assert pathlib.Path(args.run).name == args.run
    out = HERE / 'runs' / args.run
    out.mkdir(parents=True, exist_ok=False)
    cfg = read(HERE / 'config.yaml')
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    started = now()
    try:
        items, inputs, folds, audit = load_inputs(cfg)
        protocol = dict(task=cfg['task'], started_utc=started, status='frozen_before_training', config=cfg,
                        execution_git_sha=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                        execution_source_state='local uncommitted source snapshot, not a fixed code commit',
                        source_sha256=sha(__file__), config_sha256=sha(HERE / 'config.yaml'), inputs=inputs,
                        input_audit=audit, group_folds=folds, torch=torch.__version__, numpy=np.__version__,
                        python=platform.python_version(), device=device,
                        gpu=torch.cuda.get_device_name(0) if device == 'cuda' else None,
                        new_encoder_forwards=0, paid_calls=0)
        dump(out / 'protocol.json', protocol)
        (out / 'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
        all_scores, receipts = {}, []
        for arm in cfg['arms']:
            seed_scores = {seed: {} for seed in cfg['seeds']}
            for fold in range(cfg['folds']):
                train = [i for i in items if folds[i['group']] not in [fold, (fold + 1) % 4]]
                val = [i for i in items if folds[i['group']] == (fold + 1) % 4]
                test = [i for i in items if folds[i['group']] == fold]
                for seed in cfg['seeds']:
                    directory = out / arm / f'fold{fold}_seed{seed}'
                    model, mean, std, receipt = fit(train, val, arm, seed, cfg, directory, device)
                    prediction = predict(model, test, arm, mean, std, device)
                    np.savez_compressed(directory / 'test_scores.npz', **prediction)
                    seed_scores[seed].update(prediction)
                    receipt.update(fold=fold, test_ids=[i['id'] for i in test], test_scores_sha256=sha(directory / 'test_scores.npz'))
                    dump(directory / 'receipt.json', receipt)
                    receipts.append(receipt)
                    dump(out / 'progress.json', dict(status='training', completed_models=len(receipts), total_models=16, latest=receipt))
                    print(json.dumps(dict(arm=arm, fold=fold, seed=seed, best_step=receipt['best_step'], seconds=receipt['elapsed_seconds'])), flush=True)
                    del model
            for seed, scores in seed_scores.items():
                assert set(scores) == {i['id'] for i in items}
                all_scores[f'{arm}_seed{seed}'] = scores
            all_scores[arm] = {i['id']: np.mean([seed_scores[s][i['id']] for s in cfg['seeds']], axis=0) for i in items}
        np.savez_compressed(out / 'oof_scores.npz', **{name + '__' + vid: a for name, ss in all_scores.items() for vid, a in ss.items()})
        evaluate(items, all_scores, cfg, out)
        assert sha(__file__) == protocol['source_sha256'] and sha(HERE / 'config.yaml') == protocol['config_sha256']
        dump(out / 'completion.json', dict(status='training_and_evaluation_complete_validation_pending', finished_utc=now(),
                                           trained_models=len(receipts), updates=sum(r['steps'] for r in receipts),
                                           receipt_sha256=[sha(out / r['arm'] / f"fold{r['fold']}_seed{r['seed']}" / 'receipt.json') for r in receipts]))
        dump(out / 'progress.json', dict(status='training_and_evaluation_complete_validation_pending', completed_models=len(receipts)))
    except Exception as e:
        import traceback
        dump(out / 'failure.json', dict(at=now(), error_type=type(e).__name__, message=str(e), traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main()
