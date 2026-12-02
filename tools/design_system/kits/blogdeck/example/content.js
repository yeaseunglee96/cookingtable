/* blogdeck 예시 — 자리표시 내용만 있다. 새 발표는 이 파일을 복사해 고친다. */
BD.start({
  title: "blogdeck 예시 덱",
  brand: "blogdeck.example",
  intro: "기술 블로그 목록처럼 주제를 늘어놓고, 주제를 누르면 슬라이드로 넘겨 보는 발표 키트의 예시입니다.",
  meta: [["날짜", "YYYY.MM.DD"], ["자리", "발표 자리"], ["발표자", "이름"]],
  topics: [
    {
      group: "보고", tag: "핵심", icon: "chart",
      title: "가장 하고 싶은 말을 한 문장으로 적습니다",
      short: "목록 맨 위 큰 칸에 나옵니다",
      lede: "첫 그룹의 첫 주제는 목록 맨 위에 큰 타일로 나옵니다. 결론을 먼저 쓰고, 뒷받침은 슬라이드에서 합니다.",
      meta: [["분야", "예시"], ["근거", "티켓 키"], ["상태", "진행 중"]],
      slides: [
        {
          h: "큰 숫자",
          html: `<p class="say">숫자 하나를 <em>크게</em> 보여 줍니다.</p>
            ${BD.stats([{ v: "00%", k: "강조할 숫자 — 포인트 색은 하나만", hl: true }, { v: "00 → 00", k: "비교할 숫자" }])}
            <p class="note">출처와 계산 방법은 note에 작게 적습니다.</p>`
        },
        {
          h: "가로 막대",
          html: `<p class="say">비교는 막대 하나에만 색을 칠합니다.</p>
            ${BD.bars([
              { k: "기존 방법", v: 0.4, label: "0.40" },
              { k: "새 방법", v: 0.7, label: "0.70", hl: true }
            ], { max: 1, goal: 0.9, goalLabel: "목표 0.90" })}`
        }
      ]
    },
    {
      group: "보고", tag: "흐름", icon: "pipe",
      title: "단계와 흐름은 flow로 그립니다",
      short: "BD.flow · bd-loop",
      lede: "단계 상자를 화살표로 잇고, 강조할 단계 하나만 검게 칠합니다.",
      meta: [["부품", "BD.flow"]],
      slides: [
        {
          h: "흐름",
          html: `<p class="say">다섯 단계, 하나의 되먹임.</p>
            ${BD.flow([{ n: "01", t: "입력" }, { n: "02", t: "처리" }, { n: "03", t: "판단", hl: true }, { n: "04", t: "출력" }])}
            <p class="bd-loop">03에서 조건을 못 넘으면 → 02로 돌아감</p>`
        },
        {
          h: "피드백 루프",
          html: `<p class="say">되돌아가는 고리는 BD.loop으로 그립니다.</p>
            ${BD.loop({
              steps: [
                { n: "01", t: "입력" },
                { n: "02", t: "처리", loop: true },
                { n: "03", t: "검사", loop: true },
                { n: "04", t: "판단", hl: true },
                { n: "05", t: "출력" }
              ],
              arc: "안 되면 ↺ 02로",
              inner: [
                { b: "확인", t: "결과가 조건을 넘는지 봅니다" },
                { b: "원인 지목", t: "어디가 모자란지 짚습니다" },
                { b: "조정", t: "그 부분만 조금 바꿉니다" },
                { b: "다시 검사", t: "바뀐 부분만 다시 보고 04로" }
              ],
              guard: [["끝:", "조건을 넘으면 05"], ["상한:", "횟수나 시간 제한"]]
            })}
            <p class="note">U자 화살표는 두 번째 상자에서 네 번째 상자까지 고정입니다. 상자는 다섯 개를 기준으로 맞췄습니다.</p>`
        },
        {
          h: "두 갈래와 표",
          html: `<div class="bd-split">
              <div><h3>왼쪽</h3><p class="big">한 줄 요약</p>${BD.list(["근거 하나", "근거 둘"])}</div>
              <div><h3>오른쪽</h3><p class="big">한 줄 요약</p>${BD.list(["근거 하나", "근거 둘"])}</div>
            </div>
            <table class="bd-table" style="margin-top:1.6em"><tr><th>항목</th><th>설명</th></tr><tr><td>표</td><td>카드 없이 선으로만 나눕니다</td></tr></table>`
        }
      ]
    },
    {
      group: "요청", tag: "부탁", icon: "camera",
      title: "부탁할 일은 따로 묶습니다",
      short: "그룹 이름이 바뀌면 목록에 소제목이 생깁니다",
      lede: "group 값이 바뀌면 목록에 얇은 소제목이 생기고, 위쪽 메뉴에도 바로 가기가 생깁니다.",
      meta: [["요청", "무엇을"], ["시기", "언제"]],
      slides: [
        { h: "부탁드리는 것", html: `<p class="say">무엇을, 언제, 왜.</p>${BD.list(["첫째 요청", "둘째 요청", "여쭙고 싶은 것"])}` }
      ]
    }
  ]
});
