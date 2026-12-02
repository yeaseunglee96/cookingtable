"""Preserve corrective raw occurrences. Never merge by recipe/material here."""
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE/'runs/repetition-v4-ab09'
read=lambda p:json.loads(Path(p).read_text(encoding='utf-8-sig'))

if __name__=='__main__':
    folder=ROOT/'chunks/000';value=read(folder/'validated.json');manifest=read(folder/'input.json')
    evidence=read(folder/'image-tool-evidence.json');protocol=read(ROOT/'protocol.json')
    assert evidence['conversation_id']==protocol['conversation_id']
    assert len(value['observations'])==len(evidence['actual_image_reads'])==16
    jobs={j['sample_index']:j for j in manifest['jobs']}
    boundaries=[]
    for left,right in zip(value['observations'],value['observations'][1:]):
        if left['phase']!=right['phase']:
            boundaries.append({'left_sample':left['sample_index'],'right_sample':right['sample_index'],
              'observed_bracket_s':[jobs[left['sample_index']]['original_pts_time_s'],jobs[right['sample_index']]['original_pts_time_s']],
              'left_phase':left['phase'],'right_phase':right['phase'],
              'uncertainty_involved':'uncertain' in (left['phase'],right['phase']),
              'exact_action_onset_not_established':True})
    old=HERE/'runs/rules-v3-ab09/summary.json'
    assert hashlib.sha256(old.read_bytes()).hexdigest()==protocol['previous_run_summary_sha256']
    summary={'status':'corrective_diagnostic_complete','policy':'v4-observable-action-occurrences',
      'user_correction':'Labeling retains action transitions/repetitions; downstream S3/S4 decide recipe-level merging.',
      'same_conversation':evidence['conversation_id'],'sample_range':[22,37],'images':16,'requests':1,
      'phase_counts':dict(Counter(o['phase'] for o in value['observations'])),
      'event_occurrence_count':len(value['events']),'events':value['events'],'phase_change_candidates':boundaries,
      'observations':value['observations'],'posthoc_same_material_merging':False,'historical_v3_unchanged':True,
      'human_reviewed':False,'independent_quality_evaluated':False,'actual_model':None,'usage':None,'billed_cost':None,
      'limitations':['Same exposed TRAIN source and same prior conversation; corrective diagnostic, not blind improvement proof.',
        'Phase transitions are bracketed by 1fps observations; unseen complete cycles are not invented.',
        'No downstream S3/S4 execution, final recipe segmentation, API-cost or B2C-latency measurement.']}
    target=ROOT/'summary.json'
    if target.exists():assert read(target)==summary
    else:target.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps({k:summary[k] for k in ['images','requests','phase_counts','event_occurrence_count']}))
    print([(e['occurrence_id'],e['phase'],e['first_sample'],e['last_sample']) for e in summary['events']])
