## 관련 작업

- Jira: S15P31E109-214, 일반 Task,8SP, 본인 담당; Epic1/Story29 참조.
- 중간 반영. 선행 MR112(Task210) branch를 target으로 하여 연구 레지스트리 delta만 검토합니다. MR110 → MR112 → 이 MR 순서이며 merge는 실행하지 않습니다.

## 변경 내용

연구 보고서가 세션별 JSON에만 있어 가설·조건·버전·사용량·상태 이력과 대시보드의 출처 시각을 DB에서 일관되게 읽을 수 없었습니다. V3 additive migration과 RESEARCH owner API를 추가하고 승인된 실제 관측2건을 등록했습니다. OPS는 별도 GET projection에서2그룹/5run을 읽습니다. 누락값은 null, 비교 불충분은 false이며 요청 모델을 실제 provider 모델로 바꾸지 않습니다.

107초 contextual AI draft는 owner-scoped 별도 version DTO입니다. 기존 CUSTOMER media60초 finalize 제한을 실제107초 생성 영상으로 검증했고, 이 메타데이터 API가 worker/recipe/model 호출을 시작하지 않습니다.

## 파일·함수 읽기 순서

1. `ResearchApi.read/ingest/observe`: bounded request, 역할별 route.
2. `ResearchDto.validate/eligible/privacy`: 닫힌 필드, source clock/hash, unknown/private 거부, null/누적 사용량, AI draft 범위.
3. `V3__research_registry.sql`: 기존 테이블을 바꾸지 않는13개 추가 테이블.
4. `ResearchRegistry.ingest/storeGroup`: owner/idempotency/단일 transaction, 조건 변경409 rollback, normalized evidence/events.
5. `ResearchRegistry.observation/draft/feedback`: safe OPS projection, owner-only version/feedback.
6. `LocalSecurity.localFixture`: RESEARCH/CUSTOMER/WORKER/OPS 경계; 기존 exact origin 유지.
7. `import_research_observation.py`: owner만 실행, body.observation만 전달, loopback/redirect 제한.
8. `ResearchIntegrationTest`: 실제 DB/HTTP/ffmpeg와 additive recovery.

Reader: http://127.0.0.1:8766/read/S15P31E109-214 (source-pinned snapshot; 실행 기능 없음).

## 파이프라인

```mermaid
flowchart LR
  A[Approved model observation] --> B[Owner RESEARCH CLI]
  B --> C[Closed DTO and size/privacy validation]
  C --> D[Owner idempotency transaction]
  D --> E[(Additive V3 campaign/run/evidence)]
  E --> F[OPS safe GET projection]
  F --> G[Dashboard values and honest nulls]
  D --> H[Separate owner AI-draft revisions]
```

실제 GitLab Mermaid renderer는 현 인증 경계에서 확인하지 못했습니다. 지원 여부를 단정하지 않으며 안전한 정적 [SVG](flow.svg)와 reader를 함께 제공합니다.

## 입출력 단계별 실제 근거

| 단계 | 입력 → 출력 | 실제 근거 / 시간 범위 |
|---|---|---|
| 승인 보고서 import | 모델 observation v1/v2 → campaign1/observation2 | 실제 HTTP200; 저장/모델 재실행 시간은 별도 미측정 |
| schema 경계 | private/unknown/duplicate/oversize → 400/422/413 |6개 focused integration tests19.57s 전체 wall; 각 단계 벤치마크 아님 |
| migration | V2 seeded row → V3 + 동일 row | 격리 PostgreSQL upgrade/recovery PASS; 실제 전용DB V3 적용0.134s(Flyway 로그) |
| media 범위 보존 | 실제 생성107s MP4 → finalize422 | ffmpeg 실제 생성/HTTP; 연구 draft107s metadata와 분리 |
| live rollout | 기존5table/41files → 동일 SHA |39request/30attempt/15artifact/18operation/26input 전체행 hash 동일, PG 재시작 없음 |
| 운영 조회 | DB 관측 → OPS GET200/2group5run | actual-integration.json/actual-ops-response.json; source/producer/received/query clocks 분리 |

## 완료 조건과 확인 결과

- [x] 추가 migration, owner/read-only 역할, idempotency, typed provenance/usage/status/events/evidence, 별도 draft/feedback 구현.
- [x] 실제 격리 DB·HTTP·107s 제한·역할·source privacy·recovery6/0/0, package 성공.
- [x] 현재 서비스에 동일DB/root를 보존하여 실제 승인 관측 등록, GET/교차소유권 검증.
- [ ] OPS 독립 실제 API 화면 증거와 후속 모델 새 관측 계약은 연동 중. 완료 연동 키워드를 넣지 않습니다.

## 결과 범위와 남은 일

- 결과 성격: 실제 로컬 서비스/DB 실행. 연구 내용은 producer-reported, AI 초안은 비사람검수·독립품질평가 없음.
- 서비스는 모델 품질·receipt 진위를 독립 검증하지 않습니다. local quota16campaign/32snapshot 등은 장기 무제한 ingest 아키텍처가 아닙니다. 상세 조건은 RESEARCH_API.md.
- 품질/latency/cost 동일조건 delta는 현재 없음. 불충분한 그룹은 comparison_eligible=false. 누적 CLI counter를 새 usage로 합산하지 않음.
- 초기 Jackson3 compile mismatch는 수정했고 이후 package/test가 통과했습니다. 테스트 재실행을 독립 모델 성과로 세지 않습니다.
- live media worker는 기존 code pins/한도 유지; 새 모델 호출·EC2·CI변경·merge·배포 없음. 연구/label DB 및 기존 실험은 변경하지 않았습니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음
