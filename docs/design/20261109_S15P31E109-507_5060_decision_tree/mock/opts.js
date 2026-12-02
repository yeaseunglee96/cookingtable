// Shared options for every 5060 mock, so the decision tree can show what each pick looks like.
// URL params: tabs=3|4 (D3) · rank=home|me|none (D1-C / D2) · ink=a|b (D11) · pt=cash|split|same (D10)
//             scale=1|1.3 (phone "larger text") · bigbtn=1 (D4-C in-app text button)
(function () {
  const q = new URLSearchParams(location.search);
  const css = [];
  // D11 body text colour: a = current v3 ink2, b = one step darker (same cocoa hue)
  if (q.get('ink') === 'a') css.push(':root{--ink2:#6b564a}');
  // D3 tab count: 4 = add 설정 back to the bar
  if (q.get('tabs') === '4') {
    const bar = document.querySelector('.tabs');
    if (bar && !bar.querySelector('.set')) {
      const a = document.createElement('a'); a.href = '#'; a.className = 'set'; a.innerHTML = '<span>⚙</span>설정';
      bar.insertBefore(a, bar.querySelector('.cap')); css.push('.tabs a{font-size:13px}');
    }
    document.querySelectorAll('.gear').forEach(g => g.style.visibility = 'hidden');
  }
  // D2 / D1-C ranking: where the weekly rank shows
  const rank = q.get('rank') || 'me';
  document.body.classList.toggle('rankhome', rank === 'home');
  document.querySelectorAll('.rank-me').forEach(e => e.style.display = rank === 'me' ? '' : 'none');
  if (rank === 'none') document.querySelectorAll('.rank-me-stat').forEach(e => e.remove());
  // D10 naming of the two point kinds
  const pt = q.get('pt') || 'same';
  const T = {
    cash:  { home: '받을 수 있는 포인트 <b>3,200원</b> · 오늘 찍으면 <b>+500원</b>', me: ['받을 수 있는 포인트', '3,200원'], mission: '+200원' },
    split: { home: '요리 점수 <b>1,250점</b> · 포인트 <b>3,200원</b>', me: ['포인트 (1P = 1원)', '3,200원'], mission: '+200점' },
    same:  { home: '모은 포인트 <b>1,250P</b> · 오늘 찍으면 <b>+100P</b>', me: ['모은 포인트', '1,250P'], mission: '+200P' },
  }[pt] || null;
  if (T) {
    document.querySelectorAll('[data-pt=home]').forEach(e => e.innerHTML = T.home);
    document.querySelectorAll('[data-pt=me]').forEach(e => { e.querySelector('small').textContent = T.me[0]; e.querySelector('.amt').textContent = T.me[1]; });
    document.querySelectorAll('[data-pt=mission]').forEach(e => e.textContent = T.mission);
  }
  // points page: cash shown in 원 when the two kinds are named apart
  if (pt !== 'same' && document.body.dataset.page === 'points') {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
    while ((n = w.nextNode())) n.textContent = n.textContent.replace(/(\d[\d,]*)P(?![a-zA-Z])/g, '$1원').replace('1원 = 1원', '1P = 1원');
  }
  // D4-C: an in-app text-size button in the header
  if (q.get('bigbtn') === '1') {
    const top = document.querySelector('.top, .head');
    if (top && !top.querySelector('.bigbtn')) {
      const b = document.createElement('button'); b.className = 'bigbtn'; b.textContent = '가 가+';
      b.style.cssText = 'height:44px;padding:0 14px;border-radius:12px;border:1px solid #ede3da;background:#fff;font:inherit;font-size:16px;font-weight:700;margin-left:auto;margin-right:6px';
      const last = top.lastElementChild; top.insertBefore(b, last);
    }
  }
  if (css.length) { const s = document.createElement('style'); s.textContent = css.join('\n'); document.head.appendChild(s); }
  // phone "larger text": scale every element's font size and line height once, after layout
  const k = parseFloat(q.get('scale') || '1');
  if (k !== 1) {
    const els = [...document.querySelectorAll('body *')];
    const orig = els.map(el => { const cs = getComputedStyle(el); return [parseFloat(cs.fontSize), cs.lineHeight]; });
    els.forEach((el, i) => { const [fs, lh] = orig[i]; el.style.fontSize = (fs * k) + 'px'; if (lh.endsWith('px')) el.style.lineHeight = (parseFloat(lh) * k) + 'px'; });
  }
})();
