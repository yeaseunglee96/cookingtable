"""Freeze reviewed common32 inputs and audit existing OOF artifacts; no model/scoring."""
import csv
import hashlib
import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PIN = '8f56c35ac5c3144a8aba0f30c47fa789c78356b0'
U = 'experiments/boundary_detection/20261020_s1bench_unified'
S = ROOT / 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def gitbytes(path):
    return subprocess.check_output(['git', '-C', str(ROOT), 'show', f'{PIN}:{path}'])


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    assert not (HERE / 'protocol.json').exists(), 'Never overwrite a frozen contract'
    rows = list(csv.DictReader(io.StringIO(gitbytes('Dataset/manifest.csv').decode('utf-8-sig'))))
    cohort_path = S / 'runs/20261020_cohort_audit_v2/cohort.json'
    cohort = load(cohort_path)
    old = {v['id']: v for v in cohort['videos']}
    videos, evidence, score_sources, split_audits = [], [], [], []
    for row in rows:
        oid = row['oid'].removeprefix('sha256:')
        vid = oid[:12]
        cbytes, jbytes = gitbytes(row['annotation_path']), gitbytes(row['review_path'])
        assert digest(cbytes) == row['annotation_sha256']
        assert digest(jbytes) == row['review_sha256']
        # Existing local references must match pinned remote evidence as well.
        assert (ROOT / row['annotation_path']).read_bytes() == cbytes
        assert (ROOT / row['review_path']).read_bytes() == jbytes
        j = json.loads(jbytes)
        matched = [v for v in j['videos'] if v['sha256'].removeprefix('sha256:') == oid]
        assert len(matched) == 1
        segments = matched[0]['annotation']['segments']
        assert all(s.get('reviewed') is True for s in segments)
        csvrows = list(csv.DictReader(io.StringIO(cbytes.decode('utf-8-sig'))))
        assert len(csvrows) == len(segments)
        for a, b in zip(csvrows, segments):
            assert a['label'] == b['label']
            assert abs(float(a['start_s']) - b['start_s']) <= .000501
            assert abs(float(a['end_s']) - b['end_s']) <= .000501
        refs = [r for r in old[vid]['references'] if r['in_dataset']]
        assert len(refs) == 1
        ref = refs[0]
        assert ref['csv_path'] == row['annotation_path'] and ref['review_path'] == row['review_path']
        assert ref['csv_sha256'] == digest(cbytes) and ref['review_sha256'] == digest(jbytes)
        assert old[vid]['oid'] == oid
        bounds = sorted({round(float(r['start_s']), 3) for r in sorted(csvrows, key=lambda r: (float(r['start_s']), float(r['end_s']), r['label']))[1:]})
        baseline_path = f'{U}/runs/20261019_unified/candidates/{row["video_id"]}.json'
        candbytes = gitbytes(baseline_path)
        candidate = json.loads(candbytes)
        assert candidate['video_id'] == row['video_id']
        for method in ['egemma_kts_1fps', 'clip_rbf_pelt_budget', 'e109_lab_tw5', 'frame_difference_4fps', 'uniform']:
            assert all(str(b) in candidate['methods'][method] for b in [2, 4, 8])
        videos.append(dict(id=vid, video_id=row['video_id'], oid=oid, duration_s=float(row['duration_s']),
                           source_group=row['source_group'], cohort_source_group=old[vid]['source_group'],
                           review_path=row['review_path'], csv_path=row['annotation_path'],
                           csv_sha256=digest(cbytes), review_sha256=digest(jbytes), author=row['annotator'],
                           segments_count=len(segments), boundaries=bounds,
                           baseline_candidate_path=baseline_path, baseline_candidate_sha256=digest(candbytes)))
    assert len(videos) == 32 and sum(v['segments_count'] for v in videos) == 451
    assert sum(len(v['boundaries']) for v in videos) == 419
    specs = [('mobile', '20261020_full41_mobile_v2', m) for m in ['fusion_tcn', 'diff_tcn', 'vector_tcn', 'fusion_mlp']]
    specs += [('dino', '20261020_full41_dino_v2', 'fusion_tcn')]
    for family, run, method in specs:
        directory = S / 'runs' / run
        proto = load(directory / 'protocol.json')
        assert proto['status'] == 'completed'
        assert digest(cohort_path.read_bytes()) == proto['cohort_sha256']
        assert digest((S / 'train_v2.py').read_bytes()) == proto['code_sha256']
        score_path = directory / f'{method}_oof_scores.npz'
        with np.load(score_path, allow_pickle=False) as z:
            scores = {key: z[key].copy() for key in z.files}
        assert set(scores) == set(old) == set(proto['actual_video_ids'])
        ensemble = {k: [] for k in scores}
        receipts = []
        for path in sorted((directory / method).glob('fold*_seed*/receipt.json')):
            rec = load(path)
            train, val, test = [set(rec[k]) for k in ['train_ids', 'validation_ids', 'test_ids']]
            assert train | val | test == set(old)
            assert not (train & val or train & test or val & test)
            groups = [{old[k]['source_group'] for k in subset} for subset in [train, val, test]]
            assert not (groups[0] & groups[1] or groups[0] & groups[2] or groups[1] & groups[2])
            # In addition to the cohort group, enforce the pinned Dataset source_group.
            role = {k: i for i, subset in enumerate([train, val, test]) for k in subset}
            canonical = {}
            for v in videos:
                canonical.setdefault(v['source_group'], set()).add(role[v['id']])
            assert all(len(values) == 1 for values in canonical.values())
            with np.load(path.with_name('test_scores.npz'), allow_pickle=False) as z:
                assert set(z.files) == test
                for k in z.files:
                    ensemble[k].append(z[k].copy())
            receipts.append(dict(path=path.relative_to(ROOT).as_posix(), sha256=digest(path.read_bytes()),
                                 test_scores_sha256=digest(path.with_name('test_scores.npz').read_bytes())))
        assert len(receipts) == 8
        for k, values in ensemble.items():
            assert len(values) == 2 and np.array_equal(np.mean(values, axis=0), scores[k])
            assert np.isfinite(scores[k]).all()
        split_audits.append(dict(family=family, method=method, receipts=receipts, videos=41,
                                 group_disjoint=True, dataset_source_group_disjoint=True, exact_oof_reassembly=True))
        score_sources.append(dict(name=f'{family}_{method}', family=family, method=method,
                                  path=score_path.relative_to(ROOT).as_posix(), sha256=digest(score_path.read_bytes()),
                                  protocol_path=(directory / 'protocol.json').relative_to(ROOT).as_posix(),
                                  protocol_sha256=digest((directory / 'protocol.json').read_bytes())))
    output = dict(jira='S15P31E109-105', pinned_baseline_commit=PIN, videos=videos)
    dump(HERE / 'cohort.json', output)
    dump(HERE / 'input_audit.json', dict(status='passed', reviewed_true_segments=451, unchecked=0, ambiguous=0,
         videos=32, boundaries=419, common32_matches_existing91=True, cohort91_sha256=digest(cohort_path.read_bytes()),
         oof_split_audits=split_audits, source_video_bytes_decoded=False))
    protocol = dict(schema_version=1, jira='S15P31E109-105', frozen_utc=datetime.now(timezone.utc).isoformat(),
        status='frozen_before_cross_benchmark_measurement', pinned_baseline_commit=PIN,
        local_git_head=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
        artifact_state='local uncommitted; identified by SHA256, no Git writes',
        cohort_path='contract/cohort.json', cohort_sha256=digest((HERE/'cohort.json').read_bytes()),
        input_audit_path='contract/input_audit.json', input_audit_sha256=digest((HERE/'input_audit.json').read_bytes()),
        baseline_base=U, baseline_methods=['egemma_kts_1fps','clip_rbf_pelt_budget','e109_lab_tw5','frame_difference_4fps','uniform'],
        score_sources=score_sources, rates_per_minute=[2,4,8], tolerances_s=[.5,1,3,5],
        candidate_budget='Python round(rate * pinned manifest duration_s / 60); integer; report requested and actual k',
        truth='Sorted CSV tuples; every interval start except first; round 3 decimals, unique; same-label splits retained; 32 videos/419 starts',
        selectors={
            'native_observation_times': 'PRIMARY: exact train_v2.order_frames(score), filter 0<times[index]<duration, preserve order, first k indices; emit sorted unique times; no NMS or label use',
            'center_adapter': 'DIAGNOSTIC: interior index1..n-2; local peaks >=left and >right sorted(-score,index), then all interiors same sort; stable dedup indices; filter0<t<duration; firstk; sorted unique times; no NMS/labels'},
        time_grid='Use hash-verified original feature receipts times, assert shape=score length and 0.5s positive grid; no assumed npz times field',
        matching='One-to-one maximize match count then minimize sum absolute error; inclusive tolerance; all candidates count in precision denominator',
        metrics=['pooled_precision','pooled_recall','pooled_f1','macro_video_f1','pooled_matched_mae_s','per_video_actual_candidates'],
        aggregation='micro sum TP/FP/FN across32; macro unweighted32 video F1; MAE total matched absolute error / TP; null if TP0',
        baseline_validation='Recompute all 5 methods x3 budgets x4 tolerances from pinned candidates; compare pinned summary integer totals exact, rounded4 P/R/F1/macro and rounded3 MAE',
        interpretation='Already exposed development data; OOF excludes test video and source_group from training and validation per receipts. Head trained for A paired observation, not boundary F1. No independent final generalization, semantic accuracy, interval IoU or latency claim.',
        forbidden=['retraining','downloads','API calls','new feature/model inference','final all41 trained weights on same videos','label-dependent selection','result-dependent protocol edits'],
        failure_policy='Stop on input/hash/group/schema mismatch; retain failure log; new run ID for rerun; do not modify frozen contract',
        freeze_source_sha256=digest(Path(__file__).read_bytes()))
    dump(HERE / 'protocol.json', protocol)
    print(json.dumps(dict(status='frozen',videos=32,boundaries=419,reviewed_true=451,score_sources=len(score_sources),
                          split_receipts=sum(len(a['receipts']) for a in split_audits),protocol_sha256=digest((HERE/'protocol.json').read_bytes()))))


if __name__ == '__main__':
    main()
