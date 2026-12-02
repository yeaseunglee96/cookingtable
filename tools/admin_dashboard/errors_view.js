/* 오류 리포트 화면(S15P31E109-537, 2026-11-10). 앱 서비스가 남긴 생성 실패(숏폼·카드뉴스·게시물·단계 읽기·게시)를
   같은 오류끼리 묶어 보여 주고, 묶음마다 처리 상태(새 오류 / 확인함 / 고침)와 메모를 적는다.
   값은 같은 도메인의 관리자 API 에서 읽는다: GET /api/app/v1/admin/error-reports, PATCH /api/app/v1/admin/error-groups/{묶음}.
   API 는 관리자 키(X-Admin-Key)를 요구한다. 키는 이 탭이 열려 있는 동안만 sessionStorage 에 둔다.
   못 읽은 것을 0건으로 보이지 않게 하려고, 값을 실제로 받았을 때만 "없음" 문구를 쓴다. */
(function () {
  "use strict";
  const API = "/api/app/v1/admin";
  const POLL_MS = 60000;
  const KEY_AT = "er-admin-key";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const span = (s) => { s = Math.max(0, s | 0); const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60); return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : m ? `${m}분` : `${s}초`; };
  const ago = (iso) => (iso ? `${span((Date.now() - new Date(iso)) / 1000)} 전` : "기록 없음");
  const fmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const when = (iso) => (iso ? fmt.format(new Date(iso)) : "시각 없음");
  const note = (text) => `<div class="note ov-note"><span>${text}</span></div>`;

  const FEATURES = { short: "쇼츠", card: "카드뉴스", post: "게시물 글", read: "단계 읽기", publish: "외부 게시", other: "그 밖" };
  const STATES = { new: ["새 오류", "bad"], reopened: ["다시 발생", "warn"], seen: ["확인함", "info"], fixed: ["고침", "good"] };
  const SOURCES = { server: "서버가 기록", app: "앱이 보고" };

  // key: 관리자 키, data: 마지막으로 받은 값, err: 마지막 실패, open: 펼친 묶음, drafts: 쓰던 메모, saving: 저장 중인 묶음
  const st = { key: "", data: null, err: null, at: 0, fState: "todo", fFeature: "all", open: new Set(), drafts: {}, saving: "", saveErr: "", keyErr: "" };
  try { st.key = sessionStorage.getItem(KEY_AT) || ""; } catch (e) { /* 저장소를 못 쓰면 매번 입력 */ }

  const groups = () => (st.data && st.data.groups) || [];
  const todo = (g) => g.state === "new" || g.state === "reopened";

  function headline() {
    if (!st.key) return { title: "오류 리포트.", soft: "관리자 키를 넣으면 열립니다." };
    if (!st.data) return { title: "오류 리포트.", soft: st.err ? "값을 읽지 못했습니다." : "불러오는 중입니다." };
    const n = groups().filter(todo).length;
    const days = `최근 ${st.data.days}일, 같은 오류끼리 묶은 수입니다.`;
    return n ? { title: `볼 오류 ${n}묶음.`, soft: days } : { title: "새로 볼 오류 없음.", soft: days };
  }

  function keyForm() {
    return `<section class="section"><div class="section-head"><div><h2>관리자 키</h2>
      <p>오류 기록에는 사용자가 겪은 실패 내용이 들어 있어, 앱 서버가 관리자 키를 가진 요청에만 답합니다. 키는 서버의 환경 변수 APP_ADMIN_KEY 값이고, 이 탭을 닫으면 지워집니다.</p></div></div>
      ${st.keyErr ? note(esc(st.keyErr)) : ""}
      <form class="er-key" data-er-form="key"><label class="er-label" for="er-key-in">관리자 키</label>
      <div class="er-key-row"><input id="er-key-in" class="er-input" type="password" autocomplete="off" required>
      <button class="btn" type="submit">열기</button></div></form></section>`;
  }

  function chips(name, current, items) {
    return `<div class="chips" role="group">${items.map(([v, label, n]) =>
      `<button class="chip" type="button" data-er-filter="${name}" data-v="${v}" aria-pressed="${current === v}">${esc(label)}${n == null ? "" : `<span class="c">${n}</span>`}</button>`).join("")}</div>`;
  }

  function filters() {
    const all = groups(), count = (f) => all.filter(f).length;
    const byFeature = Object.keys(FEATURES).filter((k) => all.some((g) => g.feature === k)).map((k) => [k, FEATURES[k], count((g) => g.feature === k)]);
    return `<div class="filters">
      <div><div class="filter-label">처리 상태</div>${chips("fState", st.fState, [["todo", "볼 것", count(todo)], ["seen", "확인함", count((g) => g.state === "seen")], ["fixed", "고침", count((g) => g.state === "fixed")], ["all", "전체", all.length]])}</div>
      <div><div class="filter-label">기능</div>${chips("fFeature", st.fFeature, [["all", "전체", null], ...byFeature])}</div></div>`;
  }

  function badge(state) { const [label, tone] = STATES[state] || [state, ""]; return `<span class="badge ${tone}">${esc(label)}</span>`; }

  function group(g) {
    const open = st.open.has(g.fingerprint), draft = st.drafts[g.fingerprint];
    const what = [FEATURES[g.feature] || g.feature, SOURCES[g.source] || g.source, g.http_status ? `응답 코드 ${g.http_status}` : "", g.error_class || ""].filter(Boolean).join(" · ");
    const recent = (g.recent || []).map((r) => `<li><span class="er-time">${esc(when(r.at))}</span><span class="er-msg">${esc(r.message)}</span>
      <span class="er-ctx">${[r.record_id ? `기록 ${esc(r.record_id)}` : "기록 모름", r.platform ? esc(r.platform) : "", r.app_version ? `앱 ${esc(r.app_version)}` : ""].filter(Boolean).join(" · ")}</span></li>`).join("");
    const busy = st.saving === g.fingerprint;
    const act = (status, label, kind) => `<button class="btn ${kind}" type="button" data-er-mark="${status}" data-fp="${esc(g.fingerprint)}"${busy ? " disabled" : ""}>${label}</button>`;
    return `<details class="er-group" data-fp="${esc(g.fingerprint)}"${open ? " open" : ""}>
      <summary><span class="er-main"><span class="er-title">${esc(g.message)}</span>
        <span class="er-sub">${esc(what)}</span>
        <span class="er-sub mono er-where">${esc(g.stage)}${g.location ? ` · ${esc(g.location)}` : ""}</span></span>
        <span class="er-side">${badge(g.state)}<span class="er-count"><b>${Number(g.count).toLocaleString("ko-KR")}</b><small>번</small></span><span class="er-last">${esc(ago(g.last_at))}</span></span></summary>
      <div class="er-body">
        <dl class="er-facts"><div><dt>처음 난 때</dt><dd>${esc(when(g.first_at))}</dd></div><div><dt>마지막으로 난 때</dt><dd>${esc(when(g.last_at))}</dd></div>
          <div><dt>기록(영상) 수</dt><dd>${g.source === "app" ? `${Number(g.records)}개` : "서버 기록에는 기록 id가 없습니다"}</dd></div></dl>
        <h3>최근 ${(g.recent || []).length}번</h3><ul class="er-recent">${recent}</ul>
        <label class="er-label" for="er-note-${esc(g.fingerprint)}">메모</label>
        <textarea id="er-note-${esc(g.fingerprint)}" class="er-input er-note" rows="2" maxlength="500" data-fp="${esc(g.fingerprint)}" placeholder="원인, 고친 커밋, 담당자처럼 다음 사람이 알아야 할 것">${esc(draft == null ? g.note : draft)}</textarea>
        ${st.saveErr && st.saveErrFp === g.fingerprint ? note(esc(st.saveErr)) : ""}
        <div class="actions er-actions">${g.state === "seen" ? "" : act("seen", "확인함으로 표시", "tonal")}${g.state === "fixed" ? "" : act("fixed", "고침으로 표시", "")}${g.state === "new" ? "" : act("new", "새 오류로 되돌리기", "text")}</div>
      </div></details>`;
  }

  function html() {
    const lead = `<p class="lead er-lead">쇼츠, 카드뉴스, 게시물 글, 단계 읽기, 외부 게시가 실패하면 앱 서버가 한 줄씩 남깁니다. 같은 자리에서 같은 이유로 난 실패는 한 묶음으로 셉니다. 로그인 오류(401·403)와 없는 주소(404)는 남기지 않습니다.</p>`;
    if (!st.key) return lead + keyForm();
    if (!st.data) return `${lead}<section class="section">${note(st.err ? `오류 기록을 읽지 못했습니다(${esc(st.err)}). 오류가 0건이라는 뜻은 아닙니다.` : "불러오는 중입니다.")}</section>`;
    const list = groups().filter((g) => (st.fState === "all" || (st.fState === "todo" ? todo(g) : g.state === st.fState)) && (st.fFeature === "all" || g.feature === st.fFeature));
    const top = st.err ? note(`새 값을 읽지 못했습니다(${esc(st.err)}). 아래는 ${esc(ago(st.data.generated_at))}에 읽은 값입니다.`) : "";
    const empty = groups().length ? "이 조건에 맞는 묶음은 0개입니다." : `기록을 읽었고, 최근 ${st.data.days}일 동안 남은 오류는 0건입니다.`;
    return `${lead}<p class="ov-fresh">마지막으로 읽은 때 ${esc(ago(st.data.generated_at))} · 1분마다 다시 읽음 · <button class="er-link" type="button" data-er-act="forget">관리자 키 지우기</button></p>${top}
      <section class="section"><div class="section-head"><div><h2>오류 묶음</h2><p>최근에 난 순서입니다. 횟수는 최근 ${st.data.days}일 동안 그 묶음이 난 번수이고, 적을수록 좋습니다. 줄을 누르면 최근 기록과 처리 단추가 열립니다.</p></div></div>
      ${filters()}${list.length ? `<div class="er-list">${list.map(group).join("")}</div>` : `<p class="ov-empty">${empty}</p>`}</section>`;
  }

  async function call(method, path, body) {
    const r = await fetch(API + path, { method, cache: "no-store", headers: { "X-Admin-Key": st.key, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
    if (r.status === 401) { forget("키가 맞지 않습니다. 다시 넣어 주세요."); throw new Error("키 거절"); }
    if (r.status === 404 && method === "GET") throw new Error("서버에 오류 리포트 API가 없거나 관리자 키가 설정되지 않았습니다(응답 404)");
    if (!r.ok) throw new Error(`응답 ${r.status}`);
    return r.json();
  }

  function forget(why) {
    st.key = ""; st.data = null; st.err = null; st.keyErr = why || "";
    try { sessionStorage.removeItem(KEY_AT); } catch (e) { /* 없음 */ }
  }

  async function load() {
    if (!st.key) return;
    try { st.data = await call("GET", "/error-reports?days=14"); st.err = null; }
    catch (e) { st.err = e.message || "연결 실패"; }
    st.at = Date.now();
  }

  // 다시 그리면 app.js 가 이 화면을 풀었다가 다시 묶는다. 저장처럼 그 사이에 걸친 일은 "지금 묶인" 그리기 함수를 불러야 화면이 바뀐다.
  let draw = null;

  function bind(rerender) {
    let alive = true, timer = null;
    draw = rerender;
    const typing = () => { const a = document.activeElement; return !!a && a.classList && a.classList.contains("er-note"); };
    const tick = async () => { await load(); if (!alive) return; if (!typing()) rerender(); timer = setTimeout(tick, POLL_MS); };

    const onSubmit = (ev) => {
      const f = ev.target.closest && ev.target.closest("[data-er-form=key]");
      if (!f) return;
      ev.preventDefault();
      const v = f.querySelector("input").value.trim();
      if (!v) return;
      st.key = v; st.keyErr = "";
      try { sessionStorage.setItem(KEY_AT, v); } catch (e) { /* 이 탭에서만 유지 */ }
      rerender();   // 다시 묶이면서 바로 읽는다(st.at 이 0)
    };
    const onClick = async (ev) => {
      const t = ev.target.closest ? ev.target.closest("[data-er-filter],[data-er-mark],[data-er-act]") : null;
      if (!t) return;
      if (t.dataset.erAct === "forget") { forget(""); rerender(); return; }
      if (t.dataset.erFilter) { st[t.dataset.erFilter] = t.dataset.v; rerender(); return; }
      const fp = t.dataset.fp, status = t.dataset.erMark;
      const box = document.getElementById(`er-note-${fp}`);
      st.saving = fp; st.saveErr = ""; st.open.add(fp); rerender();
      try {
        await call("PATCH", `/error-groups/${encodeURIComponent(fp)}`, { status, note: box ? box.value : (st.drafts[fp] ?? null) });
        delete st.drafts[fp];
        await load();
      } catch (e) { st.saveErr = `저장하지 못했습니다(${e.message || "연결 실패"}). 상태는 바뀌지 않았습니다.`; st.saveErrFp = fp; }
      st.saving = "";
      if (draw) draw();
    };
    const onInput = (ev) => { const t = ev.target; if (t.classList && t.classList.contains("er-note")) st.drafts[t.dataset.fp] = t.value; };
    // toggle 은 위로 올라오지 않아 잡는 단계에서 듣는다: 다시 그려도 펼친 줄이 그대로 있게
    const onToggle = (ev) => { const d = ev.target; if (d.classList && d.classList.contains("er-group")) { if (d.open) st.open.add(d.dataset.fp); else st.open.delete(d.dataset.fp); } };
    document.addEventListener("submit", onSubmit);
    document.addEventListener("click", onClick);
    document.addEventListener("input", onInput);
    document.addEventListener("toggle", onToggle, true);

    if (st.key && (!st.at || Date.now() - st.at >= POLL_MS)) tick(); else timer = setTimeout(tick, POLL_MS);
    return () => {
      alive = false; clearTimeout(timer); if (draw === rerender) draw = null;
      document.removeEventListener("submit", onSubmit); document.removeEventListener("click", onClick);
      document.removeEventListener("input", onInput); document.removeEventListener("toggle", onToggle, true);
    };
  }

  window.ErrorsView = { html, bind, headline };
})();
