# 연구의 실패와 재개를 Spring·DB 계약으로 어떻게 보존할까

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | Spring·DB 준비 담당 · 2026-10-26 · 제안, 구현 전 |
| Jira | S15P31E109-194 · 대표 Story S15P31E109-29 · Epic S1 |
| 질문 | 실제 연구 실행의 원본 증거를 어떤 최소 API·상태·무결성 조건으로 연결할 것인가 |
| 대상 | 연구193의 실패·제어 중단·재개·사용량 정정 원본과 기존 SQL, 신규 연구 담당의 사건 보고 |
| 정답 성격 | – 비교 없음 · reference_status=not_applicable; 새 사람 라벨 생성 없음 |
| 평가 층 | 해당 없음, 서비스 계약 준비 |
| 판독 주체 | 판독 없음; 원본 파일 정적 검토와 담당 보고 구분 |
| 매칭 · 허용 오차 | 해당 없음, 성능 재평가 없음 |
| 예산 | 새 모델 API 0회 · GPU 실행 0회 · 서버/DB 적용 0회 |
| 기준선 · 상한 | 기존194 인계 및 현행 SQL · 운영 검증 상한 미측정 |
| 개발 · 평가 분할 | 새 평가 없음; 개발 노출과 최종 평가 봉인은 연구 담당의 원본으로 확인 |
| 코드 · 자료 | 기준 HEAD 6fb8d4ed3d28f5dd03a6e5895f0fd7e2eefd46c1 · 원본별 SHA256은 evidence.json · 로컬 미커밋 문서 |
| 모델 · 비용 | 본 준비 작업의 외부 모델 호출 0회; 기존 CLI 사용량은 원본 의미 그대로 보존, 금액 미측정 |

![원본 증거에서 최소 계약과 검증까지](flow.svg)

**그림 1.** 원본 사건을 관측하고 실행 계보·게시·정정 계약을 정한 뒤 로컬 검증을 준비하는 흐름이다. 제안이며 실제 서버 상태를 표시하지 않는다.

## 요약

**쉽게 말하면:** 실행 실패, 중간 저장, 재개 성공, 모델 채택은 서로 다른 사실이다. 파일에 남은 실제 사례를 먼저 고정하고, Spring과 DB가 이 사실들을 섞지 않도록 요청·상태·감사 기록의 최소 규칙을 준비한다. 서버 장애를 아직 시험하지 않은 항목은 앞으로 검증할 시나리오로 남긴다.

기존 SQL의 pipeline_run은 단일 영상과 완료시각을 요구한다. 대기·실행 제어는 별도 job/attempt 계약으로 준비하고, 검증된 완료 결과만 기존 구조에 연결하는 안이다. 사용량 원본은 누적·cache 의미가 달라 바로 적재할 수 없으며 원본과 정규화·정정을 분리한다.

## 1. 질문과 범위

조율 세션 01a1758d-9fae-7992-8e72-18f9e2c192ce의 직접 재개 지시를 받았다. 이 담당 세션은 01a17590-3167-7951-a8f8-b785e2f8c457, 연구 담당은 01a17590-6392-7eb2-b420-2a3af7e7926c다. 기존 미완료194 목적 안에서 준비를 계속한다.

대상은 최소 API·상태·무결성 계약과 검증 사례, 구현 단계·미결정이다. 공용 index와 연구 실행 경로를 수정하지 않는다. Spring 코드, DB migration, 서버·네트워크·CI/CD 적용, 배포는 이 문서의 실행 범위에 없다. 기존 [194 인계](../20261026_S15P31E109-194_spring_db_planning/body.md)와 [198 조율](../20261026_S15P31E109-198_coordination_v2/body.md)을 보존한다.

## 2. 정답 자료

사람 정답이나 모델 결과를 새로 생성하지 않았다. 현 S1 입력은 각 구간의 reviewed:true를 원본 review JSON에서 확인한 기존 구간만 허용한다. 영상·파일·작성자 단위 완료 표시로 대신하지 않는다. 같은 작성자의 후속 export는 supersedes 계보를 가지며 독립 참조로 중복 집계하지 않는 계약을 제안한다.

참조 식별에는 video OID, label_path, label SHA256, export/revision, author, segment identity와 start/end, reviewed 값을 함께 보존한다. author 미기록은 unknown이다. unchecked·모호한 자료는 exact OID·path·구간과 제외 이유를 연구 담당이 전달해야 한다. gap은 unknown이며 자동 negative로 바꾸지 않는다. 이 세션은 전체 입력 검수 여부를 독립 확인하지 않았다.

