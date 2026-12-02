/* 선점 현황 화면(2026-11-09). axMap 장부에서 누가 어디를 왜 잡았는지 읽는다. 값은 live/overview.json의 git 구역 하나에서 읽는다.
   읽기 전용이다. 장부에 쓰거나 파이프라인을 움직이는 호출은 넣지 않는다.
   장부를 못 읽은 것을 0건으로 보이지 않게 하려고, 값이 있을 때만 "없음" 문구를 쓴다. */
(function () {
  "use strict";
  const POLL_MS = 30000;
  const STALE_S = 900; // 수집기는 장부를 5분마다 읽는다. 세 번 놓치면 멈췄다고 본다
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const jira = (k) => `https://ssafy.atlassian.net/browse/${encodeURIComponent(k)}`;
  const span = (s) => { s = Math.max(0, s | 0); const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60); return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : m ? `${m}분` : `${s}초`; };
  const since = (iso) => (Date.now() - new Date(iso)) / 1000;
  const ago = (iso) => (iso ? `${span(since(iso))} 전` : "기록 없음");
  const fmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  const when = (iso) => (iso ? fmt.format(new Date(iso)) : "시각 없음");
  const dayFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "long", day: "numeric", weekday: "short" });
  const paths = (list) => `${esc((list || []).slice(0, 2).join(", "))}${(list || []).length > 2 ? ` 외 ${list.length - 2}곳` : ""}`;
  const note = (text) => `<div class="note ov-note"><span>${text}</span></div>`;

  let last = { data: null, err: null, at: 0 };

  // 수집과 화면 사이에 기한이 지난 선점이 "작업 중"에 남지 않도록 브라우저 시각으로 다시 나눈다
  function split(c) {
    const all = [...(c.active || []), ...(c.stale || [])], now = Date.now();
    return {
      active: all.filter((x) => new Date(x.ends_at) > now).sort((a, b) => new Date(b.ends_at) - new Date(a.ends_at)),
      stale: all.filter((x) => new Date(x.ends_at) <= now).sort((a, b) => new Date(a.ends_at) - new Date(b.ends_at)),
    };
  }
  const ledger = () => { const g = last.data && last.data.git; return g && g.data ? g.data : null; };

  function headline() {
    const g = ledger();
    if (!g || !g.claims) return { title: "선점 현황.", soft: last.err || (last.data && last.data.git && last.data.git.state === "error") ? "장부를 읽지 못했습니다." : "불러오는 중입니다." };
    const { active } = split(g.claims), people = new Set(active.map((x) => x.agent)).size;
    return active.length ? { title: `${people}명이 ${active.length}건 작업 중.`, soft: "axMap 선점 기준입니다." } : { title: "지금 잡힌 선점 없음.", soft: "axMap 선점 기준입니다." };
  }

  const areaName = (g, id) => { const a = ((g.history && g.history.areas) || []).find((x) => x.id === id) || (g.cards || []).find((x) => x.id === id); return a ? a.name : "분류 안 됨"; };
  const who = (x, g) => `${esc(x.agent || "이름 없음")} · ${esc(areaName(g, x.area))}${x.task ? ` · <a href="${jira(x.task)}" target="_blank" rel="noopener">${esc(x.task)}</a>` : ""}`;

  function activeSection(g) {
    const { active } = split(g.claims);
    return `<section class="section"><div class="section-head"><div><h2>지금 작업 중</h2><p>기한이 남아 있어 다른 사람이 같은 경로를 잡지 못하는 선점입니다.</p></div></div>
      ${active.length ? `<div class="rows">${active.map((x) => `<div class="row static ov-claim cl-row"><span><span class="t">${esc(x.intent || "목적 기록 없음")}</span><span class="s">${who(x, g)}</span><span class="s mono cl-path">${paths(x.paths)}</span></span><span class="meta"><span>${esc(span(-since(x.ends_at)))} 남음</span></span></div>`).join("")}</div>` : `<p class="ov-empty">장부를 읽었고, 기한이 남은 선점은 0건입니다.</p>`}</section>`;
  }

  function staleSection(g) {
    if (!g.claims.stale) return `<section class="section"><div class="section-head"><div><h2>반납 안 됨</h2></div></div>${note("수집기가 이전 판이라 이 항목을 보내지 않습니다. 0건이라는 뜻은 아닙니다.")}</section>`;
    const { stale } = split(g.claims);
    return `<section class="section"><div class="section-head"><div><h2>반납 안 됨 ${stale.length}건</h2><p>기한이 지나 이제 아무것도 막지 않지만 장부에 기록이 남은 선점입니다. 작업이 끝났는지는 이 기록만으로 알 수 없습니다.</p></div></div>
      ${stale.length ? `<div class="rows">${stale.map((x) => `<div class="row static ov-claim cl-row"><span><span class="t">${esc(x.intent || "목적 기록 없음")}</span><span class="s">${who(x, g)}</span><span class="s mono cl-path">${paths(x.paths)}</span></span><span class="meta"><span>${esc(span(since(x.ends_at)))} 지남</span><span>${esc(when(x.since))} 선점</span></span></div>`).join("")}</div>` : `<p class="ov-empty">장부를 읽었고, 반납 안 된 기록은 0건입니다.</p>`}</section>`;
  }

  function areaSection(g) {
    const h = g.history;
    if (!h) return `<section class="section"><div class="section-head"><div><h2>활발한 영역</h2></div></div>${note("수집기가 이전 판이라 이 항목을 보내지 않습니다. 0건이라는 뜻은 아닙니다.")}</section>`;
    const max = Math.max(1, ...h.areas.map((x) => x.claims_7d));
    return `<section class="section"><div class="section-head"><div><h2>활발한 영역</h2><p>최근 ${h.window_days}일 동안 선점한 횟수를 고른 경로로 묶었습니다. 같은 일을 다시 잡으면 또 셉니다. 많을수록 자주 잡았다는 뜻이고 작업량이나 성과는 아닙니다.</p></div></div>
      ${h.areas.length ? `<div class="cl-bars">${h.areas.map((x) => `<div class="cl-bar"><span class="cl-bar-name">${esc(x.name)}<small>${esc(x.people.slice(0, 3).join(", "))}${x.people.length > 3 ? ` 외 ${x.people.length - 3}명` : ""}</small></span><span class="cl-bar-track"><span class="cl-bar-fill" style="width:${(x.claims_7d / max) * 100}%"></span></span><span class="cl-bar-val">${x.claims_7d.toLocaleString("ko-KR")}<small>건</small></span></div>`).join("")}</div>` : `<p class="ov-empty">장부를 읽었고, 최근 ${h.window_days}일의 선점 기록은 0건입니다.</p>`}</section>`;
  }

  function historySection(g) {
    const h = g.history;
    if (!h) return "";
    let day = "", body = "";
    h.events.forEach((e) => {
      const d = dayFmt.format(new Date(e.at));
      if (d !== day) { day = d; body += `<li class="cl-day">${esc(d)}</li>`; }
      body += `<li class="cl-ev"><span class="cl-time">${esc(when(e.at).split(". ").pop())}</span><span class="cl-kind">${e.kind === "claim" ? "선점" : "반납"}</span><span class="cl-who">${esc(e.who)}</span><span class="cl-what mono">${e.all ? "잡고 있던 경로 전부" : paths(e.paths)}</span></li>`;
    });
    return `<section class="section"><div class="section-head"><div><h2>최근 흐름</h2><p>장부에 남은 선점과 반납을 최신순으로 ${h.events.length}건 보여 줍니다. 기한 연장 기록은 뺐습니다.</p></div></div>
      ${h.unparsed ? note(`형식을 읽지 못한 기록 ${h.unparsed}건은 여기에 넣지 않았습니다.`) : ""}
      ${h.events.length ? `<ul class="cl-events">${body}</ul>` : `<p class="ov-empty">장부를 읽었고, 표시할 기록이 없습니다.</p>`}</section>`;
  }

  function html() {
    const d = last.data;
    const caveat = `<p class="lead cl-caveat">선점은 이 경로를 고치겠다는 표시입니다. 실제로 고쳤는지, 성능이 나아졌는지는 알 수 없고, 선점 없이 고친 작업은 여기 나오지 않습니다.</p>`;
    if (!d) return `${caveat}<section class="section">${note(last.err ? `현황 파일을 읽지 못했습니다(${esc(last.err)}). 선점이 0건이라는 뜻은 아닙니다.` : "불러오는 중입니다.")}</section>`;
    const s = d.git || {}, g = s.data;
    const age = since(d.generated_at);
    const top = [];
    if (last.err) top.push(note(`새 값을 읽지 못했습니다(${esc(last.err)}). 아래는 직전 값입니다.`));
    if (age > STALE_S) top.push(note(`수집기가 ${esc(span(age))} 동안 값을 쓰지 않았습니다. 아래는 지금 값이 아닐 수 있습니다.`));
    if (s.state === "error") top.push(note(`장부를 읽지 못했습니다(${esc(s.error)}). ${g ? `아래는 ${esc(ago(s.data_at))}에 읽은 값입니다.` : "이전 값도 없어 선점 수를 말할 수 없습니다."}`));
    if (g && g.fetch_error) top.push(note(`원격 장부를 새로 받지 못해(${esc(g.fetch_error)}) 이 PC에 마지막으로 받은 장부를 보여 줍니다.`));
    if (g && g.claims && g.claims.unreadable_count) top.push(note(`해석하지 못한 선점 기록 ${g.claims.unreadable_count}건은 어느 목록에도 넣지 않았습니다.`));
    const head = g && g.history && g.history.head_at;
    return `${caveat}<p class="ov-fresh">장부 마지막 읽기 시도 ${esc(ago(s.at))} · 마지막 성공 ${esc(ago(s.data_at))}${head ? ` · 장부 최신 기록 ${esc(ago(head))}` : ""}</p>${top.join("")}
      ${g && g.claims ? activeSection(g) + staleSection(g) + areaSection(g) + historySection(g) : ""}`;
  }

  async function load() {
    try {
      const r = await fetch(`live/overview.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(`응답 ${r.status}`);
      last = { data: await r.json(), err: null, at: Date.now() };
    } catch (e) {
      last = { data: last.data, err: e.message || "연결 실패", at: Date.now() };
    }
  }

  function bind(rerender) {
    let alive = true, timer = null;
    const tick = async () => { await load(); if (!alive) return; rerender(); timer = setTimeout(tick, POLL_MS); };
    if (!last.at || Date.now() - last.at >= POLL_MS) tick(); else timer = setTimeout(tick, POLL_MS);
    return () => { alive = false; clearTimeout(timer); };
  }

  window.ClaimsView = { html, bind, headline };
})();
