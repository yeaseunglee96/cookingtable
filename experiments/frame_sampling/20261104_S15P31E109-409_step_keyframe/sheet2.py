"""v2 사례 비교 이미지: 단계마다 pos60 시각의 원본·클립 창·단계 창을 나란히 (S15P31E109-409).

  python sheet2.py <출력 폴더> [클립 ...]   → <출력 폴더>/v2_<클립>.jpg  (이미지는 저장소에 넣지 않는다)
"""
from __future__ import annotations

import json
import pathlib
import sys

from PIL import Image, ImageDraw

import crop as C
import sheet as S

COLS = (("orig", "원본"), ("crop", "클립 작업 영역"), ("crop_step", "단계 작업 영역"))


def sheet(v, out, max_steps=12):
    res = json.loads((C.OUT / v / "result.json").read_text(encoding="utf-8"))
    steps = res["steps"][:max_steps]
    if not steps:
        return None
    head, row_h = 70, C.OW + 74
    widths = (C.OW, C.OH, C.OH)
    img = Image.new("RGB", (sum(widths) + 40, head + row_h * len(steps)), "white")
    d = ImageDraw.Draw(img)
    f1, f2, f3 = S.font(S.BOLD, 26), S.font(S.BOLD, 20), S.font(S.FONT, 17)
    d.text((10, 10), f"{v} · 60% 지점 · 원본 / 클립 작업 영역 / 단계 작업 영역", font=f1, fill=(20, 20, 20))
    for i, s in enumerate(steps):
        y = head + i * row_h
        t = s["t"]["pos60"]
        d.text((10, y + 4), f'{s["step"] + 1}단계 "{s["name"]}" ({s["start"]}~{s["end"]}초, {t}초)', font=f2, fill=(20, 20, 20))
        x = 10
        for (c, _), w in zip(COLS, widths):
            key = "orig" if c == "orig" else "crop" if c == "crop" else f"crop_step{s['step']}"
            p = C.CACHE / v / f"{t:05d}_{key}.jpg"
            if p.exists():
                img.paste(Image.open(p).convert("RGB"), (x, y + 34))
            j = s["judge"]["pos60"][c] or {}
            label, color = S.MARK.get(j.get("shows"), S.MARK[None])
            d.rectangle((x, y + 34, x + 110, y + 62), fill=color)
            d.text((x + 6, y + 38), label, font=f3, fill="white")
            x += w + 10
    p = out / f"v2_{v}.jpg"
    img.save(p, quality=85)
    return p


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for v in sys.argv[2:]:
        print(sheet(v, out))
