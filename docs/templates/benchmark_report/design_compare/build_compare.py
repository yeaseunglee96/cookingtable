"""Design comparison (S15P31E109-140): one real report rendered in each template look (A, B2, C, D, E).

The report HTML comes from the shared converter (tools/reports/md_report, design A). The other looks override
its CSS with the colours and fonts of each template's own sample in docs/templates/benchmark_report/. They are
approximations for comparing designs with the same content, not the original samples (linked from the page).

    python docs/templates/benchmark_report/design_compare/build_compare.py
"""
import re
import subprocess
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
SRC_MD = ROOT / "research/decisions/20261021_S2_확인판독_실험결과.md"

with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(["node", str(ROOT / "tools/reports/md_report/build.js"), str(SRC_MD), "--html", "--rules", "none", "--theme", "A", "--out-dir", tmp],
                   check=True, stdout=subprocess.DEVNULL)
    base = (Path(tmp) / (SRC_MD.stem + ".html")).read_text(encoding="utf-8")
# the report sits in research/decisions; make its relative links work from this folder
base = re.sub(r'href="(?!https?:|#)([^"]+)"', lambda m: f'href="../../../../research/decisions/{m.group(1)}"', base)

FONTS = {
    "noto": '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&family=IBM+Plex+Mono:wght@400;500&display=swap">',
    "plex": '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+KR:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap">',
}

# colours and fonts from B2_mono_readable, C_research_sheet, D_bento and E_library_report samples
THEMES = {
    "A": ("A · 기본", "", ""),
    "B2": ("B2 · 모노톤 가독성", FONTS["noto"], """
:root,:root:not([data-theme="light"]){--ink:#1f2123;--muted:#55595d;--line:#b9bdc0;--soft:#e6e7e7;--accent:#1f2123;--code:#ececeb;--bg:#f7f7f6;--zebra:#f1f1f0}
body{font-family:"Noto Sans KR","Malgun Gothic",sans-serif;font-size:15.5px}
h1{font-weight:900;letter-spacing:-.02em}
h2{color:var(--ink);border:0;border-top:3px solid var(--ink);padding-top:10px;font-weight:900}
h2::before{content:"□ ";font-weight:400}
th{background:var(--ink);color:#fff}
td.num{font-family:"IBM Plex Mono",Consolas,monospace}
figure svg,figure img{filter:grayscale(1)}
nav.toc{background:transparent;border:1px solid var(--line)}
"""),
    "C": ("C · 연구 노트", FONTS["plex"], """
:root,:root:not([data-theme="light"]){--ink:#16201f;--muted:#44504e;--line:#d8dddb;--soft:#fbe6da;--accent:#d2561c;--code:#eef1ef;--bg:#f5f6f4;--zebra:#f9faf9}
body{font-family:"IBM Plex Sans KR","Malgun Gothic",sans-serif}
h1{border-left:6px solid var(--accent);padding-left:14px}
h2{color:var(--ink);border:0;padding:0 0 0 12px;border-left:4px solid var(--accent)}
h3{color:var(--accent)}
td.num,code{font-family:"IBM Plex Mono",Consolas,monospace}
th{background:var(--soft)}
nav.toc{background:#fff;border:1px dashed var(--accent)}
"""),
    "D": ("D · 벤토 카드", FONTS["noto"], """
:root,:root:not([data-theme="light"]){--ink:#111;--muted:#4a4a48;--line:#e6e5e2;--soft:#f4f3f0;--accent:#1f9d55;--code:#f4f3f0;--bg:#edecea;--zebra:#fafaf8}
body{font-family:"Pretendard","Noto Sans KR","Malgun Gothic",sans-serif}
main{max-width:960px}
h1{font-size:30px;font-weight:900;letter-spacing:-.02em}
h2{border:0;color:var(--ink);font-size:22px;font-weight:900;margin-top:40px}
main>p,main>ul,main>ol,main>.tbl,main>figure,main>pre,nav.toc{background:#fff;border-radius:16px;padding:16px 20px;box-shadow:0 1px 0 rgba(0,0,0,.04)}
main>ul,main>ol{padding-left:40px}
main>.tbl table{margin:0}
td.num{font-family:"IBM Plex Mono",Consolas,monospace;font-weight:600}
"""),
    "E": ("E · 라이브러리 + A4", FONTS["plex"], """
:root,:root:not([data-theme="light"]){--ink:#14181f;--muted:#7a828f;--line:#e2e5ea;--soft:#f3f5f8;--accent:#2a78d6;--code:#f3f5f8;--bg:#e9ebef;--zebra:#fafbfc}
body{font-family:"IBM Plex Sans KR","Pretendard","Malgun Gothic",sans-serif}
main{background:#fff;max-width:820px;margin:28px auto;padding:48px 56px 72px;box-shadow:0 2px 16px rgba(20,24,31,.12);border-radius:4px}
h1{font-weight:700}
h2{color:var(--ink);border-bottom:1px solid var(--line);font-size:18px}
td.num,code{font-family:"IBM Plex Mono",Consolas,monospace}
.grade{display:inline-block;min-width:22px;text-align:center;font:600 12px/20px "IBM Plex Mono",Consolas,monospace;color:#fff;background:#434b58;border-radius:4px;margin-right:6px}
@media (max-width:640px){main{padding:24px 16px;margin:0;box-shadow:none}}
"""),
}