## 3. 방법과 비교 대상

원본 파일에 있는 관측, 연구 담당의 보고, 설계 제안을 별도로 기록한다. evidence.json은 읽은 바이트의 SHA256과 관측 범위를, contract_cases.json은 향후 검증 입력·기대 결과를 담는다. 후자는 실제 운영 장애 발생 기록이나 통과 결과가 아니다.

### 최소 개념과 상태 제안

| 개념 | 최소 식별·필드 | 상태와 조건 |
|---|---|---|
| run specification | spec hash, 코드 의존 snapshot/patch hash, 입력·참조·분할·설정 hash, schema_version | 불변 명세; 조건 변경은 새 명세와 run으로 기록 |
| method/candidate | method_id/version, policy hash, code identity, parent candidate·변경 가설, paper reference, schema_version metadata | 논문 주장·구현 해석·실측 결과를 별개 artifact로 연결; method마다 새 테이블을 만들지 않음 |
| job | job_id, run_id, actor, idempotency scope/key, revision | queued → running → succeeded/failed/cancelled; 재시도는 같은 명세의 새 attempt |
| attempt | attempt_id, job_id, ordinal, parent_attempt, worker, lease_epoch, lease_expires_at | running → succeeded/failed/expired/cancelled; 기존 terminal attempt는 재개로 덮어쓰지 않음 |
| capability/environment | requested capability, observed capability, executable·package·driver snapshot, actual backend, fallback reason | 환경 경로별 관측 보존; smoke PASS와 전체 pipeline PASS 분리 |
| resume relation | resume_from_attempt, checkpoint hash, 호환 코드·입력·target·정규화·환경, verified_scope | resume 요청 검증 후 새 attempt; 부적합하면 실행 전에 거절 |
| artifact | artifact_id, producer attempt/epoch, hash, bytes, kind, storage key | staged → verified → published; pointer 채택은 유효 epoch의 조건부 쓰기 |
| event/receipt | ingestion_event_id, source identity, producer, occurred_at/recorded_at, raw hash, kind | append-only; 정정은 supersedes 관계로 추가 |
| evaluation/promotion | 평가 정책·참조 revision·노출 기록, 결정 근거·권한 | 실행 성공·품질 적합·운영 채택·배포를 별개 기록 |

job의 failed는 자동 재시도 정책이 없거나 소진된 때 확정하는 안이다. retryable attempt 실패는 job을 queued로 되돌리고 다음 claim 때 새 attempt를 만든다. 상태 전이와 이전 attempt 종료·다음 epoch 발급을 한 DB 트랜잭션으로 묶는다. queued 취소는 즉시 terminal, running 취소는 취소 요청 사건과 lease 무효화를 먼저 기록한다. 실제 worker 종료 확인과 자원 사용 종료는 별도 관측한다. cancel 이후 결과는 감사 증거로 보존하지만 현재 성공으로 채택하지 않는다.

기존 [schema.sql](../../../db/schema.sql)의 pipeline_run은 video_id·vocabulary_id·completed_at 필수와 영상 단위 부모 FK를 가진다. 다중 영상 학습이나 queued 상태를 억지로 넣지 않는다. 완료 adapter는 대상 video별 결과, vocabulary 유무·의미 적합성을 먼저 검증하며, 부적합한 학습 결과는 새 job/artifact 영역에서만 보존한다.

### 최소 API 제안

| 요청 | 핵심 입력 | 응답·무결성 조건 |
|---|---|---|
| POST /api/jobs | actor scope의 Idempotency-Key, schema_version, immutable spec, spec hash | 최초 201; 같은 키·같은 canonical payload는 기존 job 반환; 다른 payload 409 |
| GET /api/jobs/{id} | 조회 권한 | job과 attempts·artifact 공개 상태, revision, last observation; unknown은 null+reason |
| POST /api/worker/claims | worker identity, capability, claim idempotency key | 처리 가능 job의 원자 claim; attempt+epoch+서버 lease 만료시각; 없음 204 |
| POST /api/attempts/{id}/heartbeat | worker identity, epoch, event identity | 만료 전 현재 epoch만 연장; stale/취소/만료는 409; DB 시각을 권위로 사용 |
| POST /api/attempts/{id}/artifacts | artifact manifest·hash·bytes, epoch | 서버가 영속 저장물의 실제 hash/bytes를 검증; 클라이언트 주장만으로 published 처리 안 함 |
| POST /api/attempts/{id}/complete | epoch, completion manifest, required artifacts | 현재 epoch·lease·공개 artifact 검증 후 조건부 성공; 동일 event 재전송은 기존 결과 |
| POST /api/attempts/{id}/fail | epoch, failure_stage/reason, retryability, evidence | attempt 종료; 모델 품질 미달과 실행 실패 구분; stale 실패도 원본 감사 수신 가능 |
| POST /api/jobs/{id}/cancel | actor, expected revision, reason | 경합은 조건부 갱신; 취소와 완료 중 DB에 먼저 유효 commit된 전이 기준 |
| POST /api/jobs/{id}/retries | actor, retry key, expected revision, optional checkpoint reference | terminal 이전 시도 보존; 명세 변경 거절; resume 호환성 검증 후 재등록 |
| POST /api/usage-receipts | source identity, raw payload/hash, semantics version, provenance | append-only 수신; source 중복과 수집 중복 구분; 정정은 별도 event |

