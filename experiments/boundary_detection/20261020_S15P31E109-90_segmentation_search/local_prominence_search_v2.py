"""Compare equal-budget raw,legacy rank and time-weighted local prominence on original folds."""
import argparse
from collections import defaultdict,Counter
from datetime import datetime, timezone
import csv
import hashlib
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
from local_prominence_model import LocalProminenceBoundaries
from multiscale_fusion_sources import source_names
from local_prominence_grid import configurations, condition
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


def resolve_archive_run(cfg, source_protocol):
    name=cfg['score_archive_run']
    assert name==source_protocol['score_archive']['source_run'], 'Archive identity must match published source receipt'
    return name


def main(run):
    assert Path(run).name == run and run not in ['.', '..']
    out = HERE/'runs'/run;out.mkdir(exist_ok=False);start = time.perf_counter()
    cfgpath=HERE/'config_local_prominence_search.json';cfg=json.loads(cfgpath.read_text(encoding='utf-8'))
    assert not any(cfg[k] for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    source=HERE/'runs'/cfg['source_run'];source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    archive=QueryScoreArchive(resolve_archive_run(cfg,source_protocol));model=LocalProminenceBoundaries(archive,cfg)
    source_publication=json.loads((source/'publication_validation.json').read_text(encoding='utf-8'));assert source_publication['status']=='passed'
    preflight_path=HERE/'pipeline_receipts/20261021_local_prominence_preparation_v1.json';preflight=json.loads(preflight_path.read_text(encoding='utf-8'))
    assert preflight['status']=='local_prominence_grid_and_adapter_complete_no_detector_benchmark' and len(preflight['completed_steps'])==2
    for step in preflight['completed_steps']:
        assert step['exit_code']==0
        for field in ['stdout','stderr']:assert sha(HERE/step[field])==step[field+'_sha256']
    assert all(sha(HERE/n)==h for n,h in preflight['source_hashes'].items())
    adapter_path=HERE/'diagnostics/20261021_local_prominence_adapter_v1/receipt.json';adapter=json.loads(adapter_path.read_text(encoding='utf-8'))
    assert adapter['status']=='passed_adapter_preparation_only' and adapter['selected_control_arrays_exact']==64
    assert adapter['full_candidate_transforms_checked']==1440 and adapter['fixed_mixture_arrays_checked']==adapter['independent_decoder_optima_checked']==4320
    assert adapter['inputs']==model.receipt and adapter['config_sha256']==sha(cfgpath)
    assert all(sha(HERE/n)==h for n,h in adapter['source_hashes'].items())
    grid_path=HERE/'pipeline_receipts/20261021_local_prominence_grid_v1.json';grid=json.loads(grid_path.read_text(encoding='utf-8'))
    assert grid['status']=='passed_grid_preparation_only' and grid['configurations']==9740 and adapter['grid_receipt_sha256']==sha(grid_path)
    assert all(sha(HERE/n)==h for n,h in grid['source_hashes'].items())
    dependencies=source_names('local_prominence_search_v2.py','local_prominence_model.py','local_prominence_grid.py','probe_local_prominence_adapter.py','probe_local_prominence_grid.py','run_local_prominence_preparation.py','config_local_prominence_search.json','LOCAL_PROMINENCE_SEARCH_PROTOCOL.md','LOCAL_SCORE_PROMINENCE_PROTOCOL.md','LOCAL_SCORE_PROMINENCE_REAL_PROTOCOL.md','LOCAL_PROMINENCE_RECOVERY_V2.md','probe_local_prominence_producer_schema_v2.py')
    for name in dependencies:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit sources before actual detector execution'
    protocol = dict(run_id=run, created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        execution_source_sha256=sha(Path(__file__)), dependencies={n: sha(HERE/n) for n in dependencies},
        config=cfg, config_file=cfgpath.name, config_sha256=sha(cfgpath),
        inputs=archive.protocol['inputs'], fold_by_video=archive.protocol['fold_by_video'],
        score_archive=archive.receipt, content_features=model.receipt, preflight_sha256=sha(preflight_path), adapter_sha256=sha(adapter_path), grid_preparation_sha256=sha(grid_path),
        scope='Same development-exposed32videos and original human density. Matched1944-setting raw/rank5/prominence2/5/10 groups on published W60cues.64selected W60controls exact,not the full old grid. No queryGT/count routing,new encoder/head/API. Training-case reuse and development exposure retained.',
        environment=dict(python=sys.version,package_versions={n:metadata.version(n) for n in ['numpy','scipy','networkx','threadpoolctl','ruptures']},numerical_threads=2),
        model_calls=0, new_model_forwards=0, paid_calls=0)
    dump(out/'protocol.json', protocol)
    configs = configurations(cfg);dump(out/'configurations.json', dict(configs=configs))
    items = protocol['inputs'];folds = protocol['fold_by_video']
    assert len(items) == 32 and sum(len(i['boundaries']) for i in items) == 419
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    families = sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_wave60'})
    assert len(families) == 6
    selected = [];cv = [];family_selected = [];family_cv = [];validation_rows = [];controls = [];unique = 0
    with (source/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as original_stream:
        original_metrics={(row['objective'],row['video_id']):row for row in csv.DictReader(original_stream)}
    assert len(original_metrics)==64
    with threadpool_limits(limits=2), gzip.open(out/'predictions.jsonl.gz', 'wt', encoding='utf-8', newline='\n') as stream:
        for fold in range(4):
            model.prepare_fold(fold,items)
            grouped = defaultdict(list)
            for item in items:
                vid = item['id'];anchors = archive.anchors[fold, vid];cache = {}
                for ident, spec in configs.items():
                    score = model.score(fold, vid, spec);resolved = model.resolved(fold, spec)
                    cap = None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                    pred = select_positive_candidates(anchors, score, resolved['spacing_s'], resolved['score_floor'], cap)
                    assert set(pred) <= set(anchors) and np.all(pred > 0) and np.all(pred < item['duration_s'])
                    if spec['family'] == 'frozen_wave60' and folds[vid] == fold:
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
                print(json.dumps(dict(event='local_prominence_query', outer_fold=fold, video_id=vid, configs=len(configs), unique_cut_sets=len(cache))), flush=True)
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
    assert len(model.transformed)==36864
    records={}
    for (fold,vid,raw,form,operator,pm,nm,method),values in sorted(model.transformed.items()):
        key=fold,vid,raw,form,operator,method
        if key not in records:
            records[key]=dict(outer_fold=fold,video_id=vid,raw_view=raw,form=form,operator=operator,method=method,
                anchors_sha256=hashlib.sha256(np.asarray(archive.anchors[fold,vid],dtype='<f8').tobytes()).hexdigest(),scores={})
        records[key]['scores'][pm+'/'+nm]=values.tolist()
    assert len(records)==9216 and all(len(r['scores'])==4 for r in records.values())
    with gzip.open(out/'local_prominence_curves.jsonl.gz','wt',encoding='utf-8',newline='\n') as curve_stream:
        for key,record in sorted(records.items()):curve_stream.write(json.dumps(record,separators=(',',':'))+'\n')
    metric_rows=0;maximum_control_metric_error=0.
    for row in validation_rows:
        spec=configs[row['config_id']]
        if spec['family']!='frozen_wave60':continue
        old=original_metrics[spec['base_objective'],row['video_id']]
        for field,value in old.items():
            if field in ['objective','config_id','video_id','source_group']:continue
            error=abs(float(row[field])-float(value));assert error<=1e-12
            maximum_control_metric_error=max(maximum_control_metric_error,error)
        metric_rows+=1
    assert metric_rows==64
    assert len(cv)==64 and len(family_cv)==384 and len(controls)==64 and len(validation_rows)==311680
    table(out/'crossfit_per_video_scores.csv', cv);dump(out/'selected_by_fold.json', selected)
    summary = [dict(objective=o, **aggregate([r for r in cv if r['objective'] == o])) for o in ['boundary_f1', 'interval_iou']]
    dump(out/'crossfit_summary.json', summary);table(out/'per_video_scores.csv', validation_rows)
    all_rows = defaultdict(list)
    for row in validation_rows:
        all_rows[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv', [dict(config_id=k, **configs[k], **aggregate(v)) for k, v in all_rows.items()])
    dump(out/'producer_control_checks.json', dict(status='passed', selected_arrays=64, control_metric_rows_checked=metric_rows, maximum_metric_error=maximum_control_metric_error, checks=controls, scope='64original selected W60timestamp arrays exact and metric rows within1e-12;not a full old-grid replay. Independent checks remain separate.'))
    fixed = [dict(objective=configs[r['config_id']]['base_objective'], **r) for r in validation_rows if configs[r['config_id']]['family'] == 'frozen_wave60']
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
        family_configurations={f:Counter(condition(s) for s in configs.values())[f] for f in families}, selected_rows=384,
        restriction_field='derived_condition', scope='Saved training-selected restrictions,not independent experiments.', model_calls=0, paid_calls=0))
    validation = dict(status='passed', videos=32, configurations=len(configs), conditions=len(validation_rows),
        outer_query_evaluations=128*len(configs), unique_cut_set_evaluations=unique, elapsed_seconds=time.perf_counter()-start,
        inherited_control_arrays=64, selected_rows=64, family_selected_rows=384, case_score_arrays=len(model.transformed),
        execution_source_unchanged=sha(Path(__file__)) == protocol['execution_source_sha256'],
        dependencies_unchanged=all(sha(HERE/n) == h for n, h in protocol['dependencies'].items()),
        configuration_unchanged=sha(cfgpath) == protocol['config_sha256'],
        preflight_unchanged=sha(preflight_path) == protocol['preflight_sha256'],
        grid_preparation_unchanged=sha(grid_path)==protocol['grid_preparation_sha256'],
        preparation_inputs_unchanged=all(sha(HERE/'diagnostics'/cfg[k]/'receipt.json')==h for k,h in model.receipt['preparation_receipt_hashes'].items()),
        labels_unchanged=all(sha(ROOT/i['label']) == i['label_sha256'] for i in items),
        originals_unchanged=all(sha(ROOT/i['video']) == i['video_sha256'] for i in items),
        source_score_inputs_unchanged=sha(source/'publication_validation.json')==model.receipt['source_publication_sha256'] and all(sha(source/n)==h for n,h in model.receipt['source_hashes'].items()) and sha(preflight_path)==protocol['preflight_sha256'],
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
