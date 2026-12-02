// 발표 레이아웃·부품을 HTML 문자열로 만드는 함수들. build.js와 각 덱의 slides.js가 씁니다.
// 모든 글자는 이스케이프합니다. 강조는 **굵게** 하나만 허용합니다(HTML을 직접 넣지 않음).
'use strict';

const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const md = v => esc(v).replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
// 그래프·범례 색. 순서가 곧 뜻입니다(1번 = 이 덱의 첫 번째 대상). tokens.css의 --ds-data-*와 같은 값입니다.
const DATA = { 1: 'var(--ds-data-1)', 2: 'var(--ds-data-2)', 3: 'var(--ds-data-3)', neutral: 'var(--ds-data-neutral)' };
const color = s => DATA[s] || (() => { throw Error('series must be 1, 2, 3 or "neutral": ' + s); })();

/** 사진 자리표시. 실제 사진 대신 빌드 때 만드는 SVG라 저장소에 이미지 파일이 필요 없습니다. */
function placeholder(label, tone = 0) {
  const tones = [['#2B2D33', '#4A4E57'], ['#3A3328', '#6B5A43'], ['#26323A', '#46606E'], ['#33293A', '#5B4A6B']];
  const [a, b] = tones[tone % tones.length];
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs>`
    + `<rect width="800" height="500" fill="url(#g)"/><g fill="none" stroke="#ffffff" stroke-opacity=".35" stroke-width="6"><rect x="330" y="190" width="140" height="100" rx="14"/><circle cx="400" cy="240" r="30"/></g>`
    + `<text x="400" y="350" text-anchor="middle" font-family="sans-serif" font-size="28" fill="#ffffff" fill-opacity=".7">${esc(label)}</text></svg>`;
  return 'data:image/svg+xml;base64,' + Buffer.from(svg).toString('base64');
}

// ── 부품 ──
const pill = text => text ? `<span class="ds-pill">${esc(text)}</span>` : '';
const title = (lines, hero) => `<h${hero ? 1 : 2} class="ds-title${hero ? ' ds-hero' : ''}">${[].concat(lines).map((l, i) => `<span${i ? ' class="sub"' : ''}>${md(l)}</span>`).join('')}</h${hero ? 1 : 2}>`;

/** 사진+설명: {src, alt, caption, fill} */
function photo(p) {
  if (!/^data:image\//.test(p.src)) throw Error('photo.src must be a data: URI (no external files): ' + String(p.src).slice(0, 40));
  return `<figure class="c-photo${p.fill ? ' fill' : ''}"><img src="${p.src}" alt="${esc(p.alt || p.caption)}">${p.caption ? `<figcaption>${esc(p.caption)}</figcaption>` : ''}</figure>`;
}

/** 큰 숫자: [{label, value, unit, delta: {text, up}, basis}] — basis에는 측정 조건을 씁니다. */
function stats(items, opt = {}) {
  const one = s => `<div class="c-stat"><span class="lab">${esc(s.label)}</span><span class="val">${esc(s.value)}${s.unit ? `<small>${esc(s.unit)}</small>` : ''}`
    + `${s.delta ? `<i class="delta${s.delta.up ? ' up' : ''}">${s.delta.up ? '▲' : '▼'} ${esc(s.delta.text)}</i>` : ''}</span>${s.basis ? `<span class="bas">${esc(s.basis)}</span>` : ''}</div>`;
  return `<div class="c-stats${opt.row ? ' row' : ''} n${items.length}" style="--n:${items.length}">${items.map(one).join('')}</div>`;
}

/** 비교 표: {caption, columns, rows, pick(강조할 열 번호), numeric(오른쪽 정렬할 열 번호들)}. 칸은 글자 또는 {yes}/{no}. */
function table(t) {
  const cls = (i, extra = '') => [extra, i === t.pick ? 'pick' : '', (t.numeric || []).includes(i) ? 'num' : ''].filter(Boolean).join(' ');
  const cell = (c, i) => {
    const mark = c && typeof c === 'object' ? (c.yes != null ? 'mark-yes' : 'mark-no') : '';
    const text = c && typeof c === 'object' ? (c.yes ?? c.no) : c;
    return i === 0 ? `<th scope="row">${md(text)}</th>` : `<td class="${cls(i, mark)}">${md(text)}</td>`;
  };
  return `<table class="c-table">${t.caption ? `<caption>${esc(t.caption)}</caption>` : ''}<thead><tr>${t.columns.map((c, i) => `<th scope="col" class="${cls(i)}">${esc(c)}</th>`).join('')}</tr></thead>`
    + `<tbody>${t.rows.map(r => `<tr>${r.map(cell).join('')}</tr>`).join('')}</tbody></table>`;
}

const legend = series => `<div class="c-legend">${series.map(s => `<span><i style="background:${color(s.color)}"></i>${esc(s.name)}</span>`).join('')}</div>`;

/** 가로 막대: {caption, unit, items: [{label, sub, value, text, series}], series: [{name, color}]}. 값은 막대 끝에 직접 적습니다(text가 있으면 그 글자로). */
function bars(c) {
  const W = 420, BW = 250, X = 110, max = c.max ?? Math.max(...c.items.map(i => i.value)), H = 34 + c.items.length * 56;
  const rows = c.items.map((it, i) => {
    const y = 24 + i * 56, w = Math.max(2, it.value / max * BW);
    return `<g><title>${esc(it.label)}${it.sub ? ' (' + esc(it.sub) + ')' : ''}: ${esc(it.text ?? it.value)}${esc(c.unit || '')}</title>`
      + `<text x="${X - 14}" y="${y + 15}" text-anchor="end" font-size="15" font-weight="700">${esc(it.label)}</text>`
      + (it.sub ? `<text x="${X - 14}" y="${y + 33}" text-anchor="end" font-size="12" class="t-muted">${esc(it.sub)}</text>` : '')
      + `<rect class="hit" x="${X}" y="${y}" width="${BW}" height="32" fill="transparent"/>`
      + `<rect class="mark" x="${X}" y="${y + 4}" width="${w}" height="22" rx="4" fill="${color(it.series)}"/>`
      + `<text x="${X + w + 8}" y="${y + 21}" font-size="16" font-weight="700">${esc(it.text ?? it.value)}</text></g>`;
  }).join('');
  return `<figure class="c-chart">${c.caption ? `<figcaption>${esc(c.caption)}</figcaption>` : ''}<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(c.caption || '막대 그래프')}">`
    + `<line class="axis" x1="${X}" y1="16" x2="${X}" y2="${H - 14}"/>${rows}${c.unit ? `<text x="${X}" y="${H}" font-size="12" class="t-muted">단위: ${esc(c.unit)}</text>` : ''}</svg>`
    + `${c.series && c.series.length > 1 ? legend(c.series) : ''}</figure>`;
}

