/* 진행 표시 키트 예시: 조각마다 마크업을 그대로 보여 주고, 위 값 막대 하나로 모든 예시의 --v를 바꾼다. */
(function () {
  "use strict";
  const RING = (cls, extra) => `<svg class="pk-ring ${cls || ""}" viewBox="0 0 44 44" aria-hidden="true"${extra || ""}><circle class="pk-ring-track" pathLength="100"/><circle class="pk-ring-fill" pathLength="100"/></svg>`;
  const STEPS5 = ["업로드", "판독", "구간", "확인", "완료"];
  // [묶음, 이름, 쓰는 곳, 값에 따라 다시 그리는 함수(v: 0~1) → 마크업, 가운데 맞춤]
  const ITEMS = [
    ["bars", "막대", "한 가지 비율. 이름·값을 위에 함께", (v) => `<div class="pk"><div class="pk-head"><span class="pk-label">예약 영상 / 정원</span><span class="pk-num">${Math.round(v * 90)}<small>/ 90편</small></span></div>
<div class="pk-bar" role="progressbar" aria-label="예약 영상" style="--v:${v}"><i></i></div></div>`],
    ["bars", "구간 막대", "몇 덩어리 중 몇 개인지", (v) => `<div class="pk"><div class="pk-head"><span class="pk-label"><b>${Math.round(v * 3000).toLocaleString("ko-KR")}</b> / 3,000 구간</span><span class="pk-num">${Math.round(v * 100)}%</span></div>
<div class="pk-segs" style="--v:${v}"><i></i><i></i><i></i><i></i></div></div>`],
    ["bars", "단계 구간", "정해진 단계를 차례로 지날 때", (v) => { const n = Math.min(5, Math.floor(v * 5) + 1); return `<div class="pk"><div class="pk-head"><span class="pk-label">${n}단계 / 5단계</span><span class="pk-num">${Math.round(v * 100)}%</span></div>
<div class="pk-segs${v >= 1 ? " is-done" : ""}" style="--v:${v}"><i></i><i></i><i></i><i></i><i></i></div>
<div class="pk-segs-labels" style="--n:5">${STEPS5.map((s, i) => `<span${i === n - 1 ? ' class="is-now"' : ""}>${s}</span>`).join("")}</div></div>`; }],
    ["bars", "눈금 막대", "0·25·50·75·100 기준선과 함께", (v) => `<div class="pk pk-scale"><div class="pk-head"><span class="pk-label">업로드</span><span class="pk-num">${(v * 100).toFixed(1)}%</span></div>
<div class="pk-bar" role="progressbar" aria-label="업로드" style="--v:${v}"><i></i></div>
<div class="pk-ticks"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div></div>`],
    ["bars", "목표 막대", "목표선(--goal)을 넘었는지", (v) => `<div class="pk"><div class="pk-head"><span class="pk-label">오늘 판독 · 목표 20편</span><span class="pk-num">${Math.round(v * 30)}<small>편</small></span></div>
<div class="pk-goal" style="--goal:.667"><div class="pk-bar" role="progressbar" aria-label="오늘 판독" style="--v:${v}"><i></i></div></div>
<div class="pk-foot"><span>0</span><span>목표 20</span><span>30</span></div></div>`],
    ["bars", "쌓은 막대", "한 정원 안의 여러 몫", (v) => { const a = v * .6, b = v * .3, c = v * .1; return `<div class="pk"><div class="pk-head"><span class="pk-label">정원 90편</span><span class="pk-num">${Math.round(v * 90)}<small>편 찼음</small></span></div>
<div class="pk-stack" role="img" aria-label="확인 끝 ${Math.round(a * 90)}편, 판독 끝 ${Math.round(b * 90)}편, 실패 ${Math.round(c * 90)}편"><i style="--v:${a}"></i><i style="--v:${b}"></i><i style="--v:${c}"></i></div>
<div class="pk-legend"><span>확인 끝 ${Math.round(a * 90)}</span><span>판독 끝 ${Math.round(b * 90)}</span><span>실패 ${Math.round(c * 90)}</span><span class="is-empty">빈자리 ${90 - Math.round(v * 90)}</span></div></div>`; }],
    ["bars", "진행 중 · 모름", "끝을 알면 줄무늬, 모르면 오가는 막대", (v) => `<div class="pk" style="display:grid;gap:14px"><div><div class="pk-head"><span class="pk-label">판독 중</span><span class="pk-num">${Math.round(v * 100)}%</span></div>
<div class="pk-bar is-running" role="progressbar" aria-label="판독 중" style="--v:${v}"><i></i></div></div>
<div><div class="pk-head"><span class="pk-label">서버 응답 기다리는 중</span></div><div class="pk-bar is-unknown" role="progressbar" aria-label="응답 기다리는 중"><i></i></div></div></div>`],
    ["rings", "링", "한 가지 비율을 크게", (v) => `<div class="pk pk-ringbox" role="progressbar" aria-label="확인한 영상" style="--v:${v};--pk-size:132px">${RING()}<div class="pk-center"><b>${Math.round(v * 100)}%</b><span>확인함</span></div></div>`, true],
    ["rings", "조각 링", "칸 수가 정해진 비율(예: 8칸)", (v) => `<div class="pk pk-ringbox" role="progressbar" aria-label="8단계 중" style="--v:${v};--pk-size:132px;--n:8">${RING("is-segmented")}<div class="pk-center"><b>${Math.round(v * 8)}/8</b><span>단계</span></div></div>`, true],
    ["rings", "반원 계기", "속도·사용률처럼 범위 안의 위치", (v) => `<div class="pk pk-gauge" role="progressbar" aria-label="처리 속도" style="--v:${v};--pk-size:200px"><svg viewBox="0 0 44 25" aria-hidden="true"><path class="pk-g-track" pathLength="100" d="M4 22a18 18 0 0 1 36 0"/><path class="pk-g-fill" pathLength="100" d="M4 22a18 18 0 0 1 36 0"/></svg>
<div class="pk-center"><b>${Math.round(v * 200)}초</b><span>영상 1분당</span></div></div>`, true],
    ["rings", "링 목록", "여러 항목의 비율을 나란히", (v) => `<ul class="pk pk-ringlist">${[["판독", "영상 10편 중", v], ["확인", "판독 끝난 10편 중", v * .6], ["모집", "정원 90편 중", v * .2]].map(([t, s, x]) => `<li><span class="pk-ringbox" style="--v:${x}">${RING()}</span><span class="pk-t">${t}<span class="pk-s">${s}</span></span><span class="pk-val">${Math.round(x * 100)}%</span></li>`).join("")}</ul>`],
    ["steps", "세로 타임라인", "단계마다 시각·설명이 있을 때", (v) => { const n = Math.floor(v * 5); return `<ol class="pk pk-timeline">${[["업로드", "영상 6분 12초"], ["AI 판독", "Qwen 27B"], ["구간 나누기", "7개"], ["사람 확인", "고친 곳 3"], ["완료", "로봇 학습 자료로"]].map(([t, s], i) => `<li class="${i < n ? "is-done" : i === n ? "is-now" : ""}"><span class="pk-t">${t}</span><span class="pk-when">${i < n ? `${10 + i * 2}:0${i}` : i === n ? "지금" : ""}</span><span class="pk-s">${s}</span></li>`).join("")}</ol>`; }],
    ["steps", "화살표 단계", "한 줄 흐름에서 지금 위치", (v) => { const n = Math.min(4, Math.floor(v * 5)); return `<ol class="pk pk-steps">${STEPS5.slice(0, 4).map((s, i) => `<li class="${i < n ? "is-done" : i === n ? "is-now" : ""}">${s}</li>`).join("")}</ol>`; }],
    ["steps", "번호 원 단계", "가입·신청처럼 짧은 절차", (v) => { const n = Math.floor(v * 4); return `<ol class="pk pk-circles">${["신청", "동의", "촬영", "업로드"].map((s, i) => `<li class="${i < n ? "is-done" : i === n ? "is-now" : ""}">${s}</li>`).join("")}</ol>`; }],
    ["steps", "점 단계", "쪽 넘김·짧은 안내", (v) => { const n = Math.min(4, Math.floor(v * 5)); return `<ol class="pk pk-dots" aria-label="5쪽 중 ${n + 1}쪽">${[0, 1, 2, 3, 4].map((i) => `<li class="${i < n ? "is-done" : i === n ? "is-now" : ""}"></li>`).join("")}</ol>`; }, true],
    ["steps", "숫자 카운터", "큰 숫자를 따라 올리기(PK.count)", (v) => `<div class="pk" style="text-align:center"><b class="pk-count" style="font-size:52px;letter-spacing:-.03em" data-pk-count="${Math.round(v * 3000)}">0</b><div class="pk-foot" style="justify-content:center">나눈 구간</div></div>`, true],
  ];

  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  let v = .47;
  function draw() {
    document.querySelectorAll(".ex-grid").forEach((g) => {
      g.innerHTML = ITEMS.filter((it) => it[0] === g.dataset.group).map(([, name, use, f, center]) => {
        const m = f(v);
        return `<article class="ex-card"><div class="ex-demo${center ? " center" : ""}">${m}</div><footer><b>${name}</b><span>${use}</span></footer><details><summary>마크업 보기</summary><pre>${esc(m)}</pre></details></article>`;
      }).join("");
    });
    window.PK && window.PK.init(document.getElementById("main"));
  }
  const input = document.getElementById("ex-v"), out = document.getElementById("ex-out");
  let raf = 0;
  input.addEventListener("input", () => { v = input.value / 100; out.textContent = `${input.value}%`; cancelAnimationFrame(raf); raf = requestAnimationFrame(draw); });
  const theme = document.getElementById("ex-theme");
  theme.addEventListener("click", () => {
    const on = document.body.classList.toggle("is-dark");
    document.getElementById("main").classList.toggle("pk-dark", on);
    theme.setAttribute("aria-pressed", String(on)); theme.textContent = on ? "밝게" : "어둡게";
  });
  draw();
})();
