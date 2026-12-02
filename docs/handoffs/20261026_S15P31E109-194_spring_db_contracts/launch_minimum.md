# 사용자가 영상 한 건을 끝내려면 어떤 API와 데이터가 필요할까

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | Spring·DB 준비 담당 · 2026-10-26 · 작은 출시 계약 제안, 미구현 |
| Jira | S15P31E109-194 · 대표 Story S15P31E109-29 · Epic S1 |
| 질문 | 첫 사용자 흐름과 소유 권한·작업 제어를 기존 연구 DB에 어떻게 연결할 것인가 |
| 대상 | 로그인 주체→영상 등록→분석 요청→상태/실패→구간 결과/내보내기의 공통 계약 |
| 정답 성격 | – 비교 없음 · reference_status=not_applicable |
| 평가 층 | 해당 없음, API·데이터 계약 준비 |
| 판독 주체 | 판독 없음, 기존 소스·연구 사건의 정적 대조 |
| 매칭 · 허용 오차 | 해당 없음, 품질 재평가 없음 |
| 예산 | 모델·GPU·서버·운영 DB 실행 0회 |
| 기준선 · 상한 | 기존194 인계와19개 실행 무결성 사례 · 출시 수락시험 미실행 |
| 개발 · 평가 분할 | 새 평가 없음; AI100은 미검수 AI 개발 참조, 공식 최종 평가가 아님 |
| 코드 · 자료 | 기존 db/schema.sql SHA는 evidence.json E07 · 출시 명세는 로컬 미커밋·원격 미공유 |
| 모델 · 비용 | 외부 모델 호출0회; 출시 모델·품질 기준 미정 |

![사용자 한 건 완주와 책임 경계](launch_minimum_flow.svg)

**그림 1.** 계정의 소유 권한으로 영상과 작업을 연결하고, 검증된 완료 결과만 사용자에게 제공하는 제안이다. 화면과 서버를 구현한 상태가 아니다.

## 요약

**쉽게 말하면:** 사용자는 자신의 영상 한 건을 등록하고 분석을 요청한 뒤, 실패하면 이유와 재시도 방법을 보고 성공하면 구간 결과를 확인할 수 있어야 한다. 이를 위해 사용자 소유 권한, 작업의 실행 상태, 파일 결과의 공개 상태를 연결한다. 현재 연구 스키마에는 이 사용자 소유·대기 작업 구조가 없으므로 실제 구현 전에 책임 저장소와 인증 방식을 결정해야 한다.

기존19개 사례는 실행 무결성 준비다. 이 문서는 로그인·소유 권한·사용자 완주·환경/스키마 호환을 추가 출시 수락 범위로 제안하며, 어떤 사례도 구현·통과했다고 표시하지 않는다. 연구 method 옵션은 versioned metadata로 보존하되 사용자 소유권·작업 전이의 강한 제약을 metadata 문장만으로 대신하지 않는다.

## 1. 질문과 범위

출시 형태·대상 사용자·인증 방식·날짜·버전은 미정이며 조율 담당이 사용자에게 질문 중이다. 웹/API와 서버를 사용하는 desktop 모두에 필요한 공통 계약부터 작성한다. 완전 오프라인 desktop은 이 서버 가정과 다르므로 별도 확인이 필요하다. API명·관계 이름은 제안이며 프레임워크나 제품을 확정하지 않는다.

이번 범위는 최소 흐름·API/DTO·논리 데이터 관계·기존 스키마 adapter·이전 버전 호환·수락 사례다. Spring 코드·DDL·DB 계정 생성·서버/네트워크·배포를 실행하지 않는다. 현행 [19개 계약](body.md)과 원본 contract_cases.json을 수정하지 않는다.

## 2. 정답 자료

이 설계는 사람 정답을 생성하지 않는다. 서비스 결과는 model_prediction이며 human_reviewed=false 상태와 생산 모델/정책 버전을 보존한다. 결과 조회·내보내기·agent 검토로 사람 체크박스를 올리지 않는다. 기존 라벨의 author/reviewer 문자열을 로그인 주체나 영상 소유자로 자동 간주하지 않는다.

연구193/200의 자료·split·exposure는 provenance다. AI100의 미검수 AI 참조와 이미 노출된 test4 재사용 확인을 사용자 서비스의 독립 품질 보장으로 바꾸지 않는다. 출시 모델 선택과 최소 품질 수락 기준은 아직 합의되지 않았다.

