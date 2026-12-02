"""대표 사례 비교 이미지: 단계마다 60% 지점과 판독 기반 장면을 나란히 (S15P31E109-409).

  python sheet.py <출력 폴더> [클립 ...]   → <출력 폴더>/<클립>.jpg  (이미지는 저장소에 넣지 않는다)
"""
from __future__ import annotations

import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

import keyframe as K

FONT = K.HERE.parents[2] / "docs/visualizations/20261021_gelu_explained/fonts/Pretendard-Regular.ttf"
BOLD = FONT.with_name("Pretendard-Bold.ttf")
W = 448
MARK = {"yes": ("보여 줌", (22, 130, 70)), "partial": ("애매함", (190, 120, 0)), "no": ("안 보임", (190, 40, 40)), None: ("판정 없음", (120, 120, 120))}


def font(p, size):
    try:
        return ImageFont.truetype(str(p), size)
    except OSError:
        return ImageFont.load_default()


def sheet(v, out):
    res = json.loads((K.OUT / v / "result.json").read_text(encoding="utf-8"))
    steps = [s for s in res["steps"] if s["t"]["read"] != s["t"]["pos60"]]
    if not steps:
        return None
    th = Image.open(K.L.frame448(v, steps[0]["t"]["pos60"])).height
    head, row_h = 70, th + 74
    img = Image.new("RGB", (W * 2 + 30, head + row_h * len(steps)), "white")
    d = ImageDraw.Draw(img)
    f1, f2, f3 = font(BOLD, 26), font(BOLD, 20), font(FONT, 18)
    d.text((10, 10), f"{v} · 왼쪽: 지금 앱(60% 지점) · 오른쪽: 판독으로 고름", font=f1, fill=(20, 20, 20))
    for i, s in enumerate(steps):
        y = head + i * row_h
        d.text((10, y + 4), f'{s["step"] + 1}단계 "{s["name"]}" ({s["start"]}~{s["end"]}초)', font=f2, fill=(20, 20, 20))
        for k, m in enumerate(("pos60", "read")):
            x = 10 + k * (W + 10)
            img.paste(Image.open(K.L.frame448(v, s["t"][m])).convert("RGB"), (x, y + 34))
            j = s["judge"][m] or {}
            label, color = MARK.get(j.get("shows"), MARK[None])
            d.rectangle((x, y + 34, x + 150, y + 64), fill=color)
            d.text((x + 8, y + 38), f'{s["t"][m]}초 · {label}', font=f3, fill="white")
    p = out / f"{v}.jpg"
    img.save(p, quality=85)
    return p


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for v in sys.argv[2:]:
        print(sheet(v, out))
