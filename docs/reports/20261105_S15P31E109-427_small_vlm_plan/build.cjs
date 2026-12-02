// 사용자 지정 편집형 지면. 공용 Pretendard와 SVG 움직임 런타임을 재사용한다.
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const here=__dirname;
const root=path.resolve(here,'../../..');
const assets=path.join(here,'assets');
fs.mkdirSync(assets,{recursive:true});
const motion=require(path.join(root,'tools/reports/md_report/motion.js'));
const font=fs.readFileSync(path.join(root,'tools/reports/md_report/fonts/PretendardVariable.woff2'));
const license=fs.readFileSync(path.join(root,'tools/reports/md_report/fonts/OFL.txt'),'utf8');
const basis=JSON.parse(fs.readFileSync(path.join(here,'evidence.json'),'utf8'));
const fontCss=`@font-face{font-family:Pretendard;font-style:normal;font-weight:100 900;font-display:swap;src:url(data:font/woff2;base64,${font.toString('base64')}) format('woff2')}`;
const C={ink:'#242420',muted:'#72716a',line:'#d3d0c7',accent:'#b65d3d',soft:'#f1e4dc',paper:'#faf9f6',green:'#536d59'};
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
function text(x,y,s,size=15,fill=C.ink,extra=''){return `<text x="${x}" y="${y}" font-size="${size}" fill="${fill}" ${extra}>${esc(s)}</text>`;}
function rect(x,y,w,h,fill=C.paper,stroke=C.line,extra=''){return `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" ${extra}/>`;}
function line(d,id,color=C.muted,dashed=false){return `<path d="${d}" fill="none" stroke="${color}" stroke-width="1.2" ${dashed?'stroke-dasharray="4 5"':''} marker-end="url(#${id}-arrow)" class="${dashed?'flow-line':''}"/>`;}
function group(n,label,content){return `<g data-step="${n}" data-label="${esc(label)}">${content}</g>`;}
function svg(id,w,h,title,desc,body){return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" role="img" aria-labelledby="${id}-title ${id}-desc" font-family="Pretendard,sans-serif"><title id="${id}-title">${esc(title)}</title><desc id="${id}-desc">${esc(desc)}</desc><defs><marker id="${id}-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="context-stroke" stroke-width="1.4"/></marker><pattern id="${id}-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="#d4d0c6" stroke-width="1"/></pattern></defs>${body}</svg>`;}
function pan(cx,cy,scale=1,onion=true){return `<g transform="translate(${cx} ${cy}) scale(${scale})" fill="none" stroke="${C.ink}" stroke-width="1.5" stroke-linecap="round"><ellipse cx="0" cy="0" rx="26" ry="9"/><path d="M-26 0Q-24 19 0 20Q24 19 26 0M26 0L48-9M27 4L50-5"/>${onion?'<path d="M-16-1l8-3m3 6l7-5m5 5l8-2m-25 2l5 3m6-2l6 2"/>':''}<path d="M-12 28l4-4m8 4l4-4m8 4l4-4" stroke="${C.accent}"/></g>`;}
const mark=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" aria-hidden="true"><path fill="${C.accent}" d="M5 17h24v5h7v4h-8v8H9v-4H5zM12 4h4v7h-4zM22 7h4v7h-4z"/><path fill="${C.paper}" d="M9 20h16v3H9zM11 27h3v3h-3zM20 27h3v3h-3z"/></svg>`;
const panTile=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 70 70" aria-hidden="true"><rect width="70" height="70" fill="${C.accent}"/><g stroke="${C.paper}" fill="none" stroke-width="2" stroke-linecap="square"><path d="M15 31h32v12H19l-4-12zm32 2h12M23 20v5m11-10v10m9-5v5M22 49h24"/><path d="M24 36h4m7 0h4"/></g></svg>`;
let gates='';
const gateBoxes=[{x:28,n:1,title:'추가학습 전',sub:'지금 모델로 충분한가?'},{x:279,n:2,title:'추가 관측',sub:'새 프레임이 도움이 되나?'},{x:530,n:3,title:'출력 증류',sub:'필요하면 2B LoRA로 학습'}];
for(const b of gateBoxes){gates+=group(b.n,b.title,rect(b.x,47,202,91)+text(b.x+16,72,String(b.n).padStart(2,'0'),11,C.accent)+text(b.x+16,99,b.title,19)+text(b.x+16,121,b.sub,12,C.muted));}
gates+=line('M230 92H275','gates')+text(248,74,'확인',10,C.muted,'text-anchor="middle"');
gates+=line('M481 92H526','gates',C.accent,true)+text(506,74,'필요할 때',10,C.accent,'text-anchor="middle"');
gates+=`<path d="M28 153v10h453v-10" fill="none" stroke="${C.line}"/>`+text(254,187,'첫 1~2일 · 준비·저장 포함 $30 이내',14,C.accent,'text-anchor="middle"');
gates+=text(631,174,'전체 $300 안에서',12,C.muted,'text-anchor="middle"')+text(631,193,'확인 후 확대',14,C.ink,'text-anchor="middle"');
gates+=group(4,'범위를 줄이거나 종료',rect(28,227,704,69,C.paper,C.line)+text(49,255,'어떤 단계에서든 범위를 줄이거나 종료할 수 있습니다.',16)+text(49,279,'학습 없이 사용 · 균등 관측 유지 · 근거 부족으로 판단 유보',13,C.muted));
const gatesSvg=svg('gates',760,324,'투자를 단계적으로 결정하는 실험 관문','추가학습 전 모델과 추가 관측의 가치를 첫 이틀 30달러 이내에서 확인하고, 필요한 경우에만 학습으로 확대한다. 전체 예산 상한은 300달러이다.',gates);
let flow=text(28,25,'기본 관측 · 3초 균등 / 아래 그림은 실제 영상이 아닌 설명용 벡터',12,C.muted);
for(let i=0;i<4;i++){
 const x=28+i*182;
 flow+=rect(x,44,158,103,C.paper,C.line)+`<path d="M${x} 58h158M${x} 133h158" stroke="${C.line}" fill="none"/>`;
 for(let j=0;j<8;j++)flow+=rect(x+6+j*19,48,6,4,C.line,'none');
 if(i===0)flow+=`<g transform="translate(${x+78} 92)" fill="none" stroke="${C.ink}" stroke-width="1.5"><path d="M-37 21h74M-23 11l9-23 24 15M-2-4l23 9M-12 10l16 5M8 17l16-1"/><path d="M-25 16l8-2m23-2l8 1m8 6l7-1" stroke="${C.accent}"/></g>`;
 else flow+=pan(x+74,91,0.83,i>1);
 flow+=text(x+79,167,['00:03','00:06','00:09','00:12'][i],11,C.muted,'text-anchor="middle"');
}
flow+=line('M107 180V210','flow');
flow+=group(1,'기존 특징과 후보',rect(28,215,202,80)+text(44,242,'01',11,C.accent)+text(44,266,'EG2 + KTS',18)+text(44,285,'변화 후보와 관측 안전망',12,C.muted));
flow+=group(2,'소형 모델 판독',rect(279,215,202,80)+text(295,242,'02',11,C.accent)+text(295,266,'소형 VLM 판독',18)+text(295,285,'동작 · 대상 · 상태',12,C.muted));
flow+=group(3,'관측 근거 확인',rect(530,215,202,80)+text(546,242,'03',11,C.accent)+text(546,266,'관측 근거 확인',18)+text(546,285,'충분한가, 창 밖인가?',12,C.muted));
flow+=line('M230 255H275','flow')+line('M481 255H526','flow');
flow+=line('M583 295V327H380V362','flow',C.accent,true)+text(453,319,'근거 부족',11,C.accent);
flow+=line('M680 295V362','flow')+text(691,335,'충분',11,C.muted);
flow+=group(4,'새 프레임으로 재관측',rect(279,368,202,79,C.soft,'#d3b6a5')+text(295,395,'04',11,C.accent)+text(295,419,'새 프레임 추가',18)+text(295,438,'범위 확장 · 간격 축소',12,C.muted));
flow+=line('M279 407H254V255H275','flow',C.accent,true);
flow+=group(5,'결과 또는 불확실성 보존',rect(530,368,202,79)+text(546,395,'05',11,C.accent)+text(546,419,'결과와 근거 기록',18)+text(546,438,'불확실성 유지 · 후속 교사 전환',12,C.muted));
flow+=line('M481 407H526','flow',C.accent,true)+text(506,389,'상한 도달',10,C.muted,'text-anchor="middle"');
flow+=`<path d="M28 481H732" stroke="${C.line}"/>`+text(28,508,'반복 상한',11,C.accent)+text(124,508,'구간당 최대 두 번. 같은 사진에 같은 질문만 반복하지 않습니다.',13,C.muted);
flow+=text(28,537,'선택적 관측은 같은 추가 장수의 균등 관측과 비교합니다.',13,C.ink);
const flowSvg=svg('flow',760,559,'소형 VLM의 선택적 재관측 흐름','EG2와 KTS가 후보를 만들고 소형 VLM이 조리 장면을 판독한다. 관측 근거가 부족하면 새 프레임을 추가하며 구간당 최대 두 번 반복한다. 충분한 근거가 없으면 불확실 상태를 남긴다. 대형 교사 전환은 후속 경로이고 첫 시범은 오프라인 교사 비교만 한다.',flow);
let overlap=text(28,36,'402 · 보류한 시험 목록',17)+text(420,36,'408 · 이미 사용한 시험 목록',17);
const tile=24,gap=8;
for(let i=0;i<20;i++){const x=28+(i%10)*(tile+gap),y=65+Math.floor(i/10)*(tile+gap);overlap+=rect(x,y,tile,tile,i<10?C.accent:'none',i<10?C.accent:C.line);}
for(let i=0;i<37;i++){const x=420+(i%10)*(tile+gap),y=65+Math.floor(i/10)*(tile+gap);overlap+=rect(x,y,tile,tile,i<10?C.accent:'none',i<10?C.accent:C.line);}
overlap+=text(28,169,'20개',36)+text(116,166,'중 10개 중복',14,C.accent);
overlap+=text(420,237,'37개',36)+text(507,235,'중 같은 10개',14,C.accent);
overlap+=`<path d="M28 260H732" fill="none" stroke="${C.line}"/>`+text(28,289,'절반이 이미 다른 평가에 사용됐습니다.',18,C.accent)+text(28,314,'남은 10개의 노출 이력도 확인한 뒤, 출처가 분리된 최종 평가를 다시 고정합니다.',13,C.muted);
const overlapSvg=svg('overlap',760,338,'두 평가 목록의 클립 중복','402 시험20클립 중 10개가 408 시험37클립과 겹친다. 주황색은 교집합10개이고, 빈 사각형은 각 목록의 나머지 클립이다. 사각형 하나가 클립 하나이다.',overlap);
const parts=[{label:'A100',value:57.28,color:C.accent},{label:'L40S',value:95.92,color:'#cbc6ba'},{label:'저장·준비',value:20,color:'#e3dfd5'},{label:'예비비',value:126.8,color:'url(#budget-hatch)'}];
let budget=text(28,44,'$300',44)+text(171,42,'전체 상한 제안 · 첫 $30도 포함',15,C.muted),bx=28;
for(const p of parts){const w=704*p.value/300;budget+=rect(bx,75,w,38,p.color,C.line);bx+=w;}
parts.forEach((p,i)=>{const x=28+(i%2)*366,y=153+Math.floor(i/2)*56;budget+=rect(x,y-10,10,10,p.color,C.line)+text(x+20,y,p.label,14,C.muted)+text(x+313,y,'$'+p.value.toFixed(2),18,C.ink,'text-anchor="end"');});
budget+=text(28,271,'예비비 제외 배정 $173.20 · 실제 지출 아님',13,C.muted);
const budgetSvg=svg('budget',760,294,'300달러 예산 배정안','A10057.28달러, L40S95.92달러, 저장과준비20달러, 예비비126.80달러로 합계300달러이다. 첫 검증 단계30달러는 별도 추가 금액이 아니라 전체 상한에 포함된다.',budget);
let transfer=group(1,'교사의 관측 기록',rect(28,44,202,88)+text(44,69,'01 · 같은 입력',11,C.accent)+text(44,96,'공개 교사 27B',18)+text(44,117,'화면에서 확인한 근거',12,C.muted));
transfer+=group(2,'학습 신호를 검토',rect(279,44,202,88)+text(295,69,'02 · 가르칠 자료',11,C.accent)+text(295,96,'짧은 관측 JSON',18)+text(295,117,'자유 동작 · 프레임 ID · 모름',11,C.muted));
transfer+=group(3,'학생 쪽에서 학습',rect(530,44,202,88,C.soft,'#d3b6a5')+text(546,69,'03 · 학습할 가중치',11,C.accent)+text(546,96,'2B + LoRA',18)+text(546,117,'교사 출력으로 증류',12,C.muted));
transfer+=line('M230 88H275','transfer',C.accent)+line('M481 88H526','transfer',C.accent);
transfer+=rect(28,161,704,63)+text(48,188,'본 비교: 같은 2B의 추가학습 전 ↔ 출력 증류 후',16)+text(48,210,'EG2 · 관측 · 출력 형식을 고정하고, 학습이 더한 효과를 봅니다.',12,C.muted);
transfer+=group(4,'직접 이식은 별도 구조 감사',rect(28,255,330,87)+text(44,280,'단순 가중치 복사',16)+text(44,305,'27B와 2B의 폭·층·비전이 다름',12,C.muted)+text(44,325,'LoRA 파일도 그대로 재사용하지 않음',12,C.muted)+rect(402,255,330,87)+text(418,280,'정렬 후 가중치 수송',16)+text(418,305,'연구상 가능성과 구현 호환성은 별개',12,C.muted)+text(418,325,'지원 확인 뒤 후속 실험으로 분리',12,C.accent));
transfer+=text(28,378,'출력 증류는 학습 신호, LoRA는 가중치를 학습하는 방식입니다.',13,C.ink);
const transferSvg=svg('transfer',760,401,'교사 출력 증류와 직접 가중치 이식의 구분','교사27B가 같은 입력에서 만든 관측 JSON을 검토해 학생2B의 LoRA를 학습한다. 추가학습 전후의 같은2B를 비교한다. 단순 가중치 복사는 구조가 맞지 않고, 정렬 후 수송은 구현 호환성을 확인할 후속 실험이다.',transfer);
const all={gates:gatesSvg,flow:flowSvg,overlap:overlapSvg,budget:budgetSvg,transfer:transferSvg};
for(const [name,value] of Object.entries(all)){
 const standalone=value.replace('</defs>','</defs><style>@font-face{font-family:Pretendard;src:url(PretendardVariable.woff2) format("woff2");font-weight:100 900}</style>');
 fs.writeFileSync(path.join(assets,name+'.svg'),standalone+'\n');
}
fs.writeFileSync(path.join(assets,'mark.svg'),mark+'\n');
fs.copyFileSync(path.join(root,'tools/reports/md_report/fonts/PretendardVariable.woff2'),path.join(assets,'PretendardVariable.woff2'));
fs.writeFileSync(path.join(assets,'OFL.txt'),license);
let html=fs.readFileSync(path.join(here,'index.template.html'),'utf8');
const replacements={FONT:fontCss,MOTION_CSS:motion.css,CSS:fs.readFileSync(path.join(here,'style.css'),'utf8'),APP:fs.readFileSync(path.join(here,'app.js'),'utf8'),MOTION_SCRIPT:motion.script,MARK:mark,PAN:panTile,GATES:gatesSvg,FLOW:flowSvg,OVERLAP:overlapSvg,BUDGET:budgetSvg,TRANSFER:transferSvg,BASIS_HEAD:basis.git_head};
for(const [key,value] of Object.entries(replacements))html=html.replaceAll('@@'+key+'@@',()=>value);
if(/@@[A-Z_]+@@/.test(html))throw new Error('치환하지 않은 자리표시자가 있습니다.');
html=html.replace('</body>',`<!-- Pretendard: SIL Open Font License 1.1\n${license.replaceAll('--','—')}\n-->\n</body>`);
fs.writeFileSync(path.join(here,'index.html'),html);
fs.writeFileSync(path.join(here,'index-static.html'),html.replace(/<script>[\s\S]*?<\/script>/g,''));
const manifest={created_for:'S15P31E109-427',format:'사용자 지정 편집형 HTML',self_contained:true,font:'Pretendard Variable v1.3.9',motion_source:'tools/reports/md_report/motion.js',motion_sha256:crypto.createHash('sha256').update(fs.readFileSync(path.join(root,'tools/reports/md_report/motion.js'))).digest('hex'),assets:Object.keys(all).map(n=>'assets/'+n+'.svg'),html_sha256:crypto.createHash('sha256').update(html).digest('hex')};
fs.writeFileSync(path.join(here,'build-manifest.json'),JSON.stringify(manifest,null,2)+'\n');
console.log('생성 완료: HTML 2종, SVG 도식 5개, 글꼴·라이선스, build-manifest.json');