/** 점(시간축) 그래프: {caption, axis: {max, ticks, label}, rows: [{label, sub, series, points}], series}. 줄마다 점 개수를 오른쪽에 적습니다. */
function dots(c) {
  const X0 = 150, W = 600, x = t => X0 + t / c.axis.max * W, top = 40, gap = 72, base = top + (c.rows.length - 1) * gap + 30, H = base + 50;
  const rows = c.rows.map((r, i) => {
    const y = top + i * gap;
    return `<g><text x="${X0 - 14}" y="${y + 5}" text-anchor="end" font-size="15" font-weight="700">${esc(r.label)}</text>`
      + (r.sub ? `<text x="${X0 - 14}" y="${y + 23}" text-anchor="end" font-size="12" class="t-muted">${esc(r.sub)}</text>` : '')
      + `<line class="axis" x1="${X0}" y1="${y}" x2="${X0 + W}" y2="${y}" stroke-width="2"/>`
      + r.points.map(t => `<g><title>${esc(r.label)} ${esc(t)}${esc(c.axis.unit || '')}</title><circle class="hit" cx="${x(t)}" cy="${y}" r="12" fill="transparent"/><circle class="mark" cx="${x(t)}" cy="${y}" r="6" fill="${color(r.series)}" stroke="var(--ds-bg)" stroke-width="2"/></g>`).join('')
      + `<text x="${X0 + W + 14}" y="${y + 5}" font-size="16" font-weight="700">${r.points.length}개</text></g>`;
  }).join('');
  const ticks = c.axis.ticks.map(t => `<line class="axis" x1="${x(t)}" y1="${base}" x2="${x(t)}" y2="${base + 6}"/><text x="${x(t)}" y="${base + 22}" text-anchor="middle" font-size="12" class="t-muted">${esc(t)}</text>`).join('');
  return `<figure class="c-chart">${c.caption ? `<figcaption>${esc(c.caption)}</figcaption>` : ''}<svg viewBox="0 0 ${X0 + W + 70} ${H}" role="img" aria-label="${esc(c.caption || '점 그래프')}">`
    + `${rows}<line class="axis" x1="${X0}" y1="${base}" x2="${X0 + W}" y2="${base}"/>${ticks}`
    + `<text x="${X0 + W / 2}" y="${base + 44}" text-anchor="middle" font-size="12" class="t-muted">${esc(c.axis.label)}</text></svg>`
    + `${c.series && c.series.length > 1 ? legend(c.series) : ''}</figure>`;
}

