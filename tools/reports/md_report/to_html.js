// Blocks -> one self-contained HTML file (figures embedded), light and dark.
// Default look is design E (team decision 2026-10-22, S15P31E109-153): A4 paper on a grey desk, IBM Plex Sans KR,
// grade badge on the 정답 성격 row, no mark before section titles. theme "A" keeps the earlier template A look.
// Layout rules follow the S1 method report HTML (experiments/boundary_detection/20261020_s1bench_unified/tools/build_report_html.py).
"use strict";
const fs = require("fs");
const path = require("path");
const { inline, plain, NUMERIC } = require("./parse");

const CSS = `
:root{--ink:#242b2f;--muted:#6b767c;--line:#d9e1e4;--soft:#eef4f1;--accent:#08715b;--code:#f1f3f4;--bg:#fff;--zebra:#fbfcfc}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--ink:#e4e9eb;--muted:#9aa6ab;--line:#34403f;--soft:#1d2a27;
  --accent:#4fc3a1;--code:#222b2a;--bg:#121716;--zebra:#161d1c}
  :root:not([data-theme="light"]) img{background:#fff;border-radius:4px;padding:6px}}
:root[data-theme="dark"]{--ink:#e4e9eb;--muted:#9aa6ab;--line:#34403f;--soft:#1d2a27;--accent:#4fc3a1;--code:#222b2a;--bg:#121716;--zebra:#161d1c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Pretendard","Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",sans-serif;
  font-size:15px;line-height:1.75;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:880px;margin:0 auto;padding:44px 16px 96px}
h1{font-size:27px;line-height:1.35;margin:0 0 22px;font-weight:700}
h2{font-size:20px;margin:52px 0 14px;padding-bottom:8px;border-bottom:1px solid var(--line);color:var(--accent);font-weight:700}
h3{font-size:16.5px;margin:30px 0 10px;font-weight:700}
p{margin:10px 0}
a{color:var(--accent)}
ul,ol{margin:8px 0 12px;padding-left:22px}
li{margin:4px 0}
li.l1{margin-left:22px}li.l2{margin-left:44px}
code{font-family:Consolas,"D2Coding",monospace;font-size:.88em;background:var(--code);padding:1px 5px;border-radius:4px}
pre{background:var(--code);border-radius:6px;padding:14px 16px;overflow-x:auto;font-size:13px;line-height:1.55}
pre code{background:none;padding:0}
.tbl{overflow-x:auto;margin:14px 0 18px}
table{border-collapse:collapse;width:100%;font-size:13.5px;line-height:1.5}
th,td{border-bottom:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}
th{background:var(--soft);font-weight:700}
tbody tr:nth-child(even) td{background:var(--zebra)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.meta td:first-child{width:160px;color:var(--muted);font-weight:700;background:var(--soft)}
figure{margin:22px 0 6px;text-align:center}
figure img,figure svg{max-width:100%;height:auto}
p.caption{color:var(--muted);font-size:13.5px;text-align:center;margin-top:4px}
p.caption strong{color:var(--ink)}
nav.toc{background:var(--soft);border-radius:8px;padding:14px 20px;margin:20px 0 8px;font-size:14px}
nav.toc .t{font-weight:700;margin-bottom:6px}
nav.toc ul{margin:0;padding:0;list-style:none;columns:2;column-gap:28px}
nav.toc li{margin:2px 0;break-inside:avoid}
nav.toc a{color:var(--ink);text-decoration:none}
hr{border:0;border-top:1px solid var(--line);margin:28px 0}
@media (max-width:640px){nav.toc ul{columns:1}main{padding:26px 16px 64px}h1{font-size:22px}body{font-size:14.5px}}
@media print{@page{size:A4;margin:16mm 15mm}main{max-width:none;padding:0}nav.toc{display:none}
  h2,h3,p.caption{break-after:avoid}figure,tr,pre{break-inside:avoid}body{font-size:10.5pt}}
`;

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function html(text) {
  return inline(text).map((t) => {
    let s = t.kind === "code" ? `<code>${esc(t.text)}</code>`
      : t.kind === "link" ? `<a href="${esc(t.href)}">${esc(t.text)}</a>` : esc(t.text);
    return t.bold ? `<strong>${s}</strong>` : s;
  }).join("");
}

function figure(src, alt, baseDir, warn) {
  const file = path.resolve(baseDir, decodeURIComponent(src));
  let f = file;
  if (!fs.existsSync(f) && /\.png$/i.test(f)) f = f.replace(/\.png$/i, ".svg");
  if (!fs.existsSync(f) && /\.svg$/i.test(f)) f = f.replace(/\.svg$/i, ".png");
  if (!fs.existsSync(f)) { warn(`image not found: ${src}`); return ""; }
  if (/\.svg$/i.test(f)) {
    const svg = fs.readFileSync(f, "utf8").replace(/^[\s\S]*?(<svg[\s>])/, "$1");
    return `<figure role="img" aria-label="${esc(alt)}">${svg}</figure>`;
  }
  const mime = /\.jpe?g$/i.test(f) ? "image/jpeg" : "image/png";
  return `<figure><img alt="${esc(alt)}" src="data:${mime};base64,${fs.readFileSync(f).toString("base64")}"></figure>`;
}

