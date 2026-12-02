# 요리 기록 앱 서비스 백엔드 — 설계 초안

S15P31E109-263(설계)·-266(로컬 뼈대) · 작성 이예승 · 2026-10-28 · **분담 합의됨(장효준, 2026-10-28) · 로컬 실행 뼈대만 있음, 배포 전**

**요약:** 대표 수집 앱 `apps/cooking_app`의 서버 기능을 하나로 묶었습니다. 사용자, 기록 정보, 사용자가 고친 단계, 학습 동의, 미션, 주간 랭킹이 대상입니다. 이 기능들을 별도의 "앱 서비스"로 설계했습니다. 영상 업로드와 분석은 장효준님의 `services/request-service`를 그대로 씁니다. 이 문서는 [API 초안](openapi.yaml)과 [DB 초안](schema.sql)의 설명입니다.

## 왜 필요한가
지금 앱의 랭킹은 예시 참가자와 비교합니다. 미션도 내 진행률만 셉니다. 사용자가 결과 화면에서 고친 단계 경계는 휴대폰 안에만 남습니다. 그런데 이 수정 기록은 팀에 가장 쓸모 있는 데이터(사람 검수 후보)입니다. 셋 다 서버가 있어야 실제로 동작합니다.

## 역할 분담 제안
| 영역 | 담당 | 경로 |
|---|---|---|
| 영상 업로드·확정, 처리 요청, 분석 결과 | 장효준 · request-service | `/api/v1/...` |
| 사용자, 기록 정보, 단계 수정, 동의, 미션, 랭킹 | 이예승 · 앱 서비스(이 문서) | `/api/app/v1/...` |
| 도메인, HTTPS, Nginx 경로 | 진미리 | `/api/app/` → 앱 서비스 포트 |

같은 PostgreSQL을 쓰되 스키마를 나눕니다(`robotable_service`와 `app_service`). 사용자를 가리키는 `owner_id`는 두 서비스가 같은 값을 써서, 기록(`record.request_id`)과 업로드 요청을 이을 수 있게 합니다.

## 앱에서 서버까지의 흐름
1. 처음 실행 → `POST /users`(닉네임) → 사용자 id 받기
2. 촬영 → 단계 나누기 → 결과 화면에서 고침 → 카드 저장
   - `PUT /records/{clientId}`: 요리 이름, 날짜, 길이, 앱 표시. 응답의 `awarded`로 이번에 받은 점수·배지·미션을 알려 줌
   - `POST /records/{clientId}/steps`: 확정한 단계 목록. 버전으로 쌓이고 덮어쓰지 않음
3. 학습 동의를 켜고 끔 → `PUT /records/{clientId}/consent`(이력으로 남음)
4. 학습 동의 + 서버로 보내기 → request-service로 영상 업로드 → 받은 `request_id`를 기록에 저장
5. 홈 → `GET /missions/current`(참여자 수 포함), `GET /ranking/weekly`(상위 N명 + 내 순위)
6. 새 휴대폰에서 로그인 → `GET /records`(기록 되살리기). 응답의 `records`는 지금 가진 기록, `deleted`는 지운 기록의 id입니다
7. 기록 지우기 → `DELETE /records/{clientId}`(S15P31E109-639, 아래 "기록 지우기")
8. 기록을 보낸 뒤 대표 사진 한 장 → `PUT /records/{clientId}/cover`, 새 휴대폰은 `GET /records/{clientId}/cover`(S15P31E109-692, 아래 "기록 대표 사진")
9. 기록을 보낸 뒤 카드의 레시피 정보(재료·인분·난이도·한 줄 소개·팁) → `PUT /records/{clientId}/info`, 새 휴대폰은 `GET /records`의 `info`(S15P31E109-972, 아래 "기록 레시피 정보")

## 설계에서 지킨 것
- **사용자 수정은 이력으로 쌓습니다.** `step_revision`은 버전마다 한 행씩 쌓고, 다른 기기에서 먼저 고쳤으면 409로 알려 줍니다. 이 데이터는 사람 검수 "후보"입니다. Dataset의 개인 라벨(`labels_<작성자>.csv`)이나 팀 합의본으로 자동으로 올리지 않습니다(팀 규칙).
- **동의 철회도 기록합니다.** `consent_event`의 최신 행이 현재 상태입니다. 철회한 기록은 학습 데이터 추출에서 빠집니다.
- **점수는 이벤트로 쌓습니다.** `score_event`에 `dedupe_key`(예: `mission:2026-10-26:egg`)를 두어 같은 보상을 두 번 주지 않습니다. 랭킹은 주 단위로 합산합니다(`weekly_score` 뷰, 배지 제외). 앱의 `src/lib/ranking.ts`와 같은 규칙입니다.
- **미션은 DB에 둡니다.** 운영자가 코드 수정 없이 매주 미션을 바꿀 수 있게 합니다. 첫 데이터는 앱의 `src/lib/missions.ts` 목록입니다.

## 기록 지우기 (S15P31E109-639)
한 휴대폰에서 지운 기록이 같은 계정의 다른 휴대폰에서 되살아나던 문제(서버에 기록 하나를 지우는 호출이 없었음)를 고쳤습니다. 서버는 지운 기록의 id만 `record_tombstone`(V26)에 적습니다. 기록 행·점수·단계 이력은 그대로입니다.

| 무엇 | 어떻게 |
| --- | --- |
| 지우기 | `DELETE /records/{clientId}` → 204. 같은 id를 다시 지워도 204이고, 서버가 한 번도 받지 못한 기록도 지울 수 있습니다(보내는 도중에 지운 경우). 이미 학습 동의가 켜져 있으면 이력에 철회(`train=false`)를 한 줄 더하고, 서버에 올린 영상은 `VideoRetention`이 바로 지웁니다 |
| 목록 | `GET /records`는 지운 기록을 돌려주지 않고 `deleted`에 지운 id를 오래된 순으로 줍니다. 그 기록을 아직 가진 휴대폰은 이 목록으로 자기 사본을 지웁니다. `GET /me`의 `records`도 지운 기록을 뺍니다 |
| 다시 만들기 | 지운 id로 `PUT /records/{clientId}` → 410 `{"error":"record_deleted"}`. 단계(`/steps`)·동의(`/consent`)·평가·피드백은 404입니다. 그래서 옛 앱이 남은 사본을 다시 올려도 되살아나지 않습니다 |
| 계정 삭제 | `DELETE /me`가 이 표도 함께 지웁니다. 새로 만든 계정에는 옛 표시가 붙지 않습니다 |

점수·미션·배지·주간 랭킹과 사용 지표 집계(`MetricsExport`)는 이 표시를 보지 않습니다(이미 받은 점수는 내려가지 않는 기존 규칙). 학습 후보와 영상 내보내기에는 들어가지 않습니다(위 철회). 시험: `AppApiIntegrationTest.aDeletedRecordStaysDeletedOnEveryPhoneOfTheAccount`, `VideoDeliveryIntegrationTest.deletingARecordDeletesItsServerVideoAtOnceAndNoMoreCanBeAdded`.

