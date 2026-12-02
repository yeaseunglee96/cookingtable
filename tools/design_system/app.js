/* 화면 두 개: 첫 화면(원칙·검토 순서·사례·수치·AI 결함)과 #book(교과서 전문).
   #cases/ch6 처럼 들어오면 사례를 그 장으로 거른 채 사례 구역으로 간다. */
(function () {
  'use strict';
  var DS = window.DS || { book: [], cases: [] };
  var main = document.getElementById('main');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var PAGE = 10;
  var state = { chapter: null, query: '', shown: PAGE, view: '' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(v) { return (v < 10 ? '0' : '') + v; }
  function clock(sec) { sec = Math.max(0, Math.round(Number(sec) || 0)); return Math.floor(sec / 60) + ':' + pad2(sec % 60); }
  function chap(key) { for (var i = 0; i < DS.book.length; i++) if (DS.book[i].key === key) return DS.book[i]; return { items: [], table: null, title: '' }; }
  var chapterTitle = {};
  DS.book.forEach(function (c) { if (typeof c.no === 'number') chapterTitle[c.no] = c.title; });
  var SHORT = { 1: '원칙', 4: '타이포', 5: '색·대비', 6: '여백·정렬', 7: '위계·카드', 8: '효과', 9: '컴포넌트', 10: '아이콘·이미지', 11: '문구', 12: '상태·케이스', 13: '화면 유형', 14: '반응형', 17: 'AI 결함' };
  function counts() { var m = {}; DS.cases.forEach(function (c) { m[c.chapter] = (m[c.chapter] || 0) + 1; }); return m; }
  /* "<strong>목적</strong>: 설명" → [제목, 설명] */
  function splitStrong(html) {
    var m = html.match(/^<strong>(.*?)<\/strong>[:.]?\s*(.*)$/);
    return m ? [m[1], m[2]] : ['', html];
  }

  /* ── 머리: 장 타일 지도. 산호색 선은 검토 순서(목적→걷어내기→글자→여백→색→컴포넌트→상태)를 따라간다 ── */
  function tilemap() {
    var cnt = counts();
    var place = { 13: [0, 1], 1: [0, 2], 4: [1, 2], 6: [1, 3], 5: [2, 3], 9: [2, 2], 12: [3, 2], 7: [1, 4], 8: [2, 4], 10: [3, 3], 11: [3, 4], 14: [2, 1], 17: [3, 1] };
    var route = [13, 1, 4, 6, 5, 9, 12];
    var S = 100, G = 14, step = S + G;
    var o = '<svg viewBox="-40 -10 610 470" aria-label="교과서 장 지도. 타일을 누르면 그 장의 사례로 갑니다">';
    for (var r = 0; r < 4; r++) for (var c = 0; c < 5; c++) {
      var taken = false;
      for (var k in place) if (place[k][0] === r && place[k][1] === c) taken = true;
      if (!taken) o += '<rect x="' + c * step + '" y="' + r * step + '" width="' + S + '" height="' + S + '" rx="18" fill="var(--tile)"/>';
    }
    function ctr(no) { return [place[no][1] * step + S / 2, place[no][0] * step + S / 2]; }
    var start = ctr(route[0]);
    var d = 'M' + (start[0] - S / 2 - 34) + ' ' + start[1] + 'L' + start[0] + ' ' + start[1];
    route.slice(1).forEach(function (no) { var p = ctr(no); d += 'L' + p[0] + ' ' + p[1]; });
    o += '<path class="route" d="' + d + '"/>';
    o += '<rect x="' + (start[0] - S / 2 - 46) + '" y="' + (start[1] - 12) + '" width="24" height="24" rx="6" fill="var(--ink)"/>';
    Object.keys(place).forEach(function (k) {
      var no = Number(k), x = place[k][1] * step, y = place[k][0] * step;
      var onRoute = route.indexOf(no) >= 0, last = no === route[route.length - 1];
      var fill = last ? 'var(--lime)' : onRoute ? 'var(--blue)' : 'var(--pink)';
      var tc = last || !onRoute ? 'var(--ink)' : '#fff';
      var n = cnt[no] || 0;
      o += '<a href="#cases/ch' + no + '" aria-label="' + no + '장 ' + esc(chapterTitle[no] || '') + ', 사례 ' + n + '개">' +
        '<rect class="tile" x="' + x + '" y="' + y + '" width="' + S + '" height="' + S + '" rx="18" fill="' + fill + '"/>' +
        '<text x="' + (x + 14) + '" y="' + (y + 26) + '" font-size="13" font-family="ui-monospace,Consolas,monospace" fill="' + tc + '">' + pad2(no) + '</text>' +
        '<text x="' + (x + 14) + '" y="' + (y + 70) + '" font-size="14" font-weight="600" fill="' + tc + '">' + esc(SHORT[no] || '') + '</text>' +
        '<text x="' + (x + 14) + '" y="' + (y + 88) + '" font-size="12" fill="' + tc + '" opacity=".85">사례 ' + n + '</text></a>';
      if (last) o += '<rect x="' + (x + 62) + '" y="' + (y + 12) + '" width="26" height="26" rx="7" fill="none" stroke="var(--ink)" stroke-width="1.5"/><rect x="' + (x + 69) + '" y="' + (y + 19) + '" width="12" height="12" rx="3" fill="var(--ink)"/>';
    });
    if (!reduce) o += '<rect class="runner" x="-7" y="-7" width="14" height="14" rx="4"><animateMotion dur="7s" begin="2.6s" repeatCount="indefinite" path="' + d + '"/></rect>';
    return o + '</svg>';
  }

  function hero() {
    var videos = {}, seen = 0;
    DS.cases.forEach(function (c) { videos[c.video] = 1; if (c.evidence === '화면 확인') seen++; });
    return '<section class="hero in" id="top">' +
      '<div><p class="hero-lead">유튜브 「디자이너 마디」가 시청자 디자인을 고친 장면을 골라, 고치기 전 화면이 고친 뒤 화면으로 <b>움직이며 바뀌는</b> 와이어프레임으로 다시 그렸습니다. 무엇이 왜 바뀌었는지 같이 적었습니다.</p>' +
      '<div class="hero-actions"><a class="btn-blue" href="#cases">사례 보기 <span aria-hidden="true">→</span></a><a class="link-under" href="#order">검토 순서부터 보기 →</a></div>' +
      '<p class="hero-meta">사례 <b>' + DS.cases.length + '</b>개 · 영상 <b>' + Object.keys(videos).length + '</b>개 · 화면으로 확인한 사례 <b>' + seen + '</b>개 · ' + esc(DS.built) + ' 기준</p></div>' +
      '<div class="tilemap">' + tilemap() + '</div>' +
      '<div class="tilemap-note"><p class="lbl"><i></i>검토 순서</p>산호색 선은 디자인을 볼 때의 순서입니다. 타일을 누르면 그 장의 사례로 갑니다.</div>' +
      '<h1 class="mega"><span>고치기 전과 후를</span><span>움직여서 본다.</span></h1></section>';
  }

  function principles() {
    var items = chap('ch1').items;
    return '<section class="sec in" id="principles"><div class="sec-head"><div><p class="eyebrow">01 — 핵심 원칙</p><h2 class="h-big">자주 나온 순서대로,<br>원칙 열두 개.</h2></div>' +
      '<p class="sec-lead">62개 영상에서 진행자가 가장 자주 되풀이한 말입니다. 위에 있을수록 많이 나왔습니다. 자세한 근거와 출처 영상은 교과서에 있습니다.</p></div>' +
      '<ol class="rules">' + items.map(function (h, i) {
        var p = splitStrong(h);
        return '<li><span class="no">' + pad2(i + 1) + '</span><div><strong>' + p[0] + '</strong><span class="rest">' + p[1] + '</span></div></li>';
      }).join('') + '</ol></section>';
  }

  function order() {
    var items = chap('ch2').items;
    var pix = DS.cases.map(function (c) { return '<i class="' + (c.evidence === '화면 확인' ? 'w' : 'p') + '" title="' + esc(c.title) + '"></i>'; }).join('');
    return '<section class="blue" id="order"><div class="sec in"><div class="sec-head"><div><p class="eyebrow">02 — 검토 순서</p><h2 class="h-big">앞 단계가 틀리면<br>뒤를 고쳐도 소용없다.</h2></div>' +
      '<p class="sec-lead">남의 디자인이든 내 디자인이든 이 순서로 봅니다. 진행자도 "구도 먼저, 디테일은 나중"이라고 말합니다.</p></div>' +
      '<ol class="steps">' + items.map(function (h, i) {
        var p = splitStrong(h);
        return '<li><p class="lbl">' + pad2(i + 1) + ' /</p><strong>' + p[0] + '</strong><p>' + p[1] + '</p></li>';
      }).join('') + '</ol>' +
      (DS.cases.length ? '<p class="eyebrow" style="margin-top:24px">사례 ' + DS.cases.length + '개 — 흰 칸은 화면으로 확인, 분홍 칸은 자막만으로 그린 사례</p><div class="pixels" aria-hidden="true">' + pix + '</div>' : '') +
      '</div></section>';
  }

  /* ── 사례 ── */
  function matches(c) {
    if (state.chapter != null && c.chapter !== state.chapter) return false;
    if (!state.query) return true;
    var hay = [c.title, c.problem, c.fix, c.why, c.screen, c.topic].concat((c.marks || []).map(function (m) { return m.text; })).join(' ').toLowerCase();
    return state.query.toLowerCase().split(/\s+/).every(function (w) { return hay.indexOf(w) >= 0; });
  }
  function caseHtml(c, i) {
    var fw = (c.frame && c.frame.w) || 360, fh = (c.frame && c.frame.h) || 720;
    var svg = Wire.morph(c.frame, c.before, c.after, c.title + ' — 고치기 전과 후').replace('class="wire morph"', 'class="wire morph' + (fh > fw ? ' tall' : '') + '"');
    var marks = (c.marks || []).map(function (m) { return '<li><b aria-hidden="true">' + esc(m.n) + '</b><span><span class="sr">' + esc(m.n) + '번. </span>' + esc(m.text) + '</span></li>'; }).join('');
    var link = 'https://www.youtube.com/watch?v=' + encodeURIComponent(c.video) + (c.time ? '&t=' + Math.round(c.time) + 's' : '');
    var seen = c.evidence === '화면 확인';
    return '<article class="case" id="case-' + esc(c.id) + '"><div>' +
      '<p class="case-lbl"><span>사례 ' + pad2(i + 1) + '</span><a href="#cases/ch' + esc(c.chapter) + '">' + esc(c.chapter) + '장 ' + esc(chapterTitle[c.chapter] || '') + '</a><span>' + esc(c.screen || '') + '</span></p>' +
      '<h3>' + esc(c.title) + '</h3>' +
      (marks ? '<ol class="marks" aria-label="바뀐 곳">' + marks + '</ol>' : '') +
      '<dl class="explain"><dt>문제</dt><dd>' + esc(c.problem) + '</dd><dt>고침</dt><dd>' + esc(c.fix) + '</dd>' + (c.why ? '<dt>이유</dt><dd>' + esc(c.why) + '</dd>' : '') + '</dl>' +
      '<p class="case-foot"><a href="' + esc(link) + '" target="_blank" rel="noopener">영상 ' + clock(c.time) + '부터 보기 ↗</a><span class="tag' + (seen ? ' seen' : '') + '">' + (seen ? '화면 확인' : '자막만') + '</span></p></div>' +
      '<div class="board"><div class="stage">' + svg + '</div>' +
      '<div class="switch-row"><button class="switch" role="switch" aria-checked="false" aria-label="고친 뒤 보기"></button><span class="state" aria-live="polite"><b>고치기 전</b></span><button class="replay" type="button">다시 보기</button></div></div></article>';
  }

  function chips() {
    var cnt = counts();
    var nos = Object.keys(cnt).map(Number).sort(function (a, b) { return a - b; });
    var o = '<button class="chip" data-ch="" aria-pressed="' + (state.chapter == null) + '">전체 <span class="n">' + DS.cases.length + '</span></button>';
    nos.forEach(function (no) { o += '<button class="chip" data-ch="' + no + '" aria-pressed="' + (state.chapter === no) + '">' + no + '장 ' + esc(SHORT[no] || chapterTitle[no] || '') + ' <span class="n">' + cnt[no] + '</span></button>'; });
    return o;
  }

  function casesSection() {
    return '<section class="sec in" id="cases"><div class="sec-head"><div><p class="eyebrow">03 — 전·후 사례</p><h2 class="h-big">고친 자리를<br>움직임으로 따라간다.</h2></div>' +
      '<p class="sec-lead">와이어프레임이 화면에 들어오면 고치기 전 → 고친 뒤로 저절로 바뀝니다. 스위치로 직접 넘길 수도 있습니다. 산호색 번호가 바뀐 곳입니다. 원본 화면을 베끼지 않고 바뀐 점만 남겨 다시 그렸습니다.</p></div>' +
      '<div class="filters" role="group" aria-label="장으로 거르기">' + chips() + '<input class="search" type="search" placeholder="사례 검색 (예: 여백, 버튼, 대비)" aria-label="사례 검색"></div>' +
      '<p class="count-line" aria-live="polite"></p><div class="case-list"></div><div class="more" hidden><button type="button">사례 더 보기</button></div></section>';
  }

  function tokens() {
    var cols = [['#FFFFFF', '바탕'], ['#111111', '진한 글자'], ['#505050', '본문'], ['#767676', '약한 글자'], ['#999999', '비활성만']];
    var sw = cols.map(function (cl, i) {
      var ratio = contrast(cl[0], '#FFFFFF');
      var dark = lum(cl[0]) < 0.4;
      var fg = dark ? '#fff' : 'var(--ink)';
      var verdict = i === 0 ? '' : ratio.toFixed(1) + ':1' + (ratio >= 4.5 ? '' : ' 탈락');
      return '<div class="sw" style="background:' + cl[0] + ';color:' + fg + (i === 0 ? ';border-right:1px solid var(--line)' : '') + '"><span class="v">색 ' + pad2(i + 1) + '</span><span class="mid">' + verdict + '</span><span class="v">' + cl[0] + '</span><span class="use">' + cl[1] + '</span></div>';
    }).join('');
    var scale = [['32', 'H1', 32, 700], ['24', 'T1', 24, 700], ['20', 'T2', 20, 600], ['16', '웹 본문', 16, 400], ['14', '모바일 본문', 14, 400], ['12', '보조', 12, 400], ['11', '배지만', 11, 400]];
    var dl = scale.map(function (s) { return '<dt>' + s[0] + '</dt><dd style="font-size:' + s[2] + 'px;font-weight:' + s[3] + '">' + s[1] + ' 가나다 Aa</dd>'; }).join('');
    var ap = chap('apA').table;
    var rows = ap ? ap.rows.map(function (r) {
      return '<div class="row"><span class="k">' + r[0] + '</span><span class="v">' + r[1] + (r[2] ? '<span class="n">' + r[2] + '</span>' : '') + '</span></div>';
    }).join('') : '';
    return '<section class="sec in" id="tokens"><div class="sec-head"><div><p class="eyebrow">04 — 수치</p><h2 class="h-big">기준이 눈에 보이게,<br>숫자로 정한다.</h2></div>' +
      '<p class="sec-lead">진행자의 수치는 정답이 아니라 출발점입니다. 그래도 "맞든 틀리든 기준이 눈에 보이는 게 중요하다"고 말합니다. 단위는 px, 모바일 360·375 폭 1배 기준입니다.</p></div>' +
      '<div class="boards"><div class="swatches" aria-label="흰 바탕 글자색 네 단계와 흰 바탕 대비">' + sw + '</div>' +
      '<div class="specimen"><p class="big">가Aa<span>14 / 16</span></p><dl>' + dl + '</dl><p class="note">본문 기준을 하나 정하고 위아래로 한 단계씩. 제목과 본문은 최소 2px 차이, 굵기는 2종(많아야 3종). 15·17 같은 애매한 값은 피합니다.</p></div></div>' +
      '<div class="numbers">' + rows + '</div></section>';
  }

  function aiSection() {
    var items = chap('ch17').items;
    if (!items.length) return '';
    return '<section class="sec in" id="ai"><div class="pinkbox"><div><p class="eyebrow">05 — AI가 만든 디자인</p><h2 class="h-big">AI 시안에서<br>먼저 걷어낼 것.</h2>' +
      '<p class="sec-lead" style="margin-top:24px;color:#3a2340">AI가 만든 화면은 그럴듯해 보이지만 같은 결함이 되풀이됩니다. 생성된 화면을 고칠 때 이 목록부터 지웁니다.</p></div>' +
      '<ol class="defects">' + items.map(function (h, i) { return '<li><span class="no">' + pad2(i + 1) + '</span><span>' + h + '</span></li>'; }).join('') + '</ol></div></section>';
  }

  function hex(h) { h = h.replace('#', ''); return [0, 2, 4].map(function (i) { return parseInt(h.substr(i, 2), 16) / 255; }); }
  function lum(h) { var c = hex(h).map(function (v) { return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; }
  function contrast(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }

  /* 사례 목록 그리기 + 움직임 */
  var io = null;
  function paintCases() {
    var list = DS.cases.filter(matches);
    var box = main.querySelector('.case-list');
    var shown = list.slice(0, state.shown);
    box.innerHTML = shown.length ? shown.map(function (c) { return caseHtml(c, DS.cases.indexOf(c)); }).join('') : '<p class="empty">찾는 사례가 없습니다. 검색어를 줄이거나 다른 장을 골라 보세요.</p>';
    main.querySelector('.count-line').textContent = (state.chapter == null ? '전체' : state.chapter + '장 ' + (chapterTitle[state.chapter] || '')) + ' · ' + list.length + '개';
    main.querySelector('.more').hidden = list.length <= state.shown;
    main.querySelectorAll('.chip').forEach(function (b) { b.setAttribute('aria-pressed', String((b.getAttribute('data-ch') || null) == (state.chapter == null ? null : String(state.chapter)))); });
    box.querySelectorAll('.case').forEach(wireUp);
    /* ?state=a — 모두 고친 뒤 상태로 고정(인쇄·확인용) */
    if (/[?&]state=a\b/.test(location.search)) box.querySelectorAll('.case').forEach(function (el) { el.setAttribute('data-manual', '1'); setCase(el, 'a'); });
  }
  function setCase(el, st) {
    var svg = el.querySelector('.wire');
    Wire.setState(svg, st);
    var sw = el.querySelector('.switch');
    sw.setAttribute('aria-checked', String(st === 'a'));
    el.querySelector('.state').innerHTML = st === 'a' ? '<b>고친 뒤</b>' : '<b>고치기 전</b>';
  }
  function wireUp(el) {
    var sw = el.querySelector('.switch');
    sw.addEventListener('click', function () {
      el.setAttribute('data-manual', '1'); stopAuto(el);
      setCase(el, sw.getAttribute('aria-checked') === 'true' ? 'b' : 'a');
    });
    el.querySelector('.replay').addEventListener('click', function () {
      el.removeAttribute('data-manual');
      setCase(el, 'b');
      setTimeout(function () { setCase(el, 'a'); }, 900);
    });
    if (io) io.observe(el);
  }
  function startAuto(el) {
    if (reduce || el.hasAttribute('data-manual') || el._timer) return;
    var st = 'b';
    el._timer = setInterval(function () { st = st === 'b' ? 'a' : 'b'; setCase(el, st); }, 2800);
    setTimeout(function () { if (el._timer && !el.hasAttribute('data-manual')) { st = 'a'; setCase(el, 'a'); } }, 700);
  }
  function stopAuto(el) { if (el._timer) { clearInterval(el._timer); el._timer = null; } }
  if ('IntersectionObserver' in window) {
    io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) startAuto(e.target); else stopAuto(e.target); });
    }, { threshold: 0.55 });
  }

  function renderHome() {
    state.view = 'home';
    main.innerHTML = hero() + principles() + order() + casesSection() + tokens() + aiSection() +
      '<footer class="foot"><span>자료: 유튜브 「디자이너 마디」(@UXUIDesign) 영상 62개의 자막과 화면. 와이어프레임은 바뀐 점만 남겨 다시 그린 그림입니다.</span><a href="kits/blogdeck/example/">발표 키트 blogdeck 예시 →</a> <a href="#book">교과서 전문 읽기 →</a></footer>';
    main.querySelector('.filters').addEventListener('click', function (ev) {
      var b = ev.target.closest('.chip'); if (!b) return;
      var v = b.getAttribute('data-ch');
      state.chapter = v ? Number(v) : null; state.shown = PAGE;
      paintCases();
    });
    var input = main.querySelector('.search');
    input.addEventListener('input', function () { state.query = input.value.trim(); state.shown = PAGE; paintCases(); });
    main.querySelector('.more button').addEventListener('click', function () { state.shown += PAGE; paintCases(); });
    paintCases();
  }

  function renderBook(key) {
    state.view = 'book';
    var cnt = counts();
    var toc = DS.book.filter(function (c) { return c.key !== 'intro'; }).map(function (c) {
      var label = typeof c.no === 'number' ? c.no + '장 ' + c.title : (c.no || '') + ' ' + c.title;
      return '<a href="#book/' + esc(c.key) + '">' + esc(label) + '</a>';
    }).join('');
    var body = DS.book.map(function (c) {
      var head = c.key === 'intro' ? '<h2><small>읽기 전에</small>UI 디자인 판단 교과서</h2>' :
        '<h2><small>' + esc(typeof c.no === 'number' ? pad2(c.no) + ' —' : (c.no || '') + ' —') + '</small>' + esc(c.title) + '</h2>';
      var see = typeof c.no === 'number' && cnt[c.no] ? '<a class="see" href="#cases/ch' + c.no + '">이 장의 전·후 사례 ' + cnt[c.no] + '개 →</a>' : '';
      return '<section class="chapter" id="' + esc(c.key) + '">' + head + see + c.html + '</section>';
    }).join('');
    main.innerHTML = '<div class="book in"><nav class="toc" aria-label="교과서 목차">' + toc + '</nav><article>' + body + '</article></div>';
  }

  function route() {
    var h = decodeURIComponent(location.hash.replace(/^#/, ''));
    var m;
    if (h === 'book' || h.indexOf('book/') === 0) {
      if (state.view !== 'book') renderBook();
      var key = h.split('/')[1];
      var t = key && document.getElementById(key);
      if (t) t.scrollIntoView(); else if (!key) window.scrollTo(0, 0);
      return;
    }
    if ((m = h.match(/^cases\/ch(\d+)$/))) {
      state.chapter = Number(m[1]); state.shown = PAGE;
      if (state.view !== 'home') renderHome(); else paintCases();
      document.getElementById('cases').scrollIntoView();
      return;
    }
    if (state.view !== 'home') renderHome();
    var target = h && document.getElementById(h);
    if (target) target.scrollIntoView(); else if (!h) window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', route);
  route();
})();
