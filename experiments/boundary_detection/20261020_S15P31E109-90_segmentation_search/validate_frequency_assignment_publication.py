"""Recheck every stored group count, aggregate and ambiguous matching witness."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
from search import HERE, ROOT, sha, dump


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def main():
    folder = HERE/'diagnostics/20261020_frequency_assignment_v1';target = folder/'publication_validation.json'
    assert not target.exists()
    receipt = json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
    protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'))
    assert receipt['status'] == 'passed' and receipt['source_hashes'] == protocol['source_hashes']
    assert all(sha(HERE/n) == h for n, h in receipt['source_hashes'].items())
    assert all(sha(folder/n) == h for n, h in receipt['output_hashes'].items())
    cfg = protocol['config'];source = HERE/'runs'/cfg['sources'][0]['run']
    inputs = json.loads((source/'protocol.json').read_text(encoding='utf-8'))['inputs'];items = {i['id']: i for i in inputs}
    norm = lambda s: ' '.join(s.lower().split())
    counts = Counter(norm(s['label']) for i in inputs for s in i['segments'])
    rows = read(folder/'per_video.csv');summary = read(folder/'summary.csv')
    assert len(rows) == 768 and len(summary) == 24
    groups = defaultdict(list);lookup = {};targets_by_key = {}
    for row in rows:
        vid = row['video_id'];bucket = row['bucket']
        targets = []
        for j, b in enumerate(items[vid]['boundaries']):
            n = counts[norm(b['raw_label'])];name = 'singleton' if n == 1 else '2_to_4' if n < 5 else 'at_least_5'
            if name == bucket:
                targets.append(j)
        lo, point, hi, total = (int(row[k]) for k in ['minimum_hits', 'nominal_hits', 'maximum_hits', 'n_ref'])
        assert len(targets) == total and 0 <= lo <= point <= hi <= total and hi <= int(row['overall_tp'])
        assert int(row['width']) == hi-lo
        key = row['method'], row['objective'], vid, int(row['tolerance_s']), bucket
        assert key not in lookup;lookup[key] = row;targets_by_key[key] = targets
        groups[row['method'], row['objective'], int(row['tolerance_s']), bucket].append(row)
    for row in summary:
        subset = groups[row['method'], row['objective'], int(row['tolerance_s']), row['bucket']]
        assert len(subset) == 32
        for field in ['n_ref', 'nominal_hits', 'minimum_hits', 'maximum_hits']:
            assert int(row[field]) == sum(int(r[field]) for r in subset)
        for fraction, count in [('nominal_recall', 'nominal_hits'), ('lower_recall', 'minimum_hits'), ('upper_recall', 'maximum_hits')]:
            assert math.isclose(float(row[fraction]), int(row[count])/int(row['n_ref']), rel_tol=0, abs_tol=1e-12)
    witnesses = json.loads((folder/'witnesses.json').read_text(encoding='utf-8'));seen = set()
    for w in witnesses:
        key = w['method'], w['objective'], w['video_id'], w['tolerance_s'], w['bucket']
        assert key not in seen;seen.add(key);row = lookup[key]
        assert int(row['width']) > 0
        assert w['target_reference_indices'] == targets_by_key[key]
        assert w['reference_times'] == [b['time_s'] for b in items[w['video_id']]['boundaries']]
        for field, hit in [('minimum_witness', 'minimum_hits'), ('maximum_witness', 'maximum_hits')]:
            pairs = w[field]
            assert len(pairs) == len({p for p, g in pairs}) == len({g for p, g in pairs}) == w['overall_tp']
            assert all(0 <= p < len(w['prediction_times']) and 0 <= g < len(w['reference_times']) and abs(w['prediction_times'][p]-w['reference_times'][g]) <= w['tolerance_s']+1e-9 for p, g in pairs)
            assert sum(g in w['target_reference_indices'] for p, g in pairs) == w[hit] == int(row[hit])
    assert seen == {k for k, r in lookup.items() if int(r['width']) > 0} and len(seen) == 108
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in inputs)
    for s in cfg['sources']:
        assert all(sha(HERE/'runs'/s['run']/n) == h for n, h in receipt['input_hashes'][s['name']]['files'].items())
    dump(target, dict(status='passed', per_video_rows=768, summary_rows=24, ambiguous_witness_rows=108,
        matching_witnesses_checked=216, receipt_sha256=sha(folder/'receipt.json'),
        source_sha256=sha(Path(__file__)), outputs=receipt['output_hashes'],
        scope='Stored label-frequency counts/aggregates and every ambiguous min/max witness feasible with exact cardinality/group hits. Optimization kernel separately tested against120 exhaustive graphs;this check does not independently solve all actual optima again.',
        new_model_forwards=0, paid_calls=0))
    print(json.dumps(dict(status='passed', per_video_rows=768, ambiguous_witness_rows=108, matching_witnesses=216)), flush=True)


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