## 기록 대표 사진 (S15P31E109-692)
새 휴대폰에서 기록을 되살리면(`GET /records`) 단계 목록만 내려와 기록장·홈에 사진이 비어 있었습니다. 사진은 찍은 휴대폰에만 있었기 때문입니다. 앱이 기록을 서버에 보낸 뒤 작은 JPEG 한 장(가로 480px, 품질 0.7, 보통 수십 KB)을 올리고, 되살리는 휴대폰이 그 사진을 받습니다. 사진은 `record_cover`(V34)에 `(user_id, client_id)`당 한 장 들어갑니다.

| 무엇 | 어떻게 |
| --- | --- |
| 올리기 | `PUT /records/{clientId}/cover`, `Content-Type: image/jpeg`, 본문은 JPEG 파일 그대로 → 204. 같은 기록에 다시 올리면 바꿉니다. 이 사람의 기록이어야 합니다(없으면 404, 지운 기록이면 410 `{"error":"record_deleted"}`) |
| 거절 | Content-Type이 JPEG가 아니면 415, 300KB(307200바이트)를 넘으면 413(본문을 끝까지 읽지 않음), 비었거나 첫 바이트가 JPEG(`FF D8 FF`)가 아니면 422. Content-Type은 이름표일 뿐이라 바이트로 확인합니다. 표도 같은 규칙을 한 번 더 지킵니다 |
| 받기 | `GET /records/{clientId}/cover` → `image/jpeg`. 올린 본인만 받고, 공유 캐시에 남지 않습니다(`Cache-Control: private, no-cache`). 없으면 404 |
| 목록 | `GET /records`의 각 기록에 `has_cover`가 있어서 앱은 사진이 있는 기록만 받으러 갑니다(없는 기록에 404를 반복해서 묻지 않음) |
| 지우기 | 기록을 지울 때(`DELETE /records/{clientId}`)와 계정을 지울 때(`DELETE /me`, 삭제 작업기의 purge) 함께 지웁니다. 리워드 때문에 사용자 행이 남는 계정도 사진은 지웁니다 |
| 한도 | 한 사람이 새로 만들 수 있는 사진은 `app.cover.max-per-user`(기본 1000)장입니다. 넘으면 409. 이미 있는 사진을 바꾸는 것은 한도와 상관없습니다 |

지우는 중인 기록에 사진이 새로 붙지 않도록, 올리는 쪽은 기록 행을 잠근 뒤 지운 표시를 확인하고, 지우는 쪽은 같은 행을 잠근 뒤 사진을 지웁니다(`RecordCoverApi.store`). 시험: `RecordCoverIntegrationTest`(11개). 지우기와 올리기를 동시에 보내는 시험은 잠금을 빼면 실패합니다.

## 기록 레시피 정보 (S15P31E109-972)
갤럭시 S22(2026-11-20)에서 카드에 2인분·보통을 골라 저장하고 로그아웃 → 같은 계정으로 로그인했더니 인분·난이도가 빈 값으로 돌아왔습니다. 카드의 레시피 정보(재료·인분·난이도·한 줄 소개·팁)는 휴대폰에만 있었고, 로그아웃은 휴대폰을 비우기(S15P31E109-936) 때문입니다. 서버에 둘 곳이 없었습니다. 앱이 기록을 보낸 뒤 이 정보를 따로 올리고(`PUT /records/{clientId}/info`), 기록을 되살리는 휴대폰이 `GET /records`의 `info`로 받습니다. 정보는 `record_info`(V57)에 `(user_id, client_id)`당 한 줄 들어갑니다.

| 무엇 | 어떻게 |
| --- | --- |
| 올리기 | `PUT /records/{clientId}/info`, 본문은 JSON 일곱 칸 `{ingr, serv, level, note, tip, serv_confirmed, level_confirmed}` → 204. 앱이 보낸 그대로 적습니다(앞뒤 공백·줄바꿈도 고치지 않음). 같은 기록에 다시 올리면 바꿉니다. 모두 비운 정보도 그대로 적어서, 되살릴 때 사람이 지운 글이 옛 값으로 돌아오지 않게 합니다. `serv_confirmed`·`level_confirmed`는 사람이 인분·난이도를 직접 골랐는지(기본 칩이 아닌지)입니다 |
| 검사 | 일곱 칸이 모두 있어야 합니다(비운 칸은 `""`, 빠진 칸·null·모르는 칸은 400). 글자 수는 재료 300 · 인분 20 · 난이도 20 · 한 줄 소개 60 · 팁 120(카드의 입력 칸과 같음)이고 넘으면 400입니다. 표도 같은 규칙을 한 번 더 지킵니다. PostgreSQL이 저장하지 못하는 NUL 문자는 500이 되기 전에 400으로 거절합니다. Content-Type이 JSON이 아니면 415 |
| 주인 | 이 사람의 기록이어야 합니다. 서버에 없거나 다른 사람의 기록이면 404 `{"error":"record_not_found"}`, 지운 기록이면 410 `{"error":"record_deleted"}`(`PUT /records/{clientId}`와 같은 답) |
| 목록 | `GET /records`의 각 기록에 `info`가 있습니다. 올린 그대로의 일곱 칸이고, 한 번도 올리지 않은 기록은 `null`입니다. 목록은 자기 기록만 답하므로 다른 사람의 정보는 내려가지 않습니다 |
| 지우기 | 기록을 지울 때(`DELETE /records/{clientId}`)와 계정을 지울 때(`DELETE /me`, 삭제 작업기의 purge) 함께 지웁니다. 리워드 때문에 사용자 행이 남는 계정도 이 글은 지웁니다 |

기록 행의 `PUT /records/{clientId}` 본문에는 이 칸들을 넣지 않았습니다. 그 본문은 칸마다 검사해서 모르는 칸을 400으로 거절하므로, 새 앱이 아직 고쳐지지 않은 서버에 새 칸을 보내면 모든 기록 보내기가 깨집니다. 따로 호출하므로 이 호출이 없는 옛 서버는 일반 404로만 답하고, 앱은 그 실행 동안 정보를 더 보내지 않습니다(정보는 휴대폰에 남고, 서버가 고쳐진 뒤 앱을 다시 켜면 올라갑니다). 그래서 **`record_not_found`라는 코드**를 두었습니다. 앱이 "이 서버는 이 호출을 모른다"(일반 404, 그 실행 동안 중단)와 "이 서버에는 이 기록이 없다"(그 기록만 건너뜀)를 구분하게 하려는 것입니다. 새 서버와 옛 앱, 옛 서버와 새 앱 어느 순서로 배포해도 기록 보내기와 되살리기는 그대로 됩니다.

