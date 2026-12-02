from pathlib import Path
import cv2
from PIL import Image, ImageDraw

ROOT=Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video')
videos=[next(p.parent.glob('*.mp4')) for p in ROOT.rglob('labels*.csv')]
sheet=Image.new('RGB',(1200,len(videos)*250),'white')
d=ImageDraw.Draw(sheet)
for row,video in enumerate(videos):
    cap=cv2.VideoCapture(str(video))
    duration=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
    for col,frac in enumerate((.1,.5,.9)):
        t=duration*frac
        cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
        ok,frame=cap.read()
        if not ok: continue
        h,w=frame.shape[:2]
        frame=cv2.cvtColor(cv2.resize(frame,(380,214)),cv2.COLOR_BGR2RGB)
        x,y=col*400,row*250
        sheet.paste(Image.fromarray(frame),(x,y))
        d.text((x+3,y+218),f'{video.parent.name[:24]} {t:.1f}s',fill='black')
    cap.release()
sheet.save(Path(__file__).parent/'labeled_video_contact.jpg',quality=90)
