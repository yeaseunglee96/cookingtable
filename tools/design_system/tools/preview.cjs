// 사례 JSON을 사례마다 PNG 한 장으로 찍어 눈으로 확인한다.
//   node tools/preview.cjs <cases.json> <출력 폴더> [사례 id ...]
// Edge(없으면 Chrome) headless로 찍는다. 출력 폴더는 확인용이므로 저장소에 넣지 않는다.
'use strict';
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const Wire = require('../wire.js');

const [, , input, outDir, ...only] = process.argv;
if (!input || !outDir) { console.error('사용법: node tools/preview.cjs <cases.json> <출력 폴더> [id ...]'); process.exit(2); }
const cases = JSON.parse(fs.readFileSync(input, 'utf8'));
fs.mkdirSync(outDir, { recursive: true });
const browsers = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe'
];
const browser = browsers.find(p => fs.existsSync(p));
const fontDir = path.resolve(__dirname, '../assets/fonts').replace(/\\/g, '/');
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

for (const c of cases) {
  if (only.length && !only.includes(c.id)) continue;
  const fw = (c.frame && c.frame.w) || 360, fh = (c.frame && c.frame.h) || 720;
  const panelW = 620, scale = panelW / (fw + 32);
  const svgH = Math.round((fh + 32) * scale);
  const html = `<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:LS;src:url(file:///${fontDir}/LINESeedKR-Rg.woff2);font-weight:400}
@font-face{font-family:LS;src:url(file:///${fontDir}/LINESeedKR-Bd.woff2);font-weight:700}
body{margin:0;padding:24px;font-family:LS,sans-serif;background:#fff;color:#1f1f1f;width:1300px}
h1{font-size:22px;margin:0 0 6px}p{margin:4px 0;font-size:14px;color:#505050}
.row{display:flex;gap:24px;margin-top:14px}.col{width:${panelW}px}.col b{display:block;margin-bottom:6px}
svg{width:${panelW}px;height:${svgH}px;font-family:LS,sans-serif;background:#f5f5f3;border-radius:12px}
li{font-size:14px;margin:3px 0}</style>
<h1>${esc(c.id)} · ${esc(c.title)}</h1><p>문제: ${esc(c.problem)}</p><p>수정: ${esc(c.fix)}</p>
<div class="row"><div class="col"><b>전</b>${Wire.render(c.frame, c.before, '전')}</div><div class="col"><b>후</b>${Wire.render(c.frame, c.after, '후')}</div></div>
<ol>${(c.marks || []).map(m => `<li value="${esc(m.n)}">${esc(m.text)}</li>`).join('')}</ol>`;
  const htmlPath = path.resolve(outDir, `${c.id}.html`);
  fs.writeFileSync(htmlPath, html);
  const height = svgH + 260 + (c.marks || []).length * 24;
  const png = path.resolve(outDir, `${c.id}.png`);
  execFileSync(browser, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--allow-file-access-from-files',
    `--screenshot=${png}`, `--window-size=1350,${height}`, 'file:///' + htmlPath.replace(/\\/g, '/')], { stdio: 'ignore' });
  console.log(png);
}
