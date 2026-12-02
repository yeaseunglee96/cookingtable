/* 서버 지표 화면 시안 5개. 값은 모두 예시(고정 난수)이고 실제 서버 값이 아니다. 고른 뒤 app.js의 서버 화면에 옮긴다. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // ---------- 예시 데이터: 24시간, 5분 간격 288점 ----------
  let seed = 109;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const N = 288, STEP = 5;
  const jobs = [[30, 52], [96, 120], [150, 160], [200, 236], [262, 288]]; // 방법론 체크가 돈 구간(점 번호)
  const inJob = (i) => jobs.some(([a, b]) => i >= a && i < b);
  const cpu = [], burst = [], mem = [], p95 = [], rps = [], err = [];
  let b = 100;
  for (let i = 0; i < N; i++) {
    const c = inJob(i) ? 70 + rnd() * 25 : 8 + rnd() * 14;
    cpu.push(c);
    b = Math.max(0, Math.min(100, b + (c > 20 ? -(c - 20) * 0.019 : (20 - c) * 0.1)));
    burst.push(b);
    mem.push(inJob(i) ? 62 + rnd() * 14 : 38 + rnd() * 6);
    const hour = (i * STEP) / 60, day = hour > 9 && hour < 22 ? 1 : 0.3;
    rps.push(day * (6 + rnd() * 8));
    p95.push(160 + (inJob(i) ? 220 : 0) + rnd() * 80);
    err.push(inJob(i) && rnd() > 0.8 ? 0.4 + rnd() : rnd() * 0.15);
  }
  const last = (a) => a[a.length - 1];
  const NOW = {
    cpu: last(cpu), burst: last(burst), mem: last(mem), memGb: (last(mem) / 100) * 4, disk: 58, diskGb: 46, diskAll: 80,
    p95: last(p95), rps: last(rps), err: 0.12, queue: 3, wait: 6.4, rtf: 1.8, oom: 0, restarts: 0, net: 41, netAll: 3072, peakMem: 1.9,
  };
  const t = (i) => { const m = i * STEP, h = Math.floor(m / 60) % 24; return `${String(h).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };
  const f0 = (x) => Math.round(x).toLocaleString("ko-KR");
  const f1 = (x) => (Math.round(x * 10) / 10).toLocaleString("ko-KR");

  // 판정: 좋음·주의·위험. 색만으로 구분하지 않도록 글자와 아이콘을 함께 쓴다.
  const ICON = {
    ok: "M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z",
    warn: "M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z",
    bad: "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z",
  };
  const WORD = { ok: "좋음", warn: "주의", bad: "위험" };
  const state = (s, word = WORD[s]) => `<span class="state ${s}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[s]}"/></svg>${word}</span>`;
  const judge = { burst: NOW.burst < 20 ? "bad" : NOW.burst < 40 ? "warn" : "ok", mem: NOW.mem > 90 ? "bad" : NOW.mem > 80 ? "warn" : "ok", disk: NOW.disk > 90 ? "bad" : NOW.disk > 80 ? "warn" : "ok",
    p95: NOW.p95 > 1000 ? "bad" : NOW.p95 > 500 ? "warn" : "ok", err: NOW.err > 1 ? "bad" : NOW.err > 0.5 ? "warn" : "ok", queue: NOW.queue > 8 ? "bad" : NOW.queue > 4 ? "warn" : "ok", cpu: NOW.cpu > 90 ? "warn" : "ok" };

  // ---------- 그래프 ----------
  let gid = 0;
  const charts = {};
  function line(data, o = {}) {
    const W = o.w || 600, H = o.h || 160, max = o.max ?? 100, min = o.min ?? 0, pad = o.axis ? 28 : 2, top = 6;
    const x = (i) => pad + (i / (data.length - 1)) * (W - pad - 2), y = (v) => top + (1 - (v - min) / (max - min)) * (H - top - (o.axis ? 18 : 2));
    const d = data.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    const id = `c${++gid}`;
    charts[id] = { data, x, y, W, unit: o.unit || "", label: o.label || "", fmt: o.fmt || f0 };
    let g = "";
    if (o.axis) {
      for (const v of o.ticks || [0, 50, 100]) g += `<line class="grid-line" x1="${pad}" x2="${W}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${pad - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
      for (const i of [0, 72, 144, 216, 287]) g += `<text class="ax" x="${x(i)}" y="${H - 2}" text-anchor="middle">${i === 287 ? "지금" : t(i)}</text>`;
    }
    if (o.band) g += `<rect class="band" x="${pad}" width="${W - pad - 2}" y="${y(o.band[1])}" height="${y(o.band[0]) - y(o.band[1])}"/>`;
    if (o.jobs) for (const [a, bb] of jobs) g += `<rect class="band" x="${x(a)}" width="${x(Math.min(bb, N - 1)) - x(a)}" y="${top}" height="${H - top - (o.axis ? 18 : 2)}"/>`;
    if (o.thr != null) g += `<line class="thr" x1="${pad}" x2="${W}" y1="${y(o.thr)}" y2="${y(o.thr)}"/>`;
    const area = o.area ? `<path class="area" d="${d}L${x(data.length - 1)},${y(min)}L${x(0)},${y(min)}Z"/>` : "";
    return `<svg class="chart" data-chart="${id}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.label || "")} 24시간 추이">${g}${area}<path class="ln${o.acc ? " acc" : ""}" d="${d}"/><line class="cross" y1="0" y2="${H}" x1="-9" x2="-9" opacity="0"/><circle r="0" cx="-9" cy="-9" fill="var(--on-surface)" stroke="var(--surface)" stroke-width="2"/></svg>`;
  }
  const tip = document.createElement("div"); tip.className = "tip"; document.body.appendChild(tip);
  document.addEventListener("pointermove", (e) => {
    const svg = e.target.closest && e.target.closest("svg[data-chart]");
    document.querySelectorAll("svg[data-chart] .cross").forEach((l) => { if (!svg || !svg.contains(l)) { l.setAttribute("opacity", 0); l.nextElementSibling.setAttribute("r", 0); } });
    if (!svg) { tip.classList.remove("on"); return; }
    const c = charts[svg.dataset.chart], r = svg.getBoundingClientRect();
    const vx = ((e.clientX - r.left) / r.width) * c.W;
    let i = 0, best = 1e9; c.data.forEach((_, k) => { const dd = Math.abs(c.x(k) - vx); if (dd < best) { best = dd; i = k; } });
    const l = svg.querySelector(".cross"); l.setAttribute("x1", c.x(i)); l.setAttribute("x2", c.x(i)); l.setAttribute("opacity", 1);
    const dot = l.nextElementSibling; dot.setAttribute("r", 4); dot.setAttribute("cx", c.x(i)); dot.setAttribute("cy", c.y(c.data[i]));
    tip.innerHTML = `${i === N - 1 ? "지금" : t(i)}${inJob(i) ? " · 방법론 체크 중" : ""}<br>${esc(c.label)} <b>${c.fmt(c.data[i])}${c.unit}</b>`;
    tip.style.left = `${Math.min(innerWidth - 200, e.clientX + 14)}px`; tip.style.top = `${e.clientY + 14}px`; tip.classList.add("on");
  });

  // 24시간 CPU 점 격자: 한 점 = 30분, 진할수록 바쁨
  function heat(cols = 24) {
    const per = N / 48; let h = "";
    for (let k = 0; k < 48; k++) {
      const v = cpu.slice(k * per, (k + 1) * per).reduce((a, x) => a + x, 0) / per;
      h += `<i style="opacity:${(0.12 + (v / 100) * 0.88).toFixed(2)}" title="${t(k * per)} 평균 CPU ${f0(v)}%"></i>`;
    }
    return `<div class="dots" style="grid-template-columns:repeat(${cols},1fr)">${h}</div>`;
  }
  function bars() {
    const tail = rps.slice(-9), mx = Math.max(...tail);
    return `<div class="bars" aria-hidden="true">${tail.map((v, k) => `<span class="${k === 8 ? "hi" : v < mx * 0.5 ? "lo" : ""}" style="height:${18 + (v / mx) * 70}px"></span>`).join("")}</div>`;
  }
  const STAGES = [["대기열", 6.4, "분 대기"], ["영상 풀기", 0.42, "× 실시간"], ["특징 추출", 0.61, "× 실시간"], ["KTS·창 변화", 0.18, "× 실시간"], ["TCN·평가", 0.59, "× 실시간"]];
  function jobCard() {
    return `<div class="float">
      <div class="k"><span>방법론 체크</span><span class="dot-sep"></span><span>TCN 폭 32</span><span style="margin-left:auto">대기 ${NOW.queue}건</span></div>
      <div class="job"><div class="k">대기 · 14:02 요청</div><div class="title">영상 B-07, B-08 · 비교 방법 3개</div></div>
      <div class="job run"><div class="k"><span>실행 중</span><span class="dot-sep"></span><span>4단계 중 3단계</span><span style="margin-left:auto">03:41 경과</span></div>
        <div class="title">영상 A-12 (5분 12초) · KTS 비율 4</div>
        <div class="stages"><span class="done"></span><span class="done"></span><span class="now"></span><span></span></div>
        <div class="k"><span>최대 메모리 ${f1(NOW.peakMem)}GB</span><span class="dot-sep"></span><span>영상 1초당 ${f1(NOW.rtf)}초</span></div></div>
    </div>`;
  }
  const head = (title, extra = "") => `<header class="sv-head"><h1>${title}<span class="sample">예시 값</span></h1><span class="meta">k15e109 · Lightsail · 5분 간격 · 마지막 갱신 14:05 ${extra}</span></header>`;

  // ---------- 타일 조각 ----------
  const T = {
    cpu: (cls = "") => `<section class="t ${cls}"><div class="k">CPU 사용률 · 지금</div><div class="v">${f0(NOW.cpu)}<small>%</small></div>${line(cpu, { h: 70, label: "CPU", unit: "%", jobs: true })}<div class="foot"><span class="sub">회색 띠 = 방법론 체크가 돈 시간</span>${state(judge.cpu)}</div></section>`,
    burst: (cls = "") => `<section class="t ${cls}"><div class="k">CPU 버스트 잔량</div><div class="v">${f0(NOW.burst)}<small>%</small></div>${line(burst, { h: 70, label: "버스트 잔량", unit: "%", band: [40, 100], acc: true })}<div class="foot"><span class="sub">0이 되면 CPU가 기준치로 묶임</span>${state(judge.burst)}</div></section>`,
    mem: (cls = "") => `<section class="t ${cls}"><div class="k">메모리</div><div class="v">${f1(NOW.memGb)}<small>/ 4GB</small></div>${line(mem, { h: 70, label: "메모리", unit: "%", thr: 80 })}<div class="foot"><span class="sub">강제 종료(OOM) ${NOW.oom}회 · 스왑 0MB</span>${state(judge.mem)}</div></section>`,
    disk: (cls = "") => `<section class="t ${cls}"><div class="k">디스크</div><div class="v">${NOW.diskGb}<small>/ ${NOW.diskAll}GB</small></div><div class="prog" style="height:8px"><span style="width:${NOW.disk}%;background:var(--on-surface)"></span></div><div class="foot"><span class="sub">임시 프레임 2.1GB · 로그 0.8GB</span>${state(judge.disk)}</div></section>`,
    p95: (cls = "") => `<section class="t ${cls}"><div class="k">응답 시간 p95</div><div class="v">${f0(NOW.p95)}<small>ms</small></div>${line(p95, { h: 70, max: 800, label: "p95", unit: "ms", thr: 500 })}<div class="foot"><span class="sub">요청 100개 중 95번째로 느린 것</span>${state(judge.p95)}</div></section>`,
    err: (cls = "") => `<section class="t ${cls}"><div class="k">서버 오류(5xx) 비율</div><div class="v">${f1(NOW.err)}<small>%</small></div>${line(err, { h: 70, max: 2, label: "5xx", unit: "%", fmt: f1, thr: 1 })}<div class="foot"><span class="sub">502·504가 늘면 백엔드가 밀린 것</span>${state(judge.err)}</div></section>`,
    rps: (cls = "") => `<section class="t ${cls}">${bars()}<div class="foot" style="border-top:1px solid var(--outline-variant);padding-top:10px"><span class="name">초당 요청</span><span class="k" style="text-align:right">${f1(NOW.rps)}건<br>동시 접속 14</span></div></section>`,
    queue: (cls = "") => `<section class="t ${cls}"><div class="k">방법론 체크 대기열</div><div class="v">${NOW.queue}<small>건 · 평균 ${f1(NOW.wait)}분 대기</small></div><div class="capa" aria-label="동시 실행 칸 2개 중 1개 사용, 대기 3건">${'<i class="use"></i>'.repeat(1)}<i></i>${'<i class="wait"></i>'.repeat(NOW.queue)}${"<i></i>".repeat(3)}</div><div class="foot"><span class="sub">검정 = 실행 · 파랑 = 대기 · 동시 실행 한도 2</span>${state(judge.queue)}</div></section>`,
    rtf: (cls = "") => `<section class="t ${cls}"><div class="k">영상 1초당 처리 시간</div><div class="v">${f1(NOW.rtf)}<small>초</small></div><div class="sub">5분 영상 하나에 약 ${f1(NOW.rtf * 5)}분. 1보다 크면 실시간보다 느림.</div><div class="foot"><span class="sub">작업당 최대 메모리 ${f1(NOW.peakMem)}GB</span>${state("ok", "기준 안")}</div></section>`,
    net: (cls = "") => `<section class="t ${cls}"><div class="k">이번 달 전송량</div><div class="v">${NOW.net}<small>/ ${f0(NOW.netAll)}GB</small></div><div class="prog" style="height:8px"><span style="width:${(NOW.net / NOW.netAll) * 100}%;background:var(--on-surface)"></span></div><div class="foot"><span class="sub">넘으면 추가 요금</span>${state("ok")}</div></section>`,
    alert: (cls = "") => `<section class="t dark ${cls}"><div class="k">지금 볼 것</div><div class="v">1<small>건</small></div><div class="sub" style="color:#f1f2f4">버스트 잔량이 ${f0(NOW.burst)}%까지 내려옴. 다음 작업 전에 확인.</div><div class="foot"><span class="pill warn">주의</span></div></section>`,
  };

  // ---------- 시안 ----------
  const LAYOUTS = [
    {
      key: "a", name: "A 벤토 히어로",
      note: "<b>참고 영상과 가장 가까운 배치.</b> 왼쪽 큰 타일에 '지금 도는 작업' 카드를 띄우고, 오른쪽에 점 격자(24시간 CPU)와 시공 선 타일(버스트 안전 구간)을 둔다. 아래 작은 타일 4개는 메모리·디스크·요청·경보.",
      html: () => `${head("서버 상태")}
        <div class="bento la">
          <section class="t rack hero"><div class="k" style="position:absolute;left:22px;top:20px;color:#e3e5e8">지금 서버에서 도는 일</div>${jobCard()}<span class="pill" style="position:absolute;left:22px;bottom:20px">CPU ${f0(NOW.cpu)}% · 메모리 ${f0(NOW.mem)}%</span></section>
          <section class="t heat"><div class="k">24시간 CPU · 한 점 = 30분</div>${heat(16)}<div class="foot"><span class="legend"><span><i style="opacity:.15"></i>한가함</span><span><i></i>바쁨</span></span><span class="pill">방법론 체크 ${jobs.length}회</span></div></section>
          ${T.burst("burst construct")}
          ${T.mem("mem")}${T.disk("disk")}${T.rps("sig")}${T.alert("alert")}
        </div>`,
    },
    {
      key: "b", name: "B 네 구획 균일 격자",
      note: "<b>지표 네 갈래를 그대로 구획으로.</b> 서버 자원 · 웹 응답 · 방법론 작업 · Lightsail 한도마다 제목 한 줄과 같은 크기 타일. 어디에 무엇이 있는지 가장 예측하기 쉽다.",
      html: () => `${head("서버 지표")}
        <div class="lb-sec"><h2>서버 자원 <span class="sub">기계가 버티는지</span></h2><div class="bento lb">${T.cpu()}${T.mem()}${T.disk()}${T.alert()}</div></div>
        <div class="lb-sec"><h2>웹 응답 <span class="sub">사용자가 느끼는 속도</span></h2><div class="bento lb">${T.p95()}${T.err()}${T.rps()}<section class="t"><div class="k">DB</div><div class="v">12<small>/ 100 연결</small></div><div class="sub">느린 쿼리(1초 넘음) 0건 · 락 대기 0</div><div class="foot"><span class="sub">PostgreSQL</span>${state("ok")}</div></section></div></div>
        <div class="lb-sec"><h2>방법론 작업 <span class="sub">가장 먼저 밀리는 곳</span></h2><div class="bento lb">${T.queue()}${T.rtf()}<section class="t"><div class="k">오늘 실패·시간 초과</div><div class="v">1<small>/ 23건</small></div><div class="sub">B-03: 영상 풀기 시간 초과(10분)</div><div class="foot"><span class="sub">재시도 1회 성공</span>${state("ok")}</div></section><section class="t"><div class="k">임시 파일</div><div class="v">2.1<small>GB</small></div><div class="sub">끝난 작업의 프레임이 지워졌는지</div><div class="foot"><span class="sub">남은 작업 폴더 0개</span>${state("ok")}</div></section></div></div>
        <div class="lb-sec"><h2>Lightsail 한도 <span class="sub">놓치기 쉬운 것</span></h2><div class="bento lb">${T.burst()}${T.net()}<section class="t"><div class="k">상태 검사</div><div class="v">통과</div><div class="sub">인스턴스 · 시스템 둘 다</div><div class="foot"><span class="sub">마지막 실패 없음</span>${state("ok")}</div></section><section class="t"><div class="k">컨테이너 재시작</div><div class="v">${NOW.restarts}<small>회 / 24시간</small></div><div class="sub">backend · db · nginx</div><div class="foot"><span class="sub">강제 종료 0</span>${state("ok")}</div></section></div></div>`,
    },
    {
      key: "c", name: "C 큰 시간 그래프 + 옆 기둥",
      note: "<b>원인 찾기용.</b> 큰 타일 하나에 고른 지표의 24시간 추이를 크게 그리고 방법론 체크가 돈 시간을 띠로 겹친다. 오른쪽 기둥은 지금 값, 아래 줄은 나머지 지표.",
      html: () => `${head("서버 추이")}
        <div class="bento lc">
          <section class="t big"><div style="display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between;align-items:center"><div><div class="k">24시간 · 띠 = 방법론 체크 시간</div><div class="name" id="c-name">CPU 사용률</div></div>
            <div class="seg" id="c-seg">${[["cpu", "CPU"], ["burst", "버스트"], ["mem", "메모리"], ["p95", "응답 p95"], ["err", "5xx"]].map(([k, n], i) => `<button data-m="${k}" aria-pressed="${i === 0}">${n}</button>`).join("")}</div></div>
            <div id="c-chart" style="margin-top:auto"></div><p class="sub" id="c-read"></p></section>
          <div class="side">${T.alert()}<section class="t">${jobCard().replace('class="float"', 'class="float" style="box-shadow:none;padding:0"')}</section></div>
          <div class="low">${T.burst()}${T.mem()}${T.p95()}${T.disk()}</div>
        </div>`,
      after() {
        const M = { cpu: [cpu, "CPU 사용률", "%", { thr: 90 }, "CPU가 높은 구간이 모두 띠(방법론 체크) 안에 있다. 웹 요청 탓이 아니다."],
          burst: [burst, "CPU 버스트 잔량", "%", { band: [40, 100], acc: true }, "체크가 돌 때마다 잔량이 깎이고, 쉬는 동안 천천히 찬다. 연달아 돌리면 바닥난다."],
          mem: [mem, "메모리 사용률", "%", { thr: 80 }, "체크 중 메모리가 20%p쯤 오른다. 두 개를 동시에 돌리면 80%를 넘는다."],
          p95: [p95, "응답 시간 p95", "ms", { max: 800, thr: 500, ticks: [0, 400, 800] }, "체크가 도는 동안 웹 응답도 함께 느려진다. 같은 CPU를 나눠 쓰기 때문."],
          err: [err, "서버 오류(5xx) 비율", "%", { max: 2, thr: 1, ticks: [0, 1, 2], fmt: f1 }, "오류는 체크 중에만 가끔 튄다. 1%를 넘은 적은 없다."] };
        const draw = (k) => { const [d, n, u, o, r] = M[k]; $("#c-name").textContent = n; $("#c-read").textContent = r; $("#c-chart").innerHTML = line(d, { w: 900, h: 340, axis: true, jobs: true, label: n, unit: u, ...o }); };
        $("#c-seg").addEventListener("click", (e) => { const bt = e.target.closest("button"); if (!bt) return; $("#c-seg").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === bt))); draw(bt.dataset.m); });
        draw("cpu");
      },
    },
    {
      key: "d", name: "D 이상만 크게",
      note: "<b>바쁠 때 한눈에.</b> 맨 위 검은 타일이 한 문장으로 판정하고, 기준을 벗어난 지표만 큰 타일로 띄운다. 괜찮은 지표는 아래 한 줄의 작은 알약으로 접는다.",
      html: () => `${head("서버 점검")}
        <div class="bento ld">
          <section class="t dark verdict"><div><div class="k">지금 판정</div><div class="v">주의 1건</div></div><div class="sub" style="color:#d6d8dc;max-width:560px;font-size:16px">버스트 잔량이 ${f0(NOW.burst)}%입니다. 대기 중인 체크 ${NOW.queue}건을 연달아 돌리면 약 40분 뒤 바닥나 CPU가 기준치로 묶입니다. 동시 실행을 1로 낮추거나 간격을 두세요.</div></section>
          <section class="t issue construct"><div style="display:flex;justify-content:space-between;align-items:center">${state("warn")}<span class="k">기준 40% 이상</span></div><div class="name">CPU 버스트 잔량</div><div class="v">${f0(NOW.burst)}<small>%</small></div>${line(burst, { h: 120, label: "버스트 잔량", unit: "%", band: [40, 100], acc: true, jobs: true })}<div class="sub">파란 띠 = 안전 구간 · 회색 띠 = 방법론 체크</div></section>
          <section class="t issue"><div style="display:flex;justify-content:space-between;align-items:center">${state("ok", "기준 안")}<span class="k">기준 4건 이하</span></div><div class="name">방법론 체크 대기열</div><div class="v">${NOW.queue}<small>건 · 평균 ${f1(NOW.wait)}분 대기</small></div><div class="capa">${'<i class="use"></i>'}<i></i>${'<i class="wait"></i>'.repeat(NOW.queue)}${"<i></i>".repeat(3)}</div><div class="sub">기준 안이지만 버스트 잔량과 엮여 함께 띄움. 두 건이 더 들어오면 주의.</div></section>
          <div class="okrow"><span class="k" style="margin-right:4px">기준 안</span>${[["CPU", `${f0(NOW.cpu)}%`], ["메모리", `${f0(NOW.mem)}%`], ["디스크", `${NOW.disk}%`], ["p95", `${f0(NOW.p95)}ms`], ["5xx", `${f1(NOW.err)}%`], ["초당 요청", f1(NOW.rps)], ["OOM", "0회"], ["재시작", "0회"], ["전송량", `${NOW.net}GB`], ["상태 검사", "통과"]].map(([n, v]) => `<span class="okchip">${n} <b>${v}</b></span>`).join("")}</div>
        </div>`,
    },
    {
      key: "e", name: "E 작업 흐름 중심",
      note: "<b>방법론 체크를 서버에 올리는 날을 위한 배치.</b> 맨 위 줄이 작업 단계(대기 → 영상 풀기 → 특징 → KTS → TCN)이고 어느 단계가 느린지 막대로 보인다. 그 아래가 그 작업이 쓰는 자원.",
      html: () => `${head("방법론 작업과 서버")}
        <div class="bento le">
          <section class="t flow-head"><div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px"><div class="name">작업 한 건이 지나가는 길</div><span class="k">최근 20건 평균 · 영상 1초당 처리 시간</span></div></section>
          ${STAGES.map(([n, v, u], k) => `<section class="t stage${k === 0 || k === 2 ? " hot" : ""}">${k < 4 ? '<span class="arrow" aria-hidden="true"></span>' : ""}<div class="k">${k + 1}단계</div><div class="name">${n}</div><div class="v">${f1(v)}<small>${u}</small></div><div class="sbar"><span style="width:${k === 0 ? 64 : Math.min(100, v * 100)}%"></span></div><div class="sub">${["요청 뒤 시작까지", "영상 디코딩, 디스크 읽기", "프레임 특징, CPU 대부분", "Gram 행렬, 동적 계획", "모델 추론과 채점"][k]}</div></section>`).join("")}
          <section class="t wide"><div class="k">24시간 CPU · 띠 = 작업 시간</div>${line(cpu, { w: 900, h: 220, axis: true, jobs: true, label: "CPU", unit: "%" })}</section>
          ${T.queue("narrow")}
          ${T.burst("res")}${T.mem("res")}${T.rtf("res")}${T.p95("res")}${T.alert("res")}
        </div>`,
    },
  ];

  // ---------- 고르기 ----------
  let cur = "a";
  try { cur = localStorage.getItem("server-pick") || "a"; } catch (e) { /* 기본 A */ }
  const main = $("#main");
  function show(key) {
    const L = LAYOUTS.find((x) => x.key === key) || LAYOUTS[0];
    cur = L.key;
    try { localStorage.setItem("server-pick", cur); } catch (e) { /* 저장 못 해도 화면은 바뀜 */ }
    for (const k in charts) delete charts[k];
    main.innerHTML = `<div class="sv-wrap"><p class="pick-note">${L.note}</p>${L.html()}</div>`;
    if (L.after) L.after();
    $("#pick-bar").querySelectorAll("button").forEach((bt) => bt.setAttribute("aria-selected", String(bt.dataset.k === L.key)));
    scrollTo(0, 0);
  }
  $("#pick-bar").innerHTML = LAYOUTS.map((L) => `<button role="tab" data-k="${L.key}">${esc(L.name)}</button>`).join("");
  $("#pick-bar").addEventListener("click", (e) => { const bt = e.target.closest("button"); if (bt) show(bt.dataset.k); });
  addEventListener("keydown", (e) => { const i = "abcde".indexOf(e.key.toLowerCase()); if (i >= 0 && !e.ctrlKey && !e.metaKey && !e.altKey) show("abcde"[i]); });
  $("#theme-btn").addEventListener("click", () => {
    const r = document.documentElement, dark = r.dataset.theme === "dark" || (!r.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    r.dataset.theme = dark ? "light" : "dark";
  });
  show(cur);
})();
