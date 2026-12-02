"""실행 후 데이터 지원과 레시피 구조를 점검한다. 의미 근거 플래그를 사람 정답으로 바꾸지 않는다."""
import argparse,json,collections,re
from pathlib import Path
from core import save,FIELDS
HERE=Path(__file__).parent

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='v4');args=ap.parse_args();root=HERE/'runs'/args.run/'pod'/'out';refs=json.loads((HERE/'train_targets.json').read_text())['clips'];rows=json.loads((root/'s3_rows.json').read_text());train={};nrows=visible=states=0
 for clip,ref in refs.items():
  rr=sorted(rows[clip],key=lambda x:x['t']);expected=list(range(0,ref['n'],3));assert [r['t'] for r in rr]==expected,(clip,'missing or duplicated timestamps')
  assert all(all(isinstance(r.get(k),str) for k in FIELDS) for r in rr),(clip,'invalid fields')
  train[clip]={'n':ref['n'],'rows':len(rr),'observed':sum(r['visibility']=='observed' for r in rr),'state_nonempty':sum(bool(r['state']) for r in rr)};nrows+=len(rr);visible+=train[clip]['observed'];states+=train[clip]['state_nonempty']
 examples=json.loads((root/'training_examples.json').read_text());fallback=sum(x['answer']['first_step']=='No clear food action observed' for x in examples);mapping=[m for x in examples for m in x['teacher_mapping']];hist=collections.Counter(m['quantization_error_s'] for m in mapping);same_time=sum(len(x['teacher_mapping'])-len(x['answer']['boundaries']) for x in examples)
 out={'human_reviewed':False,'train_clips':len(train),'train_frames':nrows,'observed_frames':visible,'state_nonempty':states,'state_nonempty_fraction':states/nrows,'per_clip':train,'training_cores':len(examples),'target_first_step_no_clear_action':fallback,'teacher_time_mapping_count':len(mapping),'quantization_error_histogram':dict(hist),'mapped_boundaries_absorbed_or_merged':same_time,'max_training_tokens':max(x['tokens'] for x in examples),'warnings':['입력에 상태가 없으면 S4 문장으로 복구된 상태 사실을 보장할 수 없다.','시간 범위가 끝까지 이어지는 것은 의미상 후반을 잘 설명했다는 증거가 아니다.','교사 경계의 시간 근접은 시각적 지원이나 사람 검수 정답을 보장하지 않는다.']}
 result=json.loads((HERE/'result.json').read_text());dev=json.loads((HERE/'dev_inputs.json').read_text())['clips'];out['recipe_flags']={}
 for arm in ['base',result['chosen']]:
  out['recipe_flags'][arm]={}
  for clip,d in dev.items():
   recipe=json.loads((root/'recipes'/arm/(clip+'.json')).read_text());steps=recipe['steps'];flags=[{'kind':'format_failure','detail':recipe['failure']}] if recipe.get('failed') else [];all_words=set(re.findall('[a-z]+',' '.join(str(r.get(k,'')) for r in d['rows'] for k in FIELDS).lower()));extra=[]
   for step in steps:
    if step['end']-step['start']>max(240,d['n']*.4):flags.append({'kind':'long_phase_requires_review','start':step['start'],'end':step['end']})
    if step['source']=='core_first' and step['start']>0:flags.append({'kind':'core_seam_as_boundary','start':step['start']})
    words=set(re.findall('[a-z]+',step['step'].lower()));unsupported=sorted(words-all_words-{'the','a','an','and','or','in','on','to','with','into','from','of','for','until','no','clear','food','action','observed','prepare','ingredients','continue','mixture','mixing','cooking','add','adding','stirring','cutting','transfer','transferring','pouring','place','placing','mix','cut','stir','cook','serve','then','as','needed'})
    if unsupported:extra.append({'start':step['start'],'words_not_literal_in_input':unsupported})
   out['recipe_flags'][arm][clip]={'flags':flags,'wording_review_candidates':extra,'wording_candidates_are_not_proven_hallucinations':True,'steps':len(steps)}
 save(HERE/'dataset_audit.json',out);print(json.dumps({k:out[k] for k in ['train_clips','train_frames','training_cores','state_nonempty_fraction','target_first_step_no_clear_action','max_training_tokens']}))
if __name__=='__main__':main()
