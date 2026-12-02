"""Independently audit full archived-curve tolerance selection before scene review."""
from collections import Counter, defaultdict
import contextlib
import csv
from datetime import datetime, timezone
from fractions import Fraction
import gzip
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import traceback
import networkx as nx
import numpy as np
import psutil
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from motion_boundary_saved_model import SavedMotionBoundaries
from motion_boundary_grid import configurations, condition
from relative_context import select_positive_candidates
from verify_calibrated_selection import optimum


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def cardinality(pred, truth, tolerance):
    graph = nx.Graph();top = {('g', i) for i in range(len(truth))}
    graph.add_nodes_from(top)
    edges = np.nonzero(abs(np.asarray(truth)[:, None]-np.asarray(pred)[None, :]) <= tolerance+1e-9)
    graph.add_edges_from((('g', int(g)), ('p', int(p))) for g, p in zip(*edges))
    matched = nx.algorithms.bipartite.maximum_matching(graph, top_nodes=top)
    return sum(n in matched for n in top)


def metrics(values, tolerance):
    tp = values['tp_'+str(tolerance)+'s'];n = values['n_pred'];g = values['n_ref']
    return dict(tp=tp, fp=n-tp, fn=g-tp, n_pred=n, n_ref=g,
                precision=tp/n if n else 0., recall=tp/g if g else 0.,
                f1=float(Fraction(2*tp, n+g)) if n+g else 0., videos=values['videos'])


