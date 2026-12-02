"""Uniform-time query percentile calibration,with two inherited controls."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import gzip
import itertools
import json
import math
from pathlib import Path
import platform
import subprocess
import time
import numpy as np
import scipy
from threadpoolctl import threadpool_limits
from search import HERE,ROOT,sha,dump,table,evaluate,aggregate
from inherited_semantic_scores import InheritedSemanticScores
from activity_fusion import profile_exemplars,profile_ratio
from query_calibration import configurations,time_rank
from context_neighbor_pool import nearest_k_squared
from proposal_context import select_weighted_candidates
from relative_context import select_positive_candidates


def main(run_name):
    cfg_path=HERE/'config_query_calibration.json';cfg=json.loads(cfg_path.read_text(encoding='utf-8'))
    assert cfg['neighbors']==3 and not any(cfg[key] for key in ['paid_api_calls_allowed','new_encoder_training','new_trainable_head'])
    assert cfg['neutral_zero_distance_score']==.5 and cfg['neutral_distance_epsilon']==1e-12
    out=HERE/'runs'/run_name;out.mkdir(exist_ok=False);start=time.perf_counter()
    dependencies=['search.py','query_calibration.py','inherited_semantic_scores.py','activity_fusion.py','relative_context.py','context_transfer.py','context_neighbor_pool.py','spatial_context_input.py','proposal_context.py']
    protocol=dict(run_id=run_name,created_utc=datetime.now(timezone.utc).isoformat(),
        execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
        dependencies={name:sha(HERE/name) for name in dependencies},config=cfg,config_file=cfg_path.name,config_sha256=sha(cfg_path),
        python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,threads=2,
        scope='Same development-exposed32 videos. Two inherited policies reuse outer-training choices;new training selection is optimistic,not independent final testing. Personal reviewed GT preserved,no query GT counts.',
        semantic_fps=2,activity_fps=4,model_calls=0,paid_calls=0,new_model_forwards=0,new_flow_frames=0)
    dump(out/'protocol.json',protocol)
    semantic=InheritedSemanticScores(cfg['source_semantic_run']);items=semantic.items;folds=semantic.folds
    protocol.update(inputs=items,fold_by_video=folds,inherited_semantic=semantic.receipt)
    fs=HERE/'feature_sets'/cfg['activity_feature_set'];receipts=json.loads((fs/'receipts.json').read_text(encoding='utf-8'))
    assert json.loads((fs/'independent_cache_validation.json').read_text(encoding='utf-8'))['status']=='passed'
    assert set(receipts)==set(semantic.by_id)
    protocol['activity_features']=dict(feature_set=fs.name,protocol_sha256=sha(fs/'protocol.json'),receipts_sha256=sha(fs/'receipts.json'),
        independent_validation_sha256=sha(fs/'independent_cache_validation.json'),receipts=receipts)
    data={}
    for item in items:
        vid=item['id'];record=receipts[vid];assert sha(ROOT/record['source'])==record['sha256']
        with np.load(ROOT/record['source']) as cache:data[vid]={key:cache[key].copy() for key in ['times','profile_w2','profile_w4']}
        assert np.array_equal(data[vid]['times'],np.arange(len(data[vid]['times']))/4)
    dump(out/'protocol.json',protocol);dump(out/'base_configurations_by_fold.json',list(semantic.selected.values()))
    dump(out/'proposal_pools.json',semantic.pool_records);dump(out/'semantic_exemplar_banks.json',semantic.bank_records)
    configs=configurations(cfg);dump(out/'configurations.json',dict(configs=configs))
    banks={};bank_records=[]
    for fold,item,window,mode in itertools.product(range(4),items,cfg['profile_windows_s'],cfg['negative_modes']):
        vid=item['id'];positive,negative,fallback=profile_exemplars(data[vid]['times'],[b['time_s'] for b in item['boundaries']],semantic.pools[fold,vid]['union_times_s'],window,mode)
        banks[fold,vid,window,mode]=(positive,negative)
        bank_records.append(dict(outer_fold=fold,video_id=vid,profile_window_s=window,negative_mode=mode,
            positive_indices=positive.tolist(),background_indices=negative.tolist(),uniform_fallback=fallback,grid_fps=4))
    assert len(bank_records)==512;dump(out/'activity_exemplar_banks.json',bank_records)
    selected=[];cv=[];validation_rows=[];references=[];distributions=[];family_selected=[];family_cv=[];controls=[];unique_evaluations=0
    families=['profile_only','hybrid_boundary_f1','hybrid_interval_iou'];positive_cache={};negative_cache={}
    def pair(q,r,fold,window,mode):
        positive,negative=banks[fold,r,window,mode];key=q,r,window;nkey=key+(mode,fold if mode=='proposals' else -1)
        if key not in positive_cache:positive_cache[key]=nearest_k_squared(data[q][f'profile_w{window}'],data[r][f'profile_w{window}'][positive],3)
        if nkey not in negative_cache:negative_cache[nkey]=nearest_k_squared(data[q][f'profile_w{window}'],data[r][f'profile_w{window}'][negative],3)
        return positive_cache[key],negative_cache[nkey]
    with gzip.open(out/'calibration_curves.jsonl.gz','wt',encoding='utf-8',newline='\n') as curve_stream,threadpool_limits(limits=2),gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list)
            for item in items:
                vid=item['id'];refs=semantic.references[fold,vid]
                assert refs and all(folds[ref]!=fold and semantic.by_id[ref]['source_group']!=item['source_group'] for ref in refs)
                references.append(dict(outer_fold=fold,query_video=vid,reference_videos=refs,query_role='validation' if folds[vid]==fold else 'selection'))
                anchors=np.asarray(semantic.pools[fold,vid]['union_times_s'],float)
                base_scores={policy:semantic.score(vid,fold,policy) for policy in cfg['inherited_policies']};profiles={}
                for window,mode in itertools.product(cfg['profile_windows_s'],cfg['negative_modes']):
                    score,neutral=profile_ratio([pair(vid,r,fold,window,mode) for r in refs],3,cfg['neutral_distance_epsilon'])
                    profiles[window,mode]=np.interp(anchors,data[vid]['times'],score)
                    distributions.append(dict(outer_fold=fold,query_video=vid,profile_window_s=window,negative_mode=mode,
                        minimum=float(score.min()),median=float(np.median(score)),maximum=float(score.max()),neutral_frames=neutral,frames=len(score),proposals=len(anchors)))
                metrics_cache={};calibrated={}
                for family,policy,weight in [('profile_only',None,1.),('hybrid_boundary_f1','boundary_f1',.5),('hybrid_interval_iou','interval_iou',.5)]:
                    for window,mode in itertools.product(cfg['profile_windows_s'],cfg['negative_modes']):
                        activity=profiles[window,mode];raw=activity if policy is None else (1-weight)*base_scores[policy]+weight*activity
                        transforms={m:time_rank(anchors,raw,m) for m in cfg['calibration_methods']}
                        calibrated[family,window,mode]=(raw,transforms)
                        curve_stream.write(json.dumps(dict(outer_fold=fold,video_id=vid,family=family,profile_window_s=window,negative_mode=mode,anchors=anchors.tolist(),raw=raw.tolist(),transforms={m:v.tolist() for m,v in transforms.items()}),separators=(',',':'))+'\n')
                for ident,spec in configs.items():
                    if spec['family']=='inherited':
                        policy=spec['base_policy'];resolved=semantic.selected[fold,policy]['configuration']
                        cap=None if resolved['cap_per_min'] is None else math.ceil(item['duration_s']/60*resolved['cap_per_min'])
                        pred=select_weighted_candidates(anchors,base_scores[policy],resolved['spacing_s'],resolved['score_floor'],cap)
                        if folds[vid]==fold:
                            np.testing.assert_array_equal(pred,semantic.expected[policy,vid])
                            controls.append(dict(video_id=vid,fold=fold,inherited_policy=policy,new_config_id=ident,
                                source_config_id=semantic.selected[fold,policy]['config_id'],saved_timestamps_exact=True))
                    else:
                        raw,transforms=calibrated[spec['family'],spec['profile_window_s'],spec['negative_mode']]
                        score=np.where(raw>=spec['raw_score_gate'],transforms[spec['calibration']],0.)
                        cap=None if spec['cap_per_min'] is None else math.ceil(item['duration_s']/60*spec['cap_per_min'])
                        pred=select_positive_candidates(anchors,score,spec['spacing_s'],spec['score_floor'],cap)
                    assert np.all(pred>0) and np.all(pred<item['duration_s']) and set(pred)<=set(anchors)
                    key=tuple(pred)
                    if key not in metrics_cache:metrics_cache[key]=evaluate(pred,item);unique_evaluations+=1
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**metrics_cache[key]);grouped[ident].append(row)
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='activity_fusion_query',outer_fold=fold,video_id=vid,references=len(refs),configs=len(configs),unique_cut_sets=len(metrics_cache))),flush=True)
            training=[]
            for objective in ['boundary_f1','interval_iou']:
                ranking=[]
                for ident,rows in grouped.items():
                    metric=aggregate([r for r in rows if r['fold']!=fold]);value=metric['f1'] if objective=='boundary_f1' else metric['gt_matched_miou_macro_video']
                    ranking.append((value,ident));training.append(dict(objective=objective,config_id=ident,**metric))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                cv.extend(dict(objective=objective,**r) for r in held)
                for family in families:
                    value,ident=max((value,ident) for value,ident in ranking if configs[ident]['family']==family);held=[r for r in grouped[ident] if r['fold']==fold]
                    policy=family+'/'+objective
                    family_selected.append(dict(policy=policy,variant=family,objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)))
                    family_cv.extend(dict(policy=policy,variant=family,objective=objective,**r) for r in held)
            table(out/f'outer_fold_{fold}_selection_scores.csv',training)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);dump(out/'reference_pools.json',references);table(out/'score_distributions.csv',distributions)
    summary=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',summary)
    grouped=defaultdict(list)
    for row in validation_rows:grouped[row['config_id']].append(row)
    table(out/'per_video_scores.csv',validation_rows);table(out/'all_cohort_development_scores.csv',[dict(config_id=ident,**configs[ident],**aggregate(rows)) for ident,rows in grouped.items()])
    assert len(controls)==64;dump(out/'producer_inherited_control_checks.json',dict(status='passed',selected_arrays=64,checks=controls,scope='Producer reconstruction only;independent control verification still required.'))
    condition=out/'family_conditions';condition.mkdir();dump(condition/'protocol.json',protocol)
    table(condition/'crossfit_per_video_scores.csv',family_cv);dump(condition/'selected_by_fold.json',family_selected)
    dump(condition/'summary.json',[dict(policy=policy,**aggregate([r for r in family_cv if r['policy']==policy])) for policy in sorted({r['policy'] for r in family_cv})])
    wanted={(r['config_id'],r['video_id']) for r in family_cv};found={}
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as source:
        for line in source:
            row=json.loads(line);key=row['config_id'],row['video_id']
            if key in wanted:assert key not in found;found[key]=row['times_s']
    assert set(found)==wanted and len(family_cv)==192
    with gzip.open(condition/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as target:
        for row in family_cv:target.write(json.dumps(dict(policy=row['policy'],config_id=row['config_id'],video_id=row['video_id'],times_s=found[row['config_id'],row['video_id']]),separators=(',',':'))+'\n')
    dump(condition/'receipt.json',dict(status='passed',source_run=run_name,source_prediction_sha256=sha(out/'predictions.jsonl.gz'),
        family_configurations={family:sum(s['family']==family for s in configs.values()) for family in families},selected_rows=192,
        scope='Saved restrictions,not new experiments. All three new families have576 settings;old controls have inherited grids.',model_calls=0,paid_calls=0))
    dump(out/'failures.json',[])
    validation=dict(status='passed',videos=32,configurations=len(configs),conditions=len(validation_rows),outer_query_evaluations=128*len(configs),unique_cut_set_evaluations=unique_evaluations,
        inherited_control_arrays=64,activity_banks=512,reference_pools=128,elapsed_seconds=time.perf_counter()-start,
        execution_source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],dependencies_unchanged=all(sha(HERE/name)==digest for name,digest in protocol['dependencies'].items()),
        configuration_unchanged=sha(cfg_path)==protocol['config_sha256'],labels_unchanged=all(sha(ROOT/item['label'])==item['label_sha256'] for item in items),
        model_calls=0,paid_calls=0,new_model_forwards=0,new_flow_frames=0)
    assert len(validation_rows)==55360 and all(validation[key] for key in ['execution_source_unchanged','dependencies_unchanged','configuration_unchanged','labels_unchanged'])
    dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=summary)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);args=parser.parse_args();folder=HERE/'runs'/args.run_id;existed=folder.exists()
    try:main(args.run_id)
    except Exception as error:
        if not existed and folder.exists():dump(folder/'execution_failure.json',dict(status='failed_partial_run_preserved',exception_type=type(error).__name__,message=str(error),model_calls=0,paid_calls=0))
        raise
