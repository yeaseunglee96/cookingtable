/* blogdeck — 목록 + 슬라이드 발표 엔진
   사용법: kit/blogdeck.css·kit/blogdeck.js를 읽고, content.js에서 BD.start({...})를 부른다.
   키: → Space PageDown 다음 · ← PageUp 이전 · Esc/H 목록 · 1~9 주제로 가기 · F 전체 화면 · D 어두운 화면 */
(function () {
  "use strict";

  /* ── 픽셀 아이콘 (10×10, '#'이 칠한 칸) ── */
  const ICONS = {
    logo: ["....#.....", "..######..", ".########.", "##..##..##", "##..##..##", ".########.", ".##....##.", "..######..", "..#....#..", ".##....##."],
    chart: ["#.........", "#.......##", "#.......##", "#....##.##", "#....##.##", "#.##.##.##", "#.##.##.##", "#.##.##.##", "##########", ".........."],
    phone: ["..######..", "..#....#..", "..#.##.#..", "..#....#..", "..#.##.#..", "..#....#..", "..#.##.#..", "..#....#..", "..#.##.#..", "..######.."],
    layers: ["..######..", "..........", ".########.", "..........", "##########", "..........", ".########.", "..........", "..######..", ".........."],
    pipe: ["##........", "##........", ".#........", ".####.....", "....#.....", "....###...", "....###...", "......#...", "......####", "........##"],
    flask: ["...####...", "....##....", "....##....", "....##....", "...#..#...", "..#....#..", ".#.####.#.", "#.######.#", "#.######.#", ".########."],
    camera: ["..........", "...###....", "##########", "#...##...#", "#..#..#..#", "#..#..#..#", "#...##...#", "##########", "..........", ".........."],
    live: ["..........", "#........#", "#.#....#.#", "#.#.##.#.#", "#.#.##.#.#", "#.#....#.#", "#........#", "....##....", "....##....", "...####..."],
    bulb: ["...####...", "..#....#..", ".#......#.", ".#......#.", ".#......#.", "..#....#..", "...#..#...", "...####...", "...####...", "....##...."]
  };
  function icon(name, label) {
    const g = ICONS[name] || ICONS.logo;
    let r = "";
    g.forEach((row, y) => [...row].forEach((c, x) => { if (c === "#") r += `<rect x="${x}" y="${y}" width="1.02" height="1.02"/>`; }));
    const a = label ? `role="img" aria-label="${label}"` : `aria-hidden="true"`;
    return `<svg viewBox="0 0 10 10" fill="currentColor" shape-rendering="crispEdges" ${a}>${r}</svg>`;
  }

  /* ── 슬라이드 안에서 쓰는 조각 ── */
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const BD = {
    icon,
    /* 가로 막대: [{k:'이름', v:0.69, label:'69%', hl:true, tip:'설명'}], {max:1, goal:0.9} */
    bars(rows, opt = {}) {
      const max = opt.max || Math.max(...rows.map((r) => r.v));
      const goal = opt.goal != null ? `<span class="goal" style="left:${(opt.goal / max) * 100}%" title="${esc(opt.goalLabel || "목표")}"></span>` : "";
      return `<div class="bd-bars" role="list">${rows.map((r) =>
        `<div class="bd-bar${r.hl ? " hl" : ""}" role="listitem"${r.tip ? ` title="${esc(r.tip)}"` : ""}>
          <span class="k">${r.k}</span>
          <span class="track"><span class="fill" style="width:${(r.v / max) * 100}%"></span>${goal}</span>
          <span class="v">${r.label}</span></div>`).join("")}</div>`;
    },
    stats(items) {
      return `<div class="bd-stats">${items.map((s) => `<div class="bd-stat"><b${s.hl ? ' class="hl"' : ""}>${s.v}</b><span>${s.k}</span></div>`).join("")}</div>`;
    },
    flow(steps) {
      return `<div class="bd-flow">${steps.map((s, i) => (i ? `<span class="arrow">→</span>` : "") +
        `<div class="step${s.hl ? " hl" : ""}"><small>${s.n}</small>${s.t}</div>`).join("")}</div>`;
    },
    /* 피드백 루프: steps(5개, loop:true는 루프 경계), arc 글, inner 루프 안 단계 [{b,t}], guard [[이름,설명]] */
    loop(o) {
      return `<div class="bd-fl"><div class="bd-fl-main">${o.steps.map((s, i) =>
        `<div class="step${s.hl ? " hl" : ""}${s.loop ? " loop" : ""}${i === o.steps.length - 1 ? " last" : ""}"><small>${s.n}</small>${s.t}</div>`).join("")}
        <div class="bd-fl-arc" aria-hidden="true"><span>${o.arc}</span></div></div>
        <ol class="bd-fl-steps">${o.inner.map((x) => `<li><b>${x.b}</b>${x.t}</li>`).join("")}</ol>
        ${o.guard ? `<div class="bd-fl-guard">${o.guard.map(([k, v]) => `<span><b>${k}</b> ${v}</span>`).join("")}</div>` : ""}</div>`;
    },
    list(items) { return `<ul class="dash">${items.map((i) => `<li>${i}</li>`).join("")}</ul>`; }
  };
  window.BD = BD;

  let deck, flat = [], app, lastPos = -1, seen = -1; /* seen: 마지막으로 본 주제. 목록에서 → 는 그다음 주제로 */

  BD.start = function (d) {
    deck = d;
    /* hide: 숨길 부분 — keys(키 안내) nav(위쪽 메뉴) next(다음 주제) foot(아래 막대) meta(표지 정보 줄) note(작은 설명·출처) */
    (d.hide || []).forEach((h) => document.documentElement.classList.add(`bd-hide-${h}`));
    deck.topics.forEach((t, ti) => {
      const slides = [{ cover: true, h: "표지" }].concat(t.slides);
      t._slides = slides;
      slides.forEach((s, si) => flat.push({ ti, si }));
    });
    document.title = d.title;
    app = document.getElementById("app");
    window.addEventListener("hashchange", render);
    document.addEventListener("keydown", onKey);
    document.addEventListener("click", onClick);
    render();
  };

  function parse() {
    const m = location.hash.match(/^#\/t\/(\d+)\/(\d+)/);
    if (!m) return null;
    const ti = Math.min(+m[1], deck.topics.length - 1);
    return { ti, si: Math.min(+m[2], deck.topics[ti]._slides.length - 1) };
  }
  const go = (ti, si) => { location.hash = `#/t/${ti}/${si}`; };
  const pos = (p) => flat.findIndex((f) => f.ti === p.ti && f.si === p.si);

  function top(active) {
    const groups = [...new Set(deck.topics.map((t) => t.group))];
    return `<header class="bd-top">
      <a class="bd-logo" href="#/" aria-label="목록으로">${icon("logo")}</a>
      <nav class="bd-nav">${groups.map((g, i) => {
        const ti = deck.topics.findIndex((t) => t.group === g);
        return `<a href="#/t/${ti}/0" aria-current="${active === g}"><b>[${i + 1}]</b>${esc(g)}</a>`;
      }).join("")}<a href="#/"${active == null ? ' aria-current="true"' : ""}><b>[H]</b>목록</a></nav>
      <a class="bd-cta" href="#/t/0/0">발표 시작 →</a>
    </header>`;
  }

  function renderIndex() {
    const groups = [...new Set(deck.topics.map((t) => t.group))];
    let body = "";
    groups.forEach((g, gi) => {
      const ts = deck.topics.map((t, ti) => ({ t, ti })).filter((x) => x.t.group === g);
      body += `<h2 class="bd-group"><span>${esc(g)}</span><span>${ts.length}개</span></h2><ul class="bd-list">`;
      ts.forEach(({ t, ti }, k) => {
        const nx = ti === seen + 1, st = nx ? " is-next" : ti <= seen ? " is-done" : "";
        const len = nx && seen >= 0 ? "다음 →" : `${t._slides.length}장`;
        if (gi === 0 && k === 0) {
          body += `<li><a class="bd-feat${st}" href="#/t/${ti}/0">
            <div class="tile">${icon(t.icon)}</div>
            <div><div class="bd-badges"><span class="bd-badge solid">핵심</span><span class="bd-badge">${esc(t.tag || g)}</span></div>
            <h2>${t.title}</h2><p>${t.lede}</p></div>
            <span class="len mono">${len}</span></a></li>`;
        } else {
          body += `<li><a class="bd-row${st}" href="#/t/${ti}/0">${icon(t.icon)}
            <span class="num">${String(ti + 1).padStart(2, "0")}</span>
            <span class="ttl">${t.title}<small>${t.short || ""}</small></span>
            <span class="len">${len}</span></a></li>`;
        }
      });
      body += `</ul>`;
    });
    app.innerHTML = top(null) + `<main class="bd-index">
      <aside class="bd-side"><h1>${esc(deck.brand)}</h1><p>${deck.intro}</p>
        <dl>${(deck.meta || []).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>
        <div class="bd-keys"><kbd>→</kbd>다음 주제 <kbd>←</kbd>이전<br><kbd>Esc</kbd>목록 <kbd>F</kbd>전체 화면<br><kbd>1</kbd>~<kbd>${Math.min(9, deck.topics.length)}</kbd>주제로 바로 가기</div>
      </aside><section>${body}</section></main>`;
    lastPos = -1;
    const nxEl = app.querySelector(".is-next");
    if (nxEl && seen >= 0) { nxEl.focus({ preventScroll: true }); nxEl.scrollIntoView({ block: "center" }); } else window.scrollTo(0, 0);
  }

  function renderRead(p) {
    const t = deck.topics[p.ti], s = t._slides[p.si];
    seen = p.ti;
    const lastSlide = p.si === t._slides.length - 1;
    const cur = pos(p), dir = cur < lastPos ? " back" : "";
    lastPos = cur;
    const pct = Math.round(((p.si + 1) / t._slides.length) * 100);
    const nt = deck.topics[p.ti + 1];
    const toc = `<aside class="bd-toc">
      <div class="t">${t.title}</div>
      <div class="lbl">Tree</div>
      <ol>${t._slides.map((x, i) => `<li><button data-go="${p.ti}/${i}" aria-current="${i === p.si}">${esc(x.h)}</button></li>`).join("")}</ol>
      <div class="bd-prog"><span class="bar"><i style="width:${pct}%"></i></span><span>${String(pct).padStart(2, "0")}%</span></div>
      ${nt ? `<div class="next">다음 주제<button data-go="${p.ti + 1}/0">${nt.title}</button></div>` : ""}
    </aside>`;
    let slide;
    if (s.cover) {
      slide = `<article class="bd-slide bd-cover${dir}">
        <div class="tile">${icon(t.icon)}</div>
        <h1>${t.title}</h1><p class="lede">${t.lede}</p>
        <dl class="bd-meta">${(t.meta || []).map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join("")}</dl>
      </article>`;
    } else {
      slide = `<article class="bd-slide${dir}"><h2>${esc(s.h)}</h2>${s.html}</article>`;
    }
    app.innerHTML = top(t.group) + `<main class="bd-read">${toc}<section class="bd-stage" aria-live="polite">${slide}</section></main>
      <footer class="bd-foot"><span>${String(p.ti + 1).padStart(2, "0")} / ${String(deck.topics.length).padStart(2, "0")} · ${esc(t.group)}</span>
        <span class="ctr"><button data-act="prev">← 이전</button><button data-act="home">Esc 목록</button><button data-act="next">${lastSlide ? "목록으로 →" : "다음 →"}</button></span>
        <span>${cur + 1} / ${flat.length}</span></footer>`;
    window.scrollTo(0, 0);
  }

  function render() { const p = parse(); p ? renderRead(p) : renderIndex(); }

  function step(d) {
    /* 주제 안에서만 넘기고, 주제 끝·처음에서는 목록으로 나간다. 목록에서 → 는 다음 주제, ← 는 방금 본 주제의 끝 */
    const p = parse();
    if (!p) {
      if (d > 0 && seen + 1 < deck.topics.length) go(seen + 1, 0);
      else if (d < 0 && seen >= 0) go(seen, deck.topics[seen]._slides.length - 1);
      return;
    }
    const si = p.si + d, n = deck.topics[p.ti]._slides.length;
    if (si < 0) { seen = p.ti - 1; location.hash = "#/"; } /* 표지에서 ← 하면 목록에서 이 주제가 다시 "다음" */
    else if (si >= n) location.hash = "#/"; else go(p.ti, si);
  }

  function onKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key;
    if (["ArrowRight", " ", "PageDown"].includes(k) && (parse() || k === "ArrowRight")) { e.preventDefault(); step(1); }
    else if (["ArrowLeft", "PageUp"].includes(k)) { e.preventDefault(); step(-1); }
    else if (k === "Escape" || k === "h" || k === "H") location.hash = "#/";
    else if (/^[1-9]$/.test(k) && +k <= deck.topics.length) go(+k - 1, 0);
    else if (k === "f" || k === "F") { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.(); }
    else if (k === "d" || k === "D") {
      const r = document.documentElement, dark = r.dataset.theme === "dark" || (!r.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
      r.dataset.theme = dark ? "light" : "dark";
    }
  }

  function onClick(e) {
    const b = e.target.closest("[data-go],[data-act]");
    if (!b) return;
    if (b.dataset.go) { const [ti, si] = b.dataset.go.split("/").map(Number); go(ti, si); }
    else if (b.dataset.act === "next") step(1);
    else if (b.dataset.act === "prev") step(-1);
    else location.hash = "#/";
  }
})();
