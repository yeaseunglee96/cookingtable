"""Audit every saved training rank/tie and all selected aggregate tables."""
import argparse
import csv
import itertools
import json
import math
from pathlib import Path
from search import HERE, sha, dump, aggregate
from multiscale_fusion_grid import condition


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def main(run):
    folder = HERE/'runs'/run;target = folder/'selection_consistency_validation.json';assert not target.exists()
    assert json.loads((folder/'multiscale_fusion_prediction_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    configs = json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs']
    variants = sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_joint75'})
    assert len(variants) == 105
    objectives = ['boundary_f1', 'interval_iou'];train = {};inputs = {};ranking_rows = 0
    for fold in range(4):
        path = folder/f'outer_fold_{fold}_selection_scores.csv';rows = read(path)
        lookup = {(r['objective'], r['config_id']): r for r in rows}
        assert len(rows) == 21208 and set(lookup) == set(itertools.product(objectives, configs))
        train[fold] = lookup;ranking_rows += len(rows);inputs[path.name] = sha(path)

    protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));source=HERE/'runs'/protocol['config']['source_run'];publication=json.loads((source/'publication_validation.json').read_text(encoding='utf-8'))
    assert publication['status']=='passed';old_configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs'];assert len(old_configs)==6068 and all(configs[k]==v for k,v in old_configs.items())
    old_selected={(r['fold'],r['objective']):r for r in json.loads((source/'selected_by_fold.json').read_text(encoding='utf-8'))};old_rows_checked=old_choices=0;source_inputs={}
    for fold in range(4):
        old_path=source/f'outer_fold_{fold}_selection_scores.csv';assert sha(old_path)==publication['artifact_hashes'][old_path.name];source_inputs[old_path.name]=sha(old_path)
        old_rows=read(old_path);assert len(old_rows)==12136
        for old_row in old_rows:
            current=train[fold][old_row['objective'],old_row['config_id']];assert set(current)==set(old_row)
            assert all(abs(float(current[k])-float(v))<=1e-12 for k,v in old_row.items() if k not in ['objective','config_id']);old_rows_checked+=1
        for objective in objectives:
            field='f1' if objective=='boundary_f1' else 'gt_matched_miou_macro_video';_,ident=max((float(train[fold][objective,k][field]),k) for k in old_configs)
            assert ident==old_selected[fold,objective]['config_id'];old_choices+=1
    assert old_rows_checked==48544 and old_choices==8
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
    assert ranking_rows == 84832 and choices == 848 and summaries == 212
    proof = dict(status='passed', training_ranking_rows_checked=ranking_rows, selected_choices_checked=choices,
        selected_summary_rows_checked=summaries, inherited_training_rows_checked=old_rows_checked, inherited_training_choices_exact=old_choices, inherited_training_source_hashes=source_inputs, input_hashes=inputs, verifier_sha256=sha(Path(__file__)),
        scope='Saved training-rank maxima/ties and selected aggregate consistency,not independent recomputation of every outer-training query metric or a final unexposed evaluation.',
        model_calls=0, paid_calls=0)
    dump(target, proof);print(json.dumps({k: v for k, v in proof.items() if k != 'input_hashes'}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('run')
    main(parser.parse_args().run)
