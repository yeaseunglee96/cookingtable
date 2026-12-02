import recordedPaths from '../../../../tools/dataset/path_support.cjs';
const {rebase} = recordedPaths;
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const folder=path.dirname(fileURLToPath(import.meta.url));
const project=path.dirname(folder);
const escape=value=>String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const sha=value=>crypto.createHash('sha256').update(value).digest('hex');
const database=rebase(JSON.parse(await fs.readFile(path.join(folder,'database_review_results.json'),'utf8')));
const packetReview=rebase(JSON.parse(await fs.readFile(path.join(folder,'export_review_results.json'),'utf8')));
const learning=rebase(JSON.parse(await fs.readFile(path.join(folder,'learning_review_results.json'),'utf8')));
const binaryReview=rebase(JSON.parse(await fs.readFile(path.join(folder,'binary_review_results.json'),'utf8')));
const packetPassed=packetReview.checks.filter(item=>item.passed).length;
const semanticOnly=packetReview.checks.filter(item=>item.expected==='reject'&&item.shapeAccepted&&item.semanticErrors.length).length;
const testedTime=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
  .format(new Date(database.finished_at_utc??database.started_at_utc));
const execution=spawnSync(process.execPath,['--test','--test-reporter=tap',path.join(folder,'evaluation.test.mjs')],{encoding:'utf8'});
const tap=execution.stdout;
const count=name=>Number(tap.match(new RegExp(`^# ${name} (\\d+)`,'m'))?.[1]??0);
const evaluation={generated_at_utc:new Date().toISOString(),tests:count('tests'),passed:count('pass'),failed:count('fail'),
  process_exit_code:execution.status,scope:'Independent test oracle; not a production evaluator or measured video quality',
  exhaustive_small_matching_combinations:3675,tap};
await fs.writeFile(path.join(folder,'evaluation_results.json'),JSON.stringify(evaluation,null,2));
const currentSchema=await fs.readFile(path.join(project,'schema.sql'),'utf8');
const currentSeed=await fs.readFile(path.join(project,'seed_example.sql'),'utf8');
const fresh=database.schema_sha256===sha(currentSchema)&&database.seed_sha256===sha(currentSeed);
const packetFresh=packetReview.schema_sha256===sha(await fs.readFile(path.join(project,'export.schema.json'),'utf8'))&&
  packetReview.example_sha256===sha(await fs.readFile(path.join(project,'export.example.json'),'utf8'));
