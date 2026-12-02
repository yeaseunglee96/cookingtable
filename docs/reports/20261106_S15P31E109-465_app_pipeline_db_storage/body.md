# 앱에서 영상 한 편을 처리하면 DB에 무엇이 남는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 모진성 · 2026-11-06 · 검토 대기 (장효준 요청, 다음 주 미팅 자료) |
| Jira | S15P31E109-465 · 대표 Story S15P31E109-44 · Epic 발표 |
| 질문 | 앱에서 영상 한 편이 파이프라인을 끝까지 거쳤을 때 DB의 어느 테이블에 어떤 행이 생기고 바뀌며, 이미지와 출력 JSON은 어디에 어떻게 저장되는가 |
| 대상 | request-service Flyway V1~V7, app-service Flyway V1~V9와 그 저장 코드, 앱(apps/cooking_app)의 호출 코드 |
| 정답 성격 | – 비교 없음 (코드 읽기 문서) |
| 평가 층 | 해당 없음 |
| 판독 주체 | 판독 없음 (모델 호출 0회) |
| 매칭 · 허용 오차 | 해당 없음 |
| 예산 | 해당 없음 |
| 기준선 · 상한 | 해당 없음 |
| 개발 · 평가 분할 | 해당 없음 |
| 코드 · 자료 | 읽은 코드 origin/master `40fe4ff01c` · 비교한 설계안 MR !361 `dad3bc9717` (제안, 미병합) · 예시 행은 합성 값 |

![영상 한 편이 업로드부터 게시까지 남기는 행](figures/flow.svg)

**그림 1.** 위쪽은 request-service, 아래쪽은 app-service다. 실선 화살표는 같은 서비스 안의 처리 순서이고, 점선은 서비스 경계를 넘는 값 전달이다. 회색 점선 상자는 서버 DB가 아니라 휴대폰에 남는 것이다. 현재 master 코드를 읽어 그렸고 제안이 아니다.

## 요약

**쉽게 말하면:** 영상 처리 기록은 두 서비스 DB에 나뉘어 남는다. request-service는 "영상을 받아 처리했다"는 사실(업로드, 요청, 시도, 결과 파일의 해시)을 남기고, app-service는 "사용자가 확정한 단계 목록"을 버전마다 한 행씩 남긴다. 사진·영상 같은 큰 파일은 DB가 아니라 디스크나 휴대폰에 있고, 게시할 때만 예외적으로 DB 안에 바이트째 들어간다.

- **처리 흐름은 상태 값과 외래 키로 추적된다.** `media_input` → `request` → `attempt` → `artifact` 순서로 외래 키가 이어지고, `request.state`는 queued → running → publishing → succeeded로 바뀐다. 상태가 바뀔 때마다 `revision`이 1씩 오른다.
- **이미지는 기본적으로 서버에 없다.** 단계 사진은 휴대폰에서 만들어 휴대폰에 둔다. 블로그·SNS에 게시할 때만 `publish_media.bytes`(bytea)에 원본 크기 그대로 들어가고, 해상도별 사본은 만들지 않는다.
- **출력 JSON은 두 군데에 있다.** 워커 결과는 디스크 파일이고 DB에는 해시·크기만 남는다. 사용자가 확정한 단계는 `step_revision.steps` jsonb 한 칸에 통째로 들어간다. 정규화된 단계 테이블은 없다.
- **AI 결과와 사용자 결과의 연결이 아직 비어 있다.** 앱은 지금 `analyzer='app-placeholder'`, `request_id`·`artifact_id`를 NULL로 보낸다. 서버 판독(457)의 AI 응답도 사용량만 `read_usage`에 남고 내용은 저장하지 않는다.
- **제안 (팀 결정 전):** 미팅에서는 이 현황을 기준으로, AI 초안을 어디에 남길지와 이미지를 DB 밖으로 뺄지를 결정 안건으로 올린다. 분석 DB 설계안 v1.5의 `run_file`, `label_draft` 구조가 후보다.

