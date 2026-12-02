// Three actual pilot procedures, named consistently across method and result slides.
const fs=require('node:fs'),path=require('node:path');
const E=JSON.parse(fs.readFileSync(path.join(__dirname,'s2-evidence.json'),'utf8'));
const names=['30초씩 전체 판독','S1 구간별 전체 판독','S1 주변 선별 판독'];
const colors=['#75849B','#6D4CBB','#227B70'];
const text=(x,y,s,size=28,color='#18243A',extra='')=>`<text x="${x}" y="${y}" font-size="${size}" fill="${color}" ${extra}>${s}</text>`;
const svg=(body,title)=>`<svg class="visual s2" style="top:205px;height:350px" viewBox="0 0 1128 350" role="img" aria-label="${title}"><title>${title}</title>${body}</svg>`;
function methods(){
 const details=[['매초 1장씩 전체 영상','30초 단위 · 전후 2초 포함'],['매초 1장씩 전체 영상','S1이 찾은 경계로 묶음'],['S1 후보 전후 2초','추가로 8초마다 1장']];
 return svg(details.map((lines,i)=>{const x=i*384;return `<g data-step="${i+1}"><rect x="${x}" y="40" width="360" height="254" rx="4" fill="#F1F4F7"/>`+
  text(x+24,84,i===0?'기준 방식':i===1?'전체를 다르게 묶기':'읽을 장면 줄이기',23,colors[i])+
  text(x+24,144,names[i],29,'#18243A','font-weight="700"')+
  text(x+24,211,lines[0],25,'#596579')+text(x+24,251,lines[1],25,'#596579')+'</g>'}).join(''),
  '기준은1fps30초창과전후2초문맥. 전체묶음은1fps전체를S1구간별로판독. 선별은후보±2초와8초간격, 이분탐색없음.');
}
function results(){
 const headers=text(0,25,'107초 영상 1편',23,'#596579')+text(470,67,'보낸 이미지',24,'#596579','text-anchor="end"')+
 text(625,67,'호출',24,'#596579','text-anchor="end"')+text(885,67,'사용 토큰',24,'#596579','text-anchor="end"')+text(1128,67,'경계 F1 ±5초',24,'#596579','text-anchor="end"');
 return svg(headers+E.metrics.map((m,i)=>{const y=130+i*94;return `<g data-step="${i+1}">`+
 `<line x1="0" y1="${y+30}" x2="1128" y2="${y+30}" stroke="#E2E6ED"/>`+
 text(0,y,names[i],29,colors[i],'font-weight="700"')+text(470,y,m.frames+'장',32,'#18243A','text-anchor="end"')+
 text(625,y,m.calls+'회',32,'#18243A','text-anchor="end"')+text(885,y,m.tokens.toLocaleString('en-US'),34,colors[i],'text-anchor="end" font-weight="700"')+
 text(1128,y,(m.f1*100).toFixed(1)+'%',34,colors[i],'text-anchor="end" font-weight="700"')+'</g>'}).join(''),
 '같은107초영상의기존파일럿. 기준119장4회81335토큰F1 80.0%,전체묶음107장9회90871토큰F1 84.9%,선별42장8회47857토큰F1 77.4%. 이미지전송수는문맥중복포함.');
}
module.exports={render:kind=>({methods,results}[kind]?.()||'')};
