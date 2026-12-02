import recordedPaths from '../../../tools/dataset/path_support.cjs';
const {rebase} = recordedPaths;
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {PGlite} from '../../../db/prototypes/recipe_schema_v1/node_modules/@electric-sql/pglite/dist/index.js';

const folder = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(folder, '../../..');
const definitions = [
 ['vocabulary_version','용어 사전','사전 버전과 회사 승인 상태. 현재 실험은 draft 사전 사용.'],
 ['vocabulary_term','용어 사전','행동·상태·재료 코드와 이름, 정의, 포함·제외·경계 규칙.'],
 ['vocabulary_alias','용어 사전','같은 용어를 가리키는 여러 표현.'],
 ['vocabulary_track','용어 사전','용어를 event·segment·state 중 어떤 라벨 유형에 사용할지 지정.'],
 ['video','입력·실행 이력','원본 영상 위치·해시·길이·해상도·분할·클립 원본 오프셋. 영상 바이너리는 저장하지 않음.'],
 ['pipeline_run','입력·실행 이력','S1~S4 실행 단계, 부모 실행, 모델, 프롬프트·설정, 시간, 토큰 사용량.'],
 ['frame_sample','프레임 선택','스캔·분석·재관찰 프레임의 시각·해시·파일 위치와 전처리 정보.'],
 ['sample_roi','프레임 선택','프레임에서 팬 등 관심 영역의 좌표와 파일 위치. 현재 DB에서는 미사용.'],
 ['scan_signal','프레임 선택','S1에서 인접 프레임 간 HS/V 변화량 저장. 사건 확률을 뜻하지 않음.'],
 ['transition_candidate','프레임 선택','S1이 찾은 변화 후보 시각, 순위, 점수.'],
 ['selected_sample','프레임 선택','S2·S3에서 어느 실행이 어떤 프레임을 왜 선택했는지 기록. 재관찰 선택도 포함.'],
 ['model_response','모델 관찰','VLM/LLM 응답 JSON 원본. 현재 LLM 점검 결과·재관찰 요청도 응답/설정 JSON에 남음.'],
 ['observation','모델 관찰','프레임의 상태와 관찰된 사건, 관찰 시간 범위·근거 종류. 아직 확정 라벨과 구분.'],
 ['observation_sample','모델 관찰','각 관찰과 실제 근거 프레임의 연결.'],
 ['annotation_set','라벨 초안·버전','초기·수정 라벨 묶음과 부모 버전. 현재 완료 실험은 proposal 두 버전.'],
 ['annotation_fact','라벨 초안·버전','같은 사건을 여러 유형으로 표현할 때 하나의 사실로 묶어 중복 집계 방지.'],
 ['annotation','라벨 초안·버전','용어 코드, 라벨 유형, 시작·끝 불확실성 구간, unknown 이유, 이전 라벨 수정 관계.'],
 ['annotation_evidence','라벨 초안·버전','라벨이 어떤 관찰을 근거로 만들어졌는지 연결.'],
 ['coverage_interval','사람 검수·평가','검수한 시간 구간, 연속영상/샘플 방식, 가림 등 가시성. 현재 실영상 DB는 0행.'],
 ['review_decision','사람 검수·평가','특정 라벨 버전의 accept/reject와 검수자·작업 시간. 현재 실영상 DB는 0행.'],
 ['adjudication_source','사람 검수·평가','합의 정답 라벨을 만들 때 참조한 독립 라벨 묶음 연결.'],
 ['evaluation_result','사람 검수·평가','예측과 독립 정답의 매칭 수·누락·경계 오차 등 평가 결과.'],
 ['recipe_version','표준 레시피 비교','비교할 표준 레시피의 버전·출처·용어 사전.'],
 ['recipe_step','표준 레시피 비교','필수·선택·조건부 단계, 예상 행동, 반복 횟수·지속 시간 조건.'],
 ['recipe_step_relation','표준 레시피 비교','단계의 선후 관계 또는 병행 허용 관계.'],
 ['recipe_step_alignment','표준 레시피 비교','영상의 라벨과 표준 레시피 단계·반복 회차를 대응.'],
 ['recipe_step_assessment','표준 레시피 비교','단계가 적용되는지·수행됐는지·조건을 충족했는지와 이유.'],
 ['training_export','학습 데이터','명시적으로 승인된 라벨 버전의 학습 내보내기 정보·입력 마감 시각·해시. 현재 0행.'],
 ['training_input_sample','학습 데이터','학습 예제에 들어간 입력 프레임 연결.'],
];
const schema = await fs.readFile(path.join(root,'db/prototypes/recipe_schema_v1/schema.sql'),'utf8');
const tables = [...schema.matchAll(/^CREATE TABLE (\w+)/gm)].map(m=>m[1]);
if(tables.length!==29 || tables.some(t=>!definitions.some(d=>d[0]===t))) throw new Error('Table mapping does not match schema');
const ingestPath = 'experiments/archive/legacy/scripts/ingest_single_video_loop.mjs';
const ingestLines = (await fs.readFile(path.join(root,ingestPath),'utf8')).split('\n');
const schemaLines = schema.split('\n');
const temp = await fs.mkdtemp(path.join(os.tmpdir(),'robotable-db-usage-'));
const counts = async db => {
 const result = {};
 for(const table of tables) result[table]=(await db.query(`SELECT count(*)::int AS n FROM recipe_pilot."${table}"`)).rows[0].n;
 return result;
};
const experiments=[];
try {
 for(const name of ['single_video_review_loop_fc06','single_video_review_loop_fc06_session_luna']) {
  const source=path.join(root,'experiments',name,'database');
  const snapshot=path.join(temp,name);
  await fs.cp(source,snapshot,{recursive:true});
  const db=new PGlite(snapshot);
  try {
   await db.exec('BEGIN READ ONLY');
   const rowCounts=await counts(db);
   const recorded=rebase(JSON.parse(await fs.readFile(path.join(root,'experiments',name,'database_result.json'),'utf8')));
   for(const [table,n] of Object.entries(recorded.counts)) if(rowCounts[table]!==n) throw new Error(`${name}: stale recorded count for ${table}`);
   const video= (await db.query('SELECT id,sha256,is_fixture,dataset_split,source_offset_s,duration_s FROM recipe_pilot.video ORDER BY id')).rows;
   const labelSets=(await db.query('SELECT id,kind,parent_set_id,sealed,reviewed_full_video FROM recipe_pilot.annotation_set ORDER BY id')).rows;
   const stages=(await db.query('SELECT id,stage,producer,model_id,sealed FROM recipe_pilot.pipeline_run ORDER BY id')).rows;
   experiments.push({name,source_path:path.relative(root,source).replaceAll('\\','/'),counts:rowCounts,video,label_sets:labelSets,runs:stages,recorded_schema_sha256:recorded.schema_sha256,model_pipeline_completed:recorded.model_pipeline_completed});
   await db.exec('ROLLBACK');
  } finally {await db.close();}
 }
} finally {
 const resolved=path.resolve(temp);
 const tmpRoot=path.resolve(os.tmpdir());
 if(path.dirname(resolved)!==tmpRoot || !path.basename(resolved).startsWith('robotable-db-usage-')) throw new Error('Unsafe temporary cleanup path');
 await fs.rm(resolved,{recursive:true,force:true});
}
const fixture=new PGlite();
let fixtureCounts;
try {
 await fixture.exec(schema);
 await fixture.exec(await fs.readFile(path.join(root,'db/prototypes/recipe_schema_v1/seed_example.sql'),'utf8'));
 fixtureCounts=await counts(fixture);
} finally {await fixture.close();}
const mapped=definitions.map(([name,group,purpose])=>({name,group,purpose,
 schema_line:schemaLines.findIndex(l=>l.startsWith(`CREATE TABLE ${name} (`))+1,
 ingest_lines:ingestLines.flatMap((l,i)=>l.includes(`insert('${name}'`)?[i+1]:[]),
 real_counts:experiments.map(e=>e.counts[name]),fixture_count:fixtureCounts[name],
 status:experiments.some(e=>e.counts[name]>0)?'실영상 저장 확인':'실영상 0행 / 확장·검증 용도',
}));
const used=mapped.filter(t=>t.real_counts.some(n=>n>0)).length;
const result={checked_at_utc:new Date().toISOString(),schema_sha256:createHash('sha256').update(schema).digest('hex'),base_table_count:tables.length,real_used_table_count:used,
 method:'Original databases copied to isolated temporary snapshots; SELECT in read-only transactions; original data directories never opened by PGlite. Current synthetic seed applied only to a fresh in-memory DB.',
 experiments,tables:mapped,
 limitations:['두 DB는 같은 FC06 클립의 실험이며 서로 독립된 영상 두 개가 아니다.','행 수는 저장 여부를 보여주며 운영 서비스 연동이나 라벨 품질을 증명하지 않는다.','현재 용어 사전은 회사 미승인 draft. 실제 검수·레시피 비교·학습 내보내기는 미실행.','Codex runtime SQLite는 도구 실행용 내부 DB이며 recipe_pilot 업무 DB에 포함하지 않는다.'],
 git_recommendation:{include:['schema.sql','seed_example.sql (합성 예시 명시)','queries.sql','package.json','package-lock.json','validate.mjs','export_example.mjs','export.schema.json','관련 tests 및 설명','실영상 데이터는 별도 재현 가능한 논리 SQL/JSON 내보내기 준비'],exclude:['node_modules/','PGlite database/ 물리 데이터 디렉터리','codex_runtime/ SQLite 및 로그','로컬 절대 경로를 그대로 담은 내보내기'],portability:'video.uri와 frame_sample.uri는 로컬 file URI이므로 팀 공유 전에 저장소 상대 경로 또는 공통 자산 URI로 변환 필요.'}};
