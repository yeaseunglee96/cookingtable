"""원자료의 불확실성을 보존하며 용도별 사용 조건을 재생성한다."""
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent


def eligibility(record):
    reasons=[]
    if record['problems']:reasons.append('timestamp_integrity')
    if record['origin']=='manual_test':reasons.append('nonblind')
    if record['known_visual_error']:reasons.append('known_uncorrected_semantic_error')
    return reasons


def main():
    audit=json.loads((HERE/'audit_result.json').read_text())
    notes=json.loads((HERE/'uncertainty_notes.json').read_text())
    masks={r['clip']:[] for r in audit['records']}
    for note in notes:
        clip=note['job'].split('@')[0]
        for match in re.finditer(r'(?m)^\s*(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*:',note['text']):
            start,end=map(float,match.groups())
            if end>start:masks[clip].append({'start_s':start,'end_s':end,'kind':'author_uncertainty_note','job':note['job']})
    records=[]
    for record in audit['records']:
        reasons=eligibility(record)
        caution=[{'start_s':max(0,s-2),'end_s':min(record['duration_s'],s+2),'kind':'job_seam'} for s in record['seams_s']]+masks[record['clip']]
        records.append({'clip':record['clip'],'lora_split':record['lora_split'],
            'conditional_action_reference':not reasons,
            'evaluation_for_current_lora_allowed':not reasons and record['lora_split']!='train',
            'exclude_clip_reasons':reasons,'caution_ranges':caution,
            'human_reviewed':False,'ready_for_training':False,'ready_for_s4_reference':False})
    policy={'source_commit':audit['source_commit'],'verdict':'conditional_auxiliary_action_segments_only',
        'eligible_before_caution_masks':sum(r['conditional_action_reference'] for r in records),
        'current_lora_nontraining_eval_clips':sum(r['evaluation_for_current_lora_allowed'] for r in records),
        'caution_masks_do_not_prove_remaining_ranges_correct':True,'records':records,
        's3_eval':'Separate action-granularity metric; no exact sentence matching; report shared clips and freeze masks before scores',
        's4_eval':'Not a recipe-stage reference; never rename action intervals as recipe steps',
        's3_training':'Train split only after output contract; never synthesize state or visibility',
        's4_training':'Requires separately constructed recipe-stage targets',
        'forbidden':'No human-GT claim, per-second expansion, fabricated state/visibility, or concatenated Luna scores'}
    (HERE/'eligibility.json').write_text(json.dumps(policy,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:policy[k] for k in ['eligible_before_caution_masks','current_lora_nontraining_eval_clips']}))


if __name__=='__main__':main()
