// 발표 한 파일 HTML 만들기. 저장소 루트(S15P31E109)에서 실행합니다.
//   node docs/templates/presentation/build.js <slides.js> <출력.html>
// slides.js는 { title, slides } 를 내보냅니다(예: example/slides.js). 글꼴·CSS·JS를 모두 HTML 안에 넣어 인터넷 없이 열립니다.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const C = require('./components.js');

const here = __dirname;
const root = path.resolve(here, '../../..');
const [input, output] = process.argv.slice(2);
if (!input || !output) {
  console.error('usage: node docs/templates/presentation/build.js <slides.js> <out.html>');
  process.exit(2);
}
const deck = require(path.resolve(input));
if (!deck.title || !Array.isArray(deck.slides) || !deck.slides.length) throw Error('slides.js must export { title, slides: [...] }');

// 글꼴은 저장소에 이미 있는 Pretendard 한 벌을 씁니다(보고서 변환기와 같은 파일). 새 글꼴 파일을 덱 폴더에 복사하지 않습니다.
const fontFile = path.join(root, 'tools/reports/md_report/fonts/PretendardVariable.woff2');
const font = fs.readFileSync(fontFile).toString('base64');
const read = f => fs.readFileSync(path.join(here, f), 'utf8');
const css = `@font-face{font-family:Pretendard;src:url(data:font/woff2;base64,${font}) format('woff2');font-weight:45 920;font-display:block}\n${read('tokens.css')}\n${read('deck.css')}`;

const body = deck.slides.map((s, i) => C.slide(s, i, deck.slides.length)).join('\n');
const html = `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${C.esc(deck.title)}</title><style>${css}</style></head><body>
<div id="stage"><div id="deck">${body}<div class="c-shutter" aria-hidden="true"><i class="blade top"></i><i class="blade bottom"></i><i class="flash"></i></div><div id="progress" aria-hidden="true"><i></i></div><span id="where"></span></div></div>
<div id="bar"><button id="prev" aria-label="이전 장">← 이전</button><button id="notes">노트 (N)</button><button id="sound" aria-pressed="true" title="셔터 소리">소리 켬</button><button id="next" aria-label="다음 장">다음 →</button></div>
<script>${read('deck.js')}</script></body></html>`;

// 외부 자원 금지: 스크립트·스타일·이미지·글꼴은 모두 이 파일 안에 있어야 합니다.
const external = html.match(/(?:src|href)\s*=\s*["']?(?:https?:)?\/\/|url\(\s*["']?(?:https?:)?\/\/|@import/gi);
if (external) throw Error('external resource reference found: ' + external.slice(0, 3).join(', '));

fs.mkdirSync(path.dirname(path.resolve(output)), { recursive: true });
fs.writeFileSync(output, html);
console.log(`${output}: ${deck.slides.length} slides, ${(Buffer.byteLength(html) / 1048576).toFixed(2)} MiB`);