위 URI·상태코드·권한은 계약 제안이다. 버전과 상세 인증·canonicalization은 미선정이다. 권한 없는 읽기/쓰기는 401/403, 형식·참조 검증 실패는 422, epoch·revision·idempotency 충돌은 409로 준비한다. 모든 오류는 error_code·request_id·reason·retryability를 가지며 비밀값을 반환하지 않는다. HTTP 재시도로 연산이 정확히 한 번 실행된다고 보장하지 않는다.

lease는 완료뿐 아니라 현재 checkpoint/result pointer와 공유 artifact namespace의 쓰기에도 적용한다. attempt별 불변 storage key를 쓰고, stale worker가 현재 pointer를 덮지 못하게 한다. 만료 후 heartbeat로 소생시키지 않으며 새 attempt·epoch를 발급한다. 동일 complete 재전송은 이미 성공한 attempt의 동일 manifest이면 기존 결과를 반환하고, 다른 manifest이면 409다.

## 4. 측정 방법

기존 SQL과 JSON 원본을 정적으로 읽고 파일 hash를 고정했다. 제한된 resume 원본 PASS를 재실행한 것이 아니다. 신규 연구 담당은 reviewed:true 재검증→기준선 FP/FN 진단→새 불변 run 비교 계획과 로컬 자원만 사용함을 직접 보고했다. 계획 수신을 신규 run 성공으로 세지 않는다.

향후 검증 층은 HTTP 계약, PostgreSQL 조건부 전이, 파일 게시와 DB commit 사이 장애, 실제 worker 복구로 나눈다. contract_cases.json의 각 사례에 관측 근거와 synthetic 여부·expected 결과·미실행 상태를 둔다. 평가 지표와 RTF를 이 준비 문서에서 새로 측정하지 않는다.

## 5. 결과

| 원본 | 직접 확인한 사실 | 계약에 주는 조건 | 반복 수 · 범위 |
|---|---|---|---|
| global_segments_v1/failure.json | source_snapshot 단계 Windows 경로 길이 실패, trial/evaluation 미완료, research_state active | attempt 실패와 연구 중단·품질 실패 분리 | 과거 파일 1개 정적 확인 |
| resume_guard_v2/failure.json | 동적 class의 sys.modules 누락으로 source introspection 실패 | 실행 준비 오류의 failure_stage와 next_run 연결 | 과거 파일 1개 정적 확인 |
| resume_guard_v3/interrupted/failure.json | durable checkpoint200 직후 의도된 중단 | checkpoint 존재는 완료가 아님 | 제어 중단 기록 1개 확인 |
| resume_guard_v3/result.json | state/optimizer/RNG/정규화/step/예측 동일, target/config 변경 거절 PASS | 호환성 hash와 verified_scope를 함께 저장 | synthetic128, 400steps, step200 제어 중단; 파일 관측만 |
| usage_correction.v3.json | 누적 snapshot, 첫 baseline 미상3개, provider receipt ID 없음, 별도 cache 의미 | 원본 수신과 정규화·귀속·금액을 분리 | 기록 CLI9회·3문맥; 원본 주장 범위 |
| 기존 model_call_usage SQL | cache≤input·reasoning≤output, measured/unavailable, UPDATE/DELETE 차단 | 의미 다른 raw를 직접 insert하지 않고 별도 raw/정규화 adapter 준비 | SQL 정적 검토, DB 적용 없음 |
| diagnostic_v1/failure.json·attempt_failed event | input_validation AssertionError, checkpoint 없음, restart-only | 실패 attempt 종료와 수정된 v2 명세 분리 | 신규 실패 원본 확인, 학습·예측 완료 아님 |
| diagnostic_v2/environment.json | ai_env Python3.10.20·torch2.10.0·CUDA13.0·RTX4050, FP32/TF32 off, 신규설치0 | 실제 interpreter와 backend별 capability 보존 | 환경 snapshot 1개; GPU 전체 파이프라인 검증과 별개 |
| diagnostic_v2/input_checks.json | 실제 media SHA 검증과 LFS pointer identity만 확인한 자료가 구분됨 | 원본 바이트 가용성과 cache replay 검증 범위 분리 | 원본 검사 결과 파일 관측; 직접 media 재해시 아님 |
| diagnostic_v2/external_failure_receipt.json | frozen_cuda_replay에서 native exit1, cuDNN symbol 오류, completion 없음 | Python 실패 영수증 유실과 중간 artifact를 성공으로 취급하지 않음 | 사후 영수증1개 확인, stderr/exit 재실행 없음 |
| diagnostic_v3 completion/process/cuda_replay | process exit0·diagnose COMPLETE·research_complete=false, cached16 예측시각 동일 | process/phase/research/promotion 상태와 검증 범위 분리 | 원본3개 관측; head-only, decode/encoder/IO/startup 제외 |

