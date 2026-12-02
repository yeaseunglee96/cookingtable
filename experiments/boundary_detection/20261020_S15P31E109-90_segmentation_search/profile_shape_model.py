"""Unfitted per-profile channel centering and optional joint shape normalization."""
import gzip
import json
import subprocess
import numpy as np
from search import HERE,ROOT,sha
from directed_profile_model import DirectedProfiles


def center_profile(x,unit=False,epsilon=1e-6):
    x=np.asarray(x,dtype=np.float64);assert x.ndim==2 and x.shape[1]==68 and np.isfinite(x).all()
    shaped=x.reshape(len(x),17,4);result=(shaped-shaped.mean(axis=1,keepdims=True)).reshape(len(x),68)
    if unit:
        norm=np.sqrt(np.einsum('ij,ij->i',result,result))[:,None]
        result=np.divide(result,norm,out=np.zeros_like(result),where=norm>epsilon)
    return result


class ShapeProfiles(DirectedProfiles):
    def __init__(self,archive,cfg):
        super().__init__(archive,cfg)
        for key in list(self.data):
            if key[1]!='legacy4':del self.data[key]
        for vid in self.times:
            for window in [2,4]:
                original=self.data[vid,'legacy4',window]
                self.data[vid,'centered4',window]=center_profile(original)
                self.data[vid,'centered_unit4',window]=center_profile(original,True,cfg['shape_norm_epsilon'])
        source=HERE/'runs'/cfg['absolute_profile_source_run'];protocol=json.loads((source/'protocol.json').read_text())
        assert json.loads((source/'publication_validation.json').read_text())['status']=='passed'
        assert protocol['inputs']==archive.protocol['inputs'] and protocol['fold_by_video']==archive.protocol['fold_by_video']
        assert json.loads((source/'activity_exemplar_banks.json').read_text())==self.bank_records
        assert json.loads((source/'reference_pools.json').read_text())==self.reference_records
        path=source/'directed_score_curves.jsonl.gz';relative=path.relative_to(ROOT).as_posix()
        tracked=subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT,text=True).strip()
        actual=subprocess.check_output(['git','hash-object','--no-filters',relative],cwd=ROOT,text=True).strip();assert tracked==actual,'Absolute source differs from committed Git blob'
        count=0
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line)
                if r['representation']!='legacy4':continue
                key=r['outer_fold'],r['video_id'],'legacy4',r['profile_window_s'],r['negative_mode']
                assert key not in self.curves
                self.curves[key]=dict(native=np.asarray(r['native_scores']),candidate=np.asarray(r['candidate_scores']),neutral_frames=r['neutral_frames']);count+=1
        assert count==512
        self.receipt.update(profile_transform_mode=cfg['profile_transform_mode'],shape_norm_epsilon=cfg['shape_norm_epsilon'],representations=['legacy4','centered4','centered_unit4'],dimensions=68,absolute_profile_source_run=source.name,absolute_source_git_blob=tracked,absolute_source_hashes={n:sha(source/n) for n in ['protocol.json','publication_validation.json','directed_score_curves.jsonl.gz','activity_exemplar_banks.json','reference_pools.json']},distance_precision='float64 for centered representations;legacy4 reuses committed and verified W38 float64 curves. All use the same68 dimensions.')
