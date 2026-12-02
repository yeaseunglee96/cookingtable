"""S3 관측으로 S4 전용 언어 LoRA를 학습한다. 입력을 자르지 않는다."""
import os,json,time,random,math
from pathlib import Path
import torch
from transformers import AutoTokenizer,Qwen3_5ForConditionalGeneration
from peft import PeftModel
from core import chunks,prompt,target,save,pack_tokens
def main():
 HERE=Path(__file__).parent;ROOT=Path(os.environ['S4_ROOT']);out=ROOT/'out';refs=json.loads((HERE/'train_targets.json').read_text())['clips'];rows=json.loads((out/'s3_rows.json').read_text())
 tok=AutoTokenizer.from_pretrained('Qwen/Qwen3.5-2B',revision='15852e8c16360a2fea060d615a32b45270f8a8fc',local_files_only=True);examples=[];audit=[]
 for clip,ref in refs.items():
  rr=sorted(rows[clip],key=lambda r:r['t'])
  for c in list(chunks(rr,ref['n']))+list(chunks(rr,ref['n'],offset=120)):
   ans,a=target(c,ref,rr);example=pack_tokens(tok,prompt(c),ans);full=example['ids']
   if len(full)>4096:raise ValueError('Overlong training example; not truncated')
   examples.append(example);audit.append({'clip':clip,'core':c['start'],'prompt':prompt(c),'answer':ans,'teacher_mapping':a,'tokens':len(full),'mask_mode':'exact generation prefix + answer tokens + EOS'})
 save(out/'training_examples.json',audit)
 torch.manual_seed(0);base=Qwen3_5ForConditionalGeneration.from_pretrained('Qwen/Qwen3.5-2B',revision='15852e8c16360a2fea060d615a32b45270f8a8fc',local_files_only=True,dtype=torch.bfloat16,device_map='cuda');base.config.use_cache=False
 base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False});base.enable_input_require_grads()
 model=PeftModel.from_pretrained(base,'/workspace/s4train497/20261106_v5/out/train/ckpt_ep2',is_trainable=True)
 model.train();params=[p for p in model.parameters() if p.requires_grad];opt=torch.optim.AdamW(params,lr=5e-5);started=time.monotonic();report={'examples':len(examples),'epochs_done':0,'log':[],'human_reviewed':False,'s3_adapter_applied_to_s4':False,'initial_s4_adapter':'s4train497/20261106_v5/out/train/ckpt_ep2','target':'salient observed facts, shifted-core augmentation, 60s left context'};torch.cuda.reset_peak_memory_stats();step=0
 for ep in range(2):
  order=list(range(len(examples)));random.Random(ep).shuffle(order);opt.zero_grad(set_to_none=True)
  for i,index in enumerate(order):
   e=examples[index];ids=torch.tensor([e['ids']],device='cuda');labels=ids.clone();labels[:,:e['prefix']]=-100
   # 마지막 나머지도 실제 누적 개수로 나눈다.
   denom=min(4,len(order)-(i//4)*4);loss=model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels).loss; (loss/denom).backward()
   if (i+1)%4==0 or i+1==len(order):
    torch.nn.utils.clip_grad_norm_(params,1);opt.step();opt.zero_grad(set_to_none=True);step+=1
    report['log'].append({'epoch':ep+1,'step':step,'loss':float(loss),'elapsed_s':round(time.monotonic()-started)});save(out/'progress.json',dict(stage='train',**report['log'][-1]))
   if time.monotonic()-started>1500:raise TimeoutError('Training exceeded registered 25min; no partial epoch promoted')
  ckpt=out/'train'/f'ckpt_ep{ep+1}';model.save_pretrained(ckpt);torch.save(opt.state_dict(),ckpt/'optimizer.pt');report['epochs_done']=ep+1;report['train_s']=time.monotonic()-started;report['peak_vram_gib']=torch.cuda.max_memory_allocated()/2**30;save(out/'train_report.json',report)

if __name__=='__main__':main()
