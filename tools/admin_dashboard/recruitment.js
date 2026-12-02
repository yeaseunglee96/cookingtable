/* 참여 모집 운영 화면. 개인정보는 관리자 API 응답으로만 읽으며 브라우저 저장소에 쓰지 않는다. */
(function () {
  "use strict";
  const ENDPOINT = "/admin/api/participation";
  // S15P31E109-787 이행 기간: 대시보드 인증 프록시(위 주소)가 아직 운영에 없으면(404·502·503) 예전 앱 운영자 로그인 경로로 한 번 더 시도한다.
  // 운영 app-service에 프록시가 올라가면 첫 요청에서 끝나고 아래 예전 경로는 쓰이지 않는다.
  const LEGACY = "/api/app/v1/admin/participation";
  let base = ENDPOINT, auth = {};
  const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const number = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString("ko-KR") : "확인 전";
  const money = (value) => `${number(value)}원`;
  const date = (value) => value ? new Date(value).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", dateStyle: "medium", timeStyle: "short" }) : "—";
  const text = (value, fallback = "—") => value == null || value === "" ? fallback : escape(value);
  // S15P31E109-955: 참여 신청 뒤 끝까지 올라온 영상 수(같은 영상은 한 번). 서버가 업로드 기록을 못 읽으면 "확인 불가".
  const uploaded = (row) => row.upload_count_status === "ok" ? `${number(row.uploaded_video_count)}편` : "확인 불가";
  const uploadNote = (row) => {
    if (row.upload_count_status !== "ok") return "";
    const notes = [];
    if (Number(row.analysis_failed_video_count) > 0) notes.push(`분석 실패 ${number(row.analysis_failed_video_count)}편`);
    if (Number(row.incomplete_upload_count) > 0) notes.push(`올리다 멈춘 업로드 ${number(row.incomplete_upload_count)}건`);
    return notes.length ? ` <small>(${notes.join(" · ")})</small>` : "";
  };
  let active = false;
  let request = null;
  let data = null;
  let error = "";
  let selectedId = "";
  let selectedCampaignId = "";
  let searched = "";
  let checkedEvidence = false;
  let mutation = false;
  let evidenceChoice = "";
  let selectionReason = "";
  let cancelReason = "";

  function html() {
    return `<div class="recruitment" id="recruitment-root"><div class="recruitment-toolbar"><p>대시보드의 기존 인증으로 조회합니다. 추가 Google 로그인은 필요하지 않습니다. 이 화면은 응답을 파일이나 브라우저 저장소에 남기지 않습니다.</p><button type="button" class="btn tonal" data-recruitment-refresh>새로 읽기</button></div><div id="recruitment-content" role="status" aria-live="polite"><p class="recruitment-empty">관리자 정보를 읽고 있습니다.</p></div></div>`;
  }
  function statusMarkup() {
    if (error === "forbidden") return `<div class="recruitment-alert" role="alert"><h2>대시보드 인증 연결을 확인해 주세요</h2><p>관리자 연결이 거부됐습니다. 기존 대시보드 인증 또는 운영 서버의 연결 설정을 확인해 주세요. 추가 Google 로그인은 필요하지 않습니다. 예약자 연락처는 표시하지 않았습니다.</p></div>`;
    if (error) return `<div class="recruitment-alert" role="alert"><h2>모집 현황을 읽지 못했습니다</h2><p>${escape(error)}</p><p>현재 값이 없으므로 모집이 비었거나 종료됐다고 판단할 수 없습니다.</p></div>`;
    if (!data) return `<p class="recruitment-empty">관리자 정보를 읽고 있습니다.</p>`;
    return renderData(data);
  }
  function renderData(value) {
    const campaigns = Array.isArray(value.campaigns) ? value.campaigns : [];
    const campaign = campaigns.find((row) => row.campaign_id === selectedCampaignId)
      || campaigns.find((row) => row.campaign_id === "ssafy-20261113-online") || campaigns[0];
    selectedCampaignId = campaign?.campaign_id || "";
    const registrations = (Array.isArray(value.registrations) ? value.registrations : []).filter((row) => row.campaign_id === selectedCampaignId);
    const capacity = campaign?.capacity ?? 90;
    const reserved = campaign?.reserved_count;
    const remaining = campaign?.remaining_count;
    const filtered = registrations.filter((row) => `${row.name ?? ""} ${row.phone ?? ""} ${row.email ?? ""} ${row.user_id ?? ""} ${row.id ?? ""}`.toLocaleLowerCase().includes(searched.toLocaleLowerCase()));
    const current = filtered.find((row) => String(row.id) === selectedId) || filtered[0];
    if (current) selectedId = String(current.id);
    const selected = registrations.filter((row) => row.selected_at);
    return `<section class="section"><div class="section-head"><div><h2>예약 현황</h2><p>한 사람이 앞으로 처리할 영상 1~3편을 예약합니다. 전체 예약 한도는 영상 90편입니다.</p></div></div>
      <div class="recruitment-stats"><div><span>예약한 사람</span><strong>${number(registrations.length)}명</strong></div><div><span>예약한 영상</span><strong>${number(reserved)}편 <small>/ ${number(capacity)}편</small></strong></div><div><span>남은 영상</span><strong>${number(remaining)}편</strong></div><div><span>영상 올린 사람</span><strong>${number(registrations.filter((row) => Number(row.uploaded_video_count) > 0).length)}명</strong></div><div><span>올린 영상 합계</span><strong>${number(registrations.reduce((sum, row) => sum + (Number(row.uploaded_video_count) || 0), 0))}편</strong></div></div>
      ${campaigns.length > 1 ? `<label class="recruitment-search">모집 선택 <select data-recruitment-campaign>${campaigns.map((row) => `<option value="${escape(row.campaign_id)}" ${row.campaign_id === selectedCampaignId ? "selected" : ""}>${text(row.campaign_id)}</option>`).join("")}</select></label>` : ""}
      <p class="recruitment-caption">${campaigns.length ? `모집 ID ${text(campaign?.campaign_id)}` : "모집 설정을 아직 읽지 못했습니다."} · 조회 시각 ${date(new Date().toISOString())}</p></section>
      <section class="section"><div class="section-head"><div><h2>참여자와 영상</h2><p>예약 인원과 앱 계정을 연결해 확인합니다. 2026년 12월 1일 00시(한국 시각) 이후 신청 연락처는 폐기됩니다.</p></div></div>
      <label class="recruitment-search">참여자 찾기 <input type="search" data-recruitment-search value="${escape(searched)}" placeholder="이름·연락처·계정 ID" autocomplete="off"></label>
      <div class="recruitment-layout"><div class="recruitment-list" role="listbox" aria-label="참여자 목록">${filtered.map((row) => `<button type="button" role="option" aria-selected="${String(row.id) === selectedId}" data-recruitment-id="${escape(row.id)}"><strong>${text(row.name, "연락처 폐기 또는 미입력")}${row.selected_at ? " · 우수 선정" : ""}</strong><span>예약 ${number(row.planned_video_count)}편 · 올린 영상 ${uploaded(row)}</span><small>${date(row.created_at)}</small></button>`).join("") || `<p class="recruitment-empty">조건에 맞는 참여자가 없습니다.</p>`}</div>
      <div class="recruitment-detail">${current ? detail(current, value, selected.length) : `<p class="recruitment-empty">참여자를 선택하면 영상과 피드백을 볼 수 있습니다.</p>`}</div></div></section>
      <section class="section"><div class="section-head"><div><h2>우수 피드백 검토</h2><p>구간별 수정 전후 근거를 운영자가 직접 확인해 최대 5명을 선정합니다. 별점이나 수정 횟수만으로 자동 선정하지 않습니다.</p></div></div>
      <div class="recruitment-reward"><div><span>기본 참여비</span><strong>처리 영상 1편당 10,000원</strong><small>1인 최대 3편 · 영상 90편이면 최대 900,000원</small></div><div><span>우수 피드백 추가금</span><strong>선정 1인당 20,000원</strong><small>최대 5명 · 추가 예산 최대 100,000원 · 관리자 내부용</small></div></div>
      <p class="recruitment-caption">현재 우수 선정 ${number(selected.length)} / 5명 · 추가금 미리보기 ${money(selected.length * 20000)}. 실제 발송·결제 기능은 이 화면에 없습니다.</p>
      <div class="recruitment-budget"><table><caption>참여자별 보상 예산 미리보기 · 예약 영상 수 기준 상한이며 실제 지급 대상 확정액이 아닙니다.</caption><thead><tr><th>참여자</th><th>예약 영상</th><th>기본 상한</th><th>우수 추가</th><th>합계 상한</th></tr></thead><tbody>${registrations.map((row) => { const basic = Number(row.planned_video_count || 0) * 10000; const extra = row.selected_at ? 20000 : 0; return `<tr><td>${text(row.name, "계정 " + String(row.user_id || "").slice(0, 8))}</td><td>${number(row.planned_video_count)}편</td><td>${money(basic)}</td><td>${money(extra)}</td><td>${money(basic + extra)}</td></tr>`; }).join("")}</tbody></table></div>
      <p class="recruitment-caption">우수 선정은 참여자 상세에서 실제 수정 자료를 확인한 뒤 기록합니다. 선정은 보상 지급 요청이 아닙니다.</p>
      </section>`;
  }
  function detail(row, payload, selectedCount) {
    const records = (payload.records || []).filter((r) => r.registration_id === row.id);
    const ratings = (payload.ratings || []).filter((r) => r.registration_id === row.id);
    const reviews = (payload.reviews || []).filter((r) => r.registration_id === row.id);
    const options = [
      ...ratings.filter((r) => r.rating_id && (r.segment_score != null && r.label_score != null || Array.isArray(r.edits) && r.edits.length > 0)).map((r) => ({ key: `rating:${r.rating_id}`, label: `별점·수정 근거 · ${date(r.rated_at)} · 영상 ${r.record_id}` })),
      ...reviews.filter((r) => r.review_id && (r.event_kind === "corrected" || r.event_kind === "followup_satisfaction")).map((r) => ({ key: `review:${r.review_id}`, label: `검토 ${r.event_kind} · ${date(r.event_at || r.created_at)} · 영상 ${r.record_id}` }))
    ];
    const hasEvidence = options.length > 0;
    const eligible = hasEvidence && !row.selected_at && selectedCount < 5;
    return `<h3>${text(row.name, "참여자")}</h3><dl class="recruitment-fields"><dt>앱 계정</dt><dd class="mono">${text(row.user_id)}</dd><dt>신청 연락처</dt><dd>${row.privacy_erased ? "폐기됨" : row.phone || row.email ? `${text(row.phone)} · ${text(row.email)}` : "미입력"}</dd><dt>예약 영상</dt><dd>${number(row.planned_video_count)}편</dd><dt>올린 영상</dt><dd>${uploaded(row)}${uploadNote(row)}</dd><dt>마지막 업로드</dt><dd>${row.last_upload_at ? date(row.last_upload_at) : "없음"}</dd><dt>앱 영상 직접 연결</dt><dd>${number(row.linked_count)}편</dd></dl>
      <h4>제출·처리 영상과 피드백 근거</h4>${records.length ? records.map((record) => video(record, ratings.filter((r) => r.record_id === record.record_id), reviews.filter((r) => r.record_id === record.record_id))).join("") : `<p class="recruitment-empty">연결된 영상이 없습니다.</p>`}
      <div class="recruitment-select"><h4>우수 선정</h4>${row.selected_at ? `<p>선정됨 · ${date(row.selected_at)} · 담당 ${text(row.selected_by)}</p><p>선정 근거: ${text(row.selection_reason)} · 참조 ${text(row.selection_evidence_type)} ${text(row.selection_evidence_id)}</p><label>선정 취소 이유 <textarea data-recruitment-cancel-reason minlength="10" placeholder="오선정 이유를 10자 이상 적어 주세요.">${escape(cancelReason)}</textarea></label><button type="button" class="btn tonal" data-recruitment-cancel="${escape(row.id)}" ${cancelReason.trim().length >= 10 && !mutation ? "" : "disabled"}>선정 취소</button>` : `<p>선정 가능 인원 ${number(Math.max(0, 5 - selectedCount))}명. 위의 수정 전후 자료를 펼쳐 검토해야 합니다.</p><label>선정에 쓸 근거 <select data-recruitment-evidence><option value="">근거 선택</option>${options.map((option) => `<option value="${escape(option.key)}" ${evidenceChoice === option.key ? "selected" : ""}>${escape(option.label)}</option>`).join("")}</select></label><label>판단 이유 <textarea data-recruitment-reason minlength="10" placeholder="실제 수정의 질과 도움이 된 점을 10자 이상 적어 주세요.">${escape(selectionReason)}</textarea></label><label><input type="checkbox" data-recruitment-confirm ${checkedEvidence ? "checked" : ""} ${hasEvidence ? "" : "disabled"}> 이 참여자의 실제 수정 전후 근거를 확인했습니다.</label><button type="button" class="btn tonal" data-recruitment-select="${escape(row.id)}" ${eligible && checkedEvidence && evidenceChoice && selectionReason.trim().length >= 10 && !mutation ? "" : "disabled"}>우수 참여자로 선정</button>${!hasEvidence ? `<p class="recruitment-caption">평가 또는 검토 근거가 없어 선정할 수 없습니다.</p>` : ""}`}</div>`;
  }
  const evidence = (value) => value == null ? "자료 없음" : escape(JSON.stringify(value, null, 2).slice(0, 5000));
  function video(item, ratings, reviews) {
    return `<article class="recruitment-video"><strong>${text(item.dish || item.record_id, "영상")}</strong><p>영상 ID ${text(item.record_id)} · 제출 ${text(item.submission_state, "확인 전")} · 처리 요청 ${text(item.request_id, "확인 전")}</p><p>영상 저장 ${item.finalized_at ? date(item.finalized_at) : "확인 전"} · 별점 ${ratings.length}건 · 검토 이력 ${reviews.length}건</p>
      ${ratings.map((rating) => `<details><summary>별점 ${text(rating.segment_score ?? rating.score)} / 구간 이름 ${text(rating.label_score)} · 수정 ${Array.isArray(rating.edits) ? rating.edits.length : "확인 전"}건</summary><div class="recruitment-segment"><p>평가 시각 ${date(rating.rated_at)}</p><p>수정 전 단계</p><pre>${evidence(rating.draft_steps)}</pre><p>수정 내용</p><pre>${evidence(rating.edits)}</pre><p>수정 후 단계</p><pre>${evidence(rating.final_steps)}</pre></div></details>`).join("")}
      ${reviews.map((review) => `<details><summary>검토 이력 · ${text(review.event_kind, "수정 기록")} · ${date(review.event_at || review.created_at)}</summary><div class="recruitment-segment"><p>수정 사건</p><pre>${evidence(review.event_payload)}</pre><p>수정 후 단계</p><pre>${evidence(review.corrected_steps)}</pre></div></details>`).join("")}
      ${!ratings.length && !reviews.length ? `<p class="recruitment-caption">별점·수정 근거가 아직 없습니다.</p>` : ""}</article>`;
  }
  async function refresh(root) {
    request?.abort();
    request = new AbortController();
    error = ""; data = null;
    paint(root);
    try {
      base = ENDPOINT; auth = {};
      let response = await fetch(ENDPOINT, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" }, signal: request.signal });
      if ([404, 502, 503].includes(response.status)) {
        const first = response.status;
        response = await legacy(request.signal);
        if (!response) throw new Error(`대시보드 인증 연결이 운영 서버에 아직 준비되지 않았습니다(응답 ${first}). 앱 운영자 로그인으로도 읽지 못했습니다.`);
      }
      if (response.status === 401 || response.status === 403) { error = "forbidden"; return; }
      if (!response.ok) throw new Error(`앱 서버 응답 ${response.status}`);
      const result = await response.json();
      if (!result || !Array.isArray(result.registrations) || !Array.isArray(result.campaigns)) throw new Error("관리자 응답 형식이 맞지 않습니다.");
      data = result;
    } catch (cause) {
      if (cause.name === "AbortError") return;
      error = cause.message || "연결 오류";
    } finally { if (active) paint(root); }
  }
  async function legacy(signal) {
    const token = await fetch("/api/auth/token/refresh", { method: "POST", credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" }, signal });
    if (!token.ok) return null;
    const accessToken = (await token.json()).access_token || "";
    if (!accessToken) return null;
    base = LEGACY; auth = { Authorization: `Bearer ${accessToken}` };
    return fetch(LEGACY, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json", ...auth }, signal });
  }
  function paint(root) { const content = root.querySelector("#recruitment-content"); if (content) content.innerHTML = statusMarkup(); }
  function bind(main) {
    active = true;
    const root = main.querySelector("#recruitment-root");
    const click = (event) => {
      if (event.target.closest("[data-recruitment-refresh]")) return refresh(root);
      const option = event.target.closest("[data-recruitment-id]");
      if (option) { selectedId = option.dataset.recruitmentId; checkedEvidence = false; evidenceChoice = ""; selectionReason = ""; cancelReason = ""; paint(root); return; }
      const select = event.target.closest("[data-recruitment-select]");
      if (select) return selectExcellent(root, select.dataset.recruitmentSelect);
      const cancel = event.target.closest("[data-recruitment-cancel]");
      if (cancel) return cancelExcellent(root, cancel.dataset.recruitmentCancel);
    };
    const change = (event) => { if (event.target.matches("[data-recruitment-campaign]")) { selectedCampaignId = event.target.value; selectedId = ""; checkedEvidence = false; evidenceChoice = ""; selectionReason = ""; cancelReason = ""; paint(root); } else if (event.target.matches("[data-recruitment-confirm]")) { checkedEvidence = event.target.checked; paint(root); } else if (event.target.matches("[data-recruitment-evidence]")) { evidenceChoice = event.target.value; paint(root); } };
    const input = (event) => { if (event.target.matches("[data-recruitment-search]")) { searched = event.target.value; paint(root); const field = root.querySelector("[data-recruitment-search]"); field?.focus(); field?.setSelectionRange(searched.length, searched.length); } else if (event.target.matches("[data-recruitment-reason]")) { selectionReason = event.target.value; root.querySelector("[data-recruitment-select]").disabled = !(checkedEvidence && evidenceChoice && selectionReason.trim().length >= 10); } else if (event.target.matches("[data-recruitment-cancel-reason]")) { cancelReason = event.target.value; root.querySelector("[data-recruitment-cancel]").disabled = cancelReason.trim().length < 10; } };
    root.addEventListener("click", click); root.addEventListener("input", input); root.addEventListener("change", change);
    refresh(root);
    return () => { active = false; request?.abort(); request = null; data = null; auth = {}; base = ENDPOINT; selectedId = ""; selectedCampaignId = ""; searched = ""; checkedEvidence = false; evidenceChoice = ""; selectionReason = ""; cancelReason = ""; root.removeEventListener("click", click); root.removeEventListener("input", input); root.removeEventListener("change", change); };
  }
  async function selectExcellent(root, id) {
    if (mutation || !checkedEvidence || !data) return;
    const row = data.registrations.find((entry) => String(entry.id) === id && entry.campaign_id === selectedCampaignId);
    const [evidenceType, evidenceId] = evidenceChoice.split(":");
    const found = evidenceType === "rating" ? (data.ratings || []).some((entry) => entry.registration_id === id && String(entry.rating_id) === evidenceId) : evidenceType === "review" && (data.reviews || []).some((entry) => entry.registration_id === id && String(entry.review_id) === evidenceId);
    if (!row || row.selected_at || !found || selectionReason.trim().length < 10 || data.registrations.filter((entry) => entry.campaign_id === selectedCampaignId && entry.selected_at).length >= 5) return;
    if (!window.confirm(`${row.name || row.user_id} 참여자를 우수 피드백 제공자로 선정합니다. 수정 전후 근거를 확인했으며, 이 작업은 보상 지급이나 발송을 실행하지 않습니다. 계속할까요?`)) return;
    mutation = true; paint(root);
    try {
      const response = await fetch(`${base}/selections/${encodeURIComponent(id)}`, { method: "POST", credentials: "same-origin", cache: "no-store", headers: { ...auth, "Content-Type": "application/json" }, body: JSON.stringify({ evidence_type: evidenceType, evidence_id: evidenceId, reason: selectionReason.trim() }) });
      if (response.status === 401 || response.status === 403) { error = "forbidden"; data = null; return; }
      if (response.status === 409) throw new Error("우수 참여자 5명 선정이 완료됐습니다. 새로 읽어 확인해 주세요.");
      if (!response.ok) throw new Error(`선정 저장 실패: 서버 응답 ${response.status}`);
      checkedEvidence = false;
      evidenceChoice = ""; selectionReason = "";
      await refresh(root);
    } catch (cause) { error = cause.message || "선정을 저장하지 못했습니다."; }
    finally { mutation = false; if (active) paint(root); }
  }
  async function cancelExcellent(root, id) {
    if (mutation || !data || cancelReason.trim().length < 10 || !data.registrations.some((row) => String(row.id) === id && row.selected_at)) return;
    if (!window.confirm("우수 선정을 취소하고 감사 이력에 이유를 남깁니다. 계속할까요?")) return;
    mutation = true; paint(root);
    try {
      const response = await fetch(`${base}/selections/${encodeURIComponent(id)}`, { method: "DELETE", credentials: "same-origin", cache: "no-store", headers: { ...auth, "Content-Type": "application/json" }, body: JSON.stringify({ reason: cancelReason.trim() }) });
      if (response.status === 401 || response.status === 403) { error = "forbidden"; data = null; return; }
      if (!response.ok) throw new Error(`선정 취소 실패: 서버 응답 ${response.status}`);
      cancelReason = "";
      await refresh(root);
    } catch (cause) { error = cause.message || "선정을 취소하지 못했습니다."; }
    finally { mutation = false; if (active) paint(root); }
  }
  window.RecruitmentView = { html, bind };
})();
