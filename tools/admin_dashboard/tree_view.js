/* 실험 나무 화면(S15P31E109-682 처음, S15P31E109-771 가로 나무, S15P31E109-829 위에서 아래로 뻗는 나무로 고침, 2026-11-16).
   3일 자율 실험의 장부(TREE.md)를 위쪽 뿌리 → 아래 가지·마디로 뻗는 나무로 그린다.
   정점에는 마디 ID만 쓰고, 마우스를 올리거나 키보드로 고르면 이름·상태·한 줄 결과·Jira가 뜬다.
   누르면 오른쪽(좁은 화면은 아래) 판에 가설·통과 기준·결과·판정·링크가 열린다.
   값은 tree_data.js(window.TREE_DATA) 하나에서만 읽는다. 그 파일은 build_tree.py가 장부에서 만든다. 읽기 전용. */
(function () {
  "use strict";
  const T = window.TREE_DATA || { nodes: [] };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safeUrl = (u) => (/^https:\/\/(lab\.ssafy\.com|ssafy\.atlassian\.net)\//.test(u || "") ? u : "");
  const ext = (url, text, cls) => (safeUrl(url) ? `<a class="${cls || ""}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${text}</a>` : text);

  // 상태 여섯 가지: 색만이 아니라 기호와 테두리 모양을 함께 바꿔 색을 못 봐도 구분된다
  const KIND = {
    running: { label: "실행 중", mark: "▶", what: "지금 돌고 있음" },
    judging: { label: "판정 대기", mark: "?", what: "결과는 나왔고 판정 전" },
    pass: { label: "통과", mark: "✓", what: "미리 정한 기준을 채움(재기만 하는 마디는 값을 다 잼)" },
    partial: { label: "부분 통과", mark: "◐", what: "기준 일부만 채움" },
    fail: { label: "기각·취소", mark: "✕", what: "기준을 못 넘었거나 채택했다가 취소함" },
    wait: { label: "대기·보류", mark: "‖", what: "아직 열지 않았거나 멈춰 둠(점선 테두리)" },
  };
  const ORDER = ["running", "judging", "pass", "partial", "fail", "wait"];
  const kindOf = (n) => (KIND[n.kind] ? n.kind : "wait");

  // ---------- 나무 만들기 ----------
  const byId = new Map(T.nodes.map((n) => [n.id, n]));
  const kids = new Map();
  T.nodes.forEach((n) => { if (n.parent && byId.has(n.parent)) { if (!kids.has(n.parent)) kids.set(n.parent, []); kids.get(n.parent).push(n); } });
  // 같은 부모 아래는 번호 순서(4-2 < 4-10). 숫자가 아닌 조각(가·나·심)은 장부 순서
  const parts = (id) => id.split("-").map((p) => (/^\d+$/.test(p) ? Number(p) : p));
  const cmp = (a, b) => {
    const A = parts(a.id), B = parts(b.id);
    for (let i = 0; i < Math.max(A.length, B.length); i++) {
      const x = A[i], y = B[i];
      if (x === undefined) return -1;
      if (y === undefined) return 1;
      if (x === y) continue;
      if (typeof x === "number" && typeof y === "number") return x - y;
      if (typeof x === "number") return -1;
      if (typeof y === "number") return 1;
      return a.order - b.order;
    }
    return a.order - b.order;
  };
  kids.forEach((arr) => arr.sort(cmp));
  const roots = T.nodes.filter((n) => !n.parent || !byId.has(n.parent)).sort((a, b) => (a.id === "뿌리" ? -1 : b.id === "뿌리" ? 1 : cmp(a, b)));
  const count = (k) => T.nodes.filter((n) => kindOf(n) === k).length;

  // ---------- 자리 잡기(위에서 아래로 뻗는 나무, S15P31E109-829) ----------
  // 깊이는 아래로, 형제는 옆으로. 부모는 자식들 가운데 위에 두고, 부모 아래 가로줄(버스)에서 자식마다 선을 내린다.
  // 자식이 없는 끝 마디가 많으면 옆으로 끝없이 넓어지므로 ROWS개씩 세로 줄로 묶어 왼쪽 세로선에 매단다(조직도 방식).
  // 가지가 있는 자식은 끝 마디 묶음 오른쪽에 나란히 두고 그 아래로 다시 뻗는다.
  const ROWS = 8, ROW = 34, NODE_H = 26, LEVEL = 46, GAP_X = 18, STUB = 16;
  const textW = (s) => [...s].reduce((w, ch) => w + (/[ㄱ-힣]/.test(ch) ? 13.5 : 8.6), 0);
  const nodeW = (n) => Math.ceil(textW(n.id) + 36); // 기호 + ID + 안쪽 여백
  const pos = new Map(); // id → {x(왼쪽), y(가운데), w}
  const edges = []; // SVG path d
  function measure(n) { // 이 마디의 아래 가지 전체를 담는 상자 크기 {w, h}
    const ch = kids.get(n.id) || [];
    const me = nodeW(n);
    if (!ch.length) return (n._m = { w: me, h: NODE_H });
    ch.forEach(measure);
    const leaves = ch.filter((c) => !(kids.get(c.id) || []).length), inner = ch.filter((c) => (kids.get(c.id) || []).length);
    const units = [];
    for (let i = 0; i < leaves.length; i += ROWS) {
      const list = leaves.slice(i, i + ROWS);
      units.push({ leaf: true, list, w: STUB + Math.max(...list.map(nodeW)), h: (list.length - 1) * ROW + NODE_H });
    }
    inner.forEach((c) => units.push({ leaf: false, node: c, w: c._m.w, h: c._m.h }));
    const unitsW = units.reduce((s, u) => s + u.w, 0) + GAP_X * (units.length - 1);
    n._units = units; n._unitsW = unitsW;
    return (n._m = { w: Math.max(me, unitsW), h: NODE_H + LEVEL + Math.max(...units.map((u) => u.h)) });
  }
  function place(n, x, y) { // (x, y) = 이 마디 상자의 왼쪽 위
    const nw = nodeW(n), nx = x + (n._m.w - nw) / 2;
    pos.set(n.id, { x: nx, y: y + NODE_H / 2, w: nw });
    if (!n._units || !n._units.length) return;
    const px = nx + nw / 2, busY = y + NODE_H + LEVEL / 2, top = y + NODE_H + LEVEL;
    let ux = x + (n._m.w - n._unitsW) / 2;
    const anchors = [];
    n._units.forEach((u) => {
      if (u.leaf) { // 끝 마디 묶음: 왼쪽 세로선에서 짧은 가로선으로 매단다
        const sx = ux + 6;
        let lastY = busY;
        u.list.forEach((c, i) => {
          place(c, ux + STUB, top + i * ROW);
          lastY = pos.get(c.id).y;
          edges.push(`M${sx} ${lastY}H${ux + STUB}`);
        });
        edges.push(`M${sx} ${busY}V${lastY}`);
        anchors.push(sx);
      } else { // 가지가 있는 자식: 가운데 위로 선을 내린다
        place(u.node, ux, top);
        const p = pos.get(u.node.id), cx = p.x + p.w / 2;
        edges.push(`M${cx} ${busY}V${top}`);
        anchors.push(cx);
      }
      ux += u.w + GAP_X;
    });
    edges.push(`M${px} ${y + NODE_H}V${busY}`);
    edges.push(`M${Math.min(px, ...anchors)} ${busY}H${Math.max(px, ...anchors)}`);
  }
  let W = 0, H = 0;
  (function layout() {
    let x = 0;
    roots.forEach((r) => { measure(r); place(r, x, 0); x += r._m.w + GAP_X * 2; H = Math.max(H, r._m.h); });
    W = Math.max(NODE_H, x - GAP_X * 2);
  })();

  // ---------- 장부 글(마크다운 일부) → HTML ----------
  function inline(s) {
    let h = esc(s);
    h = h.replace(/\[([^\]]+)\]\((https:\/\/[^)\s]+)\)/g, (m, t, u) => ext(u.replace(/&amp;/g, "&"), t));
    h = h.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/`([^`]+)`/g, "<code>$1</code>");
    return h;
  }
  function md(text) {
    if (!text || text === "없음") return `<p class="tv-none">없음</p>`;
    const out = [], lines = text.split("\n");
    for (let i = 0; i < lines.length;) {
      const ln = lines[i];
      if (/^\s*\|/.test(ln)) {
        const rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
        const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        const body = rows.filter((r) => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
        const [head, ...rest] = body;
        out.push(`<div class="tv-table"><table><thead><tr>${cells(head).map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rest.map((r) => `<tr>${cells(r).map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
        continue;
      }
      if (/^\s*- /.test(ln)) {
        const items = [];
        while (i < lines.length && /^\s*- /.test(lines[i])) items.push(lines[i++].replace(/^\s*- /, ""));
        out.push(`<ul>${items.map((x) => `<li>${inline(x)}</li>`).join("")}</ul>`);
        continue;
      }
      if (ln.trim()) out.push(`<p>${inline(ln.trim())}</p>`);
      i++;
    }
    return out.join("");
  }

  // ---------- 설명(마우스 올림)과 자세히(누름) ----------
  const stateText = (n) => {
    const k = KIND[kindOf(n)];
    const v = n.verdict_short && n.verdict_short !== k.label ? ` · 판정: ${n.verdict_short}` : "";
    return `${k.label}${v}`;
  };
  const chip = (n) => { const k = kindOf(n); return `<span class="tv-chip k-${k}"><span aria-hidden="true">${KIND[k].mark}</span>${esc(KIND[k].label)}</span>`; };
  function tipHtml(n) {
    const jira = n.links && n.links.jira ? n.links.jira.key : "Jira 없음";
    return `<p class="tv-tip-id mono">${esc(n.id)}</p>
      <p class="tv-tip-name">${esc(n.name)}</p>
      <p class="tv-tip-state">${chip(n)}${n.verdict_short && n.verdict_short !== KIND[kindOf(n)].label ? `<span>판정: ${esc(n.verdict_short)}</span>` : ""}</p>
      ${n.summary ? `<p class="tv-tip-sum">${esc(n.summary)}</p>` : ""}
      <p class="tv-tip-jira mono">${esc(jira)}</p>`;
  }
  function linkRow(n) {
    const L = n.links || {}, none = `<span class="tv-none">없음</span>`;
    const jira = L.jira ? ext(L.jira.url, `<span class="mono">${esc(L.jira.key)}</span>`, "tv-link") : none;
    const br = L.branch && L.branch.url ? ext(L.branch.url, `<span class="mono">${esc(L.branch.name)}</span>`, "tv-link")
      : L.branch ? `<span class="tv-none"><span class="mono">${esc(L.branch.name)}</span> (원격에서 지워짐, 커밋 링크로 보세요)</span>` : L.branch_note ? `<span class="tv-none">${esc(L.branch_note)}</span>` : none;
    const mrs = (L.mrs || []).length ? L.mrs.map((m) => ext(m.url, `<span class="mono">!${esc(m.n)}</span>`, "tv-link")).join("") : none;
    const commits = (L.commits || []).length ? L.commits.map((c) => `<span class="tv-commit">${ext(c.url, `<span class="mono">${esc(c.sha)}</span>`, "tv-link")}${c.role ? `<span class="tv-role">${esc(c.role)}</span>` : ""}</span>`).join("") : none;
    return `<dl class="tv-links">
      <div><dt>Jira 작업</dt><dd>${jira}</dd></div>
      <div><dt>실험 브랜치</dt><dd>${br}</dd></div>
      <div><dt>MR</dt><dd>${mrs}</dd></div>
      <div><dt>결과 커밋</dt><dd>${commits}</dd></div>
    </dl>`;
  }
  function detailHtml(n) {
    const sec = (t, v) => `<section class="tv-sec"><h4>${t}</h4>${md(v)}</section>`;
    const parent = n.parent && byId.has(n.parent) ? `<button class="tv-goto mono" type="button" data-goto="${esc(n.parent)}">${esc(n.parent)}</button>` : "없음";
    const ch = (kids.get(n.id) || []).map((c) => `<button class="tv-goto mono" type="button" data-goto="${esc(c.id)}">${esc(c.id)}</button>`).join("") || "없음";
    return `<div class="tv-panel-head">
        <p class="tv-panel-id mono">${esc(n.id)}</p>
        <button class="tv-close" type="button" data-close aria-label="자세히 닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg></button>
      </div>
      <h3 class="tv-panel-name" tabindex="-1">${esc(n.name)}</h3>
      <p class="tv-panel-state">${chip(n)}<span>${esc(stateText(n).replace(/^[^·]*·?\s*/, ""))}</span></p>
      ${n.pending_note ? `<p class="tv-note">${esc(n.pending_note)}</p>` : ""}
      <p class="tv-rel"><span>부모</span>${parent}</p>
      <p class="tv-rel"><span>아래 마디</span>${ch}</p>
      ${linkRow(n)}
      <p class="tv-state">장부의 상태 칸: ${inline(n.state_full || "미확인")}</p>
      ${sec("가설", n.hypothesis)}
      ${sec("통과 기준 (실행 전에 정함)", n.criteria)}
      ${sec("결과", n.result)}
      ${sec("판정과 이유", n.verdict)}
      <p class="tv-cost"><span>상한 ${inline(n.limit || "미확인")}</span><span>쓴 돈·시간 ${inline(n.cost || "미확인")}</span></p>`;
  }

  // ---------- 그림 ----------
  function svgHtml() {
    const nodes = T.nodes.filter((n) => pos.has(n.id)).map((n) => {
      const p = pos.get(n.id), k = kindOf(n);
      return `<g class="tv-node k-${k}" data-id="${esc(n.id)}" transform="translate(${p.x} ${p.y - NODE_H / 2})" tabindex="-1" role="button" aria-label="${esc(`${n.id} ${n.name}, ${stateText(n)}`)}">
        <rect class="tv-box" width="${p.w}" height="${NODE_H}" rx="${NODE_H / 2}"/>
        <text class="tv-mk" x="13" y="${NODE_H / 2}" aria-hidden="true">${KIND[k].mark}</text>
        <text class="tv-id" x="26" y="${NODE_H / 2}" aria-hidden="true">${esc(n.id)}</text>
      </g>`;
    }).join("");
    return `<svg class="tv-svg" role="group" aria-label="실험 나무 그림. 정점을 고르고 화살표 키로 옮겨 다닙니다" xmlns="http://www.w3.org/2000/svg">
      <g class="tv-world"><path class="tv-edges" d="${edges.join("")}"/>${nodes}</g></svg>`;
  }

  // ---------- 화면 ----------
  function headline() {
    const run = count("running");
    return { title: "실험 나무", soft: `마디 ${T.nodes.length}개${run ? `, 실행 중 ${run}` : ""}` };
  }
  const fmtTime = (iso) => { try { return new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }); } catch (e) { return iso; } };
  let filter = "all", selected = null;
  function html() {
    if (!T.nodes.length) return `<div class="note"><span>실험 나무 자료(tree_data.js)를 읽지 못했습니다. <code>python tools/admin_dashboard/build_tree.py --fetch</code>로 다시 만들어 주세요.</span></div>`;
    const legend = ORDER.map((k) => `<button class="tv-filter" type="button" data-filter="${k}" aria-pressed="${filter === k}" title="${esc(KIND[k].what)}">${chip({ kind: k })}<span class="tv-lg-n">${count(k)}</span></button>`).join("");
    return `
      <section class="tv-intro" aria-label="나무 읽는 법">
        <p>질문 하나(<strong>뿌리</strong>)를 작은 질문(<strong>가지</strong>)으로 나누고, 가지마다 실험(<strong>마디</strong>)을 해서 결과를 장부에 적은 기록입니다. 맨 위가 뿌리이고 아래로 내려갈수록 더 작은 질문입니다. 정점에는 마디 번호만 적었습니다.</p>
        <p>정점에 마우스를 올리면 이름·상태·한 줄 결과·Jira가 뜨고, 누르면 오른쪽에 가설·통과 기준·결과·판정과 링크가 열립니다. 끌어서 옮기고, 휠이나 아래 단추로 키우고 줄입니다. 키보드는 Tab으로 나무에 들어가 화살표(↑부모, ↓아래 마디, ←→형제)로 옮기고 Enter로 엽니다.</p>
        <p class="tv-src">자료 기준: ${esc(T.source || "미확인")}. 화면 자료를 만든 시각 ${esc(fmtTime(T.generated_at))}(한국 시각). 원본 장부 ${ext(T.ledger_url, "TREE.md")}. 판정은 사람 검수가 아니라 조율 세션이 실행 전에 정한 기준으로 적은 것입니다.</p>
      </section>
      <div class="tv-bar">
        <div class="tv-legend" role="group" aria-label="상태 범례. 누르면 그 상태만 진하게 봅니다">${legend}
          <button class="tv-filter tv-all" type="button" data-filter="all" aria-pressed="${filter === "all"}">모두</button></div>
        <div class="tv-zoom" role="group" aria-label="나무 크기">
          <button class="btn outlined" type="button" data-zoom="out" aria-label="줄이기">−</button>
          <button class="btn outlined" type="button" data-zoom="fit">전체 보기</button>
          <button class="btn outlined" type="button" data-zoom="in" aria-label="키우기">+</button>
        </div>
      </div>
      <section class="tv-stage" data-filter="${esc(filter)}">
        <h2 class="tv-sr">나무</h2>
        <div class="tv-box-wrap" tabindex="-1">${svgHtml()}<div class="tv-tip" role="tooltip" id="tv-tip" hidden></div></div>
        <aside class="tv-panel" aria-label="고른 마디 자세히" hidden></aside>
      </section>`;
  }

  function bind(main) {
    const stage = main.querySelector(".tv-stage");
    if (!stage) return () => {};
    const wrap = stage.querySelector(".tv-box-wrap"), svg = stage.querySelector(".tv-svg"), world = stage.querySelector(".tv-world");
    const tip = stage.querySelector(".tv-tip"), panel = stage.querySelector(".tv-panel");
    const nodeEl = (id) => svg.querySelector(`.tv-node[data-id="${CSS.escape(id)}"]`);
    let view = { s: 1, x: 0, y: 0 };
    const apply = () => world.setAttribute("transform", `translate(${view.x} ${view.y}) scale(${view.s})`);
    const PAD = 20;
    function fit() {
      const r = wrap.getBoundingClientRect();
      const s = Math.min((r.width - PAD * 2) / W, (r.height - PAD * 2) / H, 1.4);
      // 위→아래 나무는 뿌리를 위 가운데에 둔다
      view = { s: Math.max(s, 0.2), x: Math.max(PAD, (r.width - W * Math.max(s, 0.2)) / 2), y: PAD };
      apply();
    }
    function zoomAt(f, cx, cy) {
      const s = Math.min(3, Math.max(0.2, view.s * f));
      view.x = cx - (cx - view.x) * (s / view.s); view.y = cy - (cy - view.y) * (s / view.s); view.s = s; apply();
    }
    // 고른 정점이 보이는 칸 밖이면 그 정점이 보이게 옮긴다(키보드로 옮겨 다닐 때)
    function reveal(id) {
      const p = pos.get(id), r = wrap.getBoundingClientRect();
      const sx = view.x + p.x * view.s, sy = view.y + p.y * view.s, ex = sx + p.w * view.s;
      if (sx < 8 || ex > r.width - 8) view.x += r.width / 2 - (sx + ex) / 2;
      if (sy < 20 || sy > r.height - 20) view.y += r.height / 2 - sy;
      apply();
    }
    // ---- 설명 띄우기 ----
    function showTip(id) {
      const n = byId.get(id), el = nodeEl(id);
      if (!n || !el) return;
      tip.innerHTML = tipHtml(n); tip.hidden = false;
      const r = wrap.getBoundingClientRect(), b = el.getBoundingClientRect();
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      let left = b.left - r.left, top = b.bottom - r.top + 8;
      if (left + tw > r.width - 8) left = r.width - tw - 8;
      if (top + th > r.height - 8) top = b.top - r.top - th - 8;
      tip.style.left = `${Math.max(8, left)}px`; tip.style.top = `${Math.max(8, top)}px`;
      el.setAttribute("aria-describedby", "tv-tip");
    }
    const hideTip = () => { tip.hidden = true; };
    // ---- 자세히 판 ----
    function select(id, focusPanel) {
      const n = byId.get(id);
      if (!n) return;
      selected = id;
      svg.querySelectorAll(".tv-node.is-sel").forEach((e) => e.classList.remove("is-sel"));
      const el = nodeEl(id); if (el) el.classList.add("is-sel");
      panel.innerHTML = detailHtml(n); panel.hidden = false; stage.classList.add("has-panel");
      hideTip();
      if (focusPanel) panel.querySelector(".tv-panel-name").focus({ preventScroll: true });
      if (window.matchMedia("(max-width: 900px)").matches) panel.scrollIntoView({ block: "nearest", behavior: "smooth" });
      try { history.replaceState(null, "", `#/tree?open=${encodeURIComponent(id)}`); } catch (e) { /* 주소 못 바꿔도 동작 */ }
    }
    function closePanel() {
      const id = selected; selected = null;
      panel.hidden = true; panel.innerHTML = ""; stage.classList.remove("has-panel");
      svg.querySelectorAll(".tv-node.is-sel").forEach((e) => e.classList.remove("is-sel"));
      try { history.replaceState(null, "", "#/tree"); } catch (e) { /* 무시 */ }
      if (id) focusNode(id);
    }
    // ---- 키보드: 한 정점만 Tab으로 들어오고(로빙 tabindex) 화살표로 옮긴다 ----
    let current = selected || (roots[0] && roots[0].id);
    function focusNode(id) {
      const el = nodeEl(id); if (!el) return;
      svg.querySelectorAll('.tv-node[tabindex="0"]').forEach((e) => e.setAttribute("tabindex", "-1"));
      el.setAttribute("tabindex", "0"); current = id;
      reveal(id); el.focus({ preventScroll: true });
    }
    if (current && nodeEl(current)) nodeEl(current).setAttribute("tabindex", "0");
    function neighbor(id, key) {
      const n = byId.get(id); if (!n) return null;
      const sib = n.parent && kids.get(n.parent) ? kids.get(n.parent) : roots;
      const i = sib.indexOf(n);
      // 위→아래 나무(S15P31E109-829): ↑부모, ↓첫 자식, ←→형제
      if (key === "ArrowUp") return n.parent && byId.has(n.parent) ? n.parent : null;
      if (key === "ArrowDown") return (kids.get(id) || [])[0] ? kids.get(id)[0].id : null;
      if (key === "ArrowLeft") return i > 0 ? sib[i - 1].id : null;
      if (key === "ArrowRight") return i < sib.length - 1 ? sib[i + 1].id : null;
      if (key === "Home") return roots[0].id;
      return null;
    }
    const onKey = (e) => {
      const g = e.target.closest && e.target.closest(".tv-node");
      if (g) {
        const id = g.dataset.id;
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(id, true); return; }
        const nx = neighbor(id, e.key);
        if (nx) { e.preventDefault(); focusNode(nx); }
        return;
      }
      if (e.key === "Escape" && selected && panel.contains(e.target)) closePanel();
    };
    // ---- 끌어서 옮기기·휠 확대 ----
    let drag = null;
    const onDown = (e) => {
      if (e.button !== 0) return;
      drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false, id: e.pointerId, node: e.target.closest(".tv-node") };
    };
    const onMove = (e) => {
      if (drag && drag.id === e.pointerId) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        if (!drag.moved && Math.hypot(dx, dy) > 4) { drag.moved = true; wrap.setPointerCapture(e.pointerId); wrap.classList.add("is-drag"); hideTip(); }
        if (drag.moved) { view.x = drag.vx + dx; view.y = drag.vy + dy; apply(); }
        return;
      }
      if (e.pointerType !== "mouse") return;
      const g = e.target.closest && e.target.closest(".tv-node");
      if (g) showTip(g.dataset.id); else hideTip();
    };
    const onUp = (e) => {
      if (!drag || drag.id !== e.pointerId) return;
      const d = drag; drag = null; wrap.classList.remove("is-drag");
      if (!d.moved && d.node) { select(d.node.dataset.id, false); current = d.node.dataset.id; }
    };
    const onWheel = (e) => {
      e.preventDefault();
      const r = wrap.getBoundingClientRect();
      zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top);
    };
    const onFocusIn = (e) => { const g = e.target.closest && e.target.closest(".tv-node"); if (g) showTip(g.dataset.id); };
    const onFocusOut = (e) => { if (e.target.closest && e.target.closest(".tv-node")) hideTip(); };
    // ---- 단추 ----
    const onClick = (e) => {
      const z = e.target.closest("[data-zoom]"), f = e.target.closest("[data-filter]"), go = e.target.closest("[data-goto]");
      if (z) { const r = wrap.getBoundingClientRect(); z.dataset.zoom === "fit" ? fit() : zoomAt(z.dataset.zoom === "in" ? 1.25 : 0.8, r.width / 2, r.height / 2); return; }
      if (f) {
        filter = f.dataset.filter === filter ? "all" : f.dataset.filter;
        stage.dataset.filter = filter;
        main.querySelectorAll("[data-filter]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.filter === filter)));
        return;
      }
      if (go) { select(go.dataset.goto, true); reveal(go.dataset.goto); return; }
      if (e.target.closest("[data-close]")) closePanel();
    };
    wrap.addEventListener("pointerdown", onDown);
    wrap.addEventListener("pointermove", onMove);
    wrap.addEventListener("pointerup", onUp);
    wrap.addEventListener("pointercancel", onUp);
    wrap.addEventListener("pointerleave", (e) => { if (!drag) hideTip(); });
    wrap.addEventListener("wheel", onWheel, { passive: false });
    svg.addEventListener("focusin", onFocusIn);
    svg.addEventListener("focusout", onFocusOut);
    main.addEventListener("keydown", onKey);
    main.addEventListener("click", onClick);
    const onResize = () => fit();
    window.addEventListener("resize", onResize);
    fit();
    // 주소 #/tree?open=<마디 ID> 로 그 마디를 연 채 시작한다(마디를 링크로 건넬 때)
    const m = /[?&]open=([^&]+)/.exec(location.hash);
    const want = (m && decodeURIComponent(m[1])) || selected;
    if (want && byId.has(want)) { select(want, false); requestAnimationFrame(() => { fit(); reveal(want); }); }
    else requestAnimationFrame(fit);
    return () => { main.removeEventListener("keydown", onKey); main.removeEventListener("click", onClick); window.removeEventListener("resize", onResize); };
  }
  // 세부 메뉴: 뿌리 바로 아래 가지로 건너뛰기(누르면 그 마디를 연다)
  function subs() {
    const top = roots.flatMap((r) => kids.get(r.id) || []);
    return [{ t: "처음" }].concat(top.map((n) => ({ t: `${n.id} ${n.name}`, sel: `.tv-node[data-id="${CSS.escape(n.id)}"]` })));
  }
  window.TreeView = { headline, html, bind, subs };
})();
