## 관련 작업

- Jira S15P31E109-221, 일반 Task,5SP, 본인 담당; Epic1/Story29/Task217 참조.
- Target feat/S15P31E109-218-artifact-recovery(MR114). 선행209→210→214→218 이후 CUSTOMER publication service delta. 중간 반영, 완료 대상 없음.

## 문제와 변경 전후 동작

Internal RESEARCH draft 저장만으로는 고객이 그 초안을 볼 권한이 없습니다. 고객이 실제 소유한 succeeded media request/input에 대해 명시적인15분 publication grant를 발급하고, 별도 RESEARCH publisher가 동일 source/권한/native artifact SHA/import revision/complete coverage/CAS revision을 검증해 안전한 public projection을 게시합니다. Read나 upload는 자동 권한·모델 호출을 만들지 않습니다. 다른 소유자는404이며107s 연구 metadata는60s media 한도를 우회하지 않습니다.

## 파일·함수 읽기 순서

1. CustomerDraftApi.read/authorize/publish/get: bounded closed POST와 역할별 route.
2. CustomerDraftDto.validate/nativeSchema: 명시적 native v1 adapter·trust·coverage·public allowlist.
3. CustomerDrafts.authorize/source: 실제 DB owner/input/source 검증, grant/replay/expiry.
4. CustomerDrafts.publish: research owner+grant+source/revision, 최종 DB-clock fence, atomic canonical document/CAS.
5. CustomerDrafts.read: 원본 public bytes의 hash/domain/privacy/canonical 검증, 누락 필드 기본값 우회 차단.
6. V4__owner_contextual_draft_publication.sql: 기존 행을 바꾸지 않는3개 추가 테이블.
7. CustomerDraftIntegrationTest와 CUSTOMER_DRAFT_API.md: 실제 DB/HTTP/격리 fixture/한계.

Reader: http://127.0.0.1:8766/read/S15P31E109-221

## 파이프라인

```mermaid
flowchart LR
 A[Owned succeeded media request] --> G[Explicit CUSTOMER grant]
 G --> P[Authorized RESEARCH publisher]
 N[Immutable native v1 import] --> P
 P --> V[Owner source revision and complete coverage]
 V --> D[Canonical PG document and atomic CAS]
 D --> C[Owner GET exact bytes]
 D --> X[Other owner404 / invalid content unavailable]
```

GitLab Mermaid 실제 렌더는 현 인증 경계에서 미확인입니다. 안전한 [SVG](flow.svg)와 reader를 함께 제공합니다.

## 입출력 단계별 실측 근거

| 단계 | 실제 입력→출력 | 근거·시간 범위 |
|---|---|---|
| owner source | 실제 ffmpeg media/upload/finalize→owned request | 격리HTTP·PG, labels/worker timing은 synthetic fixture이며 AI성과 아님 |
| grant | 실제CUSTOMER owner+source→15min permission/replay | samehash otherowner 차단, source/key conflict; DB-clock expiry, 처리 latency 별도 미측정 |
| publisher | typed native pointer+grant→canonical projection | exactSHA/bytes/원래 label보존, partial/eventv2/107 mismatch 거부 |
| race/privacy |4concurrent CAS→1success3conflicts; corrupt raw bytes→unavailable | unknown private field+누락 trust flag의 SHA 재계산도 차단 |
| migration/recovery | V3 seed→V4/newtables +same row; app reboot→same public bytes | 집중7/0/0,20.64s 전체 wall, 개별 처리 SLA 아님 |
| actual runtime | sameDB/root→captrue, ownerGET200/Bob404 |20oldtable/43file hash/PGstart 보존, no grant/model/worker created by readiness |

## 완료 조건과 확인 결과

- [x] owner grant·publisher lineage/CAS·별도 public DTO·V4 추가 migration·고정 한도.
- [x] 실제 격리 DB/HTTP/ffmpeg7개 검증, canonical/ownership/expiry/privacy/recovery, package 성공.
- [x] 현재8000 V4 기동과 old DB/files 보존, 실제 captrue/owner unpublished/Bob404.
- [x] B2C 실제19008→8000 explicit owner grant1회, not_bound→awaiting_publication, Bob404/worker추가0/media904SHA유지. Grant156fbcda.../requestaa770...는4초 synthetic media만 대상으로 합니다.
- [x] 별도 승인된34.266667s1280×720 native35 원본의 단일 실제85732 요청→자동 media worker→명시적 owner grant1회→RESEARCH publication1회→독립 CUSTOMER 브라우저35행 검증을 완료했습니다.3112/rev1/11585bytes/SHA3ce1...이며 Bob404/media914SHA가 유지됐습니다. 기존1920×920/107s 소스는 여전히 research-only이며 제한을 우회하지 않았습니다.

## 결과 범위·한계·후속

Public source_revision은 native artifact pointer의 RESEARCH import revision입니다. 임의 native counter/실제 provider/AI품질을 추정하지 않습니다. Public canonical JSON은 PG durable document이고 media artifact 파일과 별도입니다. Semantic truth/native private file 자체 검증은 producer evidence이며 독립평가가 아닙니다. Example JSON의 isolated fixture IDs는 live IDs가 아니고 synthetic labels를 actual AI publication으로 표현하지 않습니다.

CORS/loopback/역할과 media32MiB/60s/artifact1MiB를 유지했습니다. 모델/agy 추가 호출·merge·EC2·배포·CI변경·기존 label/research DB 수정 없음. 단일 실제 B2C source 처리에는 이미 승인된 자동 bounded worker1회만 사용했고, 서비스가 추가 요청/worker를 만들지 않았습니다. 서비스 승인 범위에서 실제 기능/검증을 진행했고 source-pinned reader 뒤 selective commit/push/MR까지 최신 사용자 명시 승인을 따릅니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음


후속 실제 milestone: 기존 연구 nativeafefa7a8.../import revision1과 정확한 owner sourcecc0b.../12156716bytes를 연결했습니다. 원래 영어 label/description·frameSHA·target/PTS-time35개 모두 같고 human_reviewed/independent_quality_evaluated:false, provider identity/usage:null입니다. 브라우저 JS ETag는 CORS상 미노출이며 body SHA/독립 HTTP ETag가 일치합니다.226/228 전환 뒤 canonical11585bytes와 media914bytes·동의·철회 이력이 보존됐습니다. 기존 synthetic-label 검증과 실제 AI 초안 전달을 구분합니다.
