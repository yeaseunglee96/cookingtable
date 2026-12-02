"""Same joint75 descriptors;whole-video visual source-group retrieval."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import gzip
import json
import math
from pathlib import Path
import platform
import subprocess
import time
import numpy as np
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump,table,evaluate,aggregate
from query_score_archive import QueryScoreArchive
from archived_blend import load_controls,scores as archived_scores
from retrieved_profile_model import RetrievedProfiles,configurations
from relative_context import select_positive_candidates


def main(run):
    cfgfile=HERE/'config_retrieved_profiles.json';cfg=json.loads(cfgfile.read_text());out=HERE/'runs'/run;out.mkdir(exist_ok=False);start=time.perf_counter()
    assert not any(cfg[k] for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    archive=QueryScoreArchive(cfg['score_archive_run']);source=archive.folder
    assert json.loads((source/'publication_validation.json').read_text())['status']=='passed'
    assert json.loads((source/'calibration_curve_validation.json').read_text())['maximum_absolute_error']==0
    assert json.loads((source/'score_archive_replay_validation.json').read_text())['selected_arrays_exact']==128
    models=RetrievedProfiles(archive,cfg);controls,expected,receipts=load_controls(cfg,archive);items=archive.protocol['inputs'];folds=archive.protocol['fold_by_video']
    dependencies=['retrieved_profile_model.py','video_reference_retrieval.py','search.py','regional_joint_profile_model.py','local_profile_model.py','joint_profile_model.py','content_profile_model.py','directed_profile_model.py','activity_fusion.py','context_neighbor_pool.py','archived_blend.py','query_score_archive.py','relative_context.py','proposal_context.py']
    sourcefiles=['protocol.json','calibration_curves.jsonl.gz','calibration_curve_validation.json','score_archive_replay_validation.json','profile_membership_validation.json','reference_pools.json','proposal_pools.json','activity_exemplar_banks.json','publication_validation.json']
    protocol=dict(run_id=run,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),dependencies={n:sha(HERE/n) for n in dependencies},config=cfg,config_file=cfgfile.name,config_sha256=sha(cfgfile),inputs=items,fold_by_video=folds,score_archive=archive.receipt,archive_source_hashes={n:sha(source/n) for n in sourcefiles},control_source_hashes=receipts,content_features=models.receipt,python=platform.python_version(),numpy=np.__version__,threads=2,scope='Same development-exposed32 videos;fold-specific old policies reused on same outer-training data. Fixed score mixtures,no independent final confirmation,no query GT count input.',model_calls=0,new_model_forwards=0,paid_calls=0)
    dump(out/'protocol.json',protocol);dump(out/'resolved_controls.json',[dict(source_run=key[0],**row) for key,row in controls.items()]);configs=configurations(cfg);dump(out/'configurations.json',dict(configs=configs))
    for name in ['reference_pools.json','proposal_pools.json']:dump(out/name,json.loads((source/name).read_text()))
    dump(out/'activity_exemplar_banks.json',models.bank_records);dump(out/'retrieved_reference_subsets.json',models.retrieval_records)
    selected=[];cv=[];validation_rows=[];family_selected=[];family_cv=[];unique=0;control_checks=[]
    with gzip.open(out/'directed_score_curves.jsonl.gz','wt',encoding='utf-8',newline='\n') as curve_stream,threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list)
            for item in items:
                vid=item['id'];anchors=archive.anchors[fold,vid];cache={}
                for rep in cfg['representations']:
                    for window in cfg['profile_windows_s']:
                        for mode in cfg['negative_modes']:
                            r=models.query(fold,vid,rep,window,mode)
                            curve_stream.write(json.dumps(dict(outer_fold=fold,video_id=vid,representation=rep,profile_window_s=window,negative_mode=mode,native_scores=r['native'].tolist(),candidate_scores=r['candidate'].tolist(),neutral_frames=r['neutral_frames']),separators=(',',':'))+'\n')
                for ident,spec in configs.items():
                    score,resolved=archived_scores(archive,controls,fold,vid,spec) if spec['family']=='inherited' else (models.score(fold,vid,spec),spec)
                    cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                    pred=select_positive_candidates(anchors,score,resolved['spacing_s'],resolved['score_floor'],cap)
                    assert set(pred)<=set(anchors) and np.all(pred>0) and np.all(pred<item['duration_s'])
                    if spec['family']=='inherited' and folds[vid]==fold:
                        np.testing.assert_array_equal(pred,expected[spec['source_run'],spec['source_objective'],vid]);control_checks.append(dict(video_id=vid,config_id=ident,fold=fold,source_run=spec['source_run'],source_objective=spec['source_objective'],timestamps_exact=True))
                    key=tuple(pred)
                    if key not in cache:cache[key]=evaluate(pred,item);unique+=1
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**cache[key]);grouped[ident].append(row)
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='retrieved_profile_query',outer_fold=fold,video_id=vid,configs=len(configs),unique_cut_sets=len(cache))),flush=True)
            training=[]
            for objective in ['boundary_f1','interval_iou']:
                ranking=[]
                for ident,rows in grouped.items():
                    metric=aggregate([r for r in rows if r['fold']!=fold]);value=metric['f1'] if objective=='boundary_f1' else metric['gt_matched_miou_macro_video']
                    ranking.append((value,ident));training.append(dict(objective=objective,config_id=ident,**metric))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
                for family in cfg['representations']:
                    value,ident=max((v,k) for v,k in ranking if configs[k].get('representation')==family);held=[r for r in grouped[ident] if r['fold']==fold];policy=family+'/'+objective
                    family_selected.append(dict(policy=policy,variant=family,objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));family_cv.extend(dict(policy=policy,variant=family,objective=objective,**r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv',training)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);summary=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',summary)
    table(out/'per_video_scores.csv',validation_rows);grouped=defaultdict(list)
    for row in validation_rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rows)) for k,rows in grouped.items()])
    assert len(control_checks)==128;dump(out/'producer_control_checks.json',dict(status='passed',selected_arrays=128,checks=control_checks,scope='Producer assertions only;independent verification separate.'))
    condition=out/'family_conditions';condition.mkdir();dump(condition/'protocol.json',protocol);table(condition/'crossfit_per_video_scores.csv',family_cv);dump(condition/'selected_by_fold.json',family_selected)
    dump(condition/'summary.json',[dict(policy=policy,**aggregate([r for r in family_cv if r['policy']==policy])) for policy in sorted({r['policy'] for r in family_cv})])
    wanted={(r['config_id'],r['video_id']) for r in family_cv};found={}
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:assert key not in found;found[key]=r['times_s']
    assert set(found)==wanted and len(family_cv)==384
    with gzip.open(condition/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for r in family_cv:stream.write(json.dumps(dict(policy=r['policy'],config_id=r['config_id'],video_id=r['video_id'],times_s=found[r['config_id'],r['video_id']]),separators=(',',':'))+'\n')
    dump(condition/'receipt.json',dict(status='passed',source_run=run,source_prediction_sha256=sha(out/'predictions.jsonl.gz'),family_configurations={f:672 for f in cfg['representations']},restriction_field='representation',selected_rows=384,scope='Saved equal-factor restrictions,not independent experiments.',model_calls=0,paid_calls=0));dump(out/'failures.json',[])
    validation=dict(status='passed',videos=32,configurations=len(configs),conditions=len(validation_rows),outer_query_evaluations=128*len(configs),unique_cut_set_evaluations=unique,elapsed_seconds=time.perf_counter()-start,inherited_control_arrays=128,execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],dependencies_unchanged=all(sha(HERE/n)==v for n,v in protocol['dependencies'].items()),configuration_unchanged=sha(cfgfile)==protocol['config_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),archive_unchanged=all(sha(source/n)==v for n,v in protocol['archive_source_hashes'].items()),legacy_source_unchanged=all(sha(HERE/'runs'/models.receipt['legacy_curve_source_run']/n)==v for n,v in models.receipt['legacy_source_hashes'].items()),endpoint_source_unchanged=all(sha(HERE/'runs'/models.receipt['endpoint_curve_source_run']/n)==v for n,v in models.receipt['endpoint_source_hashes'].items()),content_cache_metadata_unchanged=all(sha(HERE/'feature_sets'/models.receipt['feature_set']/n)==v for n,v in models.receipt['cache_hashes'].items()),content_features_unchanged=all(sha(ROOT/r['source'])==r['sha256'] for r in [*models.receipt['records'].values(),*models.receipt['legacy_records'].values()]),local_cache_metadata_unchanged=all(sha(HERE/'feature_sets'/models.receipt['local_feature_set']/n)==v for n,v in models.receipt['local_cache_hashes'].items()),local_features_unchanged=all(sha(ROOT/r['source'])==r['sha256'] for r in models.receipt['local_records'].values()),joint_endpoint_source_unchanged=all(sha(HERE/'runs'/models.receipt['joint_endpoint_curve_source_run']/n)==v for n,v in models.receipt['joint_endpoint_source_hashes'].items()),model_calls=0,new_model_forwards=0,paid_calls=0)
    assert len(validation_rows)==129152 and all(validation[k] for k in ['execution_source_unchanged','dependencies_unchanged','configuration_unchanged','labels_unchanged','archive_unchanged','content_features_unchanged','legacy_source_unchanged','content_cache_metadata_unchanged','endpoint_source_unchanged','local_cache_metadata_unchanged','local_features_unchanged','joint_endpoint_source_unchanged'])
    validation['retrieval_source_unchanged']=all(sha(HERE/'diagnostics'/models.receipt['retrieval_diagnostic']/n)==h for n,h in models.receipt['retrieval_source_hashes'].items());assert validation['retrieval_source_unchanged']
    assert len(models.curves)==3072
    dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=summary)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);args=parser.parse_args();folder=HERE/'runs'/args.run_id;existed=folder.exists()
    try:main(args.run_id)
    except Exception as error:
        if not existed and folder.exists():dump(folder/'execution_failure.json',dict(status='failed_partial_run_preserved',exception_type=type(error).__name__,message=str(error),paid_calls=0))
        raise
