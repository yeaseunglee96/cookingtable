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

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',default='v3');a=ap.parse_args();run=HERE/'runs'/a.run/'pod'/'out';refs=json.loads((HERE/'eval_references.json').read_text())['clips'];inputs=json.loads((HERE/'dev_inputs.json').read_text())['clips'];clips=list(inputs);selection=clips[:6];confirmation=clips[6:]
    if not (run/'DONE.json').exists():raise ValueError('Completion manifest absent; no success score')
    records={};checks={};bundle_path=HERE/'runs'/a.run/'calls.jsonl';bundled=[json.loads(line) for line in bundle_path.read_text().splitlines()] if bundle_path.exists() else []
    def evaluate(arm,ids):
        result={}
        for clip in ids:
            recipe=json.loads((run/'recipes'/arm/(clip+'.json')).read_text());steps=recipe['steps'];pred=[s['start']-.5 for s in steps[1:]];ref=refs[clip]['boundaries'];n=inputs[clip]['n'];calls=list((run/'s4_calls'/arm/clip).glob('*.json'))
            if not calls:calls=[x for x in bundled if x['path'].startswith(f's4_calls/{arm}/{clip}/')]
            result[clip]={str(t):metric(pred,ref,t) for t in [2,5]}
            raw=[t-.5 for t in recipe.get('raw_boundary_starts',[x['start'] for x in steps[1:]])];result[clip].update({'raw_'+str(t):metric(raw,ref,t) for t in [2,5]})
            checks.setdefault(arm,{})[clip]={'steps':len(steps),'expected_cores':math.ceil(n/240),'calls':len(calls),'all_cores':len(calls)==math.ceil(n/240) and not recipe.get('failed',False),'coverage_start':steps[0]['start'] if steps else None,'coverage_end':steps[-1]['end'] if steps else None,'merged_seams':recipe['seams_merged'],'core_first_boundaries':[s['start'] for s in steps[1:] if s['source']=='core_first'],'late_boundary_fraction':sum(s['start']>=n/2 for s in steps[1:])/max(1,len(steps)-1),'tail_duration_s':n-steps[-1]['start'] if steps else None,'elapsed_s':recipe['elapsed_s'],'format_failed':recipe.get('failed',False),'raw_contract_valid':recipe.get('raw_contract_valid',True),'normalization':recipe.get('normalization',[]),'fresh_calls':recipe.get('fresh_calls'),'reused_calls':recipe.get('reused_calls')}
        return {'per_clip':result,'macro':{str(t):summarize([v[str(t)] for v in result.values()]) for t in [2,5]},'micro':{str(t):micro([v[str(t)] for v in result.values()]) for t in [2,5]},'raw_macro':{str(t):summarize([v['raw_'+str(t)] for v in result.values()]) for t in [2,5]},'raw_micro':{str(t):micro([v['raw_'+str(t)] for v in result.values()]) for t in [2,5]}}
    for arm in ['base','ep1','ep2']:records[arm]={'selection6':evaluate(arm,selection)}
    chosen=max(['ep1','ep2'],key=lambda arm:(records[arm]['selection6']['macro']['5']['f1'],records[arm]['selection6']['macro']['2']['f1'],arm=='ep1'))
    # 선택 근거를 먼저 저장한다. 확인 세트 점수를 선택 함수에 전달하지 않는다.
    save(HERE/'selection.json',{'chosen':chosen,'selection_clips':selection,'selection_only':{k:v['selection6']['macro'] for k,v in records.items()},'run':a.run})
    for arm in ['base',chosen]:records[arm]['confirmation4']=evaluate(arm,confirmation)
    result={'run':a.run,'chosen':chosen,'selection6':selection,'confirmation4_previously_exposed':confirmation,'independent_final_test':False,'human_reviewed':False,'records':records,'coverage_checks':checks,'reference_type':'Luna AI recipe boundaries; no human consensus','boundary_convention':'start - 0.5; first stage omitted','same_input_sha256':hashlib.sha256((HERE/'dev_inputs.json').read_bytes()).hexdigest(),'confirmation5_delta':records[chosen]['confirmation4']['macro']['5']['f1']-records['base']['confirmation4']['macro']['5']['f1']}
    save(HERE/'result.json',result);print(json.dumps({k:result[k] for k in ['chosen','confirmation5_delta']},ensure_ascii=False))

if __name__=='__main__':main()
