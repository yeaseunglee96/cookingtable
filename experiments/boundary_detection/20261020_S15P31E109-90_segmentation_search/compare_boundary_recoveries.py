"""Describe saved boundary recoveries without mistaking matching ambiguity for gains."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

from compare_runs import read_run
from frequency_assignment_bounds import assignment_bounds
from search import HERE, ROOT, sha, dump, table, match
from selected_tolerance_diagnostic import greedy_count


def load(name):
    folder = (HERE/'runs'/name).resolve()
    assert folder.is_relative_to((HERE/'runs').resolve())
    publication_folder = folder
    while not (publication_folder/'publication_validation.json').exists():
        assert publication_folder != (HERE/'runs').resolve()
        publication_folder = publication_folder.parent
    publication_path = publication_folder/'publication_validation.json'
    publication = json.loads(publication_path.read_text(encoding='utf-8'))
    assert publication['status'] == 'passed'
    hashes = {}
    for filename in ['protocol.json', 'selected_by_fold.json',
                     'crossfit_per_video_scores.csv', 'predictions.jsonl.gz']:
        path = folder/filename
        digest = sha(path)
        assert publication['artifact_hashes'][path.relative_to(publication_folder).as_posix()] == digest
        hashes[path.relative_to(HERE).as_posix()] = digest
    hashes[publication_path.relative_to(HERE).as_posix()] = sha(publication_path)
    protocol, items, scores, predictions = read_run(folder)
    rows = {}
    totals = Counter()
    for score in scores:
        if score['objective'] != 'boundary_f1':
            continue
        vid = score['video_id']; item = items[vid]
        pred = predictions[score['config_id'], vid]
        truth = [b['time_s'] for b in item['boundaries']]
        nominal, _ = match(pred, truth, 1)
        nominal_hits = {g for g, _ in nominal}
        edges = [(p, g) for p, t in enumerate(pred) for g, ref in enumerate(truth)
                 if abs(t-ref) <= 1+1e-9]
        assert len(nominal) == greedy_count(pred, truth, 1) == int(score['tp'])
        assert len(pred)-len(nominal) == int(score['fp'])
        totals.update(tp=len(nominal), fp=len(pred)-len(nominal), fn=len(truth)-len(nominal))
        for g, boundary in enumerate(item['boundaries']):
            bounds = assignment_bounds(len(pred), len(truth), edges, {g})
            assert bounds['tp'] == len(nominal)
            low, high = bounds['minimum_hits'], bounds['maximum_hits']
            assert low <= int(g in nominal_hits) <= high
            rows[vid, g] = dict(minimum_hit=low, maximum_hit=high,
                                nominal_hit=int(g in nominal_hits),
                                nearby_predictions=[t for t in pred if abs(t-boundary['time_s']) <= 1+1e-9])
    assert len(rows) == 419
    return protocol, items, rows, dict(totals), hashes


def main(before, after, output):
    target = (HERE/'diagnostics'/output).resolve()
    assert target.parent == (HERE/'diagnostics').resolve() and not target.exists()
    prior_protocol, items, prior, prior_totals, hashes = load(before)
    frequency = Counter(' '.join(s['label'].lower().split())
                        for item in items.values() for s in item['segments'])
    rows = []; summaries = []
    for name in after:
        protocol, current_items, current, totals, current_hashes = load(name)
        assert current_items == items and protocol['fold_by_video'] == prior_protocol['fold_by_video']
        hashes.update(current_hashes)
        counts = Counter()
        for key, old in sorted(prior.items()):
            new = current[key]; vid, index = key; item = items[vid]; boundary = item['boundaries'][index]
            if old['maximum_hit'] == 0 and new['minimum_hit'] == 1:
                category = 'certain_recovery'
            elif old['minimum_hit'] == 1 and new['maximum_hit'] == 0:
                category = 'certain_loss'
            elif old['minimum_hit'] == new['minimum_hit'] == 1:
                category = 'certain_retained'
            elif old['maximum_hit'] == new['maximum_hit'] == 0:
                category = 'certain_both_missed'
            else:
                category = 'assignment_ambiguous'
            counts[category] += 1
            count = frequency[' '.join(boundary['raw_label'].lower().split())]
            assert count >= 1
            rows.append(dict(before=before, after=name, video_id=vid, source_group=item['source_group'],
                             reference_index=index, reference_time_s=boundary['time_s'], label=boundary['raw_label'],
                             exact_label_frequency=count, human_boundaries_per_min=len(item['boundaries'])*60/item['duration_s'],
                             category=category, before_assignment=old, after_assignment=new))
        assert sum(counts.values()) == 419
        summaries.append(dict(before=before, after=name, before_counts=prior_totals, after_counts=totals,
                              categories=dict(counts), nominal_tp_change=totals['tp']-prior_totals['tp']))
    assert all(sha(HERE/name) == value for name, value in hashes.items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    target.mkdir()
    dump(target/'boundary_transitions.json', rows); dump(target/'summary.json', summaries)
    text = ['# Saved F1-policy boundary transitions', '',
            'Posthoc descriptive comparison of published predictions at unchanged one-second tolerance. A recovery requires the old reference to be missed in every maximum-cardinality matching and the new reference to be hit in every such matching. Nearby cuts alone are insufficient. Ambiguous per-reference bounds are not additive, so certain gains minus losses need not equal aggregate TP change. No new detector, human judgment, semantic class precision or independent confirmation is established.', '',
            '| After | Certain recovery | Certain loss | Retained | Both missed | Ambiguous | Aggregate TP change |',
            '|---|---:|---:|---:|---:|---:|---:|']
    for row in summaries:
        c = row['categories']
        text.append('| '+row['after']+' | '+' | '.join(str(c.get(k, 0)) for k in ['certain_recovery', 'certain_loss', 'certain_retained', 'certain_both_missed', 'assignment_ambiguous'])+' | '+str(row['nominal_tp_change'])+' |')
    (target/'README.md').write_bytes(('\n'.join(text)+'\n').encode())
    names = ['compare_boundary_recoveries.py', 'compare_runs.py', 'frequency_assignment_bounds.py',
             'selected_tolerance_diagnostic.py', 'search.py']
    dump(target/'receipt.json', dict(status='passed_posthoc_diagnostic_only', created_utc=datetime.now(timezone.utc).isoformat(),
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={n: sha(HERE/n) for n in names}, input_hashes=hashes, reference_rows=len(rows),
         maximum_matching_reference_bounds_checked=419*(1+len(after)),
         outputs={n: sha(target/n) for n in ['boundary_transitions.json', 'summary.json', 'README.md']},
         detector_benchmark_run=False, paid_calls=0,
         scope='Published saved F1-selected outputs only. Reference-wise maximum-matching ambiguity retained;no new scene inspection or inference.'))
    print(json.dumps(summaries), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', required=True); parser.add_argument('--after', action='append', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(); main(args.before, args.after, args.output)
