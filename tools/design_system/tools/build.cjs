// 교과서(Markdown)와 사례(cases/group*.json)를 묶어 data.js 하나로 만든다.
//   node tools/build.cjs
// 교과서: 이 폴더의 textbook.md (원본은 작업 폴더 rules/ui-design-textbook.md — 고치면 여기에도 복사한다)
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const BOOK = path.join(ROOT, 'textbook.md');
const md = fs.readFileSync(BOOK, 'utf8');

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const ID = /^[A-Za-z0-9_-]{11}$/;

// 한 줄 안의 꾸밈: **굵게**, `코드`, [영상ID, 영상ID 외] → 영상 링크
function inline(text) {
  let s = esc(text);
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/\[([^\]]+)\]/g, (all, inner) => {
    const parts = inner.split(/,\s*/);
    const ids = parts.map(p => p.replace(/\s*외.*$/, '').trim());
    if (!ids.some(id => ID.test(id))) return all;
    const links = parts.map((p, i) => ID.test(ids[i])
      ? `<a class="src" href="https://www.youtube.com/watch?v=${ids[i]}" target="_blank" rel="noopener">${ids[i]}</a>${esc(p.slice(ids[i].length))}`
      : p).join(', ');
    return `<span class="srcs">${links}</span>`;
  });
  return s;
}

// 아주 작은 Markdown 변환기 — 교과서가 쓰는 문법(제목·문단·목록·표·구분선)만 다룬다.
function toHtml(lines) {
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim() || line.trim() === '---') { i++; continue; }
    let m;
    if ((m = line.match(/^###\s+(.*)/))) { out.push(`<h3>${inline(m[1])}</h3>`); i++; continue; }
    if (line.startsWith('|')) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith('|')) { rows.push(lines[i]); i++; }
      const cells = r => r.replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      const head = cells(rows[0]);
      const body = rows.slice(2).map(cells);
      out.push('<div class="table"><table><thead><tr>' + head.map(h => `<th>${inline(h)}</th>`).join('') + '</tr></thead><tbody>' +
        body.map(r => '<tr>' + r.map(c => `<td>${inline(c)}</td>`).join('') + '</tr>').join('') + '</tbody></table></div>');
      continue;
    }
    if (/^\d+\.\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s/.test(lines[i])) { items.push(lines[i].replace(/^\d+\.\s+/, '')); i++; }
      out.push('<ol>' + items.map(t => `<li>${inline(t)}</li>`).join('') + '</ol>');
      continue;
    }
    if (/^[-*]\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^[-*]\s/.test(lines[i])) { items.push(lines[i].replace(/^[-*]\s+/, '')); i++; }
      out.push('<ul>' + items.map(t => `<li>${inline(t)}</li>`).join('') + '</ul>');
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(#|\||\d+\.\s|[-*]\s|---)/.test(lines[i])) { para.push(lines[i]); i++; }
    out.push(`<p>${inline(para.join(' '))}</p>`);
  }
  return out.join('\n');
}

// "## n장. 제목" 단위로 자른다. 머리말은 intro.
const all = md.split(/\r?\n/);
const chapters = [];
let cur = { key: 'intro', title: '머리말', lines: [] };
for (const line of all) {
  const m = line.match(/^##\s+(.*)/);
  if (m) {
    chapters.push(cur);
    const t = m[1];
    const num = t.match(/^(\d+)장\.\s*(.*)/);
    const app = t.match(/^부록\s*([A-Z])\.\s*(.*)/);
    cur = num ? { key: 'ch' + num[1], no: Number(num[1]), title: num[2], lines: [] }
      : app ? { key: 'ap' + app[1], no: '부록 ' + app[1], title: app[2], lines: [] }
      : { key: 'x' + chapters.length, title: t, lines: [] };
    continue;
  }
  if (/^#\s/.test(line)) continue;
  cur.lines.push(line);
}
chapters.push(cur);
// 장마다 첫 번호 목록과 첫 표는 따로도 넘긴다(원칙 12개·검토 순서·수치 표를 화면 부품으로 쓰려고).
function firstList(lines) {
  const items = [];
  let i = lines.findIndex(l => /^\d+\.\s/.test(l));
  if (i < 0) return items;
  while (i < lines.length && /^\d+\.\s/.test(lines[i])) { items.push(inline(lines[i].replace(/^\d+\.\s+/, ''))); i++; }
  return items;
}
function firstTable(lines) {
  const rows = lines.filter(l => l.startsWith('|'));
  const end = rows.length ? lines.indexOf(rows[0]) : -1;
  if (end < 0) return null;
  const block = [];
  for (let i = end; i < lines.length && lines[i].startsWith('|'); i++) block.push(lines[i]);
  const cells = r => r.replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim()));
  return { head: cells(block[0]), rows: block.slice(2).map(cells) };
}
const book = chapters.map(c => ({ key: c.key, no: c.no ?? null, title: c.title, html: toHtml(c.lines), items: firstList(c.lines), table: firstTable(c.lines) }));

// 사례
const caseDir = path.join(ROOT, 'cases');
// 인자로 사례 파일을 더 줄 수 있다(시험용).
const files = fs.readdirSync(caseDir).filter(f => /^group\d+\.json$/.test(f)).sort()
  .concat(process.argv.slice(2).map(f => path.relative(caseDir, path.resolve(f))));
const cases = [];
const seen = new Set();
const titles = {};
for (const line of all) {
  const m = line.match(/^\|\s*([A-Za-z0-9_-]{11})\s*\|\s*(.+?)\s*\|$/);
  if (m) titles[m[1]] = m[2];
}
for (const f of files) {
  for (const c of JSON.parse(fs.readFileSync(path.join(caseDir, f), 'utf8'))) {
    if (seen.has(c.id)) throw new Error(`사례 id 중복: ${c.id} (${f})`);
    seen.add(c.id);
    for (const k of ['id', 'video', 'title', 'problem', 'fix', 'frame', 'before', 'after']) {
      if (c[k] === undefined) throw new Error(`${f} ${c.id}: ${k} 없음`);
    }
    cases.push({ ...c, topic: titles[c.video] || '' });
  }
}

// 장 순서로, 같은 장 안에서는 영상·사례 id 순서로
cases.sort((a, b) => a.chapter - b.chapter || a.id.localeCompare(b.id));
const data = { built: new Date().toISOString().slice(0, 10), book, cases };
fs.writeFileSync(path.join(ROOT, 'data.js'), 'window.DS=' + JSON.stringify(data) + ';\n');
console.log(`data.js: 장 ${book.length}개, 사례 ${cases.length}개 (${files.join(', ') || '사례 파일 없음'})`);
