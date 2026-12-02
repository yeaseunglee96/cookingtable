"""Chronological 1fps batches in one conversation; observations are never GT."""
from datetime import datetime
import json
from pathlib import Path
import sys
import time

import cv2
from PIL import Image, ImageDraw
from agy_context import Conversation

H=Path(__file__).resolve().parent
DATA=H.with_name('20261022_S15P31E109-128_modular_ai50')

def main():
    cfg=json.loads((H/'config.yaml').read_text('utf-8'))
    deadline=datetime.fromisoformat(cfg['deadline']).timestamp()
    ds=json.loads((DATA/'data/dataset.json').read_text('utf-8'))
    # Small TRAIN-only transport/vision proof. Do not claim whole-original context.
    m=next(v for v in ds['videos'] if v['split']=='train' and 24<=v['duration_s']<=40)
    out=H/'context_probe'/m['id'];out.mkdir(parents=True,exist_ok=False)
    video=DATA/m['media_path'];cap=cv2.VideoCapture(str(video))
    if not cap.isOpened():raise RuntimeError('Local video decode unavailable')
    conv=Conversation(out/'agy','video',cfg);observations=[]
    try:
        for k,start in enumerate(range(0,int(m['duration_s'])+1,14)):
            if k>=3:break
            times=list(range(start,min(start+14,int(m['duration_s'])+1)));paths=[]
            for page in range(0,len(times),4):
                group=times[page:page+4];sheet=Image.new('RGB',(960,600),'white');draw=ImageDraw.Draw(sheet)
                for j,t in enumerate(group):
                    cap.set(cv2.CAP_PROP_POS_MSEC,t*1000);ok,frame=cap.read()
                    if not ok:
                        if t>=m['duration_s']-.5:continue
                        raise RuntimeError(f'Decode failed at {t}s')
                    image=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB));image.thumbnail((480,270))
                    x=(j%2)*480;y=(j//2)*300;sheet.paste(image,(x,y+25));draw.text((x+8,y+5),f'clip time {t}s',fill='black')
                p=out/f'batch{k:02d}_sheet{page//4:02d}.jpg';sheet.save(p,quality=90);paths.append(str(p))
            prompt=(f'This is chronological batch {k+1} for the SAME cooking clip {m["id"]}. '
                    f'Clip-relative time {start} to {min(start+14,m["duration_s"])} seconds. Source offset {m["original_time_offset_s"]}s; this is a clip, not full original. '
                    'Continue the same conversation and retain previous cooking observations. Read EVERY listed JPEG with image-capable tools. '
                    'Never use filenames/labels as visual evidence. Do not read any other files, .env, credentials or labels, do not run commands, do not write files or invoke network/API tools. '
                    'If images are unavailable return JSON {"error":"image input unavailable"}; do not guess. '
                    'Return JSON only {"images_read":[exact paths],"observations":[{"time_s":number,"visible_action":string,"uncertainty":string}],'
                    '"context":{"previous_stage":string,"current_stage":string,"visible_objects":[],"open_questions":[],"history_summary":string},'
                    '"continuity_note":string}. Keep unknown ingredient identities unknown. These observations are UNREVIEWED AI and never benchmark truth. '
                    '1fps does not establish subsecond boundaries. Do not split events merely at batch edges. Images:\n'+'\n'.join(paths))
            try:
                obj,audit=conv.call(prompt,deadline)
            except RuntimeError as error:
                if 'budget' in str(error) or 'call limit' in str(error):
                    (out/'budget_stop.json').write_text(json.dumps({'reason':str(error),'at_batch':k+1}),encoding='utf-8')
                    break
                raise
            if obj.get('error'):raise RuntimeError(obj['error'])
            if len(obj.get('images_read',[]))!=len(paths):raise RuntimeError('Incomplete image read declaration; transport probe failed')
            observations.append({'batch':k,'result':obj,'audit':audit,'reviewed':False})
            (out/'observations.json').write_text(json.dumps(observations,ensure_ascii=False,indent=2),encoding='utf-8')
            print('CONTEXT_BATCH',k+1,'conversation',audit['conversation_id'],'usage',audit['usage'],flush=True)
        (out/'verification.json').write_text(json.dumps({'status':'PASS' if len(observations)>=2 else 'INCOMPLETE','batches':len(observations),
            'same_conversation':len({x['audit']['conversation_id'] for x in observations})==1,
            'reference_status':'unreviewed_ai_only','scope':'TRAIN clip context continuity, not quality improvement or full original continuity',
            'used_to_change_benchmark_labels':False},indent=2),encoding='utf-8')
    finally:cap.release()

if __name__=='__main__':main()
