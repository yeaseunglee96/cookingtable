/* '작업' 화면(2026-11-02): 지금 무엇을 왜 하는지(상황판)와, 어디서 무엇이 CPU·GPU를 쓰는지(작업 관리자).
   값은 live/state.json 하나에서 읽는다. 서버의 tools/job_monitor/monitor.py serve가 5초마다 쓰고,
   PC는 monitor.py push로 자기 상태(pc.json)와 상황판(status.json)을 ssh로 보낸다. 이 화면은 10초마다 다시 읽는다.
   app.js가 window.JobsView.html(state)로 그리고, bind(main, rerender)로 주기 갱신을 붙인다. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const f0 = (x) => (x == null ? "–" : Math.round(x).toLocaleString("ko-KR"));
  const f1 = (x) => (x == null ? "–" : (Math.round(x * 10) / 10).toLocaleString("ko-KR"));
  const kst = (iso) => { if (!iso) return "–"; const d = new Date(iso); return isNaN(d) ? iso : d.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: "Asia/Seoul" }); };
  const dur = (s) => { s = Math.max(0, s | 0); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60); return h ? `${h}시간 ${m}분` : m ? `${m}분 ${s % 60}초` : `${s}초`; };
  const PASS = { "통과": "good", "미달": "bad", "대기": "", "Luna 경로 통과": "good" };
  const STATE = { running: ["실행 중", "info"], done: ["끝남", "good"], failed: ["실패", "bad"], lost: ["프로세스 없음", "warn"] };

  let last = { state: null, err: null, at: 0 };

  function meter(label, pct, text) {
    const p = Math.max(0, Math.min(100, pct || 0));
    return `<div class="jb-meter"><div class="jb-meter-top"><span>${esc(label)}</span><span class="mono">${esc(text)}</span></div>
      <div class="jb-bar" role="img" aria-label="${esc(label)} ${f0(p)}%"><i style="width:${p.toFixed(1)}%"${p >= 90 ? ' class="hot"' : ""}></i></div></div>`;
  }

  function machine(m, title) {
    if (!m) return `<section class="card jb-host"><h3>${esc(title)}</h3><p class="jb-empty">아직 받은 값이 없습니다.</p></section>`;
    const stale = m.age_s != null && m.age_s > 30;
    const jobs = m.jobs || [], others = m.others || [];
    const g = m.gpu;
    return `<section class="card jb-host">
      <div class="jb-host-head"><h3>${esc(m.label || title)}</h3>
        <span class="badge ${stale ? "warn" : "good"}">${stale ? `${dur(m.age_s)} 전 값` : "실시간"}</span></div>
      <p class="jb-sub">${esc(m.hostname)} · ${esc(m.os)} · CPU ${m.ncpu}개 · ${kst(m.at)} 측정</p>
      <div class="jb-meters">
        ${meter("CPU 전체", m.cpu, `${f0(m.cpu)}%`)}
        ${meter("메모리", (m.mem_used_gb / m.mem_total_gb) * 100, `${f1(m.mem_used_gb)} / ${f0(m.mem_total_gb)}GB`)}
        ${g ? meter(`GPU ${g.name.replace("NVIDIA GeForce ", "")}`, g.util, `${f0(g.util)}% · ${f1(g.mem_used_mb / 1024)} / ${f1(g.mem_total_mb / 1024)}GB`) : `<div class="jb-meter"><div class="jb-meter-top"><span>GPU</span><span>없음</span></div></div>`}
      </div>
      <h4>등록된 작업 <span class="jb-count">${jobs.length}</span></h4>
      ${jobs.length ? `<div class="jb-jobs">${jobs.map((j) => {
        const [word0, cls] = STATE[j.state] || [j.state, ""];
        const word = j.state === "done" && j.exit_unknown ? "끝남(종료 코드 모름)" : word0;  // attach한 작업은 종료 코드를 모른다
        return `<article class="jb-job">
          <div class="jb-job-head"><span class="jb-job-name">${esc(j.name)}</span><span class="badge ${cls}">${word}</span></div>
          <p class="jb-why"><b>왜</b> ${esc(j.purpose)}${j.goal ? ` · <span class="jb-goal">${esc(j.goal)}</span>` : ""}</p>
          <dl class="jb-kv"><dt>맡은 이</dt><dd>${esc(j.owner)}</dd>
            <dt>CPU</dt><dd class="mono">${j.state === "running" ? `${f1(j.cpu)}%` : "–"}</dd>
            <dt>메모리</dt><dd class="mono">${j.state === "running" ? `${f1(j.rss_mb / 1024)}GB` : "–"}</dd>
            ${j.gpu_mb ? `<dt>GPU 메모리</dt><dd class="mono">${f1(j.gpu_mb / 1024)}GB</dd>` : ""}
            <dt>${j.state === "running" ? "경과" : "걸린 시간"}</dt><dd class="mono">${dur(j.elapsed_s)}</dd>
            <dt>프로세스</dt><dd class="mono">${j.pid}${j.procs > 1 ? ` 외 ${j.procs - 1}개` : ""}${j.exit != null ? ` · 종료 코드 ${j.exit}` : ""}</dd></dl>
          <details><summary>명령</summary><code class="jb-cmd">${esc(j.cmd)}</code></details></article>`;
      }).join("")}</div>` : `<p class="jb-empty">등록된 작업이 없습니다. <code>monitor.py run</code>으로 실행하면 여기에 이름과 목적이 붙습니다.</p>`}
      <h4>등록 안 된 프로세스 <span class="jb-count">${others.length}</span></h4>
      ${others.length ? `<p class="jb-sub">전체 CPU의 3% 이상 쓰는데 명세가 없는 프로세스입니다. 누가 왜 돌리는지 모르면 여기서 찾습니다.</p>
        <div class="jb-table" role="table">${others.map((o) => `<div class="jb-tr" role="row"><span class="jb-pname">${esc(o.name)}</span><span class="mono">${f1(o.cpu)}%</span><span class="mono">${f1(o.rss_mb / 1024)}GB</span><span class="jb-pcmd" title="${esc(o.cmd)}">${esc(o.cmd || `프로세스 ${o.pid}`)}</span></div>`).join("")}</div>`
        : `<p class="jb-empty">없습니다.</p>`}
    </section>`;
  }

  function board(st) {
    if (!st) return `<section class="card"><p class="jb-empty">상황판이 아직 올라오지 않았습니다.</p></section>`;
    return `<section class="card jb-board">
      <p class="jb-label">목표</p><p class="jb-goalline">${esc(st.goal)}</p>
      ${st.question ? `<p class="jb-label">지금 답하려는 질문</p><p class="jb-q">${esc(st.question)}</p>` : ""}
      <div class="jb-cols">
        <div><p class="jb-label">합격선</p><ul class="jb-list">${(st.passline || []).map((p) => `<li><b>${esc(p.name)}</b> ${esc(p.rule)}${p.fixed ? "" : ' <span class="badge warn">임시</span>'}</li>`).join("")}</ul></div>
        <div><p class="jb-label">다음에 정할 것</p><ul class="jb-list">${(st.next_decision || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          ${st.eta ? `<p class="jb-label">언제</p><ul class="jb-list">${Object.values(st.eta).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div>
      </div>
      <p class="jb-sub">상황판 갱신 ${esc(kst(st.updated))}</p></section>
      <div class="rows jb-items">${(st.items || []).map((it) => `<div class="row static jb-item">
        <span class="jb-who"><b>${esc(it.who)}</b><span>${esc(it.where)}</span></span>
        <span><span class="t">${esc(it.what)}</span><span class="s"><b>왜</b> ${esc(it.why)}</span>
          <span class="s"><b>지금</b> ${esc(it.progress)}</span>${it.result ? `<span class="s"><b>결과</b> ${esc(it.result)}</span>` : ""}</span>
        <span class="meta"><span class="badge info">${esc(it.state)}</span>${it.pass ? `<span class="badge ${PASS[it.pass] ?? ""}">${esc(it.pass)}</span>` : ""}</span></div>`).join("")}</div>`;
  }

  function html() {
    const s = last.state;
    const lead = last.err ? `값을 읽지 못했습니다(${esc(last.err)}). 팀 서버의 /admin/에서 열어야 보입니다.`
      : s ? `${kst(s.at)} 기준 · 10초마다 다시 읽습니다.` : "불러오는 중입니다.";
    return `<section class="section" style="margin-top:40px"><div class="section-head"><div><h2>상황판</h2><p>무엇을 왜 하고 있는지. 기다리다 잊었을 때 여기서 봅니다.</p></div></div>
        ${board(s && s.status)}</section>
      <section class="section"><div class="section-head"><div><h2>작업 관리자</h2><p>${lead}</p></div></div>
        <div class="jb-hosts">${machine(s && s.pc, "PC")}${machine(s && s.server, "팀 서버")}</div></section>
      <section class="section"><div class="section-head"><div><h2>작업을 등록하려면</h2></div></div>
        <div class="card"><p class="jb-sub" style="margin-top:0">무거운 일은 명세를 붙여 실행하면 위 표에 이름·목적·맡은 이가 같이 보입니다. 이미 돌고 있으면 <code>attach --pid</code>로 붙입니다.</p>
        <code class="jb-cmd">python tools/job_monitor/monitor.py run --name "AI100 1fps 추출" --purpose "S1 한계 판정용 임베딩" --owner "c0 세션" -- python extract.py</code></div></section>`;
  }

  async function load() {
    try {
      const r = await fetch(`live/state.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(`응답 ${r.status}`);
      last = { state: await r.json(), err: null, at: Date.now() };
    } catch (e) {
      last = { state: last.state, err: e.message || "연결 실패", at: Date.now() };
    }
  }

  function bind(root, rerender) {
    let alive = true, timer = null;
    const tick = async () => { await load(); if (!alive) return; rerender(); timer = setTimeout(tick, 10000); };
    if (!last.at) tick(); else timer = setTimeout(tick, 10000);
    return () => { alive = false; clearTimeout(timer); };
  }

  window.JobsView = { html, bind };
})();
