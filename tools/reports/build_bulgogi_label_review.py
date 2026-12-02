
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Build an offline, read-only video labeling review page from saved results."""
import json
import os
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
EXP = ROOT / 'experiments/boundary_detection/all_methods_20261013'
OUT = ROOT / 'docs/reports/bulgogi_label_review'
OUT.mkdir(parents=True, exist_ok=True)
summary = json.loads((EXP / 'summary.json').read_text(encoding='utf-8'))
assert summary['status'] == 'complete'
methods = [dict(id=r['method'], title=r['method'], score=r['composite_score'],
                segments=r['segments'], alias_of=r['alias_of'], family=r['family'])
           for r in summary['ranking']]
for method in ['baseline', 'adaptive']:
    segments = json.loads((ROOT / 'experiments/review_loop/bulgogi_tracked' / f'{method}_segments.json').read_text(encoding='utf-8'))
    methods.append(dict(id=f'previous_{method}', title=f'이전 실험 · {method}',
                        segments=segments, score=None, alias_of=None, family='previous'))
reference = json.loads((EXP / 'reference.json').read_text(encoding='utf-8'))
boundaries = reference['boundaries']
times = [0] + [b['time_s'] for b in boundaries] + [986]
labels = [reference['initial_label']] + [b['after'] for b in boundaries]
ref_segments = [dict(start_s=a, end_s=b, label=label) for a,b,label in zip(times,times[1:],labels)]
methods.append(dict(id='development_reference',title='개발 참조 라벨 · 사람 정답 아님',
                    segments=ref_segments,score=None,alias_of=None,family='reference'))
payload = dict(methods=methods, reference=ref_segments, duration_s=986, source_offset_s=1560,
               video_sha256=summary['protocol']['source_sha256'])
video = ROOT / summary['protocol']['video']
assert video.exists()
video_relative = Path(os.path.relpath(video, OUT)).as_posix()
template = r'''<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>불고기 영상 · 구간 라벨 검토</title>
<style>
:root{--ink:#1c2935;--muted:#607180;--line:#dce3e7;--teal:#087f80}*{box-sizing:border-box}body{margin:0;background:#f2f5f5;color:var(--ink);font:15px/1.55 "Malgun Gothic",system-ui,sans-serif}main{max-width:1480px;margin:auto;padding:28px}header{margin-bottom:22px}h1{font-size:28px;letter-spacing:-1px;margin:4px 0 8px}.eyebrow{font-size:12px;font-weight:700;letter-spacing:2px;color:var(--teal)}p{margin:8px 0}.muted{color:var(--muted)}.layout{display:grid;grid-template-columns:minmax(360px,1.05fr) minmax(460px,1fr);gap:20px;align-items:start}.panel{background:white;border:1px solid var(--line);border-radius:14px;overflow:hidden}.player{position:sticky;top:16px}.pad{padding:18px 20px}video{display:block;width:100%;aspect-ratio:854/480;background:#111}.status{font-size:18px;font-weight:700;margin:0 0 5px}.times{font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px}.buttons{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}button,select{font:inherit}button{border:1px solid var(--line);background:white;border-radius:7px;padding:7px 11px;color:var(--ink);cursor:pointer}button:hover{background:#e7f4f2;border-color:var(--teal)}button.primary{background:var(--teal);color:white;border-color:var(--teal)}button:focus-visible,select:focus-visible,tr:focus-visible{outline:3px solid #f0b74b;outline-offset:2px}select{width:100%;padding:10px;border:1px solid #b9c9cc;border-radius:7px;background:#fff}.methodinfo{font-size:12px;margin-top:8px;color:var(--muted)}.legend{display:flex;gap:9px 16px;flex-wrap:wrap;font-size:11px;margin:12px 0}.legend span{display:flex;gap:5px;align-items:center}.dot{width:9px;height:9px;border-radius:50%;display:inline-block}.timeline{display:flex;height:28px;gap:1px;margin:5px 0 12px;overflow:hidden;border-radius:4px;background:#eee}.timeline button{padding:0;border:0;border-radius:0;min-width:3px;position:relative}.timeline button:hover{filter:brightness(1.2)}.lane-title{font-size:12px;color:var(--muted)}table{border-collapse:collapse;width:100%;font-size:13px}th{font-size:11px;text-align:left;color:var(--muted);font-weight:600;padding:10px 12px;background:#f6f8f9}td{padding:13px 12px;border-top:1px solid var(--line);vertical-align:middle}tbody tr{cursor:pointer}tbody tr:hover{background:#f3faf9}tbody tr.active{background:#e0f3ef;box-shadow:inset 4px 0 var(--teal)}td button{padding:5px 7px;font-size:12px;white-space:nowrap}.label{display:flex;align-items:center;gap:7px;font-weight:700}.sub{color:var(--muted);font-size:11px;margin-top:3px;white-space:nowrap}.row-actions{display:flex;gap:5px;flex-wrap:wrap}.notice{padding:12px 15px;background:#fff7e7;border:1px solid #f2dfb5;border-radius:8px;margin-top:14px;font-size:12px}.error{color:#a62f28;display:none}.footer{font-size:12px;color:var(--muted);margin:22px 0}h2{font-size:16px;margin:0 0 12px}.pill{display:inline-block;padding:2px 6px;background:#edf2f5;border-radius:4px;font-size:11px;margin-left:6px}.boundarybuttons{display:flex;gap:6px;flex-wrap:wrap}.boundarybuttons button{font-size:11px}.keyboard{font-size:11px;color:var(--muted);margin-top:12px}@media(max-width:1000px){.layout{grid-template-columns:1fr}.player{position:static}main{padding:16px}h1{font-size:23px}td,th{padding:10px 8px}}
</style></head><body><main>
<header><div class="eyebrow">ROBOTABLE / VIDEO LABEL REVIEW</div><h1>불고기 영상 · 구간 라벨 검토</h1>
<p class="muted">구간 행을 누르면 <b>시작 5초 전부터 끝 5초 후까지</b> 재생합니다. <b>시작 / 끝 ±5초</b> 버튼은 경계 주변 10초만 재생합니다.</p></header>
<div class="layout"><section class="panel player"><video id="video" controls preload="metadata" src="__VIDEO__"></video>
<div class="pad"><p class="status" id="status">검토할 구간을 선택하세요</p><div class="times" id="window">원본 26:00–42:26 · 저장 영상 00:00–16:26</div>
<div class="buttons"><button id="replay" class="primary">선택 범위 다시 재생</button><button id="pause">일시 정지</button><button id="free">범위 제한 해제</button></div>
<p class="times" id="position">현재 시각 —</p><p id="error" class="error" role="alert"></p>
<div class="notice">이 화면의 라벨은 모델의 관측 결과입니다. 비교용 개발 참조도 사람 정답이 아닙니다. 작은 재료 투입·반복 소스 추가는 큰 단계 라벨에 포함되지 않을 수 있습니다.</div>
<p class="keyboard">구간 선택 후 ← / → 키: 이전 / 다음 구간 · 선택 범위 끝에서 자동 정지</p>
</div></section>
<section class="panel"><div class="pad"><label for="method"><h2>확인할 분석 결과</h2></label><select id="method"></select><div id="methodinfo" class="methodinfo"></div>
<div class="legend" id="legend"></div><div class="lane-title">선택한 방법 · 구간 클릭</div><div id="timeline" class="timeline"></div>
<div class="lane-title">개발 참조 · 구간 클릭</div><div id="reference" class="timeline"></div>
<p class="times">표의 시간은 원본 영상 기준입니다. 각 행 아래에 저장 영상 기준 시간도 표시합니다.</p></div>
<table><thead><tr><th>#</th><th>구간 라벨 / 시간</th><th>경계 확인</th></tr></thead><tbody id="segments"></tbody></table>
<div class="pad"><h2>개발 참조의 경계 확인</h2><div id="boundaries" class="boundarybuttons"></div></div></section></div>
<p class="footer">불고기 저장 영상 986초 · 최근 벤치마크 77개 조건 + 이전 실험 2개 + 개발 참조 · 영상 시작과 끝에서는 ±5초 범위를 확보 가능한 길이로 제한합니다.</p>
</main><script>
const DATA=__DATA__;
const names={empty_pan:'빈 팬',beef_cooking:'고기 볶기',beef_removal:'고기 건져내기',vegetables_cooking:'채소 볶기',beef_vegetables_cooking:'고기·채소 볶기',sauce_cooking:'소스 조리',butter_finish:'버터 마무리',unknown:'판단 불가'};
const colors={empty_pan:'#7b8997',beef_cooking:'#a95b68',beef_removal:'#b18b50',vegetables_cooking:'#459565',beef_vegetables_cooking:'#c7833e',sauce_cooking:'#8871ae',butter_finish:'#bcab48',unknown:'#444'};
const el=id=>document.getElementById(id),video=el('video');let method=DATA.methods[0],selected=-1,range=null,requestId=0;
function stamp(t){const total=Math.round(t*100)/100;return `${Math.floor(total/60).toString().padStart(2,'0')}:${(total%60).toFixed(2).padStart(5,'0')}`}
function original(t){return stamp(t+DATA.source_offset_s)}
function clamp(t){return Math.max(0,Math.min(DATA.duration_s,t))}
function rangeFor(s,mode){return mode==='start'?[clamp(s.start_s-5),clamp(s.start_s+5)]:mode==='end'?[clamp(s.end_s-5),clamp(s.end_s+5)]:[clamp(s.start_s-5),clamp(s.end_s+5)]}
function dot(label){const d=document.createElement('i');d.className='dot';d.style.background=colors[label]||'#444';return d}
function selectRow(i){selected=i;[...el('segments').children].forEach((tr,j)=>{tr.classList.toggle('active',j===i);tr.setAttribute('aria-selected',j===i?'true':'false')})}
async function playRange(start,end,title){const token=++requestId;video.pause();range={start,end,title};el('status').textContent=title;el('window').textContent=`원본 ${original(start)}–${original(end)} · 저장 영상 ${stamp(start)}–${stamp(end)} · ${(end-start).toFixed(2)}초`;el('error').style.display='none';
 if(video.readyState===0)await new Promise(resolve=>video.addEventListener('loadedmetadata',resolve,{once:true}));if(token!==requestId)return;
 try{
  if(Math.abs(video.currentTime-start)>.02){await new Promise((resolve,reject)=>{const done=()=>{clearTimeout(timer);video.removeEventListener('seeked',done);resolve()};const timer=setTimeout(()=>{video.removeEventListener('seeked',done);reject(new Error('영상 탐색이 지연되었습니다. 다시 재생을 눌러주세요.'))},10000);video.addEventListener('seeked',done);video.currentTime=start})}
  if(token!==requestId)return;
  if(Math.abs(video.currentTime-start)>.5)throw new Error('선택한 시각으로 이동하지 못했습니다. 다시 재생을 눌러주세요.');
  await video.play()
 }catch(e){el('error').textContent=e.message;el('error').style.display='block'}
}
function review(i,mode='segment'){selectRow(i);const s=method.segments[i],[start,end]=rangeFor(s,mode);const suffix=mode==='start'?'시작 경계 ±5초':mode==='end'?'끝 경계 ±5초':'전체 구간 + 앞뒤 5초';return playRange(start,end,`${i+1}. ${names[s.label]||s.label} · ${suffix}`)}
function button(text,fn){const b=document.createElement('button');b.textContent=text;b.addEventListener('click',e=>{e.stopPropagation();fn()});return b}
function lane(target,segments,onClick){target.replaceChildren();segments.forEach((s,i)=>{const b=button('',()=>onClick(i));b.style.flexGrow=s.end_s-s.start_s;b.style.flexBasis='0';b.style.background=colors[s.label]||'#444';b.title=`${names[s.label]} · ${original(s.start_s)}–${original(s.end_s)}`;b.setAttribute('aria-label',b.title);target.append(b)})}
function render(){el('segments').replaceChildren();selected=-1;const details=[];if(method.score!==null)details.push(`종합 점수 ${(method.score*100).toFixed(2)} / 100`);if(method.alias_of)details.push(`동일 입력 재사용: ${method.alias_of}`);details.push(`${method.segments.length}개 구간`);el('methodinfo').textContent=details.join(' · ');
 method.segments.forEach((s,i)=>{const tr=document.createElement('tr');tr.tabIndex=0;tr.setAttribute('aria-selected','false');tr.addEventListener('click',()=>review(i));tr.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();review(i)}});const num=document.createElement('td');num.textContent=i+1;const info=document.createElement('td'),label=document.createElement('div');label.className='label';label.append(dot(s.label),document.createTextNode(names[s.label]||s.label));const time=document.createElement('div');time.textContent=`${original(s.start_s)} → ${original(s.end_s)}`;const sub=document.createElement('div');sub.className='sub';sub.textContent=`저장 ${stamp(s.start_s)}–${stamp(s.end_s)} · ${(s.end_s-s.start_s).toFixed(2)}초`;info.append(label,time,sub);const actions=document.createElement('td'),wrap=document.createElement('div');wrap.className='row-actions';wrap.append(button('시작 ±5초',()=>review(i,'start')),button('끝 ±5초',()=>review(i,'end')));actions.append(wrap);tr.append(num,info,actions);el('segments').append(tr)});
 lane(el('timeline'),method.segments,i=>review(i));lane(el('reference'),DATA.reference,i=>{const s=DATA.reference[i],[start,end]=rangeFor(s,'segment');selectRow(-1);playRange(start,end,`개발 참조 · ${names[s.label]} · 전체 구간 + 앞뒤 5초`)});
}
DATA.methods.forEach(m=>{const o=document.createElement('option');o.value=m.id;o.textContent=m.title+(m.score===null?'':` · ${(m.score*100).toFixed(2)}점`);el('method').append(o)});el('method').addEventListener('change',()=>{video.pause();range=null;requestId++;method=DATA.methods.find(m=>m.id===el('method').value);el('status').textContent='검토할 구간을 선택하세요';el('window').textContent='구간 행 또는 경계 버튼을 누르세요';render()});
Object.entries(names).forEach(([label,name])=>{const span=document.createElement('span');span.append(dot(label),document.createTextNode(name));el('legend').append(span)});
DATA.reference.slice(1).forEach((s,i)=>{el('boundaries').append(button(`${original(s.start_s)} · ${names[s.label]}`,()=>{selectRow(-1);playRange(clamp(s.start_s-5),clamp(s.start_s+5),`개발 참조 경계 · ${names[DATA.reference[i].label]} → ${names[s.label]}`)}))});
el('replay').addEventListener('click',()=>{if(range)playRange(range.start,range.end,range.title);else review(0)});el('pause').addEventListener('click',()=>video.pause());el('free').addEventListener('click',()=>{range=null;requestId++;el('window').textContent='범위 제한 해제 · 영상 전체를 자유롭게 탐색할 수 있습니다.'});
function monitor(){el('position').textContent=`현재 원본 ${original(video.currentTime)} · 저장 ${stamp(video.currentTime)}`;if(range&&!video.seeking&&!video.paused&&video.currentTime>=range.end){video.pause();video.currentTime=range.end}requestAnimationFrame(monitor)}
video.addEventListener('error',()=>{el('error').textContent='영상을 불러오지 못했습니다. 저장소의 data/youtube 영상 파일과 이 HTML의 상대 경로를 확인하세요.';el('error').style.display='block'});
document.addEventListener('keydown',e=>{if(['SELECT','BUTTON','INPUT','VIDEO'].includes(e.target.tagName))return;if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();review(Math.max(0,Math.min(method.segments.length-1,selected+(e.key==='ArrowRight'?1:-1))))}});
render();requestAnimationFrame(monitor);
</script></body></html>'''
html = template.replace('__VIDEO__', video_relative).replace('__DATA__',json.dumps(payload,ensure_ascii=False).replace('</',r'<\/'))
# All embedded JSON is generated locally; no external assets or fetch needed.
(OUT/'index.html').write_text(html,encoding='utf-8')
(OUT/'review_data.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
print(OUT/'index.html')
print(f'{len(methods)} selectable results; video: {video_relative}')