## 3. 방법과 비교 대상

### 사용자 한 건의 경로

1. **주체 확인:** 인증 계층이 확인한 principal로 로그인한다. 공개/내부·계정 생성·외부 인증 방식은 미정이다.
2. **영상 등록:** 자신의 업로드 또는 권한 있는 기존 영상을 선택한다. 업로드 미완료·hash/크기 미검증인 파일은 분석 가능한 영상이 아니다.
3. **분석 요청:** 영상과 지원되는 분석 명세를 제출한다. owner는 요청 본문 대신 인증 주체에서 결정하고, 실제 모델/정책/입력 버전을 고정한다.
4. **진행·오류 확인:** queued/running/failed/cancelled/succeeded와 마지막 관측시각을 표시한다. heartbeat를 완료 영수증보다 우선하지 않는다.
5. **결과 확인:** 유효한 완료 manifest의 구간만 조회·내보낸다. 실패 후 재시도는 이전 시도를 보존하고 새 attempt를 만든다.

### 최소 API와 입력·출력

| 요청 | 핵심 입력 | 핵심 결과·규칙 |
|---|---|---|
| 인증 session 진입/종료 | 인증 방식에 따른 근거 | principal_id·역할; 실제 URI/인증 수단 미정 |
| POST /api/videos | 자신의 upload_id 또는 허용된 existing_video_ref, 등록 idempotency key | video_id·availability·revision; 임의 로컬 경로/타인 자산 참조는 허용하지 않음 |
| GET /api/videos/{id} | 인증 주체 | 자신의 등록 상태·영상 식별·가용성만 반환 |
| POST /api/jobs | video_id, method_version 또는 허용된 기본 명세, idempotency key | job_id·resolved model/policy/input identity·queued; owner는 서버에서 결정 |
| GET /api/jobs/{id} | 인증 주체 | state·revision·current attempt·last_progress·terminal evidence·오류/가능 동작 |
| POST /api/jobs/{id}/cancel | expected_revision, reason, 요청 key | 취소 요청과 실제 종료를 구분; 늦은 worker 결과를 현재 성공으로 채택하지 않음 |
| POST /api/jobs/{id}/retries | expected_revision, 요청 key, 선택적 검증된 checkpoint ref | 같은 명세의 새 attempt; 명세 변경은 새 job; 복구 미검증 checkpoint를 resume로 표시하지 않음 |
| GET /api/jobs/{id}/result | 인증 주체, 지원 result schema | 검증된 공개 artifact·구간·시간 단위·모델/정책/검수 성격; 아직 없으면 명시적인 not_ready |
| 결과 내보내기 | 자신의 job_id와 지원 형식 | 조회와 같은 결과 identity·권한·검수 성격; URL/파일 접근도 같은 권한으로 제한 |
| GET /api/healthz · /api/readyz | 기동/준비 조회 | 프로세스 생존과 DB·schema·선택 모델 준비를 구분; 세부 환경/비밀값 미노출 |

업로드 전송 방식·크기/길이 제한·중단 업로드 정책은 미정이다. 위 등록은 업로드 완료 검증을 받는 경계이며 multipart/object storage 등 제품을 정하지 않는다. 긴 디코딩·모델 실행은 HTTP 요청 안에서 처리하지 않는 안이다.

요청 본문에 owner_id를 보내 소유자를 바꾸지 못한다. 소유 대상 조회는 principal에 한정하고, 타인 resource는404로 존재를 숨기는 안을 제안한다. 미인증401, 역할상 불허403, 상태/idempotency/revision 충돌409, 형식·입력 검증422를 제안한다. 오류는 error_code·request_id·사용자 안내·retryable을 제공하되 내부 traceback·저장 경로·비밀값은 반환하지 않는다. 상세 코드는 launch_minimum.json의 계약 목록에 있다.

### 작업·파일·모델의 상태

job은 queued/running/succeeded/failed/cancelled다. attempt의 failure/expiry와 job의 재시도 가능 여부를 분리한다. owner의 취소 요청 이후 실제 worker 종료와 비용 종료를 별도로 관측한다. worker 전용 claim/heartbeat/artifact/complete/fail API는 기존19계약의 lease epoch·revision·manifest 조건을 그대로 따른다.

