'use strict';
document.documentElement.classList.remove('no-js');
const sections=[...document.querySelectorAll('main section[id]')];
const nav=[...document.querySelectorAll('.toc a')];
let scheduled=false;
function updateReading(){
 const max=document.documentElement.scrollHeight-innerHeight;
 const progress=max>0?Math.max(0,Math.min(100,scrollY/max*100)):0;
 document.querySelector('.progress-fill').style.width=progress+'%';
 document.querySelector('#read-percent').textContent=String(Math.round(progress)).padStart(2,'0')+'%';
 let current=sections[0]?.id;
 for(const section of sections)if(section.getBoundingClientRect().top<innerHeight*.32)current=section.id;
 nav.forEach(a=>{const active=a.hash==='#'+current;a.classList.toggle('active',active);if(active)a.setAttribute('aria-current','location');else a.removeAttribute('aria-current');});
 scheduled=false;
}
addEventListener('scroll',()=>{if(!scheduled){scheduled=true;requestAnimationFrame(updateReading);}},{passive:true});
addEventListener('resize',updateReading);updateReading();
document.querySelectorAll('[data-print]').forEach(button=>button.addEventListener('click',()=>print()));
const money=n=>'$'+n.toFixed(2);
function updateBudget(){
 const teacher=Number(document.querySelector('#teacher-hours').value);
 const student=Number(document.querySelector('#student-hours').value);
 const gpu=teacher*1.79+student*1.09;
 const spend=gpu+20;
 const rest=300-spend;
 document.querySelector('#teacher-value').textContent=teacher+'시간';
 document.querySelector('#student-value').textContent=student+'시간';
 document.querySelector('#sim-cost').textContent=money(spend);
 document.querySelector('#sim-reserve').textContent=(rest<0?'초과 ':'잔여 ')+money(Math.abs(rest));
 document.querySelector('#sim-reserve').classList.toggle('over-budget',rest<0);
 document.querySelector('#budget-notice').textContent=rest<0?'총 300달러 상한을 넘는 가정입니다. 시간을 줄여야 합니다.':'단가와 시간으로 계산한 가정입니다. 실제 비용·재고·처리량을 뜻하지 않습니다.';
}
document.querySelectorAll('.budget-input').forEach(input=>input.addEventListener('input',updateBudget));
document.querySelector('#reset-budget').addEventListener('click',()=>{document.querySelector('#teacher-hours').value=32;document.querySelector('#student-hours').value=88;updateBudget();});
updateBudget();
let toastTimer;
function toast(text){const el=document.querySelector('#toast');el.textContent=text;el.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.hidden=true,3500);}
document.querySelectorAll('[data-export]').forEach(button=>button.addEventListener('click',()=>{
 const source=document.querySelector('#'+button.dataset.export+' svg');
 if(!source)return;
 const clone=source.cloneNode(true);
 clone.setAttribute('xmlns','http://www.w3.org/2000/svg');
 clone.querySelectorAll('.motion-active').forEach(n=>n.classList.remove('motion-active'));
 const style=document.createElementNS('http://www.w3.org/2000/svg','style');
 style.textContent=document.querySelector('#embedded-font').textContent+' text{font-family:Pretendard,sans-serif}';
 clone.prepend(style);
 const blob=new Blob([new XMLSerializer().serializeToString(clone)],{type:'image/svg+xml;charset=utf-8'});
 const url=URL.createObjectURL(blob),a=document.createElement('a');
 a.href=url;a.download='robotable-'+button.dataset.export+'.svg';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 toast('Pretendard가 내장된 SVG를 저장했습니다.');
}));
const reviewText=`요리 특화 소형 VLM · 일주일 실험 검토안
상태: 팀 검토 전. GPU·학습·유료 API 실험 미실행.
제안: 먼저 1~2일, 총 30달러 이내로 추가학습 전 소형 모델과 추가 관측의 효과를 확인한다.
확대: 같은 사진에서 교사 이점·학습 자료·검토 인력이 확인된 경우에만 2B LoRA 출력 증류 한 차례. 전체 비용 상한은 300달러이며 초기 비용도 포함한다.
비교: 추가학습 전 2B, 같은 추가 장수·라운드의 선택적/균등 관측, 같은 입력 교사. 0.8B와 출력 증류는 조건부.
평가: 관측 가능한 동작 누락·환각, 단계 구간, 종단 시간 p50/p95, 영상당 비용. AI 참조 일치도와 화면 근거 확인을 구분한다.
데이터: 402 시험20 중 10개가 408 평가와 중복. 새 최종 평가의 노출 이력을 확인하고 출처 단위로 분리한다.
중단: 품질 근거가 부족하거나, 선택적 관측이 균등 추가보다 유용하지 않거나, 초기 비용 상한에 도달하면 확대하지 않는다.
팀에서 정할 것: 초기 실험 범위·비용, 평가 자료·허용 품질 손실, 실행·검수 담당자.
검토 문서: S15P31E109-427 (2026-11-05)`;
document.querySelector('#copy-review').addEventListener('click',async()=>{
 const status=document.querySelector('#copy-status');
 try{if(!navigator.clipboard?.writeText)throw new Error('clipboard unavailable');await navigator.clipboard.writeText(reviewText);status.textContent='검토 요약을 복사했습니다.';}
 catch{const area=document.querySelector('#copy-fallback');area.hidden=false;area.value=reviewText;area.focus();area.select();status.textContent='아래 요약을 선택해 복사해 주세요.';}
});
