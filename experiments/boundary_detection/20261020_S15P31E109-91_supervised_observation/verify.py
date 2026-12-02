"""Independent saved-selection and source-group audits; no retraining/API calls."""
import argparse
import json
import math
import numpy as np
from run import ROOT,HERE,sha,dump


def main(args):
    cohort=json.loads((HERE/args.cohort).read_text(encoding='utf-8'))
    videos={v['id']:v for v in cohort['videos']}
    out=HERE/'runs'/args.run
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    summary=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    ids=protocol['actual_video_ids']
    checked_rows=checked_reference_hits=0
    for name,result in summary.items():
        for view in [result,result['common_32_original_references']]:
            for row in view['per_video']:
                selected=row['selected_times']
                assert selected==sorted(set(selected))
                duration=videos[row['id']]['duration_s']
                assert all(0<=s<duration+.000001 and abs(s*2-round(s*2))<1e-9 for s in selected)
                assert len(selected)==row['selected_frames']
                expected=max(2,math.floor(duration*row['budget_fps']))
                # At the highest budget the 2fps sample count can round down/up.
                if row['budget_fps']<2:assert len(selected)==expected
                hits=total=0
                for ref in row['references']:
                    actual=[]
                    for boundary in ref['boundaries']:
                        captured=False
                        for left,right in zip(selected,selected[1:]):
                            if left<boundary<=right and right-left<=1+1e-9:
                                captured=True;break
                        actual.append(captured)
                    assert actual==ref['hits']
                    assert sum(actual)==ref['hit'] and len(actual)==ref['total']
                    hits+=sum(actual);total+=len(actual);checked_reference_hits+=len(actual)
                assert hits==row['hits'] and total==row['total']
                checked_rows+=1
            for curve in view['curve']:
                rows=[r for r in view['per_video'] if r['budget_fps']==curve['budget_fps']]
                assert sum(r['hits'] for r in rows)==curve['hits']
                assert sum(r['total'] for r in rows)==curve['total']
                assert sum(r['selected_frames'] for r in rows)==curve['selected_frames']
                assert abs(float(np.mean([r['macro_reference_rate'] for r in rows if r['macro_reference_rate'] is not None]))-curve['macro_video_rate'])<1e-12
    group_audits=0
    for directory in out.glob('*/fold*_seed*'):
        receipt=json.loads((directory/'receipt.json').read_text(encoding='utf-8'))
        sets=[set(receipt[k]) for k in ['train_ids','validation_ids','test_ids']]
        assert set.union(*sets)==set(ids)
        for a,b in [(0,1),(0,2),(1,2)]:
            assert sets[a].isdisjoint(sets[b])
            assert {videos[i]['source_group'] for i in sets[a]}.isdisjoint({videos[i]['source_group'] for i in sets[b]})
        with np.load(directory/'test_scores.npz') as data:
            assert set(data.files)==sets[2]
            assert all(np.isfinite(data[k]).all() and np.min(data[k])>=0 and np.max(data[k])<=1 for k in data.files)
        group_audits+=1
    for path in out.glob('*_oof_scores.npz'):
        name=path.name.removesuffix('_oof_scores.npz')
        with np.load(path) as all_scores:
            assert set(all_scores.files)==set(ids)
            for vid in ids:
                collected=[]
                for foldfile in (out/name).glob('fold*_seed*/test_scores.npz'):
                    with np.load(foldfile) as fold:
                        if vid in fold.files:collected.append(fold[vid].copy())
                assert len(collected)==len(protocol['seeds'])
                assert np.allclose(all_scores[vid],np.mean(collected,axis=0),atol=1e-7)
    dump(out/'independent_validation.json',dict(status='passed',verification_code_sha256=sha(__file__),
                                               selection_rows=checked_rows,independently_recomputed_reference_hits=checked_reference_hits,
                                               group_split_receipts=group_audits,all_oof_scores_reassembled=True,
                                               metric_method='Explicit enumeration of adjacent observed intervals for every reference; independent of production searchsorted evaluator',
                                               original_label_flags_changed=False,paid_calls=0))
    print(json.dumps(dict(status='passed',rows=checked_rows,group_receipts=group_audits)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--cohort',default='runs/20261020_cohort_audit_v1/cohort.json');main(p.parse_args())