**권위 있는 작업 기록과 현황 표시를 구분한다.** 연구200 frozen_compare_v1은82/125 처리 뒤 live_status.json 교체 PermissionError로 중단했다. 이는 모델 품질 실패가 아니라 상태 게시 I/O 실패다. 새 wrapper의 v2는 core·정책을 유지하고125개를 완료했지만 retry_events는 비어 있어 재시도 장애 주입 시험을 통과했다는 뜻이 아니다. 원본 실패·부분 영수증·새 wrapper·원인 미확정 상태를 보존한다. 파일을 누가 잠갔는지는 이 traceback만으로 확정하지 않는다.

출시 API는 canonical job/attempt/event의 revision·완료 증거와, 현황 projection의 projected_at/source_revision/lag/error를 나누는 안이다. 현황 게시가 실패하면 마지막 유효 값과 갱신 지연을 보여 주며, 그 값으로 lease나 성공 상태를 만들지 않는다. 반대로 lease·권위 있는 완료 저장이 실패한 worker가 계속 현재 결과를 공개하도록 허용하지 않는다. 두 I/O의 재시도·중단 정책은 분리해 시험해야 하며, 현황 JSON이 atomic하게 쓰인다는 사실만으로 reader와 writer의 동시 접근·Windows 교체 성공을 보장하지 않는다. 기존 L04/L05의 관측 채널 하위 상황으로 준비하고, 새 스키마를 만들었다고 표시하지 않는다.

영상 availability는 staging/verified/unavailable을 구분한다. 결과 artifact는 staged/verified/published이며 job succeeded와 공개된 검증 결과의 identity가 맞아야 한다. partial 파일·만료 worker·누락 manifest는 성공 결과가 아니다. 한 번 검증된 파일이 나중에 없어지면 과거 성공을 삭제하지 않고 현재 artifact availability와 오류를 추가 기록한다.

요청한 method와 실제 model/policy/code/input/artifact schema 버전을 작업 등록 시 고정한다. 모델 process ready와 출시 채택 여부는 다른 상태다. 자동 fallback은 미리 허용한 작업 명세 안에서만 기록하며, 후보 모델을 운영 모델로 승격하는 권한이 아니다.

### 논리 데이터 관계 제안

| 논리 관계 | 최소 필드·제약 | 현재와의 차이 |
|---|---|---|
| app_principal | id, 인증 identity의 issuer/subject 등 안정 식별, role/status | 인증 방식을 정한 뒤 매핑; 인증 비밀/비밀번호 저장 설계는 여기서 확정하지 않음 |
| app_video | id, owner_id→principal, 검증된 media identity/hash/bytes, availability, optional research_video_id | 기존 research video와 사용자 소유 등록을 분리 |
| app_job | id, owner_id, video_id, spec hash, resolved model/policy/schema, state/revision | video와 owner의 조합을 참조해 타인 영상 작업 등록을 DB/API 양쪽에서 막는 안 |
| app_attempt | id, job_id, ordinal, worker identity, lease epoch/만료, state, parent/checkpoint ref | job 내 하나의 현재 유효 attempt/epoch를 원자 claim과 조건부 전이로 보장 |
| app_artifact | id, producer attempt/epoch, kind, storage key, hash/bytes/schema, publish/availability | 불변 저장 키와 현재 결과 pointer 분리, 완료 manifest 검증 |
| app_event | id, job/attempt, kind, source/ingestion identity, occurred/recorded time, raw ref/correction | append-only; heartbeat·terminal·정정과 과거 노출 사실을 덮어쓰지 않음 |

이름은 DDL이 아닌 논리 제안이다. 인증·소유·작업 제어를 이 PostgreSQL이 책임질지 결정한 뒤 명시 스키마와 FK/unique/CAS를 설계한다. method별 연구 옵션은 schema_version metadata/artifact로 보존하며 테이블을 늘리지 않는다.

## 4. 측정 방법

현재 db/schema.sql의 CREATE TABLE·video/pipeline_run 제약을 정적으로 읽고 기존194/193/200 사건을 대조했다. 사용자 인증·HTTP·DB·동시 claim·장애 복구는 실행하지 않았다. 추가 수락 사례 L01~L07은 입력 상황·기대 결과·필요 증거만 제안한다. original19 cases와 구분하고 passed 값을 만들지 않는다.

## 5. 결과

