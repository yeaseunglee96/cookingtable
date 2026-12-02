"""동일 입력의 기본·학습 모델 비교. 원시 출력과 공통 정렬·중복 제거를 구분한다."""
import os,json,time,hashlib
from pathlib import Path
from vllm import LLM,SamplingParams
from vllm.sampling_params import StructuredOutputsParams
from vllm.lora.request import LoRARequest
from core import chunks,prompt,schema,stitch,save

def main():
 ROOT=Path(os.environ['S4_ROOT']);out=ROOT/'out';data=json.loads((Path(__file__).parent/'dev_inputs.json').read_text())['clips'];train_root=Path(os.environ.get('S4_TRAIN_ROOT',str(out/'train')));cached=Path(os.environ['REUSE_S4_CALLS_ROOT']) if os.environ.get('REUSE_S4_CALLS_ROOT') else None;reused=[];failed={}
 llm=LLM(model='Qwen/Qwen3.5-2B',revision='15852e8c16360a2fea060d615a32b45270f8a8fc',max_model_len=6144,limit_mm_per_prompt={'image':0,'video':0},gpu_memory_utilization=.82,max_num_seqs=8,max_num_batched_tokens=4096,enable_flashinfer_autotune=False,kv_cache_memory_bytes=2*1024**3,enable_lora=True,max_lora_rank=16,max_loras=2,seed=0,enforce_eager=True)
 for arm in ['base','ep1','ep2']:
  adapter=None if arm=='base' else LoRARequest(arm,int(arm[-1]),str(train_root/('ckpt_'+arm)))
  for clip,d in data.items():
   cc=list(chunks(d['rows'],d['n']));records={};todo=[];started=time.monotonic()
   for i,c in enumerate(cc):
    f=cached/'s4_calls'/arm/clip/(str(c['start'])+'.json') if cached else None
    if f and f.exists():
     b=f.read_bytes();rec=json.loads(b)
     if rec['prompt']!=prompt(c):raise ValueError('Cached prompt differs')
     records[i]=rec;reused.append({'arm':arm,'clip':clip,'core':c['start'],'sha256':hashlib.sha256(b).hexdigest()})
    else:todo.append(i)
   if todo:
    msgs=[[{'role':'user','content':prompt(cc[i])}] for i in todo];params=[SamplingParams(temperature=0,max_tokens=1200,structured_outputs=StructuredOutputsParams(json=schema(cc[i]))) for i in todo]
    outputs=llm.chat(msgs,params,lora_request=adapter,chat_template_kwargs={'enable_thinking':False},use_tqdm=False)
    for i,o in zip(todo,outputs):records[i]={'core':cc[i]['start'],'prompt':prompt(cc[i]),'raw':o.outputs[0].text,'finish_reason':o.outputs[0].finish_reason,'input_tokens':len(o.prompt_token_ids),'output_tokens':len(o.outputs[0].token_ids)}
   parts=[]
   for i,c in enumerate(cc):save(out/'s4_calls'/arm/clip/(str(c['start'])+'.json'),records[i])
   try:
    for i,c in enumerate(cc):
     if records[i]['finish_reason']=='length':raise ValueError('Output truncated')
     parts.append((c,json.loads(records[i]['raw'])))
    result=stitch(parts,d['n'])
   except (ValueError,json.JSONDecodeError) as e:
    # 형식 실패를 영상 제외나 성공 레시피로 바꾸지 않는다. 전체 비교는 이어 간다.
    failed.setdefault(arm,{})[clip]=str(e);result={'steps':[],'failed':True,'failure':str(e),'all_cores_processed':False,'human_reviewed':False,'seconds':d['n'],'seams_merged':[],'normalization':[],'raw_contract_valid':False,'raw_boundary_starts':[]}
   result.update(clip=clip,arm=arm,elapsed_s=time.monotonic()-started,fresh_calls=len(todo),reused_calls=len(cc)-len(todo));save(out/'recipes'/arm/(clip+'.json'),result);save(out/'progress.json',{'stage':'evaluate','arm':arm,'clip':clip,'format_failed':result.get('failed',False)})
 save(out/'reused_s4_calls.json',{'source':str(cached),'calls':reused})
 save(out/'DONE.json',{'s3_complete':True,'s4_epochs':2,'arms':['base','ep1','ep2'],'clips':len(data),'failed_clips':failed,'new_training_performed':not bool(os.environ.get('S4_TRAIN_ROOT')),'human_reviewed':False,'canonicalization':'all arms sorted by observed time, duplicate times keep first wording; raw failures retained'})
if __name__=='__main__':main()
