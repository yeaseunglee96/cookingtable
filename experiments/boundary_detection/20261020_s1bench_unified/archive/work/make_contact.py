from pathlib import Path
import cv2
from PIL import Image, ImageDraw

src = r'C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4'
out = Path(__file__).parent
cap = cv2.VideoCapture(src)
times = list(range(5, 134, 5))
thumbs = []
for t in times:
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, frame = cap.read()
    if not ok:
        continue
    # Keep only the cooking area. Right-side captions and the lower timer are excluded.
    crop = cv2.cvtColor(frame[10:260, 40:350], cv2.COLOR_BGR2RGB)
    im = Image.fromarray(crop).resize((300, 242))
    thumbs.append((t, im))
sheet = Image.new('RGB', (1200, ((len(thumbs)+3)//4)*264), 'white')
draw = ImageDraw.Draw(sheet)
for j, (t, im) in enumerate(thumbs):
    x = (j%4)*300
    y = (j//4)*264
    sheet.paste(im, (x,y))
    draw.text((x+5,y+243), f'{t//60:02d}:{t%60:02d}', fill='black')
sheet.save(out/'contact_masked.jpg', quality=90)
print(out/'contact_masked.jpg')
