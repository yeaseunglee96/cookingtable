import unittest
from core import plan, agree, merge, random_control, matched_random_control, budget_seconds, validate_issue, compact_observations


class ContractTests(unittest.TestCase):
    def issue(self, a, b, priority='high'):
        return dict(start=a, end=b, priority=priority, kind='missing_action', evidence_ids=['r1'])

    def test_no_new_evidence_stops(self):
        self.assertEqual(plan([self.issue(10, 20)], range(30), set(range(30)), 30)['new_count'], 0)

    def test_priority_fairness_and_dedup(self):
        p=plan([self.issue(50,60,'medium'), self.issue(10,20), self.issue(10,20)], range(100), set(range(0,100,3)),100,max_new=12)
        self.assertEqual(p['requests'][0]['request']['priority'],'high')
        self.assertEqual(len(p['requests']),2)
        self.assertEqual([len(r['times']) for r in p['requests']],[6,6])
        self.assertEqual(len(set(p['times'])),12)
        self.assertFalse(set(p['times']) & set(range(0,100,3)))

    def test_bad_or_unsupported_issues_rejected(self):
        self.assertFalse(validate_issue(self.issue(-1,2),30,['r1']))
        self.assertFalse(validate_issue(self.issue(1,2),30,['other']))
        self.assertTrue(validate_issue(self.issue(1,2),30,['r1']))

    def test_disagreement_does_not_trigger(self):
        self.assertFalse(agree([self.issue(1,5)],[self.issue(10,20)]))

    def test_same_budget_and_repeatable_random(self):
        x=random_control(range(100),range(0,100,3),12,42)
        self.assertEqual(len(x),12)
        self.assertEqual(x,random_control(range(100),range(0,100,3),12,42))

    def test_failed_reread_never_overwrites_base(self):
        b=[dict(t=0,verb='pour',visibility='observed')]
        self.assertEqual(merge(b,[dict(t=0,verb='stir',visibility='observed'),dict(t=1,visibility='failed')]),b)

    def test_control_preserves_local_temporal_spacing(self):
        x=matched_random_control([{'times':[10,11,13,14]}],range(100),range(0,100,3),42)
        self.assertEqual([t-x[0] for t in x],[0,1,3,4])
        self.assertFalse(set(x)&set(range(0,100,3)))

    def test_budget_accounts_for_previous_spend_and_reserve(self):
        self.assertEqual(budget_seconds(2.65),5400)
        self.assertEqual(budget_seconds(2,already_spent=19),0)
        self.assertLessEqual(10.757777072722092+budget_seconds(2.65)*2.65/3600+2,20)

    def test_compression_keeps_every_observation_and_brief_addition(self):
        rows=[{'t':t,'verb':v,'object':'pan','state':'','visibility':'observed'} for t,v in [(0,'stir'),(3,'stir'),(6,'pour'),(9,'stir')]]
        out=compact_observations(rows)
        self.assertEqual([t for g in out for t in g['times']],[0,3,6,9])
        self.assertEqual([g['key'][0] for g in out],['stir','pour','stir'])


if __name__=='__main__':unittest.main()
