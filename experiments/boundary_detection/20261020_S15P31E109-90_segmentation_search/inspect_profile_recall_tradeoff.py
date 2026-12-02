"""Post-hoc unambiguous recovered/lost GT cases;no new detector or tuning."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump
from compare_runs import read_run
from analyze_run import make_strip


def main(run,reference,candidate):
    root=HERE/'runs'/run;source=root/'family_conditions';protocol,items,oldrows,oldpred=read_run(source,reference);_,_,newrows,newpred=read_run(source,candidate)
    assert json.loads((root/'profile_membership_validation.json').read_text())['status']=='passed'
    oldids={r['video_id']:r['config_id'] for r in oldrows if r['objective']=='boundary_f1'};newids={r['video_id']:r['config_id'] for r in newrows if r['objective']=='boundary_f1'}
    normalize=lambda text:' '.join(text.lower().split());frequencies=Counter(normalize(s['label']) for i in items.values() for s in i['segments']);losses=[];gains=[]
    for vid,item in items.items():
        truth=np.asarray([b['time_s'] for b in item['boundaries']]);before=np.asarray(oldpred[oldids[vid],vid]);after=np.asarray(newpred[newids[vid],vid]);density=len(truth)/(item['duration_s']/60)
        for name,first,second,destination in [('lost_after_candidate',before,after,losses),('gained_after_candidate',after,before,gains)]:
            for index,boundary in enumerate(item['boundaries']):
                time=boundary['time_s'];near=first[abs(first-time)<=1+1e-9]
                private=[float(t) for t in near if np.count_nonzero(abs(truth-t)<=1+1e-9)==1]
                if not private or np.any(abs(second-time)<=1+1e-9):continue
                previous=min(private,key=lambda t:(abs(t-time),t));nearest=float(second[np.argmin(abs(second-time))]) if len(second) else None
                destination.append(dict(kind=name,video_id=vid,reference_index=index,reference_time_s=time,raw_label=boundary['raw_label'],
                    exact_string_frequency=frequencies[normalize(boundary['raw_label'])],human_boundaries_per_min=density,private_matching_prediction_s=previous,
                    other_nearest_prediction_s=nearest,other_nearest_distance_s=None if nearest is None else abs(nearest-time),
                    reference_predictions_nearby_s=before[abs(before-time)<=10].tolist(),candidate_predictions_nearby_s=after[abs(after-time)<=10].tolist(),
                    reference_config_id=oldids[vid],candidate_config_id=newids[vid]))
    distance=lambda row:math.inf if row['other_nearest_distance_s'] is None else row['other_nearest_distance_s']
    chosen=[]
    dense=[r for r in losses if r['human_boundaries_per_min']>=4]
    if dense:chosen.append(dict(selection='closest_outside_tolerance_dense_loss',**min(dense,key=lambda r:(distance(r),r['video_id'],r['reference_time_s']))))
    rare=[r for r in losses if r['exact_string_frequency']==1 and (r['video_id'],r['reference_index']) not in {(q['video_id'],q['reference_index']) for q in chosen}]
    if rare:chosen.append(dict(selection='farthest_singleton_loss',**min(rare,key=lambda r:(-distance(r),r['video_id'],r['reference_time_s']))))
    if gains:chosen.append(dict(selection='first_unambiguous_gain_by_video_time',**min(gains,key=lambda r:(r['video_id'],r['reference_time_s']))))
    assert chosen;out=root/'recall_tradeoff_cases';out.mkdir(exist_ok=False);targets=0
    for index,row in enumerate(chosen):
        item=items[row['video_id']];assert sha(ROOT/item['label'])==item['label_sha256'] and sha(ROOT/item['video'])==item['video_sha256']
        image=out/f'case_{index+1}_{row["video_id"]}.jpg';frames=make_strip(ROOT/item['video'],row['reference_time_s'],image,row['raw_label'],duration=item['duration_s'])
        targets+=len(frames);row.update(image=image.name,image_sha256=sha(image),nominal_frame_targets_s=frames,source_video_sha256=item['video_sha256'],status='agent_sampled_frame_review_pending_not_human_reviewed')
    dump(out/'cases.json',chosen)
    dump(out/'receipt.json',dict(status='posthoc_tradeoff_cases_extracted',reference_variant=reference,candidate_variant=candidate,unambiguous_losses_available=len(losses),unambiguous_gains_available=len(gains),selected_cases=len(chosen),returned_frame_targets=targets,
        selection_rules=['nearest dense loss just outside1-second tolerance','farthest exact-string singleton loss','first isolated gain by video/time'],
        source_hashes={name:sha(root/name) for name in ['protocol.json','profile_membership_validation.json','family_conditions/crossfit_per_video_scores.csv','family_conditions/predictions.jsonl.gz']},
        generator_sha256=sha(Path(__file__)),helpers_sha256={name:sha(HERE/name) for name in ['compare_runs.py','analyze_run.py']},
        scope='Post-hoc case selection only. A private prediction can match only this GT,so its source match is guaranteed;the other policy has no prediction within tolerance. Selected extremes are not representative error rates or a complete TP difference decomposition. No new decoding of segmentation or tuning,no new model/human labels.',model_calls=0,paid_calls=0))
    print(json.dumps(dict(selected_cases=len(chosen),unambiguous_losses=len(losses),unambiguous_gains=len(gains))),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');parser.add_argument('--reference',required=True);parser.add_argument('--candidate',required=True);args=parser.parse_args();main(args.run,args.reference,args.candidate)
