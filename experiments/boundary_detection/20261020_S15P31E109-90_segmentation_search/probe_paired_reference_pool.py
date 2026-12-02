"""One heldout query integration proof;no detector or GT-based performance score."""
import json
import math
import statistics
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE, ROOT, sha, dump
from query_score_archive import QueryScoreArchive
from regional_joint_profile_model import RegionalJointProfiles
from joint_profile_model import weighted_neighbors
from activity_fusion import profile_ratio
from paired_reference_pool import paired_reference_scores, METHODS


def independent_aggregate(pairs, refs, groups, frame):
    rows = []
    for (p, n), ref, group in zip(pairs, refs, groups):
        a, b = math.fsum(p[frame])/len(p[frame]), math.fsum(n[frame])/len(n[frame])
        rows.append(dict(total=a+b, video=ref, group=group, score=.5 if a+b <= 1e-12 else b/(a+b)))
    ordered = sorted(rows, key=lambda r: (r['total'], r['video']))
    values = {}; counts = {}
    for k in [1, 3, 7]:
        chosen = ordered[:k]; key = 'paired'+str(k)
        values[key] = math.fsum(r['score'] for r in chosen)/len(chosen)
        counts[key] = all(r['total'] <= 1e-12 for r in chosen)
    group_scores = []
    for group in sorted(set(groups)):
        selected = [r['score'] for r in rows if r['group'] == group]
        group_scores.append(math.fsum(selected)/len(selected))
    values['groupmean'] = math.fsum(group_scores)/len(group_scores)
    values['groupmedian'] = statistics.median(group_scores)
    for key in ['groupmean', 'groupmedian']: counts[key] = all(r['total'] <= 1e-12 for r in rows)
    return values, counts


def main():
    target = HERE/'diagnostics/20261020_paired_reference_integration_v1'
    assert not target.exists(); target.mkdir()
    names = ['paired_reference_pool.py', 'probe_paired_reference_pool.py', 'regional_joint_profile_model.py',
             'joint_profile_model.py', 'config_regional_joint_profiles.json', 'PAIRED_REFERENCE_KERNEL_PROTOCOL.md']
    protocol = dict(execution_code_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_hashes={n: sha(HERE/n) for n in names}, query_selection='First frozen input,in its heldout fold',
        sampling='Three native indices:window*4,midpoint,last-window*4;no query GT used',
        scope='One query,two windows,two backgrounds,five methods. No detector selection,ranking,F1,IoU,new model or paid call.')
    dump(target/'protocol.json', protocol); started = time.perf_counter()
    cfg = json.loads((HERE/'config_regional_joint_profiles.json').read_text())
    archive = QueryScoreArchive(cfg['score_archive_run']); models = RegionalJointProfiles(archive, cfg)
    items = {i['id']: i for i in archive.protocol['inputs']}; vid = archive.protocol['inputs'][0]['id']
    fold = archive.protocol['fold_by_video'][vid]; refs = models.references[fold, vid]
    assert all(archive.protocol['fold_by_video'][r] != fold and items[r]['source_group'] != items[vid]['source_group'] for r in refs)
    groups = [items[r]['source_group'] for r in refs]
    distance_error = aggregate_error = pooled_error = 0.; checked = 0; records = []
    with threadpool_limits(limits=2):
        for window in [2, 4]:
            indices = [window*4, (len(models.times[vid])-1)//2, len(models.times[vid])-1-window*4]
            for mode in ['uniform', 'proposals']:
                pairs = []; direct_pairs = []
                for ref in refs:
                    bank = models.banks[fold, ref, window, mode]; sides = []; direct_sides = []
                    for field in ['positive_indices', 'background_indices']:
                        chosen = bank[field]
                        actual = weighted_neighbors(models.data[vid, 'legacy4', window][indices], models.data[vid, 'assignment4', window][indices],
                            models.data[ref, 'legacy4', window][chosen], models.data[ref, 'assignment4', window][chosen], {'joint75': .75})['joint75']
                        query = models.data[vid, 'joint75', window][indices]; reference = models.data[ref, 'joint75', window][chosen]
                        direct = np.asarray([sorted(math.fsum(float((a-b)**2) for a, b in zip(q, r)) for r in reference)[:3] for q in query])
                        error = float(np.max(abs(actual-direct))); assert error <= 1e-10
                        distance_error = max(distance_error, error); sides.append(actual); direct_sides.append(direct)
                    pairs.append(tuple(sides)); direct_pairs.append(tuple(direct_sides))
                pooled, _ = profile_ratio(pairs)
                error = float(np.max(abs(pooled-models.curves[fold, vid, 'joint75', window, mode]['native'][indices])))
                assert error <= 5e-8; pooled_error = max(pooled_error, error)
                result = paired_reference_scores(pairs, refs, groups)
                expected = [independent_aggregate(direct_pairs, refs, groups, frame) for frame in range(3)]
                for name in METHODS:
                    error = max(abs(result[name]['native'][j]-expected[j][0][name]) for j in range(3))
                    assert error <= 1e-10 and result[name]['neutral_frames'] == sum(e[1][name] for e in expected)
                    aggregate_error = max(aggregate_error, error); checked += 3
                records.append(dict(window_s=window, negative_mode=mode, query_indices=indices,
                    old_pooled_scores=pooled.tolist(), paired_scores={k: v['native'].tolist() for k, v in result.items()}))
    assert checked == 60 and all(sha(HERE/n) == h for n, h in protocol['source_hashes'].items())
    assert all(sha(ROOT/i['label']) == i['label_sha256'] for i in items.values())
    receipt = dict(status='sampled_real_input_integration_passed_not_detector_benchmark', protocol_sha256=sha(target/'protocol.json'),
        fixed_query_video=vid, outer_fold=fold, allowed_reference_videos=refs, source_groups=groups,
        scalar_aggregate_values_checked=checked, maximum_nearest_distance_error=distance_error,
        maximum_aggregation_error=aggregate_error, maximum_historical_pooled_ratio_error=pooled_error,
        conditions=records, elapsed_seconds=time.perf_counter()-started, model_receipt=models.receipt,
        completed_detector_benchmark=False, new_model_forwards=0, paid_calls=0,
        scope='One query x3 points x2 windows x2 backgrounds x5 methods. All permitted reference exemplars at sampled points independently checked by scalar squared distances and aggregation. Not all32 queries or detector accuracy.')
    dump(target/'validation.json', receipt)
    print(json.dumps({k: v for k, v in receipt.items() if k not in ['model_receipt', 'conditions']}), flush=True)


if __name__ == '__main__': main()
