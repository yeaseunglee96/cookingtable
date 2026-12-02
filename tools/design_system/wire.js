/* 와이어프레임 그리기: 사례 JSON의 요소 목록을 SVG 문자열로 바꾼다. 브라우저와 Node에서 같이 쓴다.
   render(frame, list)          — 한 상태만 그린다(미리보기·정적).
   morph(frame, before, after)  — 전·후를 한 SVG에 담고, 같은 요소끼리 짝지어 위치·크기·색이 움직이며 바뀌게 한다.
                                  상태 전환은 setState(svg, 'b'|'a'). 모양은 참고 영상의 회색 뼈대(skeleton) 와이어프레임. */
(function (root) {
  'use strict';
  var TOKENS = {
    ink: '#262626', text2: '#555555', muted: '#8a8a8a', faint: '#ebebeb',
    surface: '#f4f4f4', line: '#ececec', white: '#ffffff', dark: '#2b2b2b',
    brand: '#1f57e6', brandSoft: '#e6edfd', danger: '#d93025', ok: '#1e8e3e',
    mark: '#f2644e'
  };
  function col(v, fallback) {
    if (v === undefined || v === null || v === '') return fallback;
    if (v === 'none') return 'none';
    if (TOKENS[v]) return TOKENS[v];
    return /^#[0-9a-fA-F]{3,8}$/.test(v) ? v : fallback;
  }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  /* 채움색이 어두우면 글자를 흰색으로 */
  function isDark(hex) {
    if (!/^#[0-9a-fA-F]{6}$/.test(hex)) return false;
    var r = parseInt(hex.substr(1, 2), 16), g = parseInt(hex.substr(3, 2), 16), b = parseInt(hex.substr(5, 2), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140;
  }
  function n(v, d) { v = Number(v); return isFinite(v) ? v : (d || 0); }
  function r2(v) { return Math.round(v * 100) / 100; }

  var ICONS = {
    search: '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5 5"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    back: '<path d="m15 5-7 7 7 7"/>',
    chevron: '<path d="m9 5 7 7-7 7"/>',
    down: '<path d="m5 9 7 7 7-7"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    heart: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10Z"/>',
    cart: '<path d="M3 4h2l2.4 11h10.2L20 8H7"/><circle cx="9" cy="19.5" r="1.3"/><circle cx="17" cy="19.5" r="1.3"/>',
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15Z"/><path d="M10 20.5h4"/>',
    user: '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20a7 7 0 0 1 14 0"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    star: '<path d="m12 4 2.4 5 5.4.6-4 3.7 1.1 5.3L12 16l-4.9 2.6 1.1-5.3-4-3.7 5.4-.6Z"/>',
    home: '<path d="M4 11 12 4l8 7v9h-5v-6H9v6H4Z"/>',
    share: '<circle cx="6" cy="12" r="2.2"/><circle cx="17" cy="6" r="2.2"/><circle cx="17" cy="18" r="2.2"/><path d="m8 11 7-4M8 13l7 4"/>',
    more: '<circle cx="5.5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="18.5" cy="12" r="1.2"/>',
    filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
    calendar: '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
    chat: '<path d="M5 6h14v10H10l-4 3.5V16H5Z"/>',
    send: '<path d="M4 12 20 5l-5 15-3-6Z"/>',
    image: '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m5 18 5-5 3 3 2-2 4 4"/>',
    play: '<path d="M8 5.5v13l10-6.5Z"/>',
    info: '<circle cx="12" cy="12" r="8"/><path d="M12 11v5M12 8v.1"/>',
    lock: '<rect x="5.5" y="10.5" width="13" height="9.5" rx="2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
    grid: '<rect x="4.5" y="4.5" width="6" height="6" rx="1"/><rect x="13.5" y="4.5" width="6" height="6" rx="1"/><rect x="4.5" y="13.5" width="6" height="6" rx="1"/><rect x="13.5" y="13.5" width="6" height="6" rx="1"/>',
    location: '<path d="M12 20s-6-5.5-6-10a6 6 0 0 1 12 0c0 4.5-6 10-6 10Z"/><circle cx="12" cy="10" r="2"/>',
    setting: '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3M6 6l2.1 2.1M15.9 15.9 18 18M6 18l2.1-2.1M15.9 8.1 18 6"/>'
  };
  /* 사진 자리 표시(단위 좌표, 가운데 0,0) */
  var PHOTO = '<path d="M-1 .7l.8-.9.5.5.4-.4.3.8Z"/><circle cx=".35" cy="-.45" r=".18"/>';

  /* 글자 폭 어림: 한글 1.0, 라틴·숫자 0.58, 공백 0.3, 기호 0.45 (크기 배수) + 자간 */
  function textWidth(str, size, ls) {
    var w = 0;
    for (var i = 0; i < str.length; i++) {
      var ch = str.charCodeAt(i);
      w += ch >= 0x1100 ? 1 : ch === 32 ? 0.3 : /[A-Za-z0-9]/.test(str[i]) ? 0.58 : 0.45;
    }
    return w * size + (ls || 0) * str.length;
  }
  /* 요소 하나의 영역(짝짓기·표시 번호 자리). */
  function bbox(e) {
    switch (e.t) {
      case 'text': {
        var s = n(e.size, 14), lines = String(e.text || '').split('\n');
        var longest = lines.reduce(function (m, l) { return Math.max(m, textWidth(l, s, n(e.ls))); }, 0);
        var w = n(e.w, longest);
        var x = n(e.x);
        if (e.align === 'middle') x -= w / 2; else if (e.align === 'end') x -= w;
        return { x: x, y: n(e.y) - s, w: w, h: s * 1.25 + (lines.length - 1) * n(e.lh, 1.45) * s };
      }
      case 'line': return { x: Math.min(n(e.x1), n(e.x2)), y: Math.min(n(e.y1), n(e.y2)) - 2, w: Math.abs(n(e.x2) - n(e.x1)) || 4, h: Math.abs(n(e.y2) - n(e.y1)) + 4 };
      case 'circle': return { x: n(e.cx) - n(e.r), y: n(e.cy) - n(e.r), w: n(e.r) * 2, h: n(e.r) * 2 };
      case 'icon': return { x: n(e.x), y: n(e.y), w: n(e.s, 24), h: n(e.s, 24) };
      case 'bars': { var l = n(e.lines, 3), g = n(e.gap, 14); return { x: n(e.x), y: n(e.y), w: n(e.w), h: (l - 1) * g + n(e.h, 6) }; }
      default: return { x: n(e.x), y: n(e.y), w: n(e.w), h: n(e.h) };
    }
  }

  /* 요소 → 원자(atom) 목록. 원자 하나 = SVG 노드 하나. p는 CSS로 움직일 수 있는 값. */
  function atoms(e) {
    var out = [];
    var op = e.opacity !== undefined ? n(e.opacity, 1) : 1;
    var sw = n(e.sw, 1);
    switch (e.t) {
      case 'box': case 'button': case 'input': case 'chip': {
        var fill = col(e.fill, e.t === 'button' ? TOKENS.ink : e.t === 'chip' ? TOKENS.surface : TOKENS.white);
        var stroke = col(e.stroke, e.t === 'input' ? '#e2e2e2' : 'none');
        var rx = e.r !== undefined ? n(e.r) : (e.t === 'chip' ? n(e.h) / 2 : e.t === 'box' ? 0 : 8);
        out.push({ k: 'r', tag: 'rect', attrs: (e.dash ? ' stroke-dasharray="4 4"' : '') + (e.shadow ? ' filter="url(#SH)"' : ''),
          p: { tx: n(e.x), ty: n(e.y), w: n(e.w), h: n(e.h), rx: rx, fill: fill, stroke: stroke, sw: sw, op: op } });
        if (e.text) {
          var dark = e.t === 'button' && !e.fill ? true : isDark(fill);
          var tc = col(e.color, dark ? TOKENS.white : (e.t === 'input' ? TOKENS.muted : TOKENS.ink));
          var al = e.align || (e.t === 'input' ? 'start' : 'middle');
          var tx = al === 'start' ? n(e.x) + n(e.pad, 14) : al === 'end' ? n(e.x) + n(e.w) - n(e.pad, 14) : n(e.x) + n(e.w) / 2;
          var size = n(e.size, 14);
          out.push({ k: 't', tag: 'text', text: String(e.text), attrs: ' text-anchor="' + al + '" font-weight="' + n(e.weight, e.t === 'button' ? 600 : 400) + '"',
            p: { tx: tx, ty: n(e.y) + n(e.h) / 2 + size * 0.36, fs: size, fill: tc, op: op } });
        }
        break;
      }
      case 'text': {
        var lines = String(e.text || '').split('\n');
        var s = n(e.size, 14), lh = n(e.lh, 1.45) * s;
        lines.forEach(function (line, i) {
          out.push({ k: 't' + i, tag: 'text', text: line,
            attrs: ' text-anchor="' + (e.align || 'start') + '" font-weight="' + n(e.weight, 400) + '"' + (e.ls ? ' letter-spacing="' + n(e.ls) + '"' : ''),
            p: { tx: n(e.x), ty: n(e.y) + i * lh, fs: s, fill: col(e.color, TOKENS.ink), op: op } });
        });
        break;
      }
      case 'line': {
        var x1 = n(e.x1), y1 = n(e.y1), x2 = n(e.x2), y2 = n(e.y2), t = n(e.sw, 1), c = col(e.color, TOKENS.line);
        if (x1 === x2 || y1 === y2) {
          /* 가로·세로 선은 얇은 사각형으로 — 길이·위치가 움직일 수 있게 */
          var horiz = y1 === y2;
          out.push({ k: 'r', tag: 'rect', attrs: e.dash ? ' stroke-dasharray="4 4"' : '',
            p: { tx: horiz ? Math.min(x1, x2) : x1 - t / 2, ty: horiz ? y1 - t / 2 : Math.min(y1, y2), w: horiz ? Math.abs(x2 - x1) : t, h: horiz ? t : Math.abs(y2 - y1), rx: 0, fill: c, stroke: 'none', sw: 0, op: op } });
        } else {
          out.push({ k: 'p', tag: 'path', attrs: ' d="M' + x1 + ' ' + y1 + 'L' + x2 + ' ' + y2 + '" stroke-width="' + t + '"' + (e.dash ? ' stroke-dasharray="4 4"' : ''),
            p: { tx: 0, ty: 0, fill: 'none', stroke: c, op: op } });
        }
        break;
      }
      case 'circle':
        out.push({ k: 'c', tag: 'circle', attrs: '', p: { tx: n(e.cx), ty: n(e.cy), r: n(e.r), fill: col(e.fill, TOKENS.surface), stroke: col(e.stroke, 'none'), sw: sw, op: op } });
        break;
      case 'img': {
        var x = n(e.x), y = n(e.y), w = n(e.w), h = n(e.h);
        out.push({ k: 'r', tag: 'rect', attrs: '', p: { tx: x, ty: y, w: w, h: h, rx: n(e.r, 0), fill: col(e.fill, '#efefef'), stroke: 'none', sw: 0, op: op } });
        out.push({ k: 'g', tag: 'g', inner: PHOTO, attrs: '', p: { tx: x + w / 2, ty: y + h / 2, sc: Math.min(w, h) * 0.18, fill: '#e0e0e0', op: op } });
        if (e.text) out.push({ k: 't', tag: 'text', text: String(e.text), attrs: ' text-anchor="middle"', p: { tx: x + w / 2, ty: y + h - 10, fs: 11, fill: TOKENS.muted, op: op } });
        break;
      }
      case 'icon': {
        var sz = n(e.s, 24), ic = col(e.color, TOKENS.ink);
        out.push({ k: 'i', tag: 'g', inner: ICONS[e.name] || ICONS.grid, attrs: ' stroke-width="' + n(e.sw, 1.7) + '" stroke-linecap="round" stroke-linejoin="round"',
          p: { tx: n(e.x), ty: n(e.y), sc: sz / 24, fill: e.filled ? ic : 'none', stroke: ic, op: op } });
        break;
      }
      case 'bars': {
        var ln = n(e.lines, 3), g = n(e.gap, 14), bh = n(e.h, 6);
        for (var k = 0; k < ln; k++) {
          var bw = k === ln - 1 && ln > 1 ? n(e.w) * 0.62 : n(e.w);
          out.push({ k: 'b' + k, tag: 'rect', attrs: '', p: { tx: n(e.x), ty: n(e.y) + k * g, w: bw, h: bh, rx: bh / 2, fill: col(e.color, TOKENS.faint), stroke: 'none', sw: 0, op: op } });
        }
        break;
      }
    }
    return out;
  }

  function style(p, hidden) {
    var s = (p.fs !== undefined ? 'white-space:pre;' : '') + 'transform:translate(' + r2(p.tx) + 'px,' + r2(p.ty) + 'px)' + (p.sc !== undefined ? ' scale(' + r2(p.sc) + ')' : '') + ';';
    if (p.w !== undefined) s += 'width:' + r2(Math.max(0, p.w)) + 'px;height:' + r2(Math.max(0, p.h)) + 'px;rx:' + r2(p.rx) + 'px;';
    if (p.r !== undefined) s += 'r:' + r2(p.r) + 'px;';
    if (p.fs !== undefined) s += 'font-size:' + r2(p.fs) + 'px;';
    if (p.fill !== undefined) s += 'fill:' + p.fill + ';';
    if (p.stroke !== undefined) s += 'stroke:' + p.stroke + ';';
    if (p.sw !== undefined) s += 'stroke-width:' + p.sw + 'px;';
    s += 'opacity:' + (hidden ? 0 : (p.op === undefined ? 1 : p.op)) + ';';
    return s;
  }
  function node(a, st, extra) {
    var body = a.tag === 'text' ? esc(a.text) : (a.inner || '');
    return '<' + a.tag + a.attrs + (extra || '') + ' style="' + st + '">' + body + '</' + a.tag + '>';
  }

  function marker(e, cls) {
    var b = bbox(e), p = 4, cx = b.x + b.w + p, cy = b.y - p;
    return '<g class="mk ' + cls + '"><rect x="' + r2(b.x - p) + '" y="' + r2(b.y - p) + '" width="' + r2(b.w + p * 2) + '" height="' + r2(b.h + p * 2) + '" rx="6" fill="none" stroke="' + TOKENS.mark + '" stroke-width="1.6"/>' +
      '<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="11" fill="' + TOKENS.mark + '"/><text x="' + r2(cx) + '" y="' + r2(cy + 4.5) + '" font-size="13" font-weight="700" fill="#fff" text-anchor="middle">' + esc(e.mark) + '</text></g>';
  }

  /* 창 틀: 웹은 신호등 점이 있는 제목 막대, 모바일은 둥근 기기 틀. 콘텐츠는 (0,0)부터 w×h. */
  function chrome(frame, uid) {
    var w = n(frame && frame.w, 360), h = n(frame && frame.h, 720), kind = (frame && frame.kind) || 'mobile';
    var bar = kind === 'web' ? 34 : 0;
    var rad = kind === 'mobile' ? 30 : kind === 'web' ? 12 : 14;
    var pad = 24;
    var vb = (-pad) + ' ' + (-pad - bar) + ' ' + (w + pad * 2) + ' ' + (h + bar + pad * 2);
    var head = '<defs><filter id="SH" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="3" stdDeviation="5" flood-color="#000" flood-opacity=".08"/></filter>' +
      '<filter id="FS' + uid + '" x="-10%" y="-10%" width="120%" height="130%"><feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#000" flood-opacity=".07"/></filter>' +
      '<clipPath id="CL' + uid + '"><rect width="' + w + '" height="' + h + '"' + (kind === 'web' ? ' rx="0"' : ' rx="' + rad + '"') + '/></clipPath></defs>';
    head += '<rect x="0" y="' + (-bar) + '" width="' + w + '" height="' + (h + bar) + '" rx="' + rad + '" fill="#fff" filter="url(#FS' + uid + ')"/>';
    if (bar) {
      head += '<circle cx="18" cy="-17" r="4.5" fill="#ff5f57"/><circle cx="33" cy="-17" r="4.5" fill="#febc2e"/><circle cx="48" cy="-17" r="4.5" fill="#28c840"/>' +
        '<rect x="' + (w / 2 - 110) + '" y="-24" width="220" height="14" rx="7" fill="#f1f1f1"/><path d="M0 0H' + w + '" stroke="#efefef"/>';
    }
    head += '<rect width="' + w + '" height="' + h + '" fill="' + col(frame && frame.bg, TOKENS.white) + '"' + (kind === 'web' ? '' : ' rx="' + rad + '"') + '/>';
    return { vb: vb, head: head, w: w, h: h };
  }

  var counter = 0;
  function open(frame, label, cls) {
    counter += 1;
    var c = chrome(frame, counter);
    return { uid: counter, c: c, start: '<svg class="wire' + (cls ? ' ' + cls : '') + '" xmlns="http://www.w3.org/2000/svg" viewBox="' + c.vb + '" role="img" aria-label="' + esc(label || '와이어프레임') + '">' + c.head + '<g clip-path="url(#CL' + counter + ')">' };
  }

  /* 한 상태만 */
  function render(frame, list, label) {
    var o = open(frame, label);
    var s = o.start;
    (list || []).forEach(function (e) { atoms(e).forEach(function (a) { s += node(a, style(a.p)); }); });
    s += '</g>';
    (list || []).forEach(function (e) { if (e.mark) s += marker(e, 'on'); });
    return (s + '</svg>').replace(/url\(#SH\)/g, 'url(#SH)');
  }

  /* 전·후 짝짓기: k가 같으면 짝, 다음은 종류·글자가 같은 것, 마지막으로 종류가 같고 가까운 것. */
  function pairUp(before, after, frame) {
    var diag = Math.hypot(n(frame && frame.w, 360), n(frame && frame.h, 720));
    var used = {}, match = {};
    function center(e) { var b = bbox(e); return [b.x + b.w / 2, b.y + b.h / 2, b.w, b.h]; }
    function take(test) {
      after.forEach(function (a, ai) {
        if (match[ai] !== undefined) return;
        var best = -1, bestD = Infinity;
        before.forEach(function (b, bi) {
          if (used[bi] || !test(a, b)) return;
          var ca = center(a), cb = center(b), d = Math.hypot(ca[0] - cb[0], ca[1] - cb[1]);
          if (d < bestD) { bestD = d; best = bi; }
        });
        if (best >= 0) { match[ai] = best; used[best] = true; }
      });
    }
    take(function (a, b) { return a.k !== undefined && a.k === b.k; });
    take(function (a, b) { return a.k === undefined && b.k === undefined && a.t === b.t && a.text && a.text === b.text; });
    take(function (a, b) { return a.t === b.t && a.k === undefined && b.k === undefined && !(a.t === 'icon' && a.name !== b.name); });
    /* 너무 멀리 떨어진 짝은 버린다(엉뚱한 날아다님 방지) */
    Object.keys(match).forEach(function (ai) {
      var a = after[ai], b = before[match[ai]];
      if (a.k !== undefined) return;
      var ca = center(a), cb = center(b);
      if (Math.hypot(ca[0] - cb[0], ca[1] - cb[1]) > diag * 0.45) { delete used[match[ai]]; delete match[ai]; }
    });
    return { match: match, used: used };
  }

  function morph(frame, before, after, label) {
    before = before || []; after = after || [];
    var o = open(frame, label, 'morph');
    var pr = pairUp(before, after, frame);
    /* 그리는 순서: 후 순서를 기준으로, 전에만 있는 요소는 전 목록에서 앞 요소 뒤에 끼운다 */
    var seq = after.map(function (a, ai) { return { a: a, b: pr.match[ai] !== undefined ? before[pr.match[ai]] : null, bi: pr.match[ai] }; });
    var posOfBefore = {};
    seq.forEach(function (it, i) { if (it.bi !== undefined) posOfBefore[it.bi] = it; });
    var orphans = [];
    before.forEach(function (b, bi) { if (!pr.used[bi]) orphans.push({ a: null, b: b, bi: bi }); });
    orphans.forEach(function (it) {
      var anchor = null;
      for (var j = it.bi - 1; j >= 0; j--) if (posOfBefore[j]) { anchor = posOfBefore[j]; break; }
      var idx = anchor ? seq.indexOf(anchor) + 1 : 0;
      seq.splice(idx, 0, it);
      posOfBefore[it.bi] = it;
    });
    var s = o.start;
    seq.forEach(function (it) {
      var A = it.a ? atoms(it.a) : [], B = it.b ? atoms(it.b) : [];
      var keys = {};
      B.forEach(function (x) { keys[x.k] = keys[x.k] || {}; keys[x.k].b = x; });
      A.forEach(function (x) { keys[x.k] = keys[x.k] || {}; keys[x.k].a = x; });
      Object.keys(keys).forEach(function (k) {
        var pb = keys[k].b, pa = keys[k].a;
        if (pb && pa && pb.tag === pa.tag && (pb.tag !== 'text' || pb.text === pa.text) && pb.inner === pa.inner && pb.attrs === pa.attrs) {
          var sb = style(pb.p), sa = style(pa.p);
          s += node(pa, sb, ' data-b="' + sb + '" data-a="' + sa + '"');
        } else {
          if (pb) { var b1 = style(pb.p), b0 = style(pb.p, true); s += node(pb, b1, ' data-b="' + b1 + '" data-a="' + b0 + '"'); }
          if (pa) { var a1 = style(pa.p), a0 = style(pa.p, true); s += node(pa, a0, ' data-b="' + a0 + '" data-a="' + a1 + '"'); }
        }
      });
    });
    s += '</g>';
    before.forEach(function (e) { if (e.mark) s += marker(e, 'mb on'); });
    after.forEach(function (e) { if (e.mark) s += marker(e, 'ma'); });
    return s + '</svg>';
  }

  /* 브라우저에서 상태 바꾸기 */
  function setState(svg, state) {
    var key = state === 'a' ? 'data-a' : 'data-b';
    var list = svg.querySelectorAll('[data-a]');
    for (var i = 0; i < list.length; i++) list[i].setAttribute('style', list[i].getAttribute(key));
    var mb = svg.querySelectorAll('.mb'), ma = svg.querySelectorAll('.ma');
    for (var j = 0; j < mb.length; j++) mb[j].classList.toggle('on', state !== 'a');
    for (var k = 0; k < ma.length; k++) ma[k].classList.toggle('on', state === 'a');
    svg.setAttribute('data-state', state);
  }

  var api = { render: render, morph: morph, setState: setState, tokens: TOKENS, icons: Object.keys(ICONS) };
  if (typeof module === 'object' && module.exports) module.exports = api; else root.Wire = api;
})(this);