지우는 중인 기록에 정보가 새로 붙지 않도록, 올리는 쪽은 기록 행을 잠근 뒤 지운 표시를 확인하고, 지우는 쪽은 같은 행을 잠근 뒤 정보를 지웁니다(`RecordInfoApi.store`, 대표 사진과 같은 방식). 시험: `RecordInfoIntegrationTest`(13개, 실제 HTTP와 임시 PostgreSQL), 계정 삭제가 새 표를 놓치지 않는지 보는 `AccountDeleteCoverageIntegrationTest`(외래 키 구조 시험과 동작 시험).

## 둘러보기 서버 피드 (S15P31E109-912)
앱 둘러보기 탭이 앱에 묶어 둔 팀 영상 대신 서버 목록을 커서로 받아 무한 스크롤로 보여 줍니다. 로그인한 가입자만 받습니다. 모집 참여자는 공개에 동의한 것으로 보고(사용자 결정 2026-11-17), 본인 숨김·기록/계정 삭제·관리자 숨김으로 빠집니다.

| 무엇 | 어떻게 |
| --- | --- |
| 목록 | `GET /feed/videos?limit=20&cursor=&sort=&q=` (sort: `base`=`recent`, `steps`, `short`, `popular`) → `{items, next_cursor, url_expires_at}`. 항목은 `id`(따라 하기 card_key), 닉네임, 요리 이름, 길이, 단계, 따라 한 수, 15분짜리 서명 주소, `mine`, `team`(팀 영상 9편) |
| 영상·표지 | `GET /feed/media/{id}.mp4` 또는 `.jpg` `?exp&sig`: 로그인 머리말 없이 서명·만료·현재 공개 여부만 봄. Range 206 |
| 본인 숨김 | `PUT /records/{clientId}/feed {"visible":false}`, 상태는 `GET`(`ready`·`pending`·`none`) |
| 관리자 | `GET /admin/feed?state=`, `POST /admin/feed/{id}/hide {"reason"}`, `…/unhide` |
| 채우기 | `FeedMediaWorker`가 1분마다 서버 원본 분석이 끝난 기록을 등록하고, 원본을 request-service에서 받아 ffmpeg로 360p mp4·540p 표지를 만든다(한 번에 1편, nice 10, threads 2, 3회 실패 시 멈춤) |
| 표지 | 마지막 단계의 대표 장면(단계의 60% 지점, S15P31E109-971). 단계가 없거나 시각을 쓸 수 없거나 그 지점이 영상 밖이면 1초 지점. 변환할 때 한 번만 만들고 `ready`가 된 표지는 다시 만들지 않는다. 예전 항목은 [deploy/FEED_20261117.md](deploy/FEED_20261117.md) 7절로 다시 만든다 |
| 팀 영상 | `src/main/resources/feed/team-seed.json`(앱 `feed.ts`와 같은 키·이름·단계)과 서버 `/srv/robotable-app/feed/team/<파일>.mp4·.jpg` |
| 지우기 | 기록·계정 삭제는 조회 조건으로 즉시 빠지고, 1분 안에 사본 파일을 지움. 원본 삭제 규칙은 그대로 |

표는 V53(`feed_item`, `feed_visibility_event`, 추가만)입니다. 배포 순서는 [deploy/FEED_20261117.md](deploy/FEED_20261117.md). 시험: `FeedIntegrationTest`(9개, 이 PC의 ffmpeg로 실제 변환, 표지 장면은 색이 다른 8초 영상으로 확인), `FeedCoverTimeTest`(8개, 표지 시각 선택과 ffmpeg 인자).

## 로컬에서 실행하기 (S15P31E109-266)
Java 17이 필요합니다. 인터넷이 처음 한 번 필요합니다(라이브러리 내려받기).
```sh
cd services/app-service
./mvnw.cmd test        # 임시 PostgreSQL 16을 띄워 실제 HTTP로 API 흐름 6개 시험(Windows), macOS/Linux는 ./mvnw
```
- 실행 서버: `APP_DB_URL`·`APP_DB_USER`·`APP_DB_PASSWORD`를 넣고 `./mvnw.cmd spring-boot:run` → `http://127.0.0.1:8010/api/app/v1`
- 사용자 확인은 `Caller.java` 한 곳에서만 합니다. 기본(`APP_AUTH_MODE` 없음)은 **모두 401**이고, 로컬 시험 때만 `APP_AUTH_MODE=dev-header`로 `X-Owner-Id` 헤더를 믿게 합니다. dev-header로 인터넷에 열지 않습니다.
- 운영은 `APP_AUTH_MODE=prod-jwt`입니다(S15P31E109-286). 로그인 담당(진미리 auth-service)이 준 접근 토큰을 `Authorization: Bearer`로 받아 `APP_AUTH_JWKS_URI`의 공개키로 검사하고, 토큰의 `sub`(UUID)를 owner_id로 씁니다. 규칙은 토큰 약속 v0.1과 request-service 검사기(S15P31E109-283)와 같습니다: RS256만, `iss`, `aud`에 `robotable-app`, 시계 오차 60초, CUSTOMER 역할이 없으면 403. 이 모드에서는 `X-Owner-Id`를 무시합니다. `local-test-`로 시작하는 시험 키는 `APP_AUTH_ALLOW_LOCAL_TEST_KEYS=true`일 때만 받습니다.
- 구현된 API: `POST /users`, `GET /me`, `PUT /records/{clientId}`(미션 보너스 포함), `POST /records/{clientId}/steps`, `PUT /records/{clientId}/consent`, `GET /records`, `DELETE /records/{clientId}`, `PUT·GET /records/{clientId}/cover`, `PUT /records/{clientId}/info`, `GET /missions/current`, `GET /ranking/weekly`
- 주간 미션은 앱(`apps/cooking_app/src/lib/missions.ts`)과 같은 목록·같은 순환 규칙(`Missions.java`)이라 휴대폰과 서버가 같은 미션을 봅니다
- 코드: `src/main/java/com/robotable/app/AppApi.java`, DB: `src/main/resources/db/migration/V1__app_service.sql`(= `schema.sql`)

## 학습 데이터 후보 내보내기 (관리자, S15P31E109-278)
```sh
APP_DB_URL=… APP_DB_USER=… APP_DB_PASSWORD=… java -jar target/app-service-0.1.0-SNAPSHOT.jar --app.export-to=<빈 폴더>
```
- **학습 동의가 켜진(최신 동의 이력 기준) 기록**의 **가장 최근 사용자 단계 수정**만 내보냅니다. 동의를 철회한 기록과 단계를 확정하지 않은 기록은 빠집니다.
- 기록마다 `<record_id>.csv`(헤더 정확히 `start_s,end_s,label`, 초 단위 소수 셋째 자리)와 `manifest.csv`(앱 사용자 id, 요리, 날짜, 단계 버전, 고친 수, 틀렸어요 수, 동의 순번, 파일 sha256)를 씁니다.
- 성격은 **`app_user_edit_candidate`(앱 사용자 수정 후보)**입니다. `labels_<작성자>.csv`나 팀 합의본 `labels.csv`가 아니며, Dataset에 넣을 때는 사람 검수 절차를 따로 거칩니다.
- 비어 있지 않은 폴더에는 쓰지 않습니다(이전 결과 덮어쓰기 방지). 영상 원본 연결은 `request_id`(업로드 연동 후)로 합니다.

