from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO=r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
PAIRS=[(18,19.2),(23,23.04),(40,39.36),(47,46.56),(53,52.08),
       (58,57.36),(71,71.04),(79,78.48),(84,83.52),(93,92.64),(104,104.4)]
OUT=Path("outputs")
cap=cv2.VideoCapture(VIDEO);fps=cap.get(cv2.CAP_PROP_FPS)
font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf",16)
for page in range(2):
    rows=PAIRS[page*6:(page+1)*6]
    sheet=Image.new("RGB",(310*4,280*len(rows)),"white");draw=ImageDraw.Draw(sheet)
    for ri,(target,t) in enumerate(rows):
        for ci,dt in enumerate([-.5,0,.5,1]):
            tt=t+dt;cap.set(cv2.CAP_PROP_POS_FRAMES,round(tt*fps))
            ok,frame=cap.read()
            if not ok:raise RuntimeError(tt)
            crop=frame[10:260,40:350];x,y=ci*310,ri*280
            sheet.paste(Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)),(x,y+30))
            draw.text((x+4,y+4),f"target {target}s / {tt:.2f}s",fill="black",font=font)
    sheet.save(OUT/f"fast_diff_semantic_evidence_{page+1}.jpg",quality=94)
cap.release()
