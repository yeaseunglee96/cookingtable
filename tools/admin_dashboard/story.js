/* 방법론 소개 글. 구성은 LY 기술 블로그식 빌드업(배경 → 선택 이유 → 설계 → 사례 → 상세 → 결과 → 마치며),
   모양은 구글 블로그식 읽기 화면. 도식은 팀 SVG 규약(data-step · data-label · flow-line)을 따르고
   색은 화면 토큰(CSS 변수)을 써서 밝게/어둡게를 따라간다. 모든 수치에 출처 실험 키를 붙였다. */
(function () {
  "use strict";
  const R = (n) => Math.round(n * 10) / 10;

  // ---------- 그림 1. S1~S4 전체 흐름 ----------
  function figPipeline() {
    const W = 1040, nodes = [
      { t: "영상", s: "원본 그대로", d: "조리 영상 한 편" },
      { t: "S1 전이 후보", s: "1fps 특징 → 후보 시각", d: "분당 4개" },
      { t: "S2 프레임 선별", s: "후보 ±2초 + 8초 안전망", d: "모델에 보낼 장면만" },
      { t: "S3 VLM 판독", s: "gemini-3.8-flash", d: "장면마다 단계 이름" },
      { t: "S4 구간·경계", s: "이름이 바뀌는 곳", d: "시작–끝 구간표" },
    ];
    const w = 176, h = 168, gap = (W - 32 - w * 5) / 4, y = 40;
    let out = `<svg viewBox="0 0 ${W} 270" role="img" aria-labelledby="fp-t fp-d"><title id="fp-t">S1부터 S4까지 처리 흐름</title><desc id="fp-d">영상에서 전이 후보를 고르고, 후보 주변 장면만 골라 모델이 단계 이름을 붙인 뒤, 이름이 바뀌는 곳을 경계로 삼는다.</desc>
      <defs><marker id="fp-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" class="d-mute"/></marker></defs>`;
    nodes.forEach((n, i) => {
      const x = 16 + i * (w + gap), cx = x + w / 2;
      out += `<g data-step="${i + 1}" data-label="${n.t}">
        <rect class="d-box" x="${x}" y="${y}" width="${w}" height="${h}" rx="22"/>
        <text class="d-ink" x="${x + 20}" y="${y + 36}" font-size="17" font-weight="700">${n.t}</text>
        <text class="d-mute" x="${x + 20}" y="${y + 60}" font-size="13">${n.s}</text>`;
      // 단계마다 작은 그림
      const by = y + 86;
      if (i === 0) for (let k = 0; k < 7; k++) out += `<rect class="d-fill" x="${x + 20 + k * 20}" y="${by}" width="16" height="12" rx="3"/>`;
      if (i === 1) { out += `<line class="d-line" x1="${x + 20}" y1="${by + 6}" x2="${x + w - 20}" y2="${by + 6}"/>`; [0.2, 0.47, 0.71].forEach((p) => out += `<rect class="d-acc" x="${x + 20 + p * (w - 40) - 2}" y="${by - 4}" width="4" height="20" rx="2"/>`); }
      if (i === 2) [0, 1, 2, 3, 4].forEach((k) => out += `<rect class="${k === 2 ? "d-acc" : "d-acc-soft"}" x="${x + 26 + k * 25}" y="${by - 2}" width="20" height="16" rx="3"/>`);
      if (i === 3) [["볶기", 0], ["투입", 58], ["끓이기", 112]].forEach(([l, o]) => out += `<rect class="d-acc-soft" x="${x + 18 + o}" y="${by - 4}" width="${l.length * 13 + 10}" height="22" rx="11"/><text class="d-acc-ink" x="${x + 23 + o}" y="${by + 11}" font-size="12">${l}</text>`);
      if (i === 4) [[0, 0.32, "seq-2"], [0.32, 0.5, "seq-3"], [0.5, 1, "seq-4"]].forEach(([a, b, c]) => out += `<rect style="fill:var(--${c})" x="${x + 20 + a * (w - 40) + (a ? 1 : 0)}" y="${by}" width="${(b - a) * (w - 40) - (a ? 1 : 0)}" height="12" rx="3"/>`);
      out += `<text class="d-acc-ink" x="${x + 20}" y="${y + h - 22}" font-size="13" font-weight="700">${n.d}</text></g>`;
      if (i < 4) out += `<path class="d-line flow-line" data-step="${i + 2}" data-label="${nodes[i + 1].t}" d="M${x + w + 6},${y + h / 2} L${x + w + gap - 6},${y + h / 2}" marker-end="url(#fp-arrow)"/>`;
    });
    out += `<text class="d-mute" x="16" y="${y + h + 50}" font-size="13">S1은 라벨 없이 싸게 넓게 보고, 비싼 판독(S3)은 S1이 짚은 곳 주변만 합니다. 각 칸은 다른 방법으로 바꿔 끼울 수 있습니다.</text></svg>`;
    return out;
  }

  // ---------- 그림 2. KTS ----------
  function figKts() {
    const n = 16, c = 16, ox = 48, oy = 70, seg = [0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2];
    const noise = (i, j) => ((i * 7 + j * 13) % 5) / 10;
    let out = `<svg viewBox="0 0 720 420" role="img" aria-labelledby="kts-t kts-d"><title id="kts-t">KTS가 경계를 고르는 과정</title><desc id="kts-d">초마다 만든 특징 벡터끼리 닮은 정도를 표로 만들면 같은 단계는 대각선 위에 진한 덩어리로 모인다. KTS는 덩어리 안 닮음이 가장 커지도록 영상을 정해진 개수로 자르고, 그 자른 자리를 후보로 낸다.</desc>`;
    // 1. 특징 벡터 띠
    out += `<g data-step="1" data-label="초마다 특징 벡터"><text class="d-mute" x="${ox}" y="${oy - 40}" font-size="13">1초마다 Gemma 특징 (768차원)</text>`;
    for (let i = 0; i < n; i++) out += `<rect style="fill:var(--seq-${seg[i] + 2})" x="${ox + i * c + 1}" y="${oy - 28}" width="${c - 2}" height="16" rx="3"/>`;
    out += `</g>`;
    // 2. Gram 행렬
    out += `<g data-step="2" data-label="닮음 표(Gram)">`;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const same = seg[i] === seg[j], v = same ? 0.75 + noise(i, j) / 2 : 0.08 + noise(i, j) / 3;
      out += `<rect class="d-acc" x="${ox + j * c}" y="${oy + i * c}" width="${c - 1}" height="${c - 1}" opacity="${R(v)}"/>`;
    }
    out += `<text class="d-mute" x="${ox}" y="${oy + n * c + 22}" font-size="13">칸 (i, j) = i초와 j초 특징의 내적</text></g>`;
    // 3. 덩어리
    out += `<g data-step="3" data-label="덩어리 k+1개로 묶기">`;
    [[0, 5], [5, 9], [9, 16]].forEach(([a, b]) => out += `<rect x="${ox + a * c - 1}" y="${oy + a * c - 1}" width="${(b - a) * c + 1}" height="${(b - a) * c + 1}" rx="4" class="d-frame"/>`);
    out += `</g>`;
    // 4. 경계
    const ty = oy + n * c + 50;
    out += `<g data-step="4" data-label="자른 자리 = 후보"><line class="d-line" x1="${ox}" y1="${ty}" x2="${ox + n * c}" y2="${ty}"/>`;
    [5, 9].forEach((b) => out += `<rect class="d-acc" x="${ox + b * c - 2}" y="${ty - 12}" width="4" height="24" rx="2"/><text class="d-acc-ink" x="${ox + b * c}" y="${ty + 30}" font-size="13" text-anchor="middle" font-weight="700">${b}초</text>`);
    out += `<text class="d-mute" x="${ox + n * c + 10}" y="${ty + 5}" font-size="13">시간</text></g>`;
    // 오른쪽 설명
    const tx = 380;
    out += `<g class="d-note"><text class="d-ink" x="${tx}" y="80" font-size="16" font-weight="700">KTS가 푸는 문제</text>
      <text class="d-mute" x="${tx}" y="112" font-size="14">구간의 응집도 = 구간 안 닮음 합 ÷ 길이</text>
      <text class="d-mute" x="${tx}" y="138" font-size="14">목표: 응집도 합이 가장 큰 자르기</text>
      <text class="d-mute" x="${tx}" y="164" font-size="14">조건 1: 구간은 3초 이상</text>
      <text class="d-mute" x="${tx}" y="190" font-size="14">조건 2: 자르는 수 k = 분당 4 × 길이(분)</text>
      <rect class="d-fill" x="${tx}" y="214" width="300" height="96" rx="14"/>
      <text class="d-ink" x="${tx + 18}" y="244" font-size="14">7분 영상이면 k = 28개.</text>
      <text class="d-mute" x="${tx + 18}" y="270" font-size="13">동적계획법으로 모든 자르기를</text>
      <text class="d-mute" x="${tx + 18}" y="292" font-size="13">다 보지 않고도 최적을 찾습니다.</text></g></svg>`;
    return out;
  }

  // ---------- 그림 3. 창 변화 ----------
  function figWindow() {
    const n = 24, c = 26, ox = 32, oy = 60, seg = [0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2], t = 7;
    const score = [];
    for (let i = 0; i < n; i++) { const d = Math.min(...[7, 17].map((b) => Math.abs(i - b))); score.push(Math.max(0.06, 1 - d / 3.2) * (i === 7 ? 1 : i === 17 ? 0.85 : 1) + ((i * 5) % 3) * 0.03); }
    let out = `<svg viewBox="0 0 720 300" role="img" aria-labelledby="wc-t wc-d"><title id="wc-t">창 변화 점수</title><desc id="wc-d">각 시각에서 앞 3초와 뒤 3초의 평균 특징을 비교해 많이 다르면 점수가 높다. 3초 간격을 지키며 높은 꼭대기부터 예산만큼 고른다.</desc>`;
    for (let i = 0; i < n; i++) out += `<rect style="fill:var(--seq-${seg[i] + 2})" x="${ox + i * c + 2}" y="${oy}" width="${c - 4}" height="22" rx="4"/>`;
    out += `<g data-step="1" data-label="앞 3초 평균"><rect class="d-frame" x="${ox + (t - 3) * c}" y="${oy - 8}" width="${3 * c}" height="38" rx="8"/><text class="d-mute" x="${ox + (t - 1.5) * c}" y="${oy - 16}" font-size="13" text-anchor="middle">앞 3초</text></g>`;
    out += `<g data-step="2" data-label="뒤 3초 평균"><rect class="d-frame" x="${ox + t * c}" y="${oy - 8}" width="${3 * c}" height="38" rx="8"/><text class="d-mute" x="${ox + (t + 1.5) * c}" y="${oy - 16}" font-size="13" text-anchor="middle">뒤 3초</text></g>`;
    const base = 250, H = 120;
    const pts = score.map((s, i) => `${ox + i * c + c / 2},${R(base - s * H)}`).join(" ");
    out += `<g data-step="3" data-label="두 평균의 거리 = 점수"><line class="d-line" x1="${ox}" y1="${base}" x2="${ox + n * c}" y2="${base}"/><polyline points="${pts}" class="d-curve"/><text class="d-mute" x="${ox}" y="${base + 26}" font-size="13">점수 = 1 − 코사인 닮음 (앞 3초 평균, 뒤 3초 평균)</text></g>`;
    out += `<g data-step="4" data-label="3초 간격 지키며 높은 순">`;
    [7, 17].forEach((i) => out += `<circle class="d-acc" cx="${ox + i * c + c / 2}" cy="${R(base - score[i] * H)}" r="7"/><text class="d-acc-ink" x="${ox + i * c + c / 2}" y="${R(base - score[i] * H) - 14}" font-size="13" text-anchor="middle" font-weight="700">${i}초</text>`);
    out += `<circle class="d-skip" cx="${ox + 8 * c + c / 2}" cy="${R(base - score[8] * H)}" r="6"/><text class="d-mute" x="${ox + 9 * c + 4}" y="${R(base - score[8] * H) + 4}" font-size="12">← 8초는 7초와 3초 안이라 건너뜀</text></g></svg>`;
    return out;
  }

  // ---------- 그림 4. TCN 수용영역 ----------
  // 위에서 아래로 되짚는다: 출력(t) ← 3층(간격 4) ← 2층(간격 2) ← 1층(간격 1) ← 입력. 4+2+1 = 앞뒤 7초.
  function figTcn() {
    const span = 8, cx = 440, dx = 32, X = (k) => cx + k * dx;
    const L2 = [-4, 0, 4], L1 = [...new Set(L2.flatMap((s) => [s - 2, s, s + 2]))], IN = [...new Set(L1.flatMap((s) => [s - 1, s, s + 1]))];
    const rows = [
      { y: 300, set: IN, lab: "입력", sub: "Gemma 특징 + 직전과의 차이" },
      { y: 225, set: L1, lab: "1층", sub: "간격 1로 이웃 3칸", down: 1 },
      { y: 150, set: L2, lab: "2층", sub: "간격 2로 3칸", down: 2 },
      { y: 70, set: [0], lab: "3층 = 출력", sub: "간격 4로 3칸", down: 4 },
    ];
    let out = `<svg viewBox="0 0 720 370" role="img" aria-labelledby="tcn-t tcn-d"><title id="tcn-t">TCN이 한 시각을 판단할 때 보는 범위</title><desc id="tcn-d">커널 3짜리 층을 간격 1·2·4로 세 개 쌓으면 출력 한 점이 앞뒤 7초를 본다. 출력은 지금 시각 ±0.5초 안에 단계 시작이 있을 확률이다.</desc>`;
    rows.forEach((r, li) => {
      out += `<g data-step="${li + 1}" data-label="${r.lab}">`;
      if (r.down) r.set.forEach((s) => [-r.down, 0, r.down].forEach((o) => out += `<line class="d-wire" x1="${X(s)}" y1="${r.y}" x2="${X(s + o)}" y2="${rows[li - 1].y}"/>`));
      if (li < 3) for (let k = -span; k <= span; k++) out += `<circle cx="${X(k)}" cy="${r.y}" r="${r.set.includes(k) ? 7 : 4}" class="${r.set.includes(k) ? "d-acc" : "d-fill"}"/>`;
      else out += `<circle cx="${X(0)}" cy="${r.y}" r="12" class="d-acc"/><text class="d-ink" x="${X(0) + 22}" y="${r.y + 5}" font-size="14" font-weight="700">지금(t)이 단계 시작일 확률</text>`;
      out += `<text class="d-ink" x="0" y="${r.y - 2}" font-size="14" font-weight="700">${r.lab}</text><text class="d-mute" x="0" y="${r.y + 16}" font-size="12">${r.sub}</text></g>`;
    });
    out += `<text class="d-mute" x="${X(-7)}" y="330" font-size="12" text-anchor="middle">t−7초</text><text class="d-mute" x="${X(0)}" y="330" font-size="12" text-anchor="middle">t</text><text class="d-mute" x="${X(7)}" y="330" font-size="12" text-anchor="middle">t+7초</text>
      <text class="d-mute" x="${cx}" y="358" font-size="13" text-anchor="middle">앞뒤를 함께 보는(비인과) 구조라, 영상 전체를 받은 뒤에 쓰는 방식</text></svg>`;
    return out;
  }

  // ---------- 그림 5. S2 마진·안전망 ----------
  function figS2() {
    const ox = 40, w = 640, T = 60, X = (s) => ox + (s / T) * w, cands = [12, 27, 41];
    let out = `<svg viewBox="0 0 720 230" role="img" aria-labelledby="s2-t s2-d" style="overflow:visible"><title id="s2-t">S2가 모델에 보낼 장면을 고르는 법</title><desc id="s2-d">S1 후보마다 앞뒤 2초를 1초 간격으로 5장 보고, 후보가 놓친 경계를 위해 8초마다 1장씩 안전망을 둔다. 고른 장면을 시간순으로 묶어 한 번에 판독한다.</desc>
      <line class="d-line" x1="${ox}" y1="120" x2="${ox + w}" y2="120"/>`;
    for (let s = 0; s <= T; s += 10) out += `<text class="d-mute" x="${X(s)}" y="146" font-size="12" text-anchor="middle">${s}초</text>`;
    out += `<g data-step="1" data-label="S1 후보">`;
    cands.forEach((s) => out += `<rect class="d-acc" x="${X(s) - 2}" y="96" width="4" height="48" rx="2"/>`);
    out += `<text class="d-acc-ink" x="${X(12) - 10}" y="86" font-size="13" text-anchor="end" font-weight="700">S1 후보</text></g>`;
    out += `<g data-step="2" data-label="후보 앞뒤 ±2초, 5장">`;
    cands.forEach((s) => [-2, -1, 0, 1, 2].forEach((o) => out += `<rect class="d-acc-soft" x="${X(s + o) - 4}" y="38" width="8" height="22" rx="2"/>`));
    out += `<text class="d-mute" x="${X(27)}" y="28" font-size="13" text-anchor="middle">후보마다 5장 (−2…+2초)</text></g>`;
    out += `<g data-step="3" data-label="8초마다 안전망 1장">`;
    for (let s = 4; s < T; s += 8) out += `<rect class="d-net" x="${X(s) - 4}" y="166" width="8" height="22" rx="2"/>`;
    out += `<text class="d-mute" x="${ox}" y="212" font-size="13">안전망: 8초마다 1장 — S1이 못 짚은 경계를 줍기 위해</text></g>`;
    out += `<g data-step="4" data-label="시간순으로 묶어 판독"><text class="d-ink" x="${ox + w}" y="212" font-size="13" text-anchor="end" font-weight="700">→ 시간순으로 묶어 gemini-3.8-flash 한 번 호출</text></g></svg>`;
    return out;
  }

  // ---------- 그림 6. 일대일 매칭 ----------
  function figMatch() {
    const ox = 40, w = 640, T = 60, X = (s) => ox + (s / T) * w, gt = [8, 22, 35, 51], pr = [9.5, 20, 30, 50.5, 56];
    const pairs = [[8, 9.5], [22, 20], [51, 50.5]];
    let out = `<svg viewBox="0 0 720 240" role="img" aria-labelledby="mt-t mt-d"><title id="mt-t">일대일 매칭으로 채점하기</title><desc id="mt-d">사람 경계 하나에는 허용 오차 안의 후보 하나만 짝지을 수 있다. 짝이 된 후보는 맞춤, 짝이 없는 후보는 남는 후보, 짝이 없는 사람 경계는 놓침이다.</desc>
      <text class="d-mute" x="${ox}" y="40" font-size="13">사람 경계</text><text class="d-mute" x="${ox}" y="194" font-size="13">후보</text>
      <line class="d-line" x1="${ox}" y1="70" x2="${ox + w}" y2="70"/><line class="d-line" x1="${ox}" y1="160" x2="${ox + w}" y2="160"/>`;
    out += `<g data-step="1" data-label="사람 경계와 ±3초 띠">`;
    gt.forEach((s) => out += `<rect class="d-band" x="${X(s - 3)}" y="58" width="${X(s + 3) - X(s - 3)}" height="24" rx="6"/><rect class="d-ink-fill" x="${X(s) - 2}" y="54" width="4" height="32" rx="2"/>`);
    out += `</g><g data-step="2" data-label="후보">`;
    pr.forEach((s) => out += `<rect class="d-acc" x="${X(s) - 2}" y="144" width="4" height="32" rx="2"/>`);
    out += `</g><g data-step="3" data-label="짝짓기: 맞춤">`;
    pairs.forEach(([g, p]) => out += `<line class="d-hit" x1="${X(g)}" y1="86" x2="${X(p)}" y2="144"/>`);
    out += `<text class="d-hit-ink" x="${X(22)}" y="120" font-size="13" font-weight="700" text-anchor="end">맞춤 3</text></g>`;
    out += `<g data-step="4" data-label="남는 후보와 놓침"><circle class="d-miss" cx="${X(35)}" cy="70" r="12"/><text class="d-miss-ink" x="${X(35)}" y="40" font-size="13" text-anchor="middle" font-weight="700">놓침 1</text>`;
    [30, 56].forEach((s) => out += `<text class="d-mute" x="${X(s)}" y="212" font-size="13" text-anchor="middle">남음</text>`);
    out += `<text class="d-ink" x="${ox + w}" y="232" font-size="13" text-anchor="end">정밀도 3/5 · 재현율 3/4 · F1 = 0.667</text></g></svg>`;
    return out;
  }

  const fig = (id, svg, cap) => `<figure class="fig" id="${id}">${svg}<figcaption class="fig-cap">${cap}</figcaption></figure>`;

  const html = `
<p class="lede">사람이 조리 영상 7분짜리를 단계별로 나누려면 영상을 끝까지 보며 "여기서 재료를 넣었다, 여기서 끓이기 시작했다"를 손으로 적어야 합니다. 로보터블은 이 일을 모델이 대신하되, 비싼 모델에게 영상 전체를 보여 주지 않는 방법을 찾고 있습니다. 이 글은 그 방법을 S1~S4 네 단계로 나눈 이유, 각 단계에서 쓰는 KTS·창 변화·TCN 같은 방법이 실제로 어떻게 동작하는지, 그리고 방법 하나하나를 무엇으로 어떻게 쟀고 어디까지 왔는지를 한곳에 정리합니다.</p>

<h2>들어가며</h2>
<p>이 글은 팀원과 멘토가 실험 보고서 수십 개를 다 읽지 않아도 지금 방법론의 모양을 이해하도록 쓴 안내서입니다. 방법마다 저장소 코드에서 실제 동작을 확인했고, 수치에는 출처 실험의 Jira 키를 붙였습니다.</p>
<p>이 글은 두 부분으로 되어 있습니다. 앞부분(배경부터 「어떻게 쟀나」까지)은 2026-10-30에 회사 요리 영상으로 한 실험을 바탕으로 쓴 네 단계 설명입니다. 뒷부분(「방법별 결과」 두 절)은 그 뒤 공개 요리 영상으로 넓혀 잰 방법까지 포함해 2026-11-09에 정리한 것으로, 예전에는 「방법 평가」라는 다른 화면에 있었습니다. 2026-11-10에 한 글로 합쳤습니다. 두 부분이 서로 다르게 적은 곳은 고르지 않고 글 끝의 「두 설명이 다르게 적은 곳」 표에 그대로 모아 두었습니다.</p>
<p>먼저 짚어 둘 것이 있습니다. 여기 나오는 어떤 방법도 아직 팀이 <strong>채택</strong>하지 않았습니다. 모두 "팀 결정 전 제안"이고, 모든 비교는 개발 중에 이미 본 영상으로 했습니다. 따로 떼어 둔 최종 평가 영상은 아직 없습니다.</p>

<h2>배경: 조리 영상은 왜 자르기 어려운가</h2>
<h3>경계는 '멈춤'이 아니라 '사건'이다</h3>
<p>장면 전환 검출은 보통 화면이 크게 바뀌는 곳을 찾습니다. 그런데 조리 영상은 대부분 고정 카메라로 같은 냄비를 찍습니다. 단계가 바뀌는 순간은 양념을 한 숟갈 넣는 2~3초짜리 짧은 사건인 경우가 많고, 반대로 같은 단계 안에서 손이 계속 젓는 동작은 화면을 크게 흔듭니다.</p>
<p>실제로 TCN 오류 89개를 하나씩 본 결과(S15P31E109-121), 잘못 낸 후보 72개 중 55개가 <strong>같은 단계 안에서 반복되는 동작</strong>이었습니다. 화면 변화만 따라가면 이렇게 너무 잘게 자르게 됩니다.</p>
<h3>모든 장면을 모델에 보내면 비싸다</h3>
<p>단계 이름은 결국 VLM(gemini-3.8-flash)이 붙입니다. 하지만 영상 전체를 1초마다 보여 주는 방식(대조군)은 토큰이 가장 많이 듭니다. 사진 한 장이 약 550토큰이라, 7분 영상이면 사진만 수십만 토큰입니다. 그래서 "어디를 보여 줄지"를 먼저 싸게 정하는 단계가 필요했습니다.</p>

<h2>왜 네 단계로 나눴나</h2>
<p>문제를 둘로 나누면 각자 잘하는 도구를 쓸 수 있습니다. "어디쯤 바뀌는가"는 라벨 없이 특징 벡터만으로 싸게 넓게 찾고(S1), "무엇으로 바뀌었나"는 비싼 VLM이 S1이 짚은 곳 주변만 읽습니다(S2·S3). 마지막으로 이름이 바뀌는 자리를 경계로 정리합니다(S4).</p>
<div class="table-wrap"><table><thead><tr><th>단계</th><th>하는 일</th><th>입력 → 출력</th><th>지금 시험 중인 조합(제안)</th></tr></thead><tbody>
<tr><td>S1 전이 후보</td><td>라벨 없이 바뀐 것 같은 시각 고르기</td><td>1fps 특징 → 후보 시각 (분당 2·4·8개)</td><td>Gemma 특징 + KTS (-301·-302 제안)</td></tr>
<tr><td>S2 프레임 선별</td><td>모델에 보낼 장면 고르기</td><td>후보 → 장면 목록</td><td>후보 ±2초 5장 + 8초 안전망 (<code>m2_n8_b0</code>, -180)</td></tr>
<tr><td>S3 VLM 판독</td><td>장면마다 단계 이름 붙이기</td><td>장면 묶음 → 라벨</td><td>gemini-3.8-flash, thinking medium, 앞 라벨 이어 주기</td></tr>
<tr><td>S4 구간·경계</td><td>이름이 바뀌는 곳을 경계로</td><td>라벨 → 시작–끝 구간</td><td>이웃 라벨이 다르면 두 장면의 가운데</td></tr>
</tbody></table></div>
<p>각 칸은 교체할 수 있게 만들었습니다. 그래서 대부분의 실험은 "S1의 경계 고르기만 바꿔 보기", "S2의 장면 수만 바꿔 보기"처럼 한 칸만 바꿔서 잽니다. <a href="#/compose">파이프라인 조립</a> 화면도 같은 생각으로 만들었습니다.</p>

<h2>S1: 특징을 만들고, 경계를 고른다</h2>
<p>S1은 다시 두 부분입니다. 장면을 숫자로 바꾸는 <strong>특징 추출</strong>과, 그 숫자의 시간 흐름에서 자를 곳을 고르는 <strong>경계 고르기</strong>입니다.</p>
<h3>특징: 1초마다 768개의 숫자</h3>
<p>영상을 1초에 한 장씩 꺼내 <code>google/embeddinggemma-2</code>에 넣으면 장면마다 768차원 벡터가 나옵니다. 비슷한 장면은 비슷한 벡터가 됩니다. 이후 방법들은 모두 이 벡터 줄을 입력으로 받습니다.</p>

<h3>KTS: 닮은 덩어리로 묶고 그 경계를 낸다</h3>
<p>KTS(Kernel Temporal Segmentation)는 "같은 단계 안의 장면끼리는 서로 닮았다"는 가정 하나로 동작합니다. 아래 그림은 16초짜리 예를 단계별로 보여 줍니다. 재생 단추를 누르면 순서대로 따라갈 수 있습니다.</p>
${fig("fig-kts", figKts(), "<b>그림 2.</b> KTS. 특징끼리의 내적으로 닮음 표를 만들면 같은 단계가 대각선 위 진한 덩어리로 모인다. 덩어리 안 닮음이 가장 커지도록 정해진 개수로 자른다. 예시 그림이며 실제 영상 값이 아니다.")}
<p>코드도 이 설명과 거의 같습니다. 닮음 표(<code>gram</code>)를 만들고, 누적합으로 모든 구간의 응집도를 미리 구한 뒤, 동적계획법으로 정확히 k+1개 구간을 고릅니다.</p>
<pre><code># experiments/boundary_detection/20261020_s1bench_unified/s1bench/methods.py (줄임)
def kts_boundaries(features, k, min_len=3):
    gram = features @ features.T                  # 닮음 표: 선형 커널(내적)
    prefix = 2차원 누적합(gram)
    cohesion[i, j] = 구간 [i, j) 안 닮음 합 / (j - i)   # 구간 길이 ≥ 3초
    dp[s, j] = max_i dp[s-1, i] + cohesion[i, j]    # s번째 구간이 j에서 끝날 때 최고 점수
    return 되짚어 찾은 자른 자리(초)</code></pre>
<p>원 논문(Potapov 외, 2014)은 자를 개수도 스스로 정하지만, 우리는 방법끼리 공정하게 비교하려고 개수를 <strong>예산</strong>으로 고정합니다. 분당 4개면 7분 영상에 28개입니다. 이 조건에서 Gemma · KTS는 Dataset 16편 기준 F1 0.586, 회사 정답 시트 15편 기준 0.656으로 지금까지 잰 S1 방법 중 1위입니다(분당 4개, ±3초, -301).</p>

<h3>창 변화: 앞뒤를 비교해 크게 바뀐 곳</h3>
<p>KTS가 영상 전체를 한 번에 나눈다면, 창 변화는 시각마다 "직전 3초"와 "직후 3초"를 비교하는 국소적인 방법입니다. 두 구간 평균 벡터의 코사인 거리가 점수이고, 점수 꼭대기를 높은 순으로 고르되 서로 3초 이상 떨어지게 합니다.</p>
${fig("fig-window", figWindow(), "<b>그림 3.</b> 창 변화 점수. 앞 3초와 뒤 3초의 평균이 많이 다를수록 점수가 높다. 3초 간격을 지키며 높은 꼭대기부터 예산만큼 고른다. 예시 그림.")}
<p>단순하지만 KTS와 거의 같은 성적을 냅니다. Gemma · 창 변화는 A 0.576, B 0.653으로 KTS와 차이를 확인할 수 없었습니다(-301). 같은 방식에 여러 인코더 특징을 이어 붙이면 A에서 0.641까지 올라갔지만, 결과를 보고 고른 조합이라 새 영상에서 다시 확인해야 합니다(-302).</p>

<h3>TCN: 경계 모양을 배워서 찾는다</h3>
<p>KTS와 창 변화는 라벨을 쓰지 않습니다. TCN(시간 합성곱 신경망)은 반대로 사람이 표시한 경계를 보고 "경계 근처 특징은 이렇게 생겼다"를 배웁니다. 구조는 작습니다. 커널 3짜리 1차원 합성곱을 간격(dilation) 1·2·4로 세 층 쌓고, 층마다 잔차 연결을 둡니다. 이렇게 쌓으면 출력 한 점이 앞뒤 7초를 봅니다.</p>
${fig("fig-tcn", figTcn(), "<b>그림 4.</b> TCN이 한 시각을 판단할 때 보는 범위. 간격이 1·2·4로 늘어나는 층 세 개가 앞뒤 7초를 덮는다. 출력은 지금 시각 ±0.5초 안에 단계 시작이 있을 확률이다.")}
<pre><code># experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/run.py
class Head(nn.Module):
    def __init__(self, dim, cfg):                  # width 32, dilations [1, 2, 4]
        self.input = nn.Conv1d(dim, cfg['width'], 1)
        self.layers = [nn.Conv1d(width, width, 3, padding=d, dilation=d) for d in dilations]
        self.output = nn.Conv1d(cfg['width'], 1, 1)
    def forward(self, x):
        h = F.gelu(self.input(x))
        for layer in self.layers:
            h = h + F.gelu(layer(h))               # 잔차 연결
        return self.output(h).squeeze(1)</code></pre>
<p>입력은 Gemma 특징에 "직전 1초와의 차이"를 붙인 1,536차원이고, 학습할 숫자는 58,529개뿐입니다. 개인 사람 검수 32편의 경계 419개로 학습했습니다.</p>

<h3>사례 1: 배워서 찾는 TCN은 KTS를 넘었나</h3>
<h4>마주한 한계</h4>
<p>같은 Gemma 입력에서 TCN은 MobileNet 입력보다 분명히 나았습니다(분당 4개 ±1초 F1 45.50% 대 40.16%, -109). 하지만 같은 조건의 KTS도 45.50%였습니다. 배워서 찾는데도 비학습 방법과 같은 자리에 머문 것입니다.</p>
<h4>해 본 것</h4>
<ul>
<li>시드를 2개에서 5개로 늘렸지만 44.31%로 오히려 조금 내려갔습니다(-115).</li>
<li>오류 89개를 하나씩 보니 과검출의 대부분이 같은 단계 안 반복 동작이었고, "분당 4개를 무조건 낸다"는 규칙이 6편 정답 46개에 101개를 내게 만든 직접 원인이었습니다(-121).</li>
<li>TCN 확률 1개와 KTS 신호 5개를 합쳐 2차 TCN에 넣었더니 검증에서는 좋아 보였지만, 개발 테스트에서는 34.48%로 TCN 단독(36.36%)보다 낮았습니다(-133).</li>
</ul>
<h4>지금의 판단</h4>
<p>TCN 계열은 <strong>보류</strong>입니다. 32편으로는 "경계 모양"을 일반화할 만큼 배우기 어렵고, 고정 예산 규칙과 같은 단계 안 반복 동작이 더 큰 문제라는 것이 드러났습니다. 단, S2·S3 실험이 실제로 쓴 S1 후보는 이 TCN(-109, 분당 4개)이었습니다.</p>

<h3>사례 2: 다른 신호를 더하면 나아지나</h3>
<p>임베딩이 아닌 신호 21개(배경차분, 손·객체 검출, 광류, 젓기 리듬, CLIP 제로샷 등)를 같은 조건에서 쟀습니다(-301). 전체 F1에서 Gemma · KTS를 넘은 방법은 없었고, 새 방법 중 최고는 저수준 36차원 · KTS(A 0.517, B 0.635)였습니다.</p>
<p>흥미로운 점은 <strong>사건별로는 이기는 신호가 있다</strong>는 것입니다. 불·예열 경계는 COCO 객체 변화가 0.62 / 0.79로 Gemma(0.52 / 0.39)보다 잘 잡았고, 투입 경계는 광류 회전·발산이 B에서 0.59로 Gemma(0.41)보다 나았습니다. 그런데 이들을 순위 평균으로 섞거나 예산을 나눠 섞으면 전체 점수는 내려갔습니다. "잘 잡는 사건이 다른 신호를 언제 쓸지"가 다음 질문입니다.</p>

<h2>S2·S3·S4: 고른 장면만 읽고, 이름이 바뀌는 곳을 자른다</h2>
<h3>S2: 후보 주변과 안전망</h3>
<p>S1 후보가 정확히 경계 위에 있지는 않으므로 앞뒤 2초를 1초 간격으로 5장 봅니다. S1이 아예 못 짚은 경계를 위해서는 8초마다 1장씩 "안전망"을 둡니다. 이 조건 이름이 <code>m2_n8_b0</code>(마진 2초, 안전망 8초, 이분 탐색 없음)입니다.</p>
${fig("fig-s2", figS2(), "<b>그림 5.</b> S2 장면 고르기. 후보마다 ±2초 5장, 8초마다 안전망 1장을 골라 시간순으로 묶어 한 번에 판독한다.")}
<h3>S3: 묶어서 읽고, 앞 라벨을 이어 준다</h3>
<p>고른 장면을 S1 구간마다 시간순으로 묶어 gemini-3.8-flash에 한 번에 보냅니다(34장이 넘으면 나눔). 이때 "지금까지 쓴 라벨 목록과 바로 앞 라벨"을 함께 넘겨, 같은 단계를 매번 다른 이름으로 부르지 않게 합니다. 30초 창으로 끊어 읽던 방식에 비해 창 이음새에서 생기는 가짜 경계 비율이 0.75에서 0.25로 줄었습니다(-180).</p>
<h3>S4: 이웃 라벨이 다르면 그 가운데</h3>
<p>판독 결과에서 이웃한 두 장면의 라벨이 다르면 두 장면 시각의 가운데를 경계로 둡니다. 평활화는 하지 않습니다. 단순한 규칙이라, 놓친 경계의 상당수(-180에서 92개 중 64개)는 "양쪽을 다 읽었는데 같은 라벨을 붙인" 판독 단위 문제였습니다.</p>

<h3>사례 3: 더 아끼면 어떻게 되나</h3>
<h4>마주한 한계</h4>
<p><code>m2_n8_b0</code>는 대조군보다 토큰을 0.53배만 쓰면서 F1 0.709(대조군 0.674)를 냈습니다. 그렇다면 더 줄여도 되지 않을까요?</p>
<h4>해 본 것</h4>
<ul>
<li>마진을 1초로 줄이고 안전망을 16초로 늘린 <code>m1_n16_b0</code>는 토큰을 22% 더 아꼈지만 F1이 0.683으로 떨어졌고, 짧은 구간 재현율이 0.839에서 0.724로 내려갔습니다(-239).</li>
<li>마진만 줄인 <code>m1_n8_b0</code>도 짧은 구간 재현율이 0.080 떨어졌습니다(-282). 원인을 보니 54%가 "그 순간을 아예 안 봤음"이었습니다.</li>
<li>모델을 부르지 않고 예측만 한 오라클은 이 손실을 실제의 절반 정도로 작게 봤습니다. 실제 판독으로 확인하는 단계가 필요한 이유입니다.</li>
</ul>
<h4>다른 길: 동영상 조각으로 읽기</h4>
<p>사진 대신 시각을 새긴 저해상도 동영상 조각을 보내면 프레임당 약 70토큰으로, 사진(약 550토큰)보다 훨씬 쌉니다. <code>vc_f1_c60</code>은 대조군 토큰의 17.7%로 F1 0.731을, <code>vc_f05_c120</code>은 9.4%로 0.708을 냈습니다(-253). 지금 가장 유망한 S2·S3 대안이지만 역시 팀 결정 전입니다.</p>

<h2>어떻게 쟀나</h2>
<p>모든 방법은 같은 채점 규칙을 씁니다. 사람이 표시한 경계 하나에는 허용 오차 안의 후보 하나만 짝지을 수 있습니다(일대일 매칭). 짝이 된 후보는 맞춤, 짝이 없는 후보는 남는 후보, 짝이 없는 사람 경계는 놓침입니다.</p>
${fig("fig-match", figMatch(), "<b>그림 6.</b> 일대일 매칭. ±3초 띠 안의 후보 하나만 짝이 된다. 이 예에서는 정밀도 3/5, 재현율 3/4, F1 0.667.")}
<div class="table-wrap"><table><thead><tr><th>항목</th><th>값</th></tr></thead><tbody>
<tr><td>정답 A</td><td>Dataset 16편, 경계 286개. 개인 사람 검수(팀 합의 아님)</td></tr>
<tr><td>정답 B</td><td>회사 정답 시트 15편, 경계 475개. 작성 절차 기록 없음. A와 11편 겹침</td></tr>
<tr><td>예산</td><td>분당 2·4·8개. k = round(분당 개수 × 길이(초) ÷ 60)</td></tr>
<tr><td>허용 오차</td><td>±0.5·1·2·3·5초. S1 비교의 주 지표는 분당 4개 ±3초, S2·S3는 ±5초</td></tr>
<tr><td>"앞선다"의 기준</td><td>짝지은 묶음 부트스트랩 2,000회, 95% 구간 하한 &gt; 0일 때만 앞선다. 상한 &lt; 0이면 뒤진다. 그 밖은 차이 확인 안 됨</td></tr>
</tbody></table></div>
<p>참고로 사람끼리도 같은 영상의 경계가 꽤 다릅니다. 회사 시트는 같은 영상에서 Dataset보다 경계가 약 1.7배 많고, 두 사람 라벨 사이 ±5초 F1은 0.694였습니다(-139). 그래서 방법 점수는 늘 "균등 간격(대조)과의 차이"와 함께 봅니다.</p>

${window.StoryMethods ? window.StoryMethods.html() : ""}

<h2>지금까지의 결과</h2>
<p>아래 표는 2026-10-30에 쓴 앞부분(회사 요리 영상 실험)의 요약입니다. 그 뒤에 잰 방법의 결과는 위 「방법별 결과」 두 절에 방법마다 적었습니다.</p>
<div class="table-wrap"><table><thead><tr><th>질문</th><th>결과</th><th>상태</th></tr></thead><tbody>
<tr><td>S1 경계 고르기 1위는?</td><td>Gemma · KTS, A 0.586 / B 0.656 (분당 4개 ±3초)</td><td>기본값 유지 제안 (-301·-302)</td></tr>
<tr><td>학습하는 TCN이 더 나은가?</td><td>같은 조건 KTS와 같음(±1초 45.50%), 결합은 오히려 하락</td><td>보류 (-109~-133)</td></tr>
<tr><td>다른 신호를 더하면?</td><td>21개 모두 전체 F1은 못 넘음. 사건별로는 이기는 신호 있음</td><td>후속 질문 (-301)</td></tr>
<tr><td>S2에서 얼마나 아낄 수 있나?</td><td><code>m2_n8_b0</code> 토큰 0.53배로 F1 0.709, 더 줄이면 짧은 구간 손실</td><td>대신할 후보 (-180), 더 줄이기는 기각 제안 (-239·-282)</td></tr>
<tr><td>사진 대신 동영상 조각은?</td><td>토큰 9.4~17.7%로 F1 0.708~0.731</td><td>유망한 대안 제안 (-253)</td></tr>
</tbody></table></div>
<p>각 실험의 원문은 <a href="#/experiments">실험 기록</a>에서 볼 수 있습니다.</p>

<h2>두 설명이 다르게 적은 곳</h2>
<p>이 글의 앞부분(2026-10-30 작성)과 「방법별 결과」(2026-11-09 정리)는 따로 쓰였습니다. 합치면서 서로 다르게 적힌 곳을 찾았고, 어느 쪽이 맞는지 여기서 정하지 않고 둘 다 그대로 두었습니다. 팀 확인이 필요한 목록입니다. 「원문 보고서」 칸은 해당 실험 보고서에 적힌 내용입니다.</p>
<div class="table-wrap"><table><thead><tr><th>무엇이</th><th>앞부분(10월 30일)</th><th>방법별 결과(11월 9일)</th><th>원문 보고서</th></tr></thead><tbody>
<tr><td>Gemma · KTS의 F1 0.656을 잰 회사 정답 시트 영상 수</td><td>15편</td><td>13편</td><td>-301: 시트는 15편이지만 방법 비교는 두 방법 모두 후보가 있는 13편으로 함. 0.656은 13편 값</td></tr>
<tr><td>Gemma · KTS를 부르는 말</td><td>「지금까지 잰 S1 방법 중 1위」</td><td>「이 시험의 기준」. 방법끼리 순위를 매기지 않음</td><td>-301: 「전체 성적은 Gemma · KTS가 가장 높다」</td></tr>
<tr><td>임베딩이 아닌 방법의 회사 시트 최고 점수</td><td>저수준 36차원 · KTS 0.635(새로 시험한 방법 중 최고)</td><td>그림에 PMSC 색·움직임 0.656(기존 방법)이 있고 저수준 36차원은 없음</td><td>-301: 둘 다 표에 있음. PMSC는 기존 방법, 저수준 36차원은 새 방법</td></tr>
<tr><td>학습하는 TCN의 결론</td><td>Gemma 특징 입력, 개인 사람 검수 32편으로 학습. ±1초 F1 45.50%로 KTS와 같아 「보류」</td><td>CLIP 사진 특징과 움직임 특징 입력, 회사 정답 시트 15편으로 학습. ±3초 F1 0.800으로 Gemma · KTS보다 약 0.10 높음</td><td>서로 다른 실험(-109와 -139). 입력·학습 자료·허용 시간이 달라 한 줄로 견줄 수 없음</td></tr>
<tr><td>「S1」이 가리키는 것</td><td>Gemma 특징에 KTS를 써서 분당 정해진 개수의 후보 시각을 고르는 단계</td><td>CLIP 사진 특징만으로 경계 강도를 계산하는 방법(공개 영상 EPIC-KITCHENS-100에서 잼)</td><td>확인 못 함</td></tr>
<tr><td>영상을 읽어 이름을 붙이는 모델</td><td>gemini-3.8-flash</td><td>Luna, Qwen3.5-2B</td><td>확인 못 함</td></tr>
<tr><td>주로 보는 점수와 허용 시간</td><td>S1은 분당 4개 ±3초 F1, S2·S3는 ±5초 F1</td><td>동작 경계 F1과 대상 경계 F1의 평균(±2초)</td><td>자료와 정답이 달라 두 점수를 서로 견줄 수 없음</td></tr>
<tr><td>따로 떼어 둔 평가 영상</td><td>「아직 없습니다」(회사 영상 기준)</td><td>EPIC-KITCHENS-100 잠금 평가 35편을 씀. 다만 여러 번 채점돼 처음 보는 자료의 확인은 아니라고 적음</td><td>확인 못 함</td></tr>
<tr><td>팀이 채택한 방법</td><td>「어떤 방법도 아직 채택하지 않았습니다」</td><td>채택 여부를 적지 않음</td><td>확인 못 함</td></tr>
</tbody></table></div>

<h2>마치며</h2>
<p>정리하면, 지금 방법론의 뼈대는 "싸게 넓게 짚고(S1), 짚은 곳만 비싸게 읽는다(S2·S3)"입니다. 경계 고르기는 의외로 단순한 비학습 방법(KTS, 창 변화)이 가장 튼튼했고, 비용은 장면을 고르는 방식과 모델에 보내는 형식에서 크게 줄었습니다.</p>
<p>남은 질문도 분명합니다. 첫째, 이 모든 숫자는 개발 중에 본 영상에서 나왔으므로 따로 떼어 둔 최종 평가 영상에서 다시 재야 합니다. 둘째, 사건별로 강한 신호를 언제 쓸지 정하는 방법이 필요합니다. 셋째, 같은 단계 안의 반복 동작을 경계로 착각하지 않게 하는 것이 S1과 S4 모두의 숙제입니다.</p>
<p>방법론은 계속 바뀝니다. 이 페이지는 저장소의 실험 기록을 기준으로 다시 고쳐 쓰겠습니다.</p>
`;

  window.METHOD_STORY = {
    title: "조리 영상을 단계로 나누는 법",
    deck: "영상 전체를 비싼 모델에게 보여 주지 않고도 \"어디서 단계가 바뀌는지\" 찾기 위해, 로보터블이 일을 S1~S4 네 단계로 나눈 이유와 KTS·창 변화·TCN이 실제로 어떻게 동작하는지, 그리고 방법 하나하나를 무엇으로 어떻게 쟀고 어디까지 왔는지 정리했습니다.",
    date: "2026-10-30 작성 · 2026-11-10 방법별 결과를 합침",
    by: "로보터블 연구팀",
    readMin: 30,
    hero: fig("fig-pipeline", figPipeline(), "<b>그림 1.</b> 로보터블 방법론의 네 단계. 각 칸은 다른 방법으로 바꿔 끼울 수 있게 나눴다. 칸 안 숫자는 지금 시험 중인 조합(팀 결정 전 제안)이다."),
    html,
  };
})();
