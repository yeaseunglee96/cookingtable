"""Replay published W57 curves and train-select1s/3s policies separately."""
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump, table
from compare_runs import read_run
from query_score_archive import QueryScoreArchive
from temporal_boundary_saved_model import SavedTemporalBoundaries
from temporal_boundary_grid import configurations, condition
from relative_context import select_positive_candidates
from selected_tolerance_diagnostic import greedy_count, counts

SOURCES = ['reselect_boundary_tolerances.py', 'TOLERANCE_SELECTION_PROTOCOL.md', 'search.py', 'compare_runs.py',
           'query_score_archive.py', 'temporal_boundary_saved_model.py', 'temporal_boundary_grid.py',
           'border_change_model.py', 'border_change_scores.py', 'event_profile_model.py',
           'relative_context.py', 'proposal_context.py', 'selected_tolerance_diagnostic.py',
           '../20261019_label_frequency_benchmark/run.py']


def combined(rows, tolerance):
    rows = list(rows)
    result = counts(sum(r['tp_'+str(tolerance)+'s'] for r in rows),
                    sum(r['n_pred'] for r in rows), sum(r['n_ref'] for r in rows))
    result['videos'] = len(rows)
    return result


def main():
    for name in SOURCES:
        rel = (HERE/name).resolve().relative_to(ROOT).as_posix()
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD:'+rel], cwd=ROOT).strip() == subprocess.check_output(['git', 'hash-object', rel], cwd=ROOT).strip(), 'Commit source first'
    source = HERE/'runs/20261021_wave57_temporal_boundaries32'
    publication = json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))
    assert publication['status'] == 'passed'
    names = ['protocol.json', 'configurations.json', 'temporal_boundary_curves.jsonl.gz',
             'temporal_boundary_curve_validation.json', 'per_video_scores.csv', 'selected_by_fold.json',
             'crossfit_per_video_scores.csv', 'predictions.jsonl.gz', 'family_conditions/selected_by_fold.json',
             'family_conditions/crossfit_per_video_scores.csv', 'family_conditions/predictions.jsonl.gz']
    input_hashes = {n: sha(source/n) for n in names}
    assert all(publication['artifact_hashes'][n] == h for n, h in input_hashes.items())
    original = json.loads((source/'protocol.json').read_text(encoding='utf-8'));cfg = original['config']
    archive = QueryScoreArchive(cfg['score_archive_run']);model = SavedTemporalBoundaries(archive, cfg, source)
    configs = json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    assert configs == configurations(cfg) and len(configs) == 2288 and model.receipt == original['content_features']
    items = original['inputs'];folds = original['fold_by_video'];assert items == archive.protocol['inputs']
    assert len(items) == 32 and len({i['source_group'] for i in items}) == 22
    assert sum(len(i['boundaries']) for i in items) == 419 and sum(len(i['segments']) for i in items) == 451
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    variants = sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_joint75'})
    assert len(variants) == 13
    old_choices = {};old_arrays = {}
    for name, folder, variant_names in [('main', source, ['main']), ('families', source/'family_conditions', variants)]:
        choices = json.loads((folder/'selected_by_fold.json').read_text(encoding='utf-8'))
        for row in choices:
            if row['objective'] == 'boundary_f1':old_choices[row.get('variant', 'main'), row['fold']] = row['config_id']
        wanted = set()
        with (folder/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                if row['objective'] == 'boundary_f1':wanted.add((row['config_id'], row['video_id']))
        with gzip.open(folder/'predictions.jsonl.gz', 'rt', encoding='utf-8') as f:
            for line in f:
                row = json.loads(line);key = row['config_id'], row['video_id']
                if key in wanted:old_arrays[key] = row['times_s']
    with (source/'per_video_scores.csv').open(encoding='utf-8-sig', newline='') as f:
        old_counts = {(r['config_id'], r['video_id']): tuple(int(float(r[k])) for k in ['tp', 'n_pred', 'n_ref']) for r in csv.DictReader(f)}
    output = HERE/'diagnostics/20261021_w57_tolerance_selection_v1';output.mkdir(exist_ok=False)
    sources = {n: sha(HERE/n) for n in SOURCES}
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),
                    execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                    source_hashes=sources, source_run=source.name, source_artifact_hashes=input_hashes,
                    source_publication_sha256=sha(source/'publication_validation.json'),
                    config=cfg, inputs=items, fold_by_video=folds, score_archive=archive.receipt,
                    content_features=model.receipt, selection_tolerances_s=[1, 3], evaluation_tolerances_s=[1, 3],
                    primary_tolerance_s=1, paid_calls=0, new_encoder_forwards=0, new_trainable_heads=0,
                    scope='Separate training-fold tolerance selection from published W57 cues;development-exposed,not independent confirmation. Original human density/times unchanged.')
    dump(output/'protocol.json', protocol)
    selections = [];evaluation = [];rankings = [];selected_arrays = []
    queries = exact_rows = exact_arrays = 0
    with threadpool_limits(limits=1), gzip.open(output/'query_counts.csv.gz', 'wt', encoding='utf-8', newline='') as countfile, gzip.open(output/'cutsets.jsonl.gz', 'wt', encoding='utf-8', newline='\n') as cutfile:
        writer = csv.DictWriter(countfile, fieldnames=['outer_fold', 'video_id', 'config_id', 'video_fold', 'cutset_id', 'n_pred', 'n_ref', 'tp_1s', 'tp_3s']);writer.writeheader()
        for fold in range(4):
            grouped = defaultdict(list)
            for item in items:
                vid = item['id'];anchors = archive.anchors[fold, vid];truth = [b['time_s'] for b in item['boundaries']];cache = {}
                for ident, spec in configs.items():
                    score = model.score(fold, vid, spec);resolved = model.resolved(fold, spec)
                    cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                    pred = select_positive_candidates(anchors, score, resolved['spacing_s'], resolved['score_floor'], cap)
                    key = tuple(pred)
                    if key not in cache:
                        cache[key] = dict(cutset_id=str(fold)+'/'+vid+'/'+str(len(cache)), n_pred=len(pred), n_ref=len(truth),
                                          tp_1s=greedy_count(pred, truth, 1), tp_3s=greedy_count(pred, truth, 3))
                        assert cache[key]['tp_3s'] >= cache[key]['tp_1s']
                        cutfile.write(json.dumps(dict(outer_fold=fold, video_id=vid, times_s=pred.tolist(), **cache[key]), separators=(',', ':'))+'\n')
                    row = dict(outer_fold=fold, video_id=vid, config_id=ident, video_fold=folds[vid], **cache[key])
                    writer.writerow(row);grouped[ident].append(row);queries += 1
                    if folds[vid] == fold:
                        assert (row['tp_1s'], row['n_pred'], row['n_ref']) == old_counts[ident, vid];exact_rows += 1
                print(json.dumps(dict(event='tolerance_selection_query', outer_fold=fold, video_id=vid, unique_cutsets=len(cache))), flush=True)
            for tolerance in [1, 3]:
                rank = []
                for ident, rows in grouped.items():
                    train = [r for r in rows if r['video_fold'] != fold];metric = combined(train, tolerance)
                    rank.append((metric['f1'], ident));rankings.append(dict(outer_fold=fold, selection_tolerance_s=tolerance, config_id=ident, **metric))
                for variant in ['main']+variants:
                    value, ident = max((v, k) for v, k in rank if variant == 'main' or condition(configs[k]) == variant)
                    if tolerance == 1:assert old_choices[variant, fold] == ident
                    selections.append(dict(outer_fold=fold, policy=variant, selection_tolerance_s=tolerance,
                                           config_id=ident, configuration=configs[ident], training_f1=value))
                    for row in grouped[ident]:
                        if row['video_fold'] != fold:continue
                        vid = row['video_id'];item = next(i for i in items if i['id'] == vid)
                        spec = configs[ident];resolved = model.resolved(fold, spec)
                        cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                        pred = select_positive_candidates(archive.anchors[fold, vid], model.score(fold, vid, spec), resolved['spacing_s'], resolved['score_floor'], cap)
                        if tolerance == 1:np.testing.assert_array_equal(pred, old_arrays[ident, vid]);exact_arrays += 1
                        selected_arrays.append(dict(outer_fold=fold, policy=variant, selection_tolerance_s=tolerance,
                                                    config_id=ident, video_id=vid, cutset_id=row['cutset_id'], times_s=pred.tolist()))
                        for evaluated in [1, 3]:evaluation.append(dict(policy=variant, selection_tolerance_s=tolerance,
                             evaluation_tolerance_s=evaluated, video_id=vid, source_group=item['source_group'], outer_fold=fold,
                             config_id=ident, cutset_id=row['cutset_id'], **counts(row['tp_'+str(evaluated)+'s'], row['n_pred'], row['n_ref'])))
    assert (queries, exact_rows, exact_arrays, len(rankings), len(selections), len(evaluation), len(selected_arrays)) == (292864, 73216, 448, 18304, 112, 1792, 896)
    table(output/'training_rankings.csv', rankings);dump(output/'selected_by_fold.json', selections)
    table(output/'selected_metrics.csv', evaluation);dump(output/'selected_predictions.json', selected_arrays)
    summary = []
    for variant in ['main']+variants:
        for selected in [1, 3]:
            for evaluated in [1, 3]:
                rows = [r for r in evaluation if r['policy'] == variant and r['selection_tolerance_s'] == selected and r['evaluation_tolerance_s'] == evaluated]
                assert len(rows) == 32
                summary.append(dict(policy=variant, selection_tolerance_s=selected, evaluation_tolerance_s=evaluated,
                     **counts(sum(r['tp'] for r in rows), sum(r['n_pred'] for r in rows), sum(r['n_ref'] for r in rows))))
    dump(output/'summary.json', summary)
    assert all(sha(source/n) == h for n, h in input_hashes.items()) and all(sha(HERE/n) == h for n, h in sources.items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    dump(output/'producer_validation.json', dict(status='producer_complete_independent_checks_and_scene_review_pending',
         outer_query_configuration_rows=queries, original_1s_metric_rows_exact=exact_rows, original_1s_selected_arrays_exact=exact_arrays,
         training_ranking_rows=len(rankings), selected_choices=len(selections), selected_evaluation_rows=len(evaluation),
         source_hashes=sources, protocol_sha256=sha(output/'protocol.json'),
         output_hashes={n: sha(output/n) for n in ['query_counts.csv.gz', 'cutsets.jsonl.gz', 'training_rankings.csv', 'selected_by_fold.json', 'selected_metrics.csv', 'selected_predictions.json', 'summary.json']},
         paid_calls=0, primary_1s_target_redefined=False))
    print(json.dumps([r for r in summary if r['policy'] == 'main']), flush=True)


if __name__ == '__main__':main()
