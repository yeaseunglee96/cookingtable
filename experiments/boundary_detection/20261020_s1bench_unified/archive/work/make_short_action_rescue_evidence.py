from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont

VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT = Path("outputs")
WINDOWS = {
    "oil_17_52": [16.5 + .25 * i for i in range(11)],
    "pepper_83_28": [82.5 + .25 * i for i in range(11)],
    "first_pepper_missed": [52.0 + .25 * i for i in range(13)],
}
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)
for name, times in WINDOWS.items():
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
        x, y = (i % columns) * 310, (i // columns) * 278
        sheet.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (x, y + 28))
        draw.text((x + 5, y + 3), f"{t:.2f}s", fill="black", font=font)
    sheet.save(OUT / f"short_action_{name}.jpg", quality=94)
cap.release()