## 1. 질문과 범위

장효준 팀원이 다음 주 미팅용으로 세 가지를 물었다(axMap 쪽지, 2026-11-05 17:31). 처리 결과 저장 흐름, 이미지 관리, 출력 JSON 관리다. 형식은 ERD와 영상 한 편의 예시 행을 나란히 보여 주는 것을 제안받았다.

- 이번에 다루는 것: 현재 master에 있는 운영 스키마와 저장 코드가 실제로 하는 일
- 이번에 다루지 않는 것: research_*·draft_* 연구 등록 테이블, 로그인(auth-service), 친구·미션·랭킹. 분석 DB 설계안 v1.5는 비교로만 짧게 다룬다.

## 2. 정답 자료

해당 없음. 코드와 마이그레이션을 읽어 정리한 문서이며 정답 라벨을 쓰지 않는다.

## 3. 방법과 비교 대상

| 이름 | 무엇을 하는가 | 역할 |
|---|---|---|
| 현재 운영 스키마 | master `40fe4ff01c`의 Flyway 마이그레이션과 Java 저장 코드 | 이 문서의 대상 |
| 분석 DB 설계안 v1.5 | MR !361의 `db/prototypes/analysis_pipeline_v1/schema.sql` | 비교 기준 (제안, 미병합) |

## 4. 측정 방법

마이그레이션 SQL에서 테이블·키·상태 제약을 읽고, 각 테이블에 INSERT·UPDATE·DELETE를 실행하는 Java 코드 줄을 찾아 순서대로 이었다. 앱 쪽은 서버를 부르는 TypeScript 코드를 읽었다. 서버를 실행하거나 DB를 조회하지 않았다. 따라서 아래 내용은 코드가 하도록 되어 있는 일이며, 운영 DB의 실제 행 수나 용량은 측정하지 않았다.

## 5. 결과

세 질문의 답은 5.1~5.3절에 나눠 적었다. 먼저 관여하는 테이블과 키를 한 장으로 본다.

![처리 결과에 관여하는 테이블과 키 관계](figures/erd.svg)

**그림 2.** 실선은 외래 키, 보라 점선은 외래 키 없이 값만 같은 연결이다. 두 서비스는 별도 스키마라 서로를 외래 키로 묶지 않는다.

## 5.1 처리 결과 저장 흐름

영상 한 편은 아래 순서로 행을 만든다. 각 줄의 링크는 그 SQL이 있는 코드 줄이다.

