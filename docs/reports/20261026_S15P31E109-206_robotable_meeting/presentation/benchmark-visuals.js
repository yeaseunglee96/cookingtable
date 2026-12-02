// Actual benchmark coordinates, rendered for a single-message presentation.
const fs=require('node:fs');
const path=require('node:path');
const E=JSON.parse(fs.readFileSync(path.join(__dirname,'../label_benchmark_evidence.json'),'utf8'));
const C={ink:'#18243A',purple:'#6D4CBB',green:'#227B70',orange:'#BA6223',red:'#B74752',muted:'#596579',pale:'#EDF0F4'};
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const time=t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${String(Math.floor(t%60)).padStart(2,'0')}`;
function text(x,y,s,size=24,color=C.ink,extra=''){return `<text x="${x}" y="${y}" font-size="${size}" fill="${color}" ${extra}>${esc(s)}</text>`;}
function rect(x,y,w,h,fill,extra=''){return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="2" fill="${fill}" ${extra}/>`;}
function wrap(body,label){return `<svg class="visual benchmark" style="top:170px;height:420px" viewBox="0 0 1128 420" role="img" aria-label="${esc(label)}"><title>${esc(label)}</title>${body}</svg>`;}
function strip(frames){return `<g data-step="1">${frames.map((f,i)=>{
 const x=210+i*310;const b64=fs.readFileSync(path.join(__dirname,f.asset)).toString('base64');
 return rect(x,0,288,162,C.pale)+`<image href="data:image/jpeg;base64,${b64}" x="${x}" y="0" width="288" height="162" preserveAspectRatio="xMidYMid meet"><title>원본 ${time(f.actual_s)}, 실제 PTS ${f.actual_s}초</title></image>`+text(x,191,time(f.requested_s),25,C.muted);
 }).join('')}</g>`;}
function axis(x,vals,y){return vals.map(t=>`<line x1="${x(t)}" y1="${y-8}" x2="${x(t)}" y2="${y-3}" stroke="#AAB3C2"/>`+text(x(t),y+20,time(t),20,C.muted,'text-anchor="middle"')).join('');}
function lane(labels,x,a,b,y,color,abbreviate=true){return labels.filter(r=>r.end_s>a&&r.start_s<b).map(r=>{
 const l=x(Math.max(a,r.start_s)),w=x(Math.min(b,r.end_s))-l;
 let name=r.label;
 if(name==='Cooking bacon and vegetables')name='베이컨·채소 익히기';
 if(abbreviate){if(name.includes('저어서'))name='젓기';else if(name.startsWith('볶기'))name='볶기';else if(name.startsWith('투입'))name='투입';else if(name.includes('끓이기'))name='끓이기';}
 return `<g><title>${esc(r.label)} [${r.start_s}, ${r.end_s})초</title>`+rect(l,y,Math.max(w,1),42,color)+
 (w>75?text(l+w/2,y+28,name,23,'#fff','text-anchor="middle"'):'')+'</g>';
 }).join('');}
function repeat(){
 const x=t=>210+(t-80)/51*918;
 const pred=E.pasta.predictions.fuse_ivn.filter(t=>t>=80&&t<131);
 return wrap(strip(E.pasta.frames_repeat)+
 `<g data-step="2">${text(0,245,'회사 참조')}${lane(E.pasta.company,x,80,131,217,C.green)}${text(0,310,'Dataset 참조')}${lane(E.pasta.personal,x,80,131,282,C.purple,false)}</g>`+
 `<g data-step="3">${rect(x(111),210,x(117)-x(111),165,'#D9C8FF','opacity=".2"')}${text(0,378,'기존 모델 예측')}${pred.map(t=>`<line x1="${x(t)}" x2="${x(t)}" y1="350" y2="380" stroke="${C.orange}" stroke-width="4"/><title>IVN 분당4후보 ${t}초</title>`).join('')}${text(x(114),348,'01:54',23,C.orange,'text-anchor="middle"')}${axis(x,[80,99,114,131],395)}</g>`,
 '토마토 파스타2 80~131초, 회사와 개인 Dataset의 실제 구간 및 같은 모델 예측. 회사114초 경계와 개인131초 경계는 다르다.');
}
function short(){
 const x=t=>210+(t-145)/35*918;
 const curve=E.pasta.curve;
 const points=curve.times_s.map((t,i)=>({t,v:curve.values[i]})).filter(p=>p.t>=145&&p.t<=180);
 const d=points.map((p,i)=>`${i?'L':'M'}${x(p.t).toFixed(2)} ${(292-(p.v+3)/13*76).toFixed(2)}`).join(' ');
 const events=E.pasta.company.filter(r=>[154,159,169].includes(r.start_s));
 return wrap(strip(E.pasta.frames_short)+
 `<g data-step="2">${text(0,258,'영상 변화 점수',23)}<path d="${d}" stroke="${C.purple}" stroke-width="3" fill="none"/><line x1="210" y1="295" x2="1128" y2="295" stroke="#D7DCE5"/></g>`+
 `<g data-step="3">${text(0,344,'회사 투입 라벨')}${events.map((r,i)=>rect(x(r.start_s),320,x(r.end_s)-x(r.start_s),34,C.green)+text(x(r.start_s),315,['분말 1초','후추 2초','고추 3초'][i],23,C.green)+`<title>${esc(r.label)} ${r.start_s}~${r.end_s}초</title>`).join('')}${text(0,388,'선택된 경계')}${E.pasta.predictions.fuse_ivn.filter(t=>t>=145&&t<=180).map(t=>`<line x1="${x(t)}" x2="${x(t)}" y1="365" y2="390" stroke="${C.orange}" stroke-width="4"/>`+text(x(t)+8,385,time(t),23,C.orange)).join('')}${axis(x,[145,154,159,169,180],396)}</g>`,
 '토마토 파스타2 실제 변화 곡선과 회사 참조의 분말154~155초, 후추159~161초, 고추169~172초. 해당 창의 IVN 선택 경계는173초.');
}
function erased(){
 const x=t=>210+t/12*918;
 const r=E.bulgogi;
 const scoreA=r.result.A.scores.find(s=>s.tol===5),scoreB=r.result.B.scores.find(s=>s.tol===5);
 return wrap(strip(r.frames)+
 `<g data-step="2">${text(0,244,'회사 참조')}${lane(r.labels,x,0,12,216,C.green)}${text(0,307,'기존 경계')}${r.result.A.boundaries.filter(p=>p.t<=12).map(p=>`<line x1="${x(p.t)}" x2="${x(p.t)}" y1="276" y2="310" stroke="${C.purple}" stroke-width="4"/>`+text(x(p.t),339,p.t+'초',23,C.purple,'text-anchor="middle"')).join('')}</g>`+
 `<g data-step="3">${text(0,380,'확인 처리 후')}${rect(210,354,918,42,C.pale)}${text(665,382,'08초 투입 판독을 예열로 교체',25,C.red,'text-anchor="middle"')}${axis(x,[0,6,8,12],397)}</g>`,
 `불고기3 실제 회사 참조6~8초 식용유 투입. 기존 예측6.5/8.5초가 확인 처리 뒤 사라짐. 전체 영상 재현율 ±5초 ${(scoreA.recall*100).toFixed(1)}%에서 ${(scoreB.recall*100).toFixed(1)}%.`);
}
module.exports={render:kind=>({repeat,short,erased}[kind]?.()||'')};
