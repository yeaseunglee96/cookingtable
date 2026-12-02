"""Learned heads B/C/D on InternVideo-Next and on EmbeddingGemma for one features run's videos.

    python heads.py --run 20261021_ivn_sheets13_v1      (computer_vision env)

Same recipe as 20261021_nokey_egemma_learned_head/run.py (imported unchanged): TCN head, Dataset
'starts' labels as soft targets (sigma 1 s), -91 source-group folds (test k, validation k+1, train
the rest), seeds 104/205 averaged, 480 steps, checkpoint chosen on the validation fold. Only the
videos listed in runs/<run>/receipts.json take part, so every score is out-of-fold within that set.
Writes runs/<run>/candidates/<video_id>.json with rows ivn_head_<V>_tcn and egemma_head_<V>_tcn,
which all_methods.py then merges with every other method.
"""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HEAD_DIR = ROOT / 'experiments/boundary_detection/20261021_nokey_egemma_learned_head'
spec = importlib.util.spec_from_file_location('headrun', HEAD_DIR / 'run.py')
H = importlib.util.module_from_spec(spec); spec.loader.exec_module(H)
from s1bench.dataset import load_manifest  # noqa: E402  (repo copy, put on sys.path by H)


def main(args):
    import torch
    out = HERE / 'runs' / args.run
    receipts = json.loads((out / 'receipts.json').read_text(encoding='utf-8'))
    folds, group91 = H.fold_map()
    samples = {s.video_id: s for s in load_manifest(ROOT)}
    encoders = {}
    for vid, rec in sorted(receipts.items()):
        assert H.sha(ROOT / rec['path']) == rec['sha256']
        with np.load(ROOT / rec['path']) as d:
            ivn = d['centre'].astype(np.float64)
        with np.load(H.FEATURES / f'{vid}.{H.TAG}.npz') as g:
            gem = g['frames'].astype(np.float64)
        assert len(ivn) == len(gem), vid
        base = json.loads((H.BASE_CANDIDATES / f'{vid}.json').read_text(encoding='utf-8'))
        for enc, x in [('ivn', ivn), ('egemma', gem)]:
            encoders.setdefault(enc, []).append(dict(
                sample=samples[vid], id=vid, group=samples[vid].source_group,
                fold=folds[group91[samples[vid].oid.removeprefix('sha256:')]], times=np.arange(len(x), dtype=float),
                x=H.variant_inputs(x), counts=base['budget_counts']))
    cands = {vid: {} for vid in receipts}
    receipts_out = []
    for enc, items in encoders.items():
        for v in ['B', 'C', 'D']:
            ens = {it['id']: [] for it in items}
            for fold in range(4):
                test = [it for it in items if it['fold'] == fold]
                val = [it for it in items if it['fold'] == (fold + 1) % 4]
                tr = [it for it in items if it['fold'] not in (fold, (fold + 1) % 4)]
                if not test:
                    continue
                assert tr and val, (enc, v, fold)
                H.attach_targets(tr + val)
                for seed in [104, 205]:
                    model, mean, std, r = H.fit(tr, val, v, seed, 480)
                    for vid, s in H.predict(model, test, v, mean, std).items():
                        ens[vid].append(s)
                    r.update(encoder=enc, variant=v, fold=fold, seed=seed, train_ids=[i['id'] for i in tr],
                             validation_ids=[i['id'] for i in val], test_ids=[i['id'] for i in test])
                    receipts_out.append(r)
                    print(json.dumps({k: r[k] for k in ['encoder', 'variant', 'fold', 'seed', 'best_validation_f1', 'trainable_parameters']}), flush=True)
                    del model
                    torch.cuda.empty_cache()
            for it in items:
                cands[it['id']][f'{enc}_head_{v}_tcn'] = H.candidates_from(np.mean(ens[it['id']], axis=0), it)
    (out / 'candidates').mkdir(exist_ok=True)
    for vid, methods in cands.items():
        H.dump(out / 'candidates' / f'{vid}.json', dict(video_id=vid, methods=methods))
    H.dump(out / 'head_training_receipts.json', receipts_out)
    H.dump(out / 'heads_protocol.json', dict(code_sha256=H.sha(__file__), head_code_sha256=H.sha(HEAD_DIR / 'run.py'),
                                             videos=sorted(receipts), folds={it['id']: it['fold'] for it in encoders['ivn']},
                                             training_labels='Dataset starts (not spreadsheet)', paid_model_calls=0,
                                             evaluation_status='grouped CV on development data; not held-out'))
    print('heads written', len(cands))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', required=True)
    main(p.parse_args())
