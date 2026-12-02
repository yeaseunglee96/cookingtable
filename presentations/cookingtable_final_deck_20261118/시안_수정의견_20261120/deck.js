// 쿠킹테이블 최종 발표 덱
// 조작: → 스페이스 PageDown 클릭 = 다음 박자 · ← PageUp = 이전 장 · N 메모 · T 시간 · B 검은 화면 · F/F5 전체 화면 · Home 처음 · 주소 #5 = 5장부터
(() => {
  const deck = document.getElementById('deck');
  const slides = [...deck.querySelectorAll('.slide')];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const D = ms => (reduce ? 0 : ms);
  const notesBox = document.getElementById('notes');
  const clock = document.getElementById('clock');
  const timer = document.getElementById('timer');
  const black = document.getElementById('black');
  const TOTAL = slides.reduce((a, s) => a + +(s.dataset.sec || 0), 0);
  let idx = 0, beat = 0, t0 = null;

  function fit() {
    const s = Math.min(innerWidth / 1920, innerHeight / 1080);
    deck.style.transform = `scale(${s}) translate(-50%,-50%)`;
  }
  addEventListener('resize', fit); fit();

  // 키네틱 제목: 단어 단위로 감싸기 (<br>, 강조 span 유지)
  deck.querySelectorAll('.kt').forEach(el => {
    let i = 0;
    const wrap = node => {
      [...node.childNodes].forEach(n => {
        if (n.nodeType === 3) {
          const frag = document.createDocumentFragment();
          n.textContent.split(/(\s+)/).forEach(part => {
            if (!part) return;
            if (/^\s+$/.test(part)) { frag.append(document.createTextNode(' ')); return; }
            const w = document.createElement('span'); w.className = 'w';
            const inner = document.createElement('span'); inner.textContent = part; inner.style.setProperty('--i', i++);
            w.append(inner); frag.append(w);
          });
          n.replaceWith(frag);
        } else if (n.nodeType === 1 && n.tagName !== 'BR') wrap(n);
      });
    };
    wrap(el);
  });


  // 글자 하나씩 튀어 올라 박히는 제목(.kc): 0.075초 간격, 박힐 때 살짝 눌렸다 펴짐
  deck.querySelectorAll('.kc').forEach(el => {
    let i = 0;
    const wrap = node => [...node.childNodes].forEach(n => {
      if (n.nodeType === 3) {
        const f = document.createDocumentFragment();
        [...n.textContent].forEach(ch => {
          if (/\s/.test(ch)) { f.append(document.createTextNode(ch)); return; }
          const sp = document.createElement('span'); sp.className = 'ch'; sp.textContent = ch; sp.style.setProperty('--i', i++); f.append(sp);
        });
        n.replaceWith(f);
      } else if (n.nodeType === 1 && n.tagName !== 'BR') wrap(n);
    });
    wrap(el);
  });
  // 어두운 질문 장 뒤로 흐르는 큰 외곽선 글자
  deck.querySelectorAll('.slide.dark.flow').forEach(s => {
    const w = s.dataset.bg || 'COOKING TABLE';
    const d = document.createElement('div'); d.className = 'bgword';
    d.textContent = `${w} · ${w} · ${w} · ${w} · `;
    s.prepend(d);
  });


  // 미미 눈 깜빡임: 구간 표지에서만, 3~5초마다 0.14초
  deck.querySelectorAll('.mimi-wrap[data-blink]').forEach(w => {
    const base = w.querySelector('img');
    const b = document.createElement('img'); b.className = 'mimi blink'; b.src = w.dataset.blink; b.alt = '';
    w.append(b);
    const sync = () => { b.style.height = base.offsetHeight + 'px'; };
    base.addEventListener('load', sync); sync();
    const loop = () => {
      if (!reduce && w.closest('.slide').classList.contains('on')) { w.classList.add('blinking'); setTimeout(() => w.classList.remove('blinking'), 140); }
      setTimeout(loop, 3000 + Math.random() * 2000);
    };
    setTimeout(loop, 1800);
  });

  // 머리 줄과 쪽수
  slides.forEach((s, i) => {
    const c = document.createElement('div');
    c.className = 'chrome';
    const [no, ...rest] = (s.dataset.part || '').split(' ');
    c.innerHTML = `<span class="part">${no ? `<b>${no}</b>${rest.join(' ')}` : ''}</span><span>쿠킹테이블 · 부울경 E109</span>`;
    s.prepend(c);
    const p = document.createElement('div');
    p.className = 'pageno';
    p.textContent = `${String(i + 1).padStart(2, '0')} / ${slides.length}`;
    s.append(p);
  });

  const maxBeat = s => {
    let m = 0;
    s.querySelectorAll('[data-b]').forEach(e => (m = Math.max(m, +e.dataset.b)));
    if (s.dataset.fx === 'appflow') m = Math.max(m, s.querySelectorAll('.steps li').length - 1);
    if (s.dataset.fx === 'arch') m = Math.max(m, 6);
    if (s.dataset.fx === 'carousel') m = Math.max(m, 2);
    if (s.dataset.fx === 'opening' || s.dataset.fx === 'closing') m = Math.max(m, 1);
    if (s.dataset.fx === 'bars') m = Math.max(m, 1);
    return m;
  };

  // 숫자 굴림: .count를 자리별 세로 기둥으로 바꿔 두고, 등장 때 목표 숫자까지 굴림
  deck.querySelectorAll('.count').forEach(el => {
    const txt = (+el.dataset.to).toFixed(+(el.dataset.dec || 0));
    el.classList.add('odo'); el.textContent = '';
    const digits = [...txt].filter(c => /\d/.test(c)).length;
    let k = 0;
    [...txt].forEach(c => {
      const dg = document.createElement('span'); dg.className = 'dg';
      const ph = document.createElement('span'); ph.className = 'ph'; ph.textContent = c; dg.append(ph);
      if (/\d/.test(c)) {
        const loops = 1 + Math.min(2, Math.floor(k * 2 / Math.max(1, digits - 1 || 1)));
        const col = document.createElement('span'); col.className = 'col';
        const seq = []; for (let r = 0; r < loops; r++) for (let d = 0; d < 10; d++) seq.push(d); seq.push(+c);
        seq.forEach(d => { const x = document.createElement('span'); x.textContent = d; col.append(x); });
        col.dataset.n = seq.length;
        col.style.setProperty('--dur', (1.0 + k * 0.18) + 's');
        col.style.setProperty('--dl', (k * 0.06) + 's');
        dg.append(col); ph.style.visibility = 'hidden';
        k++;
      } else { ph.style.visibility = 'visible'; }
      el.append(dg);
    });
  });
  function resetCount(root) {
    root.querySelectorAll('.odo').forEach(el => {
      el.classList.add('snap');
      el.querySelectorAll('.col').forEach(c => (c.style.transform = 'translateY(0)'));
      void el.offsetWidth; el.classList.remove('snap');
    });
  }
  function countUp(root) {
    const list = root.classList && root.classList.contains('odo') ? [root] : [...root.querySelectorAll('.odo')];
    list.forEach(el => el.querySelectorAll('.col').forEach(c => {
      const n = +c.dataset.n;
      c.style.transform = `translateY(${(-100 * (n - 1) / n).toFixed(4)}%)`;
    }));
  }

  function reveal(s, b, stagger = true) {
    const els = [...s.querySelectorAll(`[data-b="${b}"]`)];
    els.forEach((el, i) => setTimeout(() => {
      el.classList.add('in');
      countUp(el);
      el.querySelectorAll('.bar').forEach(x => x.classList.add('grow'));
    }, stagger ? D(i * 80) : 0));
  }

  // ── 장면별 연출 ──
  const fx = {
    video: {
      // 2장 프로젝트 영상: 들어오면 전체 화면으로 바꾸고 소리와 함께 처음부터 재생.
      // 반복하지 않아서 끝나면 마지막 장면에 멈춰 있고, 다음 장은 발표자가 눌러야 넘어간다
      enter(s) {
        const v = s.querySelector('video'); if (!v) return;
        if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
        const hide = () => { const p = s.querySelector('.placeholder'); if (p) p.style.display = 'none'; };
        v.loop = false; v.muted = false; v.currentTime = 0;
        // 키·클릭 없이(주소 #2로 바로 열기 등) 들어오면 크롬이 소리 재생을 막으므로, 그때만 소리 없이라도 재생
        v.play().then(hide).catch(() => { v.muted = true; v.play().then(hide).catch(() => {}); });
        v.onerror = () => {};
      },
      leave(s) { const v = s.querySelector('video'); if (v) v.pause(); }
    },
    appflow: {
      // 화면마다 누를 자리 (폰 화면 안 비율 x, y) — 다음 화면으로 넘어가기 위해 누르는 곳
      TAP: { home: [.5, .53], analyze: [.5, .92], result: [.4, .78], edit: [.5, .68], card: [.19, .91], blog: [.9, .11], short: [.08, .04], me: [.5, .2] },
      enter(s) {
        const c = s.querySelector('.bigcursor'); c.style.transition = 'none'; c.style.setProperty('--x', '1500px'); c.style.setProperty('--y', '1100px');
        void c.offsetWidth; c.style.transition = '';
        this.show(s, 0);
      },
      show(s, b) {
        const lis = [...s.querySelectorAll('.steps li')];
        lis.forEach((li, i) => li.classList.toggle('cur', i === b));
        const shot = lis[b] && lis[b].dataset.shot;
        s.querySelectorAll('.phone img').forEach(img => img.classList.toggle('show', img.dataset.shot === shot));
      },
      async beat(s, b) {
        const lis = [...s.querySelectorAll('.steps li')];
        const prevShot = lis[b - 1] && lis[b - 1].dataset.shot;
        const phone = s.querySelector('.phone'), c = s.querySelector('.bigcursor'), rp = s.querySelector('.ripple');
        const [fx_, fy] = this.TAP[prevShot] || [.5, .5];
        const x = phone.offsetLeft + 14 + 392 * fx_, y = phone.offsetTop + 14 + 872 * fy;
        if (reduce) { this.show(s, b); return; }
        c.style.setProperty('--x', (x - 6) + 'px'); c.style.setProperty('--y', (y - 4) + 'px');
        await new Promise(r => setTimeout(r, 720));
        c.classList.add('press'); rp.style.left = x + 'px'; rp.style.top = y + 'px';
        rp.classList.remove('go'); void rp.offsetWidth; rp.classList.add('go');
        await new Promise(r => setTimeout(r, 140));
        c.classList.remove('press');
        this.show(s, b);
      }
    },
    particles: {
      enter(s) {
        cancelAnimationFrame(this.raf);
        s.querySelector('.pcv').getContext('2d').clearRect(0, 0, 1920, 1080);
        document.fonts.load('800 150px P').finally(() => { if (slides[idx] === s) this.run(s); });
      },
      run(s) {
        const cv = s.querySelector('.pcv'), ctx = cv.getContext('2d');
        // 글자 모양을 캔버스에 그려 픽셀을 읽어 착지점으로 사용
        const off = document.createElement('canvas'); off.width = 1920; off.height = 1080;
        const o = off.getContext('2d'); o.fillStyle = '#fff'; o.textBaseline = 'middle';
        o.font = '800 150px P, sans-serif';
        const lines = (s.dataset.text || '').split('|');
        lines.forEach((t, i) => o.fillText(t, 120, 400 + i * 190));
        const d = o.getImageData(0, 0, 1920, 1080).data, pts = [];
        for (let y = 0; y < 1080; y += 6) for (let x = 0; x < 1920; x += 6) if (d[(y * 1920 + x) * 4 + 3] > 128) pts.push([x, y, lines.length > 1 && y > 400 + 95 ? 1 : 0]);
        const P = pts.map(([tx, ty, line2]) => {
          const a = Math.random() * Math.PI * 2, r = 1100 + Math.random() * 500;
          return { x: 960 + Math.cos(a) * r, y: 540 + Math.sin(a) * r, tx, ty, d: Math.random() * .5, s: 1.6 + Math.random() * 2.2, hot: line2 };
        });
        const t0 = performance.now(), DUR = reduce ? 1 : 2200;
        const ease = k => 1 - Math.pow(1 - k, 4);
        const frame = now => {
          const t = (now - t0) / DUR;
          ctx.clearRect(0, 0, 1920, 1080);
          for (const p of P) {
            const k = Math.max(0, Math.min(1, (t - p.d) / (1 - p.d * .6))), e = ease(k);
            const sw = (1 - e) * 2.2, cx = p.x + (p.tx - p.x) * e, cy = p.y + (p.ty - p.y) * e;
            const rx = 960 + (cx - 960) * Math.cos(sw) - (cy - 540) * Math.sin(sw), ry = 540 + (cx - 960) * Math.sin(sw) + (cy - 540) * Math.cos(sw);
            ctx.fillStyle = p.hot ? `rgba(226,98,27,${.35 + .65 * e})` : `rgba(251,246,236,${.3 + .7 * e})`;
            ctx.fillRect(rx, ry, p.s, p.s);
          }
          // 완성 순간 빛줄기 한 번
          if (t > 1 && t < 1.5) {
            const sx = 120 + (t - 1) / .5 * 1800, g = ctx.createLinearGradient(sx - 160, 0, sx + 160, 0);
            g.addColorStop(0, 'rgba(255,212,90,0)'); g.addColorStop(.5, 'rgba(255,212,90,.35)'); g.addColorStop(1, 'rgba(255,212,90,0)');
            ctx.fillStyle = g; ctx.fillRect(sx - 160, 280, 320, 420);
          }
          // 다 모이면 실제 글자가 또렷하게 떠오름
          if (t > 1.05) {
            ctx.globalAlpha = Math.min(1, (t - 1.05) / .45);
            ctx.font = '800 150px P, sans-serif'; ctx.textBaseline = 'middle';
            lines.forEach((tx, i) => { ctx.fillStyle = i === 1 ? '#E2621B' : '#FBF6EC'; ctx.fillText(tx, 120, 400 + i * 190); });
            ctx.globalAlpha = 1;
          }
          if (t < 1.6 && slides[idx] === s) this.raf = requestAnimationFrame(frame);
        };
        this.raf = requestAnimationFrame(frame);
      }
    },
    arch: {
      enter(s) { this.beat(s, 0); },
      beat(s, b) { s.querySelectorAll('.blk').forEach(x => x.classList.toggle('on', +x.dataset.k <= b)); }
    },
    bars: {
      enter(s) { s.querySelectorAll('.bar').forEach(x => x.classList.remove('grow')); },
      beat(s, b) { if (b === 1) s.querySelectorAll('.bar').forEach(x => x.classList.add('grow')); }
    },
    // 실제 영상이 돌고, 재생 위치가 지나간 단계가 하나씩 찍힘
    opening: {
      enter(s) { const l = s.querySelector('.logo-anim'); l.classList.remove('up'); },
      beat(s, b) { if (b >= 1) s.querySelector('.logo-anim').classList.add('up'); }
    },
    pipeline: {
      enter(s) {
        const v = s.querySelector('.pv'), segs = [...s.querySelectorAll('.seg')], head = s.querySelector('.head'), clk = s.querySelector('.vclock');
        segs.forEach(x => x.classList.remove('done'));
        cancelAnimationFrame(this.raf);
        v.currentTime = 0; v.playbackRate = 3.2;
        const tick = () => {
          const real = Math.min(270, v.currentTime * 13.5);
          head.style.left = (real / 270 * 100) + '%';
          clk.textContent = `${Math.floor(real / 60)}:${String(Math.floor(real % 60)).padStart(2, '0')}`;
          segs.forEach(x => { if (real >= +x.dataset.e - 0.5) x.classList.add('done'); });
          const ci = segs.findIndex(x => real < +x.dataset.e - 0.5); const cur = segs[ci < 0 ? segs.length - 1 : ci];
          const lab = s.querySelector('.curlab'); if (lab && cur) lab.innerHTML = `<b class="m">${segs.indexOf(cur) + 1} / ${segs.length}</b><span>${cur.textContent}</span>`;
          if (slides[idx] === s && !v.ended) this.raf = requestAnimationFrame(tick);
          else if (v.ended) segs.forEach(x => x.classList.add('done'));
        };
        v.play().then(() => (this.raf = requestAnimationFrame(tick))).catch(() => segs.forEach(x => x.classList.add('done')));
      }
    },
    // 덤벨: 앞 점에서 뒤 점으로 선이 뻗고 숫자가 따라 오름
    dumbbell: {
      enter(s) {
        const d = s.querySelector('.dumb'), a = +d.dataset.a, b = +d.dataset.b2;
        const line = d.querySelector('.dline'), db = d.querySelector('.db'), da = d.querySelector('.da'), num = d.querySelector('.dcount');
        const from = +da.querySelector('.m').textContent, to = +num.dataset.to;
        [line, db].forEach(x => x.getAnimations().forEach(an => an.cancel()));
        // 위치는 처음에 한 번 정하고, 움직임은 transform만 씀
        da.style.left = a + '%'; db.style.left = a + '%';
        line.style.left = a + '%'; line.style.width = (b - a) + '%'; line.style.transform = 'scaleX(0)';
        num.textContent = from.toFixed(3);
        const px = (b - a) / 100 * d.offsetWidth;
        const dur = D(1200), delay = D(450), opt = { duration: dur, delay, easing: 'cubic-bezier(.3,.1,.2,1)', fill: 'forwards' };
        line.animate([{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], opt);
        db.animate([{ transform: 'translateX(0)' }, { transform: `translateX(${px}px)` }], opt);
        const st = performance.now() + delay;
        const step = now => {
          const k = dur ? Math.max(0, Math.min(1, (now - st) / dur)) : 1, e = 1 - Math.pow(1 - k, 3);
          num.textContent = (from + (to - from) * e).toFixed(3);
          if (k < 1 && slides[idx] === s) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
      }
    },
    carousel: {
      enter(s) { this.beat(s, 0); },
      beat(s, b) {
        s.querySelector('.car').style.transform = `translateZ(-380px) rotateY(${-b * 120}deg)`;
        s.querySelectorAll('.card3').forEach((c, i) => c.classList.toggle('front', i === b));
      }
    },
    race: {
      enter(s) {
        const fills = [...s.querySelectorAll('.fill')], rts = [...s.querySelectorAll('.rt')];
        fills.forEach(f => { f.getAnimations().forEach(a => a.cancel()); f.style.transform = 'scaleX(0)'; });
        rts.forEach(r => (r.textContent = (0).toFixed(r.dataset.to.includes('.') ? 1 : 0)));
        const SCALE = reduce ? 0 : 1000 / 20, max = 121;
        setTimeout(() => fills.forEach((f, i) => {
          const sec = +f.dataset.t, dur = sec * SCALE, w = sec / max;
          f.animate([{ transform: 'scaleX(0)' }, { transform: `scaleX(${w})` }], { duration: dur, easing: 'linear', fill: 'forwards' });
          const r = rts[i], to = +r.dataset.to, dec = r.dataset.to.includes('.') ? 1 : 0, st = performance.now();
          const step = now => { const k = dur ? Math.min(1, (now - st) / dur) : 1; r.textContent = (to * k).toFixed(dec); if (k < 1 && slides[idx] === s) requestAnimationFrame(step); };
          requestAnimationFrame(step);
        }), reduce ? 0 : 500);
      }
    },
    // 31장 시안 A: 네 칸이 다 나오면 주황 점이 고리를 8초에 한 바퀴 돌고, 닿는 칸이 1.6초 밝아짐
    ringrun: {
      enter(s) {
        cancelAnimationFrame(this.raf);
        const c = s.querySelector('.cyc'); c.classList.remove('live');
        s.querySelectorAll('.cyc-n').forEach(n => n.classList.remove('lit'));
      },
      beat(s, b) {
        if (b < 4 || reduce) return;
        clearTimeout(this.t);
        this.t = setTimeout(() => { if (slides[idx] === s) this.run(s); }, 900);
      },
      run(s) {
        cancelAnimationFrame(this.raf);
        const c = s.querySelector('.cyc'), nodes = [...s.querySelectorAll('.cyc-n')];
        const trail = s.querySelector('.trail'), head = s.querySelector('.head'), hi = s.querySelector('.headIn'), ping = s.querySelector('.ping');
        const LOOP = 8000, TAIL = 38, t0 = performance.now(); let lastQ = -1;
        c.classList.add('live');
        const frame = now => {
          if (slides[idx] !== s) { c.classList.remove('live'); return; }
          const deg = ((now - t0) % LOOP) / LOOP * 360, r = deg * Math.PI / 180;
          const x = 320 + 280 * Math.sin(r), y = 320 - 280 * Math.cos(r);
          head.setAttribute('cx', x); head.setAttribute('cy', y); hi.setAttribute('cx', x); hi.setAttribute('cy', y);
          const tail = Math.min(TAIL, deg + (now - t0 > LOOP ? 360 : 0));
          trail.setAttribute('stroke-dasharray', `${tail} 720`); trail.setAttribute('stroke-dashoffset', -(deg - tail));
          const q = Math.floor(((deg + 6) % 360) / 90);
          if (q !== lastQ) {
            lastQ = q; const n = nodes[q];
            n.classList.add('lit'); setTimeout(() => n.classList.remove('lit'), 1600);
            if (q === 0) { ping.classList.remove('go'); void ping.offsetWidth; ping.classList.add('go'); }
          }
          this.raf = requestAnimationFrame(frame);
        };
        this.raf = requestAnimationFrame(frame);
      }
    },
    cycle: {
      enter(s) {
        fx.draw.enter(s);
        s.querySelectorAll('animateMotion').forEach(a => { try { a.beginElement(); } catch (e) {} });
      }
    },
    draw: {
      enter(s) {
        s.querySelectorAll('.draw').forEach(x => x.classList.remove('in'));
        setTimeout(() => s.querySelectorAll('.draw').forEach(x => x.classList.add('in')), D(300));
      }
    },
  };

  function playVoice(src) {
    try { const a = new Audio(src); a.play().catch(() => {}); } catch (e) {}
  }


  // 본문 세로 가운데 맞춤: 제목 아래와 아래쪽 출처(또는 바닥) 사이에 본문을 가운데로 둔다
  function centerBodies() {
    const dr = deck.getBoundingClientRect(), sc = dr.width / 1920;
    slides.forEach(s => {
      if (s.matches('.nochrome,.sect,.flow') || s.querySelector('.phone,.race,.pop,.demo-cap') || ['appflow', 'pipeline', 'video', 'opening'].includes(s.dataset.fx)) return;
      const kids = [...s.children].filter(e => !e.matches('.chrome,.pageno,aside,.bleed,.shade,.bgword'));
      const title = kids.find(e => e.tagName === 'H2');
      if (!title) return;
      const foot = kids.find(e => e.matches('p.abs.t4, p.abs.src') && e.style.bottom);
      const tT = title.getBoundingClientRect().top;
      const body = kids.filter(e => e !== title && e !== foot && !e.matches('.pop') && !(e.getBoundingClientRect().bottom <= tT + 2));
      if (!body.length) return;
      const R = e => { const r = e.getBoundingClientRect(); return { t: (r.top - dr.top) / sc, b: (r.bottom - dr.top) / sc, w: r.width / sc }; };
      const tB = R(title).b, fT = foot ? R(foot).t : 1010;
      let top = 1e9, bot = -1e9;
      body.forEach(e => { if (e.tagName === 'svg' && R(e).w > 1800) return; const r = R(e); if (r.b - r.t < 2) return; top = Math.min(top, r.t); bot = Math.max(bot, r.b); });
      if (top > 1e8) return;
      let dy = (tB + fT) / 2 - (top + bot) / 2;
      dy = Math.max(dy, tB + 40 - top);
      if (Math.abs(dy) < 16) return;
      body.forEach(e => (e.style.translate = `0 ${dy.toFixed(0)}px`));
    });
  }

  // 발표자 화면(P): 따로 띄운 창에 대본, 다음 클릭에 나올 것, 다음 장, 시간
  let pw = null;
  function openPresenter() {
    pw = window.open('', 'ct_presenter', 'width=1100,height=760');
    if (!pw) return;
    pw.document.write(`<!doctype html><meta charset="utf-8"><title>발표자 화면</title><style>
      body{margin:0;font-family:Pretendard,'Malgun Gothic',sans-serif;background:#16110D;color:#FBF6EC;display:grid;grid-template-rows:auto 1fr auto;height:100vh}
      header{display:flex;justify-content:space-between;align-items:center;padding:18px 28px;background:#2E1F14;font-size:22px;font-weight:800}
      #time{font-size:40px;font-variant-numeric:tabular-nums}#time small{font-size:18px;opacity:.6;margin-left:10px}
      main{padding:24px 32px;overflow:auto}#script{font-size:30px;line-height:1.6;white-space:pre-wrap}
      #notes{margin-top:24px;font-size:18px;line-height:1.5;opacity:.6;white-space:pre-wrap}
      footer{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px 28px;background:#221a14;font-size:22px}
      footer b{display:block;font-size:15px;color:#E2621B;letter-spacing:.1em;margin-bottom:4px}.over{color:#ff7b5c}</style>
      <header><span id="where"></span><span id="time"></span></header><main><div id="script"></div><div id="notes"></div></main>
      <footer><div><b>다음 클릭</b><span id="nextclick"></span></div><div><b>다음 장</b><span id="nextslide"></span></div></footer>`);
    pw.document.close();
    pw.addEventListener('keydown', e => dispatchEvent(new KeyboardEvent('keydown', { key: e.key })));
    drawPresenter();
  }
  function drawPresenter() {
    if (!pw || pw.closed) return;
    const d = pw.document, s = slides[idx], m = maxBeat(s);
    const sc = s.querySelector('aside.script'), nt = s.querySelector('aside.notes');
    d.getElementById('where').textContent = `${idx + 1} / ${slides.length} · ${s.dataset.name || ''} · 클릭 ${beat}/${m}`;
    const el = t0 ? (Date.now() - t0) / 1000 : 0, pl = planned();
    d.getElementById('time').innerHTML = `<span class="${el > pl + 10 ? 'over' : ''}">${fmt(el)}</span><small>계획 ${fmt(pl)} / ${fmt(TOTAL)}</small>`;
    d.getElementById('script').textContent = sc ? sc.textContent : '';
    d.getElementById('notes').textContent = nt ? nt.textContent : '';
    let nc = '장 넘김';
    if (beat < m) {
      const els = [...s.querySelectorAll(`[data-b="${beat + 1}"]`)];
      const tx = els.map(e => e.textContent.replace(/\s+/g, ' ').trim()).filter(Boolean).join(' / ');
      nc = tx ? tx.slice(0, 60) : '그림이 이어서 나타남';
    }
    d.getElementById('nextclick').textContent = nc;
    const n = slides[idx + 1];
    d.getElementById('nextslide').textContent = n ? `${idx + 2}. ${n.dataset.name || ''} — ${(n.querySelector('h2') || {}).textContent || ''}`.trim() : '마지막 장';
  }
  setInterval(drawPresenter, 1000);
  function show(i, all = false) {
    const from = idx;
    idx = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach((s, k) => { s.classList.toggle('on', k === idx); s.classList.remove('enter', 'leave'); });
    syncDemoPhone();
    if (from !== idx) { const lf = fx[slides[from].dataset.fx]; if (lf && lf.leave) lf.leave(slides[from]); }
    if (from !== idx && !reduce) {
      const o = slides[from], n = slides[idx];
      void n.offsetWidth;
      n.classList.add('enter'); o.classList.add('leave');
      clearTimeout(o._lt); o._lt = setTimeout(() => o.classList.remove('leave'), 420);
      clearTimeout(n._et); n._et = setTimeout(() => n.classList.remove('enter'), 800);
    }
    const s = slides[idx];
    // 전에 본 장에 다시 들어올 때, 이미 나와 있던 그래프·막대·선·블록·카드가 전환 효과로 서서히 사라졌다가 다시 나오지 않게
    // 처음 상태로 되돌리는 동안만 장 전체의 전환을 끈다(.snap). 제목 글자 등장(.kt)과 형광펜(.mk)은 CSS에서 빼 두었다
    s.classList.add('snap');
    s.querySelectorAll('[data-b]').forEach(e => e.classList.remove('in', 'dim'));
    resetCount(s);
    beat = 0;
    const f = fx[s.dataset.fx];
    if (f && f.enter) f.enter(s);
    if (all) { const m = maxBeat(s); for (let b = 1; b <= m; b++) if (f && f.beat) f.beat(s, b); }
    void s.offsetWidth;
    s.classList.remove('snap');
    reveal(s, 0);
    if (all) { const m = maxBeat(s); while (beat < m) { beat++; reveal(s, beat, false); } }
    history.replaceState(null, '', '#' + (idx + 1));
    slides.forEach((x, k) => x.querySelectorAll('video.bgv, video.clip').forEach(v => { if (k === idx) { v.currentTime = 0; v.play().catch(() => {}); } else v.pause(); }));
    startAuto(s);
    drawNotes(); drawClock(); drawPresenter();
  }

  // data-auto="1000": 장에 들어오면 클릭 없이 1초마다 다음 박자를 끝까지 띄움 (중간에 클릭하면 앞당김)
  let autoT = null;
  function startAuto(s) {
    clearInterval(autoT);
    const ms = +(s.dataset.auto || 0);
    if (!ms) return;
    autoT = setInterval(() => {
      if (slides[idx] !== s || beat >= maxBeat(s)) { clearInterval(autoT); return; }
      stepBeat(s);
    }, Math.max(1, D(ms)));
  }
  function stepBeat(s) {
    beat++;
    reveal(s, beat);
    const f = fx[s.dataset.fx];
    if (f && f.beat) f.beat(s, beat);
    drawNotes(); drawPresenter();
  }

  function next() {
    t0 ??= Date.now();
    const s = slides[idx];
    if (beat < maxBeat(s)) stepBeat(s);
    else if (idx < slides.length - 1) show(idx + 1);
  }
  function prev() { if (idx > 0) show(idx - 1, true); }
  // 1장: 전체 화면에 들어가면 로고 애니메이션이 자동으로 시작(클릭 없이). 발표 타이머도 이때 시작한다
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement || idx !== 0 || beat !== 0) return;
    show(0);
    setTimeout(() => { if (document.fullscreenElement && idx === 0 && beat === 0) next(); }, 700);
  });

  function fmt(sec) { sec = Math.max(0, Math.round(sec)); return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`; }
  function planned() { return slides.slice(0, idx + 1).reduce((a, s) => a + +(s.dataset.sec || 0), 0); }
  function drawNotes() {
    const s = slides[idx], n = s.querySelector('aside.notes');
    notesBox.innerHTML = `<h4>${idx + 1}/${slides.length} · ${s.dataset.name || ''} · 박자 ${beat}/${maxBeat(s)} · 이 장 ${s.dataset.sec || 0}초 · 여기까지 계획 ${fmt(planned())}</h4>${n ? n.innerHTML.replace(/\n/g, '<br>') : ''}`;
  }
  function drawClock() {
    const el = t0 ? (Date.now() - t0) / 1000 : 0;
    clock.textContent = `경과 ${fmt(el)} · 여기까지 계획 ${fmt(planned())} · 전체 ${fmt(TOTAL)}`;
    timer.style.transform = `scaleX(${Math.min(1, el / TOTAL)})`;
    timer.classList.toggle('over', el > planned());
    drawLive(el);
  }
  // 무대 위 요리 LIVE 표시: 첫 클릭(발표 시작)부터 시연 장(data-live="end")까지 왼쪽 위에 경과 시간
  const live = document.getElementById('live');
  const liveEnd = slides.findIndex(s => s.dataset.live === 'end');
  let tUp = null; // 시연 장(업로드 시작)에 처음 들어온 시각
  function drawLive(el) {
    if (!live) return;
    const wait = slides[idx].dataset.live === 'wait';
    if (idx === liveEnd && t0 !== null) tUp ??= Date.now();
    const on = t0 !== null && idx >= 1 && liveEnd >= 0 && slides[idx].dataset.fx !== 'video' && (idx <= liveEnd || (wait && tUp !== null));
    live.classList.toggle('on', on);
    live.classList.toggle('done', idx === liveEnd);
    live.classList.toggle('wait', wait);
    live.querySelector('.lt').textContent = wait ? 'AI가 단계를 나누는 중' : idx === liveEnd ? '요리 완성 · 지금 올립니다' : '무대 위 요리 중';
    live.querySelector('.tm').textContent = fmt(wait && tUp !== null ? (Date.now() - tUp) / 1000 : el);
  }
  setInterval(drawClock, 1000);

  addEventListener('keydown', e => {
    const k = e.key;
    if (['ArrowRight', ' ', 'PageDown', 'Enter'].includes(k)) { e.preventDefault(); next(); }
    else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(k)) { e.preventDefault(); prev(); }
    else if (k === 'n' || k === 'N') notesBox.classList.toggle('show');
    else if (k === 'p' || k === 'P') openPresenter();
    else if (k === 'Escape') e.preventDefault();
    else if (k === 't' || k === 'T') clock.classList.toggle('show');
    else if (k === 'b' || k === 'B' || k === '.') black.classList.toggle('show');
    else if (k === 'f' || k === 'F' || k === 'F5') { e.preventDefault(); document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen().catch(() => {}); }
    else if (k === 'm' || k === 'M') connectMirror();
    else if (k === 'Home') show(0);
    else if (k === 'End') show(slides.length - 1);
  });
  // 휴대폰 화면 띄우기(33장 시연): 발표 창에서 M 키 → 화면 공유에서 휴대폰 미러링 창(예: scrcpy)을 고른다.
  // 고른 화면이 .phone 안 video.mirror에 실시간으로 나오고 발표 내내 유지된다. 공유 고르기는 직접 누른 키로만 열려서 발표자 창(P)의 M은 동작하지 않는다
  let mirrorStream = null, mirrorBusy = false;
  async function connectMirror() {
    if (mirrorBusy) return; mirrorBusy = true;
    try {
      const st = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 30, cursor: 'never' }, audio: false, selfBrowserSurface: 'exclude' });
      if (mirrorStream) mirrorStream.getTracks().forEach(t => t.stop());
      mirrorStream = st;
      deck.querySelectorAll('video.mirror').forEach(v => { v.srcObject = st; v.play().catch(() => {}); v.closest('.phone').classList.add('live'); });
      st.getVideoTracks()[0].addEventListener('ended', () => { if (mirrorStream !== st) return; mirrorStream = null; deck.querySelectorAll('.phone.live').forEach(p => p.classList.remove('live')); });
    } catch (e) { console.warn('휴대폰 화면 연결 취소/실패', e); }
    mirrorBusy = false;
  }
  // 자동 연결: start_presentation.bat이 scrcpy 창(제목 CTMIRROR)을 띄우고, 그 창을 자동으로 고르는 크롬을 ?mirror=1 로 연다.
  // 공유는 사용자 입력이 있어야 시작돼서, 발표 중 첫 키·클릭(예: F 전체 화면)에 조용히 연결해 둔다. 33장에 오면 이미 미러링 중이다
  if (new URLSearchParams(location.search).has('mirror')) {
    const auto = () => { if (!mirrorStream) connectMirror(); };
    addEventListener('keydown', auto, true);
    addEventListener('pointerdown', auto, true);
  }
  // 시연 33장(옛 33~36장을 합친 한 장): 휴대폰은 장 밖에 하나만 두고 같은 자리에 고정한다. 장이 바뀌어도 휴대폰은 그대로 있고 오른쪽 내용만 바뀐다
  const demoSrc = deck.querySelector('.slide .demo-phone');
  const demoPhone = demoSrc ? demoSrc.cloneNode(true) : null;
  if (demoPhone) { demoPhone.classList.add('fixed'); deck.append(demoPhone); }
  function syncDemoPhone() { if (demoPhone) demoPhone.classList.toggle('on', !!slides[idx].querySelector('.demo-phone')); }
  deck.addEventListener('click', e => { if (e.target.closest('a.ext')) { e.stopPropagation(); return; } next(); });

  (document.fonts ? document.fonts.ready : Promise.resolve()).then(() => requestAnimationFrame(centerBodies));
  window.__deck = { show, next, prev, count: slides.length };
  const start = parseInt(location.hash.slice(1), 10);
  show(Number.isFinite(start) ? start - 1 : 0);
})();
