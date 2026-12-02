// S15P31E109-572 영상 업로드 실시간 확인. live/uploads.json(수집기가 5초마다 씀)을 3초마다 다시 읽는다.
"use strict";
(function () {
  const SRC = "live/uploads.json", EVERY_MS = 3000, STALE_S = 30;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const mb = (b) => (Number(b) / 1048576).toFixed(1) + " MB";
  const when = (t) => { if (!t) return "-"; const d = new Date(t); return isNaN(d) ? esc(t) : d.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }); };
  const mmss = (v) => { const n = Math.round(Number(v)); return Math.floor(n / 60) + "분 " + String(n % 60).padStart(2, "0") + "초"; };
  const shortSha = (h) => h ? `<span class="mono">${esc(h.slice(0, 10))}…${esc(h.slice(-6))}</span>` : "-";
  // Older snapshots use missing_in_service for a recent-window miss too; neither flag proves global absence.
  const outsideRecent = (u) => u.service_lookup === "recent_window_unmatched" || u.missing_in_service === true;
  // Require a real, timezone-qualified ISO timestamp; missing, malformed and future values cannot establish freshness.
  function freshness(t, now) {
    if (typeof t !== "string") return { reason: "invalid" };
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.exec(t);
    if (!m) return { reason: "invalid" };
    const [, year, month, day, hour, minute, second] = m.map(Number);
    const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
    const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (month < 1 || month > 12 || day < 1 || day > days[month - 1] || hour > 23 || minute > 59 || second > 59) return { reason: "invalid" };
    const ms = Date.parse(t);
    if (!Number.isFinite(ms)) return { reason: "invalid" };
    if (ms > now) return { reason: "future" };
    return { ageMs: now - ms };
  }
  let lastShown = "";

  // one upload: the checks a viewer reads top to bottom. y = passed, n = something is wrong, w = not yet
  function checks(u) {
    const a = u.app, p = u.parts || {}, m = u.media || {}, info = m.info || {};
    const receiving = u.state === "receiving";
    const partsAll = Number(p.received) === Number(u.part_count) && Number(p.bytes) === Number(u.size_bytes);
    const finalized = u.state === "finalized" && m.state === "finalized";
    const same = a && m.sha256 && a.sha256 === u.sha256 && u.sha256 === m.sha256
      && Number(a.size_bytes) === Number(u.size_bytes) && Number(u.size_bytes) === Number(m.size_bytes);
    const kept = !u.purged_at && !m.purged_at && !(a && a.purged_at);
    return [
      [partsAll ? "y" : receiving ? "w" : "n", "영상 조각을 빠짐없이 받음",
        u.part_count ? `${p.received ?? 0} / ${u.part_count}조각 · ${mb(p.bytes ?? 0)} / ${mb(u.size_bytes)}` : "-"],
      [finalized ? "y" : receiving ? "w" : "n", "영상 서버가 파일을 검사하고 확정함", m.finalized_at ? `확정 ${when(m.finalized_at)}` : "아직 확정 전"],
      [info.duration_s ? "y" : finalized ? "n" : "w", "영상으로 읽힘",
        info.duration_s ? `${esc(info.container)} · ${esc(info.video_codec)} · ${info.width_px}×${info.height_px} · ${mmss(info.duration_s)} · ${Number(info.frame_rate).toFixed(0)}fps` : "아직 확인 전"],
      [a ? "y" : finalized ? "w" : "w", "앱 DB의 요리 기록에 연결됨", a ? `“${esc(a.record?.dish)}” · 등록 ${when(a.registered_at)}` : "아직 등록 전 (앱이 업로드를 마친 뒤 등록합니다)"],
      [a ? (a.consent_now ? "y" : "n") : "w", "학습 동의가 켜져 있음", a ? (a.consent_now ? `동의 ${when(a.consent_at)}` : "동의가 꺼져 있습니다") : "-"],
      [same ? "y" : a && finalized ? "n" : "w", "두 DB의 파일 지문(sha256)과 크기가 같음", a ? `${shortSha(u.sha256)} · ${mb(u.size_bytes)}` : "-"],
      [kept ? "y" : "n", "서버에 보관 중", kept ? "로보터블에 전달한 뒤 30일 또는 동의 철회 때 지웁니다" : `지움${a?.purge_reason ? " (" + esc(a.purge_reason) + ")" : ""}`],
    ];
  }
  const verdict = (cs) => cs.every((c) => c[0] === "y") ? "ok" : cs.some((c) => c[0] === "n") ? "bad" : "wait";

  function latestCard(u) {
    if (!u) return `<div class="empty">아직 업로드된 영상이 없습니다. 휴대폰에서 기록의 학습 동의를 켜고 "로보터블에 보내기"를 누르면 여기에 바로 나타납니다.</div>`;
    if (outsideRecent(u)) return `<div class="card wait"><div class="head"><span class="badge">…</span><div><strong>영상 서버의 최근 조회 범위에서 확인되지 않았습니다</strong><span class="muted">서버 전체에 존재하는지는 확인하지 않았습니다.</span><span class="muted mono">${esc(u.upload_id)}</span></div></div></div>`;
    const cs = checks(u), v = verdict(cs), p = u.parts || {}, a = u.app;
    const pct = u.part_count ? Math.min(100, Math.round((Number(p.received || 0) / Number(u.part_count)) * 100)) : 0;
    const title = v === "ok" ? "영상이 서버 DB에 잘 저장됐습니다" : v === "bad" ? "확인이 필요한 항목이 있습니다" : u.state === "receiving" ? "영상을 받는 중입니다" : "저장이 진행 중입니다";
    return `<div class="card ${v}">
      <div class="head"><span class="badge">${v === "ok" ? "✓" : v === "bad" ? "!" : "…"}</span>
        <div><strong>${title}</strong><span class="muted">${a?.record?.dish ? `“${esc(a.record.dish)}” · ` : ""}시작 ${when(u.created_at)} · ${cs.filter((c) => c[0] === "y").length} / ${cs.length} 항목 통과</span></div></div>
      <div class="progress"><div class="track"><div class="fill" style="width:${pct}%"></div></div>
        <small>조각 ${p.received ?? 0} / ${u.part_count} (${pct}%) · 마지막 조각 ${when(p.last_at)}</small></div>
      <ul class="checks">${cs.map(([st, t, d]) => `<li class="${st}"><span>${st === "y" ? "✓" : st === "n" ? "✕" : "…"}</span><span>${t}<small>${d}</small></span></li>`).join("")}</ul>
      <div class="path">
        <div class="stop"><b>1 · 휴대폰</b><span class="big">${mb(u.size_bytes)}</span><small>${u.part_count}조각으로 나눠 보냄</small></div>
        <div class="stop"><b>2 · 영상 서버 DB</b><span class="big">${u.state === "finalized" ? "확정" : "받는 중"}</span><small>upload_session · upload_part · media_input</small></div>
        <div class="stop"><b>3 · 앱 DB</b><span class="big">${a ? "기록에 연결" : "대기"}</span><small>record_video${a?.record?.client_id ? ` · 기록 <span class="mono">${esc(a.record.client_id)}</span>` : ""}</small></div>
      </div>
    </div>`;
  }

  function listTable(us) {
    if (!us.length) return `<div class="empty">비어 있음</div>`;
    const rows = us.map((u) => {
      if (outsideRecent(u)) return `<tr><td>-</td><td>${esc(u.app?.record?.dish)}</td><td>-</td><td>-</td><td><span class="pill w">최근 조회 범위 미확인</span></td></tr>`;
      const v = verdict(checks(u)), p = u.parts || {};
      const label = v === "ok" ? "저장 완료" : v === "bad" ? "확인 필요" : u.state === "receiving" ? "받는 중" : "진행 중";
      return `<tr><td>${when(u.created_at)}</td><td>${esc(u.app?.record?.dish || "-")}</td><td class="mono">${mb(u.size_bytes)}</td><td class="mono">${p.received ?? 0}/${u.part_count}</td><td><span class="pill ${v === "ok" ? "y" : v === "bad" ? "n" : "w"}">${label}</span></td></tr>`;
    }).join("");
    return `<div class="tbl"><table><thead><tr><th>시작</th><th>요리</th><th>크기</th><th>조각</th><th>상태</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function setLive(cls, text) { $("dot").className = "dot " + cls; $("liveText").textContent = text; }

  async function tick() {
    try {
      const r = await fetch(SRC + "?t=" + Date.now(), { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const d = await r.json();
      const time = freshness(d.generated_at, Date.now());
      if (!d.ok) setLive("err", `수집 실패: ${d.error || "알 수 없음"}`);
      else if (time.reason === "future") setLive("stale", "수집 시각이 미래입니다 · 시스템 시계를 확인하세요");
      else if (time.reason) setLive("stale", "수집 시각을 확인할 수 없습니다 · 수집기를 확인하세요");
      else if (time.ageMs > STALE_S * 1000) setLive("stale", `${Math.ceil(time.ageMs / 1000)}초 전 값 · 수집기가 멈췄는지 확인하세요`);
      else setLive("on", `실시간 · ${Math.floor(time.ageMs / 1000)}초 전 서버 DB 값`);
      if (!d.uploads) return;
      const key = JSON.stringify([d.uploads, d.totals]);
      if (key === lastShown) return;   // nothing changed: leave the page as it is
      lastShown = key;
      const t = d.totals || {};
      $("totals").innerHTML = `<span>앱 DB에서 보관 중으로 표시된 영상 <b>${t.videos_kept ?? 0}</b>개</span><span>앱 DB에 등록된 영상 <b>${t.videos_all ?? 0}</b>개</span>`;
      $("latest").innerHTML = latestCard(d.uploads[0]);
      $("list").innerHTML = listTable(d.uploads);
    } catch (e) {
      setLive("err", `서버 값을 읽지 못했습니다 (${e.message})`);
    }
  }
  tick();
  setInterval(tick, EVERY_MS);
})();
