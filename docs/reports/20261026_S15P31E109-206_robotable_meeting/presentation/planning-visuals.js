// Meeting discussion visuals. Proposed information views, without operational data.
const C={ink:'#18243A',purple:'#6D4CBB',green:'#227B70',muted:'#596579'};
const text=(x,y,s,size=30,color=C.ink,extra='')=>`<text x="${x}" y="${y}" font-size="${size}" fill="${color}" ${extra}>${s}</text>`;
const box=(x,y,w,h,fill,extra='')=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="4" fill="${fill}" ${extra}/>`;
const svg=(body,label)=>`<svg class="visual planning" style="top:205px;height:350px" viewBox="0 0 1128 350" role="img" aria-label="${label}"><title>${label}</title>${body}</svg>`;
function strategy(){
 const nodes=[{x:0,title:'영상·라벨',detail:'원본·라벨 버전 보존'},
  {x:409,title:'DB 분석 이력',detail:'입력·실행·결과 연결'},
  {x:818,title:'사용자 화면',detail:'제품 형태 협의'}];
 return svg(text(0,24,'설계·계약 준비 단계',24,C.muted)+nodes.map((n,i)=>`<g data-step="${i+1}">`+
  box(n.x,91,310,174,i===1?'#EEE8FA':'#F1F4F7')+
  text(n.x+28,158,n.title,36,C.ink,'font-weight="700"')+
  text(n.x+28,214,n.detail,26,C.muted)+
  (i<2?`<path d="M${n.x+328} 177h60m-12-9 12 9-12 9" fill="none" stroke="${C.purple}" stroke-width="3"/>`:'')+'</g>').join(''),
  '설계 제안: 영상과 라벨의 버전을 보존하고 DB에서 입력·실행·결과를 연결한다. 대시보드와 소비자앱 중 필요한 제품 형태는 회사와 협의할 사항. 구현·배포 완료 아님.');
}
function product(){
 const cards=[['기업용 대시보드','기업 담당자의 조회·관리'],['일반 소비자용 앱','소비자의 조리 이용']];
 return svg(`<g data-step="1">${cards.map(([title,detail],i)=>{
  const x=i*584;
  return box(x,58,544,226,'#F1F4F7')+box(x,58,6,226,i?C.purple:C.green)+
   text(x+36,152,title,39,C.ink,'font-weight="700"')+text(x+36,220,detail,28,C.muted);
 }).join('')}</g>`,'첫 질문: 기업용 대시보드와 일반 소비자용 앱 중 우선 필요한 제품 형태를 확인한다. 둘 다 필요하면 우선순위를 논의한다.');
}
function requirements(){
 const cards=[['조리 결과','단계·재료 투입 시점'],['검출 검토','누락·오검출과 원본 비교'],['처리 현황','대기·진행·완료·실패'],['처리 효율','처리 시간·판독 비용']];
 return svg(`<g data-step="1">${cards.map(([title,detail],i)=>{
  const x=i%2*584,y=Math.floor(i/2)*180;
  return box(x,y,544,152,'#F1F4F7')+box(x,y,6,152,i%2?C.purple:C.green)+
   text(x+32,y+59,title,36,C.ink,'font-weight="700"')+text(x+32,y+110,detail,27,C.muted);
 }).join('')}</g>`,'대시보드가 필요하다는 답변 이후의 후속 질문: 조리 결과, 검출 검토, 처리 현황, 처리 효율 중 우선 필요한 정보를 논의한다. 확정 요구사항 아님.');
}
module.exports={render:kind=>({strategy,product,requirements}[kind]?.()||'')};
