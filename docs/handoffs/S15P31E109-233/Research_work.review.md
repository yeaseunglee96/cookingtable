## 관련 작업

- Jira: S15P31E109-233 · ordinary Task, InProgress, 5SP · 장효준
- 대표 Story S15P31E109-29 / Parent Epic S15P31E109-1. Task232는 OPS 소비 UI의 별도 작업이다.

## 변경 내용

같은 저장 예측·정답·평가기·오차의 F1도 기존 전역 비교 gate만으로는 방법 변화와 평가 불변조건을 구분할 수 없었다. 새 선택적 metric_comparisons는 boundary_f1_3s의 8개 불변조건과 4개 처치 축을 분리한다. 기존 전역 false, group/run/config identity와 fingerprint는 유지한다. provider 미상은 추론 재현 한계이며 저장 품질 비교를 차단하지 않는다. 공통 정답·정규화 규칙을 사용하며 예측 개수는 같을 필요가 없다.

## 소스 읽기 순서

- 실제 reader: http://127.0.0.1:8766/read/S15P31E109-233
- source commit a770d06c80de61f78bd3cadf2e1dd59b662b0717 · clean pinned seven-source digest56b9a9bc409ae65016de2f430417855a33ac60c6b1a0a5f3c426d41257829c86. HTTP200/7 raw SHA/ranges 실제 검증. reader-http.json 참고.
- ResearchDto.Observation/validate → MetricComparisons.validate/verdict/bindExisting → ResearchRegistry.ingest/observation → V6 → MetricComparisonIntegrationTest → exact producer fixture → CONTRACT.md.
- target `fix/S15P31E109-229-public-worker-identity`; source a770은 그2396349 위의233 delta다.
- 실제 로컬 composite7a7bc71bec43fa878410007411d852414da25734는 별도226+228+229+233. MR에226의 sibling change를 섞지 않았다. 기존 MR228→229→233 순서와226 sibling 의존을 보존한다.

## 파이프라인과 입출력 근거

```mermaid
flowchart LR
 A[Owner snapshot and stable source keys] --> B[Closed typed DTO and eight invariant gate]
 B --> C[Existing campaign/run/value/source validation]
 C --> D[Atomic observation plus additive V6 metadata]
 D --> E[Owner and OPS GET validated metric verdict]
 E --> F[Eligible right minus left or null]
```

GitLab 서버 Mermaid 렌더는 인증된 실제 화면으로 확인하지 못했다. 안전한 flow.svg와 reader를 대안으로 제공한다. SVG는 외부 참조·스크립트가 없고 Pretendard/data-step/data-label/flow-line을 사용한다.

| 단계·함수 | 실제 입력·범위 | 실제 출력·근거 | 시간·한계 |
|---|---|---|---|
| DTO/validate | 생산자065942의4개 저장 run·6쌍, INPUT15 | 별도 GET16; 추가 output 필드/unknown nested 거부 | 개별 DTO latency 미측정 |
| bindExisting/ingest | campaign source STRING keys, 동일 value/unit/source | 기존 identity 참조만, 오류 시 원자 rollback | 모델·worker 호출0 |
| V5→V6 | 기존 요청 및4개 research run/event | 행·payload 보존, 이전 idempotency replay | 격리 PostgreSQL16.13 |
| 격리 HTTP/recovery | exact6 + unknown axes/treatment/provider null + 소유권 | 4/0/0/0,21.66s | 전체 테스트 wall, 추론 시간 아님 |
| composite 회귀 | 동일4 +226의2 +229의1 | 4/18.84s +2/12.12s +1/11.28s, 모두0fail/error/skip | 겹치는4를 새 독립4로 합산하지 않음 |
| 실제 로컬 rollout | idle native35/v11 current DB | 기존25tables/201files exact, V6만 추가; same PG | 8000 API JVM만 교체 |
| owner/OPS GET | 같은 native35/request/pub/media |11585/914 bytes SHA 보존,Bob404,worker0 | 새 실험·grant·revoke 없음 |

## 완료 조건과 확인 결과

- typed INPUT15/GET16, source STRING keys,8 invariant/treatment 분리, 기존 값/source/owner 확인 구현.
- unknown은0이 아니며 gate false/null delta. 잘못된 eligible assertion은422. 기존 전역 gate/identity 불변.
- legacy canonical hash + null/absent replay, V5 migration·연구 이력·동일 DB 재기동과 HTTP 보안 검증 PASS.
- 실제 local8000 적용 및 기존 데이터/파일/native35 보존 GET PASS; runtime-evidence.json.
- 생산자 sole POST200/replayedfalse(새 observationddc84531) 및 서비스 독립 owner/OPS GET·읽기전용SQL PASS:6쌍 metric-only eligible,GET16/delta exact,11groups22records/정규화13groups24keys unchanged. 기존22개 run 객체 전체(원시 usage 포함)·identity/method/config/fingerprint·상태 보존.22 reported events 추가/0 state transitions;D2event3→4는 반복보고. actual-quality-adoption.json. OPS의 actual-adapter-checks.json(6쌍/legacy false/기존22records exact)과 실제 데스크톱·모바일 좌측/우측 delta 캡처를 서비스가 읽기 전용으로 확인했습니다. ops-independent-visual.json의 PNG 해시·관측 범위를 참고합니다. OPS 전체 Task232 완료나 콘솔 검증을 대신 주장하지 않습니다.

## 결과 범위와 남은 일

서비스는 typed hash/value/reference 검증을 수행한다. 이 작업은 저장 예측의 점수를 다시 계산한 모델 실험이 아니다. 생산자26개 offline schema 검사와 서비스 검증은 별도다. 개발 노출 개인 사람 정답19/±3초 경계 F1이며 AI 예측은 미검수, semantic recipe/ingredient accuracy·인과 우월·독립 일반화 주장이 아니다. latency/cost/resource/confidence gates와 unknown provider/usage/hardware는 확대하지 않는다. 새 모델/실험/job은0.

## Jira 완료 연동

서비스 Task233 범위 최종 MR. 기존 Epic/Story/다른 Task 자동 종료 없음. 승인되지 않은 merge를 수행하지 않으며, 병합 전 Jira InProgress 유지. 사용자 승인된 commit/push/MR 범위만 수행하며 merge/EC2/CI/network/배포는 수행하지 않는다.

[안전한 SVG 도식](https://lab.ssafy.com/s15-final/S15P31E109/-/raw/a770d06c80de61f78bd3cadf2e1dd59b662b0717/docs/handoffs/S15P31E109-233/flow.svg) · [검증된 reader](http://127.0.0.1:8766/read/S15P31E109-233)

검증 한계 정정: 첫 read-only verifier가 모든 cost 객체를 null로 잘못 가정해 멈췄습니다. 기존 reported usage 객체는 보존돼야 합니다. 이 verifier 가정을 제거한 뒤 pre-rollout v11의22개 run 객체 전체가 현재 GET과 정확히 같음을 확인했습니다. 서비스 수정·추가 POST·모델/job·test/build 재실행은 없었습니다. 원시 usage 필드가 있다는 사실은 비용/지연 delta의 비교 가능성을 뜻하지 않습니다.

Closes S15P31E109-233
