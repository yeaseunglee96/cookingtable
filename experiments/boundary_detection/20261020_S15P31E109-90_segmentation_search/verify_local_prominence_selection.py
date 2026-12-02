"""Audit every saved training rank/tie and all selected aggregate tables."""
import argparse
import csv
import itertools
import json
import math
from pathlib import Path
from search import HERE, sha, dump, aggregate
from local_prominence_grid import condition
from multiscale_fusion_sources import source_names


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def main(run):
    folder = HERE/'runs'/run;target = folder/'selection_consistency_validation.json';assert not target.exists()
    assert json.loads((folder/'local_prominence_prediction_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    configs = json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs']
    variants = sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_wave60'})
    assert len(variants) == 6
    objectives = ['boundary_f1', 'interval_iou'];train = {};inputs = {};ranking_rows = 0
    for fold in range(4):
        path = folder/f'outer_fold_{fold}_selection_scores.csv';rows = read(path)
        lookup = {(r['objective'], r['config_id']): r for r in rows}
        assert len(rows) == 19480 and set(lookup) == set(itertools.product(objectives, configs))
        train[fold] = lookup;ranking_rows += len(rows);inputs[path.name] = sha(path)

    choices = summaries = 0
    for directory, restricted in [(folder, False), (folder/'family_conditions', True)]:
        summary_name = 'summary.json' if restricted else 'crossfit_summary.json'
        selected = json.loads((directory/'selected_by_fold.json').read_text(encoding='utf-8'))
        strings = {'objective', 'policy', 'variant', 'config_id', 'video_id', 'source_group'}
        scores = [{k: v if k in strings else float(v) for k, v in r.items()} for r in read(directory/'crossfit_per_video_scores.csv')]
        summary = json.loads((directory/summary_name).read_text(encoding='utf-8'))
        expected = set(itertools.product(variants if restricted else [None], objectives, range(4)))
        assert len(selected) == len(expected) and {(r.get('variant') if restricted else None, r['objective'], r['fold']) for r in selected} == expected
        for row in selected:
            variant = row['variant'] if restricted else None;fold = row['fold'];objective = row['objective']
            field = 'f1' if objective == 'boundary_f1' else 'gt_matched_miou_macro_video'
            eligible = [key for key, spec in configs.items() if not restricted or condition(spec) == variant]
            value, ident = max((float(train[fold][objective, key][field]), key) for key in eligible)
            assert row['config_id'] == ident and row['configuration'] == configs[ident]
            assert math.isclose(row['development_selection_score'], value, rel_tol=1e-10, abs_tol=1e-10)
            held = [r for r in scores if r['objective'] == objective and r['fold'] == fold and (not restricted or r['variant'] == variant)]
            assert held and all(r['config_id'] == ident for r in held)
            for k, v in aggregate(held).items():
                assert math.isclose(v, row['validation'][k], rel_tol=1e-10, abs_tol=1e-10)
            choices += 1
        for row in summary:
            held = [r for r in scores if (r['policy'] == row['policy'] if restricted else r['objective'] == row['objective'])]
            assert len(held) == 32
            for k, v in aggregate(held).items():
                assert math.isclose(v, row[k], rel_tol=1e-10, abs_tol=1e-10)
            summaries += 1
        for name in ['selected_by_fold.json', 'crossfit_per_video_scores.csv', summary_name]:
            inputs[(directory/name).relative_to(folder).as_posix()] = sha(directory/name)
    assert ranking_rows == 77920 and choices == 56 and summaries == 14
    proof = dict(status='passed', training_ranking_rows_checked=ranking_rows, selected_choices_checked=choices,
        selected_summary_rows_checked=summaries, input_hashes=inputs, source_hashes={n:sha(HERE/n) for n in source_names('verify_local_prominence_selection.py')}, verifier_sha256=sha(Path(__file__)),
        scope='Saved training-rank maxima/ties and selected aggregate consistency,not independent recomputation of every outer-training query metric or a final unexposed evaluation.',
        model_calls=0, paid_calls=0)
    dump(target, proof);print(json.dumps({k: v for k, v in proof.items() if k not in ['input_hashes','source_hashes']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('run')
    main(parser.parse_args().run)