### 신규 진단의 입력 실패와 실행 환경

기본 Python CPU판이라는 첫 담당 보고 뒤, 기존 ai_env에서 CUDA 연산이 가능하다는 후속 보고가 왔다. 기본 환경 관측을 삭제하지 않고 executable별 capability·선택 환경과 actual backend를 구분한다. diagnostic_v2/environment.json에서 선택 환경을 직접 확인했다. 과거 RTX5060/Torch2.11과 현재 RTX4050/Torch2.10 결과를 같은 속도·복구 조건으로 취급하지 않는다. CUDA smoke PASS는 학습·decode·전체 pipeline 성공이 아니다.

diagnostic_v1은 input_validation에서 중단했다. 담당은16개 원본 중8개가 Git LFS pointer여서 media SHA assert가 실패했다고 보고했다. 원본 failure.json에는 AssertionError만 있으므로 LFS 원인·8개 수량은 담당 해석이며 v2 input_checks의 상태 분포와 대조한다. v1 실패를 지우지 않고 v2를 새 run으로 시작했다. 원본 v1 protocol의 parent_run은 null이며 이 준비 문서가 임의로 채우지 않는다. v1→v2 관계는 담당 보고와 후속 protocol을 별도 보존한다.

v2 input_checks의16개 중8개는 full_sha256_verified,8개는 lfs_pointer_identity_only_original_bytes_unavailable로 기록되어 있다. reviewed_segments 합계302는 생산자 검사 결과이며 이 세션의 독립 검수나 참조 경계 개수로 바꾸지 않는다.

v2는 cache-only head replay 범위다. original_oid와 pointer 파일 hash를 다른 필드에 보존하고, 원본 바이트 부재는 original_bytes_available=false와 이유를 기록하는 안이다. API가 실제 decode를 요구하면 해당 입력을 거절하고, 명시적으로 cache replay를 요구하면 cache hash·연결 근거를 검증한 범위만 허용한다. 이렇게 검증 정책과 검증 범위를 바꾼 실행은 동일 payload의 재시도로 취급하지 않고 새 spec hash를 부여한다. training checkpoint 없는 고정 가중치 replay는 restart-only이며 사용자 연구 재개와 checkpoint resume를 구분한다.

### native 종료와 부분 결과의 수신

v2는 input_checks·baseline_replay를 남긴 뒤 frozen_cuda_replay에서 exit1로 종료했다. external_failure_receipt는 stderr의 cudnnGetVersion symbol 오류, Python 예외 영수증 부재, completion_present=false를 사후 기록한다. 기록시각을 실제 오류 발생시각으로 소급하지 않는다. 이 영수증은 독립 process stderr 재수집이 아니라 생산자가 exec 관측으로 작성한 사후 근거라는 범위를 유지한다.

별도 computer_vision 환경에서 실행한 v3는 process_receipt exit0과 completion status COMPLETE/phase diagnose/research_complete=false를 남겼다. cuda_replay는 cached16 예측시각 동일과 max score error 3.5762786865234375e-7을 기록하며 decode·encoder·cache I/O·startup을 제외한다. 점수가 bit-exact라는 뜻이 아니며 전체 처리속도·학습 재개·연구 종료·모델 채택의 증거가 아니다. protocol은 supersedes_failed_run=diagnostic_v2다.

