"""추론 원문·첫 출력·제한 재독·전체 코어 처리와 실제 토큰을 검증한다."""
import argparse,json,hashlib
from pathlib import Path
from core import chunks,stitch,save
HERE=Path(__file__).parent

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='v2');a=ap.parse_args();p=HERE/'runs'/a.run/'pod/out';assert (p/'DONE.json').exists()
 inputs=json.loads((HERE/'dev_inputs.json').read_text())['clips'];calls=retry=accepted=it=ot=0;checks={};failures=[]
 for arm in ['base','ep1','ep2']:
  checks[arm]={}
  for clip,d in inputs.items():
   cc=list(chunks(d['rows'],d['n']));records=[json.loads((p/'s4_calls'/arm/clip/(str(c['start'])+'.json')).read_text()) for c in cc]
   calls+=len(records)
   for rec in records:
    it+=rec['input_tokens'];ot+=rec['output_tokens']
    if 'feedback' in rec:
     feedback=rec['feedback'];assert feedback['max_attempts']==1;retry+=1;accepted+=int(feedback['accepted']);it+=feedback['retry']['input_tokens'];ot+=feedback['retry']['output_tokens']
     assert 'initial_raw' in rec and 'selected_prompt' in rec
   checks[arm][clip]={'cores':len(cc),'last_observed_time':max(c['times'][-1] for c in cc),'variants':{}}
   for folder,initial in [('recipes_initial',True),('recipes',False)]:
    saved=json.loads((p/folder/arm/(clip+'.json')).read_text())
    if saved.get('failed'):failures.append({'arm':arm,'clip':clip,'variant':folder,'failure':saved['failure']});continue
    parts=[(c,json.loads(rec.get('initial_raw',rec['raw']) if initial else rec['raw'])) for c,rec in zip(cc,records)];rebuilt=stitch(parts,d['n'])
    assert rebuilt['steps']==saved['steps'];assert rebuilt['raw_boundary_starts']==saved['raw_boundary_starts'];assert saved['all_cores_processed'];assert saved['steps'][0]['start']==0 and saved['steps'][-1]['end']==d['n']
    checks[arm][clip]['variants'][folder]={'steps':len(saved['steps']),'raw_contract_valid':saved['raw_contract_valid'],'core_first_boundaries':sum(s.get('source')=='core_first' for s in saved['steps'][1:]),'seams_merged':saved['seams_merged']}
 result={'new_s3_calls':0,'new_s4_initial_calls':calls,'s4_retry_calls':retry,'s4_retry_accepted':accepted,'all_actual_model_calls':calls+retry,'input_tokens':it,'output_tokens':ot,'tokens_are_local_work_not_external_api_bill':True,'failures':failures,'checks':checks,'source_input_sha256':hashlib.sha256((HERE/'dev_inputs.json').read_bytes()).hexdigest(),'human_reviewed':False}
 assert calls==3*sum(len(list(chunks(x['rows'],x['n']))) for x in inputs.values());save(HERE/'dataset_audit.json',result);print(json.dumps({k:v for k,v in result.items() if k not in ['checks','source_input_sha256']},ensure_ascii=False))
if __name__=='__main__':main()
