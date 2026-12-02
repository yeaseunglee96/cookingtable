"""Compare one-way/reverse-supported joint75 profiles with frozen joint75 policies on original folds."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import time
from importlib import metadata
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump, table, evaluate, aggregate
from query_score_archive import QueryScoreArchive
from reciprocal_profile_model import ReciprocalProfiles, configurations, condition
from relative_context import select_positive_candidates


def training_rankings(grouped, fold, objective):
    assert objective in ['boundary_f1', 'interval_iou']
    ranking = [];rows = []
    for ident, values in grouped.items():
        train = [r for r in values if r['fold'] != fold]
        assert train and any(r['fold'] == fold for r in values)
        metric = aggregate(train)
        value = metric['f1'] if objective == 'boundary_f1' else metric['gt_matched_miou_macro_video']
        ranking.append((value, ident));rows.append(dict(objective=objective, config_id=ident, **metric))
    return ranking, rows


def main(run):
    assert Path(run).name == run and run not in ['.', '..']
    out = HERE/'runs'/run;out.mkdir(exist_ok=False);start = time.perf_counter()
    cfgpath = HERE/'config_reciprocal_profiles.json';cfg = json.loads(cfgpath.read_text(encoding='utf-8'))
    assert not any(cfg[k] for k in ['paid_api_calls_allowed', 'new_encoder_training', 'new_trainable_head'])
    preflight_path = HERE/'diagnostics'/cfg['reciprocal_pilot']/'receipt.json'
    preflight = json.loads(preflight_path.read_text(encoding='utf-8'))
    assert preflight['status'] == 'passed' and not preflight['completed_detector_benchmark']
    assert all(sha(HERE/n) == h for n, h in preflight['source_hashes'].items())
    archive = QueryScoreArchive(cfg['score_archive_run']);model = ReciprocalProfiles(archive, cfg)
    adapter_path = HERE/'diagnostics/20261020_reciprocal_adapter_v1/receipt.json'
    adapter = json.loads(adapter_path.read_text(encoding='utf-8'))
    assert adapter['status'] == 'passed' and adapter['frozen_control_arrays_exact'] == 64
    assert all(sha(HERE/n) == h for n,h in adapter['source_hashes'].items())
    assert model.receipt == adapter['adapter_inputs']
    dependencies = ['search.py','reciprocal_profile_model.py','reciprocal_profile_scores.py','joint_profile_model.py','content_profile_model.py','directed_profile_model.py','event_profile_model.py','context_neighbor_pool.py','activity_fusion.py','border_change_model.py','query_score_archive.py','relative_context.py','proposal_context.py']
    protocol = dict(run_id=run, created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        execution_source_sha256=sha(Path(__file__)), dependencies={n: sha(HERE/n) for n in dependencies},
        config=cfg, config_file=cfgpath.name, config_sha256=sha(cfgpath),
        inputs=archive.protocol['inputs'], fold_by_video=archive.protocol['fold_by_video'],
        score_archive=archive.receipt, content_features=model.receipt, preflight_sha256=sha(preflight_path), adapter_validation_sha256=sha(adapter_path),
        scope='Same development-exposed32 videos and original human density. Frozen W42 policies selected within each outer-training fold;new mixture/floor/spacing/cap selected on that same outer-training fold. No query GT count/label enters score derivation. One-way/reverse-neighbor support on frozen joint75 vectors and original reference pools;whole query images only,not independent final confirmation.',
        environment=dict(python=sys.version,package_versions={n:metadata.version(n) for n in ['numpy','scipy','networkx','threadpoolctl','ruptures']},numerical_threads=2),
        model_calls=0, new_model_forwards=0, paid_calls=0)
    dump(out/'protocol.json', protocol)
    configs = configurations(cfg);dump(out/'configurations.json', dict(configs=configs))
    items = protocol['inputs'];folds = protocol['fold_by_video']
    assert len(items) == 32 and sum(len(i['boundaries']) for i in items) == 419
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    families = sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_joint75'})
    assert len(families) == 5
    selected = [];cv = [];family_selected = [];family_cv = [];validation_rows = [];controls = [];unique = 0
    dump(out/'reciprocal_pilot_source.json', dict(preflight_sha256=sha(preflight_path), source_directory=cfg['reciprocal_pilot'], source_outputs=preflight['outputs']))
    with threadpool_limits(limits=2), gzip.open(out/'predictions.jsonl.gz', 'wt', encoding='utf-8', newline='\n') as stream:
        for fold in range(4):
            grouped = defaultdict(list)
            for item in items:
                vid = item['id'];anchors = archive.anchors[fold, vid];cache = {}
                for ident, spec in configs.items():
                    score = model.score(fold, vid, spec);resolved = model.resolved(fold, spec)
                    cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                    pred = select_positive_candidates(anchors, score, resolved['spacing_s'], resolved['score_floor'], cap)
                    assert set(pred) <= set(anchors) and np.all(pred > 0) and np.all(pred < item['duration_s'])
                    if spec['family'] == 'frozen_joint75' and folds[vid] == fold:
                        np.testing.assert_array_equal(pred, model.expected[spec['base_objective'], vid])
                        controls.append(dict(video_id=vid, objective=spec['base_objective'], fold=fold, timestamps_exact=True))
                    key = tuple(pred)
                    if key not in cache:
                        cache[key] = evaluate(pred, item);unique += 1
                    row = dict(config_id=ident, video_id=vid, source_group=item['source_group'], fold=folds[vid], **cache[key])
                    grouped[ident].append(row)
                    if folds[vid] == fold:
                        validation_rows.append(row)
                        stream.write(json.dumps(dict(config_id=ident, video_id=vid, times_s=pred.tolist()), separators=(',', ':'))+'\n')
                print(json.dumps(dict(event='reciprocal_profile_query', outer_fold=fold, video_id=vid, configs=len(configs), unique_cut_sets=len(cache))), flush=True)
            training = []
            for objective in ['boundary_f1', 'interval_iou']:
                ranking, rows = training_rankings(grouped, fold, objective);training += rows
                value, ident = max(ranking);held = [r for r in grouped[ident] if r['fold'] == fold]
                selected.append(dict(objective=objective, fold=fold, config_id=ident, configuration=configs[ident], development_selection_score=value, validation=aggregate(held)))
                cv.extend(dict(objective=objective, **r) for r in held)
                for variant in families:
                    value, ident = max((v, k) for v, k in ranking if condition(configs[k]) == variant)
                    held = [r for r in grouped[ident] if r['fold'] == fold];policy = variant+'/'+objective
                    family_selected.append(dict(policy=policy, variant=variant, objective=objective, fold=fold,
                        config_id=ident, configuration=configs[ident], development_selection_score=value, validation=aggregate(held)))
                    family_cv.extend(dict(policy=policy, variant=variant, objective=objective, **r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv', training)
    assert len(model.native) == 512
    with gzip.open(out/'reciprocal_score_curves.jsonl.gz','wt',encoding='utf-8',newline='\n') as curve_stream:
        for (fold,vid,window,mode),table_data in sorted(model.native.items()):
            for method,curve in sorted(table_data['methods'].items()):
                curve_stream.write(json.dumps(dict(outer_fold=fold,video_id=vid,profile_window_s=window,negative_mode=mode,method=method,
                    fps=4,time_origin_s=0,native_scores=curve['scores'].tolist(),candidate_scores=curve['candidate'].tolist(),
                    supported_native=curve['supported'].tolist(),supporting_templates=curve['supporting_templates'].tolist(),
                    positive_examples=table_data['positive_examples'],negative_examples=table_data['negative_examples'],
                    one_way_error=table_data['one_way_error']),separators=(',',':'))+'\n')
    assert len(cv) == 64 and len(family_cv) == 320 and len(controls) == 64 and len(validation_rows) == 87616
    table(out/'crossfit_per_video_scores.csv', cv);dump(out/'selected_by_fold.json', selected)
    summary = [dict(objective=o, **aggregate([r for r in cv if r['objective'] == o])) for o in ['boundary_f1', 'interval_iou']]
    dump(out/'crossfit_summary.json', summary);table(out/'per_video_scores.csv', validation_rows)
    all_rows = defaultdict(list)
    for row in validation_rows:
        all_rows[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv', [dict(config_id=k, **configs[k], **aggregate(v)) for k, v in all_rows.items()])
    dump(out/'producer_control_checks.json', dict(status='passed', selected_arrays=64, checks=controls, scope='Producer timestamp assertions;independent endpoint/matching checks separate.'))
    fixed = [dict(objective=configs[r['config_id']]['base_objective'], **r) for r in validation_rows if configs[r['config_id']]['family'] == 'frozen_joint75']
    table(out/'frozen_controls_per_video.csv', fixed)
    dump(out/'frozen_controls_summary.json', [dict(objective=o, **aggregate([r for r in fixed if r['objective'] == o])) for o in ['boundary_f1', 'interval_iou']])
    family = out/'family_conditions';family.mkdir();dump(family/'protocol.json', protocol)
    table(family/'crossfit_per_video_scores.csv', family_cv);dump(family/'selected_by_fold.json', family_selected)
    dump(family/'summary.json', [dict(policy=p, **aggregate([r for r in family_cv if r['policy'] == p])) for p in sorted({r['policy'] for r in family_cv})])
    wanted = {(r['config_id'], r['video_id']) for r in family_cv};found = {}
    with gzip.open(out/'predictions.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            r = json.loads(line);key = r['config_id'], r['video_id']
            if key in wanted:
                assert key not in found;found[key] = r['times_s']
    assert set(found) == wanted
    with gzip.open(family/'predictions.jsonl.gz', 'wt', encoding='utf-8', newline='\n') as stream:
        for r in family_cv:
            stream.write(json.dumps(dict(policy=r['policy'], config_id=r['config_id'], video_id=r['video_id'], times_s=found[r['config_id'], r['video_id']]), separators=(',', ':'))+'\n')
    dump(family/'receipt.json', dict(status='passed', source_run=run, source_prediction_sha256=sha(out/'predictions.jsonl.gz'),
        family_configurations={f: 48 if f == 'regrid_joint75' else 672 for f in families}, selected_rows=320,
        restriction_field='derived_condition', scope='Saved training-selected restrictions,not independent experiments.', model_calls=0, paid_calls=0))
    old = HERE/'runs'/cfg['frozen_policy_run']
    validation = dict(status='passed', videos=32, configurations=len(configs), conditions=len(validation_rows),
        outer_query_evaluations=128*len(configs), unique_cut_set_evaluations=unique, elapsed_seconds=time.perf_counter()-start,
        inherited_control_arrays=64, selected_rows=64, family_selected_rows=320, native_curve_tables=len(model.native), method_curve_tables=4*len(model.native), maximum_one_way_error=model.maximum_one_way_error,
        execution_source_unchanged=sha(Path(__file__)) == protocol['execution_source_sha256'],
        dependencies_unchanged=all(sha(HERE/n) == h for n, h in protocol['dependencies'].items()),
        configuration_unchanged=sha(cfgpath) == protocol['config_sha256'],
        preflight_unchanged=sha(preflight_path) == protocol['preflight_sha256'],
        labels_unchanged=all(sha(ROOT/i['label']) == i['label_sha256'] for i in items),
        originals_unchanged=all(sha(ROOT/i['video']) == i['video_sha256'] for i in items),
        feature_inputs_unchanged=model.feature_inputs_unchanged(),
        frozen_policy_unchanged=all(sha(old/n) == h for n, h in model.receipt['frozen_source_hashes'].items()),
        old_curves_unchanged=all(sha(HERE/'runs'/cfg['joint_endpoint_curve_source_run']/n) == h for n, h in model.receipt['old_curves']['source_hashes'].items()),
        model_calls=0, new_model_forwards=0, paid_calls=0)
    assert all(v for k, v in validation.items() if k.endswith('_unchanged'))
    dump(out/'validation.json', validation);dump(out/'failures.json', [])
    print(json.dumps(dict(event='complete', validation=validation, crossfit=summary)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__);parser.add_argument('--run-id', required=True)
    args = parser.parse_args();folder = HERE/'runs'/args.run_id;existed = folder.exists()
    try:
        main(args.run_id)
    except Exception as error:
        if not existed and folder.exists():
            dump(folder/'execution_failure.json', dict(status='failed_partial_run_preserved', exception_type=type(error).__name__, message=str(error), paid_calls=0))
        raise
