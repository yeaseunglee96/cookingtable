/* 개요 화면(S15P31E109-831, 2026-11-16 개편 · 833 기술 블로그 글 형식): 모집·QA·발표 주간에 "서비스가 지금 실제로 돌아가는지"를 한 장으로 읽는다.
   - 맨 위 글: tools/brief_monitor/write_brief.py가 4시간마다 Claude Sonnet 5.5로 쓴 live/brief.json. 근거 숫자를 함께 보인다.
   - 숫자: 운영 통계 수집기(live/stats.json, 5초마다)·업로드 수집기(live/uploads.json)·작업 관리자(live/state.json)를 그대로 읽는다.
   이전 개요(Runpod 비용·선점·영역별 커밋, live/overview.json)는 수집하던 PC가 꺼져 11/9 이후 멈춰 더 읽지 않는다. 조작 기능은 넣지 않는다. */
(function () {
  "use strict";
  const POLL_MS = 10000;
  const STALE_MIN = 15; // 수집기는 5초~1분마다 쓴다. 15분이면 멈췄다고 본다
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n == null ? "–" : Number(n).toLocaleString("ko-KR"));
  const span = (s) => { s = Math.max(0, s | 0); const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60); return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : m ? `${m}분` : `${s}초`; };
  const ago = (iso) => (iso ? `${span((Date.now() - new Date(iso)) / 1000)} 전` : "–");
  const kst = (iso) => (iso ? new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "–");
  const ageMin = (iso) => (iso ? (Date.now() - new Date(iso)) / 60000 : Infinity);

  const FILES = { brief: "brief.json", stats: "stats.json", uploads: "uploads.json", state: "state.json" };
  let last = { at: 0 };
  Object.keys(FILES).forEach((k) => { last[k] = { data: null, err: null }; });

  function headline() {
    const s = last.stats.data;
    if (!s) return { title: "운영 현황.", soft: last.stats.err ? "값을 읽지 못했습니다." : "불러오는 중입니다." };
    const p = s.participants || {}, v = s.videos || {};
    return { title: `영상 ${fmt(v.ok)}편 처리.`, soft: `참여 ${fmt(p.registered)}명 · 예약 ${fmt(p.planned_videos)}/${fmt(p.capacity)}편` };
  }

  // ── 글(S15P31E109-833): LY 기술 블로그처럼 제목 → 날짜·작성 → 리드 → 소제목마다 짧은 문단 + 그림.
  //    그림은 글을 쓸 때의 숫자(brief.facts)로 그려 글과 숫자가 어긋나지 않는다. 지금 값은 아래 "지금 상태"에.
  const pct = (a, b) => (b ? Math.max(0, Math.min(1, a / b)) : 0);
  const RING = '<svg class="pk-ring" viewBox="0 0 44 44" aria-hidden="true"><circle class="pk-ring-track" pathLength="100"/><circle class="pk-ring-fill" pathLength="100"/></svg>';
  const FIG = {
    recruit(f) {
      const m = f["모집"]; if (!m) return "";
      const v = pct(m["예약된_영상_수"], m["모집_정원_영상_수"]);
      return `<div class="ov-fig-nums"><div><b>${fmt(m["참여_신청자_수"])}</b><span>참여 신청자(명)</span></div><div><b>${fmt(m["예약된_영상_수"])}<small> / ${fmt(m["모집_정원_영상_수"])}</small></b><span>예약 영상 / 정원(편)</span></div><div><b>D-${fmt(f["마감까지_남은_날"])}</b><span>마감 ${esc(f["모집_마감일"] || "")} 23:59</span></div></div>
        <div class="pk-bar" role="progressbar" aria-label="정원 대비 예약" aria-valuenow="${Math.round(v * 100)}" style="--v:${v}"><i></i></div>
        <div class="pk-foot"><span>0</span><span>정원 ${fmt(m["모집_정원_영상_수"])}편의 ${Math.round(v * 100)}%</span><span>${fmt(m["모집_정원_영상_수"])}</span></div>`;
    },
    flow(f) {
      const a = f["AI_판독"], r = f["사람_확인"]; if (!a) return "";
      const st = (n, t, s) => `<li><b>${n}</b><span class="t">${t}</span><span class="s">${s}</span></li>`;
      return `<ol class="ov-fig-flow">
        ${st(fmt(f["최근_24시간_업로드_완료_수"]), "업로드 완료", `최근 24시간 · 시도 ${fmt(f["최근_24시간_업로드_시도_수"])}건`)}
        ${st(fmt(a["판독_끝난_영상_수"]), "AI 판독 끝(편)", `총 ${fmt(a["판독_끝난_영상_총_분"])}분${a["판독_실패_영상_수"] ? ` · 실패 ${fmt(a["판독_실패_영상_수"])}` : ""}`)}
        ${st(fmt(a["나눈_구간_수"]), "나눈 구간(개)", "요리 단계 단위")}
        ${st(fmt(r && r["사람이_확인을_마친_영상_수"]), "사람 확인(편)", `고친 곳 ${fmt(r && r["고친_곳_수"])}군데`)}</ol>`;
    },
    review(f) {
      const a = f["AI_판독"] || {}, r = f["사람_확인"]; if (!r) return "";
      const done = r["사람이_확인을_마친_영상_수"], all = a["판독_끝난_영상_수"], v = pct(done, all);
      const kinds = Object.entries(f["고친_곳_종류"] || {}), total = kinds.reduce((t, [, n]) => t + n, 0) || 1;
      return `<div class="ov-fig-review"><div class="pk-ringbox" role="progressbar" aria-label="판독 끝난 영상 중 사람이 확인한 영상" style="--v:${v};--pk-size:132px">${RING}<div class="pk-center"><b>${fmt(done)}/${fmt(all)}</b><span>확인한 영상</span></div></div>
        <div class="ov-fig-kinds"><div class="ov-fig-k-head"><span>고친 곳</span><b>${fmt(r["고친_곳_수"])}<small>군데</small></b></div>
          ${kinds.map(([k, n]) => `<div class="ov-fig-k"><span>${esc(k.replace(/_/g, " "))}</span><div class="pk-bar" style="--v:${n / total}"><i></i></div><b>${fmt(n)}</b></div>`).join("")}</div></div>`;
    },
    speed(f) {
      const a = f["AI_판독"]; if (!a || a["영상_1분당_처리_초_중앙값"] == null) return "";
      const sp = a["영상_1분당_처리_초_중앙값"], max = Math.max(60, sp) * 1.1;
      return `<div class="ov-fig-speed">
        <div class="ov-fig-k"><span>영상 길이</span><div class="pk-bar" style="--v:${60 / max};--pk-fill:var(--outline)"><i></i></div><b>60초</b></div>
        <div class="ov-fig-k"><span>판독 시간</span><div class="pk-bar" style="--v:${sp / max}"><i></i></div><b>${fmt(sp)}초</b></div>
        <p class="pk-foot">영상 1분을 판독하는 데 걸린 시간(중앙값). 막대가 길수록 느립니다.</p></div>`;
    },
  };

  function article() {
    const b = last.brief.data, t = b && b.last_try;
    if (!b || !b.text) return `<article class="ov-article"><p class="ov-a-kicker">운영 현황</p><h1>${last.brief.err ? "아직 개요 글이 없습니다." : "불러오는 중입니다."}</h1></article>`;
    const art = b.article || { title: "운영 현황", lede: b.text, sections: [] }, f = b.facts || {};
    const model = b.model === "claude-sonnet-5-5" ? "Claude Sonnet 5.5" : b.model;
    const when = `${esc(f["기준_시각"] || kst(b.written_at))} 기준`;
    const fail = t && !t.ok ? `<p class="ov-a-warn">마지막 작성 시도(${esc(kst(t.tried_at))})는 실패해 이전 글을 그대로 둡니다: ${esc(t.error)}</p>` : "";
    const secs = (art.sections || []).map((x, i) => {
      const fig = FIG[x.figure] ? FIG[x.figure](f) : "";
      return `<section class="ov-a-sec"><h2 id="ov-a-${i}">${esc(x.heading)}</h2><p>${esc(x.body)}</p>${fig ? `<figure class="ov-fig">${fig}<figcaption>그림 ${i + 1}. ${esc(x.heading)} · ${when}</figcaption></figure>` : ""}</section>`;
    }).join("");
    return `<article class="ov-article">
      <p class="ov-a-kicker">운영 현황</p>
      <h1>${esc(art.title)}</h1>
      <div class="ov-a-meta"><span>${esc(kst(b.written_at))}</span><span>${esc(model)} 작성 · ${esc(b.schedule || "4시간마다")}</span></div>
      ${fail}
      <p class="ov-a-lede">${esc(art.lede)}</p>
      ${secs}
      <details class="ov-facts"><summary>이 글의 근거 숫자</summary><p>서버에 쌓이는 숫자만 넣어 AI가 썼습니다. 입력에 없는 숫자가 들어간 글은 자동으로 버립니다.</p><pre>${esc(JSON.stringify(b.facts, null, 1))}</pre></details>
    </article>`;
  }

  function signal(ok, name, text) {
    return `<div class="ov-sig"><span class="ov-dot ${ok === true ? "on" : ok === false ? "bad" : ""}" aria-hidden="true"></span><span class="ov-sig-n">${esc(name)}</span><span class="ov-sig-t">${text}</span></div>`;
  }

  function healthSection() {
    const s = last.stats.data, u = last.uploads.data, st = last.state.data, b = last.brief.data;
    const fresh = (iso) => ageMin(iso) <= STALE_MIN;
    const sv = st && st.server;
    return `<section class="section ov-after"><div class="section-head"><div><h2>지금 상태</h2><p>위 글과 달리 실시간입니다. 각 수집기가 마지막으로 값을 쓴 시각입니다. ${STALE_MIN}분 넘게 멈추면 빨간 점으로 바뀝니다.</p></div><a class="btn text" href="#/server">서버 화면</a></div>
      <div class="ov-sigs">
        ${signal(s ? fresh(s.generated_at) : false, "운영 통계 수집", s ? `${esc(ago(s.generated_at))} 갱신` : esc(last.stats.err || "읽지 못함"))}
        ${signal(u ? fresh(u.generated_at) : false, "업로드 수집", u ? `${esc(ago(u.generated_at))} 갱신` : esc(last.uploads.err || "읽지 못함"))}
        ${signal(sv ? fresh(sv.at) : false, "팀 서버", sv ? `CPU ${fmt(sv.cpu)}% · 메모리 ${fmt(sv.mem_used_gb)}/${fmt(sv.mem_total_gb)}GB` : esc(last.state.err || "읽지 못함"))}
        ${signal(s && (s.videos || {}).last_finished_at ? null : false, "마지막 판독 완료", s && (s.videos || {}).last_finished_at ? `${esc(kst(s.videos.last_finished_at))} (${esc(ago(s.videos.last_finished_at))})` : "기록 없음")}
        ${signal(b ? (b.last_try && b.last_try.ok && ageMin(b.written_at) < 300) : false, "AI 개요 작성", b ? `${b.last_try && b.last_try.ok ? "정상" : "마지막 시도 실패"} · 지금까지 ${fmt(b.calls_total)}번 호출 · 약 $${Number(b.usd_total || 0).toFixed(3)}` : "아직 없음")}
      </div></section>`;
  }

  function linksSection() {
    const l = (href, t, d) => `<a class="ov-link" href="${href}"><span class="t">${t}</span><span class="s">${d}</span></a>`;
    return `<section class="section ov-after"><div class="section-head"><div><h2>자세히 보기</h2></div></div>
      <div class="ov-links">${l("#/stats", "운영 통계", "판독·구간·확인 숫자와 처리 속도")}${l("#/recruitment", "참여 모집", "예약과 영상 처리 현황")}${l("#/errors", "오류 리포트", "앱에서 올라온 오류")}${l("#/feedback", "유저 피드백", "참여자 의견")}${l("#/tree", "실험 나무", "모델을 고르기까지의 실험")}</div></section>`;
  }

  function html() {
    return `${article()}${healthSection()}${linksSection()}`;
  }

  async function loadOne(k) {
    try {
      const r = await fetch(`live/${FILES[k]}?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(`응답 ${r.status}`);
      last[k] = { data: await r.json(), err: null };
    } catch (e) {
      last[k] = { data: last[k].data, err: e.message || "연결 실패" };
    }
  }
  const load = async () => { await Promise.all(Object.keys(FILES).map(loadOne)); last.at = Date.now(); };

  function bind(root, rerender) {
    let alive = true, timer = null;
    const tick = async () => {
      await load(); if (!alive) return;
      const open = root.querySelector(".ov-facts[open]"); // 근거 숫자를 펼쳐 둔 채 다시 그려도 유지
      rerender();
      if (open) { const d = root.querySelector(".ov-facts"); if (d) d.open = true; }
      timer = setTimeout(tick, POLL_MS);
    };
    if (!last.at || Date.now() - last.at >= POLL_MS) tick(); else timer = setTimeout(tick, POLL_MS);
    return () => { alive = false; clearTimeout(timer); };
  }

  window.OverviewView = { html, bind, headline };
})();
