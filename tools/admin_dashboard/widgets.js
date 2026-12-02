/* 위젯 에셋(widgets.css 짝). 화면 코드가 값만 넘기면 카드 조각(HTML 문자열)을 돌려준다.
   - 어떤 값도 만들지 않는다. 예시 값이면 부르는 쪽이 example:true로 알리고, 카드에 '예시'가 붙는다.
   - intro(root)는 처음 볼 때만 카드가 차례로 떠오르고 숫자·게이지·눈금이 차오르게 한다.
     움직임 줄이기 설정이면 바로 최종 상태를 보여 준다.
   쓰는 곳 기준은 DESIGN_SYSTEM.md '두 에셋 고르기'. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NS = "http://www.w3.org/2000/svg";
  const ICON = {
    ok: "M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z",
    warn: "M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z",
    bad: "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z",
  };
  const WORD = { ok: "좋음", warn: "주의", bad: "위험" };
  const clamp01 = (v) => Math.max(0, Math.min(1, Number(v) || 0));

  // ---------- 카드 틀 ----------
  function state(s) { return s ? `<span class="w-state ${s}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[s]}"/></svg>${WORD[s]}</span>` : ""; }
  function head(o) {
    return `<div class="w-head"><span class="w-title">${esc(o.title)}${o.live ? `<span class="w-eq${o.live === "off" ? " off" : ""}" aria-hidden="true"><i></i><i></i><i></i><i></i></span>` : ""}${o.example ? `<span class="w-ex">예시</span>` : ""}</span>${o.state ? state(o.state) : o.aside ? `<span class="w-aside">${o.aside}</span>` : ""}</div>`;
  }
  function card(o, body) {
    return `<section class="w-card${o.span ? ` w${o.span}` : ""}${o.night ? " w-night" : ""}" aria-label="${esc(o.title)}">${o.noHead ? "" : head(o)}${body}</section>`;
  }
  // 숫자: 처음 볼 때 0부터 올라간다. 단위는 작게.
  function big(value, unit, dec = 0) {
    return `<div class="w-big w-num"><span data-w-to="${value}" data-w-dec="${dec}">${fmt(value, dec)}</span>${unit ? `<small>${esc(unit)}</small>` : ""}</div>`;
  }
  const fmt = (v, dec) => Number(v).toLocaleString("ko-KR", { minimumFractionDigits: dec, maximumFractionDigits: dec });

  // ---------- 반원 게이지: 0~1 값, safe = 안전선 위치(0~1) ----------
  function gauge(v, o = {}) {
    return `<div class="w-gauge" data-w-gauge="${clamp01(v)}"${o.safe != null ? ` data-w-safe="${clamp01(o.safe)}"` : ""}>
      <svg viewBox="0 0 200 74" aria-hidden="true"><path class="rest" d="M8 72 A92 92 0 0 1 192 72"/><path class="arc" d="M8 72 A92 92 0 0 1 192 72"/>
      <line class="safe"/><circle class="halo" r="9"/><circle class="dot" r="4.6"/><line class="base" x1="0" y1="72" x2="200" y2="72"/></svg>
      <div class="w-ends w-mono"><span>${esc(o.min ?? "0")}</span><span>${esc(o.max ?? "100%")}</span></div></div>`;
  }
  function paintGauge(el, t) {
    const arc = el.querySelector(".arc"), L = arc.getTotalLength ? arc.getTotalLength() : 0;
    if (!L) return;
    const v = Number(el.dataset.wGauge) * t;
    arc.style.strokeDasharray = L; arc.style.strokeDashoffset = L * (1 - v);
    const p = arc.getPointAtLength(Math.max(0.01, L * v));
    for (const c of el.querySelectorAll("circle")) { c.setAttribute("cx", p.x); c.setAttribute("cy", p.y); }
    if (el.dataset.wSafe != null && !el.dataset.wSafeDone) {
      const q = arc.getPointAtLength(L * Number(el.dataset.wSafe)), dx = q.x - 100, dy = q.y - 72, d = Math.hypot(dx, dy) || 1, s = el.querySelector(".safe");
      s.setAttribute("x1", 100 + (dx / d) * 84); s.setAttribute("y1", 72 + (dy / d) * 84); s.setAttribute("x2", 100 + (dx / d) * 100); s.setAttribute("y2", 72 + (dy / d) * 100);
      el.dataset.wSafeDone = "1";
    }
  }

  // ---------- 눈금 링: 60눈금, frac만큼 파랑, thr 위치는 빨간 눈금 ----------
  function ring(frac, center, o = {}) {
    let lines = "";
    const N = 60, hit = Math.round(N * clamp01(frac)), thr = o.thr != null ? Math.round(N * clamp01(o.thr)) : -1;
    for (let k = 0; k < N; k++) {
      const a = (k / N) * Math.PI * 2 - Math.PI / 2, long = k % 5 === 0, r1 = long ? 78 : 82;
      const cls = [k < hit ? "hit" : "", k === thr ? "thr" : ""].filter(Boolean).join(" ");
      lines += `<line${cls ? ` class="${cls}"` : ""} data-k="${k}" x1="${(100 + r1 * Math.cos(a)).toFixed(1)}" y1="${(100 + r1 * Math.sin(a)).toFixed(1)}" x2="${(100 + 92 * Math.cos(a)).toFixed(1)}" y2="${(100 + 92 * Math.sin(a)).toFixed(1)}" stroke-width="${long ? 2 : 1.4}"/>`;
    }
    return `<div class="w-ring" data-w-ring="${hit}"><svg viewBox="0 0 200 200" aria-hidden="true">${lines}</svg><div class="c">${center}</div></div>`;
  }

  // ---------- 세로 막대: 마지막 칸이 '지금' ----------
  function bars(values, labels = [], o = {}) {
    const max = Math.max(1, ...values);
    return `<div class="w-bars">${values.map((v, i) => `<div class="w-bar${i === values.length - 1 ? " now" : ""}"${o.titles ? ` title="${esc(o.titles[i])}"` : ""}><div class="col"><i style="--h:${((v / max) * 100).toFixed(1)}%"></i></div><small class="w-mono">${esc(labels[i] || "")}</small></div>`).join("")}</div>`;
  }

  // ---------- 가로 미터: rows = [{name, value, frac, thr?, accent?, icon}] ----------
  const ROW_ICON = {
    disk: '<rect x="2" y="4" width="12" height="8" rx="2"/><path d="M5 9h.01"/>',
    image: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M2 10l3.5-3 3 2.5L11 7l3 3"/>',
    db: '<ellipse cx="8" cy="4" rx="5" ry="2"/><path d="M3 4v8c0 1.1 2.2 2 5 2s5-.9 5-2V4"/>',
    doc: '<path d="M4 2h6l3 3v9H4z"/><path d="M6 8h5M6 11h5"/>',
  };
  function meters(rows) {
    return `<div class="w-rows">${rows.map((r) => `<div class="w-row${r.accent ? " acc" : ""}"><span class="w-ico"><svg viewBox="0 0 16 16" aria-hidden="true">${ROW_ICON[r.icon] || ROW_ICON.doc}</svg></span><div><div class="lab"><span>${esc(r.name)}</span><span class="w-mono">${esc(r.value)}</span></div><div class="w-meter"><i style="--w:${(clamp01(r.frac) * 100).toFixed(1)}%"></i>${r.thr != null ? `<u style="left:${(clamp01(r.thr) * 100).toFixed(0)}%"></u>` : ""}</div></div></div>`).join("")}</div>`;
  }

  // ---------- 점 격자: rows = [{label, cells:[{v:0~1, accent, title}]}] ----------
  function dots(rows, ticks = []) {
    return `<div class="w-heat">${rows.map((r) => `<span class="dl w-mono">${esc(r.label)}</span><div class="w-dots">${r.cells.map((c) => `<i class="${c.accent ? "job" : ""}" style="--o:${(0.12 + clamp01(c.v) * 0.88).toFixed(2)}" title="${esc(c.title || "")}"></i>`).join("")}</div>`).join("")}${ticks.length ? `<div class="w-dticks w-mono">${ticks.map((t) => `<span>${esc(t)}</span>`).join("")}</div>` : ""}</div>`;
  }

  // ---------- 처음 등장 ----------
  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function settle(root) {
    root.querySelectorAll("[data-w-gauge]").forEach((g) => paintGauge(g, 1));
    root.querySelectorAll("[data-w-to]").forEach((n) => { n.textContent = fmt(n.dataset.wTo, Number(n.dataset.wDec) || 0); });
    root.querySelectorAll("[data-w-ring]").forEach((r) => { const hit = Number(r.dataset.wRing); r.querySelectorAll("line").forEach((l, k) => l.classList.toggle("hit", k < hit)); });
  }
  function intro(root, play) {
    const grid = root.querySelector(".w");
    if (!grid) return () => {};
    if (!play || reduced()) { grid.classList.remove("w-intro"); settle(root); return () => {}; }
    const timers = [];
    const later = (fn, ms) => timers.push(setTimeout(fn, ms));
    grid.classList.add("w-intro");
    grid.querySelectorAll(".w-card").forEach((c, i) => { c.style.transitionDelay = `${i * 80}ms`; });
    const rings = [...grid.querySelectorAll("[data-w-ring]")];
    rings.forEach((r) => r.querySelectorAll("line.hit").forEach((l) => l.classList.remove("hit")));
    root.querySelectorAll("[data-w-to]").forEach((n) => { n.textContent = fmt(0, Number(n.dataset.wDec) || 0); });
    root.querySelectorAll("[data-w-gauge]").forEach((g) => paintGauge(g, 0));
    void grid.offsetWidth;
    later(() => {
      grid.classList.remove("w-intro");
      later(() => grid.querySelectorAll(".w-card").forEach((c) => { c.style.transitionDelay = ""; }), 1400);
      later(() => {
        const t0 = Date.now(), ms = 1400;
        const step = () => {
          const k = Math.min(1, (Date.now() - t0) / ms), e = 1 - Math.pow(1 - k, 3);
          root.querySelectorAll("[data-w-to]").forEach((n) => { n.textContent = fmt(Number(n.dataset.wTo) * e, Number(n.dataset.wDec) || 0); });
          root.querySelectorAll("[data-w-gauge]").forEach((g) => paintGauge(g, e));
          if (k < 1) later(step, 16);
        };
        step();
        rings.forEach((r) => { const lines = r.querySelectorAll("line"), hit = Number(r.dataset.wRing); for (let k = 0; k < hit; k++) later(() => lines[k].classList.add("hit"), k * 22); });
      }, 380);
    }, 30);
    return () => { timers.forEach(clearTimeout); settle(root); grid.classList.remove("w-intro"); };
  }

  window.Widgets = { esc, state, head, card, big, gauge, ring, bars, meters, dots, intro, settle, _paintGauge: paintGauge };
  if (typeof module !== "undefined") module.exports = window.Widgets;
})();
