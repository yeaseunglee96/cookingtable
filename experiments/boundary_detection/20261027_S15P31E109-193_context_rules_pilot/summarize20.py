"""Descriptive, provenance-preserving comparison; never score AI as human GT."""
import csv
from collections import Counter
import json
from pathlib import Path
import pilot20 as p
import run as base


def summarize_clip(c):
    root=p.clip_root(c);observations=[];disagreements=[];images=0;requests=[];scope_deviations=[]
    for i in range(c['chunks']):
        folder=root/'chunks'/f'{i:03d}'
        if not (folder/'validated.json').exists():break
        v=base.read(folder/'validated.json');m=base.read(folder/'input.json');e=base.read(folder/'image-tool-evidence.json')
        binding=p.binding_for_clip(c)
        assert e['session_id']==binding['session_id'] and e['pid']==binding['pid']
        assert e['conversation_id']==binding['conversation_id']
        assert len(e['actual_image_reads'])>=len(m['jobs'])
        observations.extend(o for o in v['observations'] if o['sample_index'] in m['core_samples'])
        disagreements.extend({'chunk_index':i,**x} for x in v['overlap_disagreements'])
        images+=len(e['actual_image_reads']);requests.append(e['request_id'])
        if e.get('protocol_compliant') is False:
            scope_deviations.append({'request_id':e['request_id'],'chunk_index':i,
              'evidence_path':(folder/'scope-violation.json').relative_to(p.REPO).as_posix(),
              'unexpected_metadata_paths':e.get('unexpected_metadata_paths',[])})
    if not requests:return None
    assert [o['sample_index'] for o in observations]==list(range(len(observations)))
    frames=base.read(root/'frames.json')['jobs']
    spans=[];candidates=[];conflicts=[]
    for o in observations:
        oid=o['occurrence_id']
        signature=tuple(o[k] for k in ('occurrence_id','phase','object_appearance','source','target','visibility'))
        if oid is None:continue
        if spans and spans[-1]['last_sample']==o['sample_index']-1 and spans[-1]['signature']==list(signature):
            spans[-1]['last_sample']=o['sample_index'];spans[-1]['evidence_samples'].append(o['sample_index'])
        else:
            if any(s['occurrence_id']==oid for s in spans):conflicts.append({'sample_index':o['sample_index'],'occurrence_id':oid,'reason':'ID reappears or signature changed across core history'})
            spans.append({'occurrence_id':oid,'first_sample':o['sample_index'],'last_sample':o['sample_index'],
              'phase':o['phase'],'object_appearance':o['object_appearance'],'source':o['source'],'target':o['target'],
              'signature':list(signature),'evidence_samples':[o['sample_index']]})
    for a,b in zip(observations,observations[1:]):
        sig=lambda o:tuple(o[k] for k in ('occurrence_id','phase','object_appearance','source','target','visibility'))
        if sig(a)!=sig(b):
            candidates.append({'left_sample':a['sample_index'],'right_sample':b['sample_index'],
              'observed_bracket_s':[frames[a['sample_index']]['original_pts_time_s'],frames[b['sample_index']]['original_pts_time_s']],
              'left_occurrence':a['occurrence_id'],'right_occurrence':b['occurrence_id'],
              'left_phase':a['phase'],'right_phase':b['phase'],
              'uncertainty_involved':a['visibility']!='observed' or b['visibility']!='observed',
              'exact_boundary_not_established':True})
    label_path=p.REPO/c['labels_path'];project_path=p.REPO/c['project_path']
    assert base.sha(label_path)==c['labels_sha256'] and base.sha(project_path)==c['project_sha256'],'Reference unexpectedly changed'
    with label_path.open(encoding='utf-8-sig',newline='') as f:labels=list(csv.DictReader(f))
    complete=len(requests)==c['chunks']
    result={'clip_sha256':c['clip_sha256'],'original_sha256':c['original_sha256'],'duration_s':c['duration_s'],
      'complete':complete,'unique_images':len(observations),'actual_image_reads':images,'requests':requests,
      'visibility_counts':dict(Counter(o['visibility'] for o in observations)),
      'phase_counts':dict(Counter(o['phase'] for o in observations)),
      'occurrence_spans':spans,'transition_candidates':candidates,
      'overlap_disagreements':disagreements,'cross_chunk_core_conflicts':conflicts,
      'protocol_compliant':not bool(scope_deviations),'scope_deviations':scope_deviations,
      'replacement_reference_eligible':False,
      'observations':observations,'human_reviewed':False,
      'existing_reference':{'labels_path':c['labels_path'],'project_path':c['project_path'],
        'labels_sha256':c['labels_sha256'],'project_sha256':c['project_sha256'],'segment_count':len(labels),
        'segments':labels,'human_reviewed':False,'interpretation':'Different annotation granularity; count difference is not FP/FN/accuracy'},
      'no_recipe_merging':True,'independent_quality_evaluated':False,'actual_model':None,'usage':None,'billed_cost':None}
    p.write(root/'descriptive-summary.json',result)
    return result


