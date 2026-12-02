'use strict';
const dashboardEscape=value=>String(value??'설명 없음').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* The same tokens/components used by the dashboard, shown without measurement data. */
window.DashboardDesign={
 diagram(kind,step,label){
  const drawings={
   question:'<rect x="78" y="30" width="214" height="128" rx="18"/><path d="M78 54h214"/><circle cx="98" cy="42" r="3"/><circle cx="111" cy="42" r="3"/><circle cx="185" cy="106" r="44"/><circle cx="185" cy="106" r="29"/><circle cx="185" cy="106" r="13"/><path class="ds-guide" d="M185 10v162M30 106h310"/><circle class="ds-point" cx="185" cy="106" r="4"/>',
   conditions:'<rect x="45" y="40" width="280" height="112" rx="16"/><path d="M62 64h130M62 78h100M62 108h168M62 122h145"/><rect x="254" y="59" width="51" height="23" rx="11"/><rect x="254" y="96" width="51" height="35" rx="8"/><path d="m268 113 8 8 15-18"/><path class="ds-guide" d="M240 12v160M15 96h340"/><circle class="ds-point" cx="240" cy="96" r="4"/>',
   evidence:'<rect x="34" y="110" width="300" height="35" rx="12"/><path d="M55 111v7M94 111v7M133 111v7M172 111v7M211 111v7M250 111v7M289 111v7"/><rect x="55" y="36" width="66" height="40" rx="10"/><rect x="154" y="36" width="66" height="40" rx="10"/><rect x="253" y="36" width="66" height="40" rx="10"/><path class="ds-guide" d="M88 56c45-42 70 42 100 0s67 20 99 0M185 12v160"/><circle class="ds-point" cx="185" cy="127" r="4"/>',
   next:'<rect x="92" y="35" width="90" height="115" rx="16"/><rect x="133" y="35" width="90" height="115" rx="16"/><rect x="174" y="35" width="90" height="115" rx="16"/><path d="m174 79 22 14-22 14Z"/><path class="ds-guide" d="M31 93h303M196 13v160"/><circle class="ds-point" cx="196" cy="93" r="4"/>'
  };
  const drawing=(drawings[kind]||drawings.question).replace('class="ds-guide"','class="ds-guide flow-line"').replace(/(<circle cx="185" cy="106")/g,'$1 class="ds-ring"');
  const phase=Number.isInteger(step)?` data-step="${step}" data-label="${dashboardEscape(label)}"`:'';
  return '<svg class="ds-diagram" viewBox="0 0 370 185" aria-hidden="true" focusable="false"><g'+phase+'>'+drawing+'</g></svg>';
 },
 motion(cards,id='motion-example'){
  cards=cards||[['question','질문과 범위','살펴볼 질문과 자료의 범위를 먼저 정합니다. 무엇을 확인할지, 무엇은 아직 모르는지 구분합니다.'],['conditions','같은 조건 확인','자료·라벨·평가 기준을 나란히 놓고, 무엇을 함께 비교할 수 있는지 확인합니다.'],['evidence','근거를 따라 읽기','관측한 값과 원본 기록을 연결합니다. 빈 값은 채우지 않고 확인된 범위를 그대로 남깁니다.'],['next','다음 시도 정리','근거에서 다음 질문으로 이어집니다. 이 도식은 읽기 안내이며 실제 작업을 실행하지 않습니다.']];
  return `<figure class="ds-motion" data-motion-id="${dashboardEscape(id)}" data-motion-controls="start" aria-label="연구를 읽는 네 단계의 설명용 움직이는 도식"><figcaption class="ds-diagram-caption">설명용 재생 · 실제 연구 실행·완료·진행률과 관계없습니다. 재생을 멈추거나 한 단계씩 살펴볼 수 있습니다.</figcaption><div class="research-summary ds-process-grid">${cards.map(([kind,title,body],i)=>`<article class="ds-process-card"><span>${String(i+1).padStart(2,'0')} · 연구를 읽는 순서</span><h3>${dashboardEscape(title)}</h3><p>${dashboardEscape(body)}</p>${this.diagram(kind,i+1,title)}</article>`).join('')}</div></figure>`;
 },
 render(){
  return `<section class="ds-guide-intro"><span class="ds-kicker">화면의 공통 언어</span><h2>선은 구조를, 강조는 선택을.</h2><p>가벼운 회색 면 위에 내용을 놓고, 얇은 선으로 관계를 구분합니다. 작은 주황색은 현재 선택과 주목할 위치에만 사용합니다. 아래는 구성 요소 예시이며 실제 연구 측정값이 아닙니다.</p></section>
  <div class="ds-system-grid">
   <section class="card ds-spec"><span class="ds-kicker">01 · 색</span><h2>차분한 바탕, 한 가지 강조</h2><div class="ds-swatches"><div style="--swatch:var(--ds-canvas)"><i></i><b>지면</b><code>#FFFFFF</code></div><div style="--swatch:var(--ds-surface)"><i></i><b>정보 면</b><code>#F5F5F3</code></div><div style="--swatch:var(--ds-ink)"><i></i><b>주요 글자</b><code>#232522</code></div><div style="--swatch:var(--ds-accent)"><i></i><b>선택 강조</b><code>#E8672D</code></div></div><p>주황색은 성공·정확도 향상·실행 중을 뜻하지 않습니다. 상태는 반드시 글자로 함께 표시합니다.</p></section>
   <section class="card ds-spec"><span class="ds-kicker">02 · 글자와 간격</span><h2>Pretendard로 또렷하게</h2><p class="ds-type-demo">질문에서 근거까지</p><p>본문 15px · 줄 높이 1.65 · 보조 설명 13px 이상.<br>간격은 4·8·12·16·24·32·48px, 정보 면의 모서리는 24px를 기준으로 합니다. 제목과 수치에만 크기 차이를 줍니다.</p><div class="ds-spacing-demo" aria-label="간격 예시"><i style="width:8px"></i><i style="width:16px"></i><i style="width:24px"></i><i style="width:32px"></i><i style="width:48px"></i></div></section>
   <section class="card ds-spec"><span class="ds-kicker">03 · 도식</span><h2>관계만 그리고, 결과는 기록으로</h2>${this.diagram('conditions')}<p>장식 도식은 측정값·진행률을 담지 않습니다. 실제 차트에는 방법명·값·단위·범위와 기준을 함께 표시합니다. 미측정은 빈 상태로 두고 0으로 채우지 않습니다.</p></section>
   <section class="card ds-spec"><span class="ds-kicker">04 · 상태와 조작</span><h2>색을 읽지 않아도 이해되게</h2><div class="ds-state-examples"><span class="badge">저장된 기록</span><span class="badge amber">현재 조회 미연결</span><span class="badge red">확인 필요</span></div><div class="ds-example-actions"><a class="button dark" href="#research">현재 연구 보기</a><a class="button" href="#sources">자료 출처 확인</a></div><p>최소 44px의 조작 높이, 키보드 초점 표시, 움직임 줄이기, 작은 화면의 한 열 배치를 적용합니다. 연결 상태와 기록의 과제 상태는 구분합니다.</p></section>
  </div><section class="card ds-spec ds-system-notes"><span class="ds-kicker">적용 범위</span><h2>오늘은 대시보드에 적용했습니다.</h2><p>현재 연구·로컬 관측·과거 기록·데이터 출처가 같은 토큰과 구성 요소를 사용합니다. 연구 점수의 계산, 비교 가능 판정, 운영 계정 인증과 API 접근 범위는 기존 규칙을 따릅니다.</p><a class="button" href="http://127.0.0.1:8766/read/S15P31E109-245">디자인 구현의 코드를 따라 읽기 ↗</a></section>`;
 }
};