| 확인한 사실 | 출시 설계에 주는 조건 | 반복 수 · 범위 |
|---|---|---|
| 연구 schema에 사용자 owner·queued job/lease 구조 없음 | 실제 소유/작업 제어를 보유할 저장소의 명시 관계 설계 필요 | 정적 schema1개, 운영 조회 아님 |
| pipeline_run은 video/vocabulary·완료시각 필수 | queued/다중 영상 학습으로 재사용하지 않음 | 기존 SQL 제약 정적 확인 |
| 부분 결과 뒤 native 실패·stale progress 사례 | 사용자 진행과 공개 결과를 별도 검증 | 기존193 원본 관측, 재실행 아님 |
| test4 과거 노출 정정·AI100 가용성 | 실행·참조 성격·평가/노출·가용성을 다른 사실로 보존 | producer ledger와 원본 metadata 확인 |
| 로그인/타인 권한·사용자 완주·migration 호환 | 기존19사례에 없는 출시 수락 범위 추가 | L01~L07 제안, 실행0회 |

### 기존 연구 schema adapter

app_video는 기존 video를 읽기 참조할 수 있지만 기존 영상의 author·검수자를 소유자로 추정하지 않는다. 기존 자료를 사용자 서비스에 제공하려면 등록 주체/소유 정책을 명시하고, 기존 라벨·history를 바꾸지 않는 연결을 만든다.

완료된 단일 영상 결과가 기존 vocabulary·stage·시간·FK 규격에 맞을 때만 pipeline_run과 세부 결과로 변환하는 adapter를 둔다. vocabulary가 없는 새 학습·연구 결과를 맞추려고 가짜 vocabulary나 completed_at을 만들지 않는다. 맞지 않는 결과는 app artifact의 versioned payload로 보존하고 미연결 이유를 반환한다. 동일 app result의 중복 adapter 요청은 같은 매핑 identity를 재사용한다.

### 환경·스키마·이전 버전 호환

build identity, app contract version, DB schema version, 지원 result schema 범위, model/policy identity를 구분한다. /readyz는 필요한 schema와 모델을 읽고 지원 범위 밖이면 준비되지 않음을 반환한다. 비밀값·DB 비밀번호를 응답에 넣지 않는다.

첫 변경은 기존 연구 테이블을 보존하는 추가형 관계·migration을 제안한다. 구버전 앱이 읽는 테이블/컬럼을 곧바로 삭제·재해석하지 않는다. 새 필드·상태·artifact schema를 구버전이 처리할 수 없으면 호환되지 않는다고 명시하고, 단순 앱 버전 복귀가 DB를 되돌린다고 표현하지 않는다. app/schema/result/model 조합의 호환 표와 실제 기동·기존 데이터 읽기 증거가 있어야 한다.

DB와 파일의 복원 기준·백업 시점·manifest 대조·보존 정책·복구 담당은 배포 담당과 합의할 미결정이다. 이 문서는 백업·복원·배포를 시험한 결과가 아니다. 네트워크/CI/CD와 실제 서버 변경은 진미리 및 조율 담당 경계를 유지한다.

## 6. 무엇을 놓쳤나 (사례)

| 상황 | 원인 분류 | 기대 동작·필요 증거 |
|---|---|---|
| 본문 owner_id를 타인으로 지정 | 기타 | 인증 주체가 소유자를 결정, 타인 영상 작업 생성 거절; L01 |
| 업로드 파일이 아직 부분 상태 | 기타 | verified 전에는 요청 등록 거절, 정상 완료 후 한 건 완주; L02 |
| 버튼 중복 클릭·연결 끊김 | 기타 | 같은 요청 key/명세는 같은 job, 다른 명세는409; L03 |
| worker 종료·실패 후 재시도 | 기타 | 실패·이전 attempt 보존, stale 완료 채택 금지; L04 |
| 결과 파일 누락/만료 | 기타 | 성공 기록과 현재 availability 구분, 재시도 안내; L05 |
| 새 앱과 구 schema의 조합 | 기타 | readiness 거절 또는 명시 호환, 조용한 잘못된 읽기 금지; L06 |
| 결과를 내려받으면 사람 검수로 보임 | 기타 | model_prediction·버전·검수 성격 보존; L07 |

모두 준비할 수락 사례이며 실제 사용자 사고가 발생했다거나 시험 통과했다는 뜻이 아니다.