/** 단계 흐름: [{title, text, note, state: 'ok'|'bad'}]. 상태는 색과 함께 ✓/✕ 글자로도 보입니다. */
function flow(steps) {
  return `<div class="c-flow">${steps.map((s, i) => `<div class="c-step${s.state ? ' ' + s.state : ''}"><span class="sn">${i + 1}</span><h3>${md(s.title)}</h3><p>${md(s.text)}</p>`
    + `${s.note ? `<p class="note">${s.state === 'ok' ? '✓ ' : s.state === 'bad' ? '✕ ' : ''}${md(s.note)}</p>` : ''}</div>${i < steps.length - 1 ? '<span class="c-arrow" aria-hidden="true">→</span>' : ''}`).join('')}</div>`;
}

/** 사진 띠: [{src, caption}] — 셔터 장에서 한 장씩 찍혀 나옵니다. */
function strip(shots) {
  return `<div class="c-strip" style="--n:${shots.length}">${shots.map(s => `<figure><img src="${s.src}" alt="${esc(s.caption)}"><figcaption>${esc(s.caption)}</figcaption></figure>`).join('')}</div>`;
}

// ── 레이아웃 ──
const blocks = bs => `<div class="ds-blocks">${bs.map(([h, p]) => `<div><h3>${md(h)}</h3><p>${md(p)}</p></div>`).join('')}</div>`;
const list = items => `<ul class="ds-list">${items.map(([h, p]) => `<li><div><b>${md(h)}</b><span>${md(p)}</span></div><i aria-hidden="true">✦</i></li>`).join('')}</ul>`;
const LAYOUTS = {
  cover: s => `<div class="left">${pill(s.tag)}${title(s.title, true)}${s.lead ? `<p class="ds-lead">${md(s.lead)}</p>` : ''}`
    + `<div class="meta">${(s.meta || []).map(([k, v]) => `<div><b>${esc(v)}</b>${esc(k)}</div>`).join('')}</div></div><div class="right">${s.right || ''}</div>`,
  section: s => `<div class="wrap"><div class="no">${esc(s.no)}</div>${title(s.title, true)}${s.lead ? `<p class="ds-lead">${md(s.lead)}</p>` : ''}</div>`,
  bodyA: s => `<div class="left">${pill(s.tag)}${title(s.title)}${blocks(s.blocks)}</div><div class="right">${s.right || ''}</div>`,
  bodyB: s => `<div class="left">${pill(s.tag)}${title(s.title, true)}${s.lead ? `<p class="ds-lead">${md(s.lead)}</p>` : ''}${s.list ? list(s.list) : ''}</div><div class="right">${s.right || ''}</div>`,
  wide: s => `<div class="head">${pill(s.tag)}${title(s.title)}</div><div class="body${s.cols ? ' cols-' + s.cols : ''}">${[].concat(s.body).join('')}</div>`,
  closing: s => `<div class="wrap">${pill(s.tag)}${title(s.title, true)}${s.lead ? `<p class="ds-lead">${md(s.lead)}</p>` : ''}`
    + `${s.buttons ? `<div class="ds-buttons">${s.buttons.map((b, i) => `<span class="ds-button${i ? ' sec' : ''}">${esc(b)}</span>`).join('')}</div>` : ''}${s.list ? list(s.list) : ''}</div>`,
};
// 레이아웃마다 기본 바탕: 표지·장 구분·본문 B·마무리는 어두운 장(B), 나머지는 밝은 장(A).
const THEME = { cover: 'dark', section: 'dark', bodyA: 'light', bodyB: 'dark', wide: 'light', closing: 'dark' };

function slide(s, i, total) {
  if (!LAYOUTS[s.layout]) throw Error('unknown layout: ' + s.layout);
  const theme = s.theme || THEME[s.layout];
  const notes = `<aside class="notes"><b>발표자 노트</b>${(s.notes || []).map(n => `<p>${esc(n)}</p>`).join('')}</aside>`;
  return `<section class="slide ds-${theme} l-${s.layout.replace(/[A-Z]/g, m => '-' + m.toLowerCase())}"${s.transition ? ` data-transition="${esc(s.transition)}"` : ''} aria-label="${i + 1} / ${total}">`
    + `${LAYOUTS[s.layout](s)}${s.foot ? `<p class="ds-foot">${md(s.foot)}</p>` : ''}${notes}</section>`;
}

module.exports = { esc, md, placeholder, photo, stats, table, bars, dots, flow, strip, slide, LAYOUTS, THEME };
