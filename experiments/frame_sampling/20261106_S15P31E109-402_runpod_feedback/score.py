"""모든 모델 실행 후에만 참조를 읽어 개발 선택·확인 자료를 채점한다."""
import argparse
import json
from pathlib import Path
import random
import re

HERE=Path(__file__).resolve().parent


def match(pred, ref, tol):
    p,r=sorted(pred),sorted(ref);i=j=tp=0
    while i<len(p) and j<len(r):
        if p[i]<r[j]-tol:i+=1
        elif r[j]<p[i]-tol:j+=1
        else:tp+=1;i+=1;j+=1
    return tp


def counts(pred,ref,tol):return {'tp':match(pred,ref,tol),'pred':len(pred),'ref':len(ref)}


def metrics(values):
    tp=sum(v['tp'] for v in values);p=sum(v['pred'] for v in values);r=sum(v['ref'] for v in values)
    return {'precision':tp/p if p else 0,'recall':tp/r if r else 0,'f1':2*tp/(p+r) if p+r else 0,
            'tp':tp,'pred':p,'ref':r}


def load_recipe(root,arm,clip):
    """다음 회차 미실행이면 이전 결과를 유지한다. 실패를 개선으로 채우지 않는다."""
    names={'selected_r2':['selected_r2','selected_r1','baseline'],
           'random_r2':['random_r2','random_r1','baseline'],
           'selected_r1':['selected_r1','baseline'],'random_r1':['random_r1','baseline'],'baseline':['baseline']}[arm]
    for actual in names:
        p=root/'recipes'/actual/(clip+'.json')
        if p.exists():return json.loads(p.read_text()),actual
    raise ValueError('No baseline recipe for '+clip)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args()
    root=Path(a.run);inputs=json.loads((HERE/'inputs.json').read_text())['clips']
    if not (root/'DONE.json').exists():raise ValueError('Incomplete run; no final scores')
    refs=json.loads((HERE/'recipe_reference.json').read_text())['clips']
    arms=['baseline','selected_r1','random_r1','selected_r2','random_r2'];clips=list(inputs)
    folds={'selection6':clips[:6],'confirmation4_preexposed':clips[6:],'all10_diagnostic':clips}
    per={};fallbacks={};recipes={}
    for arm in arms:
        per[arm]={};fallbacks[arm]={};recipes[arm]={}
        for c in clips:
            recipe,actual=load_recipe(root,arm,c);fallbacks[arm][c]=actual
            starts=[s['start']-.5 for s in recipe['steps'][1:]]
            per[arm][c]={f'tol{tol}':counts(starts,refs[c]['boundaries'],tol) for tol in [2,5]}
            recipes[arm][c]=recipe
    summary={fold:{arm:{f'tol{tol}':metrics([per[arm][c][f'tol{tol}'] for c in chosen]) for tol in [2,5]} for arm in arms} for fold,chosen in folds.items()}
    best=max(['selected_r1','selected_r2'],key=lambda k:(summary['selection6'][k]['tol5']['f1'],-arms.index(k)))
    base=summary['selection6']['baseline']['tol5'];candidate=summary['selection6'][best]['tol5']
    gate=candidate['f1']-base['f1']>=.03 and candidate['precision']-base['precision']>=-.02
    random_arm=best.replace('selected','random')
    deltas={}
    for fold,chosen in folds.items():
        deltas[fold]={}
        for against in ['baseline',random_arm]:
            rng=random.Random(402);draws=[]
            for _ in range(2000):
                sample=rng.choices(chosen,k=len(chosen))
                x=metrics([per[best][c]['tol5'] for c in sample])['f1']
                y=metrics([per[against][c]['tol5'] for c in sample])['f1'];draws.append(x-y)
            draws.sort();deltas[fold][against]={'delta':summary[fold][best]['tol5']['f1']-summary[fold][against]['tol5']['f1'],
                'bootstrap95':[draws[49],draws[1949]],'groups':'clip bootstrap; source grouping not independently verified'}
    calls=[]
    for p in sorted((root/'calls').glob('*.json')):
        d=json.loads(p.read_text());calls.append({k:d.get(k) for k in ['name','elapsed_s','input_tokens','output_tokens','images','finish_reason']})
    controls=[json.loads(p.read_text()) for p in (root/'controls').glob('*.json')]
    result={'scope':'pre-exposed development; AI references; not human or independent final evaluation',
        'folds':folds,'metrics':summary,'selected_on_selection6':best,'selection_gate_pass':gate,
        'deltas':deltas,'fallback_actual_arms':fallbacks,'per_clip_counts':per,
        'calls':len(calls),'input_tokens':sum(c.get('input_tokens',0) or 0 for c in calls),
        'output_tokens':sum(c.get('output_tokens',0) or 0 for c in calls),
        'call_elapsed_sum_s':sum(c.get('elapsed_s',0) or 0 for c in calls),
        'new_frames_selected':sum(len(x['selected_frames']) for x in controls),
        'new_frames_random':sum(len(x['random_frames']) for x in controls),
        'training_performed':False,'promotion_allowed':False}
    (root/'scores.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['selected_on_selection6','selection_gate_pass','deltas','calls','new_frames_selected','new_frames_random']},ensure_ascii=False))


if __name__=='__main__':main()
