/* 유저 피드백 화면(S15P31E109-536, 2026-11-10). 앱 사용자가 남긴 수정과 평가를 모아, 어떤 결과물의 어디가 잘 안 됐는지 본다.
   값은 live/feedback.json 하나에서만 읽는다(앱 서버의 FeedbackExport가 쓴다). 읽기 전용이고, 이 화면에서 서버에 쓰는 호출은 없다.
   "아직 없음(기능이 서버에 없음)"과 "0건"을 섞지 않는다: 구역마다 state가 absent면 숫자 대신 그 사실을 적는다.
   여기 나오는 것은 사람 검수 정답이 아니다(사용자 한 명의 수정·평가). 화면 글에 그 구분을 남긴다. */
(function () {
  "use strict";
  const POLL_MS = 60000;
  const STALE_S = 3600; // 내보내기는 10분마다 돈다고 본다. 한 시간 넘게 안 바뀌면 멈춘 것으로 알린다
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const n = (v) => Number(v || 0).toLocaleString("ko-KR");
  const span = (s) => { s = Math.max(0, s | 0); const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60); return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : m ? `${m}분` : `${s}초`; };
  const since = (iso) => (Date.now() - new Date(iso)) / 1000;
  const ago = (iso) => (iso ? `${span(since(iso))} 전` : "기록 없음");
  const fmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  const when = (iso) => (iso ? fmt.format(new Date(iso)) : "시각 없음");
  const clock = (s) => { s = Math.round(Number(s) || 0); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const note = (text) => `<div class="note ov-note"><span>${text}</span></div>`;
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");

  // 결과물 종류. 피드백 입력이 있는 것은 지금 「단계 나누기」뿐이다
  const TARGETS = {
    steps: { name: "단계 나누기", what: "영상을 요리 단계로 나누고 이름을 붙인 결과" },
    shorts: { name: "쇼츠", what: "단계를 이어 붙인 짧은 세로 영상" },
    cards: { name: "카드뉴스", what: "단계 사진과 글로 만든 카드 묶음" },
    post: { name: "게시물", what: "블로그·카페·인스타그램에 올리는 글" },
  };
  // 문제 유형. source가 rating이면 사용자가 평가 창에서 직접 고른 이유, edit면 사용자가 고친 내용을 AI 초안과 비교해 읽은 것
  const PROBLEMS = {
    "rating|missing_step": "빠진 단계가 있다",
    "rating|label_wrong": "단계 이름이 틀리다",
    "rating|boundary_wrong": "나눈 위치가 이상하다",
    "rating|boundary_early": "단계가 너무 일찍 끝난다",
    "rating|boundary_late": "단계가 너무 늦게 끝난다",
    "rating|extra_step": "없는 단계가 들어갔다",
    "edit|marked_wrong": "「틀렸어요」로 표시한 단계가 있다",
    "edit|more_steps": "단계를 더 늘렸다 (AI가 빠뜨렸거나 묶었다)",
    "edit|fewer_steps": "단계를 줄였다 (AI가 너무 잘게 나눴거나 없는 단계를 넣었다)",
    "edit|boundary_moved": "나눈 위치를 2초 넘게 옮겼다",
    "edit|label_changed": "단계 이름을 바꿨다",
    "edit|edited": "고쳤지만 무엇을 고쳤는지 모른다 (AI 초안이 저장되지 않음)",
  };
  const SOURCE = { rating: "평가에서 고른 이유", edit: "고친 내용에서 읽음" };
  const problemName = (source, code) => PROBLEMS[`${source}|${code}`] || code;
  const itemSource = (it) => (it.kind === "rating" ? "rating" : "edit");
  const ANALYZER = { "app-placeholder": "앱 임시 나누기 (AI 판독 아님)", "example-split": "예시 나누기", "모름": "기록 없음" };
  const analyzerName = (a) => ANALYZER[a] || (String(a || "").startsWith("read:") ? `AI 판독 (${String(a).slice(5)})` : a || "기록 없음");

  /* 사람의 수정·평가가 개선으로 이어지는 길을 단계별로 점검한 결과(2026-11-10, S15P31E109-536).
     verdict: ok = 동작 확인함, idle = 코드는 있으나 실행 안 됨, none = 없음. live = feedback.json hitl의 어느 값을 옆에 붙일지.
     코드나 배포가 바뀌면 손으로 고친다. 근거는 문장 안에 적는다. */
  const FLOW = {
    checked_at: "2026-11-10",
    steps: [
      { title: "사용자가 고친 단계를 서버에 저장", verdict: "ok", live: "edits",
        text: "앱이 고친 단계를 보내면 서버가 버전마다 한 줄씩 쌓습니다. master에 있고 서버에 배포돼 있습니다.",
        proof: "서버 /api/app/v1/records 가 401(로그인 필요)로 응답, 통합 시험 통과" },
      { title: "평가 창에서 「아쉬워요」와 이유 받기", verdict: "idle", live: "ratings",
        text: "앱의 평가 창과 서버 저장이 모두 Draft MR(!410, !421)에만 있습니다. 배포된 앱과 서버에는 없습니다.",
        proof: "서버 /api/app/v1/records/x/ratings 가 404, 로컬 통합 시험은 통과" },
      { title: "어떤 AI 초안을 고쳤는지 번호로 잇기", verdict: "idle", live: "reads",
        text: "판독 한 번마다 번호(read_id)를 주고 초안·수정·평가를 잇는 코드가 Draft MR(!419, !420)에 있습니다. 이것이 없으면 「AI가 낸 답」과 「사용자가 고친 답」을 비교할 수 없습니다.",
        proof: "master의 앱은 번호를 비워서 보냄, 로컬 통합 시험은 통과" },
      { title: "학습에 써도 된다는 동의 확인", verdict: "ok", live: "consent",
        text: "기록마다 동의를 켜고 끈 이력이 쌓이고, 꺼내 쓸 때 그 순간의 최신 동의를 다시 봅니다.",
        proof: "master에 있고 배포됨, 통합 시험 통과" },
      { title: "모은 자료를 개선 작업으로 꺼내기", verdict: "idle", live: "exports",
        text: "고친 단계를 파일로 꺼내는 명령은 master에 있지만 사람이 직접 실행해야 하고 정해진 주기가 없습니다. 평가를 꺼내는 API와 꺼낸 기록(누가 언제 무엇을)은 MR !423에 있습니다.",
        proof: "자동으로 실행하는 예약 작업을 저장소에서 찾지 못함" },
      { title: "자주 틀리는 유형 모으기", verdict: "idle", live: null,
        text: "이 화면의 「문제 유형별」이 첫 구현입니다. 사용자가 고른 이유와 고친 내용을 유형으로 셉니다. 서버에 올려 주기적으로 돌리기 전까지는 실행되지 않습니다.",
        proof: "S15P31E109-536 통합 시험에서 시험 자료로 확인" },
      { title: "고칠 방법 만들기 (규칙, 지시문, 학습)", verdict: "none", live: null,
        text: "모은 유형을 받아 규칙이나 AI 지시문을 바꾸거나 모델을 다시 학습시키는 코드가 없습니다. 평가 저장 설계에도 「자동 개선 방식은 아직 정하지 않았다」고 적혀 있습니다.",
        proof: "꺼낸 자료를 읽어 쓰는 코드를 11월 7일 이후 모든 브랜치의 커밋에서 찾지 못함" },
      { title: "학습 직전에 동의를 다시 확인", verdict: "idle", live: "training_checks",
        text: "학습을 시작하기 직전에 묶음마다 써도 되는 것과 빼야 하는 것을 가르는 API가 MR !423에 있습니다. 부르는 학습 작업은 아직 없습니다.",
        proof: "로컬 통합 시험은 통과, 서버에는 없음" },
      { title: "시험 영상으로 비교하고 사람이 승인", verdict: "none", live: null,
        text: "사람 검수 정답과 비교하는 채점 도구는 있지만 사람이 직접 돌립니다. 후보를 자동으로 비교하고 승인을 기록하는 화면은 없습니다.",
        proof: "tools/boundary_eval 은 수동 실행" },
      { title: "서비스에 적용하고 나빠지면 되돌리기", verdict: "none", live: null,
        text: "승인된 방법을 일부 사용자에게 먼저 쓰거나 되돌리는 기능이 없습니다.",
        proof: "관련 코드 없음" },
    ],
  };
  const VERDICT = { ok: ["동작 확인함", "good"], idle: ["코드는 있으나 실행 안 됨", "warn"], none: ["없음", ""] };

  let last = { data: null, err: null, at: 0 };
  const ui = { kind: "all", problem: "" };

  function headline() {
    const d = last.data;
    if (!d) return { title: "유저 피드백.", soft: last.err ? "요약 파일을 읽지 못했습니다." : "불러오는 중입니다." };
    const s = d.summary;
    const rated = s.ratings == null ? "평가는 아직 받지 않습니다." : `평가 ${n(s.ratings)}건.`;
    return { title: `고친 기록 ${n(s.records_fixed)}건.`, soft: rated };
  }

  function statsSection(d) {
    const s = d.summary;
    const pct = (a, b) => (b ? `${Math.round((a / b) * 100)}%` : "계산 안 됨");
    const stat = (v, l, sub) => `<div class="ov-stat"><span class="ov-stat-v">${v}</span><span class="ov-stat-l">${l}</span><span class="ov-stat-s">${sub}</span></div>`;
    return `<section class="section"><div class="section-head"><div><h2>한눈에</h2><p>단계가 서버에 저장된 기록 ${n(s.records_with_steps)}건을 셉니다(전체 기록 ${n(s.records)}건). 탈퇴한 계정은 뺐습니다.</p></div></div>
      <div class="ov-stats">
        ${stat(n(s.records_fixed), "사용자가 고친 기록", `단계가 저장된 기록의 ${pct(s.records_fixed, s.records_with_steps)} · 낮을수록 좋음`)}
        ${stat(n(s.steps_wrong), "「틀렸어요」 표시한 단계", `전체 단계 ${n(s.steps)}개 가운데 · 낮을수록 좋음`)}
        ${s.ratings == null ? stat("없음", "평가 창 응답", "평가 저장 기능이 서버에 아직 없음") : stat(`${n(s.ratings_bad)} / ${n(s.ratings)}`, "「아쉬워요」 / 전체 평가", `아쉬워요 비율 ${pct(s.ratings_bad, s.ratings)} · 낮을수록 좋음`)}
        ${stat(n(s.edits_last_7d + (s.ratings_last_7d || 0)), "최근 7일 피드백", `고침 ${n(s.edits_last_7d)}건${s.ratings_last_7d == null ? "" : ` · 평가 ${n(s.ratings_last_7d)}건`}`)}
      </div></section>`;
  }

  function targetSection(d) {
    const rows = d.by_target.map((t) => {
      const T = TARGETS[t.target] || { name: t.target, what: "" };
      const right = t.state === "collected"
        ? `<span class="meta"><span>피드백 ${n(t.feedback)}건</span><span>문제 있음 ${n(t.with_problem)}건</span></span>`
        : `<span class="meta"><span class="badge">아직 받지 않음</span></span>`;
      return `<div class="row static fb-target"><span><span class="t">${esc(T.name)}</span><span class="s">${esc(T.what)}${t.state === "collected" ? "" : " · 앱에 이 결과물을 평가하거나 문제를 알리는 입력이 없습니다"}</span></span>${right}</div>`;
    }).join("");
    return `<section class="section"><div class="section-head"><div><h2>결과물 종류별</h2><p>피드백이 어느 결과물에 대한 것인지로 나눕니다. 「아직 받지 않음」은 문제가 없다는 뜻이 아니라 물어본 적이 없다는 뜻입니다.</p></div></div>
      <div class="rows">${rows}</div></section>`;
  }

  function problemSection(d) {
    const list = d.by_problem;
    const max = Math.max(1, ...list.map((x) => x.count));
    const body = list.length ? `<div class="cl-bars fb-bars">${list.map((x) => {
      const key = `${x.source}|${x.code}`, on = ui.problem === key;
      return `<button class="cl-bar fb-bar" data-fb-problem="${esc(key)}" aria-pressed="${on}"><span class="cl-bar-name">${esc(problemName(x.source, x.code))}<small>${esc(SOURCE[x.source] || x.source)} · ${esc((TARGETS[x.target] || {}).name || x.target)}</small></span><span class="cl-bar-track"><span class="cl-bar-fill" style="width:${(x.count / max) * 100}%"></span></span><span class="cl-bar-val">${n(x.count)}<small>건</small></span></button>`;
    }).join("")}</div>` : `<p class="ov-empty">요약을 읽었고, 문제 유형이 붙은 피드백은 0건입니다.</p>`;
    return `<section class="section"><div class="section-head"><div><h2>문제 유형별</h2><p>피드백 한 건에 유형이 여러 개 붙을 수 있어 합계가 건수보다 클 수 있습니다. 막대를 누르면 아래 목록을 그 유형으로 거릅니다.</p></div></div>
      ${body}</section>`;
  }

  function analyzerSection(d) {
    const list = d.by_analyzer;
    if (!list.length) return "";
    return `<section class="section"><div class="section-head"><div><h2>단계를 만든 방식별</h2><p>처음 단계를 만든 쪽마다 사용자가 고친 비율을 봅니다. 낮을수록 좋습니다. 기록 수가 적으면 비율을 믿기 어렵습니다.</p></div></div>
      <div class="table-wrap"><table class="fb-table"><thead><tr><th>만든 방식</th><th>기록</th><th>고친 기록</th><th>고친 비율</th><th>아쉬워요 / 평가</th></tr></thead><tbody>
      ${list.map((a) => `<tr><td>${esc(analyzerName(a.analyzer))}</td><td>${n(a.records)}</td><td>${n(a.fixed)}</td><td>${a.records ? `${Math.round((a.fixed / a.records) * 100)}%` : "기록 없음"}</td><td>${a.ratings == null ? "평가 없음" : `${n(a.ratings_bad)} / ${n(a.ratings)}`}</td></tr>`).join("")}
      </tbody></table></div></section>`;
  }

  // 영상 길이를 가로로 펴서 AI 초안과 사용자가 고친 결과를 위아래로 놓는다. 어디를 옮기고 나눴는지가 한눈에 보인다
  function track(steps, total, label) {
    if (!steps || !steps.length) return `<div class="fb-track-row"><span class="fb-track-name">${label}</span><span class="fb-track-none">저장된 것이 없습니다</span></div>`;
    const segs = steps.map((s, i) => {
      const a = Number(s.start_s) || 0, b = Number(s.end_s) || 0;
      const cls = s.wrong ? " wrong" : s.edited ? " edited" : "";
      return `<span class="fb-seg${cls}" style="left:${(a / total) * 100}%;width:${Math.max(0.4, ((b - a) / total) * 100)}%" title="${esc(`${i + 1}. ${s.label} ${clock(a)}~${clock(b)}`)}"><i>${i + 1}</i></span>`;
    }).join("");
    return `<div class="fb-track-row"><span class="fb-track-name">${label}</span><span class="fb-track">${segs}</span></div>`;
  }
  function stepTable(steps, flags) {
    if (!steps || !steps.length) return "";
    return `<table class="fb-steps"><tbody>${steps.map((s, i) => `<tr><td class="fb-num">${i + 1}</td><td class="fb-time">${clock(s.start_s)}~${clock(s.end_s)}</td><td>${esc(s.label)}</td>${flags ? `<td>${s.wrong ? `<span class="badge bad">틀렸어요</span>` : s.edited ? `<span class="badge info">고침</span>` : ""}</td>` : ""}</tr>`).join("")}</tbody></table>`;
  }

  function itemRow(it) {
    const src = itemSource(it), total = Math.max(1, Number(it.duration_s) || 1);
    const kind = it.kind === "rating" ? (it.verdict === "good" ? "평가: 맘에 들어요" : it.verdict === "bad" ? "평가: 아쉬워요" : "평가: 보통") : "단계를 고침";
    const chips = (it.problems || []).map((c) => `<span class="badge${it.verdict === "good" ? "" : " warn"}">${esc(problemName(src, c))}</span>`).join("");
    const posts = (it.posts || []).filter((p) => safeUrl(p.url)).map((p) => `<a href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer">${esc(p.provider)}에 올린 글 열기</a>`).join(" · ");
    return `<details class="fb-item"><summary><span class="fb-item-main"><span class="t">${esc(it.dish || "이름 없는 기록")}</span><span class="s">${esc(kind)} · ${esc(when(it.at))} · ${esc(analyzerName(it.analyzer))}</span>${it.comment ? `<span class="fb-comment">“${esc(it.comment)}”</span>` : ""}<span class="fb-chips">${chips}</span></span><span class="meta"><span>${esc((TARGETS[it.target] || {}).name || it.target)}</span></span></summary>
      <div class="fb-body">
        <p class="fb-legend">영상 ${esc(clock(total))} 길이를 가로로 폈습니다. 빨간 칸은 사용자가 「틀렸어요」로 표시한 단계, 파란 테두리는 고친 단계입니다.</p>
        ${track(it.draft_steps, total, "AI 초안")}${track(it.final_steps, total, "고친 결과")}
        <div class="fb-cols"><div><h4>AI가 처음 보여 준 단계</h4>${stepTable(it.draft_steps, false) || `<p class="ov-empty">초안이 저장되지 않아 무엇을 고쳤는지 비교할 수 없습니다.</p>`}</div>
          <div><h4>사용자가 확정한 단계</h4>${stepTable(it.final_steps, true) || `<p class="ov-empty">평가할 때 확정된 단계가 없었습니다.</p>`}</div></div>
        <p class="fb-meta">결과물로 가기: ${posts || "이 기록으로 올린 글이 없습니다"} · 기록 번호 <span class="mono">${esc(it.record_id)}</span>${it.model ? ` · 답한 모델 <span class="mono">${esc(it.model)}</span>` : ""}${it.prompt_version ? ` · 지시문 판 <span class="mono">${esc(it.prompt_version)}</span>` : ""} · 학습 동의 ${it.train_now ? "켜짐" : "꺼짐"}</p>
      </div></details>`;
  }

  function listSection(d) {
    const all = d.items || [];
    const shown = all.filter((it) => (ui.kind === "all" || it.kind === ui.kind) && (!ui.problem || (it.problems || []).some((c) => `${itemSource(it)}|${c}` === ui.problem)));
    const chip = (k, t, c) => `<button class="chip" data-fb-kind="${k}" aria-pressed="${ui.kind === k}">${t} <span class="c">${n(c)}</span></button>`;
    const pname = ui.problem ? problemName(...ui.problem.split("|")) : "";
    return `<section class="section"><div class="section-head"><div><h2>개별 피드백</h2><p>최신순으로 ${n(all.length)}건까지 보여 줍니다(파일에 담는 한도 ${n(d.max_items)}건). 줄을 누르면 AI 초안과 고친 결과를 나란히 봅니다.</p></div></div>
      <div class="chips fb-filter">${chip("all", "전체", all.length)}${chip("rating", "평가", all.filter((x) => x.kind === "rating").length)}${chip("step_edit", "단계를 고침", all.filter((x) => x.kind === "step_edit").length)}
        ${ui.problem ? `<button class="chip" data-fb-problem="" aria-pressed="true">유형: ${esc(pname)} · 풀기</button>` : ""}</div>
      ${shown.length ? `<div class="fb-list">${shown.map(itemRow).join("")}</div>` : `<p class="ov-empty">요약을 읽었고, 이 조건에 맞는 피드백은 0건입니다.</p>`}</section>`;
  }

  function flowSection(d) {
    const h = d.hitl || {};
    const live = (key) => {
      if (!key) return "";
      const x = h[key];
      if (!x) return `<span class="fb-live">값 없음</span>`;
      if (x.state === "absent") return `<span class="fb-live">서버에 이 기능이 없어 셀 수 없음</span>`;
      const unit = { edits: "고친 기록", ratings: "평가", reads: "AI 판독", consent: "동의가 켜진 기록", exports: "꺼낸 묶음", training_checks: "학습 직전 확인" }[key];
      const more = key === "exports" ? ` · 항목 ${n(x.items)}개` : key === "reads" ? ` · 초안 등록 ${n(x.drafts)}건` : key === "ratings" ? ` · 판독 번호가 붙은 평가 ${n(x.with_read_id)}건` : "";
      return `<span class="fb-live">${unit} ${n(x.total)}건${more}${key === "consent" ? "" : ` · 마지막 ${x.last_at ? esc(ago(x.last_at)) : "없음"}`}</span>`;
    };
    const count = (k) => FLOW.steps.filter((s) => s.verdict === k).length;
    const need = h.action_needed && h.action_needed.state === "ok" && h.action_needed.total > 0 ? note(`동의를 철회했거나 기록이 지워졌는데 이미 꺼낸 사본이 ${n(h.action_needed.total)}건 남아 있습니다. 학습에서 빼야 합니다.`) : "";
    return `<section class="section"><div class="section-head"><div><h2>개선으로 이어지는 흐름</h2><p>사람의 수정과 평가가 모델·서비스 개선까지 이어지는 길을 ${esc(FLOW.checked_at)}에 단계마다 점검했습니다. 동작 확인함 ${count("ok")}단계, 코드는 있으나 실행 안 됨 ${count("idle")}단계, 없음 ${count("none")}단계입니다. 지금은 피드백이 쌓이기만 하고, 그것으로 모델이나 규칙을 바꾸는 자동 작업은 없습니다.</p></div><a class="btn text" href="#/loop">설계 그림 보기</a></div>
      ${need}
      <ol class="fb-flow">${FLOW.steps.map((s, i) => `<li><span class="n">${i + 1}</span><span class="t">${esc(s.title)}</span><span class="badge ${VERDICT[s.verdict][1]}">${VERDICT[s.verdict][0]}</span>
        <p>${esc(s.text)}</p><p class="fb-proof">근거: ${esc(s.proof)}${s.live ? ` · 지금 값: ${live(s.live)}` : ""}</p></li>`).join("")}</ol></section>`;
  }

  function html() {
    const d = last.data;
    const caveat = `<p class="lead fb-caveat">앱 사용자가 결과를 고치거나 평가한 기록입니다. 사용자 한 명의 판단이고 사람이 검수한 정답이 아니어서, 모델 점수를 매기는 정답으로 쓰지 않습니다. 사용자 이름은 나오지 않습니다.</p>`;
    if (!d) return `${caveat}<section class="section">${note(last.err ? `요약 파일(live/feedback.json)을 읽지 못했습니다(${esc(last.err)}). 피드백이 0건이라는 뜻은 아닙니다. 앱 서버의 피드백 내보내기가 아직 서버에 올라가지 않았으면 이렇게 보입니다.` : "불러오는 중입니다.")}</section>${flowSection({ hitl: {} })}`;
    const age = since(d.generated_at), top = [];
    if (last.err) top.push(note(`새 값을 읽지 못했습니다(${esc(last.err)}). 아래는 직전 값입니다.`));
    if (age > STALE_S) top.push(note(`요약이 ${esc(span(age))} 동안 새로 쓰이지 않았습니다. 아래는 지금 값이 아닐 수 있습니다.`));
    if (d.sample) top.push(note("시험 자료로 만든 예시입니다. 실제 사용자 기록이 아닙니다."));
    return `${caveat}<p class="ov-fresh">요약을 쓴 시각 ${esc(when(d.generated_at))} (${esc(ago(d.generated_at))})</p>${top.join("")}
      ${statsSection(d)}${targetSection(d)}${problemSection(d)}${analyzerSection(d)}${listSection(d)}${flowSection(d)}`;
  }

  async function load() {
    try {
      const r = await fetch(`live/feedback.json?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(`응답 ${r.status}`);
      last = { data: await r.json(), err: null, at: Date.now() };
    } catch (e) {
      last = { data: last.data, err: e.message || "연결 실패", at: Date.now() };
    }
  }

  function bind(main, rerender) {
    let alive = true, timer = null;
    const tick = async () => { await load(); if (!alive) return; if (!main.querySelector(".fb-item[open]")) rerender(); timer = setTimeout(tick, POLL_MS); };
    if (!last.at || Date.now() - last.at >= POLL_MS) tick(); else timer = setTimeout(tick, POLL_MS);
    const click = (e) => {
      const k = e.target.closest("[data-fb-kind]"), p = e.target.closest("[data-fb-problem]");
      if (k) { ui.kind = k.dataset.fbKind; rerender(); }
      else if (p) {
        ui.problem = ui.problem === p.dataset.fbProblem ? "" : p.dataset.fbProblem; rerender();
        const list = [...main.querySelectorAll("h2")].find((x) => x.textContent.trim() === "개별 피드백");
        if (ui.problem && list) list.scrollIntoView({ block: "start" });
      }
    };
    main.addEventListener("click", click);
    return () => { alive = false; clearTimeout(timer); main.removeEventListener("click", click); };
  }

  window.FeedbackView = { html, bind, headline };
})();
