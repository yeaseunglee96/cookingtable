"""Separate graph matching, selection reconstruction, split and checkpoint replay."""
import argparse
import hashlib
import pathlib
import numpy as np
import networkx as nx
import torch
import run as r


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run', required=True)
    a = p.parse_args()
    out = r.HERE / 'runs' / a.run
    protocol = r.read(out / 'protocol.json')
    cfg = protocol['config']
    assert r.sha(r.HERE / 'run.py') == protocol['source_sha256']
    assert r.sha(r.HERE / 'config.yaml') == protocol['config_sha256']
    items, receipts, folds, audit = r.load_inputs(cfg)
    assert receipts == protocol['inputs'] and audit == protocol['input_audit'] and folds == protocol['group_folds']
    byid = {i['id']: i for i in items}
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    device = protocol['device']
    models, replayed = [], 0
    with np.load(out / 'oof_scores.npz') as z:
        oof = {k: z[k].copy() for k in z.files}
    for arm in cfg['arms']:
        for fold in range(4):
            for seed in cfg['seeds']:
                directory = out / arm / f'fold{fold}_seed{seed}'
                rec = r.read(directory / 'receipt.json')
                assert r.sha(directory / 'best.pt') == rec['checkpoint_sha256']
                assert r.sha(directory / 'test_scores.npz') == rec['test_scores_sha256']
                groups = [{byid[k]['group'] for k in rec[name]} for name in ['train_ids', 'validation_ids', 'test_ids']]
                assert not any(groups[x] & groups[y] for x, y in [(0, 1), (0, 2), (1, 2)])
                assert set.union(*groups) == set(folds)
                assert {folds[g] for g in groups[2]} == {fold}
                assert {folds[g] for g in groups[1]} == {(fold + 1) % 4}
                ck = torch.load(directory / 'best.pt', map_location='cpu', weights_only=False)
                joined = np.concatenate([byid[k]['x'][arm][byid[k]['mask']] for k in rec['train_ids']])
                np.testing.assert_array_equal(ck['mean'], joined.mean(axis=0))
                np.testing.assert_array_equal(ck['std'], np.maximum(joined.std(axis=0), .01))
                assert rec['steps'] == 400
                best = min(rec['history'], key=lambda h: (h['validation_bce'], h['step']))
                assert best['step'] == rec['best_step'] and best['validation_bce'] == rec['best_validation_bce']
                model = r.Head(len(ck['mean']), cfg).to(device)
                model.load_state_dict(ck['state_dict'])
                replay = r.predict(model, [byid[k] for k in rec['test_ids']], arm, ck['mean'], ck['std'], device)
                with np.load(directory / 'test_scores.npz') as s:
                    for k, v in replay.items():
                        np.testing.assert_array_equal(v, s[k])
                        np.testing.assert_array_equal(v, oof[f'{arm}_seed{seed}__{k}'])
                        replayed += 1
                models.append(rec)
    for fold in range(4):
        for seed in cfg['seeds']:
            left, right = [next(v for v in models if v['arm'] == arm and v['fold'] == fold and v['seed'] == seed) for arm in cfg['arms']]
            for key in ['train_ids', 'validation_ids', 'test_ids', 'sample_order_sha256', 'shared_initial_weights_sha256', 'positive_weight']:
                assert left[key] == right[key], key
    for arm in cfg['arms']:
        for vid in byid:
            np.testing.assert_array_equal(oof[f'{arm}__{vid}'], np.mean([oof[f'{arm}_seed{s}__{vid}'] for s in cfg['seeds']], axis=0))
    records = r.read(out / 'predictions.json')
    score_rows = {(s['method'], s['video_id'], s['rate'], s['tolerance']): s for s in r.read(out / 'per_video.json')}
    totals, checked = {}, 0
    for rec in records:
        vid, method, rate = rec['video_id'], rec['method'], rec['rate']
        i = byid[vid]
        times, scores = i['times'], oof[method + '__' + vid]
        valid = [j for j in range(1, len(times) - 1) if 0 < times[j] < i['duration_s']]
        peaks = [j for j in valid if scores[j] >= scores[j - 1] and scores[j] > scores[j + 1]]
        sortkey = lambda j: (-float(scores[j]), float(times[j]))
        order = sorted(peaks, key=sortkey) + sorted((j for j in valid if j not in set(peaks)), key=sortkey)
        expected = sorted(float(times[j]) for j in order[:round(rate * i['duration_s'] / 60)])
        assert expected == rec['times']
        for tol in cfg['tolerances_s']:
            graph = nx.Graph()
            graph.add_edges_from((('p', pidx), ('g', gidx)) for pidx, t in enumerate(expected)
                                 for gidx, b in enumerate(i['bounds']) if abs(t - b) <= tol + 1e-9)
            tp = len(nx.max_weight_matching(graph, maxcardinality=True))
            fp, fn = len(expected) - tp, len(i['bounds']) - tp
            row = score_rows[method, vid, rate, tol]
            assert (tp, fp, fn) == (row['tp'], row['fp'], row['fn'])
            key = method, rate, tol
            totals[key] = [x + y for x, y in zip(totals.get(key, [0, 0, 0]), [tp, fp, fn])]
            checked += 1
    for row in r.read(out / 'summary.json'):
        tp, fp, fn = totals[row['method'], row['rate'], row['tolerance']]
        assert (tp, fp, fn) == (row['tp'], row['fp'], row['fn'])
        assert abs(2 * tp / max(1, 2 * tp + fp + fn) - row['f1']) < 1e-15
    result = dict(status='passed', checked_at_utc=r.now(), input_review_audit=audit,
                  models_replayed=len(models), heldout_prediction_arrays_bitwise_exact=replayed,
                  independently_graph_matched_rows=checked, candidate_rankings_rebuilt=len(records),
                  split_normalization_selection_checks='passed', matched_crop_orders_and_shared_initial_weights='passed',
                  all_updates=sum(v['steps'] for v in models), verifier_sha256=r.sha(__file__),
                  scope='Replay and independent metrics, not independent features, human re-review or fresh final generalization.')
    r.dump(out / 'verification.json', result)
    r.dump(out / 'artifact_hashes.json', {p.relative_to(out).as_posix(): r.sha(p) for p in out.rglob('*') if p.is_file() and p.name != 'artifact_hashes.json'})
    print(result)


if __name__ == '__main__':
    main()
