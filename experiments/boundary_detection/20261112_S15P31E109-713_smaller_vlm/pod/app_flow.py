"""앱 서버 StepReader.java(master 3203340781)의 판독 흐름을 파이썬으로 옮긴 것. 세 길이 같이 쓴다.

옮긴 것(줄은 StepReader.java 기준):
  - 묶음 사진 sheets(): 12장씩, 가로 448 칸, 4x3, 왼쪽 위 검은 상자에 노란 "N s" (408~444행)
  - 판독 지시문: lean + "\n\n" + head + prompt_v4f_e3({N},{EVERY},{TIMESTAMPS}) (294~297행)
  - 읽은 줄이 사진 수의 절반(정수 나눗셈) 미만이면 "unread"로 끝 (300~301행)
  - 단계 묶기: lean + recipe({LOG}=logText, {N}=seconds) (303행), 한국어: lean + ko({DISH},{LINES}) (306~310행)
  - 마지막 JSON 객체 읽기 lastJson() (366~381행), logText() (386~400행)
모델 부르는 부분만 길마다 다르다(ask 함수를 넘겨받는다). 지시문 파일은 app_prompts/에 바이트 그대로 복사했다.
"""
import io, json, pathlib, time

HERE = pathlib.Path(__file__).resolve().parent
PD = HERE / "app_prompts"
_r = lambda n: (PD / n).read_bytes().decode("utf-8").replace(chr(13) + chr(10), chr(10))   # Windows 작업 폴더의 CRLF를 저장소(앱)와 같은 LF로
LEAN = _r("lean_instructions.txt").strip()
READ, RECIPE, KO = _r("prompt_v4f_e3.txt"), _r("prompt_recipe.txt"), _r("prompt_ko.txt")
PER_SHEET, TILE_W = 12, 448


