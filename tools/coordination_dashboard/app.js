const $ = s => document.querySelector(s);
const esc = s => String(s ?? '미확인').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const txt = value => typeof value === 'object' && value !== null ? JSON.stringify(value) : String(value ?? '미확인');
const date = t => t && !Number.isNaN(new Date(t).getTime()) ? new Date(t).toLocaleString('ko-KR',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}) : '시각 미확인';
const age = t => {const n=(Date.now()-new Date(t).getTime())/1000;if(!t||!Number.isFinite(n))return '시각 미확인';if(n<0)return '시각 확인 필요';return n<60?`${Math.floor(n)}초 전`:n<3600?`${Math.floor(n/60)}분 전`:`${Math.floor(n/3600)}시간 전`;};
const stale = t => !t || (Date.now()-new Date(t).getTime())>600000;
const percent = n => Number.isFinite(Number(n)) ? (Number(n)*100).toFixed(2) : '—';
const statusMap = {ROUND_COMPLETE:['회차 완료 · 다음 가설','success'],COMPLETE:['실행 완료','success'],COMPLETED:['완료','success'],FAILED:['실패 보존','failed'],RUNNING:['진행 보고','work'],VERIFYING:['검산 중','work'],VERIFYING_REPORT:['보고서 검증 중','work'],PLANNING:['계획 중','work'],RESEARCHING:['논문 탐색','work'],UNKNOWN:['미확인','neutral'],preparation_ready_implementation_pending:['준비 완료 · 구현 대기','warning'],followup_observation:['후속 관찰','work'],BUILDING:['구현 중','work'],READY:['현황판 제공','success']};
const statePill = state => {const [label,kind]=statusMap[state]??[state||'미확인','neutral'];return `<span class="pill ${kind}">${esc(label)}</span>`;};
const roleInfo={research:{name:'모델 자동 개선',icon:'∿',key:'193',accent:'#9580e3'},spring:{name:'Spring · DB 준비',icon:'▤',key:'194',accent:'#7fb5aa'},coordination:{name:'Git · Jira 조율',icon:'◇',key:'198 / 199',accent:'#a2aecb'}};
function resultText(value){
  let item=value;
  if(typeof item==='string'&&item.trim().startsWith('{')){try{item=JSON.parse(item);}catch{}}
  if(item&&typeof item==='object'){
    if(item.f1!==undefined)return `개발 F1 ${percent(item.f1)}% · P ${percent(item.precision)}% / R ${percent(item.recall)}%${item.interpretation||item.note?' · '+(item.interpretation||item.note):''}`;
    return Object.entries(item).map(([key,v])=>v&&typeof v==='object'&&v.f1!==undefined?`${key}: F1 ${percent(v.f1)}%`:typeof v==='object'?`${key}: ${txt(v)}`:`${key}: ${v}`).join(' · ');
  }
  return txt(item||'새 결과 근거 대기');
}
let current=null,selectedNode=null,filter='all',inflight=false;

