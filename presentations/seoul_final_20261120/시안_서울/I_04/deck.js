// 시안 공통: 1920x1080 화면을 창 크기에 맞춰 키우고, 방향키로 넘긴다.
// 주소 뒤에 ?s=2 를 붙이면 2번 장만, &embed=1 을 붙이면 넘김 표시 없이 보여 준다 (index.html에서 씀).
(function () {
  var q = new URLSearchParams(location.search);
  var embed = q.get('embed') === '1';
  var slides = Array.prototype.slice.call(document.querySelectorAll('.slide'));
  var i = Math.max(0, Math.min(slides.length - 1, (parseInt(q.get('s') || location.hash.slice(1) || '1', 10) || 1) - 1));
  var stage = document.querySelector('.stage');
  var counter = document.createElement('div');
  counter.className = 'deck-counter';
  if (!embed) document.body.appendChild(counter);
  if (embed) document.documentElement.classList.add('embed');

  function fit() {
    var s = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    stage.style.transform = 'translate(-50%,-50%) scale(' + s + ')';
  }
  function show(n) {
    i = Math.max(0, Math.min(slides.length - 1, n));
    slides.forEach(function (el, k) { el.classList.toggle('on', k === i); });
    counter.textContent = (i + 1) + ' / ' + slides.length + '   ← → 로 넘김';
    if (!embed) history.replaceState(null, '', '#' + (i + 1));
  }
  window.addEventListener('resize', fit);
  if (!embed) {
    document.addEventListener('keydown', function (e) {
      if (['ArrowRight', 'PageDown', ' ', 'Enter'].indexOf(e.key) >= 0) { show(i + 1); e.preventDefault(); }
      if (['ArrowLeft', 'PageUp', 'Backspace'].indexOf(e.key) >= 0) { show(i - 1); e.preventDefault(); }
      if (e.key === 'Home') show(0);
      if (e.key === 'End') show(slides.length - 1);
    });
    document.addEventListener('click', function (e) { show(e.clientX > window.innerWidth / 2 ? i + 1 : i - 1); });
  }
  fit(); show(i);
})();
