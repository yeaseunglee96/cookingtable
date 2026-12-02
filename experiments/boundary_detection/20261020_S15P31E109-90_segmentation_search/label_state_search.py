"""Predeclared100-setting frozen-label-text state segmentation search."""
import argparse
from collections import defaultdict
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
from search import HERE,ROOT,sha,dump,table,evaluate,aggregate
from query_score_archive import QueryScoreArchive
from archived_blend import load_controls,scores
from relative_context import select_positive_candidates
from label_state_model import LabelStates,configurations,path_key


def main(run):
    cfgpath=HERE/'config_label_text_states.json';cfg=json.loads(cfgpath.read_text());out=HERE/'runs'/run;out.mkdir(exist_ok=False);start=time.perf_counter()
    assert not any(cfg[k] for k in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    archive=QueryScoreArchive(cfg['score_archive_run']);models=LabelStates(cfg,archive.protocol);controls,expected,receipts=load_controls(cfg,archive)
    items=archive.protocol['inputs'];folds=archive.protocol['fold_by_video'];configs=configurations(cfg)
    dependencies=['label_state_model.py','state_decode.py','search.py','query_score_archive.py','archived_blend.py','relative_context.py','proposal_context.py']
    protocol=dict(run_id=run,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),dependencies={n:sha(HERE/n) for n in dependencies},config=cfg,config_file=cfgpath.name,config_sha256=sha(cfgpath),
                  inputs=items,fold_by_video=folds,text_state_inputs=models.receipt,score_archive=archive.receipt,control_source_hashes=receipts,
                  scope='32 development-exposed videos;reference labels exclude outer validation and query source group for both selection and evaluation queries. Generic vocabulary22 versus99~167 eligible exact-label strings;not vocabulary-size-controlled.',model_calls=0,new_model_forwards=0,paid_calls=0)
    dump(out/'protocol.json',protocol);dump(out/'configurations.json',dict(configs=configs));dump(out/'vocabulary_pools.json',list(models.pools.values()));dump(out/'resolved_controls.json',[dict(source_run=k[0],**r) for k,r in controls.items()])
    validation_rows=[];selected=[];cv=[];family_selected=[];family_cv=[];control_checks=[];unique=0
    representatives={path_key(0,'',s)[2:]:s for s in configs.values() if s['family']!='inherited'};assert len(representatives)==48
    with threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8') as saved,gzip.open(out/'decoded_paths.jsonl.gz','wt',encoding='utf-8') as paths:
        for fold in range(4):
            grouped=defaultdict(list)
            for item in items:
                vid=item['id'];cache={}
                for spec in representatives.values():
                    key=path_key(fold,vid,spec);record=models.path(fold,vid,spec)
                    paths.write(json.dumps(dict(outer_fold=fold,video_id=vid,vocabulary=key[2],calibration=key[3],smoothing_s=key[4],minimum_s=key[5],switch_penalty=key[6],**record),separators=(',',':'))+'\n')
                for ident,spec in configs.items():
                    if spec['family']=='inherited':
                        score,resolved=scores(archive,controls,fold,vid,spec);cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                        pred=select_positive_candidates(archive.anchors[fold,vid],score,resolved['spacing_s'],resolved['score_floor'],cap)
                        if folds[vid]==fold:
                            np.testing.assert_array_equal(pred,expected[spec['source_run'],spec['source_objective'],vid]);control_checks.append(dict(video_id=vid,config_id=ident,timestamps_exact=True))
                    else:pred=models.predict(fold,vid,spec)
                    assert np.all(pred>0) and np.all(pred<item['duration_s']) and len(pred)==len(set(pred))
                    key=tuple(pred)
                    if key not in cache:cache[key]=evaluate(pred,item);unique+=1
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**cache[key]);grouped[ident].append(row)
                    if folds[vid]==fold:
                        validation_rows.append(row);saved.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='label_state_query',outer_fold=fold,video_id=vid,configurations=len(configs),eligible_labels=len(models.pools[fold,vid]['labels']))),flush=True)
            training=[]
            for objective in ['boundary_f1','interval_iou']:
                ranking=[]
                for ident,rows in grouped.items():
                    metric=aggregate([r for r in rows if r['fold']!=fold]);value=metric['f1'] if objective=='boundary_f1' else metric['gt_matched_miou_macro_video'];ranking.append((value,ident));training.append(dict(objective=objective,config_id=ident,**metric))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
                for vocabulary in cfg['vocabularies']:
                    value,ident=max((v,k) for v,k in ranking if configs[k].get('vocabulary')==vocabulary);held=[r for r in grouped[ident] if r['fold']==fold];policy=vocabulary+'/'+objective
                    family_selected.append(dict(policy=policy,variant=vocabulary,objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));family_cv.extend(dict(policy=policy,variant=vocabulary,objective=objective,**r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv',training)
    assert len(models.paths)==models.computations==3840 and len(control_checks)==128
    table(out/'per_video_scores.csv',validation_rows);table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    summary=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',summary)
    grouped=defaultdict(list)
    for row in validation_rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rows)) for k,rows in grouped.items()])
    condition=out/'family_conditions';condition.mkdir();dump(condition/'protocol.json',protocol);table(condition/'crossfit_per_video_scores.csv',family_cv);dump(condition/'selected_by_fold.json',family_selected)
    dump(condition/'summary.json',[dict(policy=p,**aggregate([r for r in family_cv if r['policy']==p])) for p in sorted({r['policy'] for r in family_cv})])
    wanted={(r['config_id'],r['video_id']) for r in family_cv};found={}
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:found[key]=r['times_s']
    assert set(found)==wanted
    with gzip.open(condition/'predictions.jsonl.gz','wt',encoding='utf-8') as stream:
        for r in family_cv:stream.write(json.dumps(dict(policy=r['policy'],config_id=r['config_id'],video_id=r['video_id'],times_s=found[r['config_id'],r['video_id']]),separators=(',',':'))+'\n')
    dump(condition/'receipt.json',dict(status='passed',source_run=run,source_prediction_sha256=sha(out/'predictions.jsonl.gz'),family_configurations={v:48 for v in cfg['vocabularies']},restriction_field='vocabulary',selected_rows=128,scope='Saved same-factor vocabulary restrictions;vocabulary sizes differ;not independent experiments.',model_calls=0,paid_calls=0))
    dump(out/'producer_control_checks.json',dict(status='passed',selected_arrays=128,checks=control_checks));dump(out/'failures.json',[])
    features=models.receipt;feature_folder=HERE/'feature_sets'/features['text_cache']
    validation=dict(status='passed',videos=32,configurations=100,conditions=len(validation_rows),outer_query_evaluations=12800,decoded_path_records=6144,unique_state_decodings=models.computations,unique_cut_set_evaluations=unique,
                    execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],dependencies_unchanged=all(sha(HERE/n)==v for n,v in protocol['dependencies'].items()),configuration_unchanged=sha(cfgpath)==protocol['config_sha256'],
                    labels_unchanged=all(sha(ROOT/item['label'])==item['label_sha256'] for item in items),text_features_unchanged=all(sha(feature_folder/n)==v for n,v in features['text_hashes'].items()),
                    image_features_unchanged=all(sha(ROOT/r['image_source'])==r['image_sha256'] and sha(ROOT/r['hsv_source'])==r['hsv_sha256'] for r in features['records'].values()),generic_features_unchanged=sha(ROOT/features['generic_feature_source'])==features['generic_feature_sha256'],elapsed_seconds=time.perf_counter()-start,model_calls=0,new_model_forwards=0,paid_calls=0)
    assert len(validation_rows)==3200 and len(family_cv)==128 and all(value for key,value in validation.items() if key.endswith('_unchanged'))
    dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=summary)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);args=parser.parse_args();folder=HERE/'runs'/args.run_id;existed=folder.exists()
    try:main(args.run_id)
    except Exception as error:
        if not existed and folder.exists():dump(folder/'execution_failure.json',dict(status='failed_partial_run_preserved',exception_type=type(error).__name__,message=str(error),paid_calls=0))
        raise
