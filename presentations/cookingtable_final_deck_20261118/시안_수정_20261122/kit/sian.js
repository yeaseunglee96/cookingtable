/* 다섯 안 시안 공통 진행 엔진 (2026-11-22)
   - 장마다 시간 t(ms)로 화면을 그린다. 자동으로 흐르고, → 는 다음 박자(data-keys)로 바로 건너뛴다.
   - 마지막 박자 뒤 → 는 다음 안, ← 는 이전 안, R·Home 은 이 안을 처음부터.
   - 1~9 숫자 = 그 안으로, H = 안 이름표 숨기기, P = 멈춤/다시.
   - 주소 #3@6500 = 3번째 장을 6.5초 순간에 멈춰 보기(캡처용).
   - [data-at=ms] 는 그 순간부터 .in, [data-out=ms] 는 그 순간부터 .out.
   - video[data-sync="배속"][data-from=ms] 는 t에 맞춰 재생 위치를 맞춘다(멈춤 화면에서도 같은 프레임).
   - 장별 연출은 window.SCENES[이름](slide, t) 로 등록(data-scene). */
(() => {
  const deck = document.getElementById('deck');
  const fit = () => { const s = Math.min(innerWidth / 1920, innerHeight / 1080); deck.style.transform = `scale(${s}) translate(-50%,-50%)`; };
  addEventListener('resize', fit); fit();
  const slides = [...deck.querySelectorAll('.slide')];
  const prog = document.createElement('div'); prog.id = 'prog'; document.body.append(prog);
  const help = document.createElement('div'); help.id = 'help'; help.textContent = '→ 다음 · ← 이전 안 · R 처음부터 · H 이름표 · P 멈춤'; document.body.append(help);
  let idx = 0, t0 = performance.now(), frozen = null;
  const keysOf = s => (s.dataset.keys || '0').split(',').map(Number);
  const now = () => frozen !== null ? frozen : performance.now() - t0;

  function show(i, t = 0, freeze = false) {
    idx = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach((s, j) => s.classList.toggle('on', j === idx));
    const s = slides[idx];
    s.classList.add('snap');
    slides.forEach((o, j) => o.querySelectorAll('video').forEach(v => { if (j !== idx) v.pause(); }));
    s.querySelectorAll('video').forEach(v => { if (!v.dataset.sync) { try { v.currentTime = 0; } catch (e) {} v.play().catch(() => {}); } });
    t0 = performance.now() - t; frozen = freeze ? t : null;
    render(true);
    requestAnimationFrame(() => requestAnimationFrame(() => s.classList.remove('snap')));
    history.replaceState(null, '', '#' + (idx + 1));
  }
  function next() {
    const s = slides[idx], t = now(), nk = keysOf(s).find(k => k > t + 60);
    if (nk !== undefined) { if (frozen !== null) frozen = nk; else t0 = performance.now() - nk; }
    else if (idx < slides.length - 1) show(idx + 1);
  }
  function render(force) {
    const s = slides[idx], t = now();
    s.querySelectorAll('[data-at]').forEach(e => e.classList.toggle('in', t >= +e.dataset.at));
    s.querySelectorAll('[data-out]').forEach(e => e.classList.toggle('out', t >= +e.dataset.out));
    s.querySelectorAll('video[data-sync]').forEach(v => {
      if (!v.duration) return;
      const from = +(v.dataset.from || 0), rate = +v.dataset.sync, until = v.dataset.until ? +v.dataset.until : Infinity;
      const tt = Math.min(t, until);
      const w = tt < from ? 0 : (tt - from) / 1000 * rate;
      const want = t >= until ? Math.min(w, v.duration - 0.05) : w % v.duration;
      const run = frozen === null && t >= from && t < until;
      if (!run) { if (!v.paused) v.pause(); if (Math.abs(v.currentTime - want) > 0.04) v.currentTime = want; return; }
      v.playbackRate = rate;
      if (v.paused) v.play().catch(() => {});
      let d = v.currentTime - want; if (d > v.duration / 2) d -= v.duration; if (d < -v.duration / 2) d += v.duration;
      if (Math.abs(d) > 0.3) v.currentTime = want;
    });
    const fn = window.SCENES && window.SCENES[s.dataset.scene];
    if (fn) fn(s, t, frozen !== null);
    const ks = keysOf(s), end = ks[ks.length - 1] || 1;
    prog.style.transform = `scaleX(${Math.min(1, t / end)})`;
  }
  (function loop() { render(); requestAnimationFrame(loop); })();

  addEventListener('keydown', e => {
    const k = e.key;
    if (['ArrowRight', ' ', 'PageDown', 'Enter'].includes(k)) { e.preventDefault(); next(); }
    else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(k)) { e.preventDefault(); show(idx - 1); }
    else if (k === 'r' || k === 'R' || k === 'Home') show(idx);
    else if (k === 'h' || k === 'H') document.body.classList.toggle('nolabel');
    else if (k === 'p' || k === 'P') { if (frozen === null) frozen = now(); else { t0 = performance.now() - frozen; frozen = null; } }
    else if (/^[1-9]$/.test(k)) show(+k - 1);
  });
  deck.addEventListener('click', next);
  window.__sian = { show, next, count: slides.length, now: () => now(), freeze: (i, t) => show(i, t, true) };
  const m = location.hash.match(/^#(\d+)(?:@(\d+))?/);
  if (m) show(+m[1] - 1, m[2] ? +m[2] : 0, !!m[2]); else show(0);
  addEventListener('hashchange', () => { const h = location.hash.match(/^#(\d+)@(\d+)/); if (h) show(+h[1] - 1, +h[2], true); });
})();
