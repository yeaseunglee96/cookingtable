"""Compare multiscale score reductions with every unfused W59 setting on original folds."""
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
from multiscale_fusion_model import MultiscaleFusionBoundaries
from multiscale_fusion_sources import source_names
from multiscale_fusion_grid import configurations, condition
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
    cfgpath=HERE/'config_multiscale_fusion_search.json';cfg=json.loads(cfgpath.read_text(encoding='utf-8'))
    assert not any(cfg[k] for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    source=HERE/'runs'/cfg['source_run'];source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    archive=QueryScoreArchive(source_protocol['config']['score_archive_run']);model=MultiscaleFusionBoundaries(archive,cfg)
    source_publication=json.loads((source/'publication_validation.json').read_text(encoding='utf-8'));assert source_publication['status']=='passed'
    preflight_path=HERE/'diagnostics'/cfg['fusion_preparation']/'receipt.json';preflight=json.loads(preflight_path.read_text(encoding='utf-8'))
    assert preflight['status']=='passed_real_fusion_preparation_only' and preflight['fused_arrays']==9216
    adapter_path=HERE/'diagnostics/20261021_multiscale_fusion_adapter_v1/receipt.json';adapter=json.loads(adapter_path.read_text(encoding='utf-8'))
    assert adapter['status']=='passed_adapter_preparation_only' and adapter['old_control_arrays_exact']==adapter['w59_selected_arrays_exact']==64
    assert adapter['full_candidate_fusions_checked']==288 and adapter['fixed_mixture_arrays_checked']==adapter['independent_decoder_optima_checked']==2016
    assert adapter['inputs']==model.receipt and adapter['config_sha256']==sha(cfgpath)
    assert all(sha(HERE/n)==h for n,h in adapter['source_hashes'].items())
    dependencies=source_names('multiscale_fusion_search.py','multiscale_fusion_model.py','multiscale_fusion_grid.py','config_multiscale_fusion_search.json','config_gated_appearance_search.json','MULTISCALE_FUSION_SEARCH_PROTOCOL.md','MULTISCALE_FUSION_ADAPTER_PROTOCOL.md','MULTISCALE_SCORE_FUSION_PROTOCOL.md')
    for name in dependencies:
        relative=(HERE/name).resolve().relative_to(ROOT).as_posix();assert subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT).strip()==subprocess.check_output(['git','hash-object',relative],cwd=ROOT).strip(),'Commit sources before actual detector execution'
    protocol = dict(run_id=run, created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        execution_source_sha256=sha(Path(__file__)), dependencies={n: sha(HERE/n) for n in dependencies},
        config=cfg, config_file=cfgpath.name, config_sha256=sha(cfgpath),
        inputs=archive.protocol['inputs'], fold_by_video=archive.protocol['fold_by_video'],
        score_archive=archive.receipt, content_features=model.receipt, preflight_sha256=sha(preflight_path), adapter_sha256=sha(adapter_path),
        scope='Same development-exposed cohort and original human density. Fixed multiscale reductions of published W59scores,including every6068unfused configuration exactly. Original source-group/outer-fold exclusions retained. Training-case reuse and development exposure limit generalization;no queryGT/count routing,new encoder/head or paid calls.',
        environment=dict(python=sys.version,package_versions={n:metadata.version(n) for n in ['numpy','scipy','networkx','threadpoolctl','ruptures']},numerical_threads=2),
        model_calls=0, new_model_forwards=0, paid_calls=0)
    dump(out/'protocol.json', protocol)
    configs = configurations(cfg);dump(out/'configurations.json', dict(configs=configs))
    items = protocol['inputs'];folds = protocol['fold_by_video']
    assert len(items) == 32 and sum(len(i['boundaries']) for i in items) == 419
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items)
    families = sorted({condition(s) for s in configs.values() if s['family'] != 'frozen_joint75'})
    assert len(families) == 105
    selected = [];cv = [];family_selected = [];family_cv = [];validation_rows = [];controls = [];unique = 0
    source_configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs'];assert len(source_configs)==6068 and all(configs[k]==v for k,v in source_configs.items())
    inherited_hashes={};old_rank_rows_checked=old_selected_choices_exact=0
    source_selected={(r['fold'],r['objective']):r for r in json.loads((source/'selected_by_fold.json').read_text(encoding='utf-8'))}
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
                        if ident in source_configs:inherited_hashes[ident,vid]=hashlib.sha256(np.asarray(pred,dtype='<f8').tobytes()).hexdigest()
                        stream.write(json.dumps(dict(config_id=ident, video_id=vid, times_s=pred.tolist()), separators=(',', ':'))+'\n')
                print(json.dumps(dict(event='multiscale_fusion_query', outer_fold=fold, video_id=vid, configs=len(configs), unique_cut_sets=len(cache))), flush=True)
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
            old_rank_path=source/f'outer_fold_{fold}_selection_scores.csv';assert sha(old_rank_path)==source_publication['artifact_hashes'][old_rank_path.relative_to(source).as_posix()]
            with old_rank_path.open(encoding='utf-8-sig',newline='') as old_stream:old_rows=list(csv.DictReader(old_stream))
            lookup={(r['objective'],r['config_id']):r for r in training if r['config_id'] in source_configs};assert len(lookup)==len(old_rows)==12136
            for old_row in old_rows:
                current=lookup[old_row['objective'],old_row['config_id']];assert set(current)==set(old_row)
                assert all(abs(float(current[k])-float(v))<=1e-12 for k,v in old_row.items() if k not in ['objective','config_id']);old_rank_rows_checked+=1
            for objective in ['boundary_f1','interval_iou']:
                metric='f1' if objective=='boundary_f1' else 'gt_matched_miou_macro_video'
                _,old_ident=max((r[metric],r['config_id']) for r in lookup.values() if r['objective']==objective)
                assert old_ident==source_selected[fold,objective]['config_id'];old_selected_choices_exact+=1

    assert len(model.fused)==9216 and len(model.records)==2304
    with gzip.open(out/'multiscale_fusion_curves.jsonl.gz','wt',encoding='utf-8',newline='\n') as curve_stream:
        for (fold,vid,raw,form,operator),record in sorted(model.records.items()):
            row=dict(record);row['scores']={pm+'/'+nm:model.fused[fold,vid,raw,form,operator,pm,nm].tolist() for pm in cfg['positive_modes'] for nm in cfg['negative_modes']}
            curve_stream.write(json.dumps(row,separators=(',',':'))+'\n')
    source_predictions=source/'predictions.jsonl.gz';assert sha(source_predictions)==source_publication['artifact_hashes']['predictions.jsonl.gz']
    replayed=set()
    with gzip.open(source_predictions,'rt',encoding='utf-8') as old_stream:
        for line in old_stream:
            row=json.loads(line);key=row['config_id'],row['video_id'];assert key not in replayed
            assert inherited_hashes[key]==hashlib.sha256(np.asarray(row['times_s'],dtype='<f8').tobytes()).hexdigest();replayed.add(key)
    assert len(replayed)==len(inherited_hashes)==194176 and old_rank_rows_checked==48544 and old_selected_choices_exact==8
    dump(out/'producer_w59_replay_checks.json',dict(status='passed',source_run=cfg['source_run'],source_prediction_sha256=sha(source_predictions),source_publication_sha256=sha(source/'publication_validation.json'),inherited_prediction_arrays_exact=194176,inherited_training_metric_rows_checked=48544,training_metric_absolute_tolerance=1e-12,inherited_selected_choices_exact=8,scope='Producer replay assertions on complete unfused grid;independent postrun matching/selection checks remain separate.',paid_calls=0))
    assert len(cv)==64 and len(family_cv)==6720 and len(controls)==64 and len(validation_rows)==339328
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
        family_configurations={f:Counter(condition(s) for s in configs.values())[f] for f in families}, selected_rows=6720,
        restriction_field='derived_condition', scope='Saved training-selected restrictions,not independent experiments.', model_calls=0, paid_calls=0))
    validation = dict(status='passed', videos=32, configurations=len(configs), conditions=len(validation_rows),
        outer_query_evaluations=128*len(configs), unique_cut_set_evaluations=unique, elapsed_seconds=time.perf_counter()-start,
        inherited_control_arrays=64, selected_rows=64, family_selected_rows=6720, case_score_arrays=len(model.fused),
        execution_source_unchanged=sha(Path(__file__)) == protocol['execution_source_sha256'],
        dependencies_unchanged=all(sha(HERE/n) == h for n, h in protocol['dependencies'].items()),
        configuration_unchanged=sha(cfgpath) == protocol['config_sha256'],
        preflight_unchanged=sha(preflight_path) == protocol['preflight_sha256'],
        labels_unchanged=all(sha(ROOT/i['label']) == i['label_sha256'] for i in items),
        originals_unchanged=all(sha(ROOT/i['video']) == i['video_sha256'] for i in items),
        source_score_inputs_unchanged=sha(source/'publication_validation.json')==model.receipt['source_publication_sha256'] and all(sha(source/n)==h for n,h in model.receipt['source_hashes'].items()) and sha(preflight_path)==model.receipt['fusion_preparation_sha256'],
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
