"""Training-only boundary uncertainty; references and matching stay unchanged."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import sys
import numpy as np

H = Path(__file__).resolve().parent
s = importlib.util.spec_from_file_location('mobile_soft_parent', H / 'run.py')
m = importlib.util.module_from_spec(s)
s.loader.exec_module(m)
c, p = m.c, m.p


def gaussian_targets(times, references, sigma):
    assert sigma > 0
    distance = (np.abs(np.asarray(times)[:, None] - np.asarray(references)[None, :]).min(1)
                if len(references) else np.full(len(times), np.inf))
    return np.exp(-.5 * (distance / sigma) ** 2).astype(np.float32), distance


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--sigma', type=float, choices=[.75, 1.5, 2.5], required=True)
    args = ap.parse_args()

    def candidate_data(items, scores, family, cfg):
        xs, ys, groups, records = [], [], [], []
        for i in items:
            idx = c.proposal_indices(i, scores[i['id']], cfg)
            features = c.descriptors(i, scores[i['id']], family)
            target, distance = gaussian_targets(i['times'][idx], i['bounds'], args.sigma)
            xs.append(features[idx]); ys.append(target)
            groups.extend([i['original']] * len(idx))
            records.append({'id': i['id'], 'indices': idx.tolist(),
                            'hard_positive_count_within_1s': int((distance <= 1).sum()),
                            'soft_target_mass': float(target.sum()), 'candidates': len(idx)})
        return np.concatenate(xs), np.concatenate(ys), groups, records

    c.candidate_data = candidate_data
    original_fit = c.verifier_fit

    def fit(*a, **kw):
        model, mean, std, receipt = original_fit(*a, **kw)
        receipt.pop('positive_count', None)  # Old driver truncates soft mass to int.
        receipt['soft_target_mass'] = sum(x['soft_target_mass'] for x in receipt['training_candidates'])
        receipt['hard_positive_count_within_1s'] = sum(x['hard_positive_count_within_1s'] for x in receipt['training_candidates'])
        receipt['training_target'] = {'kind': 'nearest_reference_gaussian', 'sigma_s': args.sigma,
                                      'loss': 'BCE with inherited cap-limited class weight from soft mass'}
        out = a[5] if len(a) > 5 else kw['out']
        p.dump(out / 'receipt.json', receipt)
        return model, mean, std, receipt

    c.verifier_fit = fit
    original_dump = p.dump

    def dump(path, obj):
        path = Path(path)
        if path.name == 'protocol.json':
            obj = dict(obj)
            hypothesis = 'Hard 1s targets may reject temporally uncertain boundaries; Gaussian targets may improve recall without encoder/token expansion'
            obj.update(training_target={'kind': 'nearest_reference_gaussian', 'sigma_s': args.sigma,
                                        'references_unchanged': True, 'evaluation_tolerances_s': [1, 3, 5]},
                       predeclared_sigma_grid_s=[.75, 1.5, 2.5], hypothesis=hypothesis,
                       inspiration='https://arxiv.org/abs/2203.15336; not a paper reproduction')
            obj['config'] = dict(obj['config'], hypotheses=[hypothesis])
            obj['source_sha256'][str(Path(__file__).relative_to(m.R))] = p.sha(__file__)
            dest = path.parent / 'source' / Path(__file__).relative_to(m.R)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(__file__, dest)
        original_dump(path, obj)

    p.dump = dump
    sys.argv = [sys.argv[0], '--run', args.run]
    m.main()


if __name__ == '__main__':
    main()