function render(data){
  current=data;
  $('#connection').textContent='로컬 관측 연결됨';$('#connection-dot').className='dot live';
  $('#collected').textContent=`수집 ${date(data.generated_at)}`;$('#version').textContent=`DATA ${data.version}`;
  $('#error-banner').hidden=true;
  const complete=data.runs.filter(x=>/COMPLETE/.test(x.status)).length;
  const failed=data.runs.filter(x=>/FAIL/.test(x.status)).length;
  const stats=[['관측 중인 역할',`${data.roles.filter(x=>!x.data.read_error).length}<em>/ 3</em>`,'각 역할이 기록한 마지막 상태'],['완료된 실행',`${complete}<em>runs</em>`,`${failed}개 실패 기록도 함께 보존`],['준비된 서비스 계약',`${data.contracts.length}<em>cases</em>`,'설계 준비 · API/DB 시험 미실행'],['운영 모델 승격','미채택','실행 성공과 운영 채택은 별도']];
  $('#summary').innerHTML=stats.map(([label,value,note])=>`<div class="stat"><label>${label}</label><strong>${value}</strong><small>${esc(note)}</small></div>`).join('');
  $('#roles').innerHTML=data.roles.map(role=>{
    const info=roleInfo[role.role],d=role.data||{},missing=!!d.read_error;
    const time=d.updated_at||role.file_modified_at;
    d.latest_result=resultText(d.latest_result);
    const p=d.progress||{},n=Number(p.completed),total=Number(p.total),valid=Number.isFinite(n)&&Number.isFinite(total)&&total>0;
    return `<article class="role-card" style="--accent:${info.accent}"><div class="role-top"><div class="role-icon">${info.icon}</div>${missing?statePill('UNKNOWN'):statePill(d.state)}</div><h3>${info.name}</h3><div class="role-phase">${esc(role.task||("S15P31E109-"+info.key))} · ${esc(d.phase||'상태 파일 대기')}</div><p class="role-action">${esc(d.current_action||'담당의 상태 원본이 아직 없습니다. 작업을 추정하지 않습니다.')}</p>${valid?`<div class="progress"><i style="width:${Math.max(0,Math.min(100,n/total*100))}%"></i></div><div class="progress-label">${esc(p.completed)} / ${esc(p.total)} ${esc(p.unit||'')} · 역할 보고 범위</div>`:''}<div class="role-result">${esc(txt(d.latest_result||'새 결과 근거 대기'))}</div><div class="role-next">다음 · ${esc(txt(d.next_action||'미확인'))}</div><div class="limit-note">${esc((d.limitations||[]).slice(0,2).join(' · '))}</div><div class="role-bottom"><span class="${stale(time)?'stale':''}">근거 ${age(time)}${stale(time)?' · 최신성 확인 필요':''}</span><span>${esc(date(time))}</span></div><div class="role-source">${esc(role.source)}</div></article>`;
  }).join('');
  renderNodes(data.plan);
  renderPipeline(data.plan.pipeline);
  $('#run-count').textContent=`${data.runs.length}개 실행 근거`;
  $('#run-rows').innerHTML=data.runs.slice(0,30).map(run=>`<tr data-run="${esc(run.id)}" data-source="${esc(run.source_id||"reviewed")}"><td>${esc(run.id)}<small>${esc(run.dataset||'')} · ${esc(run.phase||run.failure_stage||'단계 미확인')}</small></td><td>${statePill(run.status)}</td><td><span class="pill neutral">${run.promotion_allowed===true?'허용 보고':run.promotion_allowed===false?'채택 제외':'미확인'}</span></td><td>${esc(age(run.updated_at))}<small>${esc(date(run.updated_at))}</small></td></tr>`).join('')||'<tr><td colspan="4" class="empty">아직 실행 근거가 없습니다.</td></tr>';
  $('#metric-bars').innerHTML=data.metrics.map(m=>`<div class="metric-item"><div class="metric-top"><span>${esc(m.label)}</span><strong>F1 ${percent(m.f1)}%</strong></div><div class="metric-track"><span style="width:${Number(m.f1)*100}%"></span><span style="width:${Number(m.precision)*100}%"></span><span style="width:${Number(m.recall)*100}%"></span></div><small>P ${percent(m.precision)} / R ${percent(m.recall)} · ${esc(m.dataset||'')} · ${esc(m.scope)}</small></div>`).join('')||'<div class="empty">점수 원본 대기</div>';
  renderContracts();
  const git=data.git||{};
  $('#git-state').innerHTML=git.error?`<div class="banner">${esc(git.error)} · 이전 관측을 최신으로 간주하지 않습니다.</div>`:`<div class="git-main"><span class="branch">⑂ ${esc(git.branch)}</span><span class="git-hash">${esc(git.head)}</span></div><div class="git-stats"><span>↑ ${esc(git.ahead)} ahead</span><span>↓ ${esc(git.behind)} behind</span><span>${(git.tracked_changes||[]).length} tracked 변경</span></div><p class="footnote">${esc(git.remote_scope)}<br>Git 수집 ${esc(date(git.observed_at))}</p>`;
  $('#jira-age').textContent=`확인 ${age(data.jira.observed_at)}`;
  $('#jira-rows').innerHTML=(data.jira.issues||[]).map(x=>`<div class="jira-row"><a href="https://ssafy.atlassian.net/browse/${encodeURIComponent(x.key)}" target="_blank" rel="noopener">${esc(x.key.replace('S15P31E109-','-'))} ↗</a><span class="jira-title">${esc(x.summary)}</span><span class="pill ${x.status==='완료'?'success':'neutral'}">${esc(x.status)}</span></div>`).join('')||'<div class="empty">Jira 마지막 조회 스냅샷 대기</div>';
  $('#decision-cards').innerHTML=(data.plan.decisions||[]).map(d=>`<div class="decision-card"><span class="pill ${d.kind==='observed'?'success':'work'}">${esc(d.state)}</span><h3>${esc(d.title)}</h3><p>${esc(d.description)}</p></div>`).join('');
  renderRelease(data.plan.release);
  renderOperatingPolicy(data.plan.operating_policy);
  $('#timeline').innerHTML=data.observations.map(e=>`<div class="event"><time>${esc(date(e.recorded_at))}</time><div class="event-content"><strong>${esc(e.kind)} · ${esc(e.run_id||'공통 계약')}</strong><p>${esc(e.validation_scope||e.interpretation)}</p><small>${esc(e.artifact_path||'경로 미확인')}<br>발생 ${esc(date(e.occurred_at))} / 관측 ${esc(date(e.recorded_at))}</small></div></div>`).join('')||'<div class="empty">관측 event 원본 대기</div>';
}

