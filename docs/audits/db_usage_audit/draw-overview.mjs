import recordedPaths from '../../../tools/dataset/path_support.cjs';
const {rebase} = recordedPaths;
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
const dir=path.dirname(fileURLToPath(import.meta.url));
const root=path.resolve(dir, '../../..');
const audit=rebase(JSON.parse(await fs.readFile(path.join(dir,'result.json'),'utf8')));
const counts=audit.experiments[1].counts;
const font=await fs.readFile(path.join(root,'presentations/robotable_direction/assets/PretendardVariable.woff2'));
const W=2800,H=2300;
const p={ink:'#172A42',muted:'#53677F',blue:'#2563A6',blueLight:'#EDF5FF',teal:'#167B76',tealLight:'#E8F7F4',gray:'#8391A2',grayLight:'#F3F5F8',line:'#DAE2EC',orange:'#AE6C20'};
const out=[];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const text=(x,y,s,size=28,color=p.ink,weight=450,anchor='start',mono=false)=>out.push(`<text x="${x}" y="${y}" font-size="${size}" fill="${color}" font-weight="${weight}" text-anchor="${anchor}"${mono?' font-family="Consolas,monospace"':''}>${esc(s)}</text>`);
const rect=(x,y,w,h,fill,stroke='none',r=18)=>out.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="2"/>`);
const line=(d,color=p.blue,dashed=false,width=4,arrow=true)=>out.push(`<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" ${dashed?'stroke-dasharray="12 9"':''} ${arrow?`marker-end="url(#${color===p.gray?'gray':color===p.teal?'teal':color===p.orange?'orange':'blue'})"`:''}/>`);
const pill=(x,y,w,s,fill=p.blueLight,color=p.blue)=>{rect(x,y,w,44,fill,'none',22);text(x+w/2,y+30,s,24,color,650,'middle');};
function panel(x,y,w,h,title,subtitle,rows,notes=[],mode='active'){
 rect(x,y,w,h,'#FFFFFF',p.line,22);
 rect(x,y,w,10,mode==='future'?p.gray:p.blue,'none',0);
 text(x+26,y+56,title,32,p.ink,700);
 text(x+26,y+94,subtitle,23,p.muted);
 let yy=y+142;
 for(const [name,desc] of rows){
  const used=counts[name]>0;
  rect(x+22,yy-28,w-44,71,used?p.blueLight:p.grayLight,'none',9);
  text(x+36,yy,name,24,used?p.blue:p.muted,600,'start',true);
  text(x+w-35,yy,String(counts[name]),23,used?p.blue:p.muted,650,'end');
  text(x+36,yy+30,desc,23,p.muted);
  yy+=86;
 }
 for(const note of notes){text(x+27,yy+7,note,23,p.muted);yy+=35;}
}
out.push(`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="title desc"><title id="title">로보터블 DB 관계와 동작 흐름</title><desc id="desc">동일 스키마를 쓰는 실험 DB 두 개와 29개 테이블의 기능별 관계, 실제 사용 중인 17개 테이블과 미사용 12개 테이블, 라벨 근거 추적과 이후 검수·레시피 비교·학습 흐름.</desc><defs><style>@font-face{font-family:Pretendard;src:url(data:font/woff2;base64,${font.toString('base64')})}text{font-family:Pretendard,Arial,sans-serif}</style>`);
for(const [id,color] of [['blue',p.blue],['gray',p.gray],['teal',p.teal],['orange',p.orange]])out.push(`<marker id="${id}" markerWidth="12" markerHeight="12" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse"><path d="M 0 0 L 10 5 L 0 10 z" fill="${color}"/></marker>`);
out.push('</defs>');
rect(0,0,W,H,'#F8FAFD','none',0);
text(70,93,'로보터블 DB 관계와 동작 흐름',58,p.ink,750);
text(73,143,'영상에서 근거를 모으고, 라벨을 만든 뒤, 검수·비교·학습으로 연결하는 구조',31,p.muted);
pill(2050,57,205,'29개 테이블');pill(2270,57,190,'17개 사용');pill(2475,57,245,'12개 미사용',p.grayLight,p.muted);

rect(70,182,2660,169,'#FFFFFF',p.line,20);
text(98,231,'동일한 recipe_pilot 스키마 · 별도의 PGlite 실험 DB 2개',29,p.ink,700);
text(98,271,'FC06 초기 DB',28,p.muted,650);
text(98,313,'프레임 선택까지 저장 · 모델 처리 미완료',26,p.muted);
line('M 910 253 L 910 324',p.gray,false,2,false);
text(955,271,'FC06 완료 DB',28,p.blue,700);
text(955,313,'관찰 170개 · 라벨 초안 27개 · 버전 2개',26,p.blue);
text(1980,270,'같은 216초 클립의 실험',27,p.muted,600);
text(1980,312,'아래 숫자 = 완료 DB의 행 수',26,p.muted);

text(70,409,'01  처리 순서',30,p.ink,700);
const steps=[['영상 등록','원본과 용어 사전'],['S1 · 변화량 스캔','변화 후보 시각 탐색'],['S2 · 프레임 선택','희소 + 후보 주변 촘촘히'],['S3 · VLM 관찰','보이는 상태·사건 기록'],['S4 · LLM 점검','용어 매핑·라벨 초안']];
steps.forEach(([a,b],i)=>{let x=70+i*544;rect(x,436,485,107,i===4?p.tealLight:p.blueLight);text(x+26,476,a,29,i===4?p.teal:p.blue,700);text(x+26,517,b,25,p.muted);if(i<4)line(`M ${x+494} 489 L ${x+535} 489`,p.blue,false,4);});
line('M 2460 553 L 2460 584 L 1943 584 L 1943 553',p.teal,false,4);
text(2210,615,'불확실하면 추가 프레임 재관찰',24,p.teal,600,'middle');

text(70,664,'02  테이블 연결  /  파란 행: 실영상 사용  ·  회색 행: 현재 0행',30,p.ink,700);
const y=695,h=585;
panel(70,y,460,h,'용어 사전','행동·상태의 공통 판정 기준',[
 ['vocabulary_version','사전 버전 · 승인 상태'],['vocabulary_term','행동·상태·재료 정의'],['vocabulary_alias','동의어 표현'],['vocabulary_track','event / segment / state']
],['현재는 회사 미승인 draft 사전']);
panel(605,y,455,h,'영상과 실행 이력','입력 및 S1~S4 실행의 기준',[
 ['video','영상 경로·해시·길이'],['pipeline_run','단계·모델·설정·토큰·시간']
],['video 1 → N pipeline_run','video 1 → N frame_sample','parent_run_id로 실행 계보 연결','sealed로 완료 스냅샷 고정']);
panel(1135,y,480,h,'프레임 선택','S1 스캔 → S2 선택 → 재관찰',[
 ['frame_sample','프레임 시각·경로·해시'],['scan_signal','HS/V 변화량'],['transition_candidate','변화 후보 시각·순위'],['selected_sample','실행별 선택 프레임·이유'],['sample_roi','팬 등 관심 영역 좌표']
]);
panel(1690,y,465,h,'모델 관찰','S3 VLM + S4 LLM 응답',[
 ['model_response','모델 원본 응답 JSON'],['observation','시각적 상태·사건 관찰'],['observation_sample','관찰 ↔ 근거 프레임']
],['점검사항·재관찰 요청은','응답 / 실행 설정 JSON에 저장']);
panel(2230,y,500,h,'라벨 초안과 버전','관찰 → 용어 코드·시간 구간',[
 ['annotation_set','초기 / 수정 라벨 묶음'],['annotation_fact','같은 사건의 중복 집계 방지'],['annotation','행동 코드·시간·불확실성'],['annotation_evidence','라벨 ↔ 근거 관찰']
],['parent_set_id / supersedes로','묶음·개별 라벨 수정 계보 보존']);
line('M 533 887 L 590 887');
line('M 1065 887 L 1120 887');
line('M 1620 887 L 1675 887');
line('M 2160 887 L 2215 887');
text(563,857,'사전',22,p.blue,550,'middle');
text(1097,857,'실행',22,p.blue,550,'middle');
text(1652,857,'프레임',22,p.blue,550,'middle');
text(2198,857,'라벨화',22,p.blue,550,'middle');
// Shared vocabulary reference rather than a second data-processing pipeline.
line('M 297 690 L 297 677 L 2480 677 L 2480 690',p.gray,true,2,false);

text(70,1340,'라벨의 근거를 다시 확인하는 경로',28,p.teal,700);
rect(70,1361,2660,115,p.tealLight,'none',18);
const chain=[['annotation','라벨'],['annotation_evidence','근거 연결'],['observation','시각적 관찰'],['observation_sample','프레임 연결'],['frame_sample','실제 프레임']];
chain.forEach(([a,b],i)=>{const x=100+i*530;text(x+225,1409,a,28,p.teal,650,'middle',true);text(x+225,1448,b,25,p.muted,450,'middle');if(i<4)line(`M ${x+462} 1400 L ${x+510} 1400`,p.teal,false,3);});

text(70,1538,'03  다음 단계  /  아래 11개 테이블은 실영상 데이터 0행',30,p.ink,700);
const fy=1570;
panel(70,fy,825,550,'사람 검수 · 정답 · 평가','라벨을 검토하고 독립 정답과 비교',[
 ['review_decision','특정 라벨 버전 accept / reject'],['coverage_interval','실제로 검수한 구간·가시성'],['adjudication_source','합의 정답의 출처 라벨 묶음'],['evaluation_result','매칭·누락·경계 오차']
],[], 'future');
panel(987,fy,825,550,'표준 레시피 비교','예상 단계와 영상 라벨을 연결',[
 ['recipe_version','표준 레시피 버전·출처'],['recipe_step','필수·선택·조건부 단계'],['recipe_step_relation','순서·병행 허용 관계'],['recipe_step_alignment','레시피 단계 ↔ 영상 라벨'],['recipe_step_assessment','수행·준수 여부 판정']
],[],'future');
panel(1905,fy,825,550,'학습 데이터 내보내기','승인된 라벨과 입력 프레임 연결',[
 ['training_export','대상 라벨·입력 마감·내보내기'],['training_input_sample','학습 예제에 사용한 프레임']
],['특정 라벨 버전의 명시적 accept 필요','next_action 입력은 마감 시각까지','현재 실영상의 승인·학습 채택 없음'],'future');
// The three optional features share existing annotation/evidence data.
line('M 482 1553 L 2317 1553',p.gray,true,2,false);
for(const x of [482,1400,2317])line(`M ${x} 1553 L ${x} 1566`,p.gray,true,2);
text(2520,1544,'라벨·근거 참조',23,p.muted,500,'middle');
// Footer preserves the distinction between conceptual flow and complete FK graph.
text(70,2175,'핵심: 관찰 ≠ 확정 라벨  ·  수정은 새 버전으로 기록  ·  영상·프레임 파일은 URI로 참조',28,p.ink,650);
text(70,2224,'주요 관계 요약: 실선 = 처리·근거 추적 / 점선 = 공통 참조 / 회색 테이블 = 현재 0행. 전체 외래키는 생략했습니다.',24,p.muted);
text(70,2263,'출처: schema.sql + ingest_single_video_loop.mjs + 실험 DB 직접 조회  |  확인: 2026-10-12',23,p.muted);
out.push('</svg>');
const svg=out.join('\n');
await fs.writeFile(path.join(dir,'db-overview.svg'),svg);
await fs.writeFile(path.join(dir,'db-overview.html'),`<!doctype html><html lang="ko"><meta charset="utf-8"><title>로보터블 DB 구조</title><style>html,body{margin:0;width:${W}px;height:${H}px}svg{display:block}</style>${svg}</html>`);
const require=createRequire(import.meta.url);
const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const browser=await chromium.launch({headless:true});
try{
 const page=await browser.newPage({viewport:{width:W,height:H},deviceScaleFactor:1});
 await page.goto(pathToFileURL(path.join(dir,'db-overview.html')).href);
 await page.evaluate(()=>document.fonts.ready);
 const textContent=await page.locator('svg').textContent();
 for(const table of audit.tables)if(!textContent.includes(table.name))throw new Error(`Missing table: ${table.name}`);
 const overflow=await page.evaluate(()=>[...document.querySelectorAll('svg text')].map(t=>({text:t.textContent,b:t.getBBox()})).filter(({b})=>b.x<0||b.y<0||b.x+b.width>2800||b.y+b.height>2300).map(x=>x.text));
 if(overflow.length)throw new Error(`Clipped labels: ${overflow.join(', ')}`);
 await page.screenshot({path:path.join(dir,'db-overview.png')});
 console.log(JSON.stringify({png:path.join(dir,'db-overview.png'),width:W,height:H,table_names_checked:audit.tables.length}));
}finally{await browser.close();}
