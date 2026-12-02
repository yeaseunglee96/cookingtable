"""Caption-free four-frame contact sheets for qualitative clip review."""
import json
from pathlib import Path

import cv2
from PIL import Image,ImageDraw

ROOT=Path(__file__).parent
VIDEO=r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4'
d=json.loads((ROOT/'fusion_boundary_results.json').read_text(encoding='utf8'))
times=d['conditions']['20']['candidates_s']
cap=cv2.VideoCapture(VIDEO)
for sheet_num in range(4):
    group=times[sheet_num*5:(sheet_num+1)*5]
    sheet=Image.new('RGB',(1240,5*286),'white')
    draw=ImageDraw.Draw(sheet)
    for row,t in enumerate(group):
        draw.text((5,row*286+3),f'Candidate {sheet_num*5+row+1}: {t:.2f}s',fill='black')
        for col,offset in enumerate([-1.,-.25,.5,1.25]):
            sample=max(0,t+offset)
            cap.set(cv2.CAP_PROP_POS_MSEC,sample*1000)
            ok,frame=cap.read()
            if not ok:continue
            crop=frame[10:260,40:350]
            rgb=cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)
            im=Image.fromarray(rgb)
            sheet.paste(im,(col*310,row*286+20))
            draw.text((col*310+4,row*286+271),f'{sample:.2f}s',fill='black')
    sheet.save(ROOT/f'fusion_review_{sheet_num+1}.jpg',quality=90)
cap.release()
