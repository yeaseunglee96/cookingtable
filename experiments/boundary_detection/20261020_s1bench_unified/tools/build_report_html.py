"""Render report/S1_후보검출_방법별_특성_보고서.md as one self-contained HTML file (figures embedded).

    python tools/build_report_html.py
"""
from __future__ import annotations

import base64
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "report" / "S1_후보검출_방법별_특성_보고서.md"
OUT = SRC.with_suffix(".html")

CSS = """
:root{--ink:#1d2327;--muted:#5b6670;--line:#dde3e7;--soft:#f5f7f8;--accent:#08715b;--code:#f1f3f4}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:var(--ink);
  font-family:"Pretendard","Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif;
  font-size:15px;line-height:1.75;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:880px;margin:0 auto;padding:48px 24px 96px}
h1{font-size:28px;line-height:1.35;margin:0 0 24px;font-weight:700;letter-spacing:-0.01em}
h2{font-size:20px;margin:56px 0 14px;padding-bottom:8px;border-bottom:2px solid var(--ink);font-weight:700}
h3{font-size:16.5px;margin:32px 0 10px;font-weight:700}
p{margin:10px 0}
strong{font-weight:700}
ul,ol{margin:8px 0 12px;padding-left:22px}
li{margin:4px 0}
code{font-family:Consolas,"D2Coding",monospace;font-size:0.88em;background:var(--code);padding:1px 5px;border-radius:4px}
pre{background:var(--code);border-radius:6px;padding:14px 16px;overflow-x:auto;font-size:13px;line-height:1.55}
pre code{background:none;padding:0}
table{border-collapse:collapse;width:100%;margin:14px 0 18px;font-size:13.5px;line-height:1.5}
th,td{border-bottom:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top;overflow-wrap:normal}
th{background:var(--soft);font-weight:700;border-bottom:1.5px solid #b9c3c9}
tbody tr:nth-child(even) td{background:#fbfcfc}
.tbl,.meta{overflow-x:auto}
.wide table{font-size:12.5px;min-width:640px}
.wide td:nth-child(2){min-width:150px}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
td.num{white-space:nowrap}
img{display:block;max-width:100%;height:auto;margin:22px auto 6px}
p.caption{color:var(--muted);font-size:13.5px;margin-top:4px}
p.caption strong{color:var(--ink)}
.meta table{font-size:13.5px}
.meta thead{display:none}
.meta td:first-child{width:150px;color:var(--muted);white-space:nowrap}
nav.toc{background:var(--soft);border-radius:8px;padding:14px 20px;margin:22px 0 8px;font-size:14px}
nav.toc .t{font-weight:700;margin-bottom:6px}
nav.toc ul{margin:0;padding:0;list-style:none;columns:2;column-gap:28px}
nav.toc li{margin:2px 0;break-inside:avoid}
nav.toc a{color:var(--ink);text-decoration:none}
nav.toc a:hover{text-decoration:underline}
@media (max-width:640px){nav.toc ul{columns:1}main{padding:28px 16px 64px}h1{font-size:23px}body{font-size:14.5px}}
@media print{@page{size:A4;margin:16mm 15mm}main{max-width:none;padding:0}nav.toc{display:none}
  h2{break-after:avoid}img,table,pre{break-inside:avoid}body{font-size:10.5pt}}
"""


def embed_images(html: str) -> str:
    def repl(m):
        src = m.group(1)
        p = (SRC.parent / src).resolve()
        if p.exists() and p.suffix.lower() == ".png":
            data = base64.b64encode(p.read_bytes()).decode()
            return f'src="data:image/png;base64,{data}"'
        return m.group(0)
    return re.sub(r'src="([^"]+)"', repl, html)


NUM = re.compile(r"^[−+\-]?[0-9][0-9.,/ %초]*$")


def align_numeric_columns(m) -> str:
    """Right-align a column only when every body cell in it is a number."""
    table = m.group(0)
    rows = re.findall(r"<tr>(.*?)</tr>", table, flags=re.S)
    body_rows = [re.findall(r"<td[^>]*>(.*?)</td>", r, flags=re.S) for r in rows]
    body_rows = [r for r in body_rows if r]
    if not body_rows:
        return table
    ncol = max(len(r) for r in body_rows)
    numeric = [all(c < len(r) and NUM.match(re.sub(r"</?strong>", "", r[c]).strip()) for r in body_rows) for c in range(ncol)]
    if not any(numeric):
        return table

    def fix_row(rm):
        k = -1

        def cell(cm):
            nonlocal k
            k += 1
            tag, attrs = cm.group(1), cm.group(2) or ""
            if k < ncol and numeric[k]:
                return f'<{tag} class="num"{attrs}>'
            return cm.group(0)
        return re.sub(r"<(td|th)( [^>]*)?>", cell, rm.group(0))
    return re.sub(r"<tr>.*?</tr>", fix_row, table, flags=re.S)


def main():
    md = SRC.read_text(encoding="utf-8")
    title = md.splitlines()[0].lstrip("# ").strip()
    conv = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"],
                             extension_configs={"toc": {"toc_depth": "2"}})
    body = conv.convert(md)
    # captions: paragraphs that start with a bold "그림"
    body = re.sub(r"<p><strong>(그림 [^<]*)</strong>", r'<p class="caption"><strong>\1</strong>', body)
    # every table scrolls on its own on small screens; the first one is the metadata block
    count = iter(range(10_000))

    def wrap(m):
        table = align_numeric_columns(m)
        ncols = len(re.findall(r"<th[ >]", table.split("</thead>")[0]))
        cls = "meta" if next(count) == 0 else ("tbl wide" if ncols >= 6 else "tbl")
        return f'<div class="{cls}">{table}</div>'
    body = re.sub(r"<table>.*?</table>", wrap, body, flags=re.S)
    # table of contents (h2 only) after the metadata block
    toc_items = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
    toc = '<nav class="toc"><div class="t">목차</div><ul>' + "".join(
        f'<li><a href="#{i}">{t}</a></li>' for i, t in toc_items) + "</ul></nav>"
    body = body.replace("</table></div>", "</table></div>\n" + toc, 1)
    html = (f'<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{title}</title>\n'
            f"<style>{CSS}</style>\n</head>\n<body>\n<main>\n{embed_images(body)}\n</main>\n</body>\n</html>\n")
    OUT.write_text(html, encoding="utf-8")
    print("wrote", OUT, f"{len(html) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
