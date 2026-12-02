(function(){
 'use strict';
 const data=__DATA__,selected=new Map();
 const e=value=>String(value??'미확인').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const label={v1:'초안',v2:'개선본'};
 const runTitle=run=>run.startsWith('baseline-')?'초안 판독':run.startsWith('candidate-')?'개선본 판독':'개선본 반복 관찰';
 function picture(a,v){return 'assets/visual-library/'+a.id+'/'+v+'.svg';}
 function card(a){
  const v=selected.get(a.id)||a.adopted||a.variants.at(-1)||'v1';selected.set(a.id,v);
  return `<article class="card asset-card"><div class="asset-card-head"><div><span class="ds-kicker">문서 기반 · ${a.observations.length}개 관찰</span><h2>${e(a.title)}</h2></div><span class="badge">${a.observations.length?'이미지 단독 관찰':'평가 전'}</span></div><div class="asset-variants">${a.variants.map(version=>`<button class="button" data-asset="${e(a.id)}" data-version="${version}" aria-pressed="${v===version}">${label[version]||version}</button>`).join('')}</div><a class="asset-open" data-image-link href="${picture(a,v)}" target="_blank" rel="noopener" aria-label="${e(a.title)} 크게 보기"><img data-image src="${picture(a,v)}" alt="${e(a.title)} ${label[v]||v}" width="1200" height="760" loading="lazy"></a><div class="asset-downloads"><a data-svg class="button" href="${picture(a,v)}" download>SVG 내려받기</a><a data-png class="button" href="${picture(a,v).replace('.svg','.png')}" download>평가 PNG 내려받기</a></div><p class="asset-note">${e(a.change||'같은 질문과 이미지 한 장으로 관찰한 결과입니다.')}</p><details><summary>문서 근거와 판독 기록</summary><ul>${a.sources.map(s=>`<li>${e(s.path)}<small>SHA-256 ${e(s.sha256)}</small></li>`).join('')}</ul>${a.observations.map(o=>`<section class="asset-observation"><h3>${runTitle(o.run)}</h3><small>기록 ID ${e(o.run)}</small><p>${e(o.summary)}</p><p>불명확한 점: ${e(o.uncertainties.join(' · ')||'별도 보고 없음')}</p><p class="asset-note">실제 응답 모델 ${e(o.model)} · 원문과 이미지 SHA는 작업 문서에 보존</p></section>`).join('')}</details></article>`;
 }
 function mount(host){
  host.innerHTML=`<section class="asset-intro"><span class="ds-kicker">그림을 만들고, 읽힌 뜻을 확인합니다</span><h2>설명 없이도 관계가 읽히도록.</h2><p>에셋은 여러 문서와 화면에서 다시 쓰는 그림입니다. 문서에 필요한 대상을 먼저 정리하고, 이미지만 본 Gemini의 원문을 대조하며 개선합니다. 이미지 안의 글자는 포함합니다. 사람 이해도·움직임 이해도 시험은 아닙니다.</p></section><div class="asset-kpis"><article><span>문서에서 찾은 대상</span><strong>${data.assets.length}<small>종</small></strong></article><article><span>이미지로 관찰한 에셋</span><strong>${data.assets.filter(x=>x.observations.length).length}<small>종</small></strong></article><article><span>아직 평가하지 않은 대상</span><strong>${data.assets.filter(x=>x.priority!=='P0').length}<small>종</small></strong></article></div><div class="asset-audit"><b>저장된 평가 기록</b><p>생성 요청 예약 ${data.attempts}회 · 응답 보존 ${data.accepted}회 · 응답/사용량 미확인 ${data.unknown}회. 확인 가능한 응답의 총 토큰 ${data.knownTokens.toLocaleString('ko-KR')}개이며 미확인 호출은 합산할 수 없습니다. 청구액은 미확인입니다.</p><p>요청 Gemini 3.8 Flash / medium · 실제 응답 모델 ${e(data.models.join(', ')||'미확인')}. 같은 모델의 새 요청이며 독립된 사람 검토자가 아닙니다. 이 화면은 API를 호출하지 않습니다.</p></div><div class="asset-grid">${data.assets.filter(x=>x.priority==='P0').map(card).join('')}</div><section class="card asset-backlog"><span class="ds-kicker">다음에 그릴 대상</span><h2>문서에서 찾은 에셋 대기 목록</h2><ul>${data.assets.filter(x=>x.priority!=='P0').map(a=>`<li><span>${e(a.title)}</span><span class="badge">미평가</span></li>`).join('')}</ul><p>목록에 있다는 사실은 제작·평가 완료를 뜻하지 않습니다. 출처와 기준을 유지하며 같은 절차로 추가합니다.</p></section><section class="asset-footer"><a class="button" href="http://127.0.0.1:8766/read/S15P31E109-249">에셋과 평가 코드 따라 읽기 ↗</a><p>이전 대화·문서·정답·파일명·채점 기준은 Gemini에 보내지 않았습니다. 초안과 수정본의 관찰은 개발용 기록이며 일반화 성능이 아닙니다.</p></section>`;
  for(const button of host.querySelectorAll('[data-asset][data-version]'))button.onclick=()=>{
   const a=data.assets.find(x=>x.id===button.dataset.asset),v=button.dataset.version;if(!a?.variants.includes(v))return;
   selected.set(a.id,v);const parent=button.closest('.asset-card'),url=picture(a,v);
   parent.querySelector('[data-image]').src=url;parent.querySelector('[data-image]').alt=a.title+' '+label[v];parent.querySelector('[data-image-link]').href=url;parent.querySelector('[data-svg]').href=url;parent.querySelector('[data-png]').href=url.replace('.svg','.png');
   for(const sibling of parent.querySelectorAll('[data-version]'))sibling.setAttribute('aria-pressed',String(sibling.dataset.version===v));
  };
 }
 window.VisualAssets={mount};
})();
