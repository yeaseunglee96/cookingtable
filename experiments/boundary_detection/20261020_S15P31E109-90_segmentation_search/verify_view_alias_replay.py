"""Integration control:identical source features must replay old curves/cuts."""
from datetime import datetime,timezone
import gzip
import itertools
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump,config_id
from query_score_archive import QueryScoreArchive
from view_profile_model import ViewProfiles,configurations
from relative_context import select_positive_candidates


def main():
    out=HERE/'diagnostics/20261020_view_alias_replay_v1';out.mkdir(exist_ok=False);started=time.perf_counter();counts=dict(input_arrays_exact=0,curves_checked=0,native_positions_checked=0,candidate_positions_checked=0,selected_prediction_arrays_exact=0);maximum_native=maximum_candidate=0.
    cfg=json.loads((HERE/'config_view_profiles.json').read_text());cfg['full_content_feature_set']=cfg['content_feature_set']
    sources={n:sha(HERE/n) for n in ['view_profile_model.py','content_profile_model.py','directed_profile_model.py','activity_fusion.py','context_neighbor_pool.py','query_score_archive.py','relative_context.py','search.py']}
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),source_hashes=sources,actual_config=cfg,real_config_sha256=sha(HERE/'config_view_profiles.json'),override='full_content_feature_set intentionally equals published crop content cache. Full-view role names are aliases in THIS integration control only.',scope='No new input representation,model forward,parameter selection or detector benchmark. Compare1024 recomputed curves and128 saved-selected arrays with W41. No F1/IoU recomputation.',new_model_forwards=0,paid_calls=0)
    dump(out/'protocol.json',protocol)
    try:
        archive=QueryScoreArchive(cfg['score_archive_run']);models=ViewProfiles(archive,cfg);items={i['id']:i for i in archive.protocol['inputs']};specs=configurations(cfg);mapping=cfg['view_content_profiles']
        for vid,full,window in itertools.product(items,mapping,[2,4]):
            np.testing.assert_array_equal(models.data[vid,full,window],models.data[vid,mapping[full],window]);counts['input_arrays_exact']+=1
        assert counts['input_arrays_exact']==128
        with threadpool_limits(limits=2):
            for fold in range(4):
                for vid,full,window,mode in itertools.product(items,mapping,cfg['profile_windows_s'],cfg['negative_modes']):
                    actual=models.query(fold,vid,full,window,mode);expected=models.curves[fold,vid,mapping[full],window,mode]
                    native=float(np.max(abs(actual['native']-expected['native'])));candidate=float(np.max(abs(actual['candidate']-expected['candidate'])));assert native<=1e-12 and candidate<=1e-12,(fold,vid,full,window,mode,native,candidate)
                    assert actual['neutral_frames']==expected['neutral_frames'];maximum_native=max(maximum_native,native);maximum_candidate=max(maximum_candidate,candidate)
                    counts['curves_checked']+=1;counts['native_positions_checked']+=len(actual['native']);counts['candidate_positions_checked']+=len(actual['candidate'])
                print(json.dumps(dict(event='view_alias_fold_curves_verified',fold=fold,**counts)),flush=True)
            source=HERE/'runs'/cfg['endpoint_curve_source_run'];selection=json.loads((source/'family_conditions/selected_by_fold.json').read_text());selection=[r for r in selection if r['variant'] in mapping.values()];assert len(selection)==16
            wanted={(r['policy'],vid) for r in selection for vid in items if archive.protocol['fold_by_video'][vid]==r['fold']};saved={}
            with gzip.open(source/'family_conditions/predictions.jsonl.gz','rt',encoding='utf-8') as stream:
                for line in stream:
                    r=json.loads(line);key=r['policy'],r['video_id']
                    if key in wanted:assert key not in saved;saved[key]=r['times_s']
            assert set(saved)==wanted and len(saved)==128;inverse={v:k for k,v in mapping.items()}
            for r in selection:
                spec=dict(r['configuration'],representation=inverse[r['variant']]);assert specs[config_id(spec)]==spec
                for vid,item in items.items():
                    if archive.protocol['fold_by_video'][vid]!=r['fold']:continue
                    score=models.score(r['fold'],vid,spec);cap=None if spec['cap_per_min'] is None else math.ceil(item['duration_s']/60*spec['cap_per_min'])
                    actual=select_positive_candidates(archive.anchors[r['fold'],vid],score,spec['spacing_s'],spec['score_floor'],cap)
                    np.testing.assert_array_equal(actual,saved[r['policy'],vid]);counts['selected_prediction_arrays_exact']+=1
        assert counts==dict(input_arrays_exact=128,curves_checked=1024,native_positions_checked=1136768,candidate_positions_checked=220104,selected_prediction_arrays_exact=128)
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and sha(HERE/'config_view_profiles.json')==protocol['real_config_sha256'] and all(sha(HERE/n)==v for n,v in sources.items())
        dump(out/'validation.json',dict(status='passed',**counts,maximum_native_score_error=maximum_native,maximum_candidate_score_error=maximum_candidate,elapsed_seconds=time.perf_counter()-started,source_hashes=sources,protocol_sha256=sha(out/'protocol.json'),scope=protocol['scope'],new_model_forwards=0,paid_calls=0));print(json.dumps(dict(status='passed',**counts,maximum_native_score_error=maximum_native,maximum_candidate_score_error=maximum_candidate)),flush=True)
    except Exception as error:
        dump(out/'failure.json',dict(status='failed_integration_control_preserved',exception_type=type(error).__name__,message=str(error),**counts,elapsed_seconds=time.perf_counter()-started,new_model_forwards=0,paid_calls=0));raise


if __name__=='__main__':main()
