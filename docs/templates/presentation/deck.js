// 발표 실행 코드: 장 넘기기, 화면 맞춤, 진행 표시, 발표자 노트, 셔터 전환, 움직임 줄이기.
// build.js가 HTML 안에 그대로 넣습니다. 외부 파일·네트워크를 쓰지 않습니다.
(function () {
  'use strict';
  const slides = [...document.querySelectorAll('.slide')];
  const deck = document.getElementById('deck');
  const bar = document.querySelector('#progress i');
  const shutterEl = document.querySelector('.c-shutter');
  let index = 0, sound = true, audio = null, timers = [];
  window.__deck = { shutters: 0, sounds: 0 }; // verify.cjs가 셔터가 실제로 돌았는지 확인할 때 씁니다.
  const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 셔터 소리: 외부 파일 없이 짧은 잡음과 낮은 딸깍음을 합성합니다. 사용자가 장을 넘길 때만 나고, 막대의 버튼으로 끕니다.
  function click() {
    if (!sound) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const t = audio.currentTime, n = Math.floor(audio.sampleRate * .09), buf = audio.createBuffer(1, n, audio.sampleRate), d = buf.getChannelData(0);
      for (let k = 0; k < n; k++) d[k] = (Math.random() * 2 - 1) * Math.pow(1 - k / n, 3);
      const src = audio.createBufferSource(); src.buffer = buf;
      const band = audio.createBiquadFilter(); band.type = 'bandpass'; band.frequency.value = 2400; band.Q.value = .8;
      const gain = audio.createGain(); gain.gain.setValueAtTime(.5, t); gain.gain.exponentialRampToValueAtTime(.001, t + .09);
      src.connect(band).connect(gain).connect(audio.destination); src.start(t);
      window.__deck.sounds++;
    } catch (e) { /* 소리를 못 내도 장 넘기기는 그대로 */ }
  }

  // 셔터 전환과 사진 띠는 사용자가 넘어왔을 때만 움직입니다. 처음 열 때·주소로 바로 열 때·움직임 줄이기에서는 끝난 모습만 보입니다.
  function enter(slide, byUser) {
    timers.forEach(clearTimeout); timers = [];
    const strip = slide.querySelector('.c-strip');
    const shots = strip ? [...strip.querySelectorAll('figure')] : [];
    shots.forEach(f => f.classList.remove('out'));
    const animate = byUser && !still();
    if (strip) strip.classList.toggle('ready', animate);
    if (!animate) return;
    if (slide.dataset.transition === 'shutter' && shutterEl) {
      shutterEl.classList.remove('go'); void shutterEl.offsetWidth; shutterEl.classList.add('go');
      window.__deck.shutters++; click();
    }
    shots.forEach((f, k) => timers.push(setTimeout(() => { f.classList.add('out'); if (k) click(); }, 500 + k * 700)));
  }

  function fit() { const k = Math.min(innerWidth / 1280, innerHeight / 720); deck.style.transform = 'scale(' + k + ')'; }
  function go(n, byUser) {
    index = Math.max(0, Math.min(slides.length - 1, n));
    slides.forEach((s, k) => { s.classList.toggle('on', k === index); s.setAttribute('aria-hidden', String(k !== index)); });
    if (bar) bar.style.width = ((index + 1) / slides.length * 100) + '%';
    document.getElementById('where').textContent = (index + 1) + ' / ' + slides.length;
    enter(slides[index], !!byUser);
    try { history.replaceState(null, '', '#' + (index + 1)); } catch (e) { /* file:// 등에서 실패해도 무시 */ }
  }

  addEventListener('keydown', e => {
    if (['ArrowRight', 'PageDown', ' ', 'Enter'].includes(e.key)) { e.preventDefault(); go(index + 1, true); }
    else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(e.key)) { e.preventDefault(); go(index - 1, true); }
    else if (e.key === 'Home') go(0, true);
    else if (e.key === 'End') go(slides.length - 1, true);
    else if (e.key === 'n' || e.key === 'N') document.body.classList.toggle('shownotes');
    else if (e.key === 'f' || e.key === 'F') { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen(); }
  });
  document.getElementById('prev').onclick = () => go(index - 1, true);
  document.getElementById('next').onclick = () => go(index + 1, true);
  document.getElementById('notes').onclick = () => document.body.classList.toggle('shownotes');
  const snd = document.getElementById('sound');
  snd.onclick = () => { sound = !sound; snd.setAttribute('aria-pressed', String(sound)); snd.textContent = sound ? '소리 켬' : '소리 끔'; };
  addEventListener('resize', fit); fit();
  go((parseInt(location.hash.slice(1), 10) || 1) - 1, false);
})();