1. **업로드.** 큰 영상은 16MiB 조각으로 나눠 올린다. 시작할 때 `upload_session` 1행(state `receiving`)이 생기고([UploadSessions.java:108](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/UploadSessions.java#L108)), 조각마다 `upload_part` 1행이 생긴다([149행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/UploadSessions.java#L149)). 마지막에 `media_input` 1행이 `finalized`로 바로 생기고 세션이 그 id를 가리킨다([186~189행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/UploadSessions.java#L186-189)). 32MiB 이하 단일 파일은 `uploaded`로 넣었다가 ffprobe 뒤 `finalized`로 바꾼다([MediaInputs.java:98](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/MediaInputs.java#L98), [112행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/MediaInputs.java#L112)).
2. **분석 요청.** `request` 1행이 `queued`로 생긴다. `(owner_id, idempotency_key)`가 UNIQUE라 앱이 같은 요청을 다시 보내도 행이 늘지 않는다([Requests.java:61](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/Requests.java#L61)).
3. **워커 처리.** 워커가 일을 가져가면 `attempt` 1행(state `running`, 임대 만료 시각 `lease_until`)이 생기고 `request`는 `running`, `epoch`·`current_attempt`가 갱신된다([101~102행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/Requests.java#L101-102)). 진행 보고마다 `request`의 진행 칸을 덮어쓰고 `progress_observation`에 이력 1행을 쌓는다([223~225행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/Requests.java#L223-225)).
4. **결과 발행.** 결과 파일을 디스크 `staged/`에 쓰고 `artifact` 1행(`staged`)을 넣은 뒤 `request`를 `publishing`으로 바꾼다([125~126행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/Requests.java#L125-126)). 파일을 `published/`로 옮기면 `artifact` → `published`, `attempt` → `succeeded`, `request` → `succeeded`가 한 트랜잭션에서 바뀐다([149~151행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/Requests.java#L149-151)).
5. **앱 기록 저장.** 앱이 기록을 동기화하면 app-service에 `record` 1행이 생긴다. `(user_id, client_id)`가 UNIQUE라 재전송은 같은 행을 고친다([AppApi.java:91](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/AppApi.java#L91)). 이어 확정한 단계 목록이 `step_revision`에 새 revision으로 들어간다([122~138행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/AppApi.java#L122-138)). 점수 `score_event`와 학습 동의 `consent_event`도 같이 쌓인다.

**상태 값 정리**

| 테이블 | 가능한 상태 | 실패·재시도 때 |
|---|---|---|
| `upload_session` | receiving → finalized | 만료 시각이 지나면 쓸 수 없음 |
| `media_input` | uploaded → finalized | 만료되면 대기 중 요청을 `failed`(`input_expired`)로 바꿈 |
| `request` | queued → running → publishing → succeeded / failed / cancelled | 재시도는 같은 행을 `queued`로 되돌리고 `operation`에 기록, 취소는 `epoch`+1 |
| `attempt` | running → succeeded / failed / expired / cancelled | 재시도마다 새 attempt 행, 옛 행은 남음 |
| `artifact` | staged → published | 시도마다 따로 생김 |

재시도와 취소 SQL은 [Requests.java:160~177](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/Requests.java#L160-177), 입력 만료 처리는 [LocalMediaSupervisor.java:70~71](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/LocalMediaSupervisor.java#L70-71)에 있다.

**키 관계.** request-service 안에서는 `upload_part → upload_session → media_input ← request ← attempt ← artifact`가 실제 외래 키다. `request.current_attempt`는 `(attempt.id, request_id)` 복합 외래 키라 다른 요청의 시도를 가리킬 수 없다([V1:19~20](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/resources/db/migration/V1__request_lifecycle.sql#L19-20)). app-service의 `record.request_id`는 외래 키가 아니라 값만 적은 칸이다([app V1:21](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/resources/db/migration/V1__app_service.sql#L21)). 두 서비스는 `owner_id` 값으로 같은 사람을 맞춘다.

## 5.2 이미지 관리

| 이미지 | 만드는 곳 | 저장 위치 | DB에 남는 것 |
|---|---|---|---|
| 원본 영상 | 휴대폰 | 서버 디스크 `inputs/<id>.mp4` 또는 `uploads/<id>/<n>.part` | `media_input`의 sha256·size·`media_json` |
| 단계 사진 | 휴대폰. 단계마다 몇 장 찍어 가장 선명한 것 | 휴대폰 | 없음 (게시 전까지) |
| 판독용 프레임 | 휴대폰. 3초마다 1장, 낮은 화질 | 요청 처리 중에만 서버 메모리 | `read_usage`의 토큰 수만 |
| 게시용 단계 사진 | 휴대폰 사진을 게시할 때 업로드 | DB `publish_media.bytes` | 바이트 전체 + content_type |
| 숏폼 mp4 | 서버가 사진으로 ffmpeg 렌더 (720×1280) | DB `publish_media.bytes` | 바이트 전체, 7일 뒤 삭제 |

- **파일 위치.** 영상과 워커 결과는 `SERVICE_ARTIFACT_ROOT` 디렉터리 아래에 있다. 경로는 id로 정해지고 DB에는 경로 문자열 칸이 따로 없다([ArtifactStore.java:22~27, 60](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/ArtifactStore.java#L22-60), [MediaInputs.java:117, 163](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/java/com/robotable/service/MediaInputs.java#L117-163)).
- **단계 사진.** 앱이 단계마다 키 시각 ±1.2초 안에서 후보 몇 장을 뽑고 가장 선명한 한 장을 고른다. 휴대폰에서는 원본 해상도, 웹에서는 가로 720px이다([media.ts:62~82](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/apps/cooking_app/src/lib/media.ts#L62-82)).
- **DB에 바이트를 넣는 유일한 곳은 `publish_media`다.** 블로그에 사진 업로드 API가 없어서, 서버가 사진을 보관하고 추측 불가능한 임의 id 주소로 보여 준다([GooglePublish.java:200~215](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/GooglePublish.java#L200-215)). 사진은 한 장 5MB, 영상은 40MB까지다([64행](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/GooglePublish.java#L64)). 숏폼도 같은 표에 들어간다([ShortRender.java:93](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/ShortRender.java#L93)).
- **해상도별 사본은 없다.** 받은 바이트를 그대로 한 행에 저장하고, 첫 바이트로 JPEG·PNG·WebP·GIF만 받는다([PublishFiles.java](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/PublishFiles.java)).
- **삭제 시점.** 숏폼 mp4는 매일 04:30에 7일 지난 것을 지운다([PublishMediaCleanup.java:12~27](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/PublishMediaCleanup.java#L12-27)). 사진은 블로그 글이 계속 보여 줘야 해서 계정 삭제 때까지 남는다([AppApi.java:208~224](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/AppApi.java#L208-224)). 반대로 request-service의 영상 파일은 지우는 코드가 없다. 설정 파일에 "이 서비스에는 삭제가 없다"고 적혀 있고, 사람당 10GiB, 전체 200GiB 누적 상한으로만 막는다([application.properties:31~34](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/request-service/src/main/resources/application.properties#L31-34)).

## 5.3 출력 JSON 관리

| JSON | 저장 형태 | 위치 |
|---|---|---|
| ffprobe 결과 (길이·해상도·코덱) | text 칸 통째 | `media_input.media_json` |
| 워커 결과 `robotable.media-analysis.v1` | 디스크 파일, DB에는 sha256·size·kind | `published/<artifact id>` + `artifact` 행 |
| 사용자가 확정한 단계 목록 | jsonb 칸 통째, 버전마다 한 행 | `step_revision.steps` |
| 서버 판독(457) 응답 | 저장 안 함, 앱으로 바로 반환 | `read_usage`에 단계별 토큰·시간만 |

- **통째 JSON인가, 정규화 테이블인가.** 통째 JSON이다. `steps`는 `[{label, start_s, end_s, wrong, edited, confirmed}]` 배열이고, 서버는 시간 순서와 겹침 없음만 검사한다([AppApi.java:53](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/AppApi.java#L53)). 단계 하나하나를 행으로 두는 테이블은 없다.
- **버전.** `step_revision`은 덮어쓰지 않는다. 앱이 마지막으로 본 `base_revision`을 함께 보내고, 그 사이 다른 기기가 고쳤으면 409로 거절한다. 통과하면 `revision + 1`로 새 행을 넣는다([AppApi.java:127~136](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/java/com/robotable/app/AppApi.java#L127-136)). 화면에는 가장 큰 revision을 보여 준다.
- **출처 구분 (AI 초안 / 사용자 수정).** 설계상으로는 행 단위 `analyzer`(누가 처음 나눴나), `request_id`·`artifact_id`(어느 AI 결과를 고쳤나, 둘은 함께 있거나 함께 비어야 함), `confirm_mode`(전체 한 번 확인인지 단계별 확인인지)와 단계 단위 `wrong`·`edited`·`confirmed`로 구분한다([V4](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/resources/db/migration/V4__step_provenance.sql), [V5](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/services/app-service/src/main/resources/db/migration/V5__confirm_mode.sql)). 하지만 지금 앱은 항상 `analyzer='app-placeholder'`, `request_id`·`artifact_id` NULL을 보낸다([appsvc.ts:109~116](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/40fe4ff01c9a5383c1a1409d81c0cbd489cb7391/apps/cooking_app/src/lib/appsvc.ts#L109-116)). 서버 판독으로 단계를 나눈 경우에도 같다.
- **다시 처리했을 때.** request-service에서는 재시도가 같은 `request` 행을 다시 쓰고, 이전 `attempt`와 `artifact` 행은 남는다. app-service에서는 사용자가 고칠 때마다 `step_revision` 행이 늘고 이전 행은 그대로다. 단, 처음 AI가 낸 원래 단계 목록은 어느 쪽에도 저장되지 않으므로, "AI가 처음에 뭐라고 했는지"는 지금 DB에서 되살릴 수 없다.

## 6. 영상 한 편이 끝난 뒤의 행 (합성 예시)

4분 12초, 40MiB 영상 한 편을 조각 업로드해 분석하고, 사용자가 단계 하나를 고쳐 저장한 뒤 블로그에 게시한 경우다. **값은 설명을 위해 만든 합성 예시**이며 운영 DB에서 꺼낸 행이 아니다. id는 앞 4자리만 적었다.

**request-service**

| 테이블 | 행 수 | 주요 값 |
|---|---:|---|
| `upload_session` | 1 | id `a1b2`, size_bytes 41943040, part_count 3, state finalized, input_id `a1b2` |
| `upload_part` | 3 | (`a1b2`, 0) · (`a1b2`, 1) · (`a1b2`, 2), 조각마다 sha256 |
| `media_input` | 1 | id `a1b2`, storage_kind parts, state finalized, media_json `{"duration_s":252.0,"width_px":1080,…}` |
| `request` | 1 | id `c3d4`, input_id `a1b2`, state succeeded, revision 6, epoch 1, current_attempt `e5f6` |
| `attempt` | 1 | id `e5f6`, request_id `c3d4`, epoch 1, state succeeded |
| `progress_observation` | N | 진행 보고마다 1행 (stage_code, completed/total_units) |
| `artifact` | 1 | id `g7h8`, attempt_id `e5f6`, kind media-analysis-only, state published |

디스크에는 `uploads/a1b2/0.part`~`2.part`, `published/g7h8`가 남는다.

**app-service**

| 테이블 | 행 수 | 주요 값 |
|---|---:|---|
| `record` | 1 | client_id `r1a2b3c`, dish 김치볶음밥, duration_s 252.0, request_id `c3d4` |
| `step_revision` | 2 | r1: analyzer app-placeholder, fixed_count 0 · r2: 같은 analyzer, fixed_count 1 (단계 하나 `edited: true`) |
| `consent_event` | 1 | seq 1, train false |
| `score_event` | 2~3 | record, fix (+ share_mark) |
| `publish_media` | 5 | 단계 사진 5장, image/jpeg, bytes 각 0.4~1.2MB |
| `publish_post` | 1 | provider google, target_url 블로그 글 주소 |

`step_revision` r2의 `steps` 칸은 이런 모양이다.

```json
[
  {"label": "재료 손질", "start_s": 0.0,  "end_s": 41.5,  "wrong": false, "edited": false, "confirmed": true},
  {"label": "밥 볶기",   "start_s": 41.5, "end_s": 130.0, "wrong": false, "edited": true,  "confirmed": true},
  {"label": "담기",      "start_s": 130.0,"end_s": 252.0, "wrong": false, "edited": false, "confirmed": true}
]
```

## 7. 무엇을 놓쳤나

지금 구조에서 질문에 답하지 못하는 지점을 정리했다.

- **AI 초안이 남지 않는다.** 워커 결과(`artifact`)는 영상 디코드 측정이고 단계 목록이 아니다. 서버 판독 응답은 저장하지 않는다. 그래서 `step_revision` r1이 AI 결과인지, 앱의 임시 분할인지 DB만으로는 알 수 없다. (2026-11-09 갱신: 앱 평가 모달 결과 저장(S15P31E109-516, MR !410, 미병합)이 평가 시점에 화면에 보였던 초안(`draft_steps`)과 결과 조건(실제 모델·지시문·파이프라인 버전)을 함께 남기도록 구현했다. 평가하지 않은 기록의 초안은 여전히 남지 않는다.)
- **`record.request_id`는 외래 키가 없다.** 서비스 경계 때문이며, 요청이 사라져도 기록 쪽은 모른다.
- **이미지가 DB 바이트로 쌓인다.** 사진은 계정 삭제 전까지 남고 크기 제한은 한 장 5MB뿐이다. 백업과 DB 용량이 이미지 양에 비례해 늘어난다.
- **영상 파일 삭제가 없다.** request-service 디스크는 누적 상한으로만 막는다.

## 8. 다음 단계에 주는 것

미팅에서 결정이 필요한 것을 제안 형태로 남긴다 (팀 결정 전).

1. **AI 초안 보존 위치.** 판독 결과를 `artifact`로 발행하고 앱이 그 `request_id`·`artifact_id`를 `step_revision`에 채우게 할지 정한다. 이미 칸은 있다. 분석 DB 설계안 v1.5의 `label_draft`(AI 초안)와 `label_export`(확정본)를 나누는 방식도 후보다. 평가한 기록에 한해서는 !410의 `result_rating.draft_steps`가 초안을 남긴다(사용자 평가 출처, 사람 검수 정답 아님).
2. **이미지 저장소.** `publish_media.bytes`를 유지할지, 파일은 디스크·객체 저장소에 두고 DB에는 경로·해시·크기만 둘지 정한다. v1.5의 `run_file(storage_key, sha256)`이 후자의 예다.
3. **삭제 정책.** 영상 파일 보존 기간과 철회 시 삭제 범위를 정한다. v1.5의 `purge_run`·`file_gc`가 후보이며, 같은 질문이 10:27 회신의 결정 요청 5가지에도 들어 있다.

## 9. 한계

- 코드만 읽었다. 운영 DB의 실제 행 수, `publish_media` 용량, 디스크 사용량은 측정하지 않았다.
- 6절의 행과 값은 합성 예시다.
- 앱 화면이 실제로 어떤 경로로 저장을 부르는지는 `appsvc.ts`, `upload.ts`, `readserve.ts` 기준이며, 기기에서 실행해 확인하지 않았다.
- 분석 DB 설계안 v1.5는 MR !361의 제안이고 master에 없다.

## 10. 재현

저장소 루트에서 아래 명령으로 근거를 다시 볼 수 있다. 모델 호출이나 DB 접속이 없다.

```sh
git show 40fe4ff01c:services/request-service/src/main/resources/db/migration/V1__request_lifecycle.sql
git show 40fe4ff01c:services/app-service/src/main/resources/db/migration/V1__app_service.sql
git grep -nE "INSERT INTO|UPDATE robotable_service" 40fe4ff01c -- services/request-service/src/main/java
git grep -nE "INSERT INTO|DELETE FROM app_service" 40fe4ff01c -- services/app-service/src/main/java
```

문서 생성: `node tools/reports/md_report/build.js docs/reports/20261106_S15P31E109-465_app_pipeline_db_storage/body.md --html`

## 11. 정정 이력

- 2026-11-06 첫 작성.
- 2026-11-09 7절·8절에 앱 평가 모달 결과 저장(S15P31E109-516, MR !410)이 평가 시점 초안을 남긴다는 내용을 덧붙였다. 설계·시범 단계 DB(리워드 !386, 평가 !410)와 전체 DB 지도는 `db/README.md`(MR !409)에 정리했다. 원래 본문의 사실 기준(master `40fe4ff01c`)은 바꾸지 않았다.