def main():
    results=[v for c in p.all_clips() if (v:=summarize_clip(c)) is not None]
    selection=base.read(p.ROOT/'selection.json');byid={r['clip_sha256']:r for r in results}
    rejected=[]
    for path in p.ROOT.glob('clips/*/rejected/*/image-tool-evidence.json'):
        evidence=base.read(path)
        rejected.append({'request_id':evidence['request_id'],'actual_image_reads':len(evidence['actual_image_reads']),
          'evidence_path':path.relative_to(p.REPO).as_posix(),'accepted_as_label':False})
    accepted_reads=sum(r['actual_image_reads'] for r in results)
    incidents=[]
    for path in p.ROOT.glob('clips/*/chunks/*/validation-error.json'):
        incidents.append({'path':path.relative_to(p.REPO).as_posix(),'raw_guard_error':base.read(path),
          'id_unit_resolution':(path.parent/'id-unit-resolution.json').exists(),
          'accepted_derived_output':(path.parent/'validated.json').exists()})
    originals=[]
    for o in selection['originals']:
        rs=[byid[c['clip_sha256']] for c in o['clips'] if c['clip_sha256'] in byid]
        originals.append({'ordinal':o['ordinal'],'original_sha256':o['original_sha256'],'duration_s':o['duration_s'],
          'clip_oids':[c['clip_sha256'] for c in o['clips']],
          'complete':len(rs)==len(o['clips']) and all(r['complete'] for r in rs),
          'observed_samples':sum(r['unique_images'] for r in rs),'planned_samples':sum(c['sample_count'] for c in o['clips']),
          'occurrence_spans':sum(len(r['occurrence_spans']) for r in rs),
          'transition_candidates':sum(len(r['transition_candidates']) for r in rs),
          'uncertain_or_not_visible_samples':sum(n for r in rs for k,n in r['visibility_counts'].items() if k!='observed'),
          'overlap_disagreements':sum(len(r['overlap_disagreements']) for r in rs),
          'protocol_deviation_clips':[r['clip_sha256'] for r in rs if not r['protocol_compliant']],
          'cross_chunk_core_conflicts':sum(len(r['cross_chunk_core_conflicts']) for r in rs)})
    p.write(p.ROOT/'summary.json',{'status':'complete' if all(o['complete'] for o in originals) else 'in_progress',
      'at':p.now(),'completed_originals':sum(o['complete'] for o in originals),'total_originals':20,
      'completed_clips':sum(r['complete'] for r in results),'total_clips':selection['clips'],
      'protocol_clean_completed_originals':sum(o['complete'] and not o['protocol_deviation_clips'] for o in originals),
      'protocol_deviation_clips':[r['clip_sha256'] for r in results if not r['protocol_compliant']],
      'replacement_reference_eligible':False,
      'unique_images':sum(r['unique_images'] for r in results),'accepted_image_reads':accepted_reads,
      'actual_image_reads':accepted_reads+sum(r['actual_image_reads'] for r in rejected),
      'completed_requests':sum(len(r['requests']) for r in results),'planned_requests':selection['requests'],
      'rejected_requests':rejected,'effective_request_ceiling':selection['requests']+1,
      'raw_validation_incidents_in_accepted_request_folders':incidents,
      'originals':originals,'source_rules_sha256':base.sha(p.HERE/'rules.md'),
      'human_reviewed':False,'no_recipe_merging':True,'old_references_hash_unchanged':True,
      'reference_hash_verification_scope':{'checked_clips':len(results),'selected_clips':selection['clips']},
      'independent_precision_recall_F1':None,'actual_model':None,'usage':None,'billed_cost':None,
      'limitations':['Pre-exposed short/medium TRAIN playlist subset, not blind/human GT/long-video generalization',
        'Candidate count growth is not evidence of recall gain or precision loss',
        '1fps misses unseen between-sample events; exact boundary times unavailable',
        'No S3/S4 execution, API-bill or B2C-latency measurement'],
      'next_step':'Human compare source evidence, brief-event retention and unsupported transitions before considering full AI100'})
    print(json.dumps({'completed_originals':sum(o['complete'] for o in originals),'clips':len(results),'unique_images':sum(r['unique_images'] for r in results)}))


if __name__=='__main__':main()