## 학습 동의 영상을 로보터블에 전달 (S15P31E109-562)

앱 사용자가 영상마다 학습에 동의하고 "로보터블에 보내기"를 누르면, 영상은 request-service(`/api/v1/uploads` 조각 업로드)에 올라가고 이 서비스는 **어느 기록의 영상인지와 언제 지울지**를 맡습니다. 영상 바이트는 이 서비스에 오지 않습니다(두 서비스는 DB도 OS 사용자도 다릅니다). 동의 문구와 보관기간은 개인정보처리방침 5·6번과 같습니다.

```mermaid
flowchart LR
  A[앱] -- "1 업로드 세션 만들기 (로그인 토큰)" --> R[request-service]
  A -- "2 PUT /records/{id}/video {upload_id} (첫 조각 전)" --> S[app-service]
  S -- "내부 API: 업로드 주인·크기·sha256 확인" --> R
  A -- "3 조각 업로드·확정" --> R
  O[운영자] -- "4 --app.export-videos-to=폴더" --> S
  S -- "내부 API: 영상 바이트" --> R
  S --> F[폴더: 기록마다 .mp4 + .csv, manifest.csv]
  S -. "동의 철회·계정 삭제 즉시, 내보낸 지 30일 뒤: 삭제" .-> R
  S -. "같은 때: 폴더의 .mp4 삭제" .-> F
```

| 단계 | 하는 일 | 코드 |
|---|---|---|
| 등록 | `PUT /records/{clientId}/video {upload_id}`. 업로드 주인이 호출한 사람이고 최신 동의가 켜져 있어야 합니다. 같은 기록에 새 업로드를 등록하면 이전 것은 밀려나 지워집니다. 오류는 `{"error": 코드}` | `VideoApi` |
| 내보내기 | 지금 학습 가능(최신 동의 켜짐·탈퇴 안 함)하고, 확정된 단계 버전과 확정된 영상이 있는 기록마다 `<record_id>.mp4`, `<record_id>.csv`(헤더 `start_s,end_s,label`), 그리고 해시가 든 `manifest.csv`. 영상 바이트의 sha256을 다시 계산해 등록된 값과 맞을 때만 넣고, 철회·삭제된 기록과 확인하지 못한 기록은 뺍니다. 이미 완료된 영상 내보내기에 든 영상은 다시 넣지 않습니다(`--app.export-videos-again=true`면 넣음) | `VideoExport`, V20 `begin_video_export` |
| 기록 | `export_batch`(종류 `candidate_video`)와 `export_item`(기록마다 `.csv`·`.mp4` 두 개). 철회 뒤에는 기존 `export_action_needed`에 나옵니다. 서버 폴더의 사본을 지운 시각은 `export_item.server_deleted_at`(관리자 `GET /admin/exports/{id}`에도 나옴) | V14, V20 |
| 삭제 | 동의 철회·기록 삭제·계정 삭제가 커밋되면 바로, 그리고 5분마다 `VideoRetention`이 request-service의 업로드와 폴더의 `.mp4`를 지웁니다. 내보낸 지 30일(`app.video.retention-days`)이 지난 영상, 올리다 만 영상(확정 안 됨, 2일), 새 업로드에 밀려난 영상도 같습니다. 지웠다고 확인한 뒤에만 표시하므로 request-service가 꺼져 있으면 다음 번에 다시 합니다. 지우는 곳은 내보내기 뿌리 폴더(`app.video.export-root`) 아래의 `<uuid>.mp4`뿐입니다 | `VideoRetention` |

```sh
# 서비스가 켜져 있으므로 포트가 겹치지 않게 --server.port=0. 환경 파일의 값(APP_DB_*, REQUEST_SERVICE_URL, REQUEST_SERVICE_KEY)이 필요합니다.
sudo -u robotable-app bash -c 'set -a; . /etc/robotable-app/app-service.env; set +a;
  /usr/bin/java -jar /opt/robotable-app/app-service.jar --server.port=0 --app.export-videos-to=/srv/robotable-app/exports/20261115'
```

- 켜는 방법: app-service 환경 파일에 `REQUEST_SERVICE_URL`(`http://127.0.0.1:8000`)과 `REQUEST_SERVICE_KEY`, request-service 환경 파일에 같은 값의 `SERVICE_INTERNAL_KEY`. 둘 중 하나라도 없으면 등록은 503 `video_delivery_off`이고 아무것도 지우거나 가져가지 않습니다.
- 폴더는 새 폴더여야 하고 `/srv/robotable-app/exports` 아래에서만 받습니다(그래야 30일 뒤 지워집니다). 영상 사본을 지우면 폴더의 `.csv`·`manifest.csv`는 남고, 전달받은 쪽 사본은 운영자가 `action-needed` 목록을 보고 제외·삭제를 요청합니다.
- 시험: `VideoDeliveryIntegrationTest`(등록 검사, 내보내기 파일·manifest·항목 기록, 철회 즉시 삭제, 30일, 계정 삭제, request-service 중단 뒤 재시도, 올리다 만 영상, 지우는 범위 제한). 실제 request-service 쪽은 그 프로젝트의 `DeliveryIntegrationTest`.

## 수집 현황 지표 내보내기 (관리자, S15P31E109-293)
```sh
APP_DB_URL=... APP_DB_USER=... APP_DB_PASSWORD=... java -jar target/app-service-0.1.0-SNAPSHOT.jar --app.metrics-to=<빈 폴더>
```
- `metrics.csv` 한 파일에 **주별 합계와 total 행만** 씁니다. 열: 새 가입자, 기록, 업로드한 기록, 업로드 분, 학습 동의 기록, 단계 확정 기록, 단계를 고친 기록.
- 닉네임·owner_id·기록 id·요리 이름은 쓰지 않습니다. 주는 월요일 시작, 가입은 서울 시각 기준입니다.
- 업로드 규격 통과율은 request-service 기록이 필요해 여기서 계산하지 않습니다.
- 사용 지표 열(S15P31E109-295, 기존 열 뒤에 추가): `active_users`(그 주에 기록한 사용자), `returning_users`(그 주와 바로 전 주 모두 기록한 사용자), `review_candidate_records`(최신 동의가 학습 허용이고 확정 단계가 있는 기록, 검수 후보 내보내기와 같은 조건), `mission_completions`·`mission_users`(그 주 미션 완료 수와 완료한 사용자).
- `total` 행의 `active_users`·`mission_users`는 전체 기간의 서로 다른 사용자 수이고, `returning_users`는 주 단위에서만 의미가 있어 비워 둡니다.
- 앱 설정에서 "팀 앱 서비스"를 켠 사용자의 기록만 서버에 오므로, 휴대폰에만 있는 기록은 이 숫자에 들어가지 않습니다.

