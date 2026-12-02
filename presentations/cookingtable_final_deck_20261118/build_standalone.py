"""index.html + deck.css + deck.js + assets 를 한 파일로 묶는다.

발표 PC에서 인터넷·폴더 구조 없이 더블클릭으로 열 수 있게 글꼴·그림·영상·음성을 data URI로 넣는다.
없는 파일(아직 준비 전인 영상·음성)은 원래 경로를 그대로 두고 목록으로 알려 준다.
사용: python build_standalone.py
"""
import base64
import mimetypes
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "쿠킹테이블_최종발표_단일파일.html"
MIME = {".woff2": "font/woff2", ".ttf": "font/ttf", ".mp3": "audio/mpeg", ".mp4": "video/mp4"}


def data_uri(rel: str, missing: list) -> str:
    path = ROOT / rel
    if not path.is_file():
        missing.append(rel)
        return rel
    mime = MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def main() -> None:
    missing: list = []
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "deck.css").read_text(encoding="utf-8")
    js = (ROOT / "deck.js").read_text(encoding="utf-8")

    css = re.sub(r"url\((assets/[^)\"']+)\)", lambda m: f"url({data_uri(m.group(1), missing)})", css)
    js = re.sub(r"'(assets/[^']+)'", lambda m: "'" + data_uri(m.group(1), missing) + "'", js)
    html = re.sub(r'(src|href|poster|data-[a-z]+)="(assets/[^"]+)"', lambda m: f'{m.group(1)}="{data_uri(m.group(2), missing)}"', html)
    html = html.replace('<link rel="stylesheet" href="deck.css">', f"<style>\n{css}\n</style>")
    html = html.replace('<script src="deck.js"></script>', f"<script>\n{js}\n</script>")

    OUT.write_text(html, encoding="utf-8")
    size = OUT.stat().st_size / 1024 / 1024
    print(f"만듦: {OUT.name} ({size:.1f}MB)")
    if missing:
        print("아직 없는 파일(경로만 남김):", ", ".join(sorted(set(missing))))


if __name__ == "__main__":
    main()
