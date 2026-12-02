"""Compare shared outer-training score tables and reconstruct original choices."""
import argparse
import csv
import json
from pathlib import Path
from search import HERE,sha,dump


def scores(path,controls):
    with path.open(encoding='utf-8-sig',newline='') as stream:raw=list(csv.DictReader(stream))
    found={}
    for row in raw:
        if row['config_id'] not in controls:continue
        key=row['objective'],row['config_id'];assert key not in found;found[key]=row
    assert set(found)=={(objective,ident) for objective in ['boundary_f1','interval_iou'] for ident in controls}
    return found


def main(new_name):
    old=HERE/'runs/20261020_wave32_proposal_context32';new=HERE/'runs'/new_name
    assert json.loads((new/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    target=new/'training_control_validation.json';assert not target.exists()
    a=json.loads((old/'protocol.json').read_text(encoding='utf-8'));b=json.loads((new/'protocol.json').read_text(encoding='utf-8'))
    assert a['inputs']==b['inputs'] and a['fold_by_video']==b['fold_by_video']
    controls=json.loads((old/'configurations.json').read_text(encoding='utf-8'))['configs']
    configs=json.loads((new/'configurations.json').read_text(encoding='utf-8'))['configs']
    assert len(controls)==1728 and all(configs.get(key)==value for key,value in controls.items())
    selections={(r['fold'],r['objective']):r for r in json.loads((old/'selected_by_fold.json').read_text(encoding='utf-8'))}
    assert len(selections)==8
    differences=[];checked=0;choices=[];inputs={}
    for fold in range(4):
        name=f'outer_fold_{fold}_selection_scores.csv';before=scores(old/name,controls);after=scores(new/name,controls)
        inputs[name]=dict(before_sha256=sha(old/name),after_sha256=sha(new/name))
        for key,row in before.items():
            other=after[key];checked+=1
            if row!=other:differences.append(dict(fold=fold,objective=key[0],config_id=key[1],before=row,after=other))
        for objective,field in [('boundary_f1','f1'),('interval_iou','gt_matched_miou_macro_video')]:
            value,ident=max((float(row[field]),key[1]) for key,row in after.items() if key[0]==objective)
            previous=selections[fold,objective]
            choices.append(dict(fold=fold,objective=objective,old_choice=previous['config_id'],shared_grid_choice=ident,
                same_choice=ident==previous['config_id'],same_selection_score=value==previous['development_selection_score']))
    assert checked==13824
    transition_exact=None
    condition=new/'descriptor_conditions/selected_by_fold.json'
    if condition.exists():
        subset=[{key:value for key,value in row.items() if key not in ['variant','policy']} for row in json.loads(condition.read_text(encoding='utf-8')) if row['variant']=='transition']
        assert len(subset)==8
        transition_exact=all(row==selections[row['fold'],row['objective']] for row in subset)
    passed=not differences and all(r['same_choice'] and r['same_selection_score'] for r in choices) and transition_exact is not False
    result=dict(status='passed' if passed else 'mismatches_found_preserve_before_attribution',old_run=old.name,new_run=new.name,
        shared_configurations=1728,outer_training_metric_rows_checked=checked,exact_row_mismatches=differences,original_choices_reconstructed=choices,
        transition_restriction_exactly_matches_original_policy=transition_exact,input_hashes=inputs,verifier_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0,
        scope='Exact shared training metric fields and original selection behavior. Does not prove all individual training timestamps;full saved validation-array equality is a separate check.')
    dump(target,result);print(json.dumps({key:value for key,value in result.items() if key not in ['exact_row_mismatches','input_hashes']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('new_run');main(parser.parse_args().new_run)
