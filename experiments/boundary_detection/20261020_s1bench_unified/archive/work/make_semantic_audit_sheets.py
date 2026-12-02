from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont


VIDEO = r"C:\Users\SSAFY\SSAFY\S15P31E109\video\U84grB8u_-k.mp4"
OUT = Path("work/semantic_sheets")
OUT.mkdir(parents=True, exist_ok=True)
CANDIDATES = [13, 24, 30, 40, 47, 50, 58, 71, 75, 79, 82, 87, 93, 103, 105, 106, 111, 112, 124, 128]
OFFSETS = [-2, -1, 0, 1, 2]
cap = cv2.VideoCapture(VIDEO)
fps = cap.get(cv2.CAP_PROP_FPS)
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)


def frame_at(t):
    cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps))
    ok, frame = cap.read()
    if not ok:
        raise RuntimeError(t)
    crop = frame[10:260, 40:350]
    return Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))


for page in range(0, len(CANDIDATES), 4):
    sheet = Image.new("RGB", (310 * len(OFFSETS), 280 * 4), "white")
    draw = ImageDraw.Draw(sheet)
    for row, candidate in enumerate(CANDIDATES[page : page + 4]):
        for col, offset in enumerate(OFFSETS):
            t = candidate + offset
            sheet.paste(frame_at(t), (310 * col, 280 * row + 30))
            draw.text((310 * col + 6, 280 * row + 4), f"candidate {candidate}s / frame {t}s", fill="black", font=font)
    sheet.save(OUT / f"sheet_{page // 4 + 1}.jpg", quality=94)

cap.release()