최소 계약에 process_exit_code, execution_status, phase_completion, research_state, adoption_state, completion_evidence_status를 분리한다. supervisor 종료는 worker lease 종료와 자동으로 같지 않다. exit0이어도 필수 완료 manifest가 없으면 incomplete_evidence로 남기며 성공을 추정하지 않는다. 외부 감시자가 native exit를 기록하지 못한 경우 unknown 후 lease 만료·조정 절차를 거친다. launch.py는 자식 종료 뒤 로그와 receipt를 쓰므로 supervisor 자체·OS가 먼저 죽는 경우의 영속 로그 보장은 아직 없다. 로컬 영수증의 존재를 파일/DB 복구 시험 통과로 확대하지 않는다.

### 보정 phase와 완료 fold 체크포인트

diagnostic의 frozen 결과 뒤 calibration_v1은 nms_s 인자 TypeError로 실패했다. 수정된 calibration_v2는 selection_protocol을 고정하고 이미 노출된 개발 자료의 observed-source LOGO6개·16조건을 비교했다. comparison_complete event의 ±3s F1은0.4962406이며 고정 Mobile0.5026455보다 개선되었다고 볼 근거가 없다는 담당 보고와 일치한다. 이 수치는 원본 결과 관측이며 이 세션의 성능 재실행이 아니다. 내부 보정과 독립 최종 평가는 별개다.

서비스에는 phase_kind=frozen_replay/calibration/training, parent artifact hash, selection_policy hash, exposure와 split version, fixed factors, candidate budget, actual result, promotion_allowed를 분리할 제안이다. 코드 adapter 오류는 failure_stage=compare로 보존하고 품질 점수로 만들지 않는다. 후보를 살펴본 뒤 바꾼 정책은 이전 frozen 평가를 덮어쓰지 않고 새 phase로 선언한다.

trained_v1 training_protocol은 sigma1/1.5 두 조건·seed193·fold당300steps·fit-only 정규화/선택·OOF 보고를 선언한다. 담당은 완료 fold별 checkpoint/score/receipt를 저장하고 STOP을 fold 사이에서만 확인한다고 보고했다. fold00 receipt와 training_protocol을 고정해 관측하며 전체 학습 완료나 실제 중단 시험으로 확대하지 않는다. checkpoint는 완료 fold의 산출물이며 RNG·optimizer·loader·현재 fold 복구가 검증되었다는 뜻이 아니다. 서비스는 checkpoint_kind=completed_fold, resume_capability=unverified, stop_granularity=between_folds, cancellation_requested/acknowledged를 구분할 필요가 있다. STOP 요청시각에 worker가 이미 멈췄다고 표시하지 않는다.

이후 trained_v1의 completion·process receipt·training_comparison_complete 및 verification.json을 추가 관측했다.12fold 실행 완료와 두 조건 모두 고정 Mobile보다 개선되지 않았다는 결과를 기록하되, 실행 완료·연구 결론 정리·승격 보류를 구분한다. verification PASS의 범위는 저장 예측 매칭·분할·checkpoint/score identity이며 실제 checkpoint 복구·새 decode 검증은 아니다. 이 세션은 그 검산을 재실행하지 않았다.

trained_v1/progress.json은00:45:17.928814Z의 RUNNING이며 completion은00:45:17.967064Z의 COMPLETE다. heartbeat 후 완료 갱신이 누락된 실제 사례다. 제안 조회는 동일 run/attempt의 인증된 terminal event·완료 manifest·revision을 검증한 뒤 terminal 상태를 우선하고 last_progress를 별도로 표시한다. 다른 attempt이거나 성공/실패 terminal 증거가 충돌하면 최신 파일시각만 보고 덮어쓰지 않고 reconciliation_required로 보존한다. 원본 progress를 수정하지 않는다.

### 근거에서 수락 증거까지

아래 source 식별자의 전체 경로·SHA256은 evidence.json의 같은 id에 있다. acceptance evidence의 미실행은 기대 결과를 아직 확인하지 않았다는 뜻이다.

