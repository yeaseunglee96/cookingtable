"""공유된 개발6편에서만 교차 교사 경계 지표를 진단한다. 후보 선택·모델 호출 없음."""
import json
from pathlib import Path
import random
import re
import hashlib

HERE=Path(__file__).resolve().parent
REPO=next(p for p in HERE.parents if (p/'AGENTS.md').exists())
EXP=REPO/'experiments/frame_sampling/20261105_S15P31E109-435_small_vlm_diag'


def key(row):
    def stem(word):
        for suffix in ['ing','ed','es','s']:
            if word.endswith(suffix) and len(word)>len(suffix)+2:
                word=word[:-len(suffix)]
                if suffix in ['ing','ed'] and len(word)>3 and word[-1]==word[-2] and word[-1] not in 'aeiouls':word=word[:-1]
                break
        return word
    return tuple(' '.join(stem(w) for w in re.sub(r'\s+',' ',str(row.get(k) or '').strip().lower()).split()) for k in ['verb','object'])


def boundaries(rows):
    out=[];previous=None
    for row in sorted(rows,key=lambda r:r['t']):
        if row.get('visibility')=='failed':previous=None;continue
        current=key(row)
        if previous is not None and current!=previous:out.append(row['t']-.5)
        previous=current
    return out


def matched(pred,ref,tol):
    i=j=tp=0;p=sorted(pred);r=sorted(ref)
    while i<len(p) and j<len(r):
        if p[i]<r[j]-tol:i+=1
        elif r[j]<p[i]-tol:j+=1
        else:tp+=1;i+=1;j+=1
    return tp


def metric(tp,p,r):
    return {'precision':tp/p if p else 0,'recall':tp/r if r else 0,'f1':2*tp/(p+r) if p+r else 0,'matched':tp,'pred':p,'ref':r}


def main():
    audit=json.loads((HERE/'audit_result.json').read_text());policy=json.loads((HERE/'eligibility.json').read_text())
    clips=audit['dev10_available'];pol={r['clip']:r for r in policy['records']}
    assert len(clips)==6 and all(pol[c]['evaluation_for_current_lora_allowed'] for c in clips)
    labels={c:json.loads((HERE/'normalized'/(c+'.json')).read_text()) for c in clips}
    predictions={};hashes={}
    for arm,name in [('base','dev_base.jsonl'),('lora','dev_ckpt_ep2.jsonl')]:
        p=EXP/'day9_lora/runs/pod/eval'/name;hashes[name]=hashlib.sha256(p.read_bytes()).hexdigest();by={c:[] for c in clips}
        for line in p.read_text().splitlines():
            row=json.loads(line)
            if row['clip'] in by:by[row['clip']].extend(row['rows'])
        predictions[arm]={c:boundaries(by[c]) for c in clips}
    result={};details=[]
    for masking in ['raw','caution_masked']:
        result[masking]={}
        def allowed(t,c):
            return masking=='raw' or not any(r['start_s']<=t+.5<=r['end_s'] for r in pol[c]['caution_ranges'])
        pools={c:[t-.5 for t in range(1,int(labels[c][-1]['end_s'])) if allowed(t-.5,c)] for c in clips}
        for arm,prediction in predictions.items():
            result[masking][arm]={}
            for tol in [2,5]:
                tp=np=nr=0;random_f1=[]
                refs={c:[r['start_s']-.5 for r in labels[c][1:] if allowed(r['start_s']-.5,c)] for c in clips}
                pp={c:[t for t in prediction[c] if allowed(t,c)] for c in clips}
                for c in clips:tp+=matched(pp[c],refs[c],tol);np+=len(pp[c]);nr+=len(refs[c])
                rng=random.Random(495)
                for _ in range(200):
                    rt=0
                    for c in clips:
                        sample=rng.sample(pools[c],len(pp[c]));rt+=matched(sample,refs[c],tol)
                    random_f1.append(2*rt/(np+nr) if np+nr else 0)
                result[masking][arm][f'tol{tol}']={**metric(tp,np,nr),'same_count_random_mean_f1':sum(random_f1)/len(random_f1)}
    out={'scope':'posthoc cross-teacher diagnostic on six pre-exposed shared development clips; no confirmation/final scoring',
         'clips':clips,'input_hashes':hashes,'metrics':result,'candidate_selection_performed':False,
         'new_model_calls':0,'human_reviewed':False,
         'limitations':['Opus is an unverified AI action-segment reference, not recipe-stage GT.',
             'Model verb/object changes and Opus whole-activity segments have different granularity.',
             'Caution ranges are author uncertainty and job seams; remaining times are not verified.',
             'Strict failed-row reset; common first-visible-second minus0.5 coordinates.',
             'Same-count random control matches boundary count, not semantic correctness.']}
    (HERE/'crosscheck.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
