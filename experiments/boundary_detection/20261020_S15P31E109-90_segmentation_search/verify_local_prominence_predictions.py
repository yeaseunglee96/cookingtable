"""Check all output constraints, selected utility optima and graph boundary counts."""
import argparse
import csv
import hashlib
import gzip
import itertools
import json
import math
from pathlib import Path
import networkx as nx
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from local_prominence_grid import configurations
from local_prominence_saved_model import SavedLocalProminenceBoundaries
from multiscale_fusion_sources import source_names
from verify_calibrated_selection import optimum


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def iter_rows(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:yield from csv.DictReader(stream)


def main(run):
    folder = HERE/'runs'/run;target = folder/'local_prominence_prediction_validation.json'
    assert not target.exists()
    protocol = json.loads((folder/'protocol.json').read_text(encoding='utf-8'));cfg = protocol['config']
    validation = json.loads((folder/'validation.json').read_text(encoding='utf-8'))
    assert validation['status'] == 'passed' and validation['conditions'] == 311680
    assert all(v for k, v in validation.items() if k.endswith('_unchanged'))
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    assert sha(HERE/'config_local_prominence_search.json') == protocol['config_sha256']
    source=HERE/'runs'/cfg['source_run']
    archive = QueryScoreArchive(cfg['score_archive_run']);model = SavedLocalProminenceBoundaries(archive, cfg, folder)
    assert model.receipt == protocol['content_features'] and archive.receipt == protocol['score_archive']
    assert archive.protocol['inputs'] == protocol['inputs'] and archive.protocol['fold_by_video'] == protocol['fold_by_video']
    configs = json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs']
    assert configs == configurations(cfg)
    items = {r['id']: r for r in protocol['inputs']}
    rows = read(folder/'crossfit_per_video_scores.csv')+read(folder/'family_conditions/crossfit_per_video_scores.csv')
    assert len(rows) == 448
    wanted = {(r['config_id'], r['video_id']) for r in rows}
    allkeys = set();saved = {};scores = {};controls = [];utility_checks = 0;max_gap = 0.
    with gzip.open(folder/'predictions.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line);ident, vid = row['config_id'], row['video_id'];key = ident, vid
            assert key not in allkeys;allkeys.add(key)
            spec = configs[ident];item = items[vid];fold = protocol['fold_by_video'][vid]
            anchors = archive.anchors[fold, vid];times = row['times_s'];resolved = model.resolved(fold, spec)
            assert times == sorted(set(times)) and all(0 < t < item['duration_s'] for t in times)
            assert set(times) <= set(anchors)
            score_spec = {k: v for k, v in spec.items() if k not in ['score_floor', 'spacing_s', 'cap_per_min']}
            score_key = vid, json.dumps(score_spec, sort_keys=True)
            if score_key not in scores:
                scores[score_key] = model.score(fold, vid, spec)
            score = scores[score_key];utility = score-resolved['score_floor']
            idx = [int(np.searchsorted(anchors, t)) for t in times]
            assert all(utility[j] > 0 for j in idx)
            assert all(b-a >= resolved['spacing_s']-1e-9 for a, b in zip(times, times[1:]))
            cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            assert cap is None or len(times) <= cap
            if spec['family'] == 'frozen_wave60':
                np.testing.assert_array_equal(times, model.expected[spec['base_objective'], vid])
                controls.append(key)
            if key in wanted:
                gap = abs(optimum(anchors, utility, resolved['spacing_s'], cap)-float(utility[idx].sum()))
                assert gap <= 1e-9
                max_gap = max(max_gap, gap);utility_checks += 1;saved[key] = times
    assert allkeys == set(itertools.product(configs, items)) and len(allkeys) == 311680
    assert set(saved) == wanted and utility_checks == len(wanted) and len(controls) == 64
    for row in rows:
        times = saved[row['config_id'], row['video_id']];truth = items[row['video_id']]['boundaries']
        graph = nx.Graph()
        for i, ref in enumerate(truth):
            for j, time in enumerate(times):
                if abs(time-ref['time_s']) <= 1+1e-9:
                    graph.add_edge(('gt', i), ('pred', j))
        tp = len(nx.max_weight_matching(graph, maxcardinality=True))
        assert tp == int(float(row['tp'])) and len(times)-tp == int(float(row['fp'])) and len(truth)-tp == int(float(row['fn']))
        precision = tp/len(times) if times else 0.;recall = tp/len(truth)
        f1 = 2*tp/(len(times)+len(truth))
        for field, value in [('precision', precision), ('recall', recall), ('f1', f1), ('n_pred', len(times)), ('n_ref', len(truth))]:
            assert math.isclose(float(row[field]), value, rel_tol=1e-10, abs_tol=1e-10)
    before = source
    old_metrics = {(r['objective'], r['video_id']): r for r in read(before/'crossfit_per_video_scores.csv')}
    assert len(old_metrics)==64
    metric_checks = 0;maximum_metric_error=0.;metric_control_keys=set()
    for row in iter_rows(folder/'per_video_scores.csv'):
        spec = configs[row['config_id']]
        if spec['family'] != 'frozen_wave60':
            continue
        control_key=spec['base_objective'],row['video_id']
        assert control_key not in metric_control_keys;metric_control_keys.add(control_key)
        previous = old_metrics[spec['base_objective'], row['video_id']]
        for field, value in previous.items():
            if field in ['objective', 'config_id', 'video_id', 'source_group']:
                continue
            error=abs(float(row[field])-float(value));assert error<=1e-12
            maximum_metric_error=max(maximum_metric_error,error)
        metric_checks += 1
    assert metric_checks == 64 and metric_control_keys==set(old_metrics)
    assert all(sha(source/n)==h for n,h in model.receipt['source_hashes'].items())
    assert all(sha(ROOT/r['label']) == r['label_sha256'] for r in items.values())
    assert all(sha(HERE/n) == h for n, h in protocol['dependencies'].items())
    dump(folder/'inherited_control_validation.json', dict(status='passed', selected_arrays_exact=64,
        validation_metric_rows_checked=64, maximum_control_metric_error=maximum_metric_error, source_run=cfg['source_run'], source_hashes=model.receipt['source_hashes'],
        scope='Two original fold-selected W60automatic policies;64timestamps exact and metric rows within1e-12,not a full old-grid replay.', model_calls=0, paid_calls=0))
    proof = dict(status='passed', predictions_checked=311680, selected_boundary_rows_checked=448,
        family_boundary_rows_checked=384, selected_unique_utility_optima_checked=utility_checks, maximum_utility_gap=max_gap,
        control_arrays_exact=64, control_metric_rows_checked=64, maximum_control_metric_error=maximum_metric_error, model_inputs=model.receipt,
        input_hashes={n: sha(folder/n) for n in ['protocol.json', 'validation.json', 'configurations.json', 'predictions.jsonl.gz', 'crossfit_per_video_scores.csv', 'family_conditions/crossfit_per_video_scores.csv', 'per_video_scores.csv', 'local_prominence_curve_validation.json', 'local_prominence_curves.jsonl.gz']},
        source_hashes={n:sha(HERE/n) for n in source_names('verify_local_prominence_predictions.py')}, verifier_sha256=sha(Path(__file__)), independent_utility_source_sha256=sha(HERE/'verify_calibrated_selection.py'),
        scope='All311680 heldout outputs satisfy candidates/positive utility/spacing/cap;selected unique utility optima use explicit-last-node/count DAG,all448 selected rows use independent NetworkX boundary cardinality and scalar P/R/F1. Original64W60timestamps exact and metric rows within1e-12. No full old-grid metric replay. Interval matching and semantic review remain separate.',
        model_calls=0, new_model_forwards=0, paid_calls=0)
    dump(target, proof)
    print(json.dumps({k: v for k, v in proof.items() if k not in ['model_inputs', 'input_hashes', 'source_hashes']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('run')
    main(parser.parse_args().run)