## 앱 평가 모달 결과 (S15P31E109-516)

사용자가 구간 나누기·라벨 결과를 평가한 것을 원본 그대로 쌓고(V12 `result_rating`, 수정 금지), 모델 개선 파이프라인이 꺼내 쓰게 합니다.
- 앱: `POST /records/{clientId}/ratings`. 점수, 이유 코드, 고치기 전 초안(`draft_steps`), 평가한 단계 버전, 고친 동작, 결과 조건(모델·지시문·파이프라인 버전)을 보냅니다. 같은 `client_rating_id`는 한 번만 저장됩니다.
- 출처는 항상 `app_user_rating`이고 사람 검수 정답이 아닙니다. 평가 시점의 학습 동의를 서버가 남깁니다.
- 운영자: `GET /admin/ratings/export`(뷰 `rating_export`). **지금** 학습 동의가 켜진 기록만, 닉네임·owner_id 없이 나옵니다.
- 계정 삭제 때 평가도 지웁니다.

## 요리 영상 리워드 (현금성 포인트, S15P31E109-484)

업로드·분석이 끝난 기록을 내면 포인트(1P = 1원)를 적립하고 본인 계좌로 출금합니다. 규칙은 DB(`V11__reward.sql`, 설계·검증 `db/prototypes/reward_payout_v1/`)가 지키고, Java는 호출과 응답만 맡습니다. **기본은 꺼져 있고, 실제 지급사는 연결하지 않았습니다**(법·세무 확인 전, `LEGAL_TAX.md`).

| 환경 변수 | 뜻 |
|---|---|
| `REWARD_ENABLED` | `true`일 때만 `/rewards`·`/admin/rewards`가 열립니다(아니면 503 `rewards_closed`) |
| `REWARD_PAYOUT_PROVIDER` | `none`(기본, 승인된 출금을 보내지 않음) 또는 `mock`(돈이 움직이지 않는 시험용) |
| `REWARD_ACCOUNT_KEY` | 계좌번호·예금주 암호화 키, base64 32바이트. 다른 키와 같이 쓰지 않습니다 |
| `REQUEST_SERVICE_URL` | 영상 sha256·길이를 읽을 request-service 주소. 사용자 로그인 토큰을 그대로 넘깁니다 |
| `REWARD_MIN_PAYOUT` | 최소 출금 포인트(기본 5000) |

- 사용자: `GET /rewards/me`, `POST /rewards/submissions {client_id}`, `PUT /rewards/payout-method`, `POST /rewards/payouts {amount}` (`Idempotency-Key` 헤더 필수).
- 운영자: `/admin/rewards/...`의 캠페인 생성, 검수 목록·승인·거절·회수, 계좌·성인 확인 기록, 출금 승인·취소, 조정, 보류 해제·송금 즉시 실행, 대사입니다. 운영 로그인 토큰의 `roles`에 ADMIN이 있어야 합니다(로컬 `dev-header`는 `APP_DEV_ADMIN_OWNERS`).
- **금액:** 기본 리워드는 건당 1,000P입니다(2026-11-09 장효준 지시, 캠페인 `base_points`). 추가 리워드(7일 달성·커뮤니티 인기·외부 플랫폼 조회수)는 운영자가 근거를 확인한 뒤 `/admin/rewards/bonuses`로 줍니다. 금액·기준은 아직 정하지 않아 서버가 계산하지 않으며, 같은 달성에는 한 번만, 한 건 5만P 이하입니다. 근거 조회는 `/admin/rewards/users/{id}/evidence`입니다.
- 계좌·성인 확인은 본인인증 연동 전까지 운영자가 기록합니다. 매일 04:40(서울)에 보류 해제, 1분마다 승인된 출금을 지급사로 보냅니다.
- 출금 보내기(S15P31E109-558): 승인 → 보내는 중(`sending`) 선점은 DB 함수 `reward.claim_payout`(V17)이 하고, 행을 실제로 바꾼 한 쪽만 지급사에 보냅니다(1분 작업과 운영자의 "지금 보내기"가 같은 출금을 두 번 보내지 않습니다). `sending`에 10분 넘게 머문 출금(서버가 멈췄거나 지급사 오류)은 같은 출금 번호(지급사의 멱등키)로 지급사에 다시 묻고, 답이 오면 `paid`/`failed`로 닫습니다. 답 없이 `failed`로 돌리지 않습니다(이미 지급됐을 수 있고, `failed`는 포인트를 돌려줍니다). 보내는 중 계좌가 바뀌어 다시 물을 수 없는 출금과, 1시간 넘게 남은 출금은 대사(`/admin/rewards/reconcile`)의 `stuck_sending`에 나오며 운영자가 정리합니다.
- 계정 삭제: 리워드 기록이 있으면 지급 근거(원장·제출·그 기록과 동의 이력)를 남기고, 닉네임·owner·기록 이름은 `deleted-…`로 바꾸며, 계좌는 지웁니다. 탈퇴하면 추가 리워드의 근거 주소·메모, 음성 사용 기록(`tts_usage`)도 지웁니다. 진행 중인 출금이 있으면 409입니다.

## 정해야 할 것 (장효준님과)
**합의됨(2026-10-28):** 별도 Spring 서비스, 같은 PostgreSQL에 `app_service` 스키마, 같은 `owner_id`, 사용자 단계 수정은 앱 서비스 담당.

1. **인증:** request-service 운영 인증과 같은 방식인지(지금은 시험용 Basic만 있음). 같은 `owner_id`를 어떻게 발급할지.
2. **구현 위치:** 둘 중 하나입니다.
   - request-service에 모듈로 넣기
   - 같은 DB를 쓰는 별도 Spring 서비스(포트 예: 8010)

   팀 규칙상 남의 폴더는 직접 고치지 않으므로, 별도 서비스가 협업하기 쉽습니다.
3. **업로드 제한:** 요리 영상(5~20분)에 맞게 늘리는 범위. Nginx 34MB도 함께 조정해야 합니다.

## 다음 단계 (합의 후 별도 Task)
1. Spring Boot 뼈대와 DB 마이그레이션, 그리고 `POST /records/{id}/steps` 먼저 구현. 팀 데이터에 가장 직접 도움이 됩니다.
2. 사용자·기록·점수, 미션, 랭킹 순서로 구현합니다.
3. 앱 연결: 지금 기기 안에서 계산하는 랭킹·미션을 서버 값으로 바꿉니다. 서버가 없으면 지금처럼 기기 계산을 씁니다.
4. 배포: 진미리님께 `/api/app/` 경로를, 서버 실행 방식은 장효준님과 같은 systemd로 요청합니다.

