"""Separate matching-accounting changes from visual evidence on hydrated clips."""
import argparse
import csv
from pathlib import Path
import shutil
import cv2
import numpy as np
import run as core

def main(out):
    parent=core.H/'runs/paper_rescue_v1/results.json'
    before=core.read(core.H/'runs/diagnostic_v3/baseline_replay.json')['mobile']
    after=core.read(parent);b={x['id']:x for x in before['per_clip']};checks={x['id']:x for x in core.read(core.H/'runs/diagnostic_v3/input_checks.json')}
    with (core.R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest={r['video_id']:r for r in csv.DictReader(f)}
    core.dump(out/'protocol.json',{'at':core.now(),'jira':'S15P31E109-193','phase':'case_diagnostic','source_sha256':core.sha(__file__),
        'parent':str(parent.relative_to(core.R)),'parent_sha256':core.sha(parent),
        'question':'Which actual added predictions were unmatched, which previous matching assignments shifted, and what can small hydrated visual cases show?',
        'sampling':'per hydrated clip first2 added-unmatched, first1 added-matched, first1 remaining-FN; case order sorted IDs/times; at most4cases/clip x5frames at offsets-4/-2/0/2/4s',
        'visual_scope':'only hydrated original SHA verified; pointer clips receive cache-only accounting, no visual cause inferred',
        'budget':'no training/model/provider calls; no media fetch; bounded sequential OpenCV seeking',
        'review_policy':'individual reviewed:true inputs rechecked; no source or labels modified; diagnostic tags are agent observations, not human references',
        'final_test':False,'promotion_allowed':False})
    (out/'source').mkdir();shutil.copyfile(__file__,out/'source'/'case_diagnostic.py')
    core.load(out,True)
    cases=[];accounting=[]
    for a in sorted(after['per_clip'],key=lambda x:x['id']):
        prev=b[a['id']];added=sorted(set(a['predictions_s'])-set(prev['predictions_s']));newfp=set(a['false_positives_s']);oldfp=set(prev['false_positives_s'])
        add_bad=[t for t in added if t in newfp];add_good=[t for t in added if t not in newfp]
        record={'id':a['id'],'oid':checks[a['id']]['oid'],'review_path':checks[a['id']]['review_path'],'media_path':manifest[a['id']]['path'],
            'media_available':checks[a['id']]['media_sha256'] is not None,'baseline_metric':prev['metrics']['3'],'rescue_metric':a['metrics']['3'],
            'added_predictions_s':added,'added_unmatched_s':add_bad,'added_matched_s':add_good,
            'existing_pred_became_unmatched_s':sorted((newfp-oldfp)-set(added)),
            'existing_pred_became_matched_s':sorted(oldfp-newfp),
            'newly_matched_reference_s':sorted(set(prev['missed_s'])-set(a['missed_s'])),
            'lost_matched_reference_s':sorted(set(a['missed_s'])-set(prev['missed_s'])),
            'remaining_fn_s':a['missed_s']}
        accounting.append(record)
        if not record['media_available']:continue
        media=core.R/record['media_path'];assert core.sha(media)==record['oid'].removeprefix('sha256:')
        with (core.R/manifest[a['id']]['annotation_path']).open(encoding='utf-8-sig',newline='') as f:segs=[{'start_s':float(r['start_s']),'end_s':float(r['end_s']),'label':r['label']} for r in csv.DictReader(f)]
        selected=[('added_unmatched',t) for t in add_bad[:2]]+[('added_matched',t) for t in add_good[:1]]+[('remaining_fn',t) for t in a['missed_s'][:1]]
        cap=cv2.VideoCapture(str(media));assert cap.isOpened()
        for kind,t in selected:
            id=f'case{len(cases)+1:03}'; frames=[];receipts=[]
            for offset in (-4,-2,0,2,4):
                requested=float(np.clip(t+offset,0,float(manifest[a['id']]['duration_s'])-.1))
                cap.set(cv2.CAP_PROP_POS_MSEC,requested*1000);ok,frame=cap.read();assert ok,(a['id'],requested)
                receipts.append({'offset_s':offset,'requested_time_s':requested,'opencv_reported_pos_msec_after_read':float(cap.get(cv2.CAP_PROP_POS_MSEC)),
                                 'frame_index_after_read':float(cap.get(cv2.CAP_PROP_POS_FRAMES)),'nominal_fps':float(cap.get(cv2.CAP_PROP_FPS))})
                height,width=frame.shape[:2];canvas=np.zeros((180,320,3),np.uint8);ratio=min(320/width,180/height)
                resized=cv2.resize(frame,(round(width*ratio),round(height*ratio)),interpolation=cv2.INTER_AREA)
                y=(180-resized.shape[0])//2;x=(320-resized.shape[1])//2;canvas[y:y+resized.shape[0],x:x+resized.shape[1]]=resized;frames.append(canvas)
            target=out/'frames'/(id+'.jpg');target.parent.mkdir(exist_ok=True)
            assert cv2.imwrite(str(target),np.concatenate(frames,axis=1),[cv2.IMWRITE_JPEG_QUALITY,90])
            label=[s for s in segs if s['start_s']<=t<=s['end_s']]
            cases.append({'case_id':id,'id':a['id'],'oid':record['oid'],'kind':kind,'time_s':t,'media_path':record['media_path'],'review_path':record['review_path'],
                'labels_at_time':label,'nearby_segments':[s for s in segs if s['end_s']>=t-6 and s['start_s']<=t+6],
                'nearest_reference_s':min(a['references_s'],key=lambda x:abs(t-x)) if a['references_s'] else None,
                'image_path':str(target.relative_to(core.R)).replace('\\','/'),'image_sha256':core.sha(target),'frame_receipts':receipts,
                'visual_observation':None,'interpretation':None,'observation_status':'pending_agent_visual_inspection'})
        cap.release()
    core.dump(out/'accounting.json',accounting);core.dump(out/'cases.json',cases)
    fields=['added_predictions_s','added_unmatched_s','added_matched_s','existing_pred_became_unmatched_s','existing_pred_became_matched_s','newly_matched_reference_s','lost_matched_reference_s','remaining_fn_s']
    summary={group:{f:sum(len(a[f]) for a in accounting if (a['media_available'] if group=='hydrated' else not a['media_available'])) for f in fields} for group in ('hydrated','cache_only')}
    summary.update({'visual_cases_exported':len(cases),'visual_inspection_complete':False,'matching_warning':'net FP+31 is not an identifier list of31 new predictions: existing assignments can shift under maximum-cardinality greedy matching'})
    core.dump(out/'summary.json',summary)
    core.event(out,'case_frames_exported',out/'summary.json',summary,validation_scope='matching accounting plus bounded requested/decoder-reported visual frames; agent observations still pending')
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','phase':'frame_export_only','visual_inspection_complete':False,'research_complete':False,'promotion_allowed':False})
    print(summary)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args();assert Path(a.run).name==a.run
    out=core.H/'runs'/a.run;out.mkdir(parents=True,exist_ok=False);main(out)
