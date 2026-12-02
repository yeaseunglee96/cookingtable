"""고정된 Opus 초안의 구조·출처·분할·변환 손실 감사. 새 모델 호출 없음."""
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import statistics
import subprocess

HERE=Path(__file__).resolve().parent
REPO=next(p for p in HERE.parents if (p/'AGENTS.md').exists())
SOURCE='e1ca6eb37b03208767c246788c8121013a93704a'
BASE='experiments/boundary_detection/20261104_S15P31E109-406_baseline_pipeline/answer_draft/'
hashes={}


def source(name):
    raw=subprocess.check_output(['git','show',SOURCE+':'+BASE+name],cwd=REPO)
    hashes[name]=hashlib.sha256(raw).hexdigest()
    return raw


def main():
    finished=list(csv.DictReader(io.StringIO(source('finished_clips.csv').decode('utf-8-sig'))))
    split=json.loads((REPO/'experiments/frame_sampling/20261105_S15P31E109-435_small_vlm_diag/day8_gates/t4/split_lock.json').read_text())['split']
    dev10=json.loads((REPO/'experiments/frame_sampling/20261105_S15P31E109-435_small_vlm_diag/selection_dev10.json').read_text())['videos']
    records=[];durations=[];model_fields=Counter();receipts=[];all_notes=[]
    for f in finished:
        raw=source(f['labels']);rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
        problems=[];end=0;seams=[float(x) for x in f['seams_s'].split(';') if x];joins=[];short=[]
        normalized=[]
        for i,r in enumerate(rows):
            a,b=float(r['start_s']),float(r['end_s'])
            if abs(a-end)>.011:problems.append({'kind':'gap_or_overlap','row':i,'previous_end':end,'start':a})
            if not 0<=a<b<=float(f['duration_s'])+.011:problems.append({'kind':'range','row':i})
            if not r['label'].strip():problems.append({'kind':'empty_label','row':i})
            if 'UNSEEN' in r['label'].upper():problems.append({'kind':'unseen','row':i})
            if i and any(abs(a-s)<=2 for s in seams):joins.append(a)
            if b-a<3:short.append({'start':a,'end':b,'label':r['label']})
            durations.append(b-a);end=b
            normalized.append({'start_s':a,'end_s':b,'label':r['label'],'source_csv_sha256':hashes[f['labels']],
                'provenance':'claude_opus_draft','human_reviewed':False,
                'boundary_seam_caution':i>0 and any(abs(a-s)<=2 for s in seams)})
        if abs(end-float(f['duration_s']))>.011:problems.append({'kind':'end_mismatch','end':end})
        if len(rows)!=int(f['segments']):problems.append({'kind':'listed_count_mismatch','actual':len(rows),'listed':int(f['segments'])})
        exposure={k:f['clip'] in vs for k,vs in split.items()}
        rec={'clip':f['clip'],'origin':f['origin'],'f5_split':f['f5_split'],'lora_split':next((k for k,v in exposure.items() if v),'not_in_lock'),
             'duration_s':float(f['duration_s']),'segments':len(rows),'seams_s':seams,'boundaries_near_seams':joins,
             'segments_under3_s':len(short),'problems':problems,'is_loop_dev10':f['clip'] in dev10,
             'known_visual_error':f['clip']=='ai100-6eab907d3cf8','raw_csv':f['labels']}
        records.append(rec)
        p=HERE/'normalized'/f"{f['clip']}.json";p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(normalized,ensure_ascii=False,indent=1)+'\n')
        for job in f['jobs'].split(';'):
            if not job:continue
            name='runs/'+job+'.json'
            try:r=json.loads(source(name))
            except subprocess.CalledProcessError:receipts.append({'job':job,'missing':True});continue
            for key in r:
                if 'model' in key.lower() or 'provider' in key.lower():model_fields[key]+=1
            receipts.append({'job':job,'blind':r.get('blind'),'unseen_s':r.get('unseen_s'),
                             'actual_model':r.get('actual_model') or r.get('model'),'range_s':r.get('range_s')})
            try:
                notes=source('runs/'+job+'.notes.txt').decode('utf-8-sig')
                if notes.strip().lower() not in ['none','none.','없음','없음.','']:
                    all_notes.append({'job':job,'text':notes})
            except subprocess.CalledProcessError:pass
    result={'source_commit':SOURCE,'listed_clips':len(finished),'duration_min':sum(r['duration_s'] for r in records)/60,
        'segments':sum(r['segments'] for r in records),'origins':dict(Counter(r['origin'] for r in records)),
        'lora_split':dict(Counter(r['lora_split'] for r in records)),'f5_split':dict(Counter(r['f5_split'] for r in records)),
        'integrity_problem_clips':[r for r in records if r['problems']],
        'segment_duration_s':{'min':min(durations),'median':statistics.median(durations),'max':max(durations)},
        'segments_under3_s':sum(r['segments_under3_s'] for r in records),
        'seams':sum(len(r['seams_s']) for r in records),'boundaries_near_seams':sum(len(r['boundaries_near_seams']) for r in records),
        'dev10_available':[r['clip'] for r in records if r['is_loop_dev10']],
        'dev10_missing':[c for c in dev10 if c not in {r['clip'] for r in records}],
        'model_fields_in_receipts':dict(model_fields),'receipt_count':len(receipts),
        'known_visual_error_clips':[r['clip'] for r in records if r['known_visual_error']],
        'notes_jobs':len(all_notes),'records':records,'receipts':receipts,
        'normalization':'intervals+original label preserved; verb/object/state/visibility NOT inferred; no per-second expansion',
        'human_reviewed':False,'new_model_calls':0,'source_hashes':hashes}
    (HERE/'audit_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    (HERE/'uncertainty_notes.json').write_text(json.dumps(all_notes,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['records','receipts','source_hashes']},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
