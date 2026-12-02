/* 리워드 화면(S15P31E109-931). 모집 참여자의 지급 대기 영상을 보고 지급·보류·거절하고, 네이버페이로 보낸 뒤 [보냄 기록]을 남긴다.
   서버 약속: GET/POST /admin/api/rewards... (Nginx Basic 인증 → app-service 내부 키). 연락처는 응답으로만 읽고 브라우저 저장소·URL에 쓰지 않는다.
   개발 확인용 목업: 이 PC(127.0.0.1·localhost)에서 주소에 ?mock=rewards 를 붙일 때만 계약 예시 자료로 화면을 그린다. 운영 주소에서는 실제 API만 부른다. */
(function () {
  "use strict";
  const ENDPOINT = "/admin/api/rewards";
  const STATES = [
    { state: "reading", label: "판독 중", noList: true },
    // S15P31E109-930 후속: 단계가 끝내 안 나온 영상. 서버는 not_cooking(AI가 요리 영상 아니라고 봄)과 read_failed(판독 실패·멈춤·시작 안 됨)로 나눠 센다
    { state: "unread", label: "요리 아님·실패", sum: ["not_cooking", "read_failed"], noList: true },
    { state: "queue", label: "지급 대기" },
    { state: "held", label: "보류" },
    { state: "paid", label: "보낼 것" },
    { state: "sent", label: "받음" },
    { state: "rejected", label: "거절" },
  ];
  const ERRORS = {
    cap_reached: "이 사람은 이미 3편을 받았어요.",
    not_eligible: "리워드 대상이 아닌 영상이에요.",
    bad_state: "이미 다른 상태로 바뀐 영상이에요. 새로 읽어 확인해 주세요.",
    note_required: "사유를 적어 주세요.",
  };

  // ---------- 순수 계산(테스트 대상) ----------
  const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const won = (value) => `${Number(value || 0).toLocaleString("ko-KR")}원`;
  const count = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString("ko-KR") : "–";
  function clock(seconds) {
    const s = Math.max(0, Math.round(Number(seconds) || 0));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    return h ? `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}` : `${m}:${String(r).padStart(2, "0")}`;
  }
  function when(iso) {
    if (!iso) return "";
    // S15P31E109-938: 서버는 UTC 시각을 시간대 표시 없이 보낸다("2026-11-17 03:12:16.1"). 그대로 읽으면 브라우저가 한국 시각으로 여겨
    // 9시간 이르게 보였다. 시간대가 없으면 UTC로 읽는다
    const raw = String(iso).trim().replace(" ", "T");
    const d = new Date(/(Z|[+-]\d{2}:?\d{2})$/i.test(raw) ? raw : raw + "Z");
    if (Number.isNaN(d.getTime())) return "";
    const p = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(d);
    const v = (t) => (p.find((x) => x.type === t) || {}).value || "";
    return `${v("month")}/${v("day")} ${v("hour")}:${v("minute")}`;
  }
  const who = (item) => item?.name || item?.nickname || "이름 없음";
  // 상태 칸: 서버 summary를 정해진 순서로. 없는 값은 0이 아니라 "–"로 보인다
  const stateCounts = (summary) => STATES.map((s) => {
    const keys = (s.sum || [s.state]).filter((k) => summary && summary[k] != null && Number.isFinite(Number(summary[k])));
    return { ...s, n: keys.length ? keys.reduce((a, k) => a + Number(summary[k]), 0) : null };
  });
  const noList = (state) => !!STATES.find((s) => s.state === state)?.noList;
  // 단계 막대: 영상 길이(없으면 마지막 단계 끝) 대비 각 단계의 시작 위치와 폭(%)
  function bars(steps, duration) {
    const list = (Array.isArray(steps) ? steps : []).filter((s) => Number.isFinite(Number(s.start_s)) && Number.isFinite(Number(s.end_s)) && Number(s.end_s) > Number(s.start_s));
    const total = Math.max(Number(duration) || 0, ...list.map((s) => Number(s.end_s)), 0);
    if (!total) return [];
    return list.map((s) => ({ label: s.label || "단계", start: Number(s.start_s), end: Number(s.end_s), left: (Number(s.start_s) / total) * 100, width: ((Number(s.end_s) - Number(s.start_s)) / total) * 100 }));
  }
  // 카드 아래 한 줄: 몇 편째인지, 이번이 마지막 지급인지
  function payNote(item, max) {
    const paid = Number(item.person_paid) || 0, cap = Number(max) || 3;
    if (paid >= cap) return { text: `이 사람은 이미 ${cap}편을 받았어요`, tone: "bad" };
    if (paid === cap - 1) return { text: `지급하면 이 사람의 마지막(${cap}편째) 지급이에요`, tone: "warn" };
    return { text: `이 사람의 ${item.nth || "?"}편째 영상 · 지금까지 ${paid}편 지급`, tone: "" };
  }
  // 보낼 것: 지급(paid)했지만 아직 안 보낸 영상을 사람별로 묶는다(신청 ID, 없으면 계정 ID 기준, 처음 나온 순서 유지)
  function groupForSend(items, amount) {
    const groups = new Map();
    for (const item of items || []) {
      if (item.state !== "paid") continue;
      const key = item.registration_id || item.user_id || item.record_id;
      if (!groups.has(key)) groups.set(key, { key, name: item.name ?? null, nickname: item.nickname ?? null, phone: item.phone ?? null, note: item.withdrawn_note ?? null, records: [], dishes: [], total: 0 });   // S15P31E109-938: 탈퇴한 참여자 표시
      const g = groups.get(key);
      g.records.push(item.record_id);
      g.dishes.push(item.dish || "이름 없는 영상");
      g.total += Number(item.amount_won ?? amount ?? 0);
    }
    return [...groups.values()];
  }
  // CSV: 이름·전화·영상·금액. 엑셀이 한글을 읽도록 BOM을 붙이고, =+-@로 시작하는 칸은 수식으로 읽히지 않게 앞에 '를 붙인다
  function toCsv(groups) {
    const cell = (value) => {
      let s = String(value ?? "");
      if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
      return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const rows = [["이름", "전화", "영상", "금액"]].concat((groups || []).map((g) => [g.name || g.nickname || "", g.phone || "연락처 삭제됨", g.dishes.join(" / "), g.total]));
    return "﻿" + rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
  }
  async function readError(response) {
    let body = null;
    try { body = await response.json(); } catch (_) { body = null; }
    const code = body && (body.error || body.code) || "";
    const message = body && (body.message || body.detail) || "";
    return { code: String(code), message: String(message) };
  }

  // ---------- 개발 확인용 목업 서버(이 PC에서 ?mock=rewards 일 때만) ----------
  function mockServer() {
    const base = { campaign_id: "ssafy-20261113-online", amount_won: 10000, note: null, decided_by: null, decided_at: null, sent_by: null, sent_at: null, video_url: null, cover_url: null, recorded_on: "2026-11-17" };
    // 단계 폭 비율(widths)을 영상 길이(duration)에 맞춰 늘린다
    const steps = (names, widths, duration) => { const unit = duration / widths.reduce((a, b) => a + b, 0); let t = 0; return names.map((label, i) => { const s = t; t += widths[i] * unit; return { label, start_s: Math.round(s), end_s: Math.round(t) }; }); };
    const people = {
      kim: { user_id: "u-kim", registration_id: "r-kim", nickname: "요리왕", name: "김OO", phone: "010-1234-5678" },
      lee: { user_id: "u-lee", registration_id: "r-lee", nickname: "어묵러버", name: "이OO", phone: "010-2222-3333" },
      park: { user_id: "u-park", registration_id: "r-park", nickname: "감자", name: "박OO", phone: null },
      choi: { user_id: "u-choi", registration_id: "r-choi", nickname: "말이장인", name: "최OO", phone: "010-4444-5555" },
      yoon: { user_id: "u-yoon", registration_id: "r-yoon", nickname: "된장", name: "윤OO", phone: "010-6666-7777" },
    };
    const items = [
      { ...base, ...people.kim, record_id: "m-1", dish: "제육볶음", duration_s: 552, created_at: "2026-11-17T01:41:00Z", nth: 1, steps: steps(["재료 손질", "고기 재우기", "팬 달구기", "고기 볶기", "채소 넣기", "양념", "담기"], [3, 2, 1, 4, 2, 2, 1], 552), state: "queue" },
      { ...base, ...people.lee, record_id: "m-2", dish: "어묵탕", duration_s: 725, created_at: "2026-11-17T01:22:00Z", nth: 2, steps: steps(["육수 끓이기", "어묵 손질", "무 넣기", "끓이기", "담기"], [5, 3, 2, 6, 1], 725), state: "queue" },
      { ...base, ...people.park, record_id: "m-3", dish: "감자조림", duration_s: 527, created_at: "2026-11-17T00:58:00Z", nth: 1, steps: steps(["감자 썰기", "물에 담그기", "볶기", "양념 붓기", "졸이기", "담기"], [4, 2, 4, 3, 6, 1], 527), state: "queue" },
      { ...base, ...people.kim, record_id: "m-4", dish: "김치찌개", duration_s: 390, created_at: "2026-11-16T09:10:00Z", nth: 2, steps: steps(["김치 썰기", "볶기", "물 붓기", "끓이기"], [3, 4, 3, 6], 390), state: "queue" },
      { ...base, ...people.choi, record_id: "m-5", dish: "계란말이", duration_s: 190, created_at: "2026-11-16T05:00:00Z", nth: 3, steps: steps(["계란 풀기", "부치기", "말기"], [2, 3, 3], 190), state: "queue" },
      { ...base, ...people.yoon, record_id: "m-6", dish: "된장찌개", duration_s: 422, created_at: "2026-11-15T03:00:00Z", nth: 1, steps: steps(["채소 썰기", "육수", "된장 풀기", "끓이기", "담기"], [4, 3, 2, 6, 1], 422), state: "queue" },
      { ...base, ...people.choi, record_id: "m-7", dish: "볶음밥", duration_s: 300, created_at: "2026-11-14T03:00:00Z", nth: 1, steps: steps(["재료 썰기", "볶기", "담기"], [5, 8, 2], 300), state: "paid", decided_by: "admin", decided_at: "2026-11-16T03:00:00Z" },
      { ...base, ...people.choi, record_id: "m-8", dish: "떡볶이", duration_s: 410, created_at: "2026-11-14T05:00:00Z", nth: 2, steps: steps(["떡 불리기", "소스", "끓이기"], [4, 5, 8], 410), state: "paid", decided_by: "admin", decided_at: "2026-11-16T03:10:00Z" },
    ];
    const reading = 2;
    const personPaid = (userId) => items.filter((i) => i.user_id === userId && (i.state === "paid" || i.state === "sent")).length;
    const summary = () => {
      const s = { reading, not_cooking: 1, read_failed: 2, queue: 0, held: 0, rejected: 0, paid: 0, sent: 0 };
      items.forEach((i) => { s[i.state] += 1; });
      s.people = new Set(items.map((i) => i.user_id)).size;
      return s;
    };
    const reply = (status, body) => Promise.resolve({ status, ok: status >= 200 && status < 300, json: async () => body });
    return function mockFetch(url, options = {}) {
      const u = new URL(url, "http://mock.local");
      const method = (options.method || "GET").toUpperCase();
      if (method === "GET" && u.pathname === ENDPOINT) {
        const state = u.searchParams.get("state") || "queue";
        const list = state === "reading" || state === "not_cooking" || state === "read_failed" ? [] : items.filter((i) => i.state === state).map((i) => ({ ...i, person_paid: personPaid(i.user_id) }));
        return reply(200, { campaign_id: base.campaign_id, amount_won: 10000, max_per_person: 3, summary: summary(), items: list });
      }
      const m = u.pathname.match(/^\/admin\/api\/rewards\/([^/]+)\/(pay|hold|reject|reopen|sent)$/);
      if (method !== "POST" || !m) return reply(404, { error: "not_found" });
      const item = items.find((i) => i.record_id === decodeURIComponent(m[1]));
      if (!item) return reply(404, { error: "not_eligible", message: "대상이 아닙니다" });
      let body = {};
      try { body = JSON.parse(options.body || "{}"); } catch (_) { body = {}; }
      const now = new Date().toISOString();
      const ok = (state) => { item.state = state; item.decided_by = "mock"; item.decided_at = now; return reply(200, { record_id: item.record_id, state }); };
      switch (m[2]) {
        case "pay":
          if (!["queue", "held", "rejected"].includes(item.state)) return reply(409, { error: "bad_state", message: `지금 상태(${item.state})에서는 지급할 수 없습니다` });
          if (personPaid(item.user_id) >= 3) return reply(409, { error: "cap_reached", message: "1인 최대 3편" });
          return ok("paid");
        case "hold":
          if (!["queue", "rejected"].includes(item.state)) return reply(409, { error: "bad_state" });
          item.note = body.note || null; return ok("held");
        case "reject":
          if (!body.note || String(body.note).length > 200) return reply(400, { error: "note_required", message: "사유 1~200자" });
          if (!["queue", "held"].includes(item.state)) return reply(409, { error: "bad_state" });
          item.note = body.note; return ok("rejected");
        case "reopen":
          if (!["held", "rejected", "paid"].includes(item.state)) return reply(409, { error: "bad_state", message: "보낸 영상은 되돌리지 않습니다" });
          item.note = null; return ok("queue");
        case "sent":
          if (item.state !== "paid") return reply(409, { error: "bad_state" });
          item.state = "sent"; item.sent_by = "mock"; item.sent_at = now; return reply(200, { record_id: item.record_id, state: "sent" });
        default: return reply(404, { error: "not_found" });
      }
    };
  }
  function useMock() {
    const loc = window.location;
    if (!loc || !/^(127\.0\.0\.1|localhost|\[::1\])$/.test(loc.hostname || "")) return false;
    try { return new URLSearchParams(loc.search || "").get("mock") === "rewards"; } catch (_) { return false; }
  }

  // ---------- 화면 상태 ----------
  let active = false, root = null, reviewBox = null, call = null, request = null, mocked = false;
  let filter = "queue";
  let data = null, sendData = null, error = "", busy = false;
  let review = -1, lastFocus = null;
  const items = () => (data && Array.isArray(data.items) ? data.items : []);
  const amount = () => Number(data?.amount_won ?? sendData?.amount_won ?? 10000);
  const maxPer = () => Number(data?.max_per_person ?? sendData?.max_per_person ?? 3);
  const summary = () => (sendData?.summary || data?.summary || null);

  function html() {
    return `<div class="rewards" id="rewards-root"><div id="rewards-content" aria-live="polite"><p class="rw-empty">리워드 목록을 읽고 있습니다.</p></div></div>`;
  }
  function headline() {
    const s = summary();
    const queue = s ? `지급 대기 ${count(s.queue)}편` : "지급 대기 확인 전";
    const people = s && Number.isFinite(Number(s.people)) ? `모집 참여자 ${count(s.people)}명 · ` : "";
    return `<h1 class="display rw-title">${queue}</h1><p class="lead rw-lead">${people}AI가 요리로 보고 단계 판독까지 끝낸 영상 · 1편 ${won(amount())} · 1인 최대 ${count(maxPer())}편</p>`;
  }
  function stateBar() {
    return `<div class="rw-states" role="group" aria-label="상태별 개수">${stateCounts(summary()).map((s) => `<button type="button" class="rw-state" data-rw-state="${s.state}" aria-pressed="${s.state === filter}"><span>${s.label}</span><strong>${s.n == null ? "–" : count(s.n)}</strong></button>`).join("")}</div>`;
  }
  function card(item, index) {
    const note = payNote(item, maxPer());
    const cover = item.cover_url ? `<img src="${escape(item.cover_url)}" alt="" loading="lazy">` : "";
    const actions = {
      queue: `<button type="button" class="btn outlined" data-rw-act="hold" data-rw-id="${escape(item.record_id)}">보류</button><button type="button" class="btn rw-pay" data-rw-act="pay" data-rw-id="${escape(item.record_id)}" ${Number(item.person_paid) >= maxPer() ? "disabled" : ""}>지급 ${won(item.amount_won ?? amount())}</button>`,
      held: `<button type="button" class="btn outlined" data-rw-act="reopen" data-rw-id="${escape(item.record_id)}">대기로 되돌리기</button><button type="button" class="btn rw-pay" data-rw-act="pay" data-rw-id="${escape(item.record_id)}" ${Number(item.person_paid) >= maxPer() ? "disabled" : ""}>지급 ${won(item.amount_won ?? amount())}</button>`,
      rejected: `<button type="button" class="btn outlined" data-rw-act="reopen" data-rw-id="${escape(item.record_id)}">대기로 되돌리기</button>`,
      paid: `<button type="button" class="btn outlined" data-rw-act="reopen" data-rw-id="${escape(item.record_id)}">지급 취소(대기로)</button>`,
      sent: "",
    }[item.state] || "";
    const extra = item.state === "held" || item.state === "rejected" ? (item.note ? `메모: ${escape(item.note)}` : "메모 없음") : item.state === "sent" ? `보냄 ${escape(when(item.sent_at))}` : item.state === "paid" ? `지급 ${escape(when(item.decided_at))} · 아래 「보낼 것」에서 보냄 기록` : escape(note.text);
    return `<article class="rw-card">
      <button type="button" class="rw-thumb" data-rw-open="${index}" aria-label="${escape(item.dish || "영상")} 전체 화면으로 검토">${cover}<span class="rw-nth">${escape(item.nth || "?")}편째</span><span class="rw-len">${clock(item.duration_s)}</span></button>
      <div class="rw-body">
        <button type="button" class="rw-dish" data-rw-open="${index}">${escape(item.dish || "이름 없는 영상")}</button>
        <span class="rw-meta">${escape(who(item))} · ${(item.steps || []).length}단계 · ${escape(when(item.created_at))}</span>
        <span class="rw-note ${item.state === "queue" || item.state === "held" ? note.tone : ""}">${extra}</span>
        ${actions ? `<div class="rw-actions">${actions}</div>` : ""}
      </div></article>`;
  }
  function listMarkup() {
    if (filter === "reading") {
      const n = summary()?.reading;
      return `<p class="rw-empty">AI가 판독 중인 영상 ${n == null ? "–" : count(n)}편. 판독이 끝나면 자동으로 「지급 대기」로 옵니다. 판독 중인 영상은 지급할 수 없어 목록을 보여 주지 않습니다.</p>`;
    }
    if (filter === "unread") {
      const s = summary();
      return `<p class="rw-empty">AI가 요리 영상이 아니라고 본 영상 ${count(s?.not_cooking)}편, 판독이 실패하거나 멈춘(시작하지 못한 것 포함) 영상 ${count(s?.read_failed)}편. 단계가 없어 지급할 수 없어 목록을 보여 주지 않습니다. 참여자가 같은 영상을 다시 올려 판독이 끝나면 「지급 대기」로 옵니다.</p>`;
    }
    const list = items();
    if (!list.length) return `<p class="rw-empty">「${escape(STATES.find((s) => s.state === filter)?.label)}」 상태인 영상이 없습니다.</p>`;
    return `<div class="rw-grid">${list.map(card).join("")}</div>`;
  }
  function sendMarkup() {
    const groups = groupForSend(sendData?.items, amount());
    const rows = groups.map((g) => `<div class="rw-send-row">
      <strong class="rw-send-who">${escape(g.name || g.nickname || "이름 없음")}${g.note ? `<span class="muted" style="display:block;font-weight:400;font-size:12px">${escape(g.note)}</span>` : ""}</strong>
      <span class="rw-send-phone ${g.phone ? "mono" : "muted"}">${g.phone ? escape(g.phone) : "연락처 삭제됨"}</span>
      <span class="rw-send-items">${escape(g.dishes.join(", "))}</span>
      <strong class="rw-send-sum">${won(g.total)}</strong>
      <button type="button" class="btn tonal" data-rw-sent="${escape(g.key)}" ${busy ? "disabled" : ""}>보냄 기록</button></div>`).join("");
    return `<section class="section rw-send"><div class="section-head"><div><h2>보낼 것</h2><p>지급했지만 아직 네이버페이로 보내지 않은 사람입니다. 보낸 뒤 [보냄 기록]을 누르면 참여자 앱에 「받음」이 뜨고, 누가 언제 눌렀는지 남습니다.</p></div>
      <button type="button" class="btn outlined" data-rw-csv ${groups.length ? "" : "disabled"}>목록 내려받기(CSV)</button></div>
      ${sendData ? (rows ? `<div class="rw-send-list">${rows}</div>` : `<p class="rw-empty">보낼 사람이 없습니다.</p>`) : `<p class="rw-empty">보낼 목록을 읽지 못했습니다.</p>`}</section>`;
  }
  function contentMarkup() {
    if (error === "forbidden") return `${headline()}<div class="rw-alert" role="alert"><h2>대시보드 인증 연결을 확인해 주세요</h2><p>관리자 연결이 거부됐습니다. 대시보드 비밀번호 또는 운영 서버의 연결 설정을 확인해 주세요. 참여자 연락처는 표시하지 않았습니다.</p></div>`;
    if (error) return `${headline()}<div class="rw-alert" role="alert"><h2>리워드 목록을 읽지 못했습니다</h2><p>${escape(error)}</p><p>지금 값이 없으므로 지급할 영상이 없다고 판단할 수 없습니다.</p><button type="button" class="btn tonal" data-rw-refresh>다시 읽기</button></div>`;
    if (!data) return `${headline()}<p class="rw-empty">리워드 목록을 읽고 있습니다.</p>`;
    const mock = mocked ? `<p class="rw-mock" role="note">개발 확인용 목업 자료로 그렸습니다(?mock=rewards). 실제 서버를 부르지 않았고, 누른 결과는 이 화면에서만 바뀝니다.</p>` : "";
    return `${mock}<header class="rw-head">${headline()}</header>${stateBar()}
      <section class="section rw-list"><div class="section-head"><div><h2>검토할 영상</h2><p>카드를 누르면 전체 화면으로 영상과 단계를 보며 지급·보류·거절합니다. 단축키 J 다음 · K 이전 · P 지급 · H 보류 · Esc 닫기.</p></div><button type="button" class="btn text" data-rw-refresh>새로 읽기</button></div>${listMarkup()}</section>
      ${sendMarkup()}`;
  }
  function reviewMarkup() {
    const list = items();
    const item = list[review];
    if (!item) return "";
    const segs = bars(item.steps, item.duration_s);
    const video = item.video_url ? `<video class="rw-video" controls preload="metadata" src="${escape(item.video_url)}"${item.cover_url ? ` poster="${escape(item.cover_url)}"` : ""}></video>` : `<div class="rw-video rw-video-wait">영상 준비 중 · ${clock(item.duration_s)}</div>`;
    const canPay = (item.state === "queue" || item.state === "held") && Number(item.person_paid) < maxPer();
    return `<div class="rw-scrim"></div><div class="rw-review" role="dialog" aria-modal="true" aria-labelledby="rw-review-title" tabindex="-1">
      <div class="rw-review-top"><span>${escape(STATES.find((s) => s.state === filter)?.label)} ${review + 1} / ${list.length}</span><span class="rw-keys">J 다음 · K 이전 · P 지급 · H 보류 · Esc 닫기</span><button type="button" class="icon-btn rw-close" data-rw-close aria-label="닫기"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/></svg></button></div>
      ${video}
      <div class="rw-timeline" aria-label="단계 타임라인">${segs.map((s, i) => `<button type="button" class="rw-seg" style="left:${s.left.toFixed(3)}%;width:${s.width.toFixed(3)}%" data-rw-seek="${s.start}" data-rw-seg="${i}" title="${escape(s.label)} ${clock(s.start)}–${clock(s.end)}"><span>${escape(s.label)}</span></button>`).join("") || `<p class="rw-seg-empty">단계 정보가 없습니다.</p>`}</div>
      <div class="rw-review-bar"><div><strong id="rw-review-title">${escape(item.dish || "이름 없는 영상")} · 참여자 ${escape(who(item))}(${escape(item.nth || "?")}편째)</strong><span> · ${(item.steps || []).length}단계 · ${escape(when(item.created_at))} 올림 · ${escape(payNote(item, maxPer()).text)}</span></div>
        <div class="rw-actions">${item.state === "queue" || item.state === "held" ? `<button type="button" class="btn outlined" data-rw-act="reject" data-rw-id="${escape(item.record_id)}" ${busy ? "disabled" : ""}>거절</button>` : ""}${item.state === "queue" ? `<button type="button" class="btn outlined" data-rw-act="hold" data-rw-id="${escape(item.record_id)}" ${busy ? "disabled" : ""}>보류</button>` : ""}${canPay ? `<button type="button" class="btn rw-pay" data-rw-act="pay" data-rw-id="${escape(item.record_id)}" ${busy ? "disabled" : ""}>${won(item.amount_won ?? amount())} 지급</button>` : ""}</div></div>
    </div>`;
  }
  function paint() {
    if (!root) return;
    const content = root.querySelector("#rewards-content");
    if (content) content.innerHTML = contentMarkup();
    paintReview();
  }
  function paintReview() {
    const box = reviewBox;
    if (!box) return;
    if (review >= 0 && !items()[review]) review = items().length ? Math.min(review, items().length - 1) : -1;
    const wasOpen = !!box.querySelector(".rw-review");
    const showing = review >= 0 ? `${items()[review].record_id}/${review}/${items().length}` : "";
    // 같은 영상을 보고 있으면 다시 그리지 않는다(재생 위치 유지). 처리 중 표시만 바꾼다
    if (wasOpen && showing && box.dataset.showing === showing) { box.querySelectorAll("[data-rw-act]").forEach((b) => { b.disabled = busy; }); return; }
    box.dataset.showing = showing;
    box.innerHTML = review >= 0 ? reviewMarkup() : "";
    const dialog = box.querySelector(".rw-review");
    if (dialog) { dialog.focus?.({ preventScroll: true }); if (!wasOpen) document.body?.classList?.add("rw-lock"); }
    else { document.body?.classList?.remove("rw-lock"); if (wasOpen) { lastFocus?.focus?.(); lastFocus = null; } }
  }

  // ---------- 서버 ----------
  async function get(state, signal) {
    const response = await call(`${ENDPOINT}?state=${encodeURIComponent(state)}`, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" }, signal });
    if (response.status === 401 || response.status === 403) { const e = new Error("forbidden"); e.forbidden = true; throw e; }
    if (!response.ok) { const e = await readError(response); throw new Error(`서버 응답 ${response.status}${e.message ? `: ${e.message}` : e.code ? `: ${e.code}` : ""}`); }
    const result = await response.json();
    if (!result || !Array.isArray(result.items) || typeof result.summary !== "object") throw new Error("리워드 응답 형식이 약속과 맞지 않습니다.");
    return result;
  }
  async function refresh(quiet) {
    request?.abort?.();
    request = new AbortController();
    const signal = request.signal;
    if (!quiet) { error = ""; data = null; paint(); }
    try {
      const [main, paid] = await Promise.all([get(noList(filter) ? "queue" : filter, signal), filter === "paid" ? null : get("paid", signal)]);
      if (noList(filter)) main.items = [];
      data = main; sendData = paid || main; error = "";
    } catch (cause) {
      if (cause.name === "AbortError") return;
      error = cause.forbidden ? "forbidden" : cause.message || "연결 오류";
      data = null; sendData = null; review = -1;
    } finally { if (active && !signal.aborted) paint(); }
  }
  async function post(recordId, action, body) {
    const response = await call(`${ENDPOINT}/${encodeURIComponent(recordId)}/${action}`, { method: "POST", credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    if (response.ok) return null;
    if (response.status === 401 || response.status === 403) return { code: "forbidden", message: "관리자 연결이 거부됐습니다." };
    const e = await readError(response);
    return { status: response.status, ...e };
  }
  const failText = (fail) => fail.code === "cap_reached" ? ERRORS.cap_reached : `${ERRORS[fail.code] || "처리하지 못했어요."}${fail.message ? ` (서버: ${fail.message})` : ""}${fail.status ? ` [응답 ${fail.status}]` : ""}`;

  async function act(recordId, action) {
    if (busy || !data) return;
    const item = items().find((i) => i.record_id === recordId);
    if (!item) return;
    let body = {};
    if (action === "pay") {
      if (!window.confirm(`${who(item)}님께 ${won(item.amount_won ?? amount())}을 지급할까요? 바로 앱에 반영돼요`)) return;
    } else if (action === "hold") {
      const note = window.prompt(`${item.dish || "이 영상"}을 보류합니다. 메모(선택, 200자까지)`, "");
      if (note === null) return;
      body = note.trim() ? { note: note.trim().slice(0, 200) } : {};
    } else if (action === "reject") {
      const note = window.prompt(`${item.dish || "이 영상"}의 지급을 거절합니다. 사유를 적어 주세요(필수, 200자까지)`, "");
      if (note === null) return;
      if (!note.trim()) { window.alert(ERRORS.note_required); return; }
      body = { note: note.trim().slice(0, 200) };
    } else if (action === "reopen") {
      if (!window.confirm(`${item.dish || "이 영상"}을 지급 대기로 되돌릴까요?`)) return;
    }
    busy = true; paint();
    let fail = null;
    try { fail = await post(recordId, action, body); } catch (cause) { fail = { code: "", message: cause.message || "연결 오류" }; }
    busy = false;
    if (fail) {
      if (fail.code === "forbidden") { error = "forbidden"; data = null; review = -1; paint(); return; }
      paint(); window.alert(failText(fail)); return;
    }
    // 성공: 이 목록에서 빼고 개수를 고친 뒤(전체 화면이면 같은 자리 = 다음 영상), 서버 값으로 다시 맞춘다
    const next = { pay: "paid", hold: "held", reject: "rejected", reopen: "queue" }[action];
    data.items = items().filter((i) => i.record_id !== recordId);
    new Set([data.summary, sendData?.summary].filter(Boolean)).forEach((s) => { if (Number.isFinite(s[item.state])) s[item.state] -= 1; if (next && Number.isFinite(s[next])) s[next] += 1; });
    paint();
    refreshSend();
  }
  async function refreshSend() {
    try { const paid = await get("paid"); if (!active) return; sendData = paid; if (filter === "paid") data = { ...paid, items: paid.items }; if (data) data.summary = paid.summary; paint(); } catch (_) { /* 다음 새로 읽기에서 맞춘다 */ }
  }
  async function markSent(key) {
    if (busy || !sendData) return;
    const group = groupForSend(sendData.items, amount()).find((g) => g.key === key);
    if (!group) return;
    if (!window.confirm(`${group.name || group.nickname || "이 참여자"}님께 ${won(group.total)}(${group.records.length}편)을 네이버페이로 보낸 것으로 기록할까요? 참여자 앱에 「받음」이 떠요`)) return;
    busy = true; paint();
    const failed = [];
    for (const id of group.records) {
      let fail = null;
      try { fail = await post(id, "sent", { method: "naverpay" }); } catch (cause) { fail = { code: "", message: cause.message || "연결 오류" }; }
      if (fail) failed.push(fail);
      if (fail?.code === "forbidden") break;
    }
    busy = false;
    if (failed.some((f) => f.code === "forbidden")) { error = "forbidden"; data = null; paint(); return; }
    await refresh(true);
    if (failed.length) window.alert(`${group.records.length}편 가운데 ${failed.length}편을 기록하지 못했어요. ${failText(failed[0])}`);
  }
  function downloadCsv() {
    const groups = groupForSend(sendData?.items, amount());
    if (!groups.length) return;
    const blob = new Blob([toCsv(groups)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const d = new Date(), pad = (n) => String(n).padStart(2, "0");
    a.href = url; a.download = `리워드-보낼것-${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}.csv`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ---------- 전체 화면 검토 ----------
  function open(index, from) {
    if (!items()[index]) return;
    lastFocus = from || document.activeElement;
    review = index; paintReview();
  }
  function close() { review = -1; paintReview(); }
  function move(step) {
    const n = items().length;
    if (!n) return;
    review = Math.min(n - 1, Math.max(0, review + step)); paintReview();
  }
  function keydown(event) {
    if (review < 0 || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.target?.closest?.("input, textarea, select")) return;
    const item = items()[review];
    const key = (event.key || "").toLowerCase();
    if (key === "escape") { event.preventDefault(); close(); }
    else if (key === "j") { event.preventDefault(); move(1); }
    else if (key === "k") { event.preventDefault(); move(-1); }
    else if (key === "p" && item && (item.state === "queue" || item.state === "held")) { event.preventDefault(); act(item.record_id, "pay"); }
    else if (key === "h" && item && item.state === "queue") { event.preventDefault(); act(item.record_id, "hold"); }
  }
  function timeupdate(event) {
    const video = event.target;
    if (!video?.matches?.(".rw-video")) return;
    const t = video.currentTime;
    reviewBox.querySelectorAll("[data-rw-seg]").forEach((b) => { const s = Number(b.dataset.rwSeek), e = bars(items()[review]?.steps, items()[review]?.duration_s)[Number(b.dataset.rwSeg)]?.end ?? s; b.classList.toggle("on", t >= s && t < e); });
  }

  function bind(main) {
    active = true;
    root = main.querySelector("#rewards-root");
    mocked = useMock();
    call = mocked ? mockServer() : (url, options) => window.fetch(url, options); // 운영: 실제 API만
    const click = (event) => {
      const t = event.target;
      if (t.closest("[data-rw-refresh]")) return refresh();
      const st = t.closest("[data-rw-state]");
      if (st) { filter = st.dataset.rwState; review = -1; return refresh(); }
      const a = t.closest("[data-rw-act]");
      if (a) return act(a.dataset.rwId, a.dataset.rwAct);
      const o = t.closest("[data-rw-open]");
      if (o) return open(Number(o.dataset.rwOpen), o);
      if (t.closest("[data-rw-close]") || t.closest(".rw-scrim")) return close();
      const seek = t.closest("[data-rw-seek]");
      if (seek) { const v = reviewBox.querySelector("video.rw-video"); if (v) { v.currentTime = Number(seek.dataset.rwSeek) || 0; v.play?.().catch?.(() => {}); } return; }
      const sent = t.closest("[data-rw-sent]");
      if (sent) return markSent(sent.dataset.rwSent);
      if (t.closest("[data-rw-csv]")) return downloadCsv();
    };
    // 전체 화면 검토는 body 바로 아래에 둔다(.page의 등장 움직임이 position:fixed 기준을 바꾸지 않게)
    reviewBox = document.createElement("div");
    reviewBox.className = "rewards rw-review-host";
    document.body.appendChild(reviewBox);
    root.addEventListener("click", click); reviewBox.addEventListener("click", click);
    reviewBox.addEventListener("timeupdate", timeupdate, true);
    document.addEventListener("keydown", keydown);
    refresh();
    return () => {
      active = false; request?.abort?.(); request = null;
      root.removeEventListener("click", click); reviewBox.removeEventListener("click", click); reviewBox.removeEventListener("timeupdate", timeupdate, true); reviewBox.remove(); document.removeEventListener("keydown", keydown);
      document.body?.classList?.remove("rw-lock");
      data = null; sendData = null; error = ""; busy = false; review = -1; filter = "queue"; root = null; reviewBox = null; lastFocus = null;
    };
  }
  window.RewardsView = { html, bind, logic: { groupForSend, toCsv, stateCounts, bars, payNote, clock, when, mockServer } };
})();
