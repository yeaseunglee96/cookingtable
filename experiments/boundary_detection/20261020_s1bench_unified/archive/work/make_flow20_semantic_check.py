from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
PAIRS = [(18,17.76),(23,23.28),(40,39.84),(47,48.72),(53,52.08),
         (58,57.36),(71,70.8),(79,78.72),(84,83.52),(93,92.88),(104,103.92)]
OUT = Path("work/semantic_sheets")
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)
for page in range(2):
    rows = PAIRS[page*6:(page+1)*6]
    sheet = Image.new("RGB", (310*4, 280*len(rows)), "white")
    draw = ImageDraw.Draw(sheet)
    for ri, (target,t) in enumerate(rows):
        for ci,dt in enumerate([-.5,0,.5,1]):
            tt=t+dt
            cap.set(cv2.CAP_PROP_POS_FRAMES,round(tt*fps))
            ok,fr=cap.read()
            if not ok: raise RuntimeError(tt)
            crop=fr[10:260,40:350]
            x,y=ci*310,ri*280
            sheet.paste(Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)),(x,y+30))
            draw.text((x+4,y+4),f"target {target}s / {tt:.2f}s",fill="black",font=font)
    sheet.save(OUT/f"flow20_check_{page+1}.jpg",quality=94)
cap.release()
