## 관련 작업

- Jira S15P31E109-223, 일반 Task,3SP, 본인 담당; Epic1/Story29/Task221 참조.
- Target feat/S15P31E109-221-customer-draft(MR118), 추가 permission control delta. 중간 반영, 완료 대상 없음.

## 문제와 변경 전후 동작

기존 owner grant는15분 만료까지 기다려야 했습니다. 고객의 명시적 revoke-all action으로 현재 요청의 향후 publication 권한을 차단하고, DB-clock 감사 이력/안전한 replay를 제공합니다. 이미 공개된 내용이나 media/model 처리를 철회·삭제·중지했다고 표현하지 않습니다.

## 파일·함수 읽기 순서

1. CustomerDraftApi.revoke/CustomerDraftDto.Revoke: CUSTOMER 역할과 closed{} body.
2. CustomerDrafts.revoke/revocationReply: 실제 owner, shared transaction lock, active grants, immutable audit/replay.
3. V5__draft_authorization_revocation_audit.sql: 추가 이력 테이블, 기존 데이터 보존.
4. Api.capabilities: 별도 implemented capability gate.
5. GrantRevocationIntegrationTest: 권한·동시 publisher·재동의·기존 content·복구.
6. GRANT_REVOCATION_API.md: future-only 의미/4096 bound/실제 검증 한계.

Reader: http://127.0.0.1:8766/read/S15P31E109-223

## 파이프라인

```mermaid
flowchart LR
 A[Explicit owner revoke] --> L[Owner request and shared DB lock]
 L --> R[Revoke current active grants]
 R --> E[Append V5 audit and stable receipt]
 E --> F[Later publisher permission410]
 E --> P[Existing publication and media unchanged]
```

실제 GitLab Mermaid renderer는 인증 경계에서 미확인입니다. 안전한 [SVG](flow.svg)와 reader를 제공합니다.

## 단계별 입출력·실측 근거

| 단계 | 입력→출력 | 실제 근거·시간 scope |
|---|---|---|
| owner control | active grants→revoke receipt/not_bound | 실제 PG·HTTP owner/other404/wrongrole403 |
| replay | old key +new consent→old receipt/newgrant유지 | 자동 동의 철회/갱신 없음 |
| concurrency | simultaneous publisher/revoke→serial result | publish200 또는410, 그 뒤 publisher410; 기존 document유지 |
| recovery | audit/publication→same DB restart | byte-identical owner result와 audit/replay 보존 |
| focused suite |4test→0failure/error/skip |19.24s 전체 wall, 개별 처리 latency/SLA 아님 |
| actual rollout | samePG/root→V5/새captrue |23oldtable/43file hashes/start 동일, readiness mutation0 |

## 완료 조건과 확인 결과

- [x] explicit owner permission control/audit/idempotency/기존 content 보존.
- [x] 실제 격리 PG/HTTP4개 집중 검증과 package.
- [x] 현재8000 V5 기동, 기존 데이터·worker pin 보존.
- [x] B2C225 독립 실제 aa770 명시적 새 grant→revoke1회/count1→not_bound/Bob404/기존 mediaSHA 보존을 확인했습니다. 별도 no-op/count0와 same-key replay/BobPOST404 증거도 소유자가 추가했으며 native35 grant는 건드리지 않았습니다.

## 범위·한계

이미 공개된 content 철회가 아니라 future-publications-only입니다. Same-key replay는 나중에 발급된 새 grant를 자동 철회하지 않습니다. No-op/count0은 이력으로 남으며 owner GET이 현재 권한 상태를 판정합니다. Prototype audit4096 capacity413은 mutation 전 실패이고 성공으로 표시하지 않습니다. Synthetic label fixtures는 실제 AI publication/model timing이 아닙니다.

Task221 source6개는 고정 Git blob snapshot으로 보존한 뒤 동일 isolated worktree에서 별도223 branch를 사용했습니다. 원본/다른 세션 코드를 옮기거나 덮어쓰지 않았고, 새 모델·media job·EC2·CI·merge·배포는 없습니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음


후속 실제 owner UI 검증은 기존4s aa770 control이며 별도 native35 공개 요청을 재사용하지 않았습니다. 동의/철회 audit와 공개본은 안전 경계의226/228 전환에서 전체 row/file hash와 함께 보존됐습니다. Future-only 의미를 유지하며 이미 공개한 native35 label 철회를 주장하지 않습니다.
