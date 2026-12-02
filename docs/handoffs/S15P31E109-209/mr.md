## 관련 작업

- Jira S15P31E109-209, 일반 Task; Epic1/Story29 참조. 중간 반영, 완료 대상 없음.
- Target master. 선행 baseline MR110 → media MR112 → research MR113 → storage MR114 순서입니다. merge·배포 없음.

## 문제와 변경 전후 동작

로컬 DB 기반 요청의 owner·멱등성·revision·attempt lease·artifact 게시 경계를 구현합니다. 동일 owner/key/payload는 같은 request, 다른 payload는409입니다. 현재 attempt/epoch/worker/DB-clock lease만 변경하며 exact bytes/SHA와 durable publication 뒤에만 succeeded가 됩니다. B2C에는 안전한 owner projection을 제공합니다.

이 MR은 fixture reference만 받는 최초209 baseline입니다. 본인 과거 적용 패치를 읽기 전용으로 복구해 원래 reader7개 source hash와 모두 일치함을 확인했습니다. 후속 media 전체를209로 포함하지 않았으며 현재8000 live media 서비스와 구분합니다.

## 파일·함수 읽기 순서

1. Api.create/status/result: owner와 Idempotency-Key.
2. Requests.create/status: DB row/revision, cross-owner404.
3. Requests.claim/fence/heartbeat: attempt/epoch/lease.
4. ArtifactStore.stage/publish/read: CREATE_NEW/fsync/atomic move/hash.
5. Requests.stage/complete/fail/retry/cancel: 게시·취소·재시도 경합.
6. V1__request_lifecycle.sql와 LocalSecurity: schema 제약과 fixture 역할.
7. ServiceIntegrationTest: 실제 isolated PG·HTTP 증거.

Reader: http://127.0.0.1:8766/read/S15P31E109-209

Source commit54665d7dceaedceeb1d49c357da632f62a502ac9,7source digest51e52d4973e28de8ce8108adbc3ec5be2b2f579c3a7f40e75af97099782c1d30. Source는 committed/frozen이며 후속 handoff metadata와 구분합니다.

## 파이프라인

```mermaid
flowchart LR
 A[Owner fixture request] --> B[Idempotent DB row]
 B --> C[Attempt epoch and lease]
 C --> D[Exact staged bytes and hash]
 D --> E[Fenced durable publication]
 E --> F[Safe owner result]
```

GitLab Mermaid 실제 렌더는 인증 경계에서 미확인입니다. 안전한 정적 [SVG](flow.svg)와 reader를 제공합니다.

## 실제 입출력·검증·한계

| 단계 | 입력 → 출력 | 근거·시간 범위 |
|---|---|---|
| 복구 | 최초209 패치 → original source | 원래7개 pinned SHA 모두 일치 |
| build/test | 복구 branch → package +15test PASS | 실제 isolated PG·HTTP,0failure/error/skip,25.82s 전체 wall |
| owner/lease/경합 | 실제 HTTP·DB → replay/conflict/fence | ServiceIntegrationTest; model 호출 아님 |
| reader | committed source →7개 고정 source | HTTP200/hash·줄 범위 확인 |

전체 테스트 wall은 요청 latency가 아닙니다. Synthetic identity와 fixture byte artifact이며 실제 media/recipe/model/GPU 성과가 아닙니다. production auth/storage/network/CI/EC2는 구현하지 않았습니다. 기존 연구/label DB를 덮어쓰거나 삭제하지 않았습니다.

Task210 media/worker, Task214 연구 registry, Task218 복구는 별도 delta입니다. 전체 프로젝트 완료가 아닙니다. 최초 MR 원고의 한글 byte 손실을 UTF-8로 바로잡았으며 source/pins/test는 변경하지 않았습니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음
- source-pinned reader 뒤 selective commit/push/MR은 최신 사용자 명시 승인. merge·EC2·배포·CI변경 미승인.