## 확인한 범위
- `openapi.yaml`: OpenAPI 3.0 문법 검사 통과(`swagger-cli validate`). 서버가 없어 실행 검증은 하지 않았습니다.
- `schema.sql`: 일회용 PostgreSQL 16 컨테이너에 적용해 성공했고, 확인 후 컨테이너를 지웠습니다. 운영 DB에는 적용하지 않았습니다. 시험 결과는 다음과 같습니다.
  - 주간 점수 뷰: 기록 100 + 미션 150 + 배지 50 → `weekly_score` 250(배지 제외)
  - 같은 미션 보상 두 번 넣기 → `UNIQUE (user_id, dedupe_key)`로 거부
  - 수요일 날짜로 미션 주 시작 넣기 → 월요일 검사로 거부

## 휴대폰 숏폼 올리기와 음성 (S15P31E109-397·534)

`POST /api/app/v1/publish/short` (multipart). 폰은 영상 전체(수백 MB)를 올리지 못하므로, 단계마다 영상의 한 대목에서 뽑은 짧은 장면 묶음을 보내면 서버가 움직이는 숏폼(720x1280, 30fps)으로 이어 준다.

| 필드 | 뜻 |
| --- | --- |
| `dish`, `minutes`, `label` | 요리 이름(1~40자), 분, 단계 이름(단계마다 하나, 1~10개) |
| `style` | `retro`(레트로 예능), `magazine`(매거진 커버), `neon`(네온 야식), `counter`(큰 숫자 카운터), `sticker`(스티커 라벨), `polaroid`(폴라로이드), `timeline`(진행 타임라인), `wide`(와이드 스트레치). 옛 앱의 `speed`·`vlog`·`diet`·`meme`·`info`·`story`도 받는다(아래 표). 모르는 값·빈 값은 `retro` |
| `frame_0 … frame_9` | 단계 번호가 이름에 들어간 장면 파일을 단계마다 1~24개, 재생 순서대로. 2장 이상이면 움직이는 클립, 1장이면 사진 한 장이 천천히 커진다. JPEG/PNG, 한 장 5MB 이하, 전체 240장·60MB 이하 |
| `image` | 옛 앱: 단계마다 사진 하나. 단계에 `frame_i`가 없을 때만 쓴다 |
| `hook`, `cta`, `mark` | 사람이 쓴 한 줄 소개(있으면 디자인의 작은 제목줄을 대신한다, 비우면 디자인의 기본 문구), 마무리 한 줄(자리가 있는 디자인에만), 쿠킹테이블 표시 |
| `level`, `serv`, `date`, `at` | 난이도, 인분, 요리한 날(YYYY-MM-DD), 각 단계가 영상에서 시작하는 초. 없어도 된다 |
| `voice` | 비우거나 `off`: 무음. `on`: 스타일 기본 목소리. Chirp3-HD 이름(`Aoede`, `Puck` …): 그 목소리 |

응답에 `moving`(움직이는 단계 수), `seconds`, `voice`(말이 실제로 들어갔는지), `voice_status`(`ok`·`partial`·`limit`·`error`·`off`), `voice_name`이 들어 있다.

### 스타일 8가지와 글꼴 (S15P31E109-747)

제품 책임자가 승인한 시안 8가지(`C:\qa_vid\preview\mock.py`, 720x1280)로 숏폼 스타일 6가지를 바꿨다. 카드는 서버가 그린 투명 PNG이고, 폰(ffmpeg)과 브라우저(`POST /publish/short/cards`)가 같은 카드를 쓴다. 그리는 곳은 `ShortLooks`(디자인 8개), `ShortCanvas`(글자 맞춤·빛번짐·진행 점 도구), `ShortFonts`(글꼴), 모양·속도·말투 표는 `ShortRender.Look`이다.

| `style` | 이름 | 한 단계 길이 | 영상 칸 | 말투(목소리·자막 말) | 옛 앱 이름 |
| --- | --- | --- | --- | --- | --- |
| `retro` | 레트로 예능 | 1.8초 | 전체 | `speed` | `speed` |
| `magazine` | 매거진 커버 | 3.0초 | 전체(15 % 어둡게) | `story` | `story` |
| `neon` | 네온 야식 | 2.8초 | 전체(45 % 어둡게) | `vlog` | |
| `counter` | 큰 숫자 카운터 | 2.4초 | 전체 | `info` | `diet` |
| `sticker` | 스티커 라벨 | 2.0초 | 전체 | `meme` | `meme` |
| `polaroid` | 폴라로이드 | 3.2초 | 정사각형 창 (60, 260, 600x600) | `vlog` | `vlog` |
| `timeline` | 진행 타임라인 | 2.6초 | 전체 | `info` | `info` |
| `wide` | 와이드 스트레치 | 2.2초 | 전체 | `speed` | |

- **진행 표시는 카드 안에 있다.** `timeline`은 단계 수만큼 점을 그리고(첫 장면 0개, 단계 i는 i개, 마무리는 전부 채움), 점이 많으면 크기를 줄여 가로 60~660 안에 둔다(20개까지 시안의 반지름 11 px, 40개는 5 px). `retro`는 위쪽 노란 막대가 단계마다 한 칸씩 차오른다. 그래서 `/publish/short/cards`의 `bar`는 모든 스타일에서 `null`, `bar_height`는 0이다(옛 브라우저는 막대를 덧그리지 않는다). 단계 수 상한(10개)은 그대로다.
- **글자는 폭에 맞춘다.** 시안의 위치를 그대로 쓰되, 글자는 폭 안에서 줄이거나 줄바꿈한다(한 줄로 조금 줄여 들어가면 한 줄, 아니면 줄 수를 늘려 큰 글씨부터). 40자 요리 이름은 큰 제목에서 잘리지 않고, 단계 이름이 아주 길면 마지막 줄을 "…"로 줄인다. 시험은 그려진 모든 글자의 자리가 화면 안인지 `ink` 상자로 확인한다.
- **말투는 바꾸지 않았다.** 자막 말(`ShortCaptions.spoken`)과 목소리(`ShortVoice`)는 옛 여섯 말투 그대로이고, 새 스타일은 위 표의 말투를 이어받는다(앱 `stylecore.ts`의 `PERSONA`와 같다. `ShortLooksTest`가 앱 파일을 읽어 비교한다). 옛 앱이 `speed` 같은 옛 이름을 보내면 모양은 새 스타일로, 말투·목소리·속도는 그 옛 이름 그대로다. 응답의 `style`은 그려진 새 이름이다.
- **시안과 다른 점.** 조리 시간으로 읽히는 말("10분 컷", "10분 레시피")은 "촬영 영상 N분"으로(영상 길이일 뿐 실제 조리 시간이 아니다), 시안이 손으로 쓴 영어 제목(RISOTTO)은 요리 이름으로, 시안의 "No.13"은 요리한 날의 일(`date`가 없으면 생략)로 바꿨다. `hook`·`cta`·`mark`는 시안에 없어서 자리가 있는 곳에만 넣었다.

