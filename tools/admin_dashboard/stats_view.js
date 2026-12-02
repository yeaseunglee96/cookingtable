/* 운영 통계 화면(S15P31E109-826 처음 따로 떨어진 stats.html, S15P31E109-829 대시보드 안 화면 #/stats로 옮김).
   서버 수집기(tools/stats_monitor/collect_stats.py)가 5초마다 쓰는 live/stats.json을 3초마다 다시 읽어 숫자만 바꾼다.
   판독 서버가 영상 하나를 끝내면 다음 수집에서 숫자가 오르고 그 칸이 잠깐 강조된다. 보기 전용.
   운영 모델(자체 서빙) 판독만 집계한다(S15P31E109-828). 서버 CSP 때문에 스크립트는 이 파일로만 둔다. */
(function () {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n == null || Number.isNaN(Number(n)) ? "–" : Number(n).toLocaleString("ko-KR"));
  const kst = (iso) => (iso ? new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "–");
  const dur = (s) => {
    if (s == null) return "–";
    s = Math.round(s);
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    return h ? `${h}시간 ${m}분` : m ? `${m}분 ${r}초` : `${r}초`;
  };
  const model = (m) => (!m ? "알 수 없음" : /qwen.*27b/i.test(m) ? "Qwen 27B (자체 서빙)" : m);
  // S15P31E109-871: 같은 Qwen 27B라도 올린 학습 가중치(READ_ADAPTER)가 다르면 판이 갈린다
  const ADAPTERS = { "s15p31e109-871-grouping-ft": "구간 묶기 추가 학습(871)" };
  const buildName = (b) => model(b.model) + (b.adapter && !["none", "unknown"].includes(b.adapter) ? ` · ${ADAPTERS[b.adapter] || b.adapter}` : "");
  const FIX = { boundary_move: "경계 이동", move: "경계 이동", label_change: "이름 수정", rename: "이름 수정", split: "나누기", merge: "합치기", delete: "지우기", add: "추가" };
  const TILES = [
    ["videos", "처리한 영상", "편"], ["segments", "나눈 구간", "개"], ["checked", "사람이 확인한 영상", "편"],
    ["speed", "영상 1분당 처리 시간", "초"], ["people", "참여자", "명"], ["updates", "모델 업데이트", "회"],
  ];
  let last = {}, data = null, fetchedAt = 0, skew = 0, topRecent = null;

  function headline() {
    const v = data && data.videos;
    return { title: "운영 통계", soft: v ? `처리 ${fmt(v.ok)}편, 실시간` : "실시간" };
  }

  function html() {
    return `<div class="st" id="st-root">
      <p class="st-live" role="status" aria-live="polite"><span class="st-dot" id="st-dot"></span><span id="st-live">불러오는 중</span></p>
      <section class="section"><div class="section-head"><div><h2>핵심 숫자</h2><p>사람들이 올린 요리 영상을 AI가 판독하고, 사람이 그 결과를 확인한 양입니다. 운영 DB를 읽기 전용으로 직접 읽습니다.</p></div></div>
        <div class="st-grid">${TILES.map(([k, t, u]) => `<article class="st-tile" data-tile="${k}"><h3>${t}</h3><p class="st-big"><span class="st-num" data-key="${k}">–</span><span class="st-unit">${u}</span></p><p class="st-sub" data-sub="${k}"></p></article>`).join("")}</div></section>
      <section class="section"><div class="section-head"><div><h2>지금 판독 중</h2><p>판독이 시작되면 여기에 나타나고, 끝나면 위 숫자가 오릅니다.</p></div></div><div id="st-running"></div></section>
      <section class="section"><div class="section-head"><div><h2>최근 처리한 영상</h2><p>가장 최근에 끝난 판독 10편입니다. 한 줄이 영상 한 편입니다. AI가 1초마다 장면을 읽으면서 단계를 묶는 일은 한 번의 판독 안에서 함께 일어나고, 그 뒤에 레시피 정리(레시피·한국어 다듬기)가 따로 돕니다. 같은 영상을 다시 올리면 줄이 하나 더 생기고 "다시 올림"이 붙습니다.</p></div></div>
        <div class="st-table"><table><thead><tr><th>끝난 시각</th><th>요리</th><th>영상 길이</th><th>걸린 시간</th><th>장면 읽기·단계 묶기</th><th>레시피 정리</th><th>영상 1분당</th><th>모델</th></tr></thead><tbody id="st-recent"></tbody></table></div></section>
      <section class="section"><div class="section-head"><div><h2>모델 판 이력</h2><p>판독에 쓰인 모델 조합(build_id)이 바뀔 때마다 한 줄씩 늘어납니다.</p></div></div><ol class="st-builds" id="st-builds"></ol></section>
      <section class="section"><div class="section-head"><div><h2>숫자 정의</h2></div></div>
        <dl class="st-defs">
          <dt>처리한 영상</dt><dd>단계까지 나온 AI 판독 수입니다. 영상마다 AI 라벨링 1건이라 라벨링 수와 같습니다. 운영 모델(자체 서빙) 판독만 세고 비회원 체험 판독도 포함합니다.</dd>
          <dt>걸린 시간</dt><dd>서버가 판독을 시작한 때부터 끝난 때까지입니다. 사진 업로드와 대기 시간은 빠집니다.</dd>
          <dt>사람이 확인한 영상</dt><dd>AI가 나눈 단계를 사람이 첫 검토에서 끝까지 확인한 영상입니다(그대로 확인 + 고쳐서 확인). 고친 곳은 그 검토에서 단계 경계를 옮기거나 이름을 바꾸거나 나누고 지운 횟수입니다.</dd>
          <dt>모델 업데이트</dt><dd>판독에 쓰인 모델 조합(build_id)이 바뀐 횟수입니다. 닉네임·로그인 계정·연락처는 읽지 않습니다.</dd>
        </dl></section>
    </div>`;
  }

  function setNum(root, key, value) {
    const el = root.querySelector(`.st-num[data-key="${key}"]`);
    if (!el) return;
    el.textContent = value == null ? "–" : fmt(value);
    if (last[key] != null && value != null && value !== last[key]) {
      const t = root.querySelector(`.st-tile[data-tile="${key}"]`);
      t.classList.add("is-bump"); setTimeout(() => t.classList.remove("is-bump"), 2500);
    }
    last[key] = value;
  }
  const sub = (root, key, h) => { const el = root.querySelector(`[data-sub="${key}"]`); if (el) el.innerHTML = h; };

  function paint(root) {
    const d = data; if (!d || !d.ok) return;
    const v = d.videos || {}, seg = d.segments || {}, rv = d.review || {}, sp = d.speed || {}, pp = d.participants || {}, builds = d.builds || [];
    setNum(root, "videos", v.ok);
    sub(root, "videos", `총 <b>${fmt(v.minutes)}</b>분 분량 · AI 라벨링 ${fmt(v.ok)}건${v.unread ? ` · 판독 실패 ${fmt(v.unread)}` : ""}`);
    setNum(root, "segments", seg.steps);
    sub(root, "segments", `단계 초안 <b>${fmt(seg.drafts)}</b>개` + (seg.drafts ? ` · 영상당 평균 <b>${(seg.steps / seg.drafts).toFixed(1)}</b>개` : ""));
    setNum(root, "checked", rv.checked);
    const kinds = Object.entries(rv.fixes_by_kind || {}).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${esc(FIX[k] || "기타")} ${fmt(n)}`).join(" · ");
    sub(root, "checked", `고친 곳 <b>${fmt(rv.fixes)}</b>군데${kinds ? ` (${kinds})` : ""}<br>확인 시작 ${fmt(rv.first_sessions)}편 · 그대로 ${fmt(rv.accepted)}편 · 고쳐서 ${fmt(rv.corrected)}편`);
    const cur = (sp.by_model || [])[0];
    setNum(root, "speed", cur ? Number(cur.median_s_per_min) : null);
    sub(root, "speed", cur ? `${esc(model(cur.model))} 중앙값(${fmt(cur.n)}편) · 영상 길이의 <b>${(cur.median_s_per_min / 60).toFixed(1)}</b>배 시간` : "아직 끝난 판독이 없습니다.");
    setNum(root, "people", pp.registered);
    sub(root, "people", `영상 참여 신청 · 예약 <b>${fmt(pp.planned_videos)}</b>편 / 정원 ${fmt(pp.capacity)}편`);
    setNum(root, "updates", builds.length ? builds.length - 1 : null);
    sub(root, "updates", builds.length ? `모델 판 <b>${fmt(builds.length)}</b>종 · 지금 판 ${esc(kst(builds[builds.length - 1].first_at))}부터` : "기록된 모델 판이 없습니다.");

    const recent = sp.recent || [], top = recent[0] ? recent[0].finished_at : null;
    // S15P31E109-938: 같은 요리 이름·같은 길이의 줄이 목록 안에 또 있으면(같은 영상을 다시 올림) 늦게 끝난 줄에 표시한다
    const again = (r, i) => recent.some((o, j) => j > i && o.dish && o.dish === r.dish && Math.abs((o.seconds || 0) - (r.seconds || 0)) <= 1);
    const readS = (r) => (r.post_s == null ? null : Math.max(0, r.wall_s - r.post_s));
    root.querySelector("#st-recent").innerHTML = recent.length ? recent.map((r, i) =>
      `<tr class="${i === 0 && topRecent && top !== topRecent ? "is-new" : ""}"><td>${esc(kst(r.finished_at))}</td>`
      + `<td>${esc(r.dish || "–")}${again(r, i) ? ` <span class="badge">다시 올림</span>` : ""}</td>`
      + `<td class="n">${dur(r.seconds)}</td><td class="n">${dur(r.wall_s)}</td>`
      + `<td class="n">${dur(readS(r))}${r.chunks > 1 ? ` <span class="st-sub-inline">${fmt(r.chunks)}조각</span>` : ""}</td><td class="n">${dur(r.post_s)}</td>`
      + `<td class="n">${fmt(r.s_per_min)}초</td><td>${esc(model(r.model))}</td></tr>`).join("")
      : `<tr><td colspan="8" class="st-empty">아직 끝난 판독이 없습니다.</td></tr>`;
    topRecent = top;
    root.querySelector("#st-builds").innerHTML = builds.slice().reverse().map((b, i) =>
      `<li class="${i === 0 ? "is-cur" : ""}"><span class="badge ${i === 0 ? "good" : ""}">${i === 0 ? "지금 판" : `${builds.length - i}번째 판`}</span><span>${esc(buildName(b))}</span><span>${esc(kst(b.first_at))}부터</span><span>판독 ${fmt(b.n)}건</span><code>${esc(b.build_id)}</code></li>`).join("") || `<li class="st-empty">기록된 모델 판이 없습니다.</li>`;
    skew = d.db_now ? Date.parse(d.db_now) - fetchedAt : 0;
    tick(root);
  }

  function tick(root) {
    const box = root.querySelector("#st-running"); if (!box) return;
    const running = (data && data.speed && data.speed.running) || [];
    // S15P31E109-900: 2시간 넘게 끝나지 않은 행은 수집기가 판독 중에서 빼고 개수만 준다
    const stalled = (data && data.speed && data.speed.stalled) || 0;
    const stalledLine = stalled ? `<p class="st-empty">2시간 넘게 끝나지 않은 판독 ${fmt(stalled)}건은 멈춘 것으로 보고 여기서 뺐습니다.</p>` : "";
    if (!running.length) { box.innerHTML = `<p class="st-empty">지금 판독 중인 영상이 없습니다.</p>` + stalledLine; return; }
    const now = Date.now() + skew;
    box.innerHTML = running.map((r) => `<div class="st-run"><span class="badge warn">판독 중</span><span>영상 ${dur(r.seconds)}</span><span>시작 ${esc(kst(r.started_at))}</span><span>경과 <b>${dur((now - Date.parse(r.started_at)) / 1000)}</b></span></div>`).join("") + stalledLine;
  }

  function status(root, kind, text) {
    root.querySelector("#st-dot").className = `st-dot ${kind}`;
    root.querySelector("#st-live").textContent = text;
  }

  function bind(main) {
    const root = main.querySelector("#st-root");
    if (!root) return () => {};
    last = {}; topRecent = null;
    let alive = true;
    async function load() {
      try {
        const res = await fetch(`live/stats.json?t=${Date.now()}`, { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        fetchedAt = Date.now();
        const d = await res.json();
        if (!alive) return;
        if (!d.ok) return status(root, "err", `수집 실패: ${d.error || "알 수 없음"}`);
        data = d; paint(root);
        const age = (Date.now() - Date.parse(d.generated_at)) / 1000;
        status(root, age > 30 ? "stale" : "on", age > 30 ? `값이 ${Math.round(age)}초 전 것입니다(수집기 확인 필요)` : `실시간 · ${new Date(d.generated_at).toLocaleTimeString("ko-KR", { timeZone: "Asia/Seoul" })} 기준`);
      } catch (e) {
        if (alive) status(root, "err", `불러오지 못했습니다: ${e.message}`);
      }
    }
    if (data) paint(root);
    load();
    const t1 = setInterval(load, 3000), t2 = setInterval(() => tick(root), 1000);
    return () => { alive = false; clearInterval(t1); clearInterval(t2); };
  }

  window.StatsView = { headline, html, bind };
})();
