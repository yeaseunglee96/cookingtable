/* 서버 화면의 지표 격자(2026-10-30 사용자 선택: 시안 A 벤토 히어로, 2026-11-01 '한눈에' 위젯 화면 추가).
   S15P31E109-847(2026-11-16): 고정 난수 예시 값을 버리고 팀 서버 수집기(tools/server_monitor/collect_server.py)가
   30초마다 쓰는 live/server.json의 실제 값을 보여 준다. 15초마다 다시 읽는다.
   - 구역(앱 서버·판독 Pod·판독 처리·Runpod 사용액)마다 따로 성공·실패한다. 못 읽은 구역은 예시 값 대신 "수집 실패: 이유"를 쓴다.
   - 수집기가 3분 넘게 파일을 새로 쓰지 않으면 모든 구역을 수집 실패로 보여 준다(오래된 값을 지금 값처럼 보이지 않게).
   app.js가 window.ServerBento.mount(칸, "glance"|"detail")로 붙이고, 화면을 떠나면 돌려받은 함수로 정리한다.
   그래프는 칸의 실제 픽셀 크기로 다시 그려 축 글자가 늘어나지 않게 한다. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const SRC = "live/server.json";
  const EVERY_MS = 15000, STALE_S = 180;
  const f0 = (x) => Math.round(x).toLocaleString("ko-KR");
  const f1 = (x) => (Math.round(x * 10) / 10).toLocaleString("ko-KR");
  const usd = (x) => `$${(Math.round(x * 100) / 100).toFixed(2)}`;
  const pad = (n) => String(n).padStart(2, "0");
  const KST = 9 * 3600e3;
  const hm = (ms) => { const d = new Date(ms + KST); return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`; };
  const md = (ms) => { const d = new Date(ms + KST); return `${d.getUTCMonth() + 1}/${d.getUTCDate()} ${hm(ms)}`; };
  const dur = (s) => { if (s == null) return "모름"; const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60); return h >= 24 ? `${Math.floor(h / 24)}일 ${h % 24}시간` : h ? `${h}시간 ${m}분` : `${m}분`; };
  const ago = (now, ms) => { const s = Math.max(0, Math.round((now - ms) / 1000)); return s < 90 ? `${s}초 전` : s < 5400 ? `${Math.round(s / 60)}분 전` : `${Math.round(s / 3600)}시간 전`; };

  // 실패 이유 코드 → 처음 보는 사람도 알 수 있는 말. 모르는 코드는 원래 이름을 그대로 보인다
  const ERROR_WORDS = {
    recipe_process_uncertain: "조리 과정을 확신하지 못해 단계를 만들지 않음",
    unknown: "이유 기록 없음",
  };
  const errWord = (c) => ERROR_WORDS[c] || c;
  const STATE_WORDS = { queued: "대기", running: "판독 중", publishing: "결과 저장 중", succeeded: "성공", failed: "실패" };

  // 판정: 좋음·주의·위험. 색만으로 구분하지 않도록 글자와 아이콘을 함께 쓴다.
  const ICON = {
    ok: "M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z",
    warn: "M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z",
    bad: "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z",
  };
  const WORD = { ok: "좋음", warn: "주의", bad: "위험" };
  const state = (s) => (s ? `<span class="state ${s}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[s]}"/></svg>${WORD[s]}</span>` : "");
  const level = (v, warn, bad) => (v == null ? null : v > bad ? "bad" : v > warn ? "warn" : "ok");
  const fail = (why) => `<p class="sv-fail" role="status"><b>수집 실패</b> ${esc(why)}</p>`;

  // ---------- 받은 값을 화면용으로 정리 ----------
  // 반환: {ok, why, host, probe, pods, billing, proc, at}. 각 구역은 {state:"ok"|"error", error, ...}
  function prepare(raw, loadError, now) {
    const down = (why) => ({ state: "error", error: why });
    if (!raw) {
      const why = loadError || "아직 값을 받지 못함";
      return { ok: false, why, host: down(why), probe: down(why), pods: down(why), billing: down(why), gpu: down(why), proc: down(why), at: null };
    }
    const at = Date.parse(raw.generated_at);
    const age = (now - at) / 1000;
    if (!(age < STALE_S)) {
      const why = `수집기가 ${Number.isFinite(age) ? dur(age) : "알 수 없는 시간"}째 값을 쓰지 않음(마지막 ${Number.isFinite(at) ? md(at) : "모름"})`;
      return { ok: false, why, host: down(why), probe: down(why), pods: down(why), billing: down(why), gpu: down(why), proc: down(why), at };
    }
    const r = raw.reader || {};
    const sec = (x) => (x && x.state === "ok" ? x : down((x && x.error) || "값 없음"));
    return { ok: true, host: sec(raw.host), probe: sec(r.probe), pods: sec(r.pods), billing: sec(r.billing), gpu: sec(r.gpu), proc: sec(raw.processing), podId: r.pod_id, at };
  }

  const series = (h, key) => (h.history || []).filter((p) => p[key] != null).map((p) => ({ t: Date.parse(p.t), v: p[key], max: p[`${key}_max`] }));
  // 24시간을 30분 칸 48개로 나눈 평균 CPU. 기록이 없는 칸은 null
  function halfHours(h, now) {
    const pts = series(h, "cpu"), start = now - 24 * 3600e3, out = [];
    for (let k = 0; k < 48; k++) {
      const a = start + k * 1800e3, b = a + 1800e3, inside = pts.filter((p) => p.t >= a && p.t < b);
      out.push({ a, b, v: inside.length ? inside.reduce((s, p) => s + p.v, 0) / inside.length : null, peak: inside.length ? Math.max(...inside.map((p) => p.max || p.v)) : null });
    }
    return out;
  }
  const readerPod = (pods) => (pods.state === "ok" ? (pods.pods || []).find((p) => p.reader) : null);
  const otherPods = (pods) => (pods.state === "ok" ? (pods.pods || []).filter((p) => !p.reader) : []);

  // 지금 볼 것: 실제 값에서만 만든다
  function alerts(S) {
    const out = [];
    if (!S.ok) return [{ s: "bad", t: `수집 실패: ${S.why}` }];
    const h = S.host, P = S.proc;
    if (S.probe.state === "ok" && !S.probe.up) out.push({ s: "bad", t: `판독 Pod가 응답하지 않습니다(${S.probe.reason}). 새 영상 판독이 멈춥니다.` });
    if (P.state === "ok" && P.new_path.today && P.new_path.today.failed) out.push({ s: "warn", t: `오늘 판독 실패 ${P.new_path.today.failed}건. 아래 실패 이유를 보세요.` });
    if (h.state === "ok") {
      if (level(h.mem_pct, 80, 90) !== "ok") out.push({ s: level(h.mem_pct, 80, 90), t: `앱 서버 메모리 ${f0(h.mem_pct)}%. 모자라면 서비스가 강제 종료됩니다.` });
      if (level(h.disk_pct, 80, 90) !== "ok") out.push({ s: level(h.disk_pct, 80, 90), t: `디스크 ${f0(h.disk_pct)}% 사용. 남은 공간 ${f0(h.disk_free_gb)}GB.` });
      if (level(h.cpu_pct, 70, 90) !== "ok" && h.cpu_pct != null) out.push({ s: level(h.cpu_pct, 70, 90), t: `앱 서버 CPU ${f0(h.cpu_pct)}%.` });
    }
    for (const [name, x] of [["앱 서버 자원", h], ["판독 Pod 응답", S.probe], ["Runpod Pod 정보", S.pods], ["판독 Pod GPU 지표", S.gpu], ["Runpod 사용액", S.billing], ["판독 처리", P]])
      if (x.state !== "ok") out.push({ s: "warn", t: `${name} 수집 실패: ${x.error}` });
    return out;
  }

  // ---------- 그래프(자세히): 시간 축 24시간, 칸 크기에 맞춰 그린다 ----------
  const live = {};
  let tip = null, lastS = null, lastNow = 0;
  function plotSeries(name) {
    if (!lastS || lastS.host.state !== "ok") return null;
    if (name === "cpu") return { pts: series(lastS.host, "cpu"), label: "CPU", thr: 70, thrText: "주의 70%" };
    if (name === "gpu") return { pts: series(lastS.host, "gpu"), label: "판독 Pod GPU 사용률", thr: null };
    return { pts: series(lastS.host, "mem"), label: "메모리", thr: 80, thrText: "경고 80%" };
  }
  function draw(el) {
    const S = plotSeries(el.dataset.series), W = el.clientWidth, H = el.clientHeight;
    if (!S || !W || !H) return;
    const L = 36, R = 8, T = 8, B = 22, end = lastNow, start = end - 24 * 3600e3;
    const pw = W - L - R, ph = H - T - B;
    const x = (t) => L + ((t - start) / (end - start)) * pw, y = (v) => T + (1 - Math.min(100, v) / 100) * ph;
    let g = "";
    for (const v of [0, 50, 100]) g += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}%</text>`;
    if (S.thr != null) g += `<line class="thr" x1="${L}" x2="${W - R}" y1="${y(S.thr)}" y2="${y(S.thr)}"/><text class="note thr-t" x="${W - R - 4}" y="${y(S.thr) - 6}" text-anchor="end">${S.thrText}</text>`;
    const pts = S.pts.filter((p) => p.t >= start);
    let d = "";
    pts.forEach((p, i) => { d += `${i && p.t - pts[i - 1].t <= 11 * 60e3 ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`; }); // 10분 넘게 빈 곳은 끊는다
    if (d) g += `<path class="ln" d="${d}"/><circle class="end" r="4" cx="${x(pts[pts.length - 1].t)}" cy="${y(pts[pts.length - 1].v)}"/>`;
    else g += `<text class="ax" x="${L + pw / 2}" y="${T + ph / 2}" text-anchor="middle">아직 5분 기록이 없습니다</text>`;
    [0, 6, 12, 18].forEach((k) => { const t = start + k * 3600e3; g += `<text class="ax" x="${x(t)}" y="${H - 4}" text-anchor="${k ? "middle" : "start"}">${hm(t)}</text>`; });
    g += `<text class="ax" x="${x(end)}" y="${H - 4}" text-anchor="end">지금</text>`;
    el.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="최근 24시간 ${esc(S.label)} 그래프">${g}<line class="cross" y1="${T}" y2="${T + ph}" x1="-9" x2="-9" opacity="0"/><circle class="hover" r="0" cx="-9" cy="-9"/></svg>`;
    live[el.dataset.series] = { S, x, y, pts };
  }
  function onMove(e) {
    const el = e.target.closest && e.target.closest(".sb .plot");
    document.querySelectorAll(".sb .plot").forEach((p) => { if (p !== el) { const l = p.querySelector(".cross"); if (l) { l.setAttribute("opacity", 0); p.querySelector(".hover").setAttribute("r", 0); } } });
    const c = el && live[el.dataset.series];
    if (!c || !c.pts.length) { if (tip) tip.classList.remove("on"); return; }
    const vx = e.clientX - el.getBoundingClientRect().left;
    let i = 0, best = 1e9; c.pts.forEach((p, k) => { const dd = Math.abs(c.x(p.t) - vx); if (dd < best) { best = dd; i = k; } });
    const p = c.pts[i];
    const l = el.querySelector(".cross"); l.setAttribute("x1", c.x(p.t)); l.setAttribute("x2", c.x(p.t)); l.setAttribute("opacity", 1);
    const dot = el.querySelector(".hover"); dot.setAttribute("r", 5); dot.setAttribute("cx", c.x(p.t)); dot.setAttribute("cy", c.y(p.v));
    tip.innerHTML = `${hm(p.t)}~${hm(p.t + 300e3)} 평균<br>${esc(c.S.label)} <b>${f1(p.v)}%</b>${p.max != null ? ` <span class="soft">· 5분 중 최고 ${f0(p.max)}%</span>` : ""}`;
    tip.style.left = `${Math.min(innerWidth - 260, e.clientX + 14)}px`; tip.style.top = `${e.clientY + 14}px`; tip.classList.add("on");
  }

  // 24시간 CPU 점 격자: 한 점 = 30분, 한 줄 = 6시간. 회색 테두리 점 = 기록 없음
  function heat(S, now) {
    const cells = halfHours(S.host, now);
    let h = "";
    for (let r = 0; r < 4; r++) {
      let row = "";
      for (const c of cells.slice(r * 12, r * 12 + 12)) {
        row += c.v == null ? `<i class="none" title="${hm(c.a)}~${hm(c.b)} 기록 없음"></i>`
          : `<i style="opacity:${(0.12 + (c.v / 100) * 0.88).toFixed(2)}" title="${hm(c.a)}~${hm(c.b)} 평균 CPU ${f0(c.v)}% · 최고 ${f0(c.peak)}%"></i>`;
      }
      h += `<span class="dl">${hm(cells[r * 12].a)}부터</span><div class="dots">${row}</div>`;
    }
    return `<div class="heatmap">${h}<span></span><div class="dticks"><span>+0</span><span>+2시간</span><span>+4시간</span><span style="text-align:right">+6시간</span></div></div>`;
  }

  // 디스크 원: 두꺼운 테두리가 찬 만큼 돈다(12시 방향에서 시계 방향), 빨간 눈금 = 경고선
  function ring(pct, warn = 80) {
    const r = 50, C = 2 * Math.PI * r, a = (warn / 100) * 2 * Math.PI - Math.PI / 2;
    const tick = (k) => [60 + Math.cos(a) * k, 60 + Math.sin(a) * k].map((v) => v.toFixed(1));
    const [x1, y1] = tick(r - 13), [x2, y2] = tick(r + 13);
    return `<svg class="ring" viewBox="0 0 120 120" role="img" aria-label="디스크 ${f0(pct)}% 사용">
      <circle class="ring-bg" cx="60" cy="60" r="${r}"/>
      <circle class="ring-fg" cx="60" cy="60" r="${r}" stroke-dasharray="${((pct / 100) * C).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 60 60)"/>
      <line class="ring-warn" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>
      <text x="60" y="68" text-anchor="middle">${f0(pct)}%</text></svg>`;
  }

  // ---------- 조각: 두 화면이 같이 쓰는 글 ----------
  function probeLine(S) {
    const p = S.probe;
    if (p.state !== "ok") return { s: null, word: "확인 실패", sub: `수집 실패: ${p.error}` };
    return p.up ? { s: "ok", word: "켜짐", sub: `판독 주소가 응답함(코드 ${p.code} · ${f1(p.ms / 1000)}초)` }
      : { s: "bad", word: "응답 없음", sub: p.reason };
  }
  function podLine(S) {
    if (S.pods.state !== "ok") return `Pod 정보 수집 실패: ${S.pods.error}`;
    const r = readerPod(S.pods);
    if (!r) return S.podId ? `판독 Pod(${S.podId})가 Runpod 목록에 없음(꺼졌거나 다른 Pod로 바뀜)` : "판독 Pod를 가릴 주소 설정이 없음";
    return `${r.gpu || "GPU 모름"}${r.gpu_count > 1 ? ` × ${r.gpu_count}` : ""} · 시간당 ${r.usd_per_hour == null ? "모름" : usd(r.usd_per_hour)} · ${dur(r.elapsed_s)} 켜짐`;
  }
  // 판독 Pod가 올린 가중치(S15P31E109-871). 경로 폴더 이름으로 어떤 학습 판인지 알려 준다
  const MODEL_NAMES = { "hf-871": "구간 묶기까지 추가 학습한 27B (871, 11/17 교체)", "hf-793": "판독만 학습한 27B (793)" };
  function modelLine(r) {
    if (!r || !("model_path" in r)) return "";
    if (!r.model_path) return "판독 모델 공식 Qwen 27B FP8(학습 전)";
    const dir = (r.model_path.match(/\/(hf-[^/]+)\//) || [])[1];
    return `판독 모델 ${MODEL_NAMES[dir] || r.model_path}`;
  }
  // 판독 Pod GPU(S15P31E109-851). Runpod의 memoryUtilization은 VRAM 점유율이 아니라 메모리 대역폭 사용률이다
  // S15P31E109-933: VRAM은 Runpod API에 없어 판독 Pod가 nvidia-smi로 재서 직접 보낸다(90초 넘은 값은 수집기가 버림)
  const vramLine = (g) => g.vram_used_gib == null ? "VRAM 미수집(Pod 보고 없음)" : `VRAM ${f1(g.vram_used_gib)} / ${f1(g.vram_total_gib)}GiB(Pod 직접 측정 ${g.vram_age_s}초 전)`;
  function gpuLine(S) {
    const g = S.gpu;
    if (g.state !== "ok") return `GPU 지표 수집 실패: ${g.error}`;
    return `메모리 대역폭 사용률 ${f0(g.mem_bw_pct)}% · ${g.temp_c == null ? "온도 모름" : `${f0(g.temp_c)}°C`} · ${g.power_w == null ? "전력 모름" : `${f0(g.power_w)}W`} · Runpod 측정 ${g.age_s == null ? "시각 모름" : g.age_s < 90 ? `${g.age_s}초 전` : `${Math.round(g.age_s / 60)}분 전`}`;
  }
  function procCounts(P) {
    return `<div class="sv-counts">${[["진행 중", P.running, ""], ["성공", P.succeeded, ""], ["실패", P.failed, P.failed ? "bad" : ""]]
      .map(([k, v, c]) => `<div class="${c}"><span>${k}</span><b>${f0(v)}</b><small>건</small></div>`).join("")}</div>`;
  }
  function procNotes(P) {
    const n = P.new_path, l = P.legacy, sp = P.speed;
    const reasons = Object.entries(n.failed_by_code || {}).sort((a, b) => b[1] - a[1]);
    return `<ul class="sv-notes">
      <li>오늘(한국 시간 0시부터) 성공 ${f0(n.today.succeeded)}건 · 실패 ${f0(n.today.failed)}건</li>
      ${reasons.length ? `<li>실패 이유: ${reasons.map(([c, k]) => `${esc(errWord(c))} <span class="mono">${esc(c)}</span> ${f0(k)}건`).join(", ")}</li>` : ""}
      <li>처리 속도: ${sp.median_s_per_min == null ? "아직 성공한 판독이 없음" : `영상 1분당 약 ${f0(sp.median_s_per_min)}초(성공 ${f0(sp.n)}건의 가운데 값, 낮을수록 빠름)`}</li>
      <li class="soft">새 분석 경로 요청(성공 ${f0(n.by_state.succeeded || 0)} · 실패 ${f0(n.by_state.failed || 0)})과 이전 판독(성공 ${f0(l.ok + l.empty)} · 실패 ${f0(l.unread)})을 더한 값입니다. Claude·Sonnet 시험 판독은 뺐습니다.</li>
    </ul>`;
  }

  // ---------- 자세히(벤토) ----------
  function html(S, now) {
    const h = S.host, P = S.proc, al = alerts(S), pr = probeLine(S);
    const hostCard = (cls, title, body) => `<section class="t ${cls}">${body(title)}</section>`;
    const jobs = `<section class="t jobs"><div class="head"><span class="name">판독 처리</span><span class="k">새 분석 경로 + 이전 판독 · 15초마다 갱신</span></div>
      ${P.state !== "ok" ? fail(P.error) : `${procCounts(P)}
        ${P.new_path.running.length ? `<ul class="queue">${P.new_path.running.map((j, i) => `<li><span class="qn">${i + 1}</span><span>${esc(STATE_WORDS[j.state] || j.state)}${j.stage ? ` · ${esc(j.stage)}` : ""}${j.total ? ` · ${f0(j.done || 0)}/${f0(j.total)}` : ""}</span><span class="k">${md(Date.parse(j.accepted_at))} 요청 · ${ago(now, Date.parse(j.accepted_at))}</span></li>`).join("")}</ul>` : `<p class="sub">지금 판독 중인 영상이 없습니다.</p>`}
        <div class="sub"><b>최근 끝난 판독</b></div>
        <ul class="queue">${P.new_path.recent.map((j) => `<li><span class="qn ${j.state === "failed" ? "bad" : ""}">${j.state === "failed" ? "!" : "✓"}</span><span>${j.state === "failed" ? `실패 · ${esc(errWord(j.error || "unknown"))}` : "성공"}</span><span class="k">${md(Date.parse(j.finished_at))} · 걸린 시간 ${dur(j.wall_s)}</span></li>`).join("") || `<li><span></span><span class="sub">아직 없음</span><span></span></li>`}</ul>
        ${procNotes(P)}`}</section>`;
    const heatCard = `<section class="t heat"><div class="head"><span class="name">24시간 CPU</span><span class="k">한 점 = 30분 · 진할수록 바쁨 · 마우스를 올리면 값</span></div>
      ${h.state !== "ok" ? fail(h.error) : `${heat(S, now)}<div class="foot"><span class="sub">앱 서버(팀 운영 서버) CPU ${h.ncpu}코어 평균. 수집을 시작하기 전 시간은 빈 점입니다.</span><span class="k">지금 ${h.cpu_pct == null ? "–" : `${f0(h.cpu_pct)}%`}</span></div>`}</section>`;
    const cpuCard = hostCard("burst", "CPU", () => `<div class="head"><div><span class="name">앱 서버 CPU</span><div class="v">${h.state === "ok" && h.cpu_pct != null ? `${f0(h.cpu_pct)}<small>%</small>` : "–"}</div></div>${h.state === "ok" ? state(level(h.cpu_pct, 70, 90)) : ""}</div>
      ${h.state !== "ok" ? fail(h.error) : `<div class="plot" data-series="cpu"></div><div class="sub">5분 평균. 1분 평균 부하 ${f1(h.load1)}(코어 ${h.ncpu}개). 다른 손님 서버에 빼앗긴 CPU ${f1(h.steal_pct || 0)}% — 이 값이 계속 크면 클라우드가 CPU를 묶고 있다는 뜻입니다.</div>`}`);
    const memCard = hostCard("mem", "메모리", () => `<div class="head"><div><span class="name">메모리</span><div class="v">${h.state === "ok" ? `${f1(h.mem_used_gb)}<small>/ ${f1(h.mem_total_gb)}GB (${f0(h.mem_pct)}%)</small>` : "–"}</div></div>${h.state === "ok" ? state(level(h.mem_pct, 80, 90)) : ""}</div>
      ${h.state !== "ok" ? fail(h.error) : `<div class="plot" data-series="mem"></div><div class="sub">빨간 점선을 넘기면 위험. 모자라면 프로세스가 강제 종료(OOM)됩니다. 디스크로 밀려난 메모리(스왑) ${f1(h.swap_used_gb)}GB.</div>`}`);
    const g = S.gpu;
    const gpuCard = `<section class="t gpu"><div class="head"><div><span class="name">판독 Pod GPU 사용률</span><div class="v">${g.state === "ok" ? `${f0(g.util_pct)}<small>%</small>` : "–"}</div></div><span class="k">Runpod 측정값 · 30초마다 · 5분 평균 그래프</span></div>
      ${g.state !== "ok" ? fail(g.error) : `<div class="plot" data-series="gpu"></div><div class="sub">${esc(gpuLine(S))}. 메모리 대역폭 사용률은 GPU 메모리를 읽고 쓰는 바쁜 정도이고, 모델이 차지한 VRAM 양이 아닙니다. ${esc(vramLine(g))}.</div>`}</section>`;
    const others = otherPods(S.pods);
    const podCard = `<section class="t reqs"><div class="head"><div><span class="name">판독 서버(Runpod)</span><div class="v">${esc(pr.word)}</div></div>${state(pr.s)}</div>
      <div class="sub">${esc(pr.sub)}</div><div class="sub">${esc(podLine(S))}</div>
      ${others.length ? `<div class="sub"><b>그 밖에 켜진 Pod ${others.length}개</b>(실험용, 판독과 무관하지만 비용이 나감)</div><ul class="queue">${others.map((p) => `<li><span class="qn">·</span><span>${esc(p.name || p.id)} · ${esc(p.gpu || "GPU 모름")}</span><span class="k">시간당 ${p.usd_per_hour == null ? "모름" : usd(p.usd_per_hour)} · ${dur(p.elapsed_s)}</span></li>`).join("")}</ul>` : ""}
      <div class="foot"><div><span class="name">Runpod 사용액</span>${S.billing.state !== "ok" ? fail(S.billing.error) : `<div class="v">${usd(S.billing.usd_today)}<small>오늘</small> ${usd(S.billing.usd_week)}<small>이번 주</small></div><div class="sub">청구 API 기준(한국 시간 0시·월요일 0시부터, ${S.billing.through ? `${md(Date.parse(S.billing.through))}까지 집계` : "집계 시각 모름"}). Pod GPU·디스크·저장소를 모두 더한 값입니다.${S.pods.state === "ok" ? ` 지금 켜진 Pod 전체 시간당 ${usd(S.pods.usd_per_hour)}.` : ""}</div>`}</div></div></section>`;
    const diskCard = `<section class="t disk"><div class="head"><span class="name">디스크</span>${h.state === "ok" ? state(level(h.disk_pct, 80, 90)) : ""}</div>
      ${h.state !== "ok" ? fail(h.error) : `<div class="ringrow">${ring(h.disk_pct)}<div><div class="v">${f0(h.disk_used_gb)}<small>/ ${f0(h.disk_total_gb)}GB</small></div><div class="sub">남은 공간 ${f0(h.disk_free_gb)}GB · 빨간 눈금 = 경고 80%</div></div></div>`}</section>`;
    const alertCard = `<section class="t dark alert"><span class="name">지금 볼 것</span><div class="v">${al.length}<small>건</small></div>
      <ul class="sv-alerts">${al.map((a) => `<li>${esc(a.t)}</li>`).join("") || "<li>문제 없음</li>"}</ul>
      <div class="foot"><span class="pill ${al.length ? "warn" : ""}">${al.length ? "확인 필요" : "정상"}</span><span class="k">${S.at ? `${ago(now, S.at)} 수집` : ""}</span></div></section>`;
    return `<div class="sb">${jobs}${heatCard}${cpuCard}${memCard}${gpuCard}${podCard}${diskCard}${alertCard}</div>`;
  }

  // ---------- 한눈에(위젯) ----------
  function widgets(S, now) {
    const W = window.Widgets, h = S.host, P = S.proc, al = alerts(S), pr = probeLine(S);
    const hostFail = h.state !== "ok" ? `<p class="w-sub sv-fail-w">수집 실패: ${esc(h.error)}</p>` : "";
    const cells = h.state === "ok" ? halfHours(h, now) : [];
    const rows = [];
    for (let r = 0; r < 4 && cells.length; r++) rows.push({ label: hm(cells[r * 12].a), cells: cells.slice(r * 12, r * 12 + 12).map((c) => ({ v: c.v == null ? 0 : c.v / 100, accent: c.peak != null && c.peak >= 80, title: c.v == null ? `${hm(c.a)}~${hm(c.b)} 기록 없음` : `${hm(c.a)}~${hm(c.b)} 평균 CPU ${f0(c.v)}% · 최고 ${f0(c.peak)}%` })) });
    const rp = readerPod(S.pods);
    return `<div class="w" data-w-server>
      ${W.card({ title: "앱 서버 CPU", state: h.state === "ok" ? level(h.cpu_pct, 70, 90) : null, aside: h.state === "ok" ? null : "수집 실패" }, h.state !== "ok" ? hostFail : `${W.big(Math.round(h.cpu_pct || 0), "%")}<div class="w-sub">${h.ncpu}코어 · 1분 부하 ${f1(h.load1)} · 빼앗긴 CPU ${f1(h.steal_pct || 0)}%</div>${W.gauge((h.cpu_pct || 0) / 100, { safe: 0.7 })}`)}
      ${W.card({ title: "판독 처리", span: 2, live: P.state === "ok" ? (P.running ? "on" : "off") : null, aside: P.state === "ok" ? "새 분석 경로 + 이전 판독" : "수집 실패" }, P.state !== "ok" ? `<p class="w-sub sv-fail-w">수집 실패: ${esc(P.error)}</p>` : `${procCounts(P)}${procNotes(P)}`)}
      ${W.card({ title: "메모리", state: h.state === "ok" ? level(h.mem_pct, 80, 90) : null, aside: h.state === "ok" ? null : "수집 실패" }, h.state !== "ok" ? hostFail : W.ring(h.mem_pct / 100, `<b class="w-num"><span data-w-to="${h.mem_used_gb.toFixed(1)}" data-w-dec="1">${f1(h.mem_used_gb)}</span><small> / ${f0(h.mem_total_gb)}GB</small></b><span>${f0(h.mem_pct)}% · 경고 80%<br>스왑 ${f1(h.swap_used_gb)}GB</span>`, { thr: 0.8 }))}
      ${W.card({ title: "판독 서버(Runpod)", live: pr.s === "ok" ? "on" : pr.s === "bad" ? "off" : null, state: pr.s }, `<div class="w-big">${esc(pr.word)}</div><div class="w-sub">${esc(pr.sub)}</div><div class="w-sub">${esc(podLine(S))}</div>${modelLine(rp) ? `<div class="w-sub">${esc(modelLine(rp))}</div>` : ""}${rp ? `<div class="w-sub">Pod 이름 ${esc(rp.name || rp.id)} · 지금까지 약 ${rp.usd_so_far == null ? "모름" : usd(rp.usd_so_far)}</div>` : ""}`)}
      ${W.card({ title: "디스크", state: h.state === "ok" ? level(h.disk_pct, 80, 90) : null, aside: h.state === "ok" ? null : "수집 실패" }, h.state !== "ok" ? hostFail : `${W.meters([
        { name: "전체 사용", value: `${f0(h.disk_used_gb)} / ${f0(h.disk_total_gb)}GB`, frac: h.disk_pct / 100, thr: 0.8, accent: true, icon: "disk" },
      ])}<div class="w-sub" style="margin-top:12px">남은 공간 ${f0(h.disk_free_gb)}GB · 빨간 눈금 = 경고 80%</div>`)}
      ${W.card({ title: "24시간 CPU", span: 2, aside: h.state === "ok" ? "한 점 = 30분 · 진할수록 바쁨" : "수집 실패" }, h.state !== "ok" ? hostFail : `<div class="w-side"><b class="w-num" data-w-to="${Math.round(h.cpu_pct || 0)}">${f0(h.cpu_pct || 0)}</b><span>지금 %</span></div>${W.dots(rows, ["+0", "+2h", "+4h", "+6h"])}<div class="w-legend"><span><i></i>30분 평균(줄 앞 시각부터 6시간)</span><span><i class="job"></i>그 30분 중 순간 80% 넘음</span></div>`)}
      ${W.card({ title: "Runpod 사용액", night: true, aside: S.billing.state === "ok" ? "청구 API" : "수집 실패" }, S.billing.state !== "ok" ? `<p class="sv-fail-w">수집 실패: ${esc(S.billing.error)}</p>` : `<div class="w-big w-num">${usd(S.billing.usd_today)}<small>오늘</small></div><p>이번 주(월요일 0시부터) ${usd(S.billing.usd_week)}${S.pods.state === "ok" ? ` · 지금 켜진 Pod 시간당 ${usd(S.pods.usd_per_hour)}` : ""}</p><p class="w-sub">${S.billing.through ? `${md(Date.parse(S.billing.through))}까지 집계` : ""}</p>`)}
      ${W.card({ title: "판독 Pod GPU", live: S.gpu.state === "ok" ? (S.gpu.util_pct > 0 ? "on" : "off") : null, aside: S.gpu.state === "ok" ? "Runpod 측정" : "수집 실패" }, S.gpu.state !== "ok" ? `<p class="w-sub sv-fail-w">수집 실패: ${esc(S.gpu.error)}</p>` : `${W.big(Math.round(S.gpu.util_pct), "%")}<div class="w-sub">GPU 사용률 · ${esc(gpuLine(S))}</div><div class="w-sub">${esc(vramLine(S.gpu))}</div>`)}
      ${W.card({ title: "지금 볼 것", span: 2, aside: S.at ? `${ago(now, S.at)} 수집` : "" }, `<div class="w-big w-num">${al.length}<small>건</small></div><ul class="sv-alerts">${al.map((a) => `<li class="${a.s}">${esc(a.t)}</li>`).join("") || "<li>문제 없음</li>"}</ul>`)}
    </div>`;
  }

  // ---------- 붙이기: 읽기 → 그리기 → 15초마다 다시 ----------
  // 대시보드 주소는 Nginx가 1분에 30건(순간 40건)으로 묶는다. 처음 화면을 열 때 파일 수십 개와 함께 읽다가 429를 받기 쉬워,
  // 실패하면 5초 뒤에 다시 읽고, 직전에 받은 값은 지우지 않는다(3분이 지나면 prepare가 멈춤으로 표시한다).
  const RETRY_MS = 5000, FRESH_MS = 10000;
  let raw = null, loadError = null, loadedAt = 0, introShown = false;
  async function load() {
    try {
      const res = await fetch(SRC, { cache: "no-store" });
      if (!res.ok) throw new Error(res.status === 404 ? "live/server.json이 없음(수집기가 설치되지 않았거나 이 주소에는 수집기가 없음)"
        : res.status === 429 ? "live/server.json 요청이 잠시 막힘(429, 대시보드 요청 한도). 5초 뒤 다시 읽습니다" : `live/server.json 응답 ${res.status}`);
      raw = await res.json(); loadError = null; loadedAt = Date.now();
      return true;
    } catch (e) {
      loadError = e instanceof SyntaxError ? "live/server.json 해석 실패" : e.message && e.message.startsWith("live/") ? e.message : "live/server.json을 읽지 못함(연결 실패)";
      return false;
    }
  }
  // 그림 아래 캡션: 개요 화면 그림(.ov-fig figcaption)과 같은 형식 "그림 N. 무엇 · 시각 기준"(S15P31E109-849)
  function caption(S, mode) {
    const what = mode === "detail" ? "앱 서버 24시간 추이와 판독·Runpod 상세" : "앱 서버·판독 Pod·판독 처리·Runpod 사용액";
    return `<p class="sv-cap">그림 ${mode === "detail" ? 2 : 1}. ${what} · ${S.at ? `${md(S.at)} 수집 기준` : "수집 시각 모름"}</p>`;
  }
  function mount(host, mode) {
    let stopView = () => {}, timer = null, gone = false;
    const paint = () => {
      stopView();
      lastNow = Date.now(); lastS = prepare(raw, raw ? null : loadError, lastNow);
      host.innerHTML = (mode === "detail" ? html(lastS, lastNow) : widgets(lastS, lastNow)) + caption(lastS, mode);
      stopView = mode === "detail" ? bindDetail(host) : bindGlance(host);
    };
    if (raw || loadError) paint(); else host.innerHTML = `<p class="sub">서버 값을 읽는 중…</p>`;
    // 같은 화면을 곧바로 다시 그릴 때(공개 경로 확인이 끝날 때 등)는 방금 받은 값을 쓰고 새로 요청하지 않는다
    const tick = async () => {
      const ok = Date.now() - loadedAt < FRESH_MS && raw ? true : await load();
      if (gone) return;
      paint(); timer = setTimeout(tick, ok ? EVERY_MS : RETRY_MS);
    };
    tick();
    return () => { gone = true; clearTimeout(timer); stopView(); };
  }
  function bindGlance(root) {
    const W = window.Widgets;
    const stop = W.intro(root, !introShown); introShown = true; // 다시 그릴 때는 움직임을 반복하지 않는다
    return stop;
  }
  function bindDetail(root) {
    if (!tip) { tip = document.createElement("div"); tip.className = "sb-tip"; document.body.appendChild(tip); }
    const plots = [...root.querySelectorAll(".sb .plot")];
    const ro = new ResizeObserver((es) => es.forEach((e) => draw(e.target)));
    plots.forEach((p) => ro.observe(p));
    document.addEventListener("pointermove", onMove);
    return () => { ro.disconnect(); document.removeEventListener("pointermove", onMove); tip.classList.remove("on"); };
  }
  window.ServerBento = { mount, prepare, html, widgets, caption, alerts, halfHours, _errWord: errWord };
})();
