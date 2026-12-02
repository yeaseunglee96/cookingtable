/* 영상 화면의 「오늘 라벨링」 구역(2026-11-10, S15P31E109-535).
   팀원 6명이 요리 영상의 단계를 라벨링하는 날, 영상마다 누가 맡았고 제출했는지, 몇 명분이 모였는지를 보여 준다.
   값은 live/labeling.json 하나에서 읽는다(collect_labeling.py가 배정표와 원격 브랜치의 파일 이름으로 만든다).
   라벨 내용(단계 이름·경계 시각)과 AI 결과는 받지도 그리지도 않는다. 아직 라벨링하지 않은 사람이 보면 독립 라벨이 아니게 된다.
   못 읽은 것을 「0건」이나 「대기」로 보이지 않게, 읽지 못했을 때는 그렇게 적는다. */
(function () {
  "use strict";
  const POLL_MS = 60000;
  const STALE_S = 600; // 수집기는 2분마다 쓴다. 10분이면 멈췄다고 본다
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const span = (s) => { s = Math.max(0, s | 0); const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60); return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : m ? `${m}분` : `${s}초`; };
  const since = (iso) => (Date.now() - new Date(iso)) / 1000;
  const ago = (iso) => (iso ? `${span(since(iso))} 전` : "기록 없음");
  const clock = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  const when = (iso) => (iso ? clock.format(new Date(iso)) : "");
  const note = (text) => `<div class="note"><span>${text}</span></div>`;

  let last = { data: null, err: null, at: 0 };

  const STATUS = {
    submitted: { ko: "제출", cls: "good" },
    saved: { ko: "라벨 저장됨(CSV 제출 전)", cls: "info" },
    waiting: { ko: "대기", cls: "" },
    noted: { ko: "배정표에만 제출", cls: "warn" },
    unknown: { ko: "확인 못 함", cls: "" },
  };
  const person = (p) => {
    const s = STATUS[p.status] || STATUS.unknown;
    return `<li><span class="lb-name">${esc(p.name)}</span><span class="badge ${s.cls}">${s.ko}</span>${p.submitted_at ? `<span class="lb-at">${esc(when(p.submitted_at))}</span>` : ""}</li>`;
  };

  function clipRow(c) {
    const full = c.collected != null && c.collected >= c.target;
    const extra = (c.extra || []).map((p) => `<li><span class="lb-name">${esc(p.name)}</span><span class="badge good">제출</span><span class="lb-at">배정표에 없는 제출${p.submitted_at ? ` · ${esc(when(p.submitted_at))}` : ""}</span></li>`).join("");
    return `<tr><th scope="row"><span class="mono">${esc(c.clip)}</span><small>${esc(c.kind)}</small></th>
      <td><ul class="lb-people">${c.people.map(person).join("")}${extra}</ul></td>
      <td class="lb-count">${c.collected == null ? "확인 못 함" : `<b>${c.collected}</b> / ${c.target}명분${full ? "<small>다 모임</small>" : ""}`}</td></tr>`;
  }

  function personRow(p) {
    const left = p.remaining.length;
    return `<tr><th scope="row">${esc(p.name)}</th><td class="lb-count"><b>${p.submitted + (p.saved || 0)}</b> / ${p.assigned}편${p.saved ? `<small>그중 저장 파일만 ${p.saved}편</small>` : ""}</td>
      <td>${left ? `<span class="mono lb-left">${p.remaining.map(esc).join(", ")}</span>` : p.noted || p.saved ? "남은 영상 없음" : "모두 제출"}${p.noted ? `<small class="lb-sub">배정표에만 제출로 적힌 ${p.noted}편은 원격에서 파일을 찾지 못했습니다.</small>` : ""}</td></tr>`;
  }

  // 라벨 파일로 보이는데 어느 배정에도 맞추지 못한 파일. 버리지 않고 사람이 확인하게 보여 준다(파일 이름·브랜치만, 내용은 없음)
  function reviewBlock(d) {
    const rows = d.review || [];
    if (!rows.length) return "";
    return `<h3 class="lb-h3">확인 필요 <span class="badge warn">${rows.length}개</span></h3>
      <p class="lb-foot">라벨 파일로 보이지만 누구의 어떤 영상인지 자동으로 맞추지 못해 위 숫자에 넣지 않은 파일입니다. 올린 사람이 파일 이름에 영상 ID와 자기 이름을 넣어 다시 올리거나, 관리자가 아래 브랜치를 보고 누구 것인지 확인해 주세요.</p>
      <div class="table-wrap"><table class="lb-table"><thead><tr><th>파일</th><th>못 맞춘 까닭</th><th>올라온 곳</th></tr></thead><tbody>${rows.map((r) => `<tr><th scope="row"><span class="mono">${esc(r.file)}</span></th>
        <td>${esc(r.reason)}${r.clip ? `<small class="lb-sub">영상 ${esc(r.clip)}</small>` : ""}</td>
        <td><span class="mono lb-left">${esc(r.branch)}</span>${r.submitted_at ? `<small class="lb-sub">${esc(when(r.submitted_at))}</small>` : ""}</td></tr>`).join("")}</tbody></table></div>`;
  }

  function html() {
    const d = last.data;
    const head = (sub) => `<div class="section-head"><div><h2>오늘 라벨링</h2><p>${sub}</p></div></div>`;
    const about = `<p class="lb-about">2026년 11월 10일에 팀원이 요리 영상의 단계를 나눠 이름을 붙이는 작업의 진행 상황입니다. 누가 어떤 영상을 맡았는지는 배정표에서 읽고, 제출했는지는 팀 저장소 원격 브랜치의 <span class="mono">video/ek100_review/</span>에 그 영상의 라벨 CSV(이름에 영상 ID와 <span class="mono">labels</span>가 든 파일)가 올라왔는지로 판단합니다. 누구 것인지는 파일 이름, 브랜치 이름, 올린 사람 순서로 맞추고, 못 맞춘 파일은 「확인 필요」에 따로 보입니다. 라벨링 프로그램의 저장 파일(<span class="mono">.project.json</span>)만 올리고 CSV로 내보내지 않은 경우는 「라벨 저장됨(CSV 제출 전)」으로 따로 표시하고 끝낸 것으로 셉니다. 서로 영향을 받지 않은 라벨을 모으려고 라벨 내용(단계 이름, 나눈 시각)과 AI 결과는 이 화면에 싣지 않습니다. 제출 여부와 개수만 보입니다.</p>`;
    if (!d) return `<section class="section">${head("2026년 11월 10일")}${about}${note(last.err ? `현황 파일을 읽지 못했습니다(${esc(last.err)}). 제출이 0건이라는 뜻은 아닙니다. PC에서 수집기(collect_labeling.py)가 돌고 있는지 확인해 주세요.` : "불러오는 중입니다.")}</section>`;
    const t = d.totals, r = d.remote || {}, a = d.assignment || {};
    const top = [];
    if (last.err) top.push(note(`새 값을 읽지 못했습니다(${esc(last.err)}). 아래는 직전 값입니다.`));
    if (since(d.generated_at) > STALE_S) top.push(note(`수집기가 ${esc(span(since(d.generated_at)))} 동안 값을 쓰지 않았습니다. 그 뒤에 올라온 제출은 아래에 없습니다.`));
    if (a.state === "error") top.push(note(`배정표를 읽지 못했습니다(${esc(a.error)}). ${d.clips ? "아래는 직전에 읽은 배정입니다." : "이전 값도 없어 배정을 보여 줄 수 없습니다."}`));
    if (r.state === "error") top.push(note(`원격 브랜치를 읽지 못했습니다(${esc(r.error)}). 제출 여부는 ${r.data_at ? `${esc(ago(r.data_at))}에 읽은 값` : "확인하지 못한 상태"}입니다.`));
    else if (r.fetch_error) top.push(note(`원격 저장소에서 새로 받지 못해(${esc(r.fetch_error)}) 이 PC에 마지막으로 받아 둔 브랜치로 판단했습니다. 방금 올린 제출은 빠졌을 수 있습니다.`));
    if (!d.clips || !t) return `<section class="section">${head("2026년 11월 10일")}${about}${top.join("")}</section>`;
    const done = t.submitted + (t.saved || 0);
    const waiting = t.assigned - done - (t.noted || 0);
    return `<section class="section lb">
      ${head(`2026년 11월 10일 · 원격 저장소 확인 ${esc(ago(r.data_at))}${a.edited_at ? ` · 배정표 고친 때 ${esc(when(a.edited_at))}` : ""}`)}
      <p class="lb-big"><b>${done}</b> / ${t.assigned}건 끝남<span class="lb-big-sub">CSV 제출 ${t.submitted}건${t.saved ? ` · 저장 파일만 올린 것 ${t.saved}건` : ""}<br>맡은 사람 수만큼 라벨이 다 모인 영상은 ${t.clips_full} / ${t.clips}편${waiting > 0 ? ` · 아직 안 올라온 것 ${waiting}건` : ""}</span></p>
      ${about}${top.join("")}
      <h3 class="lb-h3">영상별</h3>
      <div class="table-wrap"><table class="lb-table"><thead><tr><th>영상</th><th>맡은 사람과 제출 여부</th><th>모인 라벨</th></tr></thead><tbody>${d.clips.map(clipRow).join("")}</tbody></table></div>
      <p class="lb-foot">「건」은 영상 하나를 한 사람이 라벨링하는 일 하나입니다. 「모인 라벨」은 그 영상의 라벨 파일(CSV 또는 저장 파일)을 원격에 올린 사람 수입니다.${t.noted ? ` 「배정표에만 제출」 ${t.noted}건은 배정표가 이미 제출됐다고 적었지만 원격 브랜치에서 그 사람의 라벨 파일을 찾지 못한 칸이라, 끝난 수에 넣지 않았습니다.` : ""}${d.other_clip_files ? ` 오늘 배정표에 없는 영상의 라벨 파일 ${d.other_clip_files}개(지난 라벨링 날에 올라온 것 등)는 세지 않았습니다.` : ""}</p>
      ${reviewBlock(d)}
      <h3 class="lb-h3">사람별</h3>
      <div class="table-wrap"><table class="lb-table"><thead><tr><th>이름</th><th>제출</th><th>남은 영상</th></tr></thead><tbody>${(d.people || []).map(personRow).join("")}</tbody></table></div>
    </section>`;
  }

  async function load() {
    try {
      const r = await fetch(`live/labeling.json?t=${Date.now()}`, { cache: "no-store" });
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

  window.LabelingView = { html, bind };
})();
