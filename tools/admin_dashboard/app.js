/* 로보터블 관리자 대시보드. data.js(window.ADMIN_DATA)를 읽어 화면을 그린다.
   서버 상태 화면만 같은 주소의 공개 경로를 직접 확인한다(GET, 본문은 읽지 않음). */
(function () {
  "use strict";
  const D = window.ADMIN_DATA;
  const $ = (s, el = document) => el.querySelector(s);
  const main = $("#main");

  // ---------- 작은 도구 ----------
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n, d = 0) => (n == null ? "–" : Number(n).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const f3 = (n) => (n == null ? "–" : Number(n).toFixed(3));
  const kst = (iso) => {
    if (!iso) return "–";
    const d = new Date(iso);
    return d.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  };
  const mmss = (s) => { if (s == null) return "–"; const t = Math.round(s); return `${Math.floor(t / 60)}분 ${String(t % 60).padStart(2, "0")}초`; };
  // 파일은 blob, 폴더(끝이 / 이거나 마지막 조각에 점이 없음)는 tree 주소로 연다.
  const gitlab = (path) => {
    const clean = path.replace(/\/+$/, "");
    const isDir = path.endsWith("/") || !/\.[^/]+$/.test(clean);
    return (isDir ? D.gitlab.replace("/-/blob/", "/-/tree/") : D.gitlab) + clean.split("/").map(encodeURIComponent).join("/");
  };
  const store = {
    get(k, def) { try { const v = localStorage.getItem(k); return v == null ? def : JSON.parse(v); } catch (e) { return def; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 저장 못 해도 화면은 동작 */ } },
  };

  const P = {
    home: "M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z",
    video: "M18 4l2 4h-3l-2-4h-2l2 4h-3l-2-4H8l2 4H7L5 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V4h-4z",
    science: "M19.8 18.4L14 10.67V6.5l1.35-1.69c.26-.33.03-.81-.39-.81H9.04c-.42 0-.65.48-.39.81L10 6.5v4.17L4.2 18.4c-.49.66-.02 1.6.8 1.6h14c.82 0 1.29-.94.8-1.6z",
    chart: "M5 9.2h3V19H5zM10.6 5h2.8v14h-2.8zm5.6 8H19v6h-2.8z",
    tree: "M22 11V3h-7v3H9V3H2v8h7V8h2v10h4v3h7v-8h-7v3h-2V8h2v3z",
    server: "M20 13H4c-.55 0-1 .45-1 1v6c0 .55.45 1 1 1h16c.55 0 1-.45 1-1v-6c0-.55-.45-1-1-1zM7 19c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2zM20 3H4c-.55 0-1 .45-1 1v6c0 .55.45 1 1 1h16c.55 0 1-.45 1-1V4c0-.55-.45-1-1-1zM7 9c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2z",
    arrow: "M12 4l-1.41 1.41L16.17 11H4v2h12.17l-5.58 5.59L12 20l8-8z",
    check: "M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z",
    close: "M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z",
    add: "M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z",
    download: "M5 20h14v-2H5v2zM19 9h-4V3H9v6H5l7 7 7-7z",
    link: "M3.9 12c0-1.71 1.39-3.1 3.1-3.1h4V7H7c-2.76 0-5 2.24-5 5s2.24 5 5 5h4v-1.9H7c-1.71 0-3.1-1.39-3.1-3.1zM8 13h8v-2H8v2zm9-6h-4v1.9h4c1.71 0 3.1 1.39 3.1 3.1s-1.39 3.1-3.1 3.1h-4V17h4c2.76 0 5-2.24 5-5s-2.24-5-5-5z",
    search: "M15.5 14h-.79l-.28-.27C15.41 12.59 16 11.11 16 9.5 16 5.91 13.09 3 9.5 3S3 5.91 3 9.5 5.91 16 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z",
    menu: "M3 18h18v-2H3v2zm0-5h18v-2H3v2zm0-7v2h18V6H3z",
    apps: "M4 8h4V4H4v4zm6 12h4v-4h-4v4zm-6 0h4v-4H4v4zm0-6h4v-4H4v4zm6 0h4v-4h-4v4zm6-10v4h4V4h-4zm-6 4h4V4h-4v4zm6 6h4v-4h-4v4zm0 6h4v-4h-4v4z",
    open: "M19 19H5V5h7V3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z",
    refresh: "M17.65 6.35C16.2 4.9 14.21 4 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08c-.82 2.33-3.04 4-5.65 4-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z",
    article: "M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-5 14H7v-2h7v2zm3-4H7v-2h10v2zm0-4H7V7h10v2z",
    chevron: "M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z",
    data: "M12 3C7.58 3 4 4.79 4 7v10c0 2.21 3.59 4 8 4s8-1.79 8-4V7c0-2.21-3.58-4-8-4zm6 14c0 .5-2.13 2-6 2s-6-1.5-6-2v-2.23c1.61.78 3.72 1.23 6 1.23s4.39-.45 6-1.23V17zm0-4.55c-1.3.95-3.58 1.55-6 1.55s-4.7-.6-6-1.55V9.64c1.47.83 3.61 1.36 6 1.36s4.53-.53 6-1.36v2.81zM12 9C8.13 9 6 7.5 6 7s2.13-2 6-2 6 1.5 6 2-2.13 2-6 2z",
    tune: "M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z",
    flag: "M14.4 6L14 4H5v17h2v-7h5.6l.4 2h7V6z",
    report: "M15.73 3H8.27L3 8.27v7.46L8.27 21h7.46L21 15.73V8.27L15.73 3zM12 17.3c-.72 0-1.3-.58-1.3-1.3s.58-1.3 1.3-1.3 1.3.58 1.3 1.3-.58 1.3-1.3 1.3zm1-4.3h-2V7h2v6z",
    park: "M17 12h2L12 2 5.05 12H7l-3.9 6h6.92v4h3.95v-4H21z",
    payments: "M19 14V6c0-1.1-.9-2-2-2H3c-1.1 0-2 .9-2 2v8c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2zm-9-1c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3zm13-6v11c0 1.1-.9 2-2 2H4v-2h17V7h2z",
    save: "M17 3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2V7l-4-4zm-5 16c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3zm3-10H5V5h10v4z",
  };
  const icon = (n) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${P[n]}"/></svg>`;

  const snack = (msg) => {
    const el = $("#snackbar");
    el.textContent = msg; el.hidden = false;
    clearTimeout(snack.t); snack.t = setTimeout(() => (el.hidden = true), 2600);
  };
  const copy = (text, msg) => {
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject())
      .then(() => snack(msg || "복사했어요"), () => snack("복사하지 못했어요. 주소창에서 복사해 주세요"));
  };

  // ---------- 쪽 목록 ----------
  const PAGES = [
    { id: "", label: "개요", short: "개요", icon: "home" },
    { id: "story", label: "방법론", short: "방법론", icon: "article" },
    // S15P31E109-828: 발표·평가용으로 영상·실험·작업·선점·모델 개선은 메뉴에서 가린다(주소로는 계속 열림)
    { id: "data", label: "영상과 라벨", short: "영상", icon: "video", hidden: true },
    { id: "experiments", label: "실험 기록", short: "실험", icon: "science", hidden: true },
    { id: "tree", label: "실험 나무", short: "나무", icon: "park" },
    { id: "server", label: "서버 상태", short: "서버", icon: "server" },
    { id: "jobs", label: "작업 상황", short: "작업", icon: "flag", hidden: true },
    { id: "claims", label: "선점 현황", short: "선점", icon: "check", hidden: true },
    { id: "errors", label: "오류 리포트", short: "오류", icon: "report" },
    { id: "loop", label: "모델 개선", short: "모델 개선", icon: "tree", hidden: true },
    { id: "feedback", label: "유저 피드백", short: "피드백", icon: "tune" },
    { id: "recruitment", label: "참여 모집", short: "모집", icon: "apps" },
    // S15P31E109-931: 모집 참여자 영상 리워드 지급·보냄 기록. 화면은 rewards.js
    { id: "rewards", label: "리워드", short: "리워드", icon: "payments" },
    // 서비스 운영 통계(S15P31E109-826, 829에서 대시보드 안 화면으로 옮김). 화면은 stats_view.js
    { id: "stats", label: "운영 통계", short: "통계", icon: "science" },
  ];
  const navIndex = (id) => Math.max(0, PAGES.findIndex((p) => p.id === id));
  $("#steps").innerHTML = PAGES.filter((p) => !p.hidden).map((p) => `<a class="rail-item" href="${p.href || `#/${p.id}`}" data-page="${p.id}" aria-label="${p.label}"><span class="rail-ind">${icon(p.icon)}</span><span class="rail-label">${p.short}</span></a>`).join("");
  $("#stamp").innerHTML = `실험 기록 ${esc(kst(D.generated_at))} 기준<br>커밋 <span class="mono">${esc(D.commit)}</span>`;

  // 제목 위 번호는 메뉴에 보이는 순서로 센다(가린 쪽은 원래 순서)
  const shownIndex = (id) => { const v = PAGES.filter((p) => !p.hidden).findIndex((p) => p.id === id); return v >= 0 ? v : navIndex(id); };
  const hero = (id, title, soft, lead) => { const idx = navIndex(id); return `
    <p class="eyebrow">${String(shownIndex(id) + 1).padStart(2, "0")} · ${esc(PAGES[idx].label)}</p>
    <h1 class="display">${title}<span class="soft">${soft}</span></h1>
    ${lead ? `<p class="lead">${lead}</p>` : ""}`; };

  // ---------- 1. 개요 ----------
  const STATE = {
    none: { ko: "라벨 없음", seq: 1 },
    ai_draft: { ko: "AI 초안만", seq: 2 },
    personal: { ko: "개인 사람 라벨", seq: 3 },
    bench: { ko: "벤치마크(사람 검수)", seq: 4 },
    consensus: { ko: "팀 합의", seq: 4 },
  };
  const expRow = (e) => `
    <a class="row" href="#/read/${encodeURIComponent(e.id)}">
      <span class="avatar">${esc(e.family_ko.slice(0, 1))}</span>
      <span><span class="t">${esc(e.title)}</span><span class="s">${esc(e.family_ko)}${e.jira ? ` · ${esc(e.jira)}` : ""}</span></span>
      <span class="meta">${statusBadge(e)}<span class="mono">${esc(e.date || "")}</span></span>
      <span class="go">${icon("arrow")}</span>
    </a>`;
  function statusBadge(e) {
    const cls = { completed: "good", in_progress: "info", paused_by_user: "warn", blocked_at_model_backend: "bad", completed_with_invalid_outputs: "warn" }[e.status] || "";
    return `<span class="badge ${cls}">${esc(e.status_ko)}</span>`;
  }

  function pageHome() {
    // S15P31E109-831: 개요는 모집·처리·서비스 상태만. 실험 목록 화면은 숨겼으므로 "최근 실험"도 뺀다
    // S15P31E109-833: 개요는 블로그 글 형식이라 큰 머리말(hero) 대신 글 제목이 맨 위에 온다
    return `<div class="page ov-page">${window.OverviewView.html()}</div>`;
  }
  function pageClaims() {
    const h = window.ClaimsView.headline();
    return `<div class="page">${hero("claims", esc(h.title), esc(h.soft), "")}${window.ClaimsView.html()}</div>`;
  }
  function pageErrors() {
    const h = window.ErrorsView.headline();
    return `<div class="page">${hero("errors", esc(h.title), esc(h.soft), "")}${window.ErrorsView.html()}</div>`;
  }
  function bindErrors() { cleanup.push(window.ErrorsView.bind(() => { if (route().page === "errors") render(true); })); }
  function pageFeedback() {
    const h = window.FeedbackView.headline();
    return `<div class="page">${hero("feedback", esc(h.title), esc(h.soft), "")}${window.FeedbackView.html()}</div>`;
  }
  function bindFeedback() { cleanup.push(window.FeedbackView.bind(main, () => { if (route().page === "feedback") render(true); })); }
  function pageRecruitment() {
    return `<div class="page">${hero("recruitment", "참여 모집", "관리", "예약과 영상 처리 현황을 실시간으로 확인합니다. 연락처는 2026년 12월 1일 00시(한국 시각)에 폐기됩니다.")}${window.RecruitmentView.html()}</div>`;
  }
  function bindRecruitment() { cleanup.push(window.RecruitmentView.bind(main)); }
  // 제목(지급 대기 N편)은 자료를 읽은 뒤 rewards.js가 직접 그린다
  function pageRewards() {
    return `<div class="page"><p class="eyebrow">${String(shownIndex("rewards") + 1).padStart(2, "0")} · 리워드</p>${window.RewardsView.html()}</div>`;
  }
  function bindRewards() { cleanup.push(window.RewardsView.bind(main)); }
  function pageStats() {
    const h = window.StatsView.headline();
    return `<div class="page">${hero("stats", esc(h.title), esc(h.soft), "")}${window.StatsView.html()}</div>`;
  }
  function bindStats() { cleanup.push(window.StatsView.bind(main)); }
  // 실험 나무(S15P31E109-682): 화면은 tree_view.js, 자료는 build_tree.py가 만드는 tree_data.js
  function pageTree() {
    const h = window.TreeView.headline();
    return `<div class="page">${hero("tree", esc(h.title), esc(h.soft), "")}${window.TreeView.html()}</div>`;
  }
  function bindTree() { cleanup.push(window.TreeView.bind(main, () => { if (route().page === "tree") render(true); })); }
  function bindClaims() { cleanup.push(window.ClaimsView.bind(() => { if (route().page === "claims") render(true); })); }
  function bindHome() { cleanup.push(window.OverviewView.bind(main, () => { if (route().page === "") render(true); })); }

  // ---------- 2. 영상과 라벨 ----------
  const dataUI = { owner: "", state: "", shown: 30 };
  function pageData() {
    const v = D.videos;
    const order = ["bench", "personal", "ai_draft", "none"];
    const n = (k) => v.states[k] || 0;
    const stack = order.map((k) => `<span style="flex:${n(k)};background:var(--seq-${STATE[k].seq})" title="${STATE[k].ko} ${n(k)}편"></span>`).join("");
    const legend = order.map((k) => `<span><i style="background:var(--seq-${STATE[k].seq})"></i>${STATE[k].ko}<b>${n(k)}</b></span>`).join("");
    const rows = v.rows.filter((r) => (!dataUI.owner || r.owner === dataUI.owner) && (!dataUI.state || r.state === dataUI.state));
    return `<div class="page">
      ${hero("data", `영상 ${fmt(v.total)}편.`, `사람 검수 정답은 ${v.bench}편.`, `<span class="mono">video/manifest.csv</span>의 전체 목록과 영상 폴더 옆 라벨 파일로 상태를 나눴습니다. 벤치마크는 <span class="mono">Dataset/manifest.csv</span>의 개인 사람 검수본이며 팀 합의본이 아닙니다.`)}
      ${window.LabelingView.html()}
      <section class="section">
        <div class="section-head"><div><h2>라벨 진행</h2><p>한 영상은 가장 앞선 상태 하나로 셉니다. 벤치마크 ${v.bench}편의 구간은 ${fmt(v.bench_segments)}개입니다.</p></div></div>
        <div class="stack" role="img" aria-label="${order.map((k) => `${STATE[k].ko} ${n(k)}편`).join(", ")}">${stack}</div>
        <div class="legend">${legend}</div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>영상 목록</h2><p>${rows.length}편 표시 중</p></div></div>
        <div class="filters">
          <div><div class="filter-label">수집자</div><div class="chips" data-filter="owner">${chip("", "전체", !dataUI.owner)}${v.owners.map(([o, c]) => chip(o, o, dataUI.owner === o, c)).join("")}</div></div>
          <div><div class="filter-label">라벨 상태</div><div class="chips" data-filter="state">${chip("", "전체", !dataUI.state)}${order.map((k) => chip(k, STATE[k].ko, dataUI.state === k, n(k))).join("")}</div></div>
        </div>
        <div class="rows">${rows.slice(0, dataUI.shown).map(videoRow).join("") || `<p class="empty">조건에 맞는 영상이 없어요.</p>`}</div>
        ${rows.length > dataUI.shown ? `<div class="more"><button class="btn tonal" data-more>${rows.length - dataUI.shown}편 더 보기</button></div>` : ""}
      </section>
    </div>`;
  }
  const chip = (val, label, on, count) => `<button class="chip" data-val="${esc(val)}" aria-pressed="${on}">${on ? icon("check") : ""}${esc(label)}${count != null ? ` <span class="c">${count}</span>` : ""}</button>`;
  function videoRow(r) {
    const cls = { bench: "good", personal: "info", ai_draft: "warn" }[r.state] || "";
    const who = r.state === "bench" ? `검수 ${esc(r.annotator)} · 구간 ${r.segments}` : r.personal.length ? `라벨 ${esc(r.personal.join(", "))}` : "";
    return `<a class="row" href="${gitlab(r.path.replace(/\/[^/]+$/, "/"))}" target="_blank" rel="noopener">
      <span class="avatar">${esc(r.dish.slice(0, 1))}</span>
      <span><span class="t">${esc(r.dish)} <span class="soft">${esc(r.owner)}</span></span><span class="s">${mmss(r.duration_s)} · ${esc(r.size)} · ${fmt(r.fps)}fps${who ? ` · ${who}` : ""}</span></span>
      <span class="meta"><span class="badge ${cls}">${esc(STATE[r.state].ko)}</span><span class="mono">${esc(r.oid)}</span></span>
      <span class="go">${icon("open")}</span></a>`;
  }
  function bindData() {
    main.querySelectorAll("[data-filter] .chip").forEach((b) => b.addEventListener("click", () => {
      dataUI[b.parentElement.dataset.filter] = b.dataset.val; dataUI.shown = 30; render();
    }));
    const more = $("[data-more]", main);
    if (more) more.addEventListener("click", () => { dataUI.shown += 60; render(true); });
    cleanup.push(window.LabelingView.bind(() => { if (route().page === "data") render(true); }));
  }

  // ---------- 3. 실험 기록 ----------
  const expUI = { family: "", q: "" };
  function pageExperiments() {
    const ex = D.experiments;
    const fam = {};
    ex.forEach((e) => { fam[e.family] = fam[e.family] || { ko: e.family_ko, n: 0 }; fam[e.family].n++; });
    const fams = Object.entries(fam).sort((a, b) => b[1].n - a[1].n);
    const big = fams.slice(0, 3);
    const q = expUI.q.trim().toLowerCase();
    const rows = ex.filter((e) => (!expUI.family || e.family === expUI.family) &&
      (!q || (e.title + " " + e.id + " " + (e.jira || "") + " " + e.notes).toLowerCase().includes(q)));
    return `<div class="page">
      ${hero("experiments", `실험 ${ex.length}개.`, "질문 하나에 폴더 하나.", `<span class="mono">experiments/index.csv</span>와 실험 폴더의 README를 읽었습니다. 색인에 아직 없는 폴더는 '색인 미등록'으로 표시합니다.`)}
      <div class="tiles">${big.map(([k, f]) => `<button class="tile ${expUI.family === k ? "selected" : ""}" data-fam="${esc(k)}" aria-pressed="${expUI.family === k}">
          <span class="tile-icon">${icon(k === "boundary_detection" ? "flag" : k === "frame_sampling" ? "tune" : "data")}</span>
          <span class="tile-foot"><span class="tile-label">${esc(f.ko)}</span><span class="tile-num">${f.n}</span></span></button>`).join("")}</div>
      <section class="section">
        <div class="filters">
          <label class="search">${icon("search")}<input type="search" id="exp-q" placeholder="제목, 폴더, Jira 키로 찾기" value="${esc(expUI.q)}" aria-label="실험 찾기"></label>
          <div class="chips" data-exp-fam>${chip("", "전체", !expUI.family, ex.length)}${fams.map(([k, f]) => chip(k, f.ko, expUI.family === k, f.n)).join("")}</div>
        </div>
        <div class="rows" id="exp-rows">${rows.map(expRow).join("") || `<p class="empty">찾는 실험이 없어요.</p>`}</div>
      </section>
    </div>`;
  }
  function bindExperiments() {
    const setFam = (f) => { expUI.family = expUI.family === f && f ? "" : f; render(true); };
    main.querySelectorAll("[data-fam]").forEach((b) => b.addEventListener("click", () => setFam(b.dataset.fam)));
    main.querySelectorAll("[data-exp-fam] .chip").forEach((b) => b.addEventListener("click", () => setFam(b.dataset.val)));
    const q = $("#exp-q", main);
    q.addEventListener("input", () => {
      expUI.q = q.value;
      const pos = q.selectionStart;
      render(true);
      const nq = $("#exp-q", main); nq.focus(); nq.setSelectionRange(pos, pos);
    });
  }

  // ---------- 읽기 화면 ----------
  function resolve(base, href) {
    if (/^(https?:|mailto:)/.test(href)) return href;
    // 글 안 #앵커는 이 화면의 길 찾기(#/...)와 겹치므로 GitLab 원문의 해당 위치로 보낸다.
    if (href.startsWith("#")) return gitlab(base) + href;
    const parts = base.split("/").slice(0, -1);
    href.split("#")[0].split("/").forEach((p) => { if (p === "..") parts.pop(); else if (p && p !== ".") parts.push(p); });
    return gitlab(parts.join("/"));
  }
  function inline(s, base) {
    const codes = [];
    s = esc(s).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
    s = s.replace(/!\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g, (_, alt, src) => `<a href="${esc(resolve(base, src.replace(/&amp;/g, "&")))}" target="_blank" rel="noopener">[그림: ${alt || "GitLab에서 보기"}]</a>`);
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)[^)]*\)/g, (_, t, h) => {
      const url = resolve(base, h.replace(/&amp;/g, "&"));
      return `<a href="${esc(url)}" target="_blank" rel="noopener">${t}</a>`;
    });
    s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>");
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[i]}</code>`);
  }
  function markdown(text, base) {
    const lines = text.replace(/\r/g, "").split("\n");
    const out = [], heads = [];
    let i = 0, para = [];
    const flush = () => { if (para.length) { out.push(`<p>${inline(para.join(" "), base)}</p>`); para = []; } };
    while (i < lines.length) {
      const l = lines[i];
      let m;
      if (/^\s*```/.test(l)) {
        flush(); const buf = []; i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
        out.push(`<pre><code>${esc(buf.join("\n"))}</code></pre>`); i++; continue;
      }
      if ((m = /^(#{1,4})\s+(.*)$/.exec(l))) {
        flush(); const lv = m[1].length, id = `h-${heads.length}`;
        if (lv === 2) heads.push({ id, text: m[2].replace(/[`*]/g, "") });
        out.push(`<h${lv}${lv === 2 ? ` id="${id}"` : ""}>${inline(m[2], base)}</h${lv}>`); i++; continue;
      }
      if (/^\s*\|.*\|\s*$/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
        flush();
        const cells = (row) => row.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => inline(c.trim().replace(/\\\|/g, "|"), base));
        const head = cells(l); i += 2; const body = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) body.push(cells(lines[i++]));
        out.push(`<div class="table-wrap"><table><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
        continue;
      }
      if (/^\s*([-*+]|\d+[.)])\s+/.test(l)) {
        flush(); const ordered = /^\s*\d/.test(l); const items = [];
        while (i < lines.length && (/^\s*([-*+]|\d+[.)])\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
          const x = lines[i];
          const mm = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(x);
          if (mm) items.push({ lv: mm[1].length >= 2 ? 1 : 0, t: mm[3] }); else items[items.length - 1].t += " " + x.trim();
          i++;
        }
        const tag = ordered ? "ol" : "ul";
        out.push(`<${tag}>${items.map((it) => `<li${it.lv ? ' class="lv1"' : ""}>${inline(it.t.replace(/^\[( |x)\]\s*/i, (_, c) => (c === " " ? "☐ " : "☑ ")), base)}</li>`).join("")}</${tag}>`);
        continue;
      }
      if (/^>\s?/.test(l)) {
        flush(); const buf = [];
        while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ""));
        out.push(`<blockquote>${inline(buf.join(" "), base)}</blockquote>`); continue;
      }
      if (/^\s*(-{3,}|\*{3,})\s*$/.test(l)) { flush(); out.push("<hr>"); i++; continue; }
      if (/^\s*<!--/.test(l)) { while (i < lines.length && !/-->/.test(lines[i])) i++; i++; continue; }
      if (!l.trim()) { flush(); i++; continue; }
      para.push(l.trim()); i++;
    }
    flush();
    return { html: out.join("\n"), heads };
  }

  function pageRead(id, which) {
    const e = D.experiments.find((x) => x.id === id);
    if (!e) return `<div class="page">${hero("experiments", "찾는 실험이 없어요.", "목록에서 다시 골라 주세요.", "")}<p><a class="btn" href="#/experiments">실험 기록으로</a></p></div>`;
    const docs = [["readme", "README", e.readme], ["report", "보고서", e.report]].filter((d) => d[2]);
    const cur = docs.find((d) => d[0] === which) || docs[0];
    const md = cur ? markdown(cur[2].text, cur[2].path) : { html: `<p class="muted">README가 없는 폴더입니다.</p>`, heads: [] };
    const toc = md.heads.length ? md.heads : [{ id: "top", text: "처음" }];
    return `<div class="page"><div class="reader">
      <aside class="reader-toc" id="reader-toc">
        <button class="btn text toc-toggle" id="toc-toggle" aria-expanded="false">${icon("menu")} 이 글의 목차</button>
        <p class="rail-caption">이 글의 목차</p>
        <nav class="toc-list">${toc.map((h, n) => `<a class="toc-link" href="#${h.id}" data-target="${h.id}"><span class="n">${String(n + 1).padStart(2, "0")}</span>${esc(h.text)}</a>`).join("")}</nav>
        <p class="step-count" id="toc-count">1 / ${toc.length}</p>
      </aside>
      <article id="top">
        <nav class="crumb" aria-label="위치"><a href="#/experiments">실험 기록</a>${icon("chevron")}<a href="#/experiments" data-crumb-fam="${esc(e.family)}">${esc(e.family_ko)}</a></nav>
        <h1 class="article-title">${esc(e.title)}</h1>
        <div class="byline">
          <span class="who"><span class="avatar">${esc((e.jira || "S1").replace("S15P31E109-", "").slice(0, 3))}</span><span>${e.jira ? `<a href="https://ssafy.atlassian.net/browse/${esc(e.jira)}" target="_blank" rel="noopener">${esc(e.jira)}</a>` : "Jira 키 없음"}<br><span class="muted">${esc(e.date || "날짜 없음")} · ${statusBadge(e)}</span></span></span>
          <span class="actions">
            <a class="btn outlined" href="${cur ? gitlab(cur[2].path) : gitlab(e.path)}" target="_blank" rel="noopener">${icon("open")} GitLab 원문</a>
            <button class="btn tonal" id="copy-link">${icon("link")} 링크 복사</button>
          </span>
        </div>
        ${docs.length > 1 ? `<div class="doc-tabs segmented" role="radiogroup" aria-label="문서 고르기">${docs.map((d) => `<button role="radio" aria-checked="${d === cur}" data-doc="${d[0]}">${d[1]}</button>`).join("")}</div>` : ""}
        <div class="prose">${md.html}</div>
        ${cur && cur[2].cut ? `<div class="note cut-note">${icon("article")}<span>글이 길어 앞 ${fmt(90000)}자만 보여 줍니다(전체 ${fmt(cur[2].chars)}자). 나머지는 GitLab 원문에서 읽어 주세요.</span></div>` : ""}
      </article></div></div>`;
  }
  function bindRead(id) {
    $("#copy-link", main).addEventListener("click", () => copy(location.href, "이 글의 링크를 복사했어요"));
    main.querySelectorAll("[data-doc]").forEach((b) => b.addEventListener("click", () => { location.hash = `#/read/${encodeURIComponent(id)}/${b.dataset.doc}`; }));
    const cf = $("[data-crumb-fam]", main);
    if (cf) cf.addEventListener("click", () => { expUI.family = cf.dataset.crumbFam; });
    bindToc();
  }
  function bindToc() {
    const toc = $("#reader-toc", main), tg = $("#toc-toggle", main);
    tg.addEventListener("click", () => { const o = toc.classList.toggle("open"); tg.setAttribute("aria-expanded", o); });
    const links = [...main.querySelectorAll(".toc-link")];
    links.forEach((a) => a.addEventListener("click", (ev) => {
      ev.preventDefault();
      const t = document.getElementById(a.dataset.target);
      if (t) t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
      toc.classList.remove("open");
    }));
    const heads = links.map((a) => document.getElementById(a.dataset.target)).filter(Boolean);
    const mark = () => {
      let k = 0;
      heads.forEach((h, n) => { if (h.getBoundingClientRect().top < 140) k = n; });
      links.forEach((a, n) => a.classList.toggle("on", n === k));
      $("#toc-count", main).textContent = `${k + 1} / ${links.length}`;
    };
    mark();
    window.addEventListener("scroll", mark, { passive: true });
    cleanup.push(() => window.removeEventListener("scroll", mark));
  }

  // ---------- 방법론 글 (구글 블로그 형) ----------
  function pageStory() {
    const S = window.METHOD_STORY;
    const tmp = document.createElement("div"); tmp.innerHTML = S.html;
    const heads = [...tmp.querySelectorAll("h2")].map((h, n) => { h.id = `h-${n}`; return { id: h.id, text: h.textContent }; });
    // 시안 E(좌우 나눔): 왼쪽은 제목·요약·작성자·목차가 고정, 오른쪽만 스크롤
    return `<div class="page story"><div class="story-split">
      <aside class="story-side reader-toc" id="reader-toc">
        <nav class="crumb" aria-label="위치"><a href="#/">개요</a>${icon("chevron")}<a href="#/story">방법론</a></nav>
        <h1 class="article-title">${esc(S.title)}</h1>
        <p class="story-deck">${esc(S.deck)}</p>
        <div class="byline">
          <span class="who"><span class="avatar">R</span><span>${esc(S.by)}<br><span class="muted">${esc(S.date)} · 읽는 시간 약 ${S.readMin}분</span></span></span>
          <span class="actions"><button class="btn tonal" id="copy-link">${icon("link")} 링크 복사</button></span>
        </div>
        <button class="btn text toc-toggle" id="toc-toggle" aria-expanded="false">${icon("menu")} 이 글의 목차</button>
        <p class="rail-caption">이 글의 목차</p>
        <nav class="toc-list">${heads.map((h, n) => `<a class="toc-link" href="#${h.id}" data-target="${h.id}"><span class="n">${String(n + 1).padStart(2, "0")}</span>${esc(h.text)}</a>`).join("")}</nav>
        <p class="step-count" id="toc-count">1 / ${heads.length}</p>
      </aside>
      <div class="story-main">
        <div class="story-hero">${S.hero}</div>
        <article class="prose">${tmp.innerHTML}</article>
      </div></div></div>`;
  }
  function bindStory() {
    $("#copy-link", main).addEventListener("click", () => copy(location.href, "이 글의 링크를 복사했어요"));
    bindToc();
    bindFigures();
  }
  // 팀 SVG 규약: data-step 순서대로 재생, data-label을 단추에 표시, flow-line은 재생 중 점선이 흐른다
  function bindFigures() {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    main.querySelectorAll("figure.fig").forEach((fig) => {
      const groups = [...fig.querySelectorAll("[data-step]")];
      if (!groups.length) return;
      const steps = [...new Set(groups.map((g) => +g.dataset.step))].sort((a, b) => a - b);
      const label = (n) => (groups.find((g) => +g.dataset.step === n) || {}).dataset.label || `${n}단계`;
      const ctrl = document.createElement("div");
      ctrl.className = "fig-ctrl";
      ctrl.innerHTML = `<button class="btn tonal fig-play">${icon("refresh")} 단계별로 보기</button>` +
        steps.map((n) => `<button class="chip fig-step" data-n="${n}" aria-pressed="false"><span class="c">${n}</span>${esc(label(n))}</button>`).join("");
      fig.insertBefore(ctrl, fig.querySelector("figcaption"));
      let timer = null;
      const show = (n) => {
        fig.classList.toggle("stepping", n != null);
        groups.forEach((g) => { const k = +g.dataset.step; g.classList.toggle("on", n != null && k <= n); g.classList.toggle("now", k === n); });
        ctrl.querySelectorAll(".fig-step").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.n === n)));
      };
      const stop = () => { clearInterval(timer); timer = null; };
      ctrl.querySelectorAll(".fig-step").forEach((b) => b.addEventListener("click", () => { stop(); show(+b.dataset.n); }));
      ctrl.querySelector(".fig-play").addEventListener("click", () => {
        stop();
        if (still) return show(steps[steps.length - 1]);
        let i = 0; show(steps[0]);
        timer = setInterval(() => { i++; if (i >= steps.length) { stop(); setTimeout(() => show(null), 1400); return; } show(steps[i]); }, 1300);
      });
      cleanup.push(stop);
    });
  }

  // ---------- 6. 서버 상태 ----------
  const CHECKS = [
    { name: "요리 기록 앱 화면", path: "/app/", ok: [200], who: "이예승" },
    { name: "로그인 서비스", path: "/api/auth/healthz", ok: [200], who: "진미리" },
    { name: "요리 앱 API (로그인 필요)", path: "/api/app/v1/me", ok: [401], who: "이예승", note: "401이면 살아 있고 로그인을 요구하는 정상 상태" },
    { name: "요청 API 상태", path: "/api/healthz", ok: [200], who: "장효준" },
    { name: "요청 API (로그인 필요)", path: "/api/v1/capabilities", ok: [401, 200], who: "장효준" },
    { name: "개인정보처리방침", path: "/legal/privacy", ok: [200], who: "진미리" },
  ];
  const checkState = { results: {}, at: null, busy: false };
  const onServer = () => /(^|\.)k15e109\.p\.ssafy\.io$/.test(location.hostname);
  async function runChecks() {
    if (checkState.busy) return;
    checkState.busy = true; render(true);
    await Promise.all(CHECKS.map(async (c) => {
      const t0 = performance.now();
      try {
        const res = await fetch(c.path, { method: "GET", cache: "no-store", redirect: "manual", credentials: "same-origin" });
        checkState.results[c.path] = { code: res.status || (res.type === "opaqueredirect" ? 30 : 0), ms: Math.round(performance.now() - t0) };
      } catch (e) {
        checkState.results[c.path] = { code: 0, ms: Math.round(performance.now() - t0), err: "연결 실패" };
      }
    }));
    checkState.at = new Date().toISOString(); checkState.busy = false;
    if (route().page === "server") render(true);
  }
  function pageServer() {
    const res = checkState.results;
    const okCount = CHECKS.filter((c) => res[c.path] && c.ok.includes(res[c.path].code)).length;
    return `<div class="page">
      ${hero("server", "서버 상태.", checkState.at ? `${CHECKS.length}개 중 ${okCount}개 정상.` : "이 화면이 직접 확인합니다.", `k15e109.p.ssafy.io의 공개 경로에 GET을 보내 응답 코드와 걸린 시간만 봅니다. 응답 본문은 읽지 않고 서버 설정도 바꾸지 않습니다. 담당은 <a href="${gitlab("infra/network/README.md")}" target="_blank" rel="noopener">서버 네트워크 문서</a> 기준입니다.`)}
      ${onServer() ? "" : `<div class="note">${icon("server")}<span>지금은 팀 서버가 아닌 곳(${esc(location.host)})에서 열려 있어, 아래 확인은 이 주소로 갑니다. 실제 서버 상태는 배포된 /admin/에서 보세요.</span></div>`}
      <section class="section" style="margin-top:40px">
        <div class="section-head"><div><h2>지표</h2><p>팀 서버 수집기(<span class="mono">tools/server_monitor</span>)가 30초마다 모은 실제 값입니다. 이 화면은 15초마다 다시 읽고, 못 읽은 칸에는 수집 실패와 이유를 적습니다.</p></div>
          <div class="segmented" role="radiogroup" aria-label="지표 보기" id="server-view">${[["glance", "한눈에"], ["detail", "자세히"]].map(([v, l]) => `<button role="radio" aria-checked="${serverView() === v}" data-v="${v}">${l}</button>`).join("")}</div></div>
        <div id="server-metrics"></div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>공개 경로</h2><p>${checkState.at ? `${esc(kst(checkState.at))}에 확인` : "아직 확인 전"}</p></div><button class="btn tonal" id="recheck" ${checkState.busy ? "disabled" : ""}>${icon("refresh")} ${checkState.busy ? "확인 중" : "다시 확인"}</button></div>
        <div class="rows">${CHECKS.map((c) => {
          const r = res[c.path];
          const good = r && c.ok.includes(r.code);
          const cls = !r ? "wait" : good ? "good" : "bad";
          const label = !r ? "확인 전" : good ? "정상" : r.code === 502 ? "서비스 꺼짐(502)" : r.code === 0 ? "연결 실패" : `예상과 다름(${r.code})`;
          return `<div class="row static check-row"><span class="avatar ${cls}">${icon(good ? "check" : !r ? "refresh" : "close")}</span>
            <span><span class="t">${esc(c.name)} <span class="soft mono" style="font-size:14px">${esc(c.path)}</span></span><span class="s">기대 ${c.ok.join(" 또는 ")} · 담당 ${esc(c.who)}${c.note ? ` · ${esc(c.note)}` : ""}</span></span>
            <span class="meta"><span class="badge ${!r ? "" : good ? "good" : "bad"}">${label}</span>${r ? `<span class="mono">${r.code || "–"} · ${r.ms}ms</span>` : ""}</span></div>`;
        }).join("")}</div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>이 대시보드</h2></div></div>
        <div class="card"><dl class="kv">
          <dt>배포 위치</dt><dd><span class="mono">/var/www/admin_dashboard/</span> → <span class="mono">/admin/</span> (Nginx 비밀번호)</dd>
          <dt>데이터</dt><dd>${esc(kst(D.generated_at))} · 커밋 <span class="mono">${esc(D.commit)}</span>에서 <span class="mono">build_data.py</span>로 생성</dd>
          <dt>모델 호출</dt><dd>없음</dd>
          <dt>소스</dt><dd><a href="${gitlab("tools/admin_dashboard/README.md")}" target="_blank" rel="noopener">tools/admin_dashboard</a></dd>
        </dl></div>
      </section>
    </div>`;
  }
  // 지표 보기: '한눈에'는 위젯 에셋(지금 상태 판단), '자세히'는 축이 있는 24시간 그래프(원인 찾기). 고른 것은 이 브라우저에 기억
  const serverView = () => (store.get("admin-server-view", "glance") === "detail" ? "detail" : "glance");
  function bindServer() {
    $("#recheck", main).addEventListener("click", runChecks);
    main.querySelectorAll("#server-view [data-v]").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.v === serverView()) return;
      store.set("admin-server-view", b.dataset.v); render(true);
      const again = main.querySelector(`#server-view [data-v="${b.dataset.v}"]`); if (again) again.focus();
    }));
    cleanup.push(window.ServerBento.mount(main.querySelector("#server-metrics"), serverView()));
    if (!checkState.at && !checkState.busy) runChecks();
  }

  // ---------- 8. 작업 상황(jobs_view.js): 상황판 + 작업 관리자, live/state.json을 10초마다 다시 읽음 ----------
  function pageJobs() {
    return `<div class="page">
      ${hero("jobs", "작업 상황.", "무엇을 왜, 어디서 돌리는지.", "위는 지금 목표와 합격선, 세션별 진행입니다. 아래는 PC와 팀 서버에서 실제로 CPU·GPU를 쓰는 작업입니다. 값은 <span class=\"mono\">tools/job_monitor</span>가 모읍니다.")}
      ${window.JobsView.html()}
    </div>`;
  }
  function bindJobs() { cleanup.push(window.JobsView.bind(main, () => { if (route().page === "jobs") render(true); })); }

  // ---------- 모델 개선: 그림은 flow_diagram.js, 내용과 구현 상태는 improvement_loop.js ----------
  function pageLoop() {
    const L = window.IMPROVEMENT_LOOP, spec = L.diagram;
    const count = (k) => spec.steps.filter((s) => s.state === k).length;
    const columns = matchMedia("(max-width: 720px)").matches ? 1 : 3;
    const rows = spec.steps.map((s, i) => {
      const d = L.details[i];
      return `<li><span class="n">${i + 1}</span><span class="t">${esc(s.title)}</span><span class="badge ${{ have: "good", part: "warn" }[s.state] || ""}">${esc(spec.states[s.state])}</span>
        <p>${esc(d.does)}</p><p class="lp-eg">설명용 예시: ${esc(d.example)}</p><p class="lp-now"><b>지금 상태</b> ${esc(d.now)}${d.path ? ` <a class="mono" href="${gitlab(d.path)}" target="_blank" rel="noopener">코드 보기</a>` : ""}</p></li>`;
    }).join("");
    return `<div class="page">
      ${hero("loop", "서버가 모델을 고치는 과정.", "사람이 승인해야 적용합니다.", `프로젝트가 끝나도 배포된 서버가 사용자의 수정 내용을 모아 AI를 고쳐 나가게 하려는 설계입니다. 지금은 아직 한 바퀴도 돌 수 없습니다. 9단계 가운데 동작하는 단계는 ${count("have")}개, 일부만 만들어진 단계는 ${count("part")}개, 아직 없는 단계는 ${count("none")}개입니다. 가장 먼저 풀어야 할 곳은 2번입니다.`)}
      <section class="section">
        <figure class="fig" id="improve-fig">${window.FlowDiagram.svg(spec, columns)}
          <figcaption class="fig-cap">실선 상자는 코드가 일부라도 있는 단계, 점선 상자는 계획만 있는 단계입니다. 파란 글씨는 사람이 맡는 일입니다. 과정은 Claude와 Codex가 토론해 낸 안이고 팀이 확정하지 않았습니다. 각 단계의 상태는 ${esc(L.checked_at)}에 master <span class="mono">${esc(L.checked_commit)}</span> 코드를 읽어 표시했습니다.</figcaption></figure>
      </section>
      <section class="section"><div class="section-head"><div><h2>정해진 것</h2></div></div>
        <dl class="lp-open"><dt style="margin-top:0">${esc(L.decided.title)}</dt><dd>${esc(L.decided.text)}</dd></dl></section>
      <section class="section"><div class="section-head"><div><h2>각 단계가 하는 일</h2><p>예시는 흐름을 설명하려고 만든 것이고 실제 기록이 아닙니다. 지금 상태는 코드에서 확인한 내용입니다.</p></div></div><ol class="lp-steps">${rows}</ol></section>
      <section class="section"><div class="section-head"><div><h2>어떤 방법부터 쓰나</h2><p>비용이 적고 되돌리기 쉬운 방법부터 시도합니다.</p></div></div>
        <ol class="lp-order">${L.order.map((o, i) => `<li><b>${i + 1}. ${esc(o.title)}</b><span>${esc(o.text)}</span></li>`).join("")}</ol></section>
      <section class="section"><div class="section-head"><div><h2>언제 멈추나</h2><p>토론에서 나온 제안이며 아직 승인된 기준이 아닙니다.</p></div></div>
        <ul class="lp-plain">${L.stops.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></section>
      <section class="section"><div class="section-head"><div><h2>아직 정하지 못한 것</h2></div></div>
        <dl class="lp-open">${L.open.map((o) => `<dt>${esc(o.title)}</dt><dd>${esc(o.text)}</dd>`).join("")}</dl></section>
    </div>`;
  }

  // ---------- 길 찾기 ----------
  let cleanup = [];
  function route() {
    const h = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
    const [path, query] = h.split("?");
    const parts = path.split("/");
    if (parts[0] === "read") return { page: "read", id: parts[1], doc: parts[2], nav: "experiments" };
    // 예전 「방법 평가」 주소(#/methods)는 방법론 글로 보낸다(2026-11-10에 한 글로 합침)
    if (parts[0] === "methods") parts[0] = "story";
    const page = PAGES.some((p) => p.id === parts[0]) ? parts[0] : "";
    return { page, query, nav: page };
  }
  function render(keepScroll) {
    cleanup.forEach((f) => f()); cleanup = [];
    const r = route();
    const y = scrollY;
    const html = {
      "": pageHome, data: pageData, experiments: pageExperiments, server: pageServer, jobs: pageJobs, loop: pageLoop, claims: pageClaims, tree: pageTree, feedback: pageFeedback, errors: pageErrors, recruitment: pageRecruitment, rewards: pageRewards, stats: pageStats,
      read: () => pageRead(r.id, r.doc), story: pageStory,
    }[r.page]();
    main.innerHTML = html;
    if (keepScroll) { main.querySelector(".page").style.animation = "none"; scrollTo(0, y); }
    ({ "": bindHome, data: bindData, experiments: bindExperiments, server: bindServer, jobs: bindJobs, loop: bindFigures, claims: bindClaims, tree: bindTree, story: bindStory, read: () => bindRead(r.id), feedback: bindFeedback, errors: bindErrors, recruitment: bindRecruitment, rewards: bindRewards, stats: bindStats }[r.page] || (() => {}))();
    document.querySelectorAll(".rail-item").forEach((a) => (a.dataset.page === r.nav ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
    const pageName = r.page === "read" ? (D.experiments.find((e) => e.id === r.id) || {}).title || "실험" : PAGES[navIndex(r.nav)].label;
    document.title = `${pageName} · 로보터블 관리자`;
  }
  let lastPage = null;
  window.addEventListener("hashchange", () => {
    const r = route(), key = r.page + "/" + (r.id || "") + "/" + (r.doc || "");
    const same = key === lastPage; lastPage = key;
    if (same) return render(true);
    render(false); scrollTo(0, 0); main.focus({ preventScroll: true }); closeFly();
    // 세부 메뉴로 다른 화면의 절을 골랐으면, 새 화면을 그리고 맨 위로 올린 다음에 그 절로 내려간다
    if (pendingAct) { const f = pendingAct; pendingAct = null; setTimeout(() => f(true), 0); }
  });

  // ---------- 왼쪽 레일 + 세부 메뉴 ----------
  // 세부 메뉴 항목: h = 그 화면의 절 제목(같은 글자의 h2로 이동), fam = 실험 주제 거르기, go = 다른 화면
  const storyHeads = (window.METHOD_STORY.html.match(/<h2>[\s\S]*?<\/h2>/g) || []).map((x) => x.replace(/<[^>]+>/g, ""));
  const famList = (() => { const m = {}; D.experiments.forEach((e) => { m[e.family] = m[e.family] || { t: e.family_ko, n: 0 }; m[e.family].n++; }); return Object.entries(m).sort((a, b) => b[1].n - a[1].n); })();
  const SUBS = {
    "": [{ t: "처음" }, { t: "지금 상태", h: "지금 상태" }, { t: "자세히 보기", h: "자세히 보기" }],
    story: [{ t: "처음" }].concat(storyHeads.map((h) => ({ t: h, h }))),
    data: [{ t: "처음" }, { t: "오늘 라벨링", h: "오늘 라벨링" }, { t: "라벨 진행", h: "라벨 진행" }, { t: "영상 목록", h: "영상 목록" }],
    experiments: [{ t: "전체", fam: "", n: D.experiments.length }].concat(famList.map(([k, f]) => ({ t: f.t, fam: k, n: f.n }))),
    claims: [{ t: "처음" }, { t: "지금 작업 중", h: "지금 작업 중" }, { t: "활발한 영역", h: "활발한 영역" }, { t: "최근 흐름", h: "최근 흐름" }],
    errors: [{ t: "처음" }, { t: "오류 묶음", h: "오류 묶음" }],
    tree: window.TreeView.subs(),
    server: [{ t: "처음" }, { t: "공개 경로", h: "공개 경로" }, { t: "이 대시보드", h: "이 대시보드" }],
    loop: [{ t: "처음" }, { t: "정해진 것", h: "정해진 것" }, { t: "각 단계가 하는 일", h: "각 단계가 하는 일" }, { t: "어떤 방법부터 쓰나", h: "어떤 방법부터 쓰나" }, { t: "언제 멈추나", h: "언제 멈추나" }, { t: "아직 정하지 못한 것", h: "아직 정하지 못한 것" }],
    feedback: [{ t: "처음" }, { t: "한눈에", h: "한눈에" }, { t: "결과물 종류별", h: "결과물 종류별" }, { t: "문제 유형별", h: "문제 유형별" }, { t: "개별 피드백", h: "개별 피드백" }, { t: "개선으로 이어지는 흐름", h: "개선으로 이어지는 흐름" }],
    recruitment: [{ t: "처음" }, { t: "예약 현황", h: "예약 현황" }, { t: "참여자와 영상", h: "참여자와 영상" }, { t: "우수 피드백 검토", h: "우수 피드백 검토" }],
    rewards: [{ t: "처음" }, { t: "검토할 영상", h: "검토할 영상" }, { t: "보낼 것", h: "보낼 것" }],
    stats: [{ t: "처음" }, { t: "핵심 숫자", h: "핵심 숫자" }, { t: "지금 판독 중", h: "지금 판독 중" }, { t: "최근 처리한 영상", h: "최근 처리한 영상" }, { t: "모델 판 이력", h: "모델 판 이력" }, { t: "숫자 정의", h: "숫자 정의" }],
    jobs: [{ t: "처음" }, { t: "상황판", h: "상황판" }, { t: "작업 관리자", h: "작업 관리자" }, { t: "작업을 등록하려면", h: "작업을 등록하려면" }],
  };
  let pendingAct = null;
  const smooth = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
  function doSub(it, jump) {
    if (it.fam != null) { expUI.family = it.fam; return render(true); }
    const t = it.sel ? main.querySelector(it.sel) : it.h ? [...main.querySelectorAll("h2")].find((x) => x.textContent.trim() === it.h) : null;
    const behavior = jump ? "auto" : smooth();
    if (t) t.scrollIntoView({ behavior, block: "start" }); else scrollTo({ top: 0, behavior });
  }
  const rail = $("#rail"), fly = $("#flyout");
  let flyTimer = null, flyPage = null;
  function openFly(pageId) {
    clearTimeout(flyTimer);
    const items = SUBS[pageId] || [];
    if (!items.length) return;
    flyPage = pageId;
    $("#flyout-title").textContent = PAGES[navIndex(pageId)].label;
    $("#flyout-list").innerHTML = items.map((it, n) =>
      `<button class="fly-item" data-n="${n}">${esc(it.t)}${it.n != null ? `<span class="c">${it.n}</span>` : ""}</button>`).join("");
    markFly();
    fly.classList.add("open"); fly.setAttribute("aria-hidden", "false");
  }
  function closeFly() { clearTimeout(flyTimer); fly.classList.remove("open"); fly.setAttribute("aria-hidden", "true"); }
  const laterClose = () => { clearTimeout(flyTimer); flyTimer = setTimeout(closeFly, 200); };
  // 지금 보고 있는 화면이면, 읽고 있는 절(또는 고른 주제)을 굵게 표시
  function markFly() {
    if (!fly.classList.contains("open") && flyPage == null) return;
    const items = SUBS[flyPage] || [], here = route().nav === flyPage && route().page !== "read";
    let k = -1;
    if (here && flyPage === "experiments") k = items.findIndex((it) => it.fam === expUI.family);
    else if (here) items.forEach((it, n) => {
      const t = it.sel ? main.querySelector(it.sel) : it.h ? [...main.querySelectorAll("h2")].find((x) => x.textContent.trim() === it.h) : null;
      if (n === 0 && !it.h && !it.go && !it.sel) k = 0;
      if (t && t.getBoundingClientRect().top < 200) k = n;
    });
    $("#flyout-list").querySelectorAll(".fly-item").forEach((b, n) => b.classList.toggle("on", n === k));
  }
  window.addEventListener("scroll", () => { if (fly.classList.contains("open")) markFly(); }, { passive: true });
  rail.querySelectorAll(".rail-item").forEach((a) => {
    a.addEventListener("mouseenter", () => openFly(a.dataset.page));
    a.addEventListener("focus", () => openFly(a.dataset.page));
  });
  rail.addEventListener("mouseleave", laterClose);
  fly.addEventListener("mouseenter", () => clearTimeout(flyTimer));
  fly.addEventListener("mouseleave", laterClose);
  fly.addEventListener("focusout", (e) => { if (!fly.contains(e.relatedTarget) && !rail.contains(e.relatedTarget)) closeFly(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeFly(); });
  $("#flyout-list").addEventListener("click", (e) => {
    const b = e.target.closest(".fly-item");
    if (!b) return;
    const it = SUBS[flyPage][+b.dataset.n];
    closeFly();
    if (it.go != null) { location.hash = `#/${it.go}`; return; }
    if (route().nav === flyPage && route().page !== "read") return doSub(it);
    pendingAct = (jump) => doSub(it, jump);
    location.hash = `#/${flyPage}`;
  });
  const themeBtns = document.querySelectorAll("[data-theme-choice]");
  const setTheme = (c) => {
    if (c === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", c);
    themeBtns.forEach((b) => b.setAttribute("aria-checked", b.dataset.themeChoice === c));
    try { localStorage.setItem("admin-theme", c); } catch (e) { /* 저장 못 해도 이번 화면에는 적용 */ }
  };
  let theme = "auto"; try { theme = localStorage.getItem("admin-theme") || "auto"; } catch (e) { /* 자동 */ }
  setTheme(theme);
  themeBtns.forEach((b) => b.addEventListener("click", () => setTheme(b.dataset.themeChoice)));

  const r0 = route(); lastPage = r0.page + "/" + (r0.id || "") + "/" + (r0.doc || "");
  render(false);
})();