## 7. 다음 단계에 주는 것 (제안)

**출시 필수 제안:** 한 건 사용자 완주, 인증·소유 권한, 작업 제어/오류·재시도, 검증 결과 조회/내보내기, 환경/스키마/model 준비, 신구 버전 호환·복원 경계다. **후속 제안:** 다중 method 자동 학습·연구 orchestration 확장, 정교한 usage/논문 메타데이터·관리 화면 확대다.

착수 순서는 사용자 흐름/인증/저장소 책임 결정→작은 API/관계 명세 확정→실제 구현 Task→로컬 검증→코드 읽기 자료→사용자의 후속 MR/배포 지시다. 현재는 명세 단계다. 첫 출시 형태·공개/내부·인증, 영상 등록 방식·보존, 처리량/영상 상한·재시도 정책, 출시 모델/품질 기준, Java/Spring·빌드·배포 버전이 미정이다. 조율 담당의 질문에 중복 질문을 보내지 않는다.

## 8. 한계

### S1→S2→판독 단계 교체 계약 제안

다른 팀원의 S2 실험을 교체 연결할 수 있도록 **계약만** 준비했다. 원본 코드·입력 CSV·설계 문서는 읽기만 했으며 실제 adapter·API·DDL 구현, 모델 호출과 단계 간 실행 시험은0회다. 구조화 명세는 `stage_adapter_contract.json`, 관측한 원본의 경로·SHA와 파일 존재 시점은 `s2_observed_contract.json`에 둔다. AI100과 현 S2 입력의 직접 호환은 검증하지 않았다.

| 단계 | 실제 관측 규격 | 연결 제안·거절 조건 |
|---|---|---|
| S1 입력 | S2 config는 기존 -109 Gemma 4fps predictions를 선택; s1_candidates.csv는 video_id,t_s | 선택한 method의 예측 시각만 투영. 연구 predictions 전체의 references·정답·평가 필드는 전달 금지 |
| 영상 식별 | videos.csv는 video_id,oid,path,duration_s,source_group,annotator,label_sha256,owner | 접두12자 video_id는 원본 내부 식별자다. 전체 처리 영상 OID와 원본 OID를 별도로 확인하고 모호한 매핑 거절. CSV owner/annotator를 인증 소유자로 사용하지 않음 |
| 시간 | 선별 요청은 영상 시작 기준 정수 초, 현재 설계의 유효 격자는 0부터 floor(duration)-1 | 클립 시각·원본 시각과 crop/offset 변환을 버전으로 고정. 요청 정수 초를 실제 decoded PTS로 기록하지 않음 |
| 선별 출력 | t_s,source,step,status; source=safety/margin/bisect | 요청 계획과 실제 프레임 산출물을 구분. materializer가 실제 PTS·frame index/timebase·pixel hash·변환을 기록; 미관측 값은 null과 이유 |
| b1 적응 선별 | 판독 callback의 label 또는 None을 받아 다음 중간점을 선택 | 정적 CSV 연결만으로 대체 불가. 요청→응답→다음 요청 인과 기록, 예산, 종료·실패 정책을 고정. 실패/None을 음성 정답이나 동일 label로 추정하지 않음 |
| 판독 | read CSV는 video_id,t_s,label,description,flags,label_norm,status,model_requested,model_reported,thinking,temperature,prompt_version,prompt_tokens,output_tokens,call_id,runner | oracle/live/replay를 분리. oracle/GT의 운영 경로 진입 거절. 요청 모델과 실제 보고 모델을 구분하고 미보고 모델을 추정하지 않음 |
| 평가 | S2 common.match는 거리순 greedy, AI100 비교는 최대 대응 수 기반 | tolerance·reference·평가 알고리즘/버전·cohort가 다른 수치를 동등 지표로 합치지 않음 |

원본 smoke selector는 과거 절대 경로를 포함하는 fixture이며 실제 서비스 adapter 실행 증거가 아니다. 관측 시점의 주 checkout에는 select.py/select_frames.py가 없었다. 이는 -202 작업 전체의 구현 여부를 판단한 결과가 아니며, 동시 작업자의 파일 추가 이후에는 새 snapshot이 필요하다. 판독 CSV replay는 반올림한 같은 시각의 마지막 행을 사용하므로 서로 다른 모델·prompt 행의 충돌을 조용히 재사용하지 않는다.

