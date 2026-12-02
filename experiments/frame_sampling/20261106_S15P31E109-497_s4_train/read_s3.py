"""고정 S3 어댑터로 학습36 영상만 판독. 교사 행은 입력하지 않는다."""
import json,os,time,re
from pathlib import Path
from PIL import Image
from core import save
from vllm import LLM,SamplingParams
from vllm.lora.request import LoRARequest
def main():
 ROOT=Path(os.environ['S4_ROOT']);HERE=Path(__file__).parent;out=ROOT/'out'
 windows=json.loads((HERE/'s3_windows.json').read_text())['windows']
 frames=Path('/root/day8_frames')
 missing=[str(frames/w['clip']/f'{t:05d}.jpg') for w in windows for t in w['ts'] if not (frames/w['clip']/f'{t:05d}.jpg').exists()]
 if missing:save(out/'missing_frames.json',missing);raise ValueError('Missing training frames')
 llm=LLM(model='Qwen/Qwen3.5-2B',revision='15852e8c16360a2fea060d615a32b45270f8a8fc',max_model_len=4096,limit_mm_per_prompt={'image':8},gpu_memory_utilization=.82,max_num_seqs=16,kv_cache_memory_bytes=2*1024**3,enable_lora=True,max_lora_rank=16,max_loras=1,seed=0,enforce_eager=True)
 adapter=LoRARequest('s3_ep2',1,'/workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2')
 results={};failures=[];started=time.monotonic()
 for offset in range(0,len(windows),16):
  batch=windows[offset:offset+16];msgs=[]
  for w in batch:
   images=[]
   for t in w['ts']:
    with Image.open(frames/w['clip']/f'{t:05d}.jpg') as im:
     im=im.convert('RGB');images.append(im.resize((448,round(im.height*448/im.width/2)*2)))
   text=(HERE/'prompt_read.txt').read_text().replace('{EVERY}','3').replace('{LAYOUT}','\n'.join(f'Image {i+1}: second {t}' for i,t in enumerate(w['ts'])))
   msgs.append([{'role':'user','content':[{'type':'image_pil','image_pil':i} for i in images]+[{'type':'text','text':text}]}])
  outputs=llm.chat(msgs,SamplingParams(temperature=0,max_tokens=1024),lora_request=adapter,chat_template_kwargs={'enable_thinking':False},use_tqdm=False)
  for j,(w,o) in enumerate(zip(batch,outputs)):
   raw=o.outputs[0].text;save(out/'s3_raw'/f'{offset+j:04d}.json',{'window':w,'raw':raw,'input_tokens':len(o.prompt_token_ids),'output_tokens':len(o.outputs[0].token_ids),'finish_reason':o.outputs[0].finish_reason})
   valid=False
   for attempt in range(2):
    try:
     rows=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip()))['frames'];ids=[r['id'] for r in rows]
     assert all(type(i) is int for i in ids)
     if sorted(ids)==list(range(len(w['ts']))):rows=[dict(r,id=r['id']+1) for r in rows]
     assert len(rows)==len(w['ts']) and sorted(r['id'] for r in rows)==list(range(1,len(w['ts'])+1))
     assert all(r.get('visibility') in ['observed','uncertain','not_visible'] for r in rows)
     results.setdefault(w['clip'],[]).extend(dict(r,t=w['ts'][r['id']-1]) for r in rows);valid=True;break
    except (ValueError,KeyError,AssertionError,TypeError):
     if attempt==0:
      retry=llm.chat([msgs[j]],SamplingParams(temperature=0,max_tokens=1536),lora_request=adapter,chat_template_kwargs={'enable_thinking':False},use_tqdm=False)[0]
      raw=retry.outputs[0].text;save(out/'s3_raw'/f'{offset+j:04d}_retry1.json',{'window':w,'raw':raw,'input_tokens':len(retry.prompt_token_ids),'output_tokens':len(retry.outputs[0].token_ids),'finish_reason':retry.outputs[0].finish_reason,'retry':1})
   if not valid:failures.append(offset+j)
  save(out/'progress.json',{'stage':'s3','windows_done':offset+len(batch),'windows_total':len(windows),'failures':len(failures),'elapsed_s':round(time.monotonic()-started)})
 save(out/'s3_rows.json',results);save(out/'s3_failures.json',failures)
 if failures:raise ValueError('Failed S3 windows: stop before training to avoid selective omissions')

if __name__=='__main__':main()
