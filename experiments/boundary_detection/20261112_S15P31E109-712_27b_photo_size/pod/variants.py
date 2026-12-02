"""마디 4-12: 27B에 주는 사진의 묶는 방법만 바꾼 길들. 앱 흐름(app_flow.py, 4-7에서 복사, 고치지 않음)의 판독 단계에서
묶음 사진(sheets)과 지시문 머리(head)만 바꾸고, 판독 지시문 본문·단계 묶기·한국어는 그대로 쓴다.

길(정확한 값은 PREREG.md 3절):
  g12 : 4-7과 같다(가로 448 칸, 4열 x 3행, 12장). 이 파일의 sheets가 app_flow.sheets와 바이트까지 같은지 확인용으로만 쓴다.
  g6  : (가) 가로 640 칸, 3열 x 2행, 6장.
  g4  : (나) 가로 896 칸, 2열 x 2행, 4장.
  s1  : (다) 붙이지 않음. 사진 한 장 = 이미지 한 장, 긴 변 640(쌍선형). 시각 표시는 묶음과 같은 검은 상자 + 노란 글씨.
칸 그리기·시각 표시·JPEG 품질 75는 app_flow.sheets와 같은 코드다(칸 수·열 수·칸 가로만 바꿈).
"""
import io, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import app_flow  # noqa: E402

GRIDS = {"g12": (4, 3, 448), "g6": (3, 2, 640), "g4": (2, 2, 896)}
SINGLE = {"s1": 640}
WORDS = {2: "2", 3: "3", 4: "4"}


def _font():
    from PIL import ImageFont
    return ImageFont.load_default(size=26)


def grid_sheets(frames, cols, rows, tile_w):
    """app_flow.sheets와 같은 코드. PER_SHEET=cols*rows, TILE_W=tile_w, 배치 cols x rows."""
    from PIL import Image, ImageDraw
    font = _font(); per = cols * rows
    out = []
    for k in range(0, len(frames), per):
        tiles = []
        for t, b in frames[k:k + per]:
            src = Image.open(io.BytesIO(b)).convert("RGB")
            h = max(1, round(tile_w * src.height / src.width))
            tiles.append(src.resize((tile_w, h), Image.BILINEAR))
        h = tiles[0].height
        sheet = Image.new("RGB", (cols * tile_w, rows * h), (255, 255, 255))
        d = ImageDraw.Draw(sheet)
        for i, tile in enumerate(tiles):
            x, y = (i % cols) * tile_w, (i // cols) * h
            sheet.paste(tile.resize((tile_w, h), Image.BILINEAR) if tile.height != h else tile, (x, y))
            d.rectangle([x, y, x + 95, y + 33], fill=(0, 0, 0))
            d.text((x + 6, y + 27), f"{frames[k + i][0]}s", fill=(255, 255, 0), font=font, anchor="ls")
        bo = io.BytesIO(); sheet.save(bo, format="JPEG", quality=75)
        out.append(bo.getvalue())
    return out


def single_images(frames, long_side):
    """한 장씩: 긴 변을 long_side로 줄이고(쌍선형, 이미 작으면 그대로) 같은 시각 표시를 그린 뒤 JPEG 75."""
    from PIL import Image, ImageDraw
    font = _font(); out = []
    for t, b in frames:
        im = Image.open(io.BytesIO(b)).convert("RGB")
        s = min(1.0, long_side / max(im.size))
        if s < 1.0:
            im = im.resize((round(im.width * s), round(im.height * s)), Image.BILINEAR)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 95, 33], fill=(0, 0, 0))
        d.text((6, 27), f"{t}s", fill=(255, 255, 0), font=font, anchor="ls")
        bo = io.BytesIO(); im.save(bo, format="JPEG", quality=75)
        out.append(bo.getvalue())
    return out


def images(frames, variant):
    if variant in GRIDS:
        return grid_sheets(frames, *GRIDS[variant])
    return single_images(frames, SINGLE[variant])


def head(variant, n_frames, n_images):
    """4-7 머리 글(app_flow.read_prompt)에서 묶음 꼴을 말하는 부분만 길에 맞춘다."""
    if variant in GRIDS:
        c, r, _ = GRIDS[variant]
        return (f"The {n_frames} frames are in the {n_images} attached images. Each image is a grid of {c * r}"
                f" frames ({c} columns x {r} rows, left to right, top to bottom); each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n")
    return (f"The {n_frames} frames are the {n_images} attached images, one frame per image, in time order;"
            " each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n")


def read_prompt(variant, times, n_images, every):
    """app_flow.read_prompt와 같은 조립(LEAN + 머리 + 판독 지시문 본문)."""
    return app_flow.LEAN + "\n\n" + head(variant, len(times), n_images) + app_flow.READ.replace("{N}", str(len(times))).replace("{EVERY}", str(every)).replace(
        "{TIMESTAMPS}", ", ".join(str(t) for t in times))


def flow(ask_img, ask_text, frames, seconds, variant, every=3, dish=""):
    """app_flow.app_flow와 같은 순서(사진 만들기 → 판독 → 단계 묶기 → 한국어). 사진 만들기만 길별."""
    import time
    calls = []; T = {}
    t0 = time.monotonic()
    ims = images(frames, variant)
    T["images_s"] = round(time.monotonic() - t0, 2)
    times = [t for t, _ in frames]
    lab = app_flow.call(ask_img, "read", ims, read_prompt(variant, times, len(ims), every), calls)
    res = app_flow.after_read(ask_text, app_flow.rows_of(lab), len(times), seconds, every, calls, dish)
    T["total_s"] = round(time.monotonic() - t0, 2)
    res.update(calls=calls, timing=T, n_frames=len(times), n_images=len(ims), image_px=[list(__import__("PIL.Image", fromlist=["Image"]).open(io.BytesIO(ims[0])).size)],
               seconds=seconds, every=every, variant=variant)
    return res
