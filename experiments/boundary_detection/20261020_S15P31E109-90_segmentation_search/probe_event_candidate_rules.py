"""Frozen W42 settings plus six pruning rules;integration only,no accuracy score."""
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from search import HERE, ROOT, sha, dump, table
from compare_runs import read_run
from query_score_archive import QueryScoreArchive
from relative_context import select_positive_candidates
from event_candidate_rules import RULES, candidate_indices


def main():
    out = HERE/'diagnostics/20261020_event_candidate_integration_v1'; assert not out.exists(); out.mkdir()
    source = HERE/'runs/20261020_wave42_joint_profiles32'; selected = source/'j'
    names = ['probe_event_candidate_rules.py', 'event_candidate_rules.py', 'relative_context.py',
             'proposal_context.py', 'query_score_archive.py', 'compare_runs.py', 'EVENT_CANDIDATE_KERNEL_PROTOCOL.md', 'EVENT_INTEGRATION_PROTOCOL.md']
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in names}, rules=RULES,
        inherited_inputs={n: sha(selected/n) for n in ['protocol.json', 'selected_by_fold.json', 'crossfit_per_video_scores.csv', 'predictions.jsonl.gz']},
        old_curve_sha256=sha(source/'directed_score_curves.jsonl.gz'), source_publication_sha256=sha(source/'publication_validation.json'),
        scope='Same W42 F1-selected settings per outer fold;pruning changes only. Save192 cut sets and constraints,exact32 old-control replay. No F1/IoU evaluation,GT-dependent rule selection or completed detector benchmark.')
    dump(out/'protocol.json', protocol)
    assert json.loads((source/'publication_validation.json').read_text())['status'] == 'passed'
    p, items, rows, expected = read_run(selected)
    archive = QueryScoreArchive(p['config']['score_archive_run'])
    assert archive.protocol['fold_by_video'] == p['fold_by_video'] and archive.protocol['inputs'] == p['inputs']
    choices = {r['fold']: r for r in json.loads((selected/'selected_by_fold.json').read_text()) if r['objective'] == 'boundary_f1'}
    assert set(choices) == set(range(4)) and len(items) == 32
    curves = {}
    with gzip.open(source/'directed_score_curves.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            r = json.loads(line)
            if r['representation'] != 'joint75': continue
            key = r['outer_fold'], r['video_id'], r['profile_window_s'], r['negative_mode']
            assert key not in curves; curves[key] = np.asarray(r['candidate_scores'])
    assert len(curves) == 512
    records = []; predictions = []; controls = 0
    for row in rows:
        if row['objective'] != 'boundary_f1': continue
        vid = row['video_id']; fold = p['fold_by_video'][vid]; choice = choices[fold]; spec = choice['configuration']
        assert row['config_id'] == choice['config_id'] and spec['representation'] == 'joint75'
        anchors = archive.anchors[fold, vid]; activity = curves[fold, vid, spec['profile_window_s'], spec['negative_mode']]
        weight, policy = spec['profile_weight'], spec['base_policy']
        score = activity if policy is None else (1-weight)*archive.base[fold, vid, policy]+weight*activity
        cap = None if spec['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*spec['cap_per_min'])
        for rule in RULES:
            keep = candidate_indices(anchors, score, rule, spec['score_floor'])
            assert len(keep) == len(set(keep)) and np.all(score[keep] > spec['score_floor'])
            pred = select_positive_candidates(anchors[keep], score[keep], spec['spacing_s'], spec['score_floor'], cap)
            assert set(pred) <= set(anchors[keep]) and np.all(pred > 0) and np.all(pred < items[vid]['duration_s'])
            assert all(b-a >= spec['spacing_s']-1e-9 for a, b in zip(pred, pred[1:]))
            if cap is not None: assert len(pred) <= cap
            if rule == 'all':
                np.testing.assert_array_equal(pred, expected[row['config_id'], vid]); controls += 1
            records.append(dict(video_id=vid, outer_fold=fold, source_group=items[vid]['source_group'], rule=rule,
                frozen_config_id=row['config_id'], original_candidates=len(anchors), eligible_candidates=len(keep), cuts=len(pred)))
            predictions.append(dict(video_id=vid, rule=rule, frozen_config_id=row['config_id'], times_s=pred.tolist()))
    assert controls == 32 and len(records) == len(predictions) == 192
    table(out/'per_video_counts.csv', records); table(out/'rule_counts.csv', [dict(rule=rule,
        eligible_candidates=sum(r['eligible_candidates'] for r in records if r['rule'] == rule),
        cuts=sum(r['cuts'] for r in records if r['rule'] == rule)) for rule in RULES])
    with gzip.open(out/'predictions.jsonl.gz', 'wt', encoding='utf-8', newline='\n') as stream:
        for r in predictions: stream.write(json.dumps(r, separators=(',', ':'))+'\n')
    assert all(sha(HERE/n) == h for n, h in protocol['source_hashes'].items())
    assert all(sha(selected/n) == h for n, h in protocol['inherited_inputs'].items())
    assert sha(source/'directed_score_curves.jsonl.gz') == protocol['old_curve_sha256']
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    receipt = dict(status='fixed_policy_pruning_integration_passed_no_accuracy_evaluation',
        protocol_sha256=sha(out/'protocol.json'), inherited_all_control_arrays_exact=32,
        saved_cut_sets=192, constraint_rows_checked=192, rules=RULES,
        output_hashes={n: sha(out/n) for n in ['per_video_counts.csv', 'rule_counts.csv', 'predictions.jsonl.gz']},
        configurations_retuned=False, query_gt_used_for_rule_or_count=False, accuracy_metrics_computed=False,
        completed_detector_benchmark=False, new_model_forwards=0, paid_calls=0,
        scope='Actual32-video candidate/DP integration at frozen old settings only. New cut sets are subsets of original anchors,not necessarily subsets of old selected timestamps. No new F1/IoU benchmark claim.')
    dump(out/'validation.json', receipt); print(json.dumps(receipt), flush=True)


if __name__ == '__main__':
    folder = HERE/'diagnostics/20261020_event_candidate_integration_v1'; existed = folder.exists()
    try: main()
    except Exception as error:
        if not existed and folder.exists(): dump(folder/'execution_failure.json', dict(status='failed_partial_integration_preserved', exception_type=type(error).__name__, message=str(error)))
        raise