def sheets(frames):
    """frames: [(t, jpeg_bytes)] 시각 순. → [jpeg_bytes] 묶음 사진. Java AWT 대신 PIL(쌍선형, 글꼴은 Pillow 기본 글꼴 26)."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=26)
    out = []
    for k in range(0, len(frames), PER_SHEET):
        tiles = []
        for t, b in frames[k:k + PER_SHEET]:
            src = Image.open(io.BytesIO(b)).convert("RGB")
            h = max(1, round(TILE_W * src.height / src.width))
            tiles.append(src.resize((TILE_W, h), Image.BILINEAR))
        h = tiles[0].height
        sheet = Image.new("RGB", (4 * TILE_W, 3 * h), (255, 255, 255))
        d = ImageDraw.Draw(sheet)
        for i, tile in enumerate(tiles):
            x, y = (i % 4) * TILE_W, (i // 4) * h
            sheet.paste(tile.resize((TILE_W, h), Image.BILINEAR) if tile.height != h else tile, (x, y))
            d.rectangle([x, y, x + 95, y + 33], fill=(0, 0, 0))
            d.text((x + 6, y + 27), f"{frames[k + i][0]}s", fill=(255, 255, 0), font=font, anchor="ls")
        bo = io.BytesIO(); sheet.save(bo, format="JPEG", quality=75)   # Java ImageIO 기본 품질 0.75
        out.append(bo.getvalue())
    return out


def read_prompt(times, n_sheets, every):
    head = (f"The {len(times)} frames are in the {n_sheets} attached images. Each image is a grid of {PER_SHEET}"
            " frames (4 columns x 3 rows, left to right, top to bottom); each frame has its timestamp in seconds written in yellow at its top-left corner.\n\n")
    return LEAN + "\n\n" + head + READ.replace("{N}", str(len(times))).replace("{EVERY}", str(every)).replace("{TIMESTAMPS}", ", ".join(str(t) for t in times))


def last_json(text):
    """StepReader.lastJson: 글 안의 마지막 JSON 객체(중괄호 짝, 문자열 안은 건너뜀)."""
    out = None; i = text.find("{")
    while i >= 0:
        depth = 0; s = False; j = i
        while j < len(text):
            c = text[j]
            if s:
                if c == "\\": j += 1
                elif c == '"': s = False
            elif c == '"': s = True
            elif c == "{": depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        n = json.loads(text[i:j + 1])
                        if isinstance(n, dict):
                            out = n; i = j
                    except Exception:
                        pass
                    break
            j += 1
        i = text.find("{", i + 1)
    return out


def _as_int(v):
    try:
        return int(float(v))
    except Exception:
        return 0


def log_text(rows, n, every):
    lines = []; key = None; s = e = 0; desc = ""
    for r in rows:
        t = _as_int(r.get("t"))
        k = str(r.get("verb", "") or "") + " " + str(r.get("object", "") or "").lower().strip()
        if k == key and t == e:
            e = min(n, t + every); continue
        if key is not None:
            lines.append(f"{s}-{e} | {key} | {desc}")
        key = k; s = t; e = min(n, t + every); desc = str(r.get("desc", "") or "")
    if key is not None:
        lines.append(f"{s}-{e} | {key} | {desc}")
    return "\n".join(lines)


def call(ask, stage, images, prompt, calls):
    """ask(images, prompt) -> (text, meta). 실패하면 None. calls에 단계·시간·사용량을 남긴다."""
    t0 = time.monotonic()
    try:
        text, meta = ask(images, prompt)
        v = last_json(text or "")
        calls.append(dict(stage=stage, ok=v is not None, s=round(time.monotonic() - t0, 2), meta=meta, text=text))
        return v
    except Exception as e:
        calls.append(dict(stage=stage, ok=False, s=round(time.monotonic() - t0, 2), err=f"{type(e).__name__}: {e}"[:500]))
        return None


def after_read(ask_text, rows, n_frames, seconds, every, calls, dish=""):
    """읽은 줄 rows 다음: 절반 규칙 → 단계 묶기 → 한국어. 앱이 받는 형식 dict를 돌려준다."""
    if len(rows) < n_frames // 2:
        return dict(state="unread", readings=rows)
    st = call(ask_text, "recipe", [], LEAN + "\n\n" + RECIPE.replace("{LOG}", log_text(rows, seconds, every)).replace("{N}", str(seconds)), calls)
    steps = [x for x in (st or {}).get("steps", [])] if isinstance((st or {}).get("steps"), list) else []
    names = []
    if steps:
        lines = "\n".join(f"{i + 1}. {(x.get('step') if isinstance(x, dict) else '') or ''}" for i, x in enumerate(steps)).strip()
        k = call(ask_text, "ko", [], LEAN + "\n\n" + KO.replace("{DISH}", dish.strip() or "unknown").replace("{LINES}", lines), calls)
        if k is not None and isinstance(k.get("ko"), list) and len(k["ko"]) == len(steps):
            names = [str(x) for x in k["ko"]]
    return dict(state="ok" if steps else "empty", readings=rows, recipe=steps, ko=names)


def rows_of(lab):
    """판독 답 → 읽은 줄(t가 있는 것만, 300행과 같음)."""
    out = []
    if lab is not None and isinstance(lab.get("seconds"), list):
        out = [r for r in lab["seconds"] if isinstance(r, dict) and "t" in r]
    return out


def app_flow(ask_img, ask_text, frames, seconds, every=3, dish=""):
    """판독(묶음 사진) → 단계 묶기 → 한국어. frames: [(t, jpeg)]. (나) 27B 길과 (다) 기준 길이 쓴다."""
    calls = []; T = {}
    t0 = time.monotonic()
    sh = sheets(frames)
    T["sheets_s"] = round(time.monotonic() - t0, 2)
    times = [t for t, _ in frames]
    lab = call(ask_img, "read", sh, read_prompt(times, len(sh), every), calls)
    res = after_read(ask_text, rows_of(lab), len(times), seconds, every, calls, dish)
    T["total_s"] = round(time.monotonic() - t0, 2)
    res.update(calls=calls, timing=T, n_frames=len(times), n_sheets=len(sh), seconds=seconds, every=every)
    return res


def complete(res):
    """완주: 앱이 'ok'로 받는 결과(읽은 줄이 절반 이상, 단계 1개 이상)이고 한국어 이름이 단계 수만큼 있다."""
    return res.get("state") == "ok" and len(res.get("ko") or []) == len(res.get("recipe") or []) > 0
