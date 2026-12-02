"""Build a single-file gallery from existing SVGs; no model/plot recomputation."""
import argparse
import base64
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def data_uri(path, mime):
    return f'data:{mime};base64,' + base64.b64encode(Path(path).read_bytes()).decode('ascii')


def write_gallery(run, names):
    run = Path(run)
    names = list(names)
    if len(names) != len(set(names)):
        raise ValueError('Duplicate chart names')
    font = data_uri(HERE/'fonts/Pretendard-Regular.ttf', 'font/ttf')
    figures = ['pipeline', *names]
    cards = []
    for index, name in enumerate(figures):
        title = '분석 파이프라인' if name == 'pipeline' else name.replace('_first_boundary', ' · 첫 참조 경계 주변 확대')
        source = data_uri(run/'figures'/f'{name}.svg', 'image/svg+xml')
        cards.append(f'<section id="chart-{index}"><h2>{html.escape(title)}</h2>'
                     f'<img src="{source}" alt="{html.escape(title, quote=True)}" '
                     f'data-source-svg="{html.escape(name, quote=True)}.svg"></section>')
    links = ''.join(f'<a href="#chart-{i}">{"파이프라인" if i == 0 else str(i)}</a>' for i in range(len(figures)))
    report = html.escape((run/'report.md').read_text(encoding='utf-8'))
    page = f'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TCN·KTS 실제 신호 곡선</title><style>
@font-face{{font-family:Pretendard;src:url("{font}") format("truetype");font-display:swap}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{font-family:Pretendard,sans-serif;margin:0;background:#f8fafc;color:#0f172a}}
main{{max-width:1800px;margin:auto;padding:28px}}h1{{font-size:clamp(24px,3vw,36px);margin-top:0}}p{{line-height:1.7}}
.notice{{background:#e0f2fe;padding:12px 16px;border-radius:10px}}nav{{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0}}
a{{color:#075985}}nav a{{background:white;border:1px solid #cbd5e1;border-radius:8px;padding:7px 12px;text-decoration:none}}
section,details{{background:white;padding:16px;margin:24px 0;border:1px solid #cbd5e1;border-radius:12px}}
section{{scroll-margin-top:16px}}img{{display:block;width:100%;height:auto}}h2{{font-size:18px;margin:0 0 12px}}
summary{{cursor:pointer;font-size:18px}}pre{{font:inherit;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere}}
@media(max-width:600px){{main{{padding:12px}}section{{padding:8px}}}}
</style></head><body><main>
<h1>Gemma·TCN·KTS 실제 신호 곡선</h1>
<p>개인 reviewed:true 참조 · 개발테스트6편 전부 · 전체 영상과 첫 참조 경계 주변 확대. 선택·학습 후 그린 설명용 그래프입니다.</p>
<p class="notice">차트 {len(figures)}개와 Pretendard 글꼴을 이 파일에 포함했습니다. 이 HTML 하나만 열면 모든 차트를 볼 수 있습니다.</p>
<nav aria-label="차트 바로가기">{links}<a href="#report">결과 보고서</a></nav>
{''.join(cards)}
<details id="report"><summary>결과 보고서 원문 펼치기</summary><pre>{report}</pre></details>
</main></body></html>'''
    target = run/'gallery.html'
    target.write_text(page, encoding='utf-8')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', default='signal_context_v1')
    args = parser.parse_args()
    run = Path(args.run)
    if not run.is_absolute():
        run = HERE/'runs'/run
    manifest = json.loads((run/'split_manifest.json').read_text(encoding='utf-8'))
    names = [name for video in manifest['test'] for name in (video['id'], video['id']+'_first_boundary')]
    print(write_gallery(run, names))
