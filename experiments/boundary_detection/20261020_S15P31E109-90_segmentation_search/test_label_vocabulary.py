import copy
import unittest
from label_vocabulary import manifest,normalize


class VocabularyTests(unittest.TestCase):
    def items(self):
        return [dict(id=str(i),source_group=str(i//2),segments=[dict(label=label)]) for i,label in enumerate(['a','b','c','d','e','f','g','h'])]

    def test_normalizes_without_merging_different_actions(self):
        self.assertEqual(normalize('  ADD\t Rice  '),'add rice')
        self.assertNotEqual(normalize('Add rice'),normalize('Stir rice'))

    def test_excludes_outer_fold_and_query_source_group(self):
        items=self.items();folds={i['id']:int(i['source_group']) for i in items};result=manifest(items,folds)
        for pool in result['pools']:
            query=next(i for i in items if i['id']==pool['query_video'])
            refs=[i for i in items if i['id'] in pool['reference_videos']]
            self.assertTrue(all(folds[i['id']]!=pool['outer_fold'] and i['source_group']!=query['source_group'] for i in refs))
            self.assertEqual(pool['labels'],sorted({s['label'] for i in refs for s in i['segments']}))

    def test_query_and_validation_label_changes_do_not_affect_eligible_vocabulary(self):
        items=self.items();folds={i['id']:int(i['source_group']) for i in items};before=manifest(items,folds)
        altered=copy.deepcopy(items)
        for i in altered:
            if i['source_group'] in ['0','1']:i['segments']=[dict(label='unavailable changed text '+i['id'])]
        after=manifest(altered,folds)
        def chosen(r):return next(p for p in r['pools'] if p['outer_fold']==0 and p['query_video']=='2')
        self.assertEqual(chosen(before)['labels'],chosen(after)['labels'])
        self.assertEqual(chosen(before)['reference_videos'],chosen(after)['reference_videos'])


if __name__=='__main__':unittest.main()
