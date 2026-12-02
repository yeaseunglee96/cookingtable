## 관련 작업

- Jira S15P31E109-210, 일반 Task; Epic1/Story29 참조. 중간 반영, 완료 대상 없음.
- Target feat/S15P31E109-209-request-lifecycle(MR110). 다음 research MR113 → storage MR114. 실제 media delta만 분리했고 merge 없음.

## 문제와 변경 전후 동작

Fixture lifecycle 뒤 실제 owner 영상 upload/finalize·bounded decode/probe·strict manifest·운영 실측 조회를 연결합니다. Immutable input_ref와 WORKER-only descriptor/download, progress/attempt fencing, 원본 bytes의 recursive closed schema 검증 후 게시합니다. URL/path ingest는 받지 않고 metadata를 recipe/model 분석으로 표현하지 않습니다.

Input32MiB/60초/1280×720/60fps와 artifact1MiB는 별도 한도입니다. CPU worker는 첫 최대5초/120frames/64×64RGB/threads1/30초 작업 wall, supervisor는45초·동시1child·pinned code입니다. claim 전 반복 실패는 backoff/circuit, expired input은 DB-clock terminal 처리이며 실패job 자동retry 없음.

## 파일·함수 읽기 순서

1. MediaInputs.upload/finalizeInput/get: owner/hash/bytes/probe/expiry.
2. Api/Requests worker descriptor/download/progress: 역할과 immutable input.
3. Requests.claim/fence/stage/complete: lease/epoch/취소 경합과 durable publish.
4. MediaAnalysis.validate: recursive unknown/private/type/duplicate/trailing 거부로 원본 download bytes 우회 차단.
5. LocalMediaSupervisor.tick/status: 단일 child·startup circuit·expired input.
6. Requests.runtime/measurements/V2 migration: global300s aggregate와 recent50 구분, OPS safe metrics.
7. Frozen tools/media_worker/service_worker.py와 focused integration tests.

Reader: http://127.0.0.1:8766/read/S15P31E109-210

Source commit6fb7aac4b19f2e027b6dfffcf0b989324be1dae4,10source digest09d13f93688a8ebef1494d96b7803fcc7bd25259832baf42ccf36438764d2143. Worker SHA d29266ffe237aa1e92c1ffe716171012105f55e3ce3ec8d8cfab19ca004d9e2f, dependency abd9f19bfa6ed531209ac298f989c0a982957309dff02866ee5d952804fe44a8.

## 파이프라인

```mermaid
flowchart LR
 A[Owner upload] --> B[Probe and finalized input_ref]
 B --> C[Fenced claim and private input]
 C --> D[Bounded actual CPU decode]
 D --> E[Strict validated manifest]
 E --> F[Durable exact artifact]
 F --> G[Owner result and OPS measurements]
```

GitLab Mermaid 실제 렌더는 인증 경계에서 미확인입니다. 안전한 정적 [SVG](flow.svg)와 reader를 제공합니다.

## 입출력 단계별 실제 근거

| 단계 | 입력 → 출력 | 실제 측정·범위 |
|---|---|---|
| decode | 실제8s development excerpt →120frames/1474560RGBbytes | PTS0..3.966667, softwareCPU; model/GPU/recipe 아님 |
| auto success f91e0464-113d-469e-9ccd-9dbda8b841b0 | finalized input → published manifest | probe0.0607337s/decode약0.0894s/process0.3566749s; service DB-clock2.535057s는 별도 scope |
| B2C 독립 | 실제 생성4s source SHA90ad35... →96frames | owner published904bytes/cross-owner404; 당시 증거이며 항상 성공 SLA 아님 |
| failure/cancel | 실제 truncated input / explicit cancel → failed/cancelled | a367c8a3... / cbe43e05... 보존 |
| recovery | 동일 전용DB/root → IDs/files 유지 | 기존 연구/label DB 비대상, 임시DB 재생성 없음 |

## 완료 조건과 확인 결과

당시 실제 local media 검증과 MediaIntegrationTest2개/SupervisorIntegrationTest3개 focused 결과를 보존했습니다. 이 MR branch는 frozen source 이동 뒤 새 compile/package(-DskipTests) 성공을 확인했으며 이를 새 전체 테스트 통과로 세지 않습니다. Strict original artifact bytes의 top/nested private-field 거부와 정상 owner bytes 검증을 포함합니다. Reader manifest/10source HTTP200/hash·줄 범위 확인. Source committed/frozen과 후속 handoff 수정을 구분합니다.

## 결과 범위와 남은 일

live_worker_connected는 next poll15초 관측이며 explicitUUID supervisor configured/active와 다릅니다. OPS global300s 집계는 recent50을 외삽하지 않습니다. Native memory는 OS-hard sandbox가 아닙니다. Upload600s/finalized1800s expiry와 보존 quota/no purge를 명시합니다.

후속 bc6abbf8은96프레임 decode 뒤 service503을 worker가 decode failure로 분류한 finding입니다. 원본 IOException은 없어 정확한 원인은 미확인, 원래 실패행은 보존합니다. Task218/MR114의 복구·오류분류로 후속 처리하며 이 MR의 과거 성공이 현재 모든 실행의 성공을 뜻하지 않습니다.

연구 registry/107s AI draft는 Task214 별도 domain이며 media60초 우회가 아닙니다. production identity/storage/network/EC2/CI/새 model 호출/merge/배포는 범위 밖입니다. 한글 byte 손실을 UTF-8 원고로 바로잡았고 source/pins/test를 변경하거나 불필요하게 재실행하지 않았습니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음
- 최신 사용자 승인: reader 뒤 selective commit/push/MR. merge·EC2·배포·CI변경 미승인.