**글꼴과 라이선스.** 제목·단계 번호·"완성!"은 리틱체(REATIC Bold·NarrowBold·WideBold), 작은 설명은 Pretendard로 그린다. 리틱체 라이선스(`src/main/resources/fonts/REATIC-LICENSE.txt`)는 이미지·영상에 쓰는 것은 상업적으로도 자유롭지만 **글꼴 파일의 재배포·임의 수정(서브셋 포함)·판매를 금지**한다. 그래서:
- TTF 3개는 받은 파일 그대로(바이트 동일) 서버 리소스 `fonts/`에만 둔다. 이 서버는 정적 파일을 내보내지 않고(`127.0.0.1`에만 열고 `/api/app/`만 프록시), 앱 번들·웹에도 넣지 않는다.
- `ShortFontsTest`가 원본 SHA-256과 비교해 수정·서브셋을 막고, 앱 폴더에 리틱체 파일이 없음을 확인한다.
- 리틱체에 없는 글자(예: "é", "★", "→")는 글자마다 Pretendard로 대신 그리고, Pretendard에도 없으면(예: "─", 이모지) 네모 대신 그리지 않는다. 시스템 글꼴에는 기대지 않아서 서버와 개발 PC에서 같은 그림이 나온다. 한글 11,172자는 세 글꼴 모두 있다.
- 브라우저는 서버가 그린 카드 그림을 쓰므로 글꼴이 필요 없다. 서버에 닿지 못할 때만 브라우저가 Pretendard로 단순 자막을 직접 그린다.

**눈으로 보기(평소에는 건너뜀).** 시안과 같은 요리·같은 배경으로 8가지 카드를 판으로 내보낸다:
`./mvnw.cmd test -Dtest=ShortSheetsTest "-DshortSheets=<폴더>" "-DshortFrames=<f30·f120·f250·f520.png 폴더>"`(프레임을 안 주면 코드로 그린 가짜 팬 사진). 앱 스타일 고르기 화면의 미리보기(144x256 JPEG)는 `"-DshortThumbs=<폴더>"`로 만든다.

**음성(Google Cloud Text-to-Speech, Chirp3-HD 한국어).** 자막과 같은 말을 단계마다 한 문장씩 읽는다. 어떤 이유로든 실패하면 무음 숏폼이 나온다.
- 서버 환경 변수: `GOOGLE_TTS_API_KEY`(없으면 늘 무음, 값은 어디에도 남기지 않는다), `TTS_CHARS_PER_DAY`(하루 전체 글자 한도, 기본 20000), `TTS_CHARS_PER_USER_DAY`(사람당, 기본 4000). 한도 0은 끄는 것과 같다.
- 보낸 글자 수는 `tts_usage`(V10)에 남는다(글은 저장하지 않는다). 같은 목소리·같은 말은 기억해서 다시 부르지 않는다.
- 말은 어느 스타일에서도 빨리 감지 않는다(S15P31E109-962). 말이 칸보다 길면 말이 끝날 때까지 그 칸을 늘리고(최대 1.5초, `ShortRender.STRETCH`), 마무리 칸은 마지막 말 뒤에 0.5초(`END_REST`)를 더 둔다. 그래도 안 들어가는 아주 긴 말은 앞 말이 끝난 뒤에 시작해서 겹치지 않는다. 칸 길이와 말 시작 시각은 `ShortRender.pace`가 정하고(`ShortPaceTest`), 서버가 원본에서 장면을 자를 때는 가장 긴 칸(`longestSlot`)만큼 자른다.
- 말하는 빠르기는 `ShortVoice.rate`다: 예능(`speed`) 1.1, 브이로그·스토리 0.92, 나머지(밈·레시피·깔끔) 1.0. 소리를 바꾸는 곳은 `ShortRender.audioInput`과 `ShortRender.prepare`의 소리 줄 부분뿐이다.

## 인스타그램 카드뉴스 (S15P31E109-870)

`POST /api/app/v1/publish/cards` (multipart). 폰이 Pretendard 로 직접 그리던 4:5 카드를 숏폼과 같은 8가지 디자인으로 서버가 그린다. `CardLooks`가 `ShortLooks`와 같은 색·글꼴(리틱체는 제목·단계 번호·"완성!")·그리기 도구(`ShortCanvas`, 720x900 좌표를 1.5배로 그려 1080x1350)로 8가지를 4:5 사진 카드로 옮겼다. 리틱체 글꼴 파일은 서버 밖으로 나가지 않고 앱은 서버가 그린 JPEG만 받는다.

| 필드 | 뜻 |
| --- | --- |
| `dish`, `minutes`, `mark`, `style`, `hook`, `cta`, `level`, `serv`, `date`, `at` | `/publish/short`와 같다(옛 스타일 이름도 받는다). `hook`이 있어도 표지에는 단계 수가 보인다 |
| `label` | 단계 이름, 단계마다 하나, 1~30개 |
| `photo_0 … photo_N` | 단계 사진(JPEG/PNG, 한 장 5MB 이하, 전체 60MB 이하, 2,400만 화소 이하). 사진이 없는 단계는 건너뛰면 어두운 바탕에 글만 그린다 |
| `image` | 옛 방식: 단계마다 하나(`label`과 같은 수). `photo_i`가 우선 |
| `cover` | 표지 사진(없으면 마지막 단계 사진) |

카드는 표지 → 단계마다 한 장 → 마무리(완성! + `mark`일 때 작은 "쿠킹테이블로 만든 레시피")이고 **최대 10장**(인스타그램 캐러셀 한도)이다. 단계가 8개를 넘으면 이웃한 두 단계를 합친 이름이 가장 짧은 쪽부터 하나로 합쳐 8장으로 만든다(`"물 · 면"`, 사진은 합친 마지막 단계의 것, 번호는 카드 기준). 응답은 `cards[]`(`kind`·`step`·`from`(합친 원래 단계 번호)·`media_id`·`url`·`bytes`), `steps`(받은 단계 수)·`shown`(단계 카드 수)·`merged`다.

카드는 `publish_media`에 **JPEG**로 보관한다(인스타그램 API는 JPEG만 받는다). id는 `ca4d5e10`으로 시작하는 32자 16진수라서 같은 사람이 한 시간 뒤에 다시 그릴 때 그 사람의 오래된 카드를, 매일 04:40(KST)에 하루 지난 카드를 지운다(블로그 사진은 그대로 둔다). 인스타그램에는 `POST /publish/instagram/carousel`에 `image` 대신 카드의 `media_id`를 순서대로 여러 번 보낸다: 사진을 다시 올리지 않고, 올리다 실패해도 카드는 지워지지 않는다. 내 JPEG 카드가 아닌 id는 404다.

## 오류 리포트 (S15P31E109-537)

생성(숏폼, 카드뉴스, 게시물 글, 단계 읽기, 외부 게시)이 실패하면 무엇이·언제·왜 실패했는지 `app_service.error_report`에 한 줄 남고, 관리자 대시보드의 「오류 리포트」 화면이 같은 오류끼리 묶어 보여 준다. 사용자 id·닉네임·토큰은 저장하지 않는다.

