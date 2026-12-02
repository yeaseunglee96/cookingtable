"""Summarize validated evidence; diagnostic keyword joining is not an evaluator."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE/'runs/rules-v3-ab09'
read=lambda p:json.loads(Path(p).read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()


def category(event):
    text=(event['action']+' '+str(event['object_appearance'])).lower()
    for key,words in [('broth',['broth']),('red-strips',['red']),('green-strips',['green']),('grey-pieces',['oyster','grey','gray']),('pale-blocks',['pale','white','rectangular'])]:
        if any(w in text for w in words):return key
    raise ValueError('Unknown appearance: inspect rather than silently classifying')


if __name__=='__main__':
    protocol=read(ROOT/'protocol.json');rows=[];events=[];receipts=[];wall=[];disagreements=[]
    for i in range(4):
        folder=ROOT/'chunks'/f'{i:03d}';value=read(folder/'validated.json');manifest=read(folder/'input.json')
        evidence=read(folder/'image-tool-evidence.json');receipts.append(evidence)
        rows.extend(o for o in value['observations'] if o['sample_index'] in manifest['core_samples'])
        events.extend(dict(e,chunk_index=i) for e in value['events'])
        disagreements.extend(value['overlap_disagreements'])
        dispatch=read(folder/'dispatch.json');answer=read(folder/'bridge-result.json')
        elapsed=(datetime.fromisoformat(answer['completedAt'].replace('Z','+00:00'))-datetime.fromisoformat(dispatch['createdAt'].replace('Z','+00:00'))).total_seconds()
        wall.append({'chunk':i,'seconds':elapsed,'scope':'bridge request created to console-idle completion observation; includes image tools/model/UI and polling lag, not service latency'})
    assert [r['sample_index'] for r in rows]==list(range(38))
    assert len({r['conversation_id'] for r in receipts})==1
    for rel,expected in protocol['historical_outputs'].items():assert sha(HERE.parents[2]/rel)==expected
    episodes=[]
    for e in events:
        key=category(e)
        if episodes and episodes[-1]['appearance_key']==key and e['first_sample']<=episodes[-1]['last_sample']+1:
            episodes[-1]['last_sample']=max(episodes[-1]['last_sample'],e['last_sample'])
            episodes[-1]['raw_rows'].append(e)
        else:episodes.append({'appearance_key':key,'first_sample':e['first_sample'],'last_sample':e['last_sample'],'raw_rows':[e]})
    result={'status':'completed_diagnostic_ai_draft','source_sha256':protocol['source_sha256'],'source_duration_s':37.5,
      'unique_core_samples':38,'actual_image_tool_reads':sum(len(r['actual_image_reads']) for r in receipts),
      'requests':4,'same_session':receipts[0]['session_id'],'same_conversation':receipts[0]['conversation_id'],
      'stages':sorted({r['stage'] for r in rows}),'raw_chunk_event_rows':len(events),'joined_episodes':episodes,
      'joining_scope':'This known case only: explicitly listed English appearance keywords join overlapping/adjacent same-object chunk episodes. Not a general semantic evaluator, no new model call.',
      'overlap_disagreement_count':len(disagreements),'overlap_disagreements':disagreements,
      'request_wall_observed':wall,'request_wall_sum_s':sum(x['seconds'] for x in wall),
      'direct_api_calls':0,'new_model_processes':0,'actual_model':None,'usage':None,'billed_cost':None,
      'human_reviewed':False,'independent_quality_evaluated':False,'historical_outputs_unchanged':True,
      'observations':rows,'raw_chunk_events':events,
      'limitations':['One previously exposed known TRAIN failure case, not a blind prompt-only ablation or AI100-wide validation.',
        'Parent Codex visual inspection is not human review. No events entirely between 1fps samples are verified.',
        'Ingredient identity and broth appearance qualifiers require separate uncertainty review; self-check true is not correctness proof.',
        'Service API count, latency, throughput and monetary cost were not measured.']}
    p=ROOT/'summary.json'
    if p.exists():assert read(p)==result,'Existing summary differs; preserve and write a new version'
    else:p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps({k:result[k] for k in ['unique_core_samples','actual_image_tool_reads','requests','stages','raw_chunk_event_rows','overlap_disagreement_count','request_wall_sum_s']}))
    print([(e['appearance_key'],e['first_sample'],e['last_sample']) for e in episodes])
