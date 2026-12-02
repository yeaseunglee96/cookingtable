"""One continuation of the existing chronological TRAIN cooking conversation."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

H=Path(__file__).resolve().parent;R=H.parents[2]
OLD=H.with_name('20261026_S15P31E109-193_local_research')
CLIP='ab09b7ac840699431b48904af147027add2d71ee3b44cebf2c77082312c4869e'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    # Read all mandated settings without exposing the credential. CLI auth only.
    settings={}
    for line in (R.parent/'.env').read_text('utf-8-sig').splitlines():
        key,sep,value=line.partition('=')
        if sep and key.strip() in ['GEMINI_API_KEY','GEMINI_MODEL','GEMINI_THINKING_LEVEL']:
            settings[key.strip()]=value.strip().strip('"').strip("'")
    assert settings.get('GEMINI_API_KEY'),'Workspace key missing (never forwarded to CLI)'
    assert settings.get('GEMINI_MODEL')=='gemini-3.8-flash','No silent model fallback'
    assert settings.get('GEMINI_THINKING_LEVEL')=='medium','No silent thinking fallback'
    out=H/'agy/semantic_summary_001';out.mkdir(parents=True,exist_ok=False)
    prior=OLD/'context_probe'/CLIP
    state=json.loads((prior/'agy/video/state.json').read_text('utf-8'))
    conversation=state['conversation_id']
    schema={'type':'object','properties':{
        'clip_id':{'type':'string'},'context':{'type':'string','maxLength':900},
        'events':{'type':'array','minItems':1,'maxItems':10,'items':{'type':'object','properties':{
            'start_s':{'type':'number','minimum':0,'maximum':37.5},'end_s':{'type':'number','minimum':0,'maximum':37.5},
            'visible_action':{'type':'string','maxLength':180},'object_identity_uncertainty':{'type':'string','maxLength':180}},
            'required':['start_s','end_s','visible_action','object_identity_uncertainty'],'additionalProperties':False}},
        'boundaries':{'type':'array','maxItems':9,'items':{'type':'object','properties':{
            'time_s':{'type':'number','exclusiveMinimum':0,'exclusiveMaximum':37.5},
            'reason':{'type':'string','maxLength':220},'uncertainty_s':{'type':'number','minimum':1,'maximum':10}},
            'required':['time_s','reason','uncertainty_s'],'additionalProperties':False}},
        'artificial_batch_edges_avoided':{'type':'boolean'},'limitations':{'type':'string','maxLength':700}},
        'required':['clip_id','context','events','boundaries','artificial_batch_edges_avoided','limitations'],'additionalProperties':False}
    (out/'schema.json').write_text(json.dumps(schema),'utf-8')
    prompt=(f'Continue the SAME cooking-video conversation for clip {CLIP}, clip time0..37.5s. '
            'You already visually inspected its three chronological batches and retained observations of plating solids, garnish, and broth. '
            'Use ONLY those previously inspected images and observations already in THIS conversation; do NOT read any files or use ANY tools/network/APIs. '
            'No new visual evidence is supplied. If prior visual context is unavailable, state that limitation instead of inventing events. '
            'Now return one coherent semantic event sequence for the whole clip, preserving brief changes in transferred ingredient/object and action. '
            'Merge repetitive scoops of the same broth into one ongoing event; do not make boundaries merely at14s/28s batch edges. '
            'Do not identify uncertain ingredients with unsupported certainty. Times have only1fps precision; uncertainty at least1s. '
            'Events must be contiguous, non-overlapping, cover0..37.5s, and every internal event start must correspond to exactly one reported boundary. '
            'No reference labels or expected boundary count are supplied. These are UNREVIEWED AI proposals, never human ground truth. '
            'Return only concise JSON matching schema, <=550 words, with the exact clip_id.')
    (out/'prompt.txt').write_text(prompt,'utf-8')
    protocol={'conversation_id':conversation,'prior_state_sha256':sha(prior/'agy/video/state.json'),
              'prior_observations_sha256':sha(prior/'observations.json'),
              'prior_image_sha256':{p.name:sha(p) for p in prior.glob('*.jpg')},
              'requested_model':'gemini-3.8-flash','requested_thinking':'medium','transport_model':'gemini-3.8-flash-medium',
              'new_image_inputs':0,'ground_truth_supplied':False,'evaluation_scope':'TRAIN transport/context/semantic proposal diagnostic only',
              'source_sha256':sha(Path(__file__)),'direct_api_calls':0,'runpod_calls':0,'label_changes':0}
    (out/'protocol.json').write_text(json.dumps(protocol,indent=2),'utf-8')
    env=dict(os.environ)
    for key in ['GEMINI_API_KEY','GOOGLE_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','RUNPOD_API_KEY']:env.pop(key,None)
    cmd=[str(Path(os.environ['LOCALAPPDATA'])/'agy/bin/agy.exe'),'--model','gemini-3.8-flash-medium','--mode','plan',
         '--conversation',conversation,'--output-format','json','--json-schema',str(out/'schema.json'),'--print-timeout','180s','--print',prompt]
    started=time.time()
    with (out/'raw.partial.json').open('wb') as stream,(out/'stderr.log').open('wb') as err:
        proc=subprocess.Popen(cmd,cwd=H,env=env,stdout=stream,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
        try:code=proc.wait(timeout=195)
        except subprocess.TimeoutExpired:
            proc.kill();proc.wait();raise RuntimeError('Context summary timeout; raw partial preserved; no retry/fallback')
    (out/'raw.partial.json').rename(out/'raw.json')
    raw=json.loads((out/'raw.json').read_text('utf-8-sig'))
    assert code==0 and raw.get('status')=='SUCCESS'
    assert raw.get('conversation_id')==conversation,'Conversation changed; cannot claim continuity'
    result=raw.get('structured_output') or raw.get('response') or raw.get('result')
    if isinstance(result,str):result=json.loads(result)
    (out/'parsed.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
    events=result['events'];boundaries=[float(v['time_s']) for v in result['boundaries']]
    checks={'clip_id_exact':result['clip_id']==CLIP,'starts_zero':events[0]['start_s']==0,
            'ends_duration':events[-1]['end_s']==37.5,'positive_lengths':all(v['end_s']>v['start_s'] for v in events),
            'contiguous':all(a['end_s']==b['start_s'] for a,b in zip(events,events[1:])),
            'boundaries_match_events':boundaries==[float(v['start_s']) for v in events[1:]],
            'boundaries_unique_sorted':boundaries==sorted(set(boundaries))}
    audit={'conversation_id':conversation,'actual_model':raw.get('model') or raw.get('model_id') or 'unknown',
           'actual_thinking':raw.get('thinking_level','unknown'),'usage_raw_cumulative':raw.get('usage'),
           'wall_s':time.time()-started,'validation':checks,'structure_valid':all(checks.values()),
           'not_human_truth':True,'operational_promotion_allowed':False}
    (out/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps({'structure_valid':all(checks.values()),'boundary_count':len(boundaries),'actual_model':audit['actual_model'],
                      'wall_s':audit['wall_s'],'conversation_id':conversation}))


if __name__=='__main__':main()