function renderNodes(plan){
  const nodes=plan.nodes||[];
  const nodeHtml=n=>`<button class="diagram-node ${selectedNode===n.id?'selected':''}" data-node="${esc(n.id)}" data-status="${esc(n.status)}"><strong>${esc(n.title)}</strong><small>${esc(n.subtitle)}</small><small class="node-status">${esc(n.status_label)}</small></button>`;
  $('#research-nodes').innerHTML=nodes.filter(n=>n.lane==='research').map(nodeHtml).join('');
  $('#service-nodes').innerHTML=nodes.filter(n=>n.lane==='service').map(nodeHtml).join('');
  const selected=nodes.find(x=>x.id===selectedNode)||nodes[0];
  if(selected){selectedNode=selected.id;$('#node-detail').innerHTML=`<strong>${esc(selected.title)}</strong> · ${esc(selected.detail)}<br><span class="muted">${esc(selected.evidence||'설계 제안 · 구현 증거 없음')}</span>`;}
}

let policyTab='branches';
function renderOperatingPolicy(policy){
  if(!policy)return;
  let panel=$('#operating-policy');
  if(!panel){panel=document.createElement('div');panel.id='operating-policy';panel.className='panel policy-panel';$('#decisions .section-title').after(panel);}
  const section=policy.sections.find(s=>s.id===policyTab)||policy.sections[0];
  panel.innerHTML=`<div class="card-heading"><h3>${esc(policy.title)}</h3><span class="pill work">상시 승인 + 운영 제안</span></div><p class="policy-lead">${esc(policy.summary)}</p><p class="release-intro">${esc(policy.scope)}</p><div class="policy-statuses">${policy.statuses.map(s=>`<div><strong>${esc(s.label)}</strong><span>${esc(s.text)}</span></div>`).join('')}</div><ol class="user-flow policy-flow">${policy.flow.map(s=>`<li>${esc(s)}</li>`).join('')}</ol><div class="policy-tabs" role="tablist" aria-label="Git Jira 운영 규칙">${policy.sections.map(s=>`<button type="button" role="tab" aria-selected="${s.id===section.id}" aria-controls="policy-content" class="${s.id===section.id?'selected':''}" data-policy-tab="${esc(s.id)}">${esc(s.label)}</button>`).join('')}</div><div id="policy-content" role="tabpanel"><h4>${esc(section.heading)}</h4><p class="release-intro">${esc(section.intro)}</p><div class="policy-table-wrap"><table><thead><tr>${section.columns.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${section.rows.map(row=>`<tr>${row.map(cell=>`<td>${esc(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div><ul class="policy-rules">${section.rules.map(r=>`<li>${esc(r)}</li>`).join('')}</ul></div><details class="policy-sources"><summary>토스에서 확인한 내용과 우리 제안의 근거</summary>${policy.sources.map(s=>`<article><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)} ↗</a><p>확인 · ${esc(s.confirmed)}<br>적용 제안 · ${esc(s.application)}</p></article>`).join('')}<p>아직 적용하지 않은 것 · ${esc(policy.not_applied.join(' · '))}</p></details>`;
}
document.addEventListener('click',event=>{
  const tab=event.target.closest('[data-policy-tab]');
  if(tab){policyTab=tab.dataset.policyTab;renderOperatingPolicy(current.plan.operating_policy);$('#operating-policy [aria-selected="true"]').focus();}
});

