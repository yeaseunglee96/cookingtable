// Jira200: actual candidate addition, a fixed-model diagnostic, and readiness milestones.
const fs=require('node:fs'),path=require('node:path');
const E=JSON.parse(fs.readFileSync(path.join(__dirname,'research-evidence.json'),'utf8'));
const C={ink:'#18243A',purple:'#6D4CBB',green:'#227B70',muted:'#596579'};
const text=(x,y,s,size=28,color=C.ink,extra='')=>`<text x="${x}" y="${y}" font-size="${size}" fill="${color}" ${extra}>${s}</text>`;
const svg=(body,title)=>`<svg class="visual research" style="top:205px;height:350px" viewBox="0 0 1128 350" role="img" aria-label="${title}"><title>${title}</title>${body}</svg>`;
function additions(){
 const e=E.candidate_example,x=t=>250+t/26*855;
 const ticks=(ts,y,color)=>ts.map(t=>`<line x1="${x(t)}" y1="${y}" x2="${x(t)}" y2="${y+33}" stroke="${color}" stroke-width="5"/>`+text(x(t),y+62,t+'초',24,color,'text-anchor="middle"')).join('');
 return svg(text(0,22,'AI100 학습 클립 실제 예 · AI 참조 기준',23,C.muted)+
 `<g data-step="1">${text(0,100,'AI 참조')}${ticks(e.references,72,C.green)}${text(0,199,'기존 예측')}${ticks(e.parent_common_predictions,171,C.purple)}</g>`+
 `<g data-step="2">${text(0,298,'후보 추가 후')}${ticks(e.parent_common_predictions,270,C.purple)}${ticks(e.added_extension_predictions,270,C.green)}${text(x(7.5),251,'새로 추가',24,C.green,'text-anchor="middle"')}${e.parent_common_predictions.map(t=>`<line x1="${x(t)}" y1="240" x2="${x(t)}" y2="262" stroke="#C5CADA" stroke-dasharray="4 5"/>`).join('')}</g>`,
  '실제 클립 시각: AI참조7/9/16/22초, 기존부모예측15/20초는유지하고6/9초후보추가. 학습사례이며새사람검수아님.');
}
function diagnosis(){
 const rows=[['주변 라벨까지 있어야 예측',E.diagnosis.full_annotation_context.all_development.metric3,C.muted],
  ['주변 영상정보가 있으면 예측',E.diagnosis.known_label_raw_context.all_development.metric3,C.purple]];
 return svg(text(0,22,'같은 모델 · 같은 참조 5,008개 · 허용 오차 ±3초',23,C.muted)+
 text(660,83,'경계 F1',25,C.muted,'text-anchor="end"')+text(895,83,'정밀도',25,C.muted,'text-anchor="end"')+text(1128,83,'재현율',25,C.muted,'text-anchor="end"')+
 rows.map(([name,m,color],i)=>{const y=151+i*145;return `<g data-step="${i+1}">${text(0,y,name,29,color,'font-weight="700"')}`+
 text(660,y,(m.f1*100).toFixed(2)+'%',45,color,'text-anchor="end" font-weight="700"')+
 text(895,y,(m.precision*100).toFixed(2)+'%',32,color,'text-anchor="end"')+
 text(1128,y,(m.recall*100).toFixed(2)+'%',32,color,'text-anchor="end"')+
 `<line x1="0" y1="${y+30}" x2="1128" y2="${y+30}" stroke="#E2E6ED"/></g>`}).join(''),
 '고정모델 진단: 기존엄격조건 F134.72/P63.58/R23.88%, 라벨중심과실제주변영상입력을분리한조건 F164.10/P59.07/R70.07%. 재학습성과아님.');
}
function readiness(){
 const cards=[['기반 확보','100원본 · 129클립','특징을 저장해 재사용'],['개선 경로 확인','후보 비교 · 실패 분석','놓치는 원인과 보완 확인'],['다음 검증','새 영상 · 오류 감소','S2 연결과 실제 사용 확인']];
 return svg(cards.map(([title,a,b],i)=>{const x=i*384;return `<g data-step="${i+1}"><rect x="${x}" y="45" width="360" height="255" rx="4" fill="${i<2?'#F1F4F7':'#fff'}" stroke="${i<2?'none':'#6D4CBB'}" stroke-width="2" ${i===2?'stroke-dasharray="8 6"':''}/>`+
 text(x+24,96,i<2?'확보한 진척':'다음 단계',23,i<2?C.green:C.purple)+text(x+24,155,title,35,C.ink,'font-weight="700"')+text(x+24,220,a,26,C.muted)+text(x+24,262,b,25,C.muted)+'</g>'}).join(''),
 '실사용 준비 진척: 특징재사용과후보비교/실패원인진단을확보. 새영상오류감소와S2연결검증은다음단계. 시점이나운영성능보장아님.');
}
module.exports={render:kind=>({additions,diagnosis,readiness}[kind]?.()||'')};
