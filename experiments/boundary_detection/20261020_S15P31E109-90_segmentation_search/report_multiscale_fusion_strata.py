"""W60 density metrics and exact-string frequency assignment bounds at fixed1s."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import time
from search import HERE, ROOT, sha, dump, table, aggregate, match
from compare_runs import read_run
from frequency_assignment_bounds import assignment_bounds


def main(run):
    root=HERE/'runs'/run;out=root/'strata';out.mkdir(exist_ok=False);start=time.perf_counter()
    assert json.loads((root/'multiscale_fusion_prediction_validation.json').read_text())['status']=='passed'
    assert json.loads((root/'selection_consistency_validation.json').read_text())['status']=='passed'
    protocol=json.loads((root/'protocol.json').read_text());variants=sorted(json.loads((root/'family_conditions/receipt.json').read_text())['family_configurations'])
    sources=[('automatic',root,None)]+[(v,root/'family_conditions',v) for v in variants]+[('frozen_joint75',HERE/'runs'/protocol['content_features']['frozen_score_inputs']['frozen_policy_run'],None)]
    norm=lambda s:' '.join(s.lower().split());density=[];frequency=[];witnesses=[];inputs={};checked=0
    for name,folder,variant in sources:
        current,items,rows,predictions=read_run(folder,variant)
        assert current['inputs']==protocol['inputs'] and current['fold_by_video']==protocol['fold_by_video']
        counts=Counter(norm(s['label']) for item in items.values() for s in item['segments']);assert sum(counts.values())==451
        inputs[name]={n:sha(folder/n) for n in ['protocol.json','crossfit_per_video_scores.csv','selected_by_fold.json','predictions.jsonl.gz']}
        for objective in ['boundary_f1','interval_iou']:
            buckets=defaultdict(list)
            for row in [r for r in rows if r['objective']==objective]:
                item=items[row['video_id']];pred=predictions[row['config_id'],row['video_id']];refs=item['boundaries'];truth=[r['time_s'] for r in refs]
                pairs,_=match(pred,truth,1);nominal={g for g,_ in pairs};assert len(pairs)==row['tp'] and len(pred)==row['n_pred'] and len(refs)==row['n_ref'];checked+=1
                per_min=len(refs)/(item['duration_s']/60);bucket='under_2_per_min' if per_min<2 else '2_to_4_per_min' if per_min<4 else 'at_least_4_per_min';buckets[bucket].append(row)
                freq=['singleton' if counts[norm(b['raw_label'])]==1 else '2_to_4' if counts[norm(b['raw_label'])]<5 else 'at_least_5' for b in refs]
                edges=[(p,g) for p,t in enumerate(pred) for g,r in enumerate(truth) if abs(t-r)<=1+1e-9]
                for bucket in ['singleton','2_to_4','at_least_5']:
                    targets={g for g,b in enumerate(freq) if b==bucket};bound=assignment_bounds(len(pred),len(refs),edges,targets)
                    point=len(nominal&targets);assert bound['tp']==len(pairs) and bound['minimum_hits']<=point<=bound['maximum_hits']
                    record=dict(policy=name,objective=objective,video_id=row['video_id'],bucket=bucket,n_ref=len(targets),
                        nominal_hits=point,minimum_hits=bound['minimum_hits'],maximum_hits=bound['maximum_hits'])
                    frequency.append(record)
                    if bound['minimum_hits']!=bound['maximum_hits']:
                        witnesses.append(dict(**record,prediction_times=pred,reference_times=truth,target_indices=sorted(targets),
                            minimum_witness=bound['minimum_witness'],maximum_witness=bound['maximum_witness']))
            for bucket,values in sorted(buckets.items()):
                metric=aggregate(values);density.append(dict(policy=name,objective=objective,bucket=bucket,**metric))
    assert checked==6848 and len(frequency)==20544 and len(density)==642
    freq_summary=[]
    for name,_,_ in sources:
        for objective in ['boundary_f1','interval_iou']:
            for bucket in ['singleton','2_to_4','at_least_5']:
                rows=[r for r in frequency if r['policy']==name and r['objective']==objective and r['bucket']==bucket];assert len(rows)==32
                sums={k:sum(r[k] for r in rows) for k in ['n_ref','nominal_hits','minimum_hits','maximum_hits']}
                assert sums['n_ref']=={'singleton':107,'2_to_4':102,'at_least_5':210}[bucket]
                freq_summary.append(dict(policy=name,objective=objective,bucket=bucket,**sums,
                    recall=sums['nominal_hits']/sums['n_ref'],minimum_recall=sums['minimum_hits']/sums['n_ref'],maximum_recall=sums['maximum_hits']/sums['n_ref']))
    assert len(freq_summary)==642
    assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in protocol['inputs'])
    table(out/'density.csv',density);table(out/'frequency_per_video.csv',frequency);table(out/'frequency_summary.csv',freq_summary);dump(out/'ambiguous_assignment_witnesses.json',witnesses)
    lines=['# W60 density and exact-string frequency diagnostics','',
        'Same selected predictions and fixed +/-1s matching. Frequency is normalized exact human label text across451 segments,not a merged semantic taxonomy. Frequency slices report recall only: unmatched predictions have no action class,so class precision/F1 cannot be inferred.',
        'Frequency hit ranges optimize each bucket separately over all maximum-TP one-to-one matchings. They are assignment-sensitivity bounds,not confidence intervals;bucket upper bounds cannot be added. No detector rerun or relabeling.', '',
        '| F1-selected policy | Human boundaries/min | P | R | F1 | Macro-video F1 | Same-policy interval IoU |','|---|---|---:|---:|---:|---:|---:|']
    for r in density:
        if r['objective']=='boundary_f1':lines.append(f"| {r['policy']} | {r['bucket']} | {100*r['precision']:.2f}% | {100*r['recall']:.2f}% | {100*r['f1']:.2f}% | {100*r['f1_macro_video']:.2f}% | {100*r['gt_matched_miou_macro_video']:.2f}% |")
    lines+=['','| F1-selected policy | Label frequency | Nominal hits | Range over maximum-TP matchings | References |','|---|---|---:|---:|---:|']
    for r in freq_summary:
        if r['objective']=='boundary_f1':lines.append(f"| {r['policy']} | {r['bucket']} | {r['nominal_hits']} | {r['minimum_hits']} to {r['maximum_hits']} | {r['n_ref']} |")
    lines+=['','All214 selected objective/policy combinations are retained in CSV. Same-cohort repeated development exposure limits generalization claims. Density/frequency summaries do not replace original-frame error review.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    source_names=['report_multiscale_fusion_strata.py','frequency_assignment_bounds.py','compare_runs.py','search.py']
    dump(out/'receipt.json',dict(status='passed',execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source_hashes={n:sha(HERE/n) for n in source_names},input_hashes=inputs,selected_metric_rows_checked=checked,
        density_rows=len(density),frequency_per_video_rows=len(frequency),frequency_summary_rows=len(freq_summary),ambiguous_bucket_rows=len(witnesses),
        outputs={n:sha(out/n) for n in ['density.csv','frequency_per_video.csv','frequency_summary.csv','ambiguous_assignment_witnesses.json','report.md']},
        seconds=time.perf_counter()-start,paid_calls=0,new_model_forwards=0,scope='Descriptive same-cohort strata and exact maximum-cardinality frequency assignment bounds. Not independent final evaluation or new detector performance.'))
    print(json.dumps(dict(status='passed',selected_rows=checked,density_rows=len(density),frequency_rows=len(freq_summary),ambiguous_bucket_rows=len(witnesses))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run');main(parser.parse_args().run)
