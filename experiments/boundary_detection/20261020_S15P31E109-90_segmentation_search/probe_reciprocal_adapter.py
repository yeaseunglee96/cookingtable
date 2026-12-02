"""Actual gated-loader,interpolation and64frozen-control checks before W53."""
import json
import math
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump
from query_score_archive import QueryScoreArchive
from reciprocal_profile_model import ReciprocalProfiles,configurations
from relative_context import select_positive_candidates


def main():
    out=HERE/'diagnostics/20261020_reciprocal_adapter_v1';out.mkdir(exist_ok=False);start=time.perf_counter()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    cfg=json.loads((HERE/'config_reciprocal_profiles.json').read_text());archive=QueryScoreArchive(cfg['score_archive_run']);model=ReciprocalProfiles(archive,cfg)
    assert len(configurations(cfg))==2738
    control_arrays=0;candidate_arrays=0;max_error=0.
    with threadpool_limits(limits=2):
        for item in archive.protocol['inputs']:
            vid=item['id'];fold=archive.protocol['fold_by_video'][vid]
            for objective in cfg['base_objectives']:
                spec=dict(family='frozen_joint75',base_objective=objective);resolved=model.resolved(fold,spec)
                cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                pred=select_positive_candidates(archive.anchors[fold,vid],model.score(fold,vid,spec),resolved['spacing_s'],resolved['score_floor'],cap)
                np.testing.assert_array_equal(pred,model.expected[objective,vid]);control_arrays+=1
        vid=min(archive.protocol['fold_by_video']);fold=archive.protocol['fold_by_video'][vid]
        for window in [2,4]:
            for mode in ['uniform','proposals']:
                curves=model.query(fold,vid,window,mode);times=curves['times'];anchors=archive.anchors[fold,vid]
                for method,curve in curves['methods'].items():
                    lower=np.clip(np.searchsorted(times,anchors,side='right')-1,0,len(times)-2)
                    weight=np.clip((anchors-times[lower])/(times[lower+1]-times[lower]),0,1)
                    expected=curve['scores'][lower]*(1-weight)+curve['scores'][lower+1]*weight
                    error=float(np.max(abs(curve['candidate']-expected)));max_error=max(error,max_error);assert error<=2e-12
                    if method=='one_way':np.testing.assert_array_equal(curve['candidate'],model.old.query(fold,vid,'joint75',window,mode)['candidate'])
                    candidate_arrays+=1
    assert control_arrays==64 and candidate_arrays==16 and model.feature_inputs_unchanged()
    names=['probe_reciprocal_adapter.py','reciprocal_profile_model.py','reciprocal_profile_scores.py','config_reciprocal_profiles.json','relative_context.py']
    dump(out/'receipt.json',dict(status='passed',execution_code_commit=commit,source_hashes={n:sha(HERE/n) for n in names},
        frozen_control_arrays_exact=64,group_fold_exclusions_checked=128,adapter_query_video=vid,interpolated_arrays_checked=16,
        maximum_interpolation_error=max_error,maximum_one_way_error=model.maximum_one_way_error,adapter_inputs=model.receipt,
        seconds=time.perf_counter()-start,model_calls=0,paid_calls=0,completed_detector_benchmark=False,
        scope='Full loader/cache provenance;128reference exclusions;64actual old control arrays;one fixed first-lexicographic query,4native one-way controls and16interpolated arrays. Remaining reverse score points not independently checked here.'))
    print(json.dumps(dict(status='passed',frozen_controls=64,interpolated_arrays=16,max_interpolation_error=max_error)))


if __name__=='__main__':main()
