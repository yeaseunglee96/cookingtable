"""One concise method review in the existing research conversation, no API key."""
import json
import os
from pathlib import Path
import subprocess
import time

H=Path(__file__).resolve().parent
OLD=H.with_name('20261026_S15P31E109-193_local_research')

def main():
    folder=H/'agy/method_review_001';folder.mkdir(parents=True,exist_ok=False)
    state=json.loads((OLD/'runs/night_v1/agy/research/state.json').read_text('utf-8'))
    cid=state['conversation_id']
    schema={'type':'object','properties':{
        'context':{'type':'string','maxLength':1200},
        'criticisms':{'type':'array','maxItems':4,'items':{'type':'string','maxLength':350}},
        'next_hypotheses':{'type':'array','maxItems':3,'items':{'type':'string','maxLength':350}},
        'stop_or_switch_rules':{'type':'array','maxItems':3,'items':{'type':'string','maxLength':250}}},
        'required':['context','criticisms','next_hypotheses','stop_or_switch_rules'],'additionalProperties':False}
    (folder/'schema.json').write_text(json.dumps(schema),encoding='utf-8')
    prompt=('Continue our SAME research conversation; previous results and hypotheses remain relevant. '
        'User corrected early stopping: continue method discovery until explicit user stop, not until a round ends. '
        'Do not use tools, read files, call APIs, or repeat old tables. Return ONLY concise JSON matching schema, at most 450 words total. '
        'New facts: previous search14 found no gain over differenceTCN. Exposed validation16 P=.5303 R=.6242 F1=.5735 at3s; test4/final sealed. '
        'Other local Codex sessions critiqued cascade selection bias and recommend ALL proposal misses count as FN, OOF proposals for verifier training, '
        'separate cached-head and decode+encoder cost, preserve failed attempts and input/code hashes. '
        'New round: stage1 fixed differenceTCN .10/NMS1s proposals; train22 original-level4fold OOF scores feed verifier; tune8 originals separate. '
        'Verifier input is compact before/after mean contrast, variance and cosine at2/4/8s plus stage1score/motion, not raw huge embeddings. '
        'Families cheap45difference/embeddinggemma cache/attention-summary/combined; MLP32; cap1/4; verifier probability vs product. '
        'Inspired by UBoCo local TSM contrast (arxiv2111.14799), EfficientGEBD (2407.12622), temporal contrastive compressed GEBD (2203.15336), '
        'abstracts only; explicitly NOT paper reproduction. '
        'Critique root causes and propose genuinely different low-cost next hypotheses if this fails. Include label ambiguity, proposal recall ceiling, '
        'OOF score distribution shift and short-event preservation. Do not propose brute-force tokens or giant encoder retraining. '
        'Requested model remains gemini-3.8-flash-medium; actual model identity unreported is unknown. '
        'Research continuation is not permission for operational promotion. No direct API or RunPod.')
    (folder/'prompt.txt').write_text(prompt,encoding='utf-8')
    cmd=[str(Path(os.environ['LOCALAPPDATA'])/'agy/bin/agy.exe'),'--model','gemini-3.8-flash-medium',
         '--mode','plan','--conversation',cid,'--output-format','json','--json-schema',str(folder/'schema.json'),
         '--print-timeout','180s','--print',prompt]
    env=dict(os.environ)
    for key in ['GEMINI_API_KEY','GOOGLE_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','RUNPOD_API_KEY']:env.pop(key,None)
    started=time.time()
    with (folder/'raw.partial.json').open('wb') as out,(folder/'stderr.log').open('wb') as err:
        proc=subprocess.Popen(cmd,cwd=H,env=env,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
        try:code=proc.wait(timeout=195)
        except subprocess.TimeoutExpired:
            proc.kill();proc.wait();raise RuntimeError('agy review timed out; partial preserved; no retry/API fallback')
    (folder/'raw.partial.json').rename(folder/'raw.json');receipt=json.loads((folder/'raw.json').read_text('utf-8-sig'))
    assert code==0 and receipt.get('status')=='SUCCESS'
    assert receipt.get('conversation_id')==cid,'Do not silently reset research conversation'
    obj=receipt.get('structured_output') or receipt.get('response') or receipt.get('result')
    if isinstance(obj,str):obj=json.loads(obj)
    (folder/'parsed.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    audit={'conversation_id':cid,'continuation_of':str(OLD/'runs/night_v1/agy/research'),
           'requested_model':'gemini-3.8-flash-medium','actual_model':receipt.get('model') or receipt.get('model_id') or 'unknown',
           'actual_thinking':receipt.get('thinking_level','unknown'),'usage_raw':receipt.get('usage'),
           'wall_s':time.time()-started,'direct_api_calls':0,'calls_this_round':1}
    (folder/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    (H/'agy/state.json').write_text(json.dumps({'conversation_id':cid,'context':obj.get('context'),'last_review':str(folder)},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'conversation_id':cid,'usage':receipt.get('usage'),'review':obj},ensure_ascii=False))

if __name__=='__main__':main()