| source artifact/hash 식별자 | observed failure | expected invariant | proposed test | acceptance evidence |
|---|---|---|---|---|
| E01·E02·E03 | source_snapshot·introspection·제어 중단 원본 | 단계별 attempt 종료와 연구 상태 분리 | C01·C05 | 원본 파일 확인; API/DB 미실행 |
| E04 | 실패 아님, 제한된 synthetic PASS | resume scope·코드/입력/target 호환성 고정 | C06 | 원본128/400/stop200 PASS; 서비스 복구 미실행 |
| E05·E06·E07 | raw 사용량과 기존 cache 제약의 의미 불일치 | 원본 보존·별도 정규화·정정 계보 | C09·C10·C11 | JSON/SQL 확인; 적재·청구 검증 미실행 |
| E08·E09 | 신규 input_validation 실패 | 입력 정책 변경은 새 명세; 실패 증거 보존 | C12 | failure/event 확인; API adapter 미실행 |
| E10·E11 | 원본 바이트 부재와 환경 경로 차이 | capability·가용성·실행/검증 범위 분리 | C13·C14 | environment/input_checks 관측; decode 미실행 |
| E16·E17·E18·E19·E20 | v2 native 종료, v3 제한된 완료 | exit·manifest·phase·연구 종료 분리, 사후 시각 보존 | C15·C16 | 원본 receipt와 cached replay 확인; API/DB 적용 미실행 |
| E22·E23·E24 | 보정 adapter 인자 오류와 내부 비교 완료 | frozen/calibration·selection/exposure 분리 | C17 | 실패·선택 정책·비교 event 관측; 독립 평가 아님 |
| E25·E26 | 실패 미관측, 완료 fold checkpoint와 STOP 경계 보고 | 저장물 종류·복구 범위·취소 확인시각 분리 | C18 | protocol/fold receipt 관측; 중단·복구 시험 없음 |
| E27·E28·E29·E30·E31 | 실행 완료 뒤 stale RUNNING progress | heartbeat·terminal·연구/승격 상태 분리 | C19 | 완료/종료/비교·검산 원본 관측; API 상태 조정 시험 없음 |
| source=null, reason=실제 사고 미관측 | lease 경쟁·게시/DB 장애는 미관측 | stale pointer 채택 금지·조건부 완료 | C04·C07·C08 | proposed_test만 있음; 통과 증거 없음 |

### 파일 게시와 DB commit 사이 실패

실제 이 장애가 발생했다는 원본은 아직 받지 못했다. 다음은 준비할 복구 계약이다. attempt별 임시 저장→hash/bytes 검증→불변 영속 key 게시→DB artifact 등록/완료 CAS 순서로 제안한다. 파일과 DB는 하나의 트랜잭션으로 다루지 않는다.

파일 게시 후 DB 실패면 job은 성공하지 않는다. attempt·manifest·hash로 재대조하고 같은 게시물을 재사용하며, reaper가 아직 기록되지 않은 파일을 즉시 지우지 않게 보존 유예·활성 attempt·보류 manifest를 검사한다. DB commit 후 응답 유실이면 같은 event로 재전송해 기존 성공을 조회한다. 반대로 파일 부재·hash 불일치면 성공 전이를 거절한다. 완료 후 저장물 소실은 과거 성공을 몰래 삭제하지 않고 artifact availability 사건과 가용성 저하를 별도 기록한다. 저장소 영속성과 보존 정책은 미합의다.

### 사용량 정정

usage_correction.v3의 첫 문맥 두 번째 snapshot raw input39549/cache40661은 기존 SQL cache≤input 제약에 그대로 맞지 않는다. raw 의미에서 input은 uncached, cache read는 별도라는 로컬 adapter 계약이 기록되어 있다. 이 수치를 절삭하거나 input 의미를 바꿔 기존 행에 넣지 않는다. provider total48636과 processed89297도 별개이며 후자는 청구 토큰으로 확정하지 않는다.

첫 baseline unknown은 첫 호출량으로 귀속하지 않는다. 관측 snapshot 간 delta도 한 호출에 대응한다고 확정하지 않는다. 기존244220은 누적 snapshot 합산이라는 정정 대상이고, v3 최신 문맥 합계224966도 실제 지출액이나 호출별 비용이 아니다. 정규화 상태는 local_adapter_contract_verified_not_provider_billing_verified다.

원본 identity와 ingestion identity를 나누고 provider ID가 없으면 임의 전역 중복 제거를 하지 않는다. 같은 hash의 서로 다른 독립 호출은 둘 다 보존한다. 정정은 원본 hash·정규화기 버전·supersedes·정정 이유와 시각을 가진 추가 기록이며 원본 UPDATE/DELETE를 하지 않는다. model_call_usage의 기존 두 상태만으로 ambiguous를 표현하지 않고 raw 영역에서 ambiguity와 null 이유를 보존한다. 조회용 유효 정정 선택은 범위·계보·순환·동시 정정 충돌 검증 뒤 확정해야 한다.

