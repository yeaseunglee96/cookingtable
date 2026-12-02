'use strict';
const $ = id => document.getElementById(id);
const player = $('video');
const titles = {friedegg:'계란 프라이',pancake:'팬케이크',salat:'과일 샐러드',sandwich:'샌드위치',scrambledegg:'스크램블 에그'};
const STORE = 'robotable-manual-cooking1080-v1';
let manifest, active, states = {}, editing = null, playbackEnd = null, tick = null;
const timers = {}, inFlight = new Set();
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const round = n => Math.round(n*1000)/1000;
const format = n => {n=Math.max(0,Number(n)||0);return `${String(Math.floor(n/60)).padStart(2,'0')}:${(n%60).toFixed(3).padStart(6,'0')}`;};
const videoInfo = id => manifest.videos.find(v=>v.id===id);
const titleOf = v => v.display_title || titles[v.dish] || v.dish;
const sourceOf = v => v.channel || v.participant || '직접 라벨링';
const frameRate = v => v.nominal_fps || v.fps;
const state = () => states[active];
const blank = id => ({video_id:id,revision:0,author:'',completed:false,segments:[],dirty:false,generation:0,draft:{start_s:0,end_s:'',label:'',notes:'',uncertain:false},saved_at:null,message:'저장된 구간 없음'});
function notice(message){$('notice').textContent=message;$('notice').hidden=!message;}
function persist(){try{localStorage.setItem(STORE,JSON.stringify({schema_version:1,states,hashes:Object.fromEntries(manifest.videos.map(v=>[v.id,v.sha256]))}));}catch{notice('브라우저 로컬 저장 공간이 부족합니다. DB 저장 상태를 확인하고 JSON으로 내보내 주세요.');}}
function currentDraft(){return {start_s:Number($('start').value),end_s:$('end').value===''?'':Number($('end').value),label:$('label').value,notes:$('notes').value,uncertain:$('uncertain').checked};}
function keepDraft(){if(!active)return;state().draft=currentDraft();persist();}
function draftView(){const d=state().draft;for(const k of ['start','end','label','notes'])$(k).value=d[{start:'start_s',end:'end_s',label:'label',notes:'notes'}[k]]??'';$('uncertain').checked=!!d.uncertain;$('editorTitle').textContent=editing?'구간 수정':'새 구간';$('add').textContent=editing?'변경 저장 Enter':'구간 저장 Enter';$('boundary').textContent=editing?'선택 구간을 여기서 분할 B':'여기서 구간 나누기 B';$('finishSegment').disabled=!!editing;$('editorError').textContent='';}
function resetDraft(start){editing=null;state().draft={start_s:round(start??(state().segments.at(-1)?.end_s??0)),end_s:'',label:'',notes:'',uncertain:false};draftView();persist();render();}
function markChanged(){state().dirty=true;state().completed=false;state().generation++;state().message='브라우저 보관됨 · DB 저장 대기';state().conflict=false;persist();render();queue(active);}
function queue(id){clearTimeout(timers[id]);timers[id]=setTimeout(()=>save(id),800);}
async function request(path,options){const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),35000);try{const r=await fetch(path,{...options,signal:controller.signal});const data=await r.json();if(!r.ok){const e=new Error(data.error||`HTTP ${r.status}`);e.status=r.status;throw e;}return data;}finally{clearTimeout(timeout);}}
async function save(id=active){
 const s=states[id];if(!s||!s.dirty||inFlight.has(id)||s.conflict)return;
 inFlight.add(id);const generation=s.generation;
 s.message='DB 저장 중…';if(id===active)render();
 const payload={base_revision:s.revision,author:s.author,completed:s.completed,segments:structuredClone(s.segments)};
 try{const saved=await request('/api/labels/'+encodeURIComponent(id),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});s.revision=saved.revision;s.saved_at=saved.saved_at;s.dirty=s.generation!==generation;s.message=s.dirty?'변경 내용 추가 저장 대기':`DB 저장됨 · 버전 ${s.revision}`;$('dbStatus').textContent='● PostgreSQL 연결됨';}
 catch(e){s.message=e.message;s.conflict=e.status===409;if(e.status!==400&&e.status!==409)$('dbStatus').textContent='DB 저장 실패 · 브라우저 보관됨';}
 finally{inFlight.delete(id);persist();if(id===active)render();if(s.dirty&&!s.conflict&&s.generation!==generation)queue(id);}
}
function coverage(segments,duration){let total=0,last=0,gaps=[];for(const s of segments){if(s.start_s>last+.001)gaps.push([last,s.start_s]);total+=s.end_s-s.start_s;last=s.end_s;}if(last<duration-.001)gaps.push([last,duration]);return {percent:Math.min(100,100*total/duration),gaps};}
function render(){
 if(!active)return;
 const s=state(),v=videoInfo(active),c=coverage(s.segments,v.duration_s);
 $('overall').textContent=`${Object.values(states).filter(x=>x.completed).length} / 5 완료`;
 $('videoList').innerHTML=manifest.videos.map((x,i)=>`<button class="video-card ${x.id===active?'active':''}" data-video="${esc(x.id)}" ${x.id===active?'aria-current="true"':''}><span class="num">${String(i+1).padStart(2,'0')}</span><span><strong>${esc(titleOf(x))}</strong><small>${esc(sourceOf(x))} · ${format(x.duration_s).slice(0,5)}<br>${states[x.id].completed?'✓ 완료':`${states[x.id].segments.length}개 구간 · 진행 중`}</small></span></button>`).join('');
 $('title').textContent=titleOf(v);$('meta').textContent=`${sourceOf(v)} · ${v.width} × ${v.height} · ${frameRate(v).toFixed(2).replace(/\.00$/,'')} fps · ${format(v.duration_s).slice(0,5)}${v.full_recording?' · 원본 전체':` · 원본 ${format(v.source_offset_s).slice(0,5)}–${format(v.source_end_s).slice(0,5)} 연속 구간`}`;
 $('datasetName').textContent=manifest.dataset;$('datasetInfo').textContent=v.height>=1080?'1080p 원본 · 조리 영역 근접 · 연속된 조리 구간 5개':`${v.width} × ${v.height} 원본`;$('sourceLink').href=v.source_url;$('sourceLicense').textContent=v.source_license==='Creative Commons Attribution license (reuse allowed)'?'원본: Creative Commons Attribution':'원본 제작자별 이용 조건';
 $('frameHint').textContent=`시각은 초 단위로 직접 수정할 수 있습니다. 명목 ${frameRate(v).toFixed(2).replace(/\.00$/,'')} fps 기준으로 1프레임은 약 ${(1/frameRate(v)).toFixed(3)}초입니다.`;
 $('coverage').textContent=`구간 지정 ${c.percent.toFixed(1)}%`;
 $('gapInfo').textContent=c.gaps.length?`미지정 ${c.gaps.length}곳 · ${c.gaps.slice(0,3).map(([a,b])=>`${format(a).slice(0,5)}–${format(b).slice(0,5)}`).join(', ')}${c.gaps.length>3?' …':''}`:'영상 전체에 구간이 지정됐습니다.';
 $('count').textContent=`${s.segments.length}개`;
 $('saveState').textContent=s.message;$('complete').textContent=s.completed?'✓ 완료 표시됨 · 해제':'이 영상 완료 표시';$('complete').classList.toggle('done',s.completed);
 $('timeline').innerHTML=s.segments.map((x,i)=>`<button class="${x.id===editing?'selected':''} ${x.uncertain?'uncertain':''}" data-id="${esc(x.id)}" style="left:${100*x.start_s/v.duration_s}%;width:${100*(x.end_s-x.start_s)/v.duration_s}%" title="${i+1}. ${esc(x.label||'라벨 미입력')} ${format(x.start_s)}–${format(x.end_s)}" aria-label="구간 ${i+1} 선택"></button>`).join('')+'<div class="playhead" id="playhead"></div>';
 $('rows').innerHTML=s.segments.map((x,i)=>`<tr data-id="${esc(x.id)}" class="${x.id===editing?'selected':''}"><td>${String(i+1).padStart(2,'0')}</td><td>${format(x.start_s)} → ${format(x.end_s)}</td><td>${(x.end_s-x.start_s).toFixed(2)}초</td><td class="label-cell">${esc(x.label)||'<span class="muted">라벨 미입력</span>'}${x.notes?`<small>${esc(x.notes)}</small>`:''}</td><td>${x.uncertain?'<span class="uncertain-tag">불확실</span>':'—'}</td><td><button class="row-action" data-play="${esc(x.id)}" aria-label="구간 ${i+1} 재생">재생</button><button class="row-action delete" data-delete="${esc(x.id)}" aria-label="구간 ${i+1} 삭제">삭제</button></td></tr>`).join('');
 $('empty').hidden=!!s.segments.length;
 const labels=[...new Set(Object.values(states).flatMap(x=>x.segments.map(y=>y.label)).filter(Boolean))];$('labelSuggestions').innerHTML=labels.map(x=>`<option value="${esc(x)}"></option>`).join('');
 updateClock();
}
function selectVideo(id){if(!states[id]||id===active)return;if(active){keepDraft();save(active);}player.pause();playbackEnd=null;active=id;editing=null;const v=videoInfo(id);player.style.aspectRatio=`${v.width}/${v.height}`;player.src=v.file;player.playbackRate=Number($('speed').value);$('scrub').max=v.duration_s;$('author').value=state().author;draftView();render();}
function updateClock(){if(!active)return;const duration=videoInfo(active).duration_s;$('clock').textContent=`${format(player.currentTime)} / ${format(duration)}`;$('scrub').value=player.currentTime;const line=$('playhead');if(line)line.style.left=`${100*player.currentTime/duration}%`;if(playbackEnd!==null&&player.currentTime>=playbackEnd){player.pause();playbackEnd=null;}}
function seek(t){playbackEnd=null;player.currentTime=Math.max(0,Math.min(t,videoInfo(active).duration_s));updateClock();}
function move(n){player.pause();seek(player.currentTime+n);}
function edit(id){const x=state().segments.find(x=>x.id===id);if(!x)return;player.pause();editing=id;state().draft=structuredClone(x);draftView();seek(x.start_s);render();}
function validate(segments,v){let last=0;const ids=new Set();for(const s of segments){if(!s.id||ids.has(s.id)||!Number.isFinite(s.start_s)||!Number.isFinite(s.end_s)||s.start_s<0||s.end_s>v.duration_s+.001||s.end_s<=s.start_s)throw new Error('시작 < 끝이어야 하며, 영상 길이 안에 있어야 합니다.');if(s.start_s<last-.00001)throw new Error('다른 구간과 시간이 겹칩니다. 경계를 수정해 주세요.');if(typeof s.label!=='string'||typeof s.notes!=='string'||s.label.length>2000||s.notes.length>2000||typeof s.uncertain!=='boolean')throw new Error('라벨/메모 형식이 올바르지 않습니다.');last=s.end_s;ids.add(s.id);}}
function addSegment(endOverride){
 try{const d=currentDraft();if(endOverride!==undefined)d.end_s=round(endOverride);if(d.end_s==='')throw new Error('현재 시각 E로 끝을 지정해 주세요.');const row={id:editing||crypto.randomUUID(),start_s:d.start_s,end_s:d.end_s,label:d.label.trim(),notes:d.notes.trim(),uncertain:d.uncertain};const next=state().segments.filter(x=>x.id!==editing).concat(row).sort((a,b)=>a.start_s-b.start_s);validate(next,videoInfo(active));state().segments=next;markChanged();resetDraft(row.end_s);}catch(e){$('editorError').textContent=e.message;}
}
function boundary(){
 if(!editing){addSegment(player.currentTime);return;}
 try{const time=round(player.currentTime),d=currentDraft();if(!(d.start_s<time&&time<d.end_s))throw new Error('선택 구간의 시작과 끝 사이에서 분할해 주세요.');const original=state().segments.find(x=>x.id===editing);const left={...original,...d,end_s:time};const right={...original,id:crypto.randomUUID(),start_s:time,end_s:d.end_s};const next=state().segments.filter(x=>x.id!==editing).concat(left,right).sort((a,b)=>a.start_s-b.start_s);validate(next,videoInfo(active));state().segments=next;markChanged();edit(right.id);}catch(e){$('editorError').textContent=e.message;}
}
function exportJson(){
 keepDraft();LabelCsv.download(videoInfo(active),state());
}
async function init(){
 try{
 manifest=await request('/api/manifest');let saved={},local=null;
 try{saved=await request('/api/labels');$('dbStatus').textContent='● PostgreSQL 연결됨';}catch(e){notice(e.message);$('dbStatus').textContent='DB 연결 실패';}
 try{local=JSON.parse(localStorage.getItem(STORE));}catch{}
 for(const v of manifest.videos){const server=saved[v.id]||blank(v.id);states[v.id]={...blank(v.id),...server,message:server.revision?`DB 저장됨 · 버전 ${server.revision}`:'저장된 구간 없음'};const cached=local?.states?.[v.id];if(cached&&local.hashes?.[v.id]===v.sha256){states[v.id].draft=cached.draft??states[v.id].draft;if(cached.dirty){validate(cached.segments,v);states[v.id]={...states[v.id],...cached};if(cached.revision!==server.revision&&saved[v.id]){states[v.id].conflict=true;states[v.id].message='DB 버전과 충돌 · JSON 백업 후 다시 불러오기';}else queue(v.id);}}}
 selectVideo(manifest.videos[0].id);persist();
 }catch(e){notice('초기화 실패: '+e.message);$('title').textContent='로컬 서버를 확인해 주세요.';}
}
$('videoList').addEventListener('click',e=>{const b=e.target.closest('[data-video]');if(b)selectVideo(b.dataset.video);});
$('timeline').addEventListener('click',e=>{const b=e.target.closest('[data-id]');if(b)edit(b.dataset.id);else{const r=$('timeline').getBoundingClientRect();seek((e.clientX-r.left)/r.width*videoInfo(active).duration_s);}});
$('rows').addEventListener('click',e=>{const del=e.target.closest('[data-delete]'),play=e.target.closest('[data-play]'),row=e.target.closest('tr[data-id]');if(del){const s=state().segments.find(x=>x.id===del.dataset.delete);if(!confirm(`${format(s.start_s)}–${format(s.end_s)} 구간을 삭제할까요?`))return;state().segments=state().segments.filter(x=>x.id!==s.id);if(editing===s.id)resetDraft();markChanged();}else if(play){const x=state().segments.find(x=>x.id===play.dataset.play);seek(x.start_s);playbackEnd=x.end_s;player.play().catch(()=>{});}else if(row)edit(row.dataset.id);});
document.querySelectorAll('[data-seek]').forEach(b=>b.onclick=()=>{const n=b.dataset.seek;move(n==='frame'?1/frameRate(videoInfo(active)):n==='-frame'?-1/frameRate(videoInfo(active)):Number(n));});
$('play').onclick=()=>{playbackEnd=null;if(player.paused)player.play().catch(()=>{});else player.pause();};
$('speed').onchange=()=>player.playbackRate=Number($('speed').value);
$('scrub').oninput=()=>seek(Number($('scrub').value));
$('setStart').onclick=()=>{$('start').value=round(player.currentTime);keepDraft();};
$('setEnd').onclick=()=>{$('end').value=round(player.currentTime);keepDraft();};
for(const id of ['start','end','label','notes','uncertain'])$(id).addEventListener('input',keepDraft);
$('add').onclick=()=>addSegment();$('boundary').onclick=boundary;$('finishSegment').onclick=()=>addSegment(videoInfo(active).duration_s);$('cancel').onclick=()=>resetDraft();
$('author').oninput=()=>{state().author=$('author').value;state().dirty=true;state().generation++;state().message='작성자 변경 · DB 저장 대기';persist();render();queue(active);};
$('saveNow').onclick=()=>{if(state().conflict){notice(state().message);return;}save();};
$('reload').onclick=async()=>{if(state().dirty&&!confirm('미저장 변경이 있습니다. JSON으로 내보냈나요? 현재 영상의 작업을 DB 버전으로 바꿉니다.'))return;const id=active;if(inFlight.has(id)){notice('저장 중입니다. 저장이 끝난 뒤 다시 불러와 주세요.');return;}try{const loaded=await request('/api/labels/'+encodeURIComponent(id));clearTimeout(timers[id]);states[id]={...blank(id),...loaded,message:loaded.revision?`DB 저장됨 · 버전 ${loaded.revision}`:'저장된 구간 없음'};if(active===id){$('author').value=loaded.author;resetDraft();}persist();notice('DB 버전을 불러왔습니다.');}catch(e){notice(e.message);}};
$('complete').onclick=()=>{if(!state().segments.length){notice('구간을 하나 이상 입력해 주세요.');return;}const c=coverage(state().segments,videoInfo(active).duration_s);if(!state().completed&&c.gaps.length&&!confirm(`미지정 구간이 ${c.gaps.length}곳 있습니다. 이 상태로 완료 표시할까요?`))return;state().completed=!state().completed;state().dirty=true;state().generation++;state().message='완료 상태 저장 대기';persist();render();queue(active);};
$('export').onclick=exportJson;$('import').onclick=()=>$('importFile').click();
$('importFile').onchange=async()=>{const file=$('importFile').files[0];if(!file)return;try{const d=JSON.parse(await file.text());if(d.schema_version!==1||!Array.isArray(d.videos))throw new Error('지원하지 않는 JSON 형식입니다.');const incoming=[],ids=new Set();for(const v of d.videos){const known=videoInfo(v.id);if(!known||known.sha256!==v.sha256||ids.has(v.id)||!v.annotation)throw new Error('영상 ID 또는 해시가 다릅니다.');ids.add(v.id);validate(v.annotation.segments,known);if(typeof v.annotation.author!=='string'||v.annotation.author.length>100||typeof v.annotation.completed!=='boolean'||(v.annotation.completed&&!v.annotation.segments.length))throw new Error('작성자/완료 상태 형식이 올바르지 않습니다.');incoming.push(v);}if(!incoming.length)throw new Error('영상이 없습니다.');if(incoming.some(v=>states[v.id].segments.length)&&!confirm('선택된 영상의 현재 작업을 가져온 JSON으로 바꿀까요? 이전 DB 버전은 남습니다.'))return;for(const v of incoming){const s=states[v.id];s.segments=v.annotation.segments;s.author=v.annotation.author;s.completed=v.annotation.completed;s.dirty=true;s.generation++;s.message='JSON 불러옴 · DB 저장 대기';queue(v.id);}resetDraft();$('author').value=state().author;persist();render();notice(`${incoming.length}개 영상의 라벨을 불러왔습니다.`);}catch(e){notice('불러오기 실패: '+e.message);}finally{$('importFile').value='';}};
document.addEventListener('keydown',e=>{if(!active||e.ctrlKey||e.metaKey||e.altKey)return;if(e.key==='Enter'&&e.target.tagName==='INPUT'&&['start','end','label'].includes(e.target.id)){e.preventDefault();addSegment();return;}if(['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)||e.target.isContentEditable)return;const key=e.key.toLowerCase();if(key===' '){e.preventDefault();$('play').click();}else if(key==='arrowleft'||key==='arrowright'){e.preventDefault();move((key==='arrowleft'?-1:1)*(e.shiftKey?5:1));}else if(key===','||key==='.'){e.preventDefault();move((key===','?-1:1)/frameRate(videoInfo(active)));}else if(key==='b'){e.preventDefault();boundary();}else if(key==='s'){e.preventDefault();$('setStart').click();}else if(key==='e'){e.preventDefault();$('setEnd').click();}else if(key==='enter'&&e.target.tagName!=='BUTTON'){e.preventDefault();addSegment();}});
player.addEventListener('error',()=>notice('영상 재생에 실패했습니다. 로컬 서버와 videos 폴더를 확인해 주세요.'));
player.addEventListener('timeupdate',updateClock);player.addEventListener('play',()=>{clearInterval(tick);tick=setInterval(updateClock,60);});player.addEventListener('pause',()=>clearInterval(tick));
window.addEventListener('beforeunload',e=>{if(!manifest)return;keepDraft();if(Object.values(states).some(s=>s.dirty)){e.preventDefault();e.returnValue='';}});
setInterval(async()=>{if(!manifest)return;try{await request('/api/health');$('dbStatus').textContent='● PostgreSQL 연결됨';for(const id of Object.keys(states))if(states[id].dirty&&!states[id].conflict)save(id);}catch{$('dbStatus').textContent='DB 연결 끊김 · 브라우저 보관됨';}},20000);
init();

// CSV contains labels for the currently selected video; JSON is accepted only for old backups.
const legacyImportHandler = $('importFile').onchange;
$('importFile').onchange = async () => {
 const file = $('importFile').files[0]; if (!file) return;
 if (!file.name.toLowerCase().endsWith('.csv')) return legacyImportHandler();
 try {
  if (!active) throw new Error('원본 영상을 먼저 선택해 주세요.');
  if (inFlight.has(active) || state().conflict) throw new Error('저장 중이거나 충돌한 영상입니다.');
  const segments = LabelCsv.parse(await file.text()).map(s => ({...s,id:crypto.randomUUID(),notes:'',uncertain:false}));
  validate(segments, videoInfo(active));
  if (state().segments.length && !confirm('현재 선택한 영상의 라벨을 CSV 내용으로 바꿀까요? 먼저 CSV로 백업해 주세요.')) return;
  state().segments=segments;markChanged();resetDraft(segments.at(-1)?.end_s ?? 0);
  notice('현재 영상에 CSV 구간을 불러왔습니다. 저장 상태를 확인해 주세요.');
 } catch (error) { notice('불러오기 실패: '+error.message); }
 finally { $('importFile').value=''; }
};