| 누가 남기나 | 무엇이 남나 |
| --- | --- |
| 서버(`ErrorReports`) | 요청을 처리하다 난 예외. 500대는 모든 주소에서, 400대는 생성 주소(`/publish`, `/read`)에서만. 401·403·404는 남기지 않음. 응답은 바꾸지 않음 |
| 앱(`POST /api/app/v1/client-errors`) | 앱이 보낸 실패 보고. 새 선택 필드 `feature`(short·card·post·read·publish), `record_id`(앱의 기록 id), `status`(앱이 받은 응답 코드) |

- 같은 오류의 기준(묶음): 서버 기록은 주소·응답 코드·예외 종류·코드 위치가 같을 때, 앱 보고는 위치·메시지(숫자는 무시)가 같을 때.
- 관리자 API: `GET /api/app/v1/admin/error-reports?days=14`, `PATCH /api/app/v1/admin/error-groups/{fingerprint}`(본문 `{"status":"new|seen|fixed","note":"..."}`). 머리말 `X-Admin-Key`가 환경 변수 `APP_ADMIN_KEY`와 같아야 한다. `APP_ADMIN_KEY`를 비워 두면 두 주소는 404로 답한다(꺼짐).
- 고침(`fixed`)으로 표시한 뒤 같은 오류가 또 나면 목록에서 `reopened`(다시 발생)로 보인다.
- 넘침 방지: 1분에 120줄까지만 남긴다. 기록이 실패해도 원래 요청의 응답은 그대로다.
- 바깥 서비스가 막힌 일(S15P31E109-769)은 아래 "외부 서비스 만료·한도" 절의 규칙으로 따로 남는다(단계 `provider:서비스:종류`, 1분 120줄 한도에 세지 않음).
- DB 설치 없이 로컬에서 띄우기: `./mvnw.cmd test-compile exec:java "-Dexec.mainClass=com.robotable.app.LocalDevRun" "-Dexec.classpathScope=test"` (127.0.0.1:8010, 관리자 키 `local-admin`, 끄면 자료가 사라짐).
- 숏폼 QA 시험(실제 ffmpeg, 약 2분, 유료 호출 없음): `./mvnw.cmd test -Dtest=QaShortGenerationTest -Dqa=true` → 결과표 `target/qa-short-report.md`.

## 외부 서비스 만료·한도 (S15P31E109-769)

인스타그램·Anthropic·유튜브·구글 음성이 만료되거나 한도가 차면 사용자는 쉬운 말로, 운영자는 관리자 오류 리포트에서 알게 한다. 날짜별 점검표는 [docs/ops/service-expiry-checklist.md](../../docs/ops/service-expiry-checklist.md)에 있다. 판별 규칙은 한 곳(`ProviderIssue`)에 있다.

| 서비스 | 막히는 때 | 앱이 받는 것 | 앱이 하는 말 |
| --- | --- | --- | --- |
| 인스타그램 | 연결(Meta 장기 토큰)이 약 60일 뒤 끝남. 서버가 갱신하지 못함 | `GET /publish/instagram/status`의 `expired`·`reconnect_soon`(끝나기 7일 전부터)·`days_left`·`expires_at` | "인스타그램 연결이 N일 뒤 끝나요 · 다시 연결", 끝난 뒤 "인스타그램 연결이 끝났어요" |
| Anthropic | 크레딧 소진·결제 문제 | `POST /read/steps` 200·`ok:false`에 `provider_error.code = provider_billing` | "AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요." |
| Anthropic | 키 거절(401·403) | `provider_auth` | 위와 같음 |
| Anthropic | 429·529 | `provider_rate_limited`·`provider_overloaded` | "지금 사용자가 많아요. 잠시 뒤 다시 해 주세요." |
| YouTube | 하루 올리기 한도(403 `quotaExceeded`·`dailyLimitExceeded`) | `POST /publish/google/youtube`가 429 `{"error":"youtube_quota"}` | "오늘 유튜브 올리기 한도가 다 찼어요. 내일 다시 해 주세요." |
| Google 음성 | 결제·한도·키 문제로 목소리가 안 나옴 | `POST /publish/short` 응답의 `voice_status`(`error`·`partial`)와 `voice_notice` | "목소리를 만들지 못해 소리 없이 만들었어요" |

- **인스타그램 만료일**: 연결 때 Meta가 준 `expires_in`(초)로 저장하고, 주지 않으면 연결 시각 + 60일 − 2일 여유다(전에는 주지 않으면 3650일이었다). 이미 저장된 행은 마이그레이션 없이 코드로 바로잡는다: 읽을 때(상태·게시) 끝 시각을 `min(저장된 값, 연결한 때 + 60일)`로 셈하고(`InstagramPublish.effectiveEnd`), 서비스가 시작할 때마다(`ApplicationReadyEvent`) 연결 + 60일보다 늦은 인스타그램 행 하나짜리 조건부 `UPDATE`로 그 행의 날짜를 고친다(`correctOldEnds`: 토큰 칸·다른 서비스 행·이미 맞는 행은 그대로라 몇 번을 돌려도 같다. 실패하면 로그만 남고 읽을 때의 셈이 이미 맞다). 상태 API는 남은 시간을 버림하지 않고 끝 시각과 직접 견줘 끝난 즉시 `connected:false`·`expired:true`가 된다. Meta가 토큰 자체를 거절(오류 190)하면 그 연결도 끝난 것으로 표시한다.
- **판독 횟수**: 이번 변경은 셈을 바꾸지 않는다. 거절된 판독도 예약된 한 번으로 센다(장애 동안 시도마다 횟수가 줄어드는 문제는 그대로이며, 고치려면 거절된 행을 세지 않는 별도 결정이 필요하다).
- **관리자 오류 리포트**: 위 실패는 `error_report`에 단계 `provider:<서비스>:<종류>`(예: `provider:anthropic:billing`, `provider:youtube:quota`, `provider:google_tts:billing`)로 남아 같은 서비스·종류끼리 한 묶음이 된다. 묶음마다 10분에 한 줄만 남기므로 "몇 번"은 10분 칸의 수이고 처음·마지막으로 난 때가 막힌 기간이다. 외부 알림 서비스는 쓰지 않는다. 사용자·요청 내용·키는 남기지 않는다.
- 시험(유료 호출 없음): `ProviderIssueTest`(SDK 예외·YouTube·구글 음성 답 분류), `InstagramExpiryTest`(만료일·끝 시각 셈), `ShortVoiceTest`, `ProviderFailureIntegrationTest`(임시 PostgreSQL, 가짜 Google 서버, 조건부 UPDATE 실행·재실행).

## 서버 실행

서버에 올리는 순서와 준비물은 [deploy/README.md](deploy/README.md)(S15P31E109-305)에 있습니다. 운영은 `APP_AUTH_MODE=prod-jwt`, 포트 8010, Nginx `/api/app/`.