// design E on top of the base (A) rules; colours and fonts from docs/templates/benchmark_report/E_library_report
const THEME_CSS = {
  P: require("./paper").css,
  R: require("./paper").css + require("./reader").css,
  A: "",

};
const THEME_HEAD = {
  P: "",
  R: "",
  A: "",

};

function table(b, theme) {
  const n = b.head.length;
  const num = b.head.map((_, c) => b.align[c] === "right" || (b.rows.length > 0 && b.rows.every((r) => NUMERIC.test(plain(r[c] || "")))));
  const cls = (c) => (num[c] ? ' class="num"' : "");
  const head = b.meta ? "" : `<thead><tr>${b.head.map((h, c) => `<th${cls(c)}>${html(h)}</th>`).join("")}</tr></thead>`;
  // design E: answer grade (A B C D R –) at the start of the 정답 성격 row becomes a badge, as on the E library page
  const cell = (r, c) => {
    const h = html(r[c] || "");
    if (theme === "E" && b.meta && c === 1 && plain(r[0]).replace(/\s/g, "") === "정답성격") return h.replace(/^([A-DR–])(?= )/, '<span class="grade">$1</span>');
    return h;
  };
  const rows = b.rows.map((r) => `<tr>${Array.from({ length: n }, (_, c) => `<td${b.meta ? "" : cls(c)}>${cell(r, c)}</td>`).join("")}</tr>`).join("");
  return `<div class="tbl${b.meta ? " meta" : ""}"><table>${head}<tbody>${rows}</tbody></table></div>`;
}

function toHtml(blocks, { baseDir, outFile, warn = console.warn, theme = "P", motion = true }) {
  if (!(theme in THEME_CSS)) throw new Error(`unknown theme ${theme} (P, R, A)`);
  const sharedPaper = theme === "P" || theme === "R";
  const parts = [], toc = [];
  let title = "", h2 = 0, tocAt = -1;
  for (const b of blocks) {
    if (b.type === "title") { title = plain(b.text); parts.push(`<h1>${html(b.text)}</h1>`); }
    else if (b.type === "h2") { h2++; toc.push({ id: `sec${h2}`, text: plain(b.text) }); parts.push(`<h2 id="sec${h2}">${html(b.text)}</h2>`); }
    else if (b.type === "h3") parts.push(`<h3>${html(b.text)}</h3>`);
    else if (b.type === "table") { parts.push(table(b, theme)); if (b.meta && tocAt < 0) tocAt = parts.length; }
    else if (b.type === "image") parts.push(figure(b.src, b.alt, baseDir, warn));
    else if (b.type === "caption") parts.push(`<p class="caption">${html(b.text)}</p>`);
    else if (b.type === "list") {
      const tag = b.ordered ? "ol" : "ul";
      parts.push(`<${tag}>${b.items.map((it) => `<li${it.level ? ` class="l${it.level}"` : ""}>${html(it.text)}</li>`).join("")}</${tag}>`);
    } else if (b.type === "code") parts.push(`<pre><code>${esc(b.lines.join("\n"))}</code></pre>`);
    else if (b.type === "rule") parts.push("<hr>");
    else parts.push(`<p>${html(b.text)}</p>`);
  }
  if (toc.length >= 3 && !sharedPaper) {
    const nav = `<nav class="toc"><div class="t">목차</div><ul>${toc.map((t) => `<li><a href="#${t.id}">${esc(t.text)}</a></li>`).join("")}</ul></nav>`;
    parts.splice(tocAt >= 0 ? tocAt : Math.min(1, parts.length), 0, nav);
  }
  let content = parts.join("\n");
  if (sharedPaper) {
    const titleAt = parts.findIndex(p => p.startsWith("<h1>"));
    if (titleAt >= 0) parts.splice(titleAt, 1);
    const heroAt = parts.findIndex(p => p.startsWith("<figure"));
    let hero = "";
    if (heroAt >= 0) {
      hero = parts.splice(heroAt, 1)[0];
      if (parts[heroAt] && parts[heroAt].startsWith('<p class="caption">')) hero += parts.splice(heroAt, 1)[0];
    }
    content = `<header class="running-head"><span>ROBOTABLE · Research &amp; Engineering</span><span>Technical Document</span></header><h1 class="paper-title">${esc(title)}</h1><p class="paper-subtitle">방법론 · 데이터 · 모델 · 시스템</p><div class="paper-hero">${hero}</div><article class="paper-body">${parts.join("\n")}</article><footer class="paper-footer"><span>ROBOTABLE</span><span>Web Research Document</span></footer>`;
  }
  const enhancement = motion && sharedPaper ? require("./motion") : { css: "", script: "" };
  const doc = `<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n` +
    `<title>${esc(title)}</title>\n<style>${sharedPaper ? "" : CSS}${enhancement.css}${THEME_CSS[theme]}${sharedPaper ? require("./paper").fontCss() : ""}</style>${THEME_HEAD[theme]}\n</head>\n<body>\n<main>\n${content}\n</main>\n${enhancement.script}\n</body>\n</html>\n`;
  fs.writeFileSync(outFile, theme === "R" ? doc.replace(/[ \t]+$/gm, "") : doc, "utf8");
  return outFile;
}

module.exports = { toHtml, THEMES: Object.keys(THEME_CSS) };
