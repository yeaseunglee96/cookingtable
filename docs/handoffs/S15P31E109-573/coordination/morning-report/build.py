"""사용자가 지정한 밤사이 문서 양식으로 인수 보고서를 생성한다."""
import hashlib
import html
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parent
status = json.loads((root / "status.json").read_text(encoding="utf-8"))
body = (root / "body.fragment.html").read_text(encoding="utf-8")
for key in set(re.findall(r"\{\{(\w+)\}\}", body)):
    if key not in status:
        raise ValueError(f"Missing verified status: {key}")
    body = body.replace("{{" + key + "}}", html.escape(str(status[key])))
style = (root / "reference-style.css").read_text(encoding="utf-8")
license_text = (root / "LINE-Seed-KR-OFL.txt").read_text(encoding="utf-8")
output = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>로보터블 앱과 검수 준비 — 2026년 11월 12일</title><style>' + style + '</style></head><body>' + body + '<!--\n' + license_text.replace('--', '—') + '\n--></body></html>'
target = root / "로보터블_앱과검수_밤사이작업_20261112.html"
target.write_text(output, encoding="utf-8")
print(json.dumps({"file": str(target), "bytes": target.stat().st_size, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}, ensure_ascii=False))