let pipelinePreview='s2';
function renderPipeline(pipeline){
  if(!pipeline)return;
  let panel=$('#pipeline-plan');
  if(!panel){panel=document.createElement('div');panel.id='pipeline-plan';panel.className='panel release-panel';$('#architecture').append(panel);}
  const choice=pipeline.changes.find(c=>c.id===pipelinePreview)||pipeline.changes[0];
  panel.innerHTML=`<div class="card-heading"><h3>${esc(pipeline.title)}</h3><span class="pill work">${esc(pipeline.status)}</span></div><p class="release-intro">${esc(pipeline.description)}</p><div class="release-steps pipeline-stages">${pipeline.stages.map((s,i)=>`<article class="release-step"><b>0${i+1}</b><h4>${esc(s.name)}</h4><p>${esc(s.detail)}</p></article>`).join('')}</div><label class="release-intro" for="pipeline-change">어떤 부분을 바꿀까요? <select id="pipeline-change" style="font:inherit;max-width:100%;padding:8px;border:1px solid #e8e3f2;border-radius:6px">${pipeline.changes.map(c=>`<option value="${esc(c.id)}" ${c.id===choice.id?'selected':''}>${esc(c.label)}</option>`).join('')}</select></label><p id="pipeline-impact" class="detail-example release-intro" style="padding:14px">${esc(choice.affected)}</p><p class="release-intro">${esc(pipeline.observed)}</p><div class="release-rules">${pipeline.rules.map(r=>`<div class="release-rule"><strong>${esc(r.title)}</strong>${esc(r.description)}</div>`).join('')}</div>`;
}
document.addEventListener('change',event=>{
  if(event.target.id==='pipeline-change'){pipelinePreview=event.target.value;renderPipeline(current.plan.pipeline);}
});

function renderRelease(release){
  if(!release)return;
  let panel=$('#release-plan');
  if(!panel){panel=document.createElement('div');panel.id='release-plan';panel.className='panel release-panel';$('#decisions').append(panel);}
  panel.innerHTML=`<div class="card-heading"><h3>앱 · 웹 출시까지의 흐름</h3><span class="pill work">출시 준비 전략 · 아직 배포 전</span></div>${current.documents?.launch?'<a class="text-link" href="/document/launch" target="_blank" rel="noopener">최소 출시 API·데이터 계약 원문 보기 ↗</a>':''}<p class="release-intro">${esc(release.context)}</p><div class="release-meta">${Object.entries(release.decisions||{}).map(([k,v])=>`<span>${esc(k)} · ${esc(v)}</span>`).join('')}</div><div class="release-steps">${(release.steps||[]).map((s,i)=>`<article class="release-step"><b>0${i+1} / ${esc(s.state)}</b><h4>${esc(s.title)}</h4><p>${esc(s.description)}</p></article>`).join('')}</div><div class="release-rules">${(release.rules||[]).map(s=>`<div class="release-rule"><strong>${esc(s.title)}</strong>${esc(s.description)}</div>`).join('')}</div>`;
}

function renderContracts(){
  const cases=current.contracts;
  const explain=current.contract_explanations||{},overview=explain.overview||{};
  let intro=$('#contract-intro');
  if(!intro){intro=document.createElement('div');intro.id='contract-intro';intro.className='contract-intro panel';$('#contracts .contract-toolbar').before(intro);}
  intro.innerHTML=`<h3>${esc(overview.title||'사용자 요청을 안전하게 처리하기 위한 설계입니다')}</h3><p>${esc(overview.description||'아직 실제 기능 구현이나 운영 시험이 완료된 것은 아닙니다.')}</p><ol class="user-flow">${(overview.flow||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ol>`;
  $('#contract-summary').textContent=`${cases.length}개 계약 사례 · 실제 API/DB 시험과 수락 증거는 별도로 확인`;
  const filtered=cases.filter(c=>filter==='all'||(filter==='observed'?(c.source_artifacts||[]).length>0:!(c.source_artifacts||[]).length));
  $('#contract-cards').innerHTML=filtered.map(c=>{
    const e=explain.cases?.[c.case_id];
    return `<article class="contract-card" role="button" aria-label="${esc(e?.title||c.case_id)} 자세한 설명" tabindex="0" data-case="${esc(c.case_id)}"><div class="card-heading" style="margin-bottom:4px"><span class="case-id">${esc(c.case_id)}</span><span class="pill ${(c.source_artifacts||[]).length?'work':'neutral'}">${(c.source_artifacts||[]).length?'관측에서 도출':'제안 시나리오'}</span></div><h3>${esc(e?.title||c.title)}</h3><p class="contract-what">${esc(e?.what||c.expected_invariant)}</p>${e?`<div class="contract-example"><b>예를 들면</b><span>${esc(e.example)}</span></div>`:''}<small>${(c.source_artifacts||[]).length}개 원본 근거 · ${c.acceptance_evidence?'수락 근거 있음':'설계 준비 · 실제 시험 전'}</small><span class="contract-more">동작 순서와 용어 보기 ↗</span></article>`;
  }).join('')||'<div class="empty">이 분류에 사례가 없습니다.</div>';
}

