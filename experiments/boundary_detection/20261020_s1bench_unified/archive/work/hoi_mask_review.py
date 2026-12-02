from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
from hoi_proxy_pilot import VIDEO,border_connected_skin,load_frames

times=[10,20,30,40,50,60,70,80,90,100,110,120]
cap=cv2.VideoCapture(str(VIDEO))
background=np.median(np.stack(load_frames()),axis=0).astype(np.uint8)
thumbs=[]
for t in times:
    cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
    ok,frame=cap.read()
    if not ok:continue
    crop=frame[:352,:340].copy()
    mask=border_connected_skin(crop,background).astype(bool)
    overlay=crop.copy()
    overlay[mask]=(0.4*overlay[mask]+0.6*np.array([0,255,0])).astype(np.uint8)
    rgb=cv2.cvtColor(overlay,cv2.COLOR_BGR2RGB)
    thumbs.append((t,Image.fromarray(rgb).resize((340,352))))
cap.release()
sheet=Image.new('RGB',(1360,((len(thumbs)+3)//4)*375),'white')
d=ImageDraw.Draw(sheet)
for i,(t,im) in enumerate(thumbs):
    x=(i%4)*340;y=(i//4)*375
    sheet.paste(im,(x,y));d.text((x+5,y+353),f'{t//60:02d}:{t%60:02d}',fill='black')
sheet.save(Path(__file__).parent/'hoi_proxy_skin_review.jpg',quality=90)