## 6. 무엇을 놓쳤나 (사례)

| 사례 | 원인 분류 | 사실·제안 구분과 대응 |
|---|---|---|
| source snapshot 준비 실패가 모델 실패로 집계됨 | 기타 | 실제 source_snapshot 실패 원본 있음; evaluation 미실행을 품질0점으로 바꾸지 않음 |
| checkpoint200만 보고 성공 처리 | 기타 | 실제 제어 중단 원본 있음; 완료 영수증·manifest·유효 epoch가 필요하다는 제안 |
| synthetic resume를 OS/전체 회차 복구로 확대 | 기타 | 원본 scope에서 명시 제외; 실제 worker crash·실영상 loader 시험은 미실행 |
| cache가 input보다 큰 원문 직접 적재 | 기타 | 실제 snapshot 있음; raw 의미와 SQL 제약의 adapter 필요 |
| lease 교체 후 늦은 complete | 기타 | 실제 사고 증거 없음; 검증 시나리오 C04로 준비 |
| 파일 게시 뒤 DB 장애 | 기타 | 실제 사고 증거 없음; 검증 시나리오 C07로 준비 |
| 중간 baseline 파일이 있으나 native 종료 | 기타 | v2 실제 종료1·completion 없음; process/phase 상태와 부분 artifact 분리 |
| CUDA 연산 smoke 통과 뒤 cuDNN 실패 | 기타 | v2 실제 사례; capability는 연산·모델·환경별 검증 범위를 보존 |
| 완료 후 progress RUNNING 잔존 | 기타 | trained_v1 실제 사례; terminal 증거의 run/attempt·무결성을 검증하고 heartbeat 별도 표시 |

## 7. 다음 단계에 주는 것 (제안)

| 단계 | 만들 결과 | 검증과 착수 조건 |
|---|---|---|
| A 계약 합의 | service path, Java/Spring·빌드·DB 접근·인증, 상태/URI·canonical payload 규칙 | 조율·사용자 결정; 구현은 후속 실제 Task |
| B 최소 기동 | /api/healthz, 내부8000, 설정·오류 경계 | 로컬 기동/잘못된 설정/비밀값 비노출; 아직 미실행 |
| C 제어 DB | job/attempt·원자 claim·epoch·revision·append-only event | 빈 로컬 테스트 DB에서 동시 claim·stale complete·취소 경쟁 검증; 운영 DB 변경 제외 |
| D artifact/usage adapter | 불변 저장·manifest 대조, raw receipt·정정 계보 | 파일/DB 사이 fault injection, 중복 수신·hash 충돌 의미·정정 충돌; 아직 미실행 |
| E 연구 연결 | 실제 run 사건→계약 fixtures와 adapter 매핑 | 실행·품질·채택 분리, reviewed 구간·참조/코드 hash 확인 |
| F 코드 읽기·인계 | 실제 Task의 /read/ 자료·실행 명령·검증·한계 | 실제 소스 hash/줄·호출·입출력 설명 후 사용자 후속 MR 지시 대기 |

연구팀 요구: 새 run/attempt·선행 실패·resume 관계, event 시각과 source identity, checkpoint/manifest hash·bytes·검증 범위, 사용량 raw 및 정정 관계, 검수 제외 목록의 OID·label path, 중단/재개 정책을 전달해 달라고 요청했다. 없는 식별자·시각은 null+reason으로 둔다.

미결정: job 재시도 한도/백오프·lease TTL·heartbeat 간격·취소 grace, actor/worker 인증·권한, 저장소·게시 원자성·보존 유예·정합 복구 담당, API version·canonicalization, usage 정규화 모델·복수 정정 선택, 기존 vocabulary 없는 학습 adapter, 입력/평가 봉인 검증, CI/CD·배포 방식. 임의로 값을 정하지 않았다. 네트워크·CI/CD는 진미리의 담당 경계를 유지하고 직접 메시지를 보내지 않았다.

### 현재 준비 범위와 후속 관찰

현재 준비 checkpoint는 원본31개·계약 검증 사례19개·관측 event9개다. 이후 사용자가 승인한 논문 원문 탐색·새 방법론·소규모 실험 지속은 후속 관찰로 구분한다. 현재 checkpoint의 실측 결과나 검증 범위를 소급해 늘리지 않는다. method metadata에는 입력/출력 artifact 규격, 요청/실제 method·policy·code identity, candidate parent와 근거·반증조건, paper claim의 원문 위치·읽은 범위, 구현상 차이, 실측 run·환경·평가 policy를 연결한다. 필요한 가변 조건은 schema_version이 있는 metadata와 artifact로 보존한다.

