"""Actual saved-curve adapter plus192 frozen prototype timestamp replays."""
import gzip
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from event_profile_model import SavedJointProfiles, configurations
from event_candidate_rules import RULES, candidate_indices
from relative_context import select_positive_candidates


def main():
    target = HERE/'diagnostics/20261020_event_archive_loader_v1'; assert not target.exists()
    cfgfile = HERE/'config_event_profiles.json'; cfg = json.loads(cfgfile.read_text()); started = time.perf_counter()
    archive = QueryScoreArchive(cfg['score_archive_run']); models = SavedJointProfiles(archive, cfg)
    configs = configurations(cfg); assert len(configs) == 4036
    prototype = HERE/'diagnostics/20261020_event_candidate_integration_v1'; validation = json.loads((prototype/'validation.json').read_text())
    assert validation['inherited_all_control_arrays_exact'] == 32 and validation['saved_cut_sets'] == 192
    source = HERE/'runs'/cfg['joint_endpoint_curve_source_run']/'j'
    choices = {r['fold']: r for r in json.loads((source/'selected_by_fold.json').read_text()) if r['objective'] == 'boundary_f1'}
    items = {i['id']: i for i in archive.protocol['inputs']}; checked = 0
    with gzip.open(prototype/'predictions.jsonl.gz', 'rt', encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line); vid = row['video_id']; fold = archive.protocol['fold_by_video'][vid]; spec = choices[fold]['configuration']
            assert row['frozen_config_id'] == choices[fold]['config_id'] and row['rule'] in RULES
            anchors = archive.anchors[fold, vid]; score = models.score(fold, vid, spec)
            keep = candidate_indices(anchors, score, row['rule'], spec['score_floor'])
            cap = None if spec['cap_per_min'] is None else math.ceil(items[vid]['duration_s']/60*spec['cap_per_min'])
            pred = select_positive_candidates(anchors[keep], score[keep], spec['spacing_s'], spec['score_floor'], cap)
            np.testing.assert_array_equal(pred, row['times_s']); checked += 1
    assert checked == 192 and all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    target.mkdir()
    receipt = dict(status='actual_saved_curve_adapter_passed_not_detector_benchmark',
        execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in ['verify_event_archive_loader.py', 'event_profile_model.py', 'event_candidate_rules.py', 'config_event_profiles.json']},
        prototype_prediction_sha256=sha(prototype/'predictions.jsonl.gz'), model_receipt=models.receipt,
        old_native_candidate_curves_replayed=512, cached_curve_interpolation_rows=512,
        bank_records=len(models.bank_records), excluded_reference_pools=len(models.reference_records),
        configurations=4036, prototype_cut_sets_replayed_exact=192, elapsed_seconds=time.perf_counter()-started,
        new_model_forwards=0, paid_calls=0, completed_detector_benchmark=False,
        scope='Actual replay adapter validates all512 old curves/interpolations and replays192 prototype cut sets exactly. No new nearest distances,accuracy evaluation or parameter selection.')
    dump(target/'validation.json', receipt); print(json.dumps({k: v for k, v in receipt.items() if k != 'model_receipt'}), flush=True)


if __name__ == '__main__': main()
