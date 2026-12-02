// HTML-only authoring. Edit slides.json, then run this script from the repo root.
const fs=require('node:fs');
const path=require('node:path');
const benchmark=require('./benchmark-visuals.js');
const planning=require('./planning-visuals.js');
const s2=require('./s2-visuals.js');
const research=require('./research-visuals.js');
const here=__dirname;
const deck=JSON.parse(fs.readFileSync(path.join(here,'slides.json'),'utf8'));
const font=fs.readFileSync('tools/reports/md_report/fonts/PretendardVariable.woff2').toString('base64');
const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ink='#18243A',purple='#6D4CBB',muted='#596579';
function object(o){
 const pos=`left:${o.x}px;top:${o.y}px;width:${o.w}px;height:${o.h}px;`;
 if(o.kind==='text')return `<div class="object text" style="${pos}font-size:${o.size}px;font-weight:${o.bold?700:400};color:${o.color};text-align:${o.align}">${esc(o.value)}</div>`;
 if(o.kind==='table')return `<table class="object" style="${pos}"><colgroup>${o.widths.map(w=>`<col style="width:${w}px">`).join('')}</colgroup><tbody>${o.values.map((row,r)=>`<tr>${row.map(v=>`<${r?'td':'th'}>${esc(v)}</${r?'td':'th'}>`).join('')}</tr>`).join('')}</tbody></table>`;
 return `<div class="object ${o.kind}" style="${pos}background:${o.fill}"></div>`;
}
function svg(body,label){return `<svg class="visual" viewBox="0 0 1128 340" role="img" aria-label="${esc(label)}"><title>${esc(label)}</title>${body}</svg>`;}
function resultChart(){
 return svg(`<text x="0" y="30" class="small">경계 F1, ±3초</text>
 <g data-step="1"><text x="0" y="107">공통 문맥 기준선</text><rect x="340" y="65" width="347.2" height="62" rx="2" fill="#C7CED9"/><text x="705" y="107" class="value">34.72%</text><text x="340" y="162" class="small">유효 지원 26.17% · 정밀도 63.58%</text></g>
 <g data-step="2"><text x="0" y="245">짧은 문맥 보완</text><rect x="340" y="203" width="556.7" height="62" rx="2" fill="${purple}"/><text x="915" y="245" class="value accent">55.67%</text><text x="340" y="300" class="small">유효 지원 66.03% · 정밀도 64.36%</text></g>`,'지원 조건별 AI100 개발 결과');
}
function s2Chart(){
 const points=[{x:810,y:193,label:'기준 조건',token:'81,335',ratio:'1.00',f:'0.800',color:'#75849B',dx:-122,dy:49,step:1},
 {x:981,y:74,label:'S1 후보 일괄 사용',token:'90,871',ratio:'1.12',f:'0.849',color:purple,dx:-220,dy:-24,step:2},
 {x:224,y:256,label:'선별 조건',token:'47,857',ratio:'0.59',f:'0.774',color:'#247466',dx:-87,dy:-28,step:3}];
 return svg(`<text x="4" y="28" class="small">경계 F1, ±5초</text><path d="M96 48V290H1095" fill="none" stroke="#AAB3C2" stroke-width="2"/>
 ${[.76,.80,.84].map(f=>{const y=290-(f-.76)/.10*242;return `<line x1="96" y1="${y}" x2="1095" y2="${y}" stroke="#E9ECF1"/><text x="0" y="${y+9}" class="small">${f.toFixed(2)}</text>`}).join('')}
 ${[.6,.8,1,1.2].map(v=>`<text x="${96+(v-.5)/.7*999-20}" y="328" class="small">${v.toFixed(1)}</text>`).join('')}
 <text x="788" y="-12" class="small">사용 토큰 비율</text>
 ${points.map(p=>`<g data-step="${p.step}" tabindex="0" class="point" aria-label="${p.label}, 토큰 ${p.token}, 비율 ${p.ratio}배, F1 ${p.f}"><title>${p.label}: ${p.token}토큰, 기준의 ${p.ratio}배, F1 ${p.f}</title><circle cx="${p.x}" cy="${p.y}" r="13" fill="${p.color}"/><text x="${p.x+p.dx}" y="${p.y+p.dy}" fill="${p.color}" font-weight="700">${p.label}</text><text x="${p.x+22}" y="${p.y+10}" class="small">${p.ratio}배</text></g>`).join('')}`,'S2 한 편 파일럿의 토큰 사용량과 경계 품질');
}
function failedEvent(){
 return svg(`<text x="0" y="55">원본에 남은 사건</text><text x="0" y="219">평활화 이후</text>
 <g data-step="1"><rect x="360" y="15" width="768" height="76" fill="#EDF0F4"/><rect x="635" y="15" width="156" height="76" fill="#EEE8FA"/><text x="650" y="64" fill="${purple}" font-weight="700">투입</text><text x="635" y="131" class="small">00:07~00:08</text></g>
 <g data-step="2"><rect x="360" y="179" width="768" height="76" fill="#EDF0F4"/><path d="M635 217H791" stroke="#B74752" stroke-width="5" stroke-dasharray="8 7"/><text x="635" y="301" class="small" fill="#B74752">짧은 사건까지 삭제</text></g>`,'불고기3의 짧은 투입을 삭제한 후처리 사례');
}
function focal(s,i){
 if(s.researchCase)return research.render(s.researchCase);
 if(s.s2Case)return s2.render(s.s2Case);
 if(s.planningCase)return planning.render(s.planningCase);
 if(s.benchmarkCase)return benchmark.render(s.benchmarkCase);
 i=s.legacyIndex??i;
 if(i===9)return resultChart();
 if(i===11)return s2Chart();
 if(i===6)return failedEvent();
 const objects=s.objects.filter(o=>!(o.kind==='text'&&(o.value===s.title||o.value===s.caption||/^\d\d$/.test(o.value))));
 let groups;
 if([1,2,4,8,10].includes(i)){
   const blocks=objects.filter(o=>o.kind==='rect');
   groups=blocks.map((b,k)=>`<div data-step="${k+1}" class="focus-group">${objects.filter(o=>(o.x>=b.x&&o.x<b.x+b.w)||(o.kind==='arrow'&&o.x>=b.x+b.w&&o.x<(blocks[k+1]?.x||1280))).map(object).join('')}</div>`);
 }else if(i===5){
   const event=objects.filter(o=>o.kind==='rect')[1];
   groups=[`<div data-step="1">${objects.filter(o=>o.x<event.x||o.x>=event.x+event.w).map(object).join('')}</div>`,`<div data-step="2" class="event">${objects.filter(o=>o.x>=event.x&&o.x<event.x+event.w).map(object).join('')}</div>`];
 }else groups=[`<div data-step="1">${objects.map(object).join('')}</div>`];
 return groups.join('');
}
const html=`<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>로보터블 미팅 발표</title><style>
@font-face{font-family:Pretendard;src:url(data:font/woff2;base64,${font}) format('woff2');font-weight:100 900;font-display:block}*{box-sizing:border-box}body{margin:0;background:#152035;font-family:Pretendard,sans-serif;color:#fff;overflow:hidden}#stage{position:absolute;left:50%;top:50%;width:1280px;height:720px;transform:translate(-50%,-50%) scale(var(--scale,1));background:#fff;color:${ink}}.slide{position:absolute;inset:0;display:none}.slide.active{display:block;animation:enter .3s ease-out}.object{position:absolute;margin:0}.text{white-space:pre-wrap;line-height:1.22}.arrow{clip-path:polygon(0 35%,65% 35%,65% 0,100% 50%,65% 100%,65% 65%,0 65%)}table{border-collapse:collapse;table-layout:fixed;font-size:30px}th,td{text-align:left;vertical-align:middle;padding:14px 18px;border:2px solid #fff}th{background:#EEE8FA;font-size:28px}tr:nth-child(even){background:#EDF0F4}.visual{position:absolute;left:76px;top:215px;width:1128px;height:340px;overflow:visible;font-family:Pretendard,sans-serif;font-size:32px;fill:${ink}}.visual .small{font-size:24px;fill:${muted}}.visual .value{font-size:36px;font-weight:700}.visual .accent{fill:${purple}}[data-step]{opacity:.16;transition:opacity .35s ease,filter .35s ease}[data-step].shown{opacity:1}[data-step].current .arrow{animation:flow 1.4s ease-in-out infinite}[data-step].current.event .rect{outline:3px solid ${purple};outline-offset:5px}.point:focus circle,.point:hover circle{stroke:${ink};stroke-width:4}#controls{position:fixed;bottom:12px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:12px;background:#101827ef;padding:10px 18px;border-radius:6px;opacity:.12;transition:opacity .2s}#controls:hover,#controls:focus-within{opacity:1}button{font:inherit;color:#fff;background:transparent;border:1px solid #748096;padding:5px 12px;cursor:pointer}button:disabled{opacity:.3}#notes{display:none;position:fixed;right:24px;top:24px;width:min(540px,90vw);max-height:75vh;overflow:auto;padding:25px;background:#fff;color:${ink};font-size:19px;line-height:1.65;white-space:pre-wrap;border:1px solid #ddd}#notes.open{display:block}#progress{position:fixed;left:0;bottom:0;height:3px;background:#A78BFA;transition:width .3s}#step{min-width:80px;color:#C9B7F1;font-size:14px}@keyframes enter{from{opacity:.3;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}@keyframes flow{50%{opacity:.4;transform:translateX(5px)}}@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}@media print{body{background:#fff;overflow:visible}#stage{position:static;transform:none;width:1280px;height:auto}.slide{display:block;position:relative;width:1280px;height:720px;break-after:page}[data-step]{opacity:1!important}#controls,#notes,#progress{display:none!important}@page{size:1280px 720px;margin:0}}
</style><main id="stage" aria-label="기업 미팅 발표자료">${deck.slides.map((s,i)=>`<section class="slide${i===0?' active':''}" data-index="${i}" aria-label="${i+1}. ${esc(s.title)}">${s.objects.filter(o=>o.kind==='text'&&(o.value===s.title||o.value===s.caption||/^\d\d$/.test(o.value))).map(object).join('')}${focal(s,i)}</section>`).join('')}</main><nav id="controls" aria-label="발표 조작"><button id="prev" aria-label="이전 설명">이전</button><span id="count" aria-live="polite"></span><span id="step"></span><button id="next" aria-label="다음 설명">다음</button><button id="all">전체 보기</button><button id="full">전체 화면</button><button id="toggle">발표자 노트</button></nav><div id="progress"></div><aside id="notes" aria-label="발표자 노트"></aside><script>
const notes=${JSON.stringify(deck.slides.map(s=>s.note+'\n\n출처: '+s.source)).replace(/</g,'\\u003c')};
const pages=[...document.querySelectorAll('.slide')];let current=0,build=1;
const el=id=>document.getElementById(id);const maximum=()=>Math.max(1,...[...pages[current].querySelectorAll('[data-step]')].map(x=>Number(x.dataset.step)));
function update(){pages[current].querySelectorAll('[data-step]').forEach(x=>{const n=Number(x.dataset.step);x.classList.toggle('shown',n<=build);x.classList.toggle('current',n===build)});el('step').textContent=build+' / '+maximum()+' 단계';el('count').textContent=(current+1)+' / '+pages.length;el('prev').disabled=current===0&&build===1;el('next').disabled=current===pages.length-1&&build===maximum();el('progress').style.width=((current+build/maximum())/pages.length*100)+'%';}
function show(i,last=false){current=Math.max(0,Math.min(pages.length-1,i));pages.forEach((s,j)=>{s.classList.toggle('active',j===current);s.setAttribute('aria-hidden',String(j!==current))});build=last?maximum():1;el('notes').textContent=notes[current];history.replaceState(null,'','#'+(current+1));update();}
function forward(){if(build<maximum()){build++;update()}else show(current+1)}function backward(){if(build>1){build--;update()}else show(current-1,true)}
function resize(){document.documentElement.style.setProperty('--scale',Math.min(innerWidth/1280,innerHeight/720));}addEventListener('resize',resize);resize();
el('prev').onclick=backward;el('next').onclick=forward;el('all').onclick=()=>{build=maximum();update()};el('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();el('toggle').onclick=()=>el('notes').classList.toggle('open');
addEventListener('keydown',e=>{if(e.target.tagName==='BUTTON'&&e.key===' ')return;if(['ArrowRight',' '].includes(e.key)){e.preventDefault();forward()}if(e.key==='ArrowLeft'){e.preventDefault();backward()}if(e.key==='PageDown'){e.preventDefault();show(current+1)}if(e.key==='PageUp'){e.preventDefault();show(current-1)}if(e.key==='Home')show(0);if(e.key==='End')show(pages.length-1,true);if(e.key.toLowerCase()==='n')el('toggle').click();if(e.key.toLowerCase()==='f')el('full').click()});show(Number(location.hash.slice(1)||1)-1);
</script></html>`;
fs.writeFileSync(path.join(here,'output/meeting.html'),html);
console.log('Built HTML-only presentation: '+deck.slides.length+' slides');
