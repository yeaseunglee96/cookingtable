"""발표 덱 가독성 점검: 모든 장을 끝 박자까지 펼친 뒤
① 글자끼리 겹침 ② 화면 밖으로 나감·잘림 ③ 너무 작은 글자 ④ 글자와 바탕의 명암 대비를 잰다."""
import sys, json
from playwright.sync_api import sync_playwright

JS = r"""
() => {
  const s = document.querySelector('.slide.on');
  const W = 1920, H = 1080;
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const parse = str => { const m = str.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const op = e => { let o = 1; for (let x = e; x && x !== document.body; x = x.parentElement) { const cs = getComputedStyle(x); if (cs.display === 'none' || cs.visibility === 'hidden') return 0; o *= +cs.opacity; } return o; };
  const bgOf = e => {
    let layers = [];
    for (let x = e; x; x = x.parentElement) {
      const cs = getComputedStyle(x);
      if (cs.backgroundImage !== 'none' && !/linear-gradient\(135deg/.test(cs.backgroundImage)) return null;
      if (x.matches && x.matches('.slide.vbg, .slide.photo')) return null;
      if (x === s && s.querySelector('.bleed, video.bgv, .fullimg')) return null;
      const c = parse(cs.backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= .99) break; }
      if (x === s) { if (!layers.length || layers[layers.length - 1][3] < .99) layers.push([251, 246, 236, 1]); break; }
    }
    let r = layers.pop() || [251, 246, 236, 1];
    while (layers.length) { const c = layers.pop(); r = [0, 1, 2].map(i => c[i] * c[3] + r[i] * (1 - c[3])).concat(1); }
    return r;
  };
  // 이 장에 실제로 보이는 글자 조각
  const items = [];
  const walker = document.createTreeWalker(s, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const t = walker.currentNode; if (!t.textContent.trim()) continue;
    const e = t.parentElement; if (!e || e.closest('aside, script, style, .notes')) continue;
    const o = op(e); if (o < .35) continue;
    const rg = document.createRange(); rg.selectNodeContents(t);
    let clip = { left: -1e5, top: -1e5, right: 1e5, bottom: 1e5 };
    for (let x = e; x && x !== s.parentElement; x = x.parentElement) { const c = getComputedStyle(x); if (c.overflow !== 'visible' || c.clipPath !== 'none') { const b = x.getBoundingClientRect(); clip = { left: Math.max(clip.left, b.left), top: Math.max(clip.top, b.top), right: Math.min(clip.right, b.right), bottom: Math.min(clip.bottom, b.bottom) }; } }
    const rs = [...rg.getClientRects()].map(r => ({ left: Math.max(r.left, clip.left), top: Math.max(r.top, clip.top), right: Math.min(r.right, clip.right), bottom: Math.min(r.bottom, clip.bottom) })).filter(r => r.right - r.left > 1 && r.bottom - r.top > 1).map(r => ({ ...r, width: r.right - r.left, height: r.bottom - r.top })); if (!rs.length) continue;
    const r = rs.reduce((a, b) => ({ left: Math.min(a.left, b.left), top: Math.min(a.top, b.top), right: Math.max(a.right, b.right), bottom: Math.max(a.bottom, b.bottom) }));
    const cs = getComputedStyle(e);
    items.push({ e, t: t.textContent.trim().slice(0, 28), r, rs, fs: parseFloat(cs.fontSize), color: parse(cs.color), o });
  }
  const res = { overlap: [], out: [], clip: [], small: [], contrast: [] };
  const inter = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
    const A = items[i], B = items[j]; if (A.e === B.e || A.e.contains(B.e) || B.e.contains(A.e)) continue;
    const blk = x => { for (let y = x; y; y = y.parentElement) { const d = getComputedStyle(y).display; if (!d.startsWith('inline')) return y; } };
    if (blk(A.e) === blk(B.e)) continue;
    let ov = 0; for (const a of A.rs) for (const b of B.rs) ov += inter(a, b);
    const area = r => (r.right - r.left) * (r.bottom - r.top);
    const small = Math.min(...[A, B].map(x => x.rs.reduce((q, r) => q + r.width * r.height, 0)));
    if (ov > 40 && ov / small > .08) res.overlap.push(`"${A.t}" ↔ "${B.t}" (${Math.round(ov / small * 100)}%)`);
  }
  for (const it of items) {
    const r = it.r;
    if (r.left < -2 || r.top < -2 || r.right > W + 2 || r.bottom > H + 2) res.out.push(`"${it.t}" (${Math.round(r.left)},${Math.round(r.top)}~${Math.round(r.right)},${Math.round(r.bottom)})`);
    if (it.fs < 24 && !it.e.closest('.sheet, .pnum, #pnum')) res.small.push(`"${it.t}" ${it.fs}px`);
    const bg = bgOf(it.e);
    if (bg && it.color) {
      const a = it.color[3] * it.o; const c = [0, 1, 2].map(i => it.color[i] * a + bg[i] * (1 - a));
      const L1 = lum(c), L2 = lum(bg); const cr = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
      const bold = +getComputedStyle(it.e).fontWeight >= 700; const need = (it.fs >= 32 || (bold && it.fs >= 24)) ? 3 : 4.5;
      if (cr < need) res.contrast.push(`"${it.t}" ${cr.toFixed(2)} (기준 ${need}, ${it.fs}px)`);
    }
  }
  // 상자 밖으로 잘린 글자
  for (const e of s.querySelectorAll('*')) {
    if (e.closest('aside')) continue; const cs = getComputedStyle(e);
    if ((cs.overflow === 'hidden' || cs.textOverflow === 'ellipsis') && e.scrollWidth > e.clientWidth + 2 && e.textContent.trim() && op(e) > .35 && !e.querySelector('img,video,svg,i'))
      res.clip.push(`"${e.textContent.trim().slice(0, 28)}" ${e.scrollWidth}>${e.clientWidth}`);
  }
  return res;
}
"""

out = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome')
    pg = b.new_page(viewport={'width': 1920, 'height': 1080})
    pg.goto('http://localhost:8893/index.html#1'); pg.wait_for_timeout(1500)
    n = pg.evaluate('__deck.count')
    report = {}
    for i in range(n):
        pg.evaluate(f'__deck.show({i}, true)'); pg.wait_for_timeout(2600)
        r = pg.evaluate(JS)
        r = {k: v for k, v in r.items() if v}
        if r: report[i + 1] = r
    b.close()
json.dump(report, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
open(out + '.txt', 'w', encoding='utf-8').write(chr(10).join(f'{k} {a}: {x}' for k, v in report.items() for a, xs in v.items() for x in xs))
tot = {k: sum(len(v.get(k, [])) for v in report.values()) for k in ['overlap', 'out', 'clip', 'small', 'contrast']}
print(n, 'slides', tot)