| 변경 대상 | 무효화할 산출물 | 재사용·복원 조건 |
|---|---|---|
| S1 예측·시간/영상 매핑 | S2와 이후 단계 | 새 immutable pipeline spec/run으로 실행 |
| S2 선별 정책·코드 | 선별 계획과 이후 단계 | 같은 프레임의 판독은 완전한 reader cache fingerprint가 같을 때만 재사용 |
| reader 모델·prompt·전처리·context·mode | 판독과 b1의 적응 선별 경로 | b0 정적 계획은 독립 가능; 실행 status와 판독 결과는 별도 identity |
| 평가 reference·matching 정책 | 평가 산출물 | oracle가 선별에 관여했다면 선별도 무효화 |
| 이전 버전으로 복원 | 새 작업의 binding | 실행 중 작업은 기존 버전 고정. 이전 artifact의 현재 환경 호환·hash 검증 후 새 run으로 복원 |

공통 stage envelope는 stage_id·schema/version·전체 input OID/hash·시간 매핑·부모 artifact hash·selector/reader/code/model/prompt/policy identity·요청 명세 hash를 갖는다. 완료 run은 실제 callback trace와 산출물 hash를 추가한다. b1의 완료 trace를 실행 전 요청 hash와 혼동하지 않는다. 프레임 판독 cache에는 실제 pixel hash와 전처리·reader 전체 context·mode를 포함한다. 기존 (video_id,t_s,prompt_version) resume key만으로 교체 호환을 보장하지 않는다. replay의 과거 토큰 합계는 새로운 유료 호출량이 아니다.

오류는 schema 불일치, 전체 OID/시간 매핑 미확인, 모듈 부재, callback 누락, 판독 timeout/예산 소진, 오래된 attempt로 구분한다. 부분 성공·실패 프레임·유효 coverage와 작업 최종 상태를 별도 기록하고 fallback 정책도 버전으로 고정한다. 초기 제안은 기존 job/attempt의 stage event와 artifact 메타데이터를 확장하는 것이다. plugin마다 새 테이블을 만들지 않으며 독립 stage worker/lease가 필요해지면 강제 관계를 별도 설계한다.

X01~X08은 전체 OID/클립 시간 매핑, 예측 전용 투영·GT 거절, b1 callback/reader 변경, 실제 PTS/hash, cache 무효화, 실패·예산 처리, 실행 중 버전 고정·복원, 평가 정책 호환의 준비 사례다. **8사례 모두 미실행, acceptance_evidence=null**이다. 기존19사례와 출시 L01~L07의 결과를 바꾸지 않는다.

DTO·URI·관계·오류 코드는 제안이며 실제 API가 아니다. 소유/작업 제어 관계의 강제 방법과 migration은 아직 구현하지 않았다. 보안·부하·복원·사용자 수락시험은0회다. AI100의 향후 품질이 출시 수락 기준을 충족한다고 미리 판단하지 않는다. 기존19사례나 문서 형식 검사가 출시 검증을 대신하지 않는다.

## 9. 재현

```sh
node tools/reports/md_report/check.js docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/launch_minimum.md --strict
node tools/reports/md_report/build.js docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/launch_minimum.md --html
```

| 항목 | 값 |
|---|---|
| 구조화 계약 | launch_minimum.json · L01~L07 모든 acceptance_evidence=null |
| 기존 실행 무결성 | body.md·contract_cases.json, 변경하지 않음 |
| 원본 증거 | evidence.json·live_status.json의 후속 관측, 원본 경로/hash 구분 |
| 현재 작업 상태 | 로컬 미커밋·원격 미공유, 운영 적용 없음 |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 작은 출시 계약 제안 추가 | 사용자 지속 진행·조율의 최소 출시 API/data 명세 요청 | 기존19계약 보존, 구현·시험 성공 주장 없음 |
| 2026-10-26 | 작업 원본과 현황 projection 실패 구분 | source200 실제 WinError5와 동일 정책 v2 완료 관측 | I/O 원인·품질·재시도 wrapper 검증 범위 분리; 실제 서비스 시험은 미실행 |
| 2026-10-26 | S2 단계 교체 계약 추가 | 조율 담당의 타 팀 실험 교체 연결 준비 지시 | 원본 읽기 전용, X01~X08 미실행; 실제 API/DDL·호환 성공 주장 없음 |
