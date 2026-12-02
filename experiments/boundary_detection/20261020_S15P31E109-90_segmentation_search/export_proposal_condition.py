"""Export a completed saved negative-pool restriction into a short inspection path."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import subprocess
from search import HERE, ROOT, sha, dump, table, aggregate


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def main(run_name, mode, short_name, analysis_name='negative_pool_conditions'):
    assert analysis_name in ['negative_pool_conditions','descriptor_conditions','encoder_conditions']
    assert short_name and len(short_name) <= 8 and short_name.isalnum()
    source = HERE/'runs'/run_name
    analysis = source/analysis_name
    source_protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    cfg=source_protocol['config'];modes=cfg.get('descriptor_modes',['transition'])
    variants={'negative_pool_conditions':cfg['negative_modes'],'descriptor_conditions':modes,'encoder_conditions':cfg['encoders']}[analysis_name]
    assert mode in variants
    assert json.loads((source/'validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    expected_rows=64*len(cfg['negative_modes'])+(64*len(modes) if len(modes)>1 else 0)
    if cfg.get('encoder_restrictions'):expected_rows+=64*len(cfg['encoders'])
    assert json.loads((source/'proposal_membership_validation.json').read_text(encoding='utf-8'))['conditional_boundary_rows_checked'] == expected_rows
    assert json.loads((analysis/'independent_interval_validation.json').read_text(encoding='utf-8'))['status'] == 'passed'
    configs = json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    expected_configs=len(configs)//len(variants)
    field={'negative_pool_conditions':'negative_mode','descriptor_conditions':'descriptor_mode','encoder_conditions':'encoder'}[analysis_name]
    configs = {key: value for key, value in configs.items() if value.get(field,'transition') == mode}
    assert len(configs) == expected_configs
    cv = [{key: value for key, value in row.items() if key not in ['variant', 'policy']}
          for row in read(analysis/'crossfit_per_video_scores.csv') if row['variant'] == mode]
    textual = {'objective', 'config_id', 'video_id', 'source_group'}
    cv = [{key: value if key in textual else float(value) for key, value in row.items()} for row in cv]
    assert len(cv) == 64 and len({(row['objective'], row['video_id']) for row in cv}) == 64
    selected = [{key: value for key, value in row.items() if key not in ['variant', 'policy']}
                for row in json.loads((analysis/'selected_by_fold.json').read_text(encoding='utf-8')) if row['variant'] == mode]
    assert len(selected) == 8 and all(row['config_id'] in configs for row in selected)
    out = source/short_name
    out.mkdir(exist_ok=False)
    protocol = json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    protocol['derived_saved_condition'] = dict(source_run=run_name, analysis_name=analysis.name, variant=mode,
        no_new_inference=True, source_protocol_sha256=sha(source/'protocol.json'),
        derivation_source_sha256=sha(Path(__file__)),
        derivation_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        scope='Saved restriction for inspection; not a new independent experiment.')
    dump(out/'protocol.json', protocol)
    dump(out/'configurations.json', dict(configs=configs))
    count = 0
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as incoming, gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as outgoing:
        for line in incoming:
            if json.loads(line)['config_id'] in configs:
                outgoing.write(line)
                count += 1
    assert count == expected_configs*32
    table(out/'crossfit_per_video_scores.csv', cv)
    dump(out/'selected_by_fold.json', selected)
    dump(out/'crossfit_summary.json', [dict(objective=objective, **aggregate([row for row in cv if row['objective']==objective])) for objective in ['boundary_f1','interval_iou']])
    for name in ['per_video_scores.csv','all_cohort_development_scores.csv']:
        table(out/name, [row for row in read(source/name) if row['config_id'] in configs])
    dump(out/'validation.json', dict(status='passed',videos=32,configurations=expected_configs,conditions=count,
        scope='Verified saved restriction export, not independent model inference.',
        source_prediction_sha256=sha(source/'predictions.jsonl.gz'),exported_prediction_sha256=sha(out/'predictions.jsonl.gz'),
        source_ablation_receipt_sha256=sha(analysis/'receipt.json'),model_calls=0,paid_calls=0))
    dump(out/'failures.json', [])
    pointer = analysis/'inspection_exports.json'
    exports = json.loads(pointer.read_text(encoding='utf-8')) if pointer.exists() else {}
    exports[mode] = dict(directory='../'+short_name,status='saved_export_created_review_pending',validation_sha256=sha(out/'validation.json'))
    dump(pointer, exports)
    print(json.dumps(dict(status='exported_saved_condition',folder=str(out),conditions=count)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run_name')
    parser.add_argument('--mode', choices=['uniform','proposals','transition','unit_difference','centered_transition','clip','dino_mean','dino_spatial_rp256','dino_tile_uniform','dino_tile_variance','dino_tile_motion'], required=True)
    parser.add_argument('--analysis',choices=['negative_pool_conditions','descriptor_conditions','encoder_conditions'],default='negative_pool_conditions')
    parser.add_argument('--short-name', required=True)
    args = parser.parse_args()
    main(args.run_name, args.mode, args.short_name, args.analysis)
