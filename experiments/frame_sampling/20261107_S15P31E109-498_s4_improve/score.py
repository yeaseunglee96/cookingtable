"""앞6만으로 체크포인트를 고른 뒤 노출 이력이 있는 확인4를 한 번 평가한다."""
import argparse,json,statistics,hashlib,math
from pathlib import Path
from core import save
HERE=Path(__file__).parent

def metric(pred,ref,tolerance):
    a=sorted(pred);b=sorted(ref);i=j=matched=0
    while i<len(a) and j<len(b):
        if abs(a[i]-b[j])<=tolerance:matched+=1;i+=1;j+=1
        elif a[i]<b[j]:i+=1
        else:j+=1
    precision=matched/len(a) if a else float(not b);recall=matched/len(b) if b else float(not a)
    return {'precision':precision,'recall':recall,'f1':2*precision*recall/(precision+recall) if precision+recall else 0,'matched':matched,'predicted':len(a),'reference':len(b)}

def summarize(values):
    return {key:statistics.mean(v[key] for v in values) for key in ['precision','recall','f1']}

def micro(values):
    tp=sum(v['matched'] for v in values);pred=sum(v['predicted'] for v in values);ref=sum(v['reference'] for v in values)
    return {'precision':tp/pred if pred else 0,'recall':tp/ref if ref else 0,'f1':2*tp/(pred+ref) if pred+ref else 0,'matched':tp,'predicted':pred,'reference':ref}

from content_metrics import support

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='v2');a=ap.parse_args();root=HERE/'runs'/a.run/'pod/out';assert (root/'DONE.json').exists()
 refs=json.loads((HERE/'eval_references.json').read_text())['clips'];inputs=json.loads((HERE/'dev_inputs.json').read_text())['clips'];ids=list(inputs);records={}
 def grade(arm,clips,folder):
  per={}
  for clip in clips:
   recipe=json.loads((root/folder/arm/(clip+'.json')).read_text());pred=[s['start']-.5 for s in recipe['steps'][1:]]
   per[clip]={'2':metric(pred,refs[clip]['boundaries'],2),'5':metric(pred,refs[clip]['boundaries'],5),'support':support(recipe,inputs[clip]['rows']),'failed':recipe.get('failed',False),'raw_contract_valid':recipe.get('raw_contract_valid',True),'normalization':recipe.get('normalization',[])}
  return {'per_clip':per,'macro':{str(t):summarize([v[str(t)] for v in per.values()]) for t in [2,5]},'micro':{str(t):micro([v[str(t)] for v in per.values()]) for t in [2,5]},'support_macro':statistics.mean(v['support']['coverage'] for v in per.values()),'support_micro':sum(v['support']['matched'] for v in per.values())/max(1,sum(v['support']['reference'] for v in per.values())),'unsupported_exact_clauses':sum(len(v['support']['unsupported_exact_clauses']) for v in per.values()),'clauses':sum(v['support']['clauses'] for v in per.values())}
 for arm in ['base','ep1','ep2']:records[arm]={'development6_initial':grade(arm,ids[:6],'recipes_initial')}
 baseline=records['base']['development6_initial']['macro']['5']['f1'];eligible=[arm for arm in ['ep1','ep2'] if records[arm]['development6_initial']['macro']['5']['f1']>=baseline-.02]
 chosen=max(['base']+eligible,key=lambda arm:(records[arm]['development6_initial']['support_macro'],records[arm]['development6_initial']['macro']['5']['f1'],arm=='base',arm=='ep1'))
 save(HERE/'selection.json',{'chosen':chosen,'eligible':eligible,'selection_clips':ids[:6],'initial_only':True,'boundary_f1_guard':baseline-.02,'selection_only':{k:v['development6_initial'] for k,v in records.items()},'run':a.run})
 for arm in list(dict.fromkeys(['base',chosen])):
  records[arm]['confirmation4_initial']=grade(arm,ids[6:],'recipes_initial');records[arm]['development6_feedback']=grade(arm,ids[:6],'recipes');records[arm]['confirmation4_feedback']=grade(arm,ids[6:],'recipes')
 result={'run':a.run,'chosen':chosen,'baseline':'previous497 S4 ep2 with same updated context/prompt/schema','human_reviewed':False,'independent_final_test':False,'final18_used':False,'records':records,'same_input_sha256':hashlib.sha256((HERE/'dev_inputs.json').read_bytes()).hexdigest(),'content_score':'exact critical event support against S3, not recipe semantic accuracy','feedback_used_for_selection':False}
 save(HERE/'result.json',result);print(json.dumps({'chosen':chosen,'eligible':eligible,'development6':{k:{'f1':v['development6_initial']['macro']['5']['f1'],'support':v['development6_initial']['support_macro']} for k,v in records.items()}},ensure_ascii=False))
if __name__=='__main__':main()
