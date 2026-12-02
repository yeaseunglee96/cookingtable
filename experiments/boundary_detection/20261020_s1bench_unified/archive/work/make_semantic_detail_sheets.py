from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT = Path("work/semantic_sheets")
OUT.mkdir(parents=True, exist_ok=True)
RANGES = [(12, 24, .5), (28, 33, .5), (45, 58, .5), (70, 95, 1), (102, 108, .5)]
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 17)

for idx, (start, stop, step) in enumerate(RANGES, 1):
    times = [start + k * step for k in range(int(round((stop - start) / step)) + 1)]
    columns = 5
    rows = (len(times) + columns - 1) // columns
    sheet = Image.new("RGB", (310 * columns, 278 * rows), "white")
    draw = ImageDraw.Draw(sheet)
    for i, t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps))
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(t)
        crop = frame[10:260, 40:350]
        x, y = i % columns * 310, i // columns * 278
        sheet.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (x, y + 28))
        draw.text((x + 5, y + 3), f"{t:.1f}s", fill="black", font=font)
    sheet.save(OUT / f"detail_{idx}.jpg", quality=95)
cap.release()
