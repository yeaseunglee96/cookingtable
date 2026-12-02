"""S15P31E109-807 측정 키트 1/2 (PC, 모델 호출 없음): 영상에서 앱 서버와 같은 1fps 사진과 묶음 사진을 만든다.

- 사진: AnalysisOriginalProcessor.extract와 같은 ffmpeg 명령(fps=1/1:round=up:start_time=0, -q:v 3).
- 묶음 사진: StepReader.sheets와 같은 규칙. 칸 가로 448, 세로 = round(448*H/W), 4열 x 3행, 흰 바탕,
  칸 왼쪽 위 96x34 검은 상자에 노란 "<초>s"(굵은 글꼴 26). JPEG 품질 75(Java ImageIO 기본값과 같은 값).
  글꼴과 JPEG 바이트는 Java와 조금 다를 수 있지만, 그림 크기(=입력 토큰 수)는 같다.
- 구간: 묶음 사진 16장(사진 192장)마다 하나. StepReader의 chunkSize와 같다.
python make_sheets.py <영상> <출력 폴더>
출력: <출력>/sheets/<k>.jpg, <출력>/meta.json(times, chunks[[from,to)], 영상 sha256, 가로·세로)
"""
import hashlib, json, pathlib, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

TILE_W, PER_SHEET, SHEETS_PER_CHUNK = 448, 12, 16


def font():
    for f in ("C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, 26)
        except OSError:
            pass
    return ImageFont.load_default()


def main():
    video, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video),
                        "-vf", "fps=1/1:round=up:start_time=0", "-q:v", "3", str(pathlib.Path(tmp) / "frame-%04d.jpg")], check=True)
        frames = sorted(pathlib.Path(tmp).glob("frame-*.jpg"))
        times = list(range(len(frames)))
        f = font()
        w0, h0 = Image.open(frames[0]).size
        for k in range(0, len(frames), PER_SHEET):
            tiles = []
            for p in frames[k:k + PER_SHEET]:
                src = Image.open(p).convert("RGB")
                h = max(1, round(TILE_W * src.height / src.width))
                tiles.append(src.resize((TILE_W, h), Image.BILINEAR))
            h = tiles[0].height
            sheet = Image.new("RGB", (4 * TILE_W, 3 * h), "white")
            d = ImageDraw.Draw(sheet)
            for i, t in enumerate(tiles):
                x, y = (i % 4) * TILE_W, (i // 4) * h
                sheet.paste(t, (x, y))
                d.rectangle([x, y, x + 95, y + 33], fill="black")
                d.text((x + 6, y + 27), f"{times[k + i]}s", fill=(255, 255, 0), font=f, anchor="ls")
            sheet.save(out / "sheets" / f"{k // PER_SHEET}.jpg", quality=75)
    step = PER_SHEET * SHEETS_PER_CHUNK
    chunks = [[a, min(len(times), a + step)] for a in range(0, len(times), step)]
    meta = {"video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(), "width": w0, "height": h0,
            "frames": len(times), "times": times, "every": 1, "per_sheet": PER_SHEET, "sheets_per_chunk": SHEETS_PER_CHUNK,
            "chunks": chunks, "tile": [TILE_W, round(TILE_W * h0 / w0)]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    print(video.name, len(times), "frames", len(chunks), "chunks", meta["tile"])


if __name__ == "__main__":
    main()