def main():
    folder = HERE/'diagnostics/20261021_w58_tolerance_selection_v1'
    target = folder/'full_numerical_validation.json';assert not target.exists()
    p = read(folder/'protocol.json');v = read(folder/'producer_validation.json')
    assert v['status'] == 'producer_complete_independent_checks_and_scene_review_pending'
    assert all(sha(folder/n) == h for n, h in v['output_hashes'].items())
    assert sha(folder/'protocol.json') == v['protocol_sha256']
    source = HERE/'runs'/p['source_run'];publication = read(source/'publication_validation.json')
    assert publication['status'] == 'passed' and sha(source/'publication_validation.json') == p['source_publication_sha256']
    assert all(sha(source/n) == h == publication['artifact_hashes'][n] for n, h in p['source_artifact_hashes'].items())
    cfg = p['config'];configs = configurations(cfg);items = {i['id']: i for i in p['inputs']};folds = p['fold_by_video']
    archive = QueryScoreArchive(cfg['score_archive_run']);model = SavedMotionBoundaries(archive, cfg, source)
    assert archive.receipt == p['score_archive'] and model.receipt == p['content_features']
    assert archive.protocol['fold_by_video'] == folds and archive.protocol['inputs'] == p['inputs']
    groups = defaultdict(set)
    for vid, item in items.items():groups[item['source_group']].add(folds[vid])
    assert len(groups) == 22 and all(len(x) == 1 for x in groups.values())
    cutsets = {};query_cutsets = defaultdict(set)
    with gzip.open(folder/'cutsets.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line);key = row['cutset_id'];fold = row['outer_fold'];vid = row['video_id'];times = row['times_s']
            assert key not in cutsets and fold in range(4) and vid in items
            assert times == sorted(set(times)) and all(0 < t < items[vid]['duration_s'] for t in times)
            assert set(times) <= set(archive.anchors[fold, vid]) and tuple(times) not in query_cutsets[fold, vid]
            query_cutsets[fold, vid].add(tuple(times))
            truth = [b['time_s'] for b in items[vid]['boundaries']]
            assert row['n_pred'] == len(times) and row['n_ref'] == len(truth)
            for tolerance in [1, 3]:assert row['tp_'+str(tolerance)+'s'] == cardinality(times, truth, tolerance)
            cutsets[key] = row
            if len(cutsets)%10000 == 0:print(json.dumps(dict(event='cutsets_independently_matched', count=len(cutsets))), flush=True)
    assert len(query_cutsets) == 128
    selected = read(folder/'selected_predictions.json');assert len(selected) == 1664
    wanted = {(r['outer_fold'], r['video_id'], r['config_id']) for r in selected}
    selected_queries = {};seen = set();used = set();coverage = Counter();stats = defaultdict(Counter)
    with (source/'per_video_scores.csv').open(encoding='utf-8-sig', newline='') as stream:
        old_counts = {(r['config_id'], r['video_id']): tuple(int(float(r[k])) for k in ['tp', 'n_pred', 'n_ref']) for r in csv.DictReader(stream)}
    exact_rows = original_controls = 0
    with gzip.open(folder/'query_counts.csv.gz', 'rt', encoding='utf-8', newline='') as stream:
        for raw in csv.DictReader(stream):
            fold, vid, ident = int(raw['outer_fold']), raw['video_id'], raw['config_id'];key = fold, vid, ident
            assert fold in range(4) and vid in items and ident in configs and key not in seen;seen.add(key);coverage[fold, vid] += 1
            cut = cutsets[raw['cutset_id']];used.add(raw['cutset_id'])
            assert (cut['outer_fold'], cut['video_id']) == (fold, vid) and int(raw['video_fold']) == folds[vid]
            assert all(int(raw[k]) == cut[k] for k in ['tp_1s', 'tp_3s', 'n_pred', 'n_ref'])
            spec = configs[ident];resolved = model.resolved(fold, spec);item = items[vid]
            cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
            pred = select_positive_candidates(archive.anchors[fold, vid], model.score(fold, vid, spec), resolved['spacing_s'], resolved['score_floor'], cap)
            np.testing.assert_array_equal(pred, cut['times_s'])
            if spec['family'] == 'frozen_joint75' and fold == folds[vid]:
                np.testing.assert_array_equal(pred, model.expected[spec['base_objective'], vid]);original_controls += 1
            if fold == folds[vid]:
                assert (cut['tp_1s'], cut['n_pred'], cut['n_ref']) == old_counts[ident, vid];exact_rows += 1
            else:
                stats[fold, ident].update({k: cut[k] for k in ['tp_1s', 'tp_3s', 'n_pred', 'n_ref']});stats[fold, ident]['videos'] += 1
            if key in wanted:selected_queries[key] = raw['cutset_id']
    assert len(seen) == 583168 and len(coverage) == 128 and set(coverage.values()) == {4556}
    assert used == set(cutsets) and set(selected_queries) == wanted and exact_rows == 145792 and original_controls == 64
    ranking_keys = set()
    with (folder/'training_rankings.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            fold, tolerance, ident = int(row['outer_fold']), int(row['selection_tolerance_s']), row['config_id']
            key = fold, tolerance, ident;assert key not in ranking_keys and tolerance in [1, 3];ranking_keys.add(key)
            assert all(abs(float(row[k])-value) <= 1e-12 for k, value in metrics(stats[fold, ident], tolerance).items())
    assert ranking_keys == set(itertools.product(range(4), [1, 3], configs)) and len(ranking_keys) == 36448
    old_choices = {}
    for name in ['selected_by_fold.json', 'family_conditions/selected_by_fold.json']:
        for row in read(source/name):
            if row['objective'] == 'boundary_f1':old_choices[row.get('variant', 'main'), row['fold']] = row['config_id']
    scopes = ['main']+sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_joint75'})
    choices = {};choice_rows = read(folder/'selected_by_fold.json')
    for row in choice_rows:
        fold, tolerance, scope = row['outer_fold'], row['selection_tolerance_s'], row['policy'];key = fold, tolerance, scope
        assert key not in choices
        candidates = [k for k in configs if scope == 'main' or condition(configs[k]) == scope]
        def rank(ident):
            s = stats[fold, ident];return Fraction(s['tp_'+str(tolerance)+'s'], s['n_pred']+s['n_ref']), ident
        _, ident = max(rank(k) for k in candidates)
        assert row['config_id'] == ident and row['configuration'] == configs[ident]
        assert abs(row['training_f1']-metrics(stats[fold, ident], tolerance)['f1']) <= 1e-12
        if tolerance == 1:assert old_choices[scope, fold] == ident
        choices[key] = ident
    assert len(choices) == len(choice_rows) == 208 and set(choices) == set(itertools.product(range(4), [1, 3], scopes))
    old_wanted = {(r['config_id'], r['video_id']) for r in selected if r['selection_tolerance_s'] == 1};old_arrays = {}
    for filename in ['predictions.jsonl.gz', 'family_conditions/predictions.jsonl.gz']:
        with gzip.open(source/filename, 'rt', encoding='utf-8') as stream:
            for line in stream:
                r = json.loads(line);key = r['config_id'], r['video_id']
                if key in old_wanted:old_arrays[key] = r['times_s']
    checked = set();maximum = 0.;baseline = 0
    for row in selected:
        fold, vid, ident = row['outer_fold'], row['video_id'], row['config_id'];key = fold, vid, ident
        assert fold == folds[vid] and choices[fold, row['selection_tolerance_s'], row['policy']] == ident
        assert row['cutset_id'] == selected_queries[key] and row['times_s'] == cutsets[row['cutset_id']]['times_s']
        if row['selection_tolerance_s'] == 1:assert row['times_s'] == old_arrays[ident, vid];baseline += 1
        if key in checked:continue
        checked.add(key);spec = configs[ident];resolved = model.resolved(fold, spec);anchors = archive.anchors[fold, vid]
        utility = model.score(fold, vid, spec)-resolved['score_floor'];idx = np.searchsorted(anchors, row['times_s'])
        assert all(utility[i] > 0 for i in idx) and all(b-a >= resolved['spacing_s']-1e-9 for a, b in zip(row['times_s'], row['times_s'][1:]))
        cap = None if resolved['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*resolved['cap_per_min'])
        gap = abs(optimum(anchors, utility, resolved['spacing_s'], cap)-float(utility[idx].sum()))
        assert gap <= 1e-9;maximum = max(maximum, gap)
    assert baseline == 832
    matching = read(folder/'selected_matching_validation.json');assert matching['status'] == 'passed_selected_matching_only'
    assert all(sha(folder/n) == h for n, h in matching['input_hashes'].items())
    assert all(sha(HERE/n)==h for n,h in matching['source_hashes'].items())
    assert all(sha(folder/n) == h for n, h in v['output_hashes'].items())
    assert all(sha(HERE/n) == h for n, h in p['source_hashes'].items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    dump(target, dict(status='passed_numeric_only', cutsets_independently_matched=len(cutsets),
         independent_matching_algorithm='NetworkX Hopcroft-Karp for both1s/3s on every deduplicated cutset',
         all_outer_query_configurations_replayed=len(seen), training_rankings_checked=len(ranking_keys),
         exact_rational_selected_choices_checked=len(choices), selected_unique_utility_optima_checked=len(checked),
         maximum_utility_gap=maximum, original_1s_selected_arrays_exact=baseline, original_1s_count_rows_exact=exact_rows,
         original_frozen_control_arrays_exact=original_controls, source_group_fold_assignment_checked=True,
         selected_matching_validation_sha256=sha(folder/'selected_matching_validation.json'),
         input_hashes={n: sha(folder/n) for n in ['protocol.json', 'producer_validation.json']+list(v['output_hashes'])},
         verifier_sha256=sha(Path(__file__)), actual_scene_review_complete=False, paid_calls=0,
         scope='Every saved cutset cardinality,all583168config/query associations,all training ranks/exact rational choices,and selected utility optima. Does not rederive neural features or eliminate development exposure. Original-scene review remains pending.'))
    print(json.dumps(dict(status='passed_numeric_only', cutsets=len(cutsets), query_configurations=len(seen), choices=len(choices), utility_optima=len(checked))), flush=True)


def execute():
    base = HERE/'pipeline_receipts';target = base/'20261021_w58_tolerance_numeric_v1.json'
    out, err = base/'20261021_w58_tolerance_numeric_v1_stdout.txt', base/'20261021_w58_tolerance_numeric_v1_stderr.txt'
    assert not target.exists() and not out.exists() and not err.exists()
    protocol = read(HERE/'diagnostics/20261021_w58_tolerance_selection_v1/protocol.json')
    names = list(dict.fromkeys(['verify_motion_tolerance_selection.py','verify_motion_tolerance_selected_matching.py', 'verify_calibrated_selection.py']+list(protocol['source_hashes'])))
    for name in names:
        rel = (HERE/name).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+rel], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', rel], cwd=ROOT).strip()
    me = psutil.Process();state = dict(status='running_independent_tolerance_verification', pid=me.pid,
         create_time=me.create_time(), command=me.cmdline(), started_utc=datetime.now(timezone.utc).isoformat(),
         execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
         source_hashes={n: sha(HERE/n) for n in names}, stdout=out.relative_to(HERE).as_posix(), stderr=err.relative_to(HERE).as_posix(), paid_calls=0)
    dump(target, state);failure = None
    with out.open('x', encoding='utf-8') as so, err.open('x', encoding='utf-8') as se, contextlib.redirect_stdout(so), contextlib.redirect_stderr(se), threadpool_limits(limits=1):
        try:main()
        except BaseException as error:failure = error;traceback.print_exc()
    state.update(status='failed_preserve_partial_checks' if failure else 'passed_numeric_only', exit_code=1 if failure else 0,
                 completed_utc=datetime.now(timezone.utc).isoformat(), stdout_sha256=sha(out), stderr_sha256=sha(err))
    dump(target, state)
    if failure:raise failure


if __name__ == '__main__':execute()