# neutral descriptions only; the page collects opinions, it does not recommend
NOTES = {
    "A": ("진녹색 강조 한 가지, 회색 머리 표와 목차 상자. 공용 변환기의 기본 모양.", "../A_default/README.md", "A안 README와 Word 양식(HTML 시안 없음)"),
    "B2": ("흑백, 검은 표 머리, □ 절 표시. 그림도 흑백으로 바뀜(흑백 인쇄 기준).", "../B2_mono_readable/benchmark-report-mono-b2.html", "B2 원래 시안"),
    "C": ("주황 강조, 제목·절 왼쪽 굵은 선, 연한 주황 표 머리.", "../C_research_sheet/benchmark-report-c.html", "C 원래 시안"),
    "D": ("회색 바탕 위 블록마다 흰 카드, 큰 제목.", "../D_bento/benchmark-report-bento.html", "D 원래 시안"),
    "E": ("회색 책상 위 A4 종이, 정답 등급 배지. 실험 목록 페이지(library.html)와 같은 톤. 팀 확정 디자인(절 제목 앞 § 표시는 빼기로 함).", "../E_library_report/report.html", "E 원래 시안(보고서)"),
}


def themed(key):
    name, font, css = THEMES[key]
    html = base
    if key == "E":  # grade badge on the answer-grade cell, as in the E library page
        html = re.sub(r"(<td>정답 성격</td><td>)([A-DR–]) ", r'\1<span class="grade">\2</span>', html)
    html = html.replace("</style>", css + "</style>" + font, 1)
    return html.replace("<title>", f"<title>[{name}] ", 1)


for k in THEMES:
    (OUT / f"theme_{k}.html").write_text(themed(k), encoding="utf-8")

tabs = "".join(f'<button data-k="{k}"{" class=on" if k == "A" else ""}>{THEMES[k][0]}</button>' for k in THEMES)
notes = "".join(f'<div class="note" data-k="{k}"{"" if k == "A" else " hidden"}><b>{THEMES[k][0]}</b> {d} <a href="{href}" target="_blank">{lab} 열기</a></div>'
                for k, (d, href, lab) in NOTES.items())
compare = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>보고서 디자인 비교</title>
<style>
:root{{--ink:#242b2f;--muted:#6b767c;--line:#d9e1e4;--bg:#f6f8f8;--card:#fff;--on:#08715b}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--ink:#e4e9eb;--muted:#9aa6ab;--line:#34403f;--bg:#121716;--card:#1a2120;--on:#4fc3a1}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 "Malgun Gothic",sans-serif}}
header{{padding:16px;max-width:1200px;margin:0 auto}}h1{{font-size:20px;margin:0 0 4px}}p.s{{margin:0 0 10px;color:var(--muted);font-size:14px}}
p.q{{margin:0 0 12px;font-size:14px;padding:8px 12px;border-left:3px solid var(--on);background:var(--card)}}
.tabs{{display:flex;flex-wrap:wrap;gap:8px}}
button{{font:inherit;padding:7px 14px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}}
button.on{{background:var(--on);border-color:var(--on);color:#fff}}
.note{{margin-top:10px;padding:10px 14px;background:var(--card);border:1px solid var(--line);border-radius:8px;font-size:14px}}
.note a{{color:var(--on)}}
iframe{{display:block;width:100%;max-width:1200px;height:calc(100vh - 230px);min-height:520px;margin:0 auto;border:1px solid var(--line);border-radius:8px;background:#fff}}
.wrap{{padding:0 16px 16px}}
</style></head><body>
<header><h1>보고서 디자인 비교</h1>
<p class="s">같은 실제 문서(S2 확인 판독 결과, S15P31E109-127)를 A~E 안의 색·글꼴·배치로 바꿔 본 것입니다. 내용은 모두 같습니다. B2~E는 각 시안의 색·글꼴을 따른 근사이며, 원래 시안은 아래 설명의 링크로 볼 수 있습니다.</p>
<p class="q"><b>의견 부탁드립니다:</b> ① 실험 보고서 본문 ② 실험 목록 페이지 ③ 발표·요약 1쪽에 각각 어느 안이 읽기 좋은지. 결정은 내용 규칙(v2.1)을 먼저 정한 뒤에 합니다.</p>
<div class="tabs">{tabs}</div>{notes}</header>
<div class="wrap"><iframe id="f" src="theme_A.html" title="미리보기"></iframe></div>
<script>
document.querySelectorAll('button').forEach(b=>b.onclick=()=>{{
  document.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('.note').forEach(n=>n.hidden=n.dataset.k!==b.dataset.k);
  document.getElementById('f').src='theme_'+b.dataset.k+'.html';}});
</script></body></html>"""
(OUT / "index.html").write_text(compare, encoding="utf-8")
print("wrote", sorted(p.name for p in OUT.glob("*.html")))