논문별 옵션 추가만으로 DB migration을 제안하지 않는다. 새로운 무결성·권한·상태 제약이나 반복 조회가 기존 metadata/artifact 모델로 표현되지 않는 실제 사례가 생길 때만 영향 경로·원본 근거·대안과 질문을 조율에 올린다. 새 실제 실패·계약 변경·독립 검증·준비 범위 완료가 있을 때 갱신하며 반복 상태 보고마다 문서/Jira를 바꾸지 않는다. stale progress 관측시각과 완료 근거를 통한 판정시각도 별도로 보존한다. 유료 자원·서버/DB 적용 권한은 추가되지 않았다.

## 8. 한계

설계와 기대 결과를 실제 API/DB 구현·복구 성공으로 표시하지 않는다. 기존 PASS 파일은 원본 생산자의 제한된 시험 결과이며 이 세션의 재실행 검증이 아니다. lease 경합·게시/DB 실패·실제 서버 crash의 증거는 아직 없다. 신규 연구가 실제 어떤 구간을 썼는지는 연구팀의 manifest·검수 검사 결과 수신 후 추가해야 한다.

기준 HEAD 이후 다른 작업의 미커밋 변경이 있으므로 실행/자료 identity는 evidence.json의 실제 바이트 hash로 판단한다. 모든 이번 산출물은 로컬 미커밋·원격 미공유다. 기존194 인계의 원격 공유 이력과 혼동하지 않는다. 원본 전체와 hash를 읽을 수 있어도 사람 검수·운영 복구를 증명하지 않는다.

문서 검사는 v2.1 오류0·경고0 및 공용 P HTML 생성을 실행했다. iab 생성과 빈 browser inventory의 초기 실패 후, 조율 담당이 지정한 기존 Playwright·headless Edge로 검수했다. 첫 시도는 shell stdin의 한글 locator 인코딩으로 timeout했으며 DOM selector로 고쳐 재검증했다. 1440×1000·390×844에서 Pretendard·2단/1단·문서 가로 넘침 없음, 도식 내부 가로 스크롤, 정지/다음/이전, reduced motion 정지, print 컨트롤 숨김·선 애니메이션 없음, console/pageerror0을 확인했다. 캡처를 육안 확인해 제목·도식·본문 텍스트 배치를 점검했다. 전체 긴 본문의 모든 줄과 실제 프린터 출력까지 검사한 것은 아니다. browser_validation.json과 preview 파일을 연결한다.

## 9. 재현

저장소 루트에서 다음 문서 검사를 실행한다. 이는 성능·서버 시험이 아니다.

```sh
node tools/reports/md_report/check.js docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/body.md --strict
node tools/reports/md_report/build.js docs/handoffs/20261026_S15P31E109-194_spring_db_contracts/body.md --html
```

| 항목 | 값 |
|---|---|
| 원본 위치·해시 | evidence.json; 원본을 수정하지 않고 상대 경로·바이트 SHA256·관측시각 기록 |
| 검증 사례 | contract_cases.json; 모두 구현 전 기대 결과이며 passed가 아님 |
| 관측 event | observation_events.jsonl; 원본·보고·제안을 구분하고 unknown을 보존 |
| 생성 결과 | body.html, flow.svg; 공용 P·내장 Pretendard |
| 검증 기록 | validation.json; 실제 실행 후 작성, 미실행 항목 별도 표시 |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 전용 계약 준비 원고 작성 | 조율198 재개 지시, 기존194 준비 범위 유지 | 새 실행/성능 측정 없음; 제한된 원본 관측과 제안 분리 |
| 2026-10-26 | 세션 연결 상태 | 첫 axMap bridge 시도는 ENOENT였으나 이후 codex_tui 직접 도구 노출·메시지 전송 성공 | 연결 실패 이력은 Jira에 보존, 전달 성공을 소급하지 않음 |
| 2026-10-26 | 신규 run 관측 확장 | diagnostic v1/v2 실패→v3 제한된 완료, calibration 실패/비교, trained 완료·stale heartbeat·검산 원본 추가 | 실행 성공과 품질 개선·연구 종료·복구 검증을 분리 |
| 2026-10-26 | 후속 관찰 경계·method metadata 보완 | 조율이 새 논문 기반 방법 탐색 지속을 전달 | 현재31원본/19사례 checkpoint 유지, 새 실행·운영 적용 완료 주장 없음 |
