"""Same-dimension content/activity motifs with frozen group-excluded exemplars."""
import gzip
import itertools
import json
import subprocess
import numpy as np
from search import HERE,ROOT,sha,config_id
from directed_profile_model import DirectedProfiles


def configurations(cfg):
    result={}
    for run,objective in itertools.product(cfg['control_runs'],['boundary_f1','interval_iou']):
        spec=dict(family='inherited',source_run=run,source_objective=objective);result[config_id(spec)]=spec
    choices=[('profile_only',None,1.)]+[('hybrid_'+policy,policy,weight) for policy,weight in itertools.product(['boundary_f1','interval_iou'],cfg['hybrid_profile_weights'])]
    for (family,policy,weight),rep,window,negative,floor,spacing,cap in itertools.product(choices,cfg['representations'],cfg['profile_windows_s'],cfg['negative_modes'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']):
        spec=dict(family=family,base_policy=policy,profile_weight=weight,representation=rep,profile_window_s=window,negative_mode=negative,score_floor=floor,spacing_s=spacing,cap_per_min=cap)
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    assert len(result)==cfg['expected_configurations']==2692
    return result


class ContentProfiles(DirectedProfiles):
    def __init__(self,archive,cfg):
        self.archive=archive;self.data={};self.times={};self.positive={};self.negative={};self.curves={}
        source=archive.folder;self.bank_records=json.loads((source/'activity_exemplar_banks.json').read_text());self.banks={(r['outer_fold'],r['video_id'],r['profile_window_s'],r['negative_mode']):r for r in self.bank_records};assert len(self.banks)==512
        self.reference_records=json.loads((source/'reference_pools.json').read_text());self.references={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in self.reference_records};assert len(self.references)==128
        folder=HERE/'feature_sets'/cfg['content_feature_set'];old=HERE/'feature_sets'/cfg['legacy_feature_set'];guard=json.loads((folder/'publication_validation.json').read_text())
        assert guard['status']=='passed' and guard['completed_detector_benchmark'] is False
        assert all(sha(folder/name)==digest for name,digest in guard['hashes'].items())
        assert json.loads((old/'independent_cache_validation.json').read_text())['status']=='passed'
        records=json.loads((folder/'receipts.json').read_text());legacy=json.loads((old/'receipts.json').read_text());assert set(records)==set(legacy)=={item['id'] for item in archive.protocol['inputs']}
        self.receipt=dict(feature_set=folder.name,legacy_feature_set=old.name,records=records,legacy_records=legacy,
                          cache_hashes={name:sha(folder/name) for name in [*guard['hashes'],'publication_validation.json']},legacy_receipts_sha256=sha(old/'receipts.json'),
                          distance_precision='float64 for all68-dimensional motifs;legacy4 reuses committed verified W38 curves.',representations=cfg['representations'],dimensions=68)
        for vid,record in records.items():
            assert sha(ROOT/record['source'])==record['sha256'] and sha(ROOT/legacy[vid]['source'])==legacy[vid]['sha256']
            with np.load(ROOT/record['source']) as arrays:
                self.times[vid]=arrays['times'].copy()
                for rep in ['fixed4','assignment4','nearest4']:
                    for window in [2,4]:self.data[vid,rep,window]=arrays[f'{rep}_w{window}'].astype(np.float64)
            with np.load(ROOT/legacy[vid]['source']) as arrays:
                np.testing.assert_array_equal(arrays['times'],self.times[vid])
                for window in [2,4]:self.data[vid,'legacy4',window]=arrays[f'profile_w{window}'].astype(np.float64)
            assert all(self.data[vid,rep,window].shape==(len(self.times[vid]),68) for rep,window in itertools.product(cfg['representations'],[2,4]))
        baseline=HERE/'runs'/cfg['legacy_curve_source_run'];baseline_protocol=json.loads((baseline/'protocol.json').read_text())
        assert json.loads((baseline/'publication_validation.json').read_text())['status']=='passed'
        assert baseline_protocol['inputs']==archive.protocol['inputs'] and baseline_protocol['fold_by_video']==archive.protocol['fold_by_video']
        assert json.loads((baseline/'activity_exemplar_banks.json').read_text())==self.bank_records and json.loads((baseline/'reference_pools.json').read_text())==self.reference_records
        path=baseline/'directed_score_curves.jsonl.gz';relative=path.relative_to(ROOT).as_posix()
        expected=subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT,text=True).strip();actual=subprocess.check_output(['git','hash-object','--no-filters',relative],cwd=ROOT,text=True).strip();assert expected==actual
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line)
                if row['representation']!='legacy4':continue
                key=row['outer_fold'],row['video_id'],'legacy4',row['profile_window_s'],row['negative_mode'];assert key not in self.curves
                self.curves[key]=dict(native=np.asarray(row['native_scores']),candidate=np.asarray(row['candidate_scores']),neutral_frames=row['neutral_frames'])
        assert len(self.curves)==512
        self.receipt.update(legacy_curve_source_run=baseline.name,legacy_source_git_blob=expected,legacy_source_hashes={name:sha(baseline/name) for name in ['protocol.json','publication_validation.json','activity_exemplar_banks.json','reference_pools.json','directed_score_curves.jsonl.gz']})
