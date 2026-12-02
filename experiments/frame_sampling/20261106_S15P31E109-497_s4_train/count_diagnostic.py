"""선택 후 경계 수 효과를 살피는 사후 진단. 모델·체크포인트 선택은 바꾸지 않는다."""
import json,random,statistics
from pathlib import Path
from score import metric,summarize
HERE=Path(__file__).parent

def main():
 result=json.loads((HERE/'result.json').read_text());inputs=json.loads((HERE/'dev_inputs.json').read_text())['clips'];refs=json.loads((HERE/'eval_references.json').read_text())['clips'];root=HERE/'runs'/result['run']/'pod/out';out={'scope':'사후 경계수 일치 진단; 모델 선택과 학습에 사용하지 않음','seed':497,'random_repetitions':1000,'folds':{}}
 for fold,clips in [('selection6',result['selection6']),('confirmation4',result['confirmation4_previously_exposed'])]:
  uniform=[];subsample=[];draws=[];rng=random.Random(497);cache={}
  for c in clips:
   rec=json.loads((root/'recipes'/result['chosen']/(c+'.json')).read_text());k=len(rec['steps'])-1;n=inputs[c]['n'];ts=[r['t'] for r in inputs[c]['rows'] if r['t']>0];cache[c]=(k,ts);chosen=[min(ts,key=lambda t:abs(t-(i+1)*n/(k+1))) for i in range(k)];assert len(set(chosen))==k;uniform.append(metric([x-.5 for x in chosen],refs[c]['boundaries'],5));base=json.loads((root/'recipes/base'/(c+'.json')).read_text());b=[s['start']-.5 for s in base['steps'][1:]];indices=[round((i+1)*(len(b)+1)/(k+1))-1 for i in range(k)];assert len(set(indices))==k;subsample.append(metric([b[i] for i in indices],refs[c]['boundaries'],5))
  for _ in range(1000):draws.append(statistics.mean(metric([x-.5 for x in rng.sample(cache[c][1],cache[c][0])],refs[c]['boundaries'],5)['f1'] for c in clips))
  draws.sort();out['folds'][fold]={'uniform_same_count_macro':summarize(uniform),'base_even_subsample_same_count_macro':summarize(subsample),'random_same_count_macro_f1_mean':statistics.mean(draws),'random_macro_f1_empirical95':[draws[24],draws[974]],'chosen_lora_macro_f1':result['records'][result['chosen']][fold]['macro']['5']['f1']}
 (HERE/'count_matched_diagnostic.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 print(json.dumps(out['folds'],ensure_ascii=False))
if __name__=='__main__':main()
