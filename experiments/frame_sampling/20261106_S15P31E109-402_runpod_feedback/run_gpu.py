"""기존 S3 LoRA와 기본 2B로 선택적 재판독을 시험한다. 평가 참조는 읽지 않는다."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import time

from core import agree, digest, merge, plan, matched_random_control, validate_issue, compact_observations

HERE = Path(__file__).resolve().parent
MODEL = 'Qwen/Qwen3.5-2B'
REVISION = '15852e8c16360a2fea060d615a32b45270f8a8fc'


def save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1) + '\n')
    tmp.replace(path)


def row_id(row):
    return f"t{int(row['t']):05d}"


def log(rows):
    # 전송 표현만 줄인다. none·짧은 투입·상태·불확실한 관측을 삭제하지 않는다.
    return '\n'.join(','.join(f't{int(t):05d}' for t in g['times'])+'|'+ '|'.join(g['key']) for g in compact_observations(rows))


def group_schema(ids, max_steps=12):
    return {'type':'object','additionalProperties':False,'required':['steps'], 'properties':{
        'steps':{'type':'array','minItems':1,'maxItems':max_steps,'items':{'type':'object','additionalProperties':False,
            'required':['start_id','step','evidence_ids'],'properties':{
                'start_id':{'type':'string','enum':ids},'step':{'type':'string','minLength':1,'maxLength':160},
                'evidence_ids':{'type':'array','minItems':1,'maxItems':2,'items':{'type':'string','enum':ids}}}}}}}


def audit_schema(ids, seconds):
    return {'type':'object','additionalProperties':False,'required':['issues'],'properties':{
        'issues':{'type':'array','maxItems':6,'items':{'type':'object','additionalProperties':False,
            'required':['kind','priority','start','end','evidence_ids','question'],'properties':{
                'kind':{'type':'string','enum':['missing_action','uncertain_boundary','state_conflict','coverage_gap','unsupported_claim']},
                'priority':{'type':'string','enum':['high','medium','low']},
                'start':{'type':'integer','minimum':0,'maximum':seconds-1},
                'end':{'type':'integer','minimum':1,'maximum':seconds},
                'evidence_ids':{'type':'array','minItems':1,'maxItems':8,'items':{'type':'string','enum':ids}},
                'question':{'type':'string'}}}}}}


class Engine:
    def __init__(self, args):
        import torch
        import vllm
        from vllm import LLM
        from vllm.lora.request import LoRARequest
        self.args=args; self.index=0
        self.model=LLM(model=MODEL,revision=REVISION,max_model_len=16384,
            limit_mm_per_prompt={'image':8},gpu_memory_utilization=0.82,
            max_num_seqs=4,kv_cache_memory_bytes=2*1024**3,
            enable_lora=True,max_lora_rank=16,max_loras=1,seed=0)
        self.lora=LoRARequest('s3_ep2',1,str(Path(args.adapter).resolve()))
        save(Path(args.out)/'environment.json',{'model':MODEL,'revision':REVISION,'vllm':vllm.__version__,
             'torch':torch.__version__,'gpu':torch.cuda.get_device_name(),'python':platform.python_version(),
             's3_adapter':digest(json.loads((Path(args.adapter)/'adapter_config.json').read_text())),
             's4_adapter':None,'s4_training_performed':False})

    def ask(self, name, prompt, schema, images=None):
        from vllm import SamplingParams
        from vllm.sampling_params import StructuredOutputsParams
        self.index+=1; started=time.monotonic()
        content=([{'type':'image_pil','image_pil':i} for i in images]+[{'type':'text','text':prompt}]) if images else prompt
        sp=SamplingParams(temperature=0,max_tokens=3072 if not images else 1024,
                          structured_outputs=StructuredOutputsParams(json=schema) if schema else None)
        kw={'chat_template_kwargs':{'enable_thinking':False},'use_tqdm':False}
        if images:kw['lora_request']=self.lora
        o=self.model.chat([[{'role':'user','content':content}]],sp,**kw)[0]
        text=o.outputs[0].text
        try:value=json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip()))
        except json.JSONDecodeError:value=None
        rec={'name':name,'prompt':prompt,'prompt_hash':digest(prompt),'raw':text,'value':value,
             'elapsed_s':time.monotonic()-started,'input_tokens':len(o.prompt_token_ids),
             'output_tokens':len(o.outputs[0].token_ids),'finish_reason':o.outputs[0].finish_reason,
             's3_lora':bool(images),'images':len(images or [])}
        save(Path(self.args.out)/'calls'/f'{self.index:04d}_{name}.json',rec)
        if value is None and schema:raise ValueError('invalid JSON: '+name)
        return value

    def group(self, rows, clip, arm, seconds):
        all_ids=[row_id(r) for r in rows]; proposed=[]
        for start in range(0,seconds,240):
            chunk=[r for r in rows if start<=r['t']<start+240]
            if not chunk:continue
            ids=[row_id(r) for r in chunk]
            prompt=('Group time-ordered observations into useful cooking recipe stages. '
                'Rows are point observations, NOT continuous proof between frames. '
                'Merge repeated handling/stirring in the same cooking phase. Preserve brief ingredient additions. '
                'Do not invent quantities, ingredients, heat settings or doneness. Do not copy every row into a step. '
                'Choose each start_id and evidence_ids from the observed rows. '
                'Return concise English descriptions, normally at most 12 stages in this 4-minute excerpt. '
                'Format: {"steps":[{"start_id":"t00000","step":"...","evidence_ids":["t00000"]}]}. '
                'Identical consecutive observations are compressed but ALL observed IDs are listed; '
                'this does not prove continuous action between samples. '
                'Columns: observed IDs (t + exact second)|verb|object|state|visibility.\n'+log(chunk))
            try:
                value=self.ask(f'{arm}_{clip}_chunk{start}',prompt,group_schema(ids))
            except ValueError:
                # 출력 상한에 걸리면 같은 입력을 무한 반복하지 않고 두 부분으로 나눈다.
                parts=[]
                for half in [chunk[:len(chunk)//2],chunk[len(chunk)//2:]]:
                    half_ids=[row_id(r) for r in half]
                    if not half_ids:continue
                    smaller=prompt[:prompt.index('Columns:')]+'Columns: IDs|verb|object|state|visibility.\n'+log(half)
                    parts.extend(self.ask(f'{arm}_{clip}_split{half[0]["t"]}',smaller,group_schema(half_ids,8))['steps'])
                value={'steps':parts}
            proposed.extend(value['steps'])
        # 구간별 호출 경계를 레시피 경계로 강제하지 않고 전체 문맥에서 다시 묶는다.
        prompt=('Merge these candidate cooking stages into a chronological recipe for ONE video. '
            'Candidates came from separate 4-minute excerpts; excerpt seams are NOT recipe boundaries. '
            'Merge repeated stirring/handling phases; preserve supported ingredient additions. '
            'Use only supplied evidence and start IDs. Do not add unobserved quantities, heat or doneness. '
            'Return {"steps":[{"start_id":"...","step":"...","evidence_ids":["..."]}]}.\n'
            +json.dumps(proposed,ensure_ascii=False))
        candidate_ids=sorted({s['start_id'] for s in proposed}|{i for s in proposed for i in s['evidence_ids']})
        value=self.ask(f'{arm}_{clip}_global',prompt,group_schema(candidate_ids,24))
        by_id={row_id(r):r for r in rows}; seen=set(); steps=[]
        for s in value['steps']:
            if s['start_id'] in seen or not set(s['evidence_ids'])<=set(all_ids):
                raise ValueError('Invalid grouping provenance')
            seen.add(s['start_id']);steps.append(dict(s,start=by_id[s['start_id']]['t']))
        steps.sort(key=lambda s:s['start'])
        result={'clip':clip,'arm':arm,'seconds':seconds,'steps':steps,'rows':len(rows),
                'boundary_convention':'start second - 0.5; first stage excluded',
                'human_reviewed':False,'s4_model':MODEL,'s4_training_performed':False}
        save(Path(self.args.out)/'recipes'/arm/(clip+'.json'),result)
        return steps

    def audit(self, rows, steps, clip, arm, seconds):
        issues=[[],[]]
        for start in range(0,seconds,240):
            chunk=[r for r in rows if start<=r['t']<start+240]
            if not chunk:continue
            ids=[row_id(r) for r in chunk]
            prompt=('Audit a cooking observation log against its proposed recipe. Request another look ONLY '
                'when observations are insufficient or conflict with a claimed stage. Recipe plausibility alone '
                'does not prove a missing action. Each issue must cite supplied evidence IDs and a bounded '
                'time interval. A long pause is not automatically an error. Return no issues if no specific '
                'new visual question can be asked. Do NOT resolve an issue or move a boundary just because '
                'all visible frames show the later stage. We need evidence of both states. '
                'Return {"issues":[{"kind":"coverage_gap","priority":"high","start":1,"end":3,'
                '"evidence_ids":["..."],"question":"..."}]}.\nOBSERVATIONS:\n'+log(chunk)
                +'\nPROPOSED RECIPE:\n'+json.dumps(steps,ensure_ascii=False))
            for repeat in range(2):
                v=self.ask(f'{arm}_{clip}_audit{start}_r{repeat}',prompt,audit_schema(ids,seconds))
                issues[repeat].extend(i for i in v['issues'] if validate_issue(i,seconds,ids)
                                      and start<=i['start']<i['end']<=min(seconds,start+240))
        selected=agree(*issues)
        save(Path(self.args.out)/'audits'/arm/(clip+'.json'),{'repeat_issues':issues,'agreed':selected,
             'agreement_is_not_independent_accuracy':True})
        return selected

    def read(self, clip, times, arm):
        from PIL import Image
        out=[]
        for offset in range(0,len(times),8):
            ts=times[offset:offset+8];images=[]
            for t in ts:
                with Image.open(Path(self.args.frames)/clip/f'{t:05d}.jpg') as image:
                    im=image.convert('RGB'); images.append(im.resize((448,round(im.height*448/im.width/2)*2),Image.Resampling.LANCZOS))
            layout='\n'.join(f'Image {i+1}: second {t}' for i,t in enumerate(ts))
            prompt=(HERE/'prompt_read.txt').read_text().replace('{LAYOUT}',layout).replace('{EVERY}','1 (selected timestamps; see exact seconds)')
            # 기존 학습 판독 계약을 유지하며 실패를 관찰로 채우지 않는다.
            val=self.ask(f'{arm}_{clip}_read{offset}',prompt,None,images)
            frames=val.get('frames',[]) if isinstance(val,dict) else []
            ids=[r.get('id') for r in frames if isinstance(r,dict)]
            if all(type(i) is int for i in ids) and sorted(ids)==list(range(len(ts))):
                frames=[dict(r,id=r['id']+1) for r in frames]
            if len(frames)!=len(ts) or not all(type(r.get('id')) is int for r in frames) or sorted(r['id'] for r in frames)!=list(range(1,len(ts)+1)):
                save(Path(self.args.out)/'read_failures'/f'{arm}_{clip}_{offset}.json',val)
                continue
            for r in frames:
                if r.get('visibility') in {'observed','uncertain','not_visible'}:
                    out.append(dict(r,t=ts[r['id']-1],source='selective_reread',human_reviewed=False))
        return out


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--frames',required=True);ap.add_argument('--adapter',required=True);ap.add_argument('--out',required=True)
    a=ap.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    data=json.loads((HERE/'inputs.json').read_text())['clips']
    # 엔진 초기화 전에 필수 사진과 어댑터를 확인한다.
    assert (Path(a.adapter)/'adapter_model.safetensors').stat().st_size>40_000_000
    available={c:{int(p.stem) for p in (Path(a.frames)/c).glob('*.jpg')} for c in data}
    for c,d in data.items():
        assert len(available[c])>=d['seconds']-1,(c,'dense frames missing')
    engine=Engine(a)
    for ci,(clip,d) in enumerate(data.items()):
        rows=d['rows'];seconds=d['seconds']; seen={r['t'] for r in rows}
        base_steps=engine.group(rows,clip,'baseline',seconds)
        save(out/'progress.json',{'clip':clip,'stage':'baseline_complete','completed_clips':ci})
        issues=engine.audit(rows,base_steps,clip,'baseline',seconds)
        selected_rows=list(rows);selected_steps=base_steps;selected_seen=set(seen)
        random_rows=list(rows);random_seen=set(seen)
        for round_id in (1,2):
            p=plan(issues,available[clip],selected_seen,seconds)
            save(out/'plans'/f'{clip}_r{round_id}.json',p)
            if not p['times']:
                save(out/'stops'/f'{clip}_r{round_id}.json',{'reason':'no_agreed_novel_observations','unresolved':issues})
                break
            # 같은 수의 새 프레임을 읽는 대조군이며 추가 연산도 따로 기록한다.
            random_times=matched_random_control(p['requests'],available[clip],random_seen,402000+ci*10+round_id)
            extra=engine.read(clip,p['times'],f'selected_r{round_id}')
            random_extra=engine.read(clip,random_times,f'random_r{round_id}')
            selected_rows=merge(selected_rows,extra);selected_seen.update(p['times'])
            random_rows=merge(random_rows,random_extra);random_seen.update(random_times)
            for arm,rr in [(f'selected_r{round_id}',selected_rows),(f'random_r{round_id}',random_rows)]:
                save(out/'rows'/arm/(clip+'.json'),rr)
                steps=engine.group(rr,clip,arm,seconds)
                if arm.startswith('selected'):selected_steps=steps
            save(out/'controls'/f'{clip}_r{round_id}.json',{'selected_frames':p['times'],'random_frames':random_times,
                 'selected_valid_rows':len(extra),'random_valid_rows':len(random_extra)})
            if round_id==1:
                issues=engine.audit(selected_rows,selected_steps,clip,'selected_r1',seconds)
        save(out/'progress.json',{'clip':clip,'stage':'clip_complete','completed_clips':ci+1})
    save(out/'DONE.json',{'status':'completed','clips':len(data),'human_reviewed':False,'new_training':False})


if __name__=='__main__':main()