function dialog(title,data){$('#dialog-title').textContent=title;$('#dialog-content').innerHTML=`<pre>${esc(JSON.stringify(data,null,2))}</pre>`;$('#detail-dialog').showModal();}
function contractDialog(c){
  const e=current.contract_explanations?.cases?.[c.case_id];
  if(!e)return dialog(c.case_id+' · 계약과 검증 범위',c);
  $('#dialog-title').textContent=e.title;
  $('#dialog-content').innerHTML=`<div class="contract-detail"><p class="detail-lead">${esc(e.what)}</p><div class="detail-status"><span class="pill warning">${c.acceptance_evidence?'수락 근거 등록':'설계 준비 · 실제 API/DB 시험 전'}</span><span>${esc(c.case_id)} · ${esc(c.title)}</span></div><h3>언제 필요한가요?</h3><p>${esc(e.when)}</p><h3>어떻게 동작하나요?</h3><ol>${e.steps.map(s=>`<li>${esc(s)}</li>`).join('')}</ol><div class="detail-example"><h3>실제 사용 예시</h3><p>${esc(e.example)}</p></div><h3>용어를 풀어보면</h3><dl>${e.terms.map(t=>`<dt>${esc(t.term)}</dt><dd>${esc(t.meaning)}</dd>`).join('')}</dl><h3>지금 어디까지 준비했나요?</h3><p>${c.acceptance_evidence?'원본에 수락 근거가 등록돼 있습니다. 아래 원문에서 시험 범위와 결과를 확인하세요.':'필요한 동작과 지켜야 할 조건, 시험할 시나리오를 정리했습니다. 원본 연구 사례가 있다고 해서 이 서버 기능이 구현되거나 복구 시험을 통과한 것은 아닙니다.'}</p><details><summary>개발자를 위한 원본 계약·검증 근거 보기</summary><pre>${esc(JSON.stringify(c,null,2))}</pre></details></div>`;
  $('#detail-dialog').showModal();
}
document.addEventListener('click',async event=>{
  const node=event.target.closest('[data-node]');if(node){selectedNode=node.dataset.node;renderNodes(current.plan);return;}
  const row=event.target.closest('[data-run]');if(row){try{const response=await fetch('/api/run?id='+encodeURIComponent(row.dataset.run)+'&source='+encodeURIComponent(row.dataset.source||'reviewed'));if(!response.ok)throw Error('근거 읽기 실패');dialog(row.dataset.run+' · 원본 근거',await response.json());}catch(e){dialog('읽기 오류',{error:e.message});}return;}
  const card=event.target.closest('[data-case]');if(card){contractDialog(current.contracts.find(x=>x.case_id===card.dataset.case));return;}
  const f=event.target.closest('[data-filter]');if(f){filter=f.dataset.filter;document.querySelectorAll('[data-filter]').forEach(b=>b.classList.toggle('selected',b===f));renderContracts();}
});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('[data-case]')){e.preventDefault();e.target.click();}});
$('#close-dialog').onclick=()=>$('#detail-dialog').close();
$('#refresh').onclick=()=>refresh();
async function refresh(){
  if(inflight)return;inflight=true;
  try{const response=await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(15000)});if(!response.ok)throw Error('HTTP '+response.status);render(await response.json());}
  catch(e){$('#connection-dot').className='dot error';$('#connection').textContent='연결 끊김';$('#error-banner').hidden=false;$('#error-banner').textContent='자동 관측에 연결하지 못했습니다. 아래 값은 마지막 수신 상태입니다. '+e.message;}
  finally{inflight=false;}
}
const updateClock=()=>{$('#clock').textContent=new Date().toLocaleTimeString('ko-KR',{hour12:false});};updateClock();setInterval(updateClock,1000);
setInterval(refresh,3000);refresh();
const observer=new IntersectionObserver(entries=>{for(const e of entries)if(e.isIntersecting)document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+e.target.id));},{rootMargin:'-15% 0px -65% 0px'});document.querySelectorAll('main>section').forEach(s=>observer.observe(s));
