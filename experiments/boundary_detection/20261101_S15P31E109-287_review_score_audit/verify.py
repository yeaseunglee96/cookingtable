"""원자료 보존과 AUC·백분위의 별도 구현 검증."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy.stats import percentileofscore
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as a


class GuardTests(unittest.TestCase):
    def test_auc_ties_and_undefined(self):
        self.assertEqual(a.auc([1,0],[.5,.5]), .5)
        self.assertEqual(a.auc([1,0],[1,0]), 1)
        self.assertIsNone(a.auc([1,1],[0,1]))

    def test_identity_duplicate_and_missing_guards(self):
        items=a.read(a.REVIEW/'review_data.json')['items']
        exports=[a.read(p) for p in sorted((a.REVIEW/'answers').glob('*.json'))]
        self.assertEqual(len(a.join_reviews(items,exports)),50)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            a.join_reviews(items,exports+exports[:1])
        bad=json.loads(json.dumps(exports));bad[0]['answers'][0]['boundary_s']+=1
        with self.assertRaisesRegex(ValueError,'identity'):
            a.join_reviews(items,bad)
        with self.assertRaisesRegex(ValueError,'missing'):
            a.join_reviews(items,exports[:-1])


def verify():
    out=a.HERE/'runs/offline_v2'
    protocol=a.read(out/'protocol.json')
    for name,digest in protocol['inputs'].items():
        assert a.sha(a.REPO/name)==digest, name
    rows=list(csv.DictReader((out/'joined_reviews.csv').open(encoding='utf-8-sig')))
    summary=a.read(out/'summary.json')
    assert len(rows)==len({r['n'] for r in rows})==50
    common=[r for r in rows if r['meaningful']!='' and all(r[n+'_status']=='ok' for n,*_ in a.SPECS)]
    checks=0
    for name,path,key,labels_path in a.SPECS:
        run,labels=a.read(path),a.read(labels_path)
        clips={c['clip_sha256']:c for c in labels['clips']}
        for r in rows:
            c=clips[r['clip_sha256']];s=run['methods'][key]['scores'][r['clip_sha256']]
            labeled=set(c['labeled_samples']);cand=[t for t in sorted(labeled) if t>0 and t-1 in labeled and t<len(s) and np.isfinite(s[t])]
            value=percentileofscore([s[t] for t in cand],s[int(r['boundary_s'])],kind='mean')/100
            assert abs(value-float(r[name+'_percentile']))<1e-12
            checks+=1
        metric=next(m for m in summary['methods'] if m['method']==name)
        assert abs(roc_auc_score([int(r['meaningful']) for r in common],[float(r[name+'_percentile']) for r in common])-metric['auc'])<1e-12
        assert metric['bootstrap_valid']==2000
    budgets=list(csv.DictReader((out/'budget_retention.csv').open(encoding='utf-8-sig')))
    for b in (4,8,12):
        cohort=[r for r in budgets if int(r['boundaries_per_valid_minute'])==b]
        assert len({r['selected_on_reviewed_clips'] for r in cohort})==1
        assert len({r['valid_minutes'] for r in cohort})==1
    return dict(input_hashes_verified=len(protocol['inputs']),percentile_checks=checks,
                independent_sklearn_auc_checks=len(a.SPECS),reviewed_rows=50,common_binary_rows=len(common),
                guard_tests=2,new_model_calls=0)


if __name__=='__main__':
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(GuardTests))
    if not result.wasSuccessful():raise SystemExit(1)
    checks=verify()
    (a.HERE/'runs/offline_v2/verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(checks,ensure_ascii=False))
