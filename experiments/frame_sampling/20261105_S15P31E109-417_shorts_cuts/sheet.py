"""사람 확인용 사례 이미지: 클립 하나의 세 숏폼 컷 목록을 위아래로 (S15P31E109-417).

  python sheet.py <출력 폴더> [클립 ...]   → <출력 폴더>/<클립>.jpg  (이미지는 저장소에 넣지 않는다)

줄마다 한 조건의 숏폼이다. 칸마다 컷 가운데 1초 프레임, 자막, 컷별 판정(단계 보여 줌·손)을 붙인다.
머리에는 쌍 비교 두 순서의 답(고른 쪽·점수·이유)을 적는다.
"""
from __future__ import annotations

import json
import pathlib
import sys
import textwrap

from PIL import Image, ImageDraw

import shorts as SH

sys.path.insert(0, str(SH.E409))
import sheet as S409  # noqa: E402  (Pretendard 글꼴·판정 색 MARK)

TW, TH = 224, 126   # 칸 사진 크기
ROWS = (("app", "지금 앱 (예시 분할 + 60% 지점)"), ("r3_pos60", "판독 단계 + 60% 지점"), ("r3_read", "판독 단계 + 판독 기반 컷"))
NAME = {"app": "지금 앱", "r3_pos60": "판독+60%", "r3_read": "판독+판독 컷", "same": "같음", None: "답 없음"}


def wrap(text, width):
    return textwrap.wrap(text, width=width)[:3] or [""]


def sheet(v, out):
    P = json.loads((SH.OUT / "plan.json").read_text(encoding="utf-8"))[v]
    cuts = (SH.load(f"{v}/cuts") or {}).get("judged", {})
    pairs = [SH.load(f"{v}/pair_{a}_vs_{b}_o{o}") for a, b in SH.PAIRS for o in (0, 1)]
    n_max = max(len(P["shorts"][c]) for c, _ in ROWS)
    f1, f2, f3, f4 = S409.font(S409.BOLD, 26), S409.font(S409.BOLD, 20), S409.font(S409.FONT, 15), S409.font(S409.FONT, 16)
    head = 60 + 26 * 3 * len(pairs)
    cell_h = TH + 92
    W = 20 + max(n_max * (TW + 10), 1100)
    img = Image.new("RGB", (W, head + len(ROWS) * (cell_h + 40) + 10), "white")
    d = ImageDraw.Draw(img)
    d.text((10, 10), f'{v} · {P["n"]}초 · 요리: {P["dish"]}', font=f1, fill=(20, 20, 20))
    y = 50
    for r in pairs:
        if not r:
            continue
        a = r["answer"] or {}
        win = NAME.get(r["winner"], r["winner"])
        line = f'{NAME[r["a"]]} vs {NAME[r["b"]]} (X={NAME[r["X"]]}) → {win} · 점수 X {a.get("follow_x")} / Y {a.get("follow_y")}'
        d.text((10, y), line, font=f2, fill=(20, 20, 20))
        for k, w in enumerate(wrap(a.get("why", ""), 150)[:2]):
            d.text((30, y + 26 + 22 * k), w, font=f4, fill=(80, 80, 80))
        y += 26 * 3
    for i, (cond, title) in enumerate(ROWS):
        y0 = head + i * (cell_h + 40)
        d.text((10, y0 + 6), f"{title} — 컷 {len(P['shorts'][cond])}개", font=f2, fill=(110, 40, 160))
        for k, c in enumerate(P["shorts"][cond]):
            x, yy = 10 + k * (TW + 10), y0 + 36
            im = Image.open(SH.L.frame448(v, c["mid"])).convert("RGB")
            img.paste(im.resize((TW, round(im.height * TW / im.width))), (x, yy))
            j = cuts.get(f'{c["mid"]}|{c["name"]}') or {}
            label, color = S409.MARK.get(j.get("shows"), S409.MARK[None])
            hand = "손 O" if j.get("hands") is True else "손 X" if j.get("hands") is False else ""
            d.rectangle((x, yy, x + 120, yy + 24), fill=color)
            d.text((x + 6, yy + 3), f"{label} {hand}", font=f3, fill="white")
            for m, w in enumerate(wrap(f'{k + 1}. {c["name"]}', 28)):
                d.text((x, yy + TH + 4 + 19 * m), w, font=f3, fill=(20, 20, 20))
            d.text((x, yy + TH + 63), f'{c["a"]:.0f}~{c["a"] + SH.SEG:.0f}초', font=f3, fill=(120, 120, 120))
    p = out / f"{v}.jpg"
    img.save(p, quality=85)
    return p


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for v in sys.argv[2:]:
        print(sheet(v, out))