await fs.writeFile(path.join(folder,'result.json'),JSON.stringify(result,null,2)+'\n');
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const rows=mapped.map(t=>`<tr data-group="${esc(t.group)}" data-used="${t.real_counts.some(n=>n>0)}"><td><code>${t.name}</code><small>${esc(t.group)}</small></td><td>${esc(t.purpose)}</td><td>${t.real_counts[0]}</td><td>${t.real_counts[1]}</td><td>${t.fixture_count}</td><td><a href="../../../db/prototypes/recipe_schema_v1/schema.sql">DDL ${t.schema_line}행</a><br>${t.ingest_lines.length?`<a href="../../../${ingestPath}">저장 코드 ${t.ingest_lines.join(', ')}행</a>`:'실영상 저장 코드 없음'}</td></tr>`).join('\n');
const html=`<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>로보터블 DB 사용 현황</title><style>body{font:16px/1.7 system-ui,sans-serif;background:#f5f7fb;color:#142337;margin:0}main{max-width:1320px;margin:auto;padding:36px 24px}h1{font-size:32px;margin:0}h2{margin-top:36px}p{max-width:1000px}.cards{display:flex;gap:16px;flex-wrap:wrap}.card{background:white;border:1px solid #d9e1ec;border-radius:12px;padding:20px;min-width:180px}.card b{font-size:30px;display:block}.notice{background:#fff5db;padding:16px;border-radius:10px}.flow{background:#e7f0fc;padding:20px;border-radius:12px;overflow-wrap:anywhere}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;background:white;font-size:14px}th,td{padding:13px;text-align:left;border-bottom:1px solid #dce3ec;vertical-align:top}th{background:#e5ebf5;white-space:nowrap}td:nth-child(2){min-width:320px}small{display:block;color:#52637b}code{font-size:13px}a{color:#1458a5}input,select{padding:10px;border:1px solid #bac8dc;border-radius:6px;margin:6px 8px 16px 0}input{width:260px;max-width:85%}li{margin:8px 0}@media(max-width:600px){main{padding:24px 14px}h1{font-size:26px}}</style><main>
<h1>로보터블 DB는 어디에 쓰이나?</h1><p>현재 스키마: <code>db/prototypes/recipe_schema_v1/schema.sql</code> · 업무 네임스페이스: <code>recipe_pilot</code> · 확인 시각(UTC): ${esc(result.checked_at_utc)}</p>
<div class="cards"><div class="card"><b>29개</b>설계된 업무 테이블</div><div class="card"><b>${used}개</b>실영상 DB에 데이터 존재</div><div class="card"><b>${29-used}개</b>실영상 DB는 0행</div><div class="card"><b>2개</b>같은 FC06 클립의 실험 DB</div></div>
<p class="notice">현재는 실험용 PostgreSQL 스키마와 파일 기반 PGlite DB다. 회사 미승인 초안이며, 실제 영상의 사람 검수와 학습 채택은 진행되지 않았다. 합성 seed의 데이터·평가 점수는 실제 영상의 결과가 아니다.</p>
<h2>현재 실행 흐름</h2><div class="flow">용어 사전·영상 등록 → S1 변화량 스캔 / 후보 시각 → S2 프레임 선택 → S3 VLM 관찰 → S4 LLM 용어 매핑·점검 → 초기/수정 라벨 초안 → 근거 프레임 연결</div>
<p><code>single_video_review_loop_fc06</code>는 모델 파이프라인 미완료 기록이고, <code>single_video_review_loop_fc06_session_luna</code>가 완료된 실험이다. 후자에는 라벨 초안 27개와 버전 묶음 2개가 있다. LLM 점검사항·재관찰 요청은 독립 테이블 대신 <code>model_response.response_snapshot</code> 및 <code>pipeline_run.config_snapshot</code>에 저장된다.</p>
<h2>테이블별 실제 활용</h2><p>숫자는 각 DB에서 직접 조회한 행 수다. 합성 예시는 현재 schema + seed를 메모리 DB에 적용한 값이다. 0행은 삭제해도 된다는 뜻이 아니라 이번 실험에서 사용하지 않았다는 뜻이다.</p>
<label>검색 <input id="search" placeholder="테이블 이름·용도 검색"></label><label>범위 <select id="scope"><option value="all">전체 29개</option><option value="used">실영상 사용</option><option value="empty">실영상 0행</option></select></label><span id="shown"></span>
<div class="scroll"><table><thead><tr><th>테이블 / 기능</th><th>왜 필요한가</th><th>FC06 초기</th><th>FC06 완료</th><th>합성 예시</th><th>코드 근거</th></tr></thead><tbody>${rows}</tbody></table></div>
<h2>테이블이 많은 이유와 축소 검토</h2><p>현재 영상 관찰·라벨 초안뿐 아니라 사람 검수, 독립 정답·품질 평가, 표준 레시피 비교, 학습 내보내기까지 미리 포함했기 때문이다. 팀이 당장 영상 분석과 라벨 검수만 만든다면 레시피 비교 5개와 학습 내보내기 2개를 후속 migration으로 분리하는 방안을 검토할 수 있다. <code>annotation_evidence → observation_sample → frame_sample</code> 관계는 라벨의 시각적 근거를 다시 확인하는 데 쓰이므로 역할을 이해한 뒤 단순화해야 한다.</p>
<h2>Git 공유 파일 제안</h2><ul><li>우선 스키마·합성 seed·조회 예시·검증 실행 파일·의존성 lock·테스트와 설명을 공유한다.</li><li>현재 실영상 데이터도 공유하려면 물리 <code>database/</code> 폴더 대신 재현 가능한 논리 SQL/JSON 내보내기를 준비한다. <code>export_example.mjs</code>는 합성 예시 전용이므로 실영상 DB를 내보내는 도구로 사용할 수 없다.</li><li>영상·프레임 URI의 로컬 절대 경로를 저장소 상대 경로나 팀 공통 자산 URI로 바꿔야 다른 PC에서 근거 파일을 열 수 있다.</li><li><code>node_modules/</code>, PGlite 물리 DB, Codex 실행용 SQLite·로그는 업무 DB 소스와 구분한다.</li></ul>
<h2>확인 범위</h2><p>원본 DB를 임시 복사한 뒤 읽기 전용 트랜잭션으로 29개 테이블을 조회했다. 원본 DB는 열거나 변경하지 않았다. 기존 <code>database_result.json</code>의 모든 기록된 행 수와 대조했다. 팀 Git에는 아직 추가·커밋·푸시하지 않았다.</p><p><a href="result.json">전체 확인 결과 JSON</a> · <a href="../../../db/prototypes/recipe_schema_v1/report.html">기존 스키마 설명·관계도</a> · <a href="../../../db/prototypes/recipe_schema_v1/review.html">기존 DB 검증과 한계</a></p>
</main><script>const input=document.querySelector('#search'),scope=document.querySelector('#scope'),rows=[...document.querySelectorAll('tbody tr')];function filter(){let n=0;for(const row of rows){const used=row.dataset.used==='true';const show=row.textContent.toLowerCase().includes(input.value.toLowerCase())&&(scope.value==='all'||(scope.value==='used'?used:!used));row.hidden=!show;if(show)n++}document.querySelector('#shown').textContent=n+'개 표시'}input.addEventListener('input',filter);scope.addEventListener('change',filter);filter();</script></html>`;
await fs.writeFile(path.join(folder,'report.html'),html);
console.log(JSON.stringify({base_tables:29,real_used:used,real_empty:29-used,experiments:experiments.map(e=>({name:e.name,counts:e.counts,model_pipeline_completed:e.model_pipeline_completed})),report:'docs/audits/db_usage_audit/report.html'},null,2));