const learningFresh=learning.document_sha256===sha(await fs.readFile(path.join(project,'requirements','postgresql_learning.html'),'utf8'));
const passes=database.checks.filter(item=>item.passed).length;
const failures=database.checks.filter(item=>!item.passed);
const names={
  exact_ddl_application:'정확한 DDL을 새 엔진에 적용',exact_seed_application:'합성 예시 데이터 적용',
  qualified_insert_without_session_search_path:'기본 세션 경로에서 스키마를 명시한 삽입',same_valid_insert_with_session_search_path:'세션 경로 지정 후 같은 정상 입력',
  cross_video_evidence:'다른 영상의 근거 혼합 거부',roi_of_wrong_frame_same_video:'동일 영상의 다른 프레임 ROI 혼합 거부',
  unknown_temperature_populated:'unknown 온도에 값 입력 거부',impossible_roi_bounds:'원본 밖 ROI 거부',sample_outside_clip:'클립 범위 밖 프레임 거부',
  partial_native_pts_metadata:'native PTS의 누락된 시간 단위 거부',partial_native_pts_denominator:'native PTS의 누락된 분모 거부',
  nonfinite_video_duration:'NaN 영상 길이 거부',backwards_observation_time:'거꾸로 된 관찰 시간 거부',run_overwrite:'실행 메타데이터 덮어쓰기 거부',
  parent_video_duration_mutation:'자식 근거를 무효화하는 영상 수정 거부',same_fact_second_track_annotation:'같은 fact의 같은 트랙 중복 거부',
  duplicate_semantic_fact_new_identity:'새 ID로 감춘 동일 의미 사실 거부',wrong_vocabulary_term:'사전에 없는 태그 거부',wrong_vocabulary_version:'라벨셋과 다른 사전 버전 거부',
  boundary_estimate_outside_uncertainty:'불확실성 범위 밖 경계 추정 거부',internal_boundary_marked_as_truncated:'내부 경계를 클립 절단으로 표시한 입력 거부',
  observed_set_sealed_without_evidence:'프레임 근거 없는 관측 라벨 확정 거부',frozen_set_child_append:'확정된 라벨셋의 사실 추가 거부',
  independent_gt_with_parent_correction:'수정 초안을 독립 정답으로 표시한 입력 거부',human_reference_model_annotation:'모델 실행을 사용한 독립 정답 거부',
  independent_gt_hidden_supersedes_lineage:'이전 초안 연결을 숨긴 독립 정답 거부',valid_original_pixel_roi_touching_bounds:'원본 좌표 경계와 같은 정상 ROI 허용',
  valid_overlapping_boundary_uncertainty:'물리적으로 가능한 경계 불확실성 겹침 허용',
  sparse_coverage_cannot_prove_recipe_absence:'성긴 프레임만으로 레시피 미수행 확정 거부',conditional_unknown_cannot_prove_recipe_absence:'조건 불확실한 단계의 미수행 확정 거부',
  observed_alignment_contradicts_recipe_absence:'관찰 대응과 모순되는 미수행 판단 거부',same_fact_assigned_to_two_occurrences:'동일 사실을 두 번째 수행으로 세기 거부',
  same_fact_second_track_assigned_to_two_occurrences:'다른 트랙의 같은 사실을 두 번째 수행으로 세기 거부',wrong_action_tag_recipe_alignment:'다른 동작의 레시피 대응 확정 거부',
  known_performance_without_observed_alignment:'관찰 대응 없는 수행 판단 거부',corrected_set_cannot_be_evaluation_reference:'수정 라벨을 독립 평가 정답으로 사용 거부',
  zero_matches_with_invented_mae:'대응이 없는데 평균 오차를 생성한 입력 거부',matched_error_exceeds_tolerance:'허용 오차보다 큰 대응 평균 오차 거부',
  future_frame_training_leak:'다음 동작 예측 입력의 미래 프레임 거부',cutoff_after_earliest_target_start:'다음 동작 시작보다 늦은 입력 시점 거부',
  sealed_reference_late_evidence_sample:'확정된 근거에 프레임을 뒤늦게 추가하기 거부',frozen_reference_overwrite:'확정 정답의 경계 덮어쓰기 거부',
  correction_supersedes_unrelated_set:'수정 라벨과 무관한 부모 연결 거부',valid_recipe_absence_with_full_visible_review:'전체 관찰·사람 확인 후 정상 미수행 판단 허용'
};
Object.assign(names,{
  sealed_run_late_input_sample:'확정 실행에 입력 프레임 추가 거부',
  independent_gt_reuses_another_observer:'다른 사람의 관찰을 복사한 독립 정답 거부',
  same_person_is_not_interannotator_agreement:'같은 사람의 두 결과를 사람 간 비교로 세기 거부',
  exact_bigint_native_pts_as_decimal_text:'큰 native PTS를 정확한 십진 문자열로 보존',
  adjudication_sources_same_person:'같은 사람의 두 라벨셋을 두 명의 조정 자료로 세기 거부',
  cv_signal_alone_cannot_seal_semantic_label:'차분 수치만으로 의미 라벨 확정 거부',
  valid_two_person_boundary_agreement:'서로 다른 두 사람의 경계 비교 허용',
  valid_adjudication_of_two_person_sources:'두 사람의 독립 정답을 연결한 조정 자료 허용',
  cutoff_at_action_start_is_not_before_action:'동작 시작과 같은 입력 마감 시점 거부',
  unknown_label_is_not_next_action_target:'unknown 라벨을 다음 동작 정답으로 사용 거부',
  negative_roi_origin:'원본 밖 음수 ROI 시작 좌표 거부',
  annotation_end_before_start:'시작보다 이른 동작 종료 거부'
});
const rows=database.checks.map(item=>`<tr><td><span class="status ${item.passed?'pass':'fail'}">${item.passed?'통과':'실패'}</span></td><td>${escape(names[item.id]??item.id)}</td><td>${escape(item.expected==='reject'?'잘못된 입력을 거부':'정상 입력을 허용')}</td><td>${escape(item.error?.message??'허용됨')}${item.error?.code?`<br><code>${escape(item.error.code)}</code>`:''}</td></tr>`).join('');
const resultMessage=failures.length?`<strong>현재 ${failures.length}개 검증이 실패했다.</strong> 아래 실패 항목은 실제로 허용되거나 기대한 제약으로 거부되지 않은 입력이다. 수정 후 다시 실행해야 한다.`:'<strong>현재 데이터베이스 검증 항목이 모두 통과했다.</strong> 이것은 정의한 입력 제약이 작동한다는 결과다. 자동 라벨 품질과 운영 서버의 성능을 측정한 결과는 아니다.';
const html=`<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>레시피 라벨 스키마 독립 검증</title>
<style>*{box-sizing:border-box}body{margin:0;font:16px/1.75 system-ui,sans-serif;color:#252b30;background:white}main{max-width:1140px;margin:auto;padding:26px 24px}h1{font-size:27px;line-height:1.4}h2{font-size:21px;margin:28px 0 12px}h3{font-size:18px}a{color:#006b6b}section{padding-bottom:24px;border-bottom:1px solid #dbe1e4}.muted{font-size:14px;color:#647079}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;padding:16px 0}.metrics>div{padding:10px 0;border-top:3px solid #167a71}.metrics strong{font-size:25px;display:block}.metrics span{font-size:14px}.note{border-left:4px solid #c66839;background:#fff5ed;padding:10px 16px}.status{font-size:13px;font-weight:700}.pass{color:#147660}.fail{color:#b44135}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:10px 12px;text-align:left;vertical-align:top;border-bottom:1px solid #dbe1e4}th{background:#eef4f3}td:last-child{overflow-wrap:anywhere}code,pre{font:13px/1.7 ui-monospace,monospace;overflow-wrap:anywhere}pre{white-space:pre-wrap;background:#f1f4f5;padding:14px}li{margin:5px 0}.flow{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.flow div{border-top:3px solid #3378ac;padding:12px 0}.flow b{display:block}.history{font-size:14px}@media(max-width:650px){main{padding:16px 14px}h1{font-size:23px}.metrics,.flow{grid-template-columns:1fr;gap:8px}.metrics strong{font-size:22px}.scroll table{min-width:790px}}</style><main>
<section id="review-summary"><p class="muted">2026년 10월 11일 · 독립 검증 · ${escape(testedTime)} 한국 시간</p>
<h1>레시피 라벨 스키마 독립 검증</h1><p>${resultMessage}</p>
${fresh?'':`<p class="note">SQL 파일이 검증 후 변경되었다. 현재 파일과 아래 결과의 해시가 다르므로 재검증 전에는 최신 스키마 통과로 해석하지 않는다.</p>`}
<div class="metrics"><div><strong>${passes} / ${database.checks.length}</strong><span>격리 PostgreSQL 엔진의 입력 제약 검증</span></div><div><strong>${evaluation.passed} / ${evaluation.tests}</strong><span>독립 평가·의미 판정 예시 검증</span></div><div><strong>미검증</strong><span>운영 서버·동시 접속·영상 자동 라벨 품질</span></div></div>
<p class="muted">PGlite 0.5.8의 실제 PostgreSQL ${escape(database.environment.version.match(/PostgreSQL ([^ ]+)/)?.[1]??'엔진')} WASM을 사용했다. SQL을 문자열로 읽어 보는 검사에서 끝내지 않고 DDL·합성 데이터·잘못된 입력을 실행했다. 기존 데이터베이스 서비스는 시작·정지하거나 변경하지 않았다.</p></section>
<section><h2>무엇을 보호하는 스키마인가</h2><p>원문 명세의 필수 과제는 사람이 만든 구간 정답과 자동 파이프라인의 경계를 비교하는 것이다. 레시피 대조는 추가 기능이다. 데이터베이스 검증은 이 비교의 입력이 섞이거나 나중에 달라지는 일을 막는 데 목적이 있다.</p>
<div class="flow"><div><b>관찰</b>영상·프레임·ROI에서 실제로 보인 사실과 불확실한 경계를 보존한다.</div><div><b>기대</b>레시피 버전의 단계·조건·순서·반복 요구를 별도로 보존한다.</div><div><b>판단</b>관찰과 기대를 연결하고 수행·미수행·판단 불가를 기록한다.</div></div>
<p>레시피에 존재하는 단계만으로 관찰 이벤트를 만들지 않는다. 성긴 샘플에서 안 보인 동작을 미수행으로 확정하지 않는다. 같은 투입 사실을 event와 segment로 표시하더라도 실제 투입 횟수를 두 번으로 세지 않는다.</p></section>
<section><h2>실제 데이터베이스 검증</h2><p>각 잘못된 입력은 정상적인 선행 데이터가 준비된 뒤 시험한다. 준비 단계의 오류를 성공으로 계산하지 않으며, 지정한 오류 종류·메시지를 확인한다. 각 시험 트랜잭션은 성공·실패와 관계없이 되돌린다.</p>
<div class="scroll"><table><thead><tr><th>결과</th><th>검증 항목</th><th>기대 행동</th><th>실제 응답</th></tr></thead><tbody>${rows}</tbody></table></div>
<p class="muted">데이터베이스 테이블 ${escape(database.table_count)}개. 같은 fact의 event·segment가 하나의 occurrence에서 distinct_facts=${escape(database.same_fact_occurrence_view?.[0]?.distinct_facts??'미확인')}로 집계되는 것을 확인했다. 롤백 후 실패 시험에서 생성한 annotation 잔존 수: ${escape(database.rollback_check?.n??'미확인')}.</p></section>
<section><h2>평가 수치를 잘못 해석하지 않도록 확인한 것</h2><ul>
<li>정답 경계 하나와 예측 경계 하나를 일대일로 대응한다. 가능한 대응 수를 먼저 최대화하고, 같은 수라면 오차 합을 최소화한다.</li>
<li>작은 입력의 ${evaluation.exhaustive_small_matching_combinations.toLocaleString('ko-KR')}가지 조합을 모든 대응 경우와 비교했다. 가까운 하나만 먼저 잡는 방식이 전체 대응을 줄이는 사례도 확인했다.</li>
<li>맞춘 경계만의 평균 오차가 0이어도 놓친 경계가 많을 수 있다. 누락·잘못된 제안 수를 함께 보고한다. 대응이 없으면 평균 오차를 null로 남긴다.</li>
<li>클립 시작·종료의 절단 경계를 제외한다. 중복 ID와 잘못된 시간은 먼저 거부한다.</li>
<li>unknown으로 응답을 줄여 정확도를 높일 수 있으므로, 응답한 태그의 정확도와 전체 중 응답한 비율을 함께 보고한다.</li>
<li>겹치는 불확실성 범위만으로 레시피 순서 위반을 확정하지 않는다. 빈틈·가림이 있는 관찰 범위는 미수행의 증거가 아니다.</li></ul>
<p class="note">이 검사는 독립적으로 만든 평가 예시 계산기의 검증이다. 회사의 최종 평가 알고리즘, 허용 오차, 실제 사람 정답이 제공되어 연결된 상태는 아니다. 합성 seed의 F1·평균 오차·수정 시간은 제품 성능 수치가 아니다.</p></section>
<section><h2>JSON 교환본과 학습 문서 검증</h2><p><strong>JSON 검사 ${packetPassed}/${packetReview.checks.length}개 통과.</strong> Ajv 8.17.1로 draft 2020-12의 형식을 검증하고, 참조·시간·출처·중복·미래 정보 검사를 따로 실행했다. 잘못된 입력 ${semanticOnly}개는 JSON Schema 형식 검사를 통과했지만 추가 의미 검사에서 거부되었다. 형식 통과만으로 근거가 맞거나 라벨이 독립 정답이라고 판단해서는 안 된다.</p>
${packetFresh&&learningFresh?'':`<p class="note">교환 계약 또는 학습 문서가 검사 후 변경되었다. 최신 파일 검증으로 해석하려면 해당 검사를 다시 실행한다.</p>`}
<p>JSON은 부분 교환본이다. 실행 설정·전체 사전·레시피 정의·ROI·관찰 범위 자료를 모두 포함하는 DB 백업이 아니다. 단독으로 DB를 복구하거나 같은 판정을 완전히 재현하는 용도로 사용할 수 없다. 큰 native PTS는 JavaScript의 안전한 정수 범위를 넘을 수 있으므로 십진 문자열로 교환한다.</p>
<p><strong>학습 문서 SQL 검사 ${learning.checks.filter(item=>item.passed).length}/${learning.checks.length}개 통과.</strong> 문서에 표시된 SELECT·SHOW·UTC 시간·EXPLAIN과 실제 queries.sql을 격리 엔진에서 실행했다. 0으로 나누기 실패 → 같은 세션의 후속 SQL 거부 → ROLLBACK 후 회복, 범위 밖 프레임 거부 → 잔존 행 0개도 확인했다. psql 접속·역할·권한·pg_dump 명령은 서버가 준비된 뒤의 예시이며 실행하지 않았다.</p></section>
<section><h2>데이터베이스만으로 확정할 수 없는 것</h2><div class="scroll"><table><thead><tr><th>항목</th><th>DB가 보호하는 것</th><th>추가로 필요한 확인</th></tr></thead><tbody>
<tr><td>관찰의 진실성</td><td>영상·사전·프레임 참조와 범위, 필수 근거</td><td>이미지에 해당 동작이 실제로 보이는지, 설명이 근거와 맞는지</td></tr>
<tr><td>독립 정답</td><td>모델 실행·수정 부모·모델 근거의 오염 차단</td><td>사람이 제안을 미리 보지 않았는지 접근 기록과 작업 절차로 확인</td></tr>
<tr><td>미수행</td><td>전체 기회 구간을 덮는 연속·가시 관찰과 사람 확인 요구</td><td>조건이 실제 적용되었는지, 가림이 없었는지, 그 시간 창이 올바른지</td></tr>
<tr><td>레시피 적합성</td><td>사전·레시피 버전 일치, 수행 대응, 중복 occurrence 방지</td><td>지속 시간·재료·순서·반복의 의미와 고수준 단계에 해당하는지</td></tr>
<tr><td>중복 사실</td><td>같은 fact와 정확히 같은 의미·시간 서명의 중복 방지</td><td>조금 다른 경계로 입력된 동일 사건을 분리된 사건으로 세지 않도록 검수</td></tr>
<tr><td>시간·공간</td><td>클립 시간과 원본 좌표의 범위, native PTS 단위의 완전성</td><td>추출 도구의 실제 PTS·offset·색 변환·ROI 파일과 메타데이터가 일치하는지</td></tr>
<tr><td>실행 재현</td><td>실행 ID·설정·사전 버전·부모 연결의 덮어쓰기 방지</td><td>정확한 코드·모델·프롬프트·입력 샘플 목록과 실제 파일 해시 보존</td></tr>
</tbody></table></div><p>근거를 설명하는 짧은 이유와 관찰 프레임을 저장하면 감사 가능한 기록을 만들 수 있다. 모델의 내부 사고 과정을 길게 저장하거나 그래프 데이터베이스를 도입해야만 이유를 보존할 수 있는 것은 아니다.</p></section>
<section><h2>재실행과 실제 검증 범위</h2><pre>node db/prototypes/recipe_schema_v1/tests/review_database.mjs
node --test db/prototypes/recipe_schema_v1/tests/evaluation.test.mjs
node db/prototypes/recipe_schema_v1/tests/review_export.mjs
node db/prototypes/recipe_schema_v1/tests/review_learning.mjs
node db/prototypes/recipe_schema_v1/tests/render_review.mjs</pre><p>검증 스크립트는 새 메모리 엔진을 열고 닫는다. 운영 PostgreSQL 접속·권한·백업·동시 작업·마이그레이션을 검증하지 않았다. 서버 설치나 Docker 시작도 하지 않았다.</p>
<p>현재 DDL은 새 <code>recipe_pilot</code> 스키마를 생성하고 이미 존재하면 실패한다. <code>BEGIN/COMMIT</code>을 파일 안에서 수행한다. 이 파일에 <code>psql --single-transaction</code>을 겹쳐 적용하지 않는다. <code>IF NOT EXISTS</code>로 바꾸는 것은 구조 변경 이력을 관리하는 마이그레이션의 대체가 아니다.</p>
<p>업무 시각은 <code>timestamptz</code>에 실제 날짜와 시간으로 보존하며 화면에서는 한국 시간으로 표시할 수 있다. 영상의 <code>pts_s</code>는 클립 시작부터의 상대 초다. 원본 PTS와 time base, 원본 영상 offset은 다른 정보이므로 서로 바꿔 쓰지 않는다.</p>
<p class="muted">DDL SHA-256: <code>${escape(database.schema_sha256)}</code><br>Seed SHA-256: <code>${escape(database.seed_sha256)}</code><br>실행과정 실패 기록은 tests/runs에 보존한다. 최신 SQL과 결과 해시 일치: ${fresh?'예':'아니오'}.</p></section>
<h2>자료와 근거</h2><ul><li><a href="schema.sql">실제 DDL</a>, <a href="seed_example.sql">합성 예시</a>, <a href="tests/database_review_results.json">최근 DB 검증 결과</a>, <a href="tests/evaluation_results.json">평가 예시 검증 결과</a></li><li><a href="tests/export_review_results.json">JSON 교환본 검사</a>, <a href="tests/learning_review_results.json">학습 명령 검사</a>, <a href="requirements/postgresql_learning.html">PostgreSQL 학습 문서</a></li><li><a href="tests/test_plan.json">검증 계획</a>, <a href="tests/review_database.mjs">재현 가능한 DB 검증 스크립트</a></li><li><a href="https://www.postgresql.org/docs/18/ddl-constraints.html">PostgreSQL 제약 공식 문서</a>: CHECK의 NULL 처리, 복합 FK와 참조 측 색인</li><li><a href="https://www.postgresql.org/docs/18/app-psql.html">PostgreSQL psql 공식 문서</a>: 오류 중단·트랜잭션 실행 옵션</li><li><a href="https://pglite.dev/docs/">PGlite 공식 문서</a>: 임시 WASM PostgreSQL 엔진</li><li><a href="https://ajv.js.org/json-schema.html">Ajv의 JSON Schema 공식 문서</a>: draft 2020-12의 별도 검증 클래스</li><li><a href="../../../../experiments/17_로보터블_SSAFY 프로젝트 명세서_최종.docx">프로젝트 요구명세서</a>: 필수 파이프라인·독립 사람 비교·추가 레시피 대조. 문서 본문을 직접 읽었으며 페이지 번호는 주장하지 않는다.</li></ul></main></html>`;
const binarySummary=`<section><h2>담당자는 채택 또는 기각만 선택</h2><p>단어·경계 수정과 이유 입력·보류 선택을 요구하지 않는다. 기각된 제안의 재관측과 새 제안 작성은 시스템 역할이다. 기존 29개 테이블을 유지하며 <code>review_decision</code>은 <code>accept/reject</code>만 허용한다. 해당 라벨 버전의 최신 명시적 채택이 없으면 학습 export를 거부한다.</p><p>두 선택 검토·학습 채택 검사: ${binaryReview.passed}/${binaryReview.checks.length}. <a href="tests/binary_review_results.json">검사 결과</a>. 실제 검토 화면·로그인 신원·재처리 작업자는 아직 연결하지 않았다.</p></section>`;
await fs.writeFile(path.join(project,'review.html'),html.replace('<h2>자료와 근거</h2>',binarySummary+'<h2>자료와 근거</h2>'));
console.log(JSON.stringify({database_checks:database.checks.length,database_passed:passes,database_failures:failures.map(item=>item.id),binary_review_tests:binaryReview.checks.length,binary_review_passed:binaryReview.passed,evaluation_tests:evaluation.tests,evaluation_passed:evaluation.passed,packet_tests:packetReview.checks.length,packet_passed:packetPassed,learning_tests:learning.checks.length,fresh,packetFresh,learningFresh},null,2));
