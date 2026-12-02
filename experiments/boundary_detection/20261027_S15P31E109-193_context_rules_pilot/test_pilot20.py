import copy
import unittest
from pilot20 import validate, COLUMNS, RUN_COLUMNS
from collect20 import verify_reads
from parallel20 import validate_plan


class Guards(unittest.TestCase):
    def setUp(self):
        self.manifest={'video_sha256':'a'*64,'chunk_index':0,'jobs':[{'sample_index':i} for i in range(3)],
          'core_samples':[0,1,2],'previous_overlap':[]}
        self.value={'schema_version':'context-observable-output-v4','video_sha256':'a'*64,'chunk_index':0,
          'observations':[{'sample_index':i,'stage':'transfer','phase':phase,'action':phase,'description':'visible',
            'object_appearance':'liquid','source':'pot','target':'bowl','visibility':'observed','occurrence_id':i+1}
            for i,phase in enumerate(['fill','pour','fill'])],
          'events':[],'overlap_disagreements':[],'handoff':{'last_sample_index':2},'actual_model':None,'usage':None}

    def test_repeated_phase_remains_separate(self):validate(self.value,self.manifest)
    def test_explicit_phase_rows_with_cycle_ids_are_separated(self):
        self.value['observations'][1]['occurrence_id']=1
        validate(self.value,self.manifest)
        self.assertEqual([o['occurrence_id'] for o in self.value['observations']],[1,2,3])
        self.assertEqual([o['raw_model_occurrence_id'] for o in self.value['observations']],[1,1,3])
    def test_reused_old_occurrence_rejected(self):
        self.value['observations'][2]['occurrence_id']=1
        with self.assertRaises(AssertionError):validate(self.value,self.manifest)
    def test_uncertain_positive_occurrence_rejected(self):
        self.value['observations'][1]['visibility']='uncertain'
        with self.assertRaises(AssertionError):validate(self.value,self.manifest)
    def test_missing_sample_rejected(self):
        self.value['observations'].pop(1)
        with self.assertRaises(AssertionError):validate(self.value,self.manifest)
    def test_overlap_silent_rewrite_rejected(self):
        old=copy.deepcopy(self.value['observations'][0]);old['phase']='return'
        self.manifest['previous_overlap']=[old]
        with self.assertRaises(AssertionError):validate(self.value,self.manifest)
        self.value['overlap_disagreements']=[{'sample_index':0,'reason':'new evidence'}]
        validate(self.value,self.manifest)
    def test_unchanged_continuation_not_forced_to_split(self):
        o=copy.deepcopy(self.value['observations'][0]);o['sample_index']=1
        self.value['observations'][1]=o
        validate(self.value,self.manifest)
    def test_all_idle_no_invented_occurrence(self):
        for o in self.value['observations']:
            o['phase']='idle';o['occurrence_id']=None
        self.value['handoff']['last_occurrence_id']=None
        validate(self.value,self.manifest)
    def test_compact_encoding_preserves_all_fields(self):
        original=copy.deepcopy(self.value['observations'])
        self.value['schema_version']='context-observable-compact-v4'
        self.value['observation_columns']=COLUMNS
        self.value['observations']=[[o[k] for k in COLUMNS] for o in original]
        validate(self.value,self.manifest)
        self.assertEqual(self.value['observations'],original)
    def test_compact_column_shuffle_rejected(self):
        self.value['schema_version']='context-observable-compact-v4'
        self.value['observation_columns']=list(reversed(COLUMNS))
        with self.assertRaises(AssertionError):validate(self.value,self.manifest)
    def test_explicit_supplied_image_rereads_counted(self):
        self.assertEqual(verify_reads(['a.jpg','b.jpg','c.jpg','b.jpg','c.jpg'],['a.jpg','b.jpg','c.jpg']),2)
    def test_missing_image_receipt_rejected(self):
        with self.assertRaises(AssertionError):verify_reads(['a.jpg'],['a.jpg','b.jpg'])
    def test_unprovided_image_receipt_rejected(self):
        with self.assertRaises(AssertionError):verify_reads(['a.jpg','secret.jpg'],['a.jpg'])
    def test_out_of_order_first_reads_rejected(self):
        with self.assertRaises(AssertionError):verify_reads(['b.jpg','a.jpg'],['a.jpg','b.jpg'])
    def test_lossless_runs_keep_distinct_repetitions(self):
        original=copy.deepcopy(self.value['observations'])
        self.value['schema_version']='context-observable-runs-v4';self.value['observation_columns']=RUN_COLUMNS
        self.value['observations']=[[o['sample_index'],o['sample_index']]+[o[k] for k in COLUMNS[1:]] for o in original]
        validate(self.value,self.manifest)
        self.assertEqual(original,self.value['observations'])
    def test_unchanged_observation_run_expands_exactly(self):
        original=self.value['observations'][0]
        self.value['schema_version']='context-observable-runs-v4';self.value['observation_columns']=RUN_COLUMNS
        self.value['observations']=[[0,2]+[original[k] for k in COLUMNS[1:]]]
        validate(self.value,self.manifest)
        self.assertEqual([o['sample_index'] for o in self.value['observations']],[0,1,2])
        self.assertEqual([o['occurrence_id'] for o in self.value['observations']],[1,1,1])
    def test_run_coverage_gap_rejected(self):
        o=self.value['observations'][0]
        self.value['schema_version']='context-observable-runs-v4';self.value['observation_columns']=RUN_COLUMNS
        self.value['observations']=[[0,1]+[o[k] for k in COLUMNS[1:]]]
        with self.assertRaises(AssertionError):validate(self.value,self.manifest)
    def test_phase_id_resolution_preserves_overlap_and_physical_fields(self):
        for o in self.value['observations']:o['occurrence_id']=5
        original=copy.deepcopy(self.value['observations'])
        self.manifest['previous_overlap']=[copy.deepcopy(original[0])]
        self.manifest['previous_max_occurrence']=5;self.manifest['core_samples']=[1,2]
        validate(self.value,self.manifest)
        self.assertEqual([o['occurrence_id'] for o in self.value['observations']],[5,6,7])
        for a,b in zip(original,self.value['observations']):
            for k in a:
                if k!='occurrence_id':self.assertEqual(a[k],b[k])


class ParallelGuards(unittest.TestCase):
    def setUp(self):
        self.selection={'originals':[{'ordinal':i,'clips':[{'clip_sha256':f'{i}a'},{'clip_sha256':f'{i}b'}]} for i in range(4)]}
        self.plan={'workers':{str(i):{'session_id':str(i),'pid':i+1,'original_ordinals':[i]} for i in range(4)},
          'clip_to_worker':{f'{i}{suffix}':str(i) for i in range(4) for suffix in ['a','b']}}
    def test_all_originals_owned_once(self):validate_plan(self.plan,self.selection)
    def test_duplicate_original_rejected(self):
        self.plan['workers']['1']['original_ordinals'].append(0)
        with self.assertRaises(AssertionError):validate_plan(self.plan,self.selection)
    def test_one_original_cannot_cross_sessions(self):
        self.plan['clip_to_worker']['0b']='1'
        with self.assertRaises(AssertionError):validate_plan(self.plan,self.selection)
    def test_shared_native_session_rejected(self):
        self.plan['workers']['1']['session_id']='0'
        with self.assertRaises(AssertionError):validate_plan(self.plan,self.selection)


if __name__=='__main__':unittest.main()
