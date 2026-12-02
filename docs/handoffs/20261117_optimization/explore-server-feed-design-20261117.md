# 둘러보기 서버 피드 설계 (S15P31E109-912)

작성 2026-11-17 새벽(KST). 읽은 범위는 `origin/master` = `bae1f54e51` 코드와 운영 서버 읽기 전용 조회(DB는 `default_transaction_read_only=on`, nginx 설정, 디스크 크기)이다. 코드·DB·배포는 바꾸지 않았다.
목적: 앱 둘러보기 탭에서 다른 참여자의 요리 영상을 서버 목록(커서 쪽 나눔, 무한 스크롤)으로 보여 준다. 독자: 오늘 구현·배포할 팀원과 결정권자(장효준).

---

## 0. 반영한 사용자 결정과 남은 결정

**이미 정한 것(이 문서가 따르는 전제)**
- D1. 앱 사용자는 모두 모집 링크로 들어온 참여자다. 그래서 **둘러보기 공유는 기본으로 동의한 것으로 보고, 기록마다 새 동의 화면을 두지 않는다.** 대신 ① 본인이 기록을 둘러보기에서 숨기는 스위치(opt-out), ② 기록 삭제·계정 삭제 시 피드에서 즉시 제외, ③ 관리자 숨김을 둔다.
- D2. **병합과 배포를 오늘 15:00 QA 전에 끝낸다.** 그래서 Flyway는 추가만 하는 마이그레이션 하나(V53)이고, 서버에 이미 있는 원본 영상을 재사용하며, 관리 기능은 본인 숨김과 관리자 숨김만 둔다.
- D3. 앱에 들어 있는 팀 영상 9편은 서버로 옮기고 로그인한 사람만 받게 한다.

**알려 두는 위험(결정은 이미 내려졌으므로 확인만 권함)**
- R1. **동의 문구가 "다른 참여자에게 보여 줌"을 담고 있지 않다.** 운영 중인 참여 동의(`participation_document` `online-2026-11-13-v1`, 운영 DB에서 읽음)는 "로보터블의 요리 로봇 연구와 앱 개선에 활용"이라고만 적었다. 개인정보처리방침(`infra/network/server/www/legal/privacy.html` 74행)은 "올린 영상 원본은 요리 단계를 나누는 데 쓰며, 로보터블 등 다른 곳에는 7번에 적은 경우가 아니면 보내지 않습니다"라고 적었다. 이 기능은 이 문장들과 다르게 쓰는 것이다. D1은 그대로 따르되 **방침 3·6번에 "둘러보기 공개, 숨기는 방법, 삭제 시 제외"를 한 단락 추가하고 앱 첫 진입 때 한 번 알리는 것**을 권한다. 법적 판단이 필요한지는 결정권자가 확인해야 한다.
- R2. 원본 영상에는 얼굴·집 안 모습이 담겼을 수 있다. 방침 73행은 "얼굴·다른 사람·주소가 나오지 않게 찍어 주세요"라고만 안내했고 서버는 검사하지 않는다. 오늘 첫 공개 전에 관리자가 34편을 한 번 훑어보고 문제 있는 영상을 숨기는 것을 권한다(5.4절 관리자 숨김으로 가능).
- R3. 팀 영상 9편 가운데 5편은 이전 시안(`design_proposals/explore-without-bundled-videos.html`)에 "유튜브 출처·출처 미확인"으로 적혀 있다. D3(로그인한 사람만)로 정했으므로 공개 웹 주소에는 두지 않는다.

**오늘 결정해 주셔야 할 것**
1. **로그인하지 않은 웹 방문자에게 무엇을 보여 줄지.** 권장안은 지금의 공개 4편(`feed.web.ts`)을 "로그인하면 다른 참여자 요리를 볼 수 있어요" 안내와 함께 보여 주는 것이다. 다른 선택지는 안내만 보여 주는 것이다.
2. **"샘플 영상으로 체험하기"용 영상 1편을 앱에 남길지.** 남기는 쪽을 권한다. 지금 홈의 체험 버튼(`src/lib/sample.ts:8`, `(tabs)/index.tsx:48`)이 번들 영상을 쓰며, 남길 영상은 216초짜리 `03c4a9ca`(약 6MB)다. 빼면 체험도 서버에서 받아야 해서 오늘 일이 늘어난다.
3. **피드 이름 표시.** 권장안은 닉네임만 보여 주고 팀 영상은 지금처럼 "로보터블 제공"으로 적는 것이다. 다른 선택지는 팀원 이름(박재현 등)을 남기는 것이다.
4. **방침 단락 추가(R1)를 오늘 배포에 넣을지.** 넣는다면 `legal/privacy.html`의 담당이 누구인지 확인해야 한다.
5. **피드 공개를 바로 켤지, 관리자가 먼저 훑어보고 켤지(R2).** 권장안은 설정값 `app.feed.enabled`를 꺼 둔 채 배포하고, 훑어본 뒤 켜는 것이다.

---

## 1. 서버에 이미 있는 영상 자료 (운영 실측, 2026-11-17)

### 1.1 위치와 수

| 자료 | 위치 | 근거(동의) | 운영 수 | 형식 | 보관·삭제 |
|---|---|---|---|---|---|
| **AI 단계 나누기용 원본** | request-service `upload_session`/`media_input`, 파일 `/srv/robotable-request/artifacts/uploads/<id>/<n>.part` (16MiB 조각, 합친 파일 없음) | 로그인 사용자가 "단계 나누기"를 누를 때 올라감(방침 40·68행) | 살아 있는 확정 업로드 **52건, 15.5GB**. 이 중 성공한 분석에 연결된 기록 **37건**, 삭제되지 않은 기록·계정 **34건(14명)**. 폴더 전체 21GB(미확정·삭제분 포함) | 원본 그대로. 1920×1080 h264 20건, **1920×1080 HEVC 12건**, 1280×720 8건, 세로 720×1280 8건 등. 평균 200~550초 | **자동 삭제 없음.** 방침 100행: "자동으로 지우는 기능과 정해진 보관 기간이 없습니다 … 계정 삭제를 눌러도 이 원본은 바로 지워지지 않으므로 … 이메일로 요청" |
| 기록↔원본 연결 | app-service `analysis_result_binding` (`V49__analysis_result_binding.sql:3-12`) | 서버 분석 경로가 씀 | 39행, 기록 39개, 업로드 37개 | `source_upload_id`, `record_id`, `source_sha256` | 수정 금지 트리거 |
| 학습 동의 "로보터블에 보내기" 영상 | `record_video` purpose `training` (`V20__video_delivery.sql:9-21`) | 기록별 학습 동의(`consent_event`) | **살아 있는 것 0건**(삭제 6건: consent_off 4, superseded 1, record_deleted 1) | 원본 | 전달 30일 뒤, 동의 철회, 기록·계정 삭제 시 삭제(`VideoRetention.java:98-120`) |
| 모집 평가 업로드 | `record_video` purpose `evaluation` (`V38__evaluation_media_policy.sql:28-36`) | 모집 참여 동의 | **살아 있는 것 0건**(삭제 2건) | 원본 | `evaluation_expired` 등 |
| 모집 연구 보관본 | `participation_media_archive` (`V44`) | 참여 동의 "영구 보존" | **0건** | — | — |
| 기록 대표 사진 | `record_cover.jpeg` bytea (`V34__record_cover.sql:6-12`) | 본인 되살리기 용도("올린 사람만 받을 수 있고", V34 3행) | 18장, 평균 28KB. 피드 후보 34건 중 **13건만 있음** | 가로 약 480px JPEG | 기록·계정 삭제 시 함께 삭제 |
| 공개 웹 팀 영상 4편 | `/var/www/cooking_app/assets/assets/feed/*.mp4,jpg` (nginx `location /app/assets/`, 로그인 없이 공개) | 회사 제공(S15P31E109-252) | 4편 | 360p mp4, 1080px jpg | 웹 빌드와 함께 교체 |
| 앱 번들 팀 영상 9편 | 저장소 `apps/cooking_app/assets/feed/` (LFS), `src/lib/feed.ts:5-33`에서 `require()` | 팀 데이터셋 | 9편, APK 안 약 55MB | 360p mp4, 1080px jpg | 앱 빌드에 포함 |

정리하면 다음과 같다.
- **재생용 작은 사본(360p mp4)과 표지는 아직 서버에 없다.** 원본은 조각 파일이고 대부분 1080p이며 HEVC도 있다. 그대로 내보내면 웹과 일부 휴대폰에서 재생되지 않고, 한 편이 수백 MB다. 그래서 서버에서 변환해야 한다.
- 학습·평가 영상은 운영에 남은 것이 없다. **재사용할 수 있는 것은 AI 단계 나누기 원본 34건뿐이다.**
- `AppApi.java:250`의 "Videos never leave the phone" 주석은 11-14 서버 원본 분석 이후 사실과 다르다(방침 28행). 이번 작업에서 주석을 고친다.
- `record.share_mark`(`V1__app_service.sql:21`)는 "공유할 때 쿠킹테이블 표시"(워터마크) 스위치다(`card.tsx:421`). 공개 여부로 다시 쓰지 않는다.

### 1.2 원본 재사용 경로 (새 권한 없이 가능)
app-service는 이미 request-service의 내부 API로 어떤 확정 업로드든 원본 바이트를 받을 수 있다. 사용하는 코드는 `VideoStore.download(id, target, size)`(`VideoStore.java:95-110`)와 `DeliveryApi` `GET /internal/v1/delivery/uploads/{id}/content`(`DeliveryApi.java:52-57`, `UploadSessions.deliveryContent` 218-234행: 미확정·삭제 여부만 검사하고 용도는 묻지 않음)다. 운영 서버에는 ffmpeg 6.1.1이 있다(`/usr/bin/ffmpeg`). 사양은 4 vCPU, RAM 15GB, 디스크 309GB 중 249GB 여유, 조회 시점 load 0.00이다.

---

## 2. 동의·공개 범위 (D1 반영)

- **새 동의 화면 없음.** 피드에 들어가는 조건은 다음과 같다.
  - 서버 분석이 성공했고 원본이 남아 있는 기록이어야 한다(`analysis_result_binding`, 업로드가 purged가 아님).
  - 삭제(`record_tombstone`)되지 않은 기록이어야 한다.
  - 계정이 `deleted:%`가 아니어야 한다.
  - 평가 전용 기록(`evaluation_record`)이 아니어야 한다. 운영에는 0건이지만 규칙으로 막는다.
  - 본인 숨김과 관리자 숨김이 꺼져 있어야 한다.
- **"직접 나누기"로 만든 기록은 서버에 영상이 없으므로 피드에 나오지 않는다.** 이것은 정상 동작이다. 앱 문구에 "AI로 나눈 영상이 둘러보기에 보여요"를 적는다.
- **본인 숨김(opt-out).** 기록 카드(`card.tsx`)에 "둘러보기에 보이기" 스위치를 두고 기본값은 켬이다. 끄면 서버가 즉시 목록에서 빼고 재생 주소도 403을 준다. 다시 켜면 다시 보인다. 이력은 `feed_visibility_event`에 남긴다.
- **기록 삭제**(`DELETE /records/{clientId}`, `AppApi.java:288`)와 **계정 삭제**(`DELETE /me`, `AppApi.java:331`)는 피드 조회 조건(tombstone·`deleted:%`)에서 즉시 빠진다. 같은 트랜잭션 뒤 정리 작업이 360p 사본과 표지 파일을 지운다(5.3절). 원본 삭제 규칙(방침 100행)은 이번 작업에서 바꾸지 않는다.
- **관리자 숨김.** 숨긴 이유를 남기고, 되돌릴 수 있다.
- **노출하는 개인 정보.** 닉네임, 요리 이름, 길이, 단계 이름·시각, 표지, 360p 영상, 따라 한 수까지만 내보낸다. 계정 id, 기록 날짜, owner_id, 원본 해시는 응답에 넣지 않는다. 피드 항목 id는 기록 id와 다른 새 uuid로 둔다.

---

## 3. 저장과 전송

### 3.1 선택지 비교

| 안 | 내용 | 오늘 가능? | 판단 |
|---|---|---|---|
| **A. 서버가 원본을 360p로 변환(권장)** | app-service 작업기가 `VideoStore.download`로 원본을 임시 파일에 받는다. 이어 `ffmpeg -vf scale=-2:360 -c:v libx264 -preset veryfast -crf 30 -c:a aac -b:a 64k -movflags +faststart`로 변환하고, 1초 지점 장면을 `-vf scale=-2:540` JPEG로 뽑는다. 결과는 `/srv/robotable-app/feed/<feed_id>.mp4/.jpg`에 두고 임시 원본은 지운다 | 가능. 앱 수정 없이 지금 있는 34편을 바로 쓴다 | 채택 |
| B. 앱이 작은 미리보기를 따로 업로드 | 휴대폰에서 변환하고 새 업로드 경로를 만든다 | 불가. 앱 변환 모듈·업로드·QA가 필요하다 | 이후 검토 |

변환 비용은 추정치이며 실측이 필요하다. 지금 팀 360p 클립이 평균 약 6MB/240초이므로 34편(평균 약 5분)은 **약 250~350MB**다. 4 vCPU에서 1080p(HEVC 포함) 디코드 + 360p veryfast 인코드는 대략 실시간의 3~6배 속도로 예상하므로, 총 영상 약 170분이면 **30~60분**이다. 작업은 `nice -n 10`, `-threads 2`, 한 번에 1편씩 돌려 다른 서비스(분석 모델 등)를 밀어내지 않게 한다. 디스크 여유가 249GB이므로 영향은 없다.

### 3.2 전달 방법
- **오늘: Spring이 직접 보낸다(nginx 변경 없음).** `GET /api/app/v1/feed/media/{feedId}.{mp4|jpg}?exp=<unix>&sig=<hmac>`을 둔다. Spring의 `ResponseEntity<Resource>`(FileSystemResource)는 Range 요청(206)을 자동으로 처리하므로 영상 탐색이 된다.
  - 이유 1: nginx와 네트워크 설정은 진미리 님 담당이라 오늘 바꾸지 않는다.
  - 이유 2: 지금 `/api/app/`에는 요청 속도 제한이 없고(`k15e109-api.conf:93-100`, `proxy_read_timeout 60s`는 읽기 사이 간격) 같은 도메인이라 CSP `media-src 'self'`, `img-src 'self'`를 그대로 통과한다(운영 `k15e109-app-csp.conf`).
  - 선례: 블로그 사진 공개 읽기 `/api/app/v1/publish/media/`도 Spring이 보낸다.
- **왜 서명 URL인가.** 웹의 `<video src>`와 `<img>`는 `Authorization` 헤더를 보낼 수 없다. 그래서 피드 응답을 만들 때(로그인 확인 후) 15분짜리 HMAC 서명 주소를 넣는다. `sig = HMAC-SHA256(server_secret, feedId|kind|exp)`이고, 미디어 요청은 로그인 없이 서명·만료·현재 공개 상태(숨김·삭제)만 검사한다. 숨기면 다음 요청부터 403이다. 만료된 주소로 재생하다 끊기면 앱이 목록을 다시 받아 새 주소로 이어 재생한다. `Cache-Control: private, max-age=600`.
- **나중에(진미리 님과 협의).** nginx `internal` location + `X-Accel-Redirect`로 바꾸면 Spring 스레드가 파일 전송에 묶이지 않는다. 미디어 경로에는 기존 `k15e109_media` 영역(120r/m) 같은 제한을 적용한다. 참여자 수십 명 규모에서는 오늘 방식으로 충분하다.
- **팀 영상 9편(D3).** 저장소 LFS의 360p mp4와 jpg를 `/srv/robotable-app/feed/team/`에 복사하고, `feed_item`에 `source='team'`으로 9행을 넣는다. 공개 웹 `/app/assets/…/feed/`의 4편은 웹 빌드가 계속 담고 있으므로 따로 지우지 않는다(결정 1과 연결).

---

## 4. API 계약

### 4.1 목록
```
GET /api/app/v1/feed/videos?limit=20&cursor=<opaque>&sort=base|recent|popular|steps|short&q=<검색어>
Authorization: Bearer <로그인 토큰>        (없으면 401; 미가입 403 → 앱은 가입 안내)
200 Cache-Control: no-store
{
  "items": [{
    "id": "u3f9c…",                 // 피드 항목 key (card_key와 같음). 팀 영상은 기존 "f03c4a9ca" 그대로 → 따라 한 수 유지
    "dish": "김치볶음밥",
    "by": "요리하는곰",               // 닉네임. 팀 영상은 "로보터블 제공"(결정 3)
    "duration": 216.0,              // 초
    "portrait": false, "letterbox": false,
    "steps": [{"label":"…","start":0.0,"end":12.0}],   // 최신 step_revision에서 label/start_s/end_s만
    "step_count": 7,
    "follow_count": 3,
    "cover_url": "/api/app/v1/feed/media/u3f9c….jpg?exp=…&sig=…",
    "video_url": "/api/app/v1/feed/media/u3f9c….mp4?exp=…&sig=…",
    "mine": false                   // 내 기록이면 true (앱이 중복 제거에 씀)
  }],
  "next_cursor": "eyJ…" | null,     // null = 끝 → "모든 영상을 다 봤어요"
  "url_expires_at": "2026-11-17T06:15:00Z"
}
```
- `limit` 기본 20, 상한 50(`explorelist.ts:5` PAGE_SIZE와 같음). 한 개를 더 읽어(`LIMIT n+1`) 다음 쪽이 있는지 판단하고, 총수는 세지 않는다. 머리글의 "N개"(`explore.tsx:133`)는 빼거나 "내 기록 N개"만 남긴다.
- 커서는 `base64url(JSON{s:sort,k:[정렬값],id})`다. 정렬이나 검색어가 다른 커서는 400 `cursor_mismatch`로 거절한다.
- 정렬별 keyset(모두 `id`로 동점 처리):
  - `base`=`recent` 올린 순: `(published_at DESC, id DESC)`. 요청 이름 `base`를 유지하고 `recent`는 같은 뜻의 별칭으로 받는다.
  - `steps`: `(step_count DESC, id DESC)`
  - `short`(지금 앱에 있는 "짧은 영상"): `(duration_s ASC, id ASC)`
  - `popular`: `(follow_count DESC, id DESC)`. 따라 한 수는 바뀌므로 쪽 사이 순서가 흔들릴 수 있다. 앱이 `id`로 중복을 버린다. 수십 행 규모라 CTE로 매번 센다. 수천 행이 되면 집계 열로 바꾼다.
- 검색 `q`는 1~30자이고 공백을 무시한 부분 일치(`explore.tsx:67-68`과 같음)다. `dish_norm LIKE '%' || ? || '%'`로 찾고, `%`·`_`는 이스케이프한다. 지금 규모에서는 색인 없이 충분하다. 수천 행 이상이면 `pg_trgm` GIN을 단다.
- 따라 한 수는 항목 안에 넣는다. 지금의 `GET /follows/counts`(`AppApi.java:583-589`, 전체 GROUP BY)는 옛 앱을 위해 그대로 둔다.

### 4.2 미디어, 숨김, 관리
```
GET  /api/app/v1/feed/media/{id}.mp4|.jpg?exp&sig     로그인 불필요, 서명 검사. 200/206, 403 만료·서명오류·숨김·삭제, 404 없음
PUT  /api/app/v1/records/{clientId}/feed  {"visible": false|true}   본인만. 200 {"visible":…}. 피드 항목이 없으면 선택만 기록(나중 생성 시 반영)
GET  /api/app/v1/records/{clientId}/feed  → {"visible":true,"state":"ready|pending|none"}   카드 스위치 표시용
GET  /api/app/v1/admin/feed?state=…                   관리자(기존 admin 인증 방식 재사용) 목록
POST /api/app/v1/admin/feed/{id}/hide {"reason":"…"} / POST …/unhide
```

### 4.3 내 기록과 섞기
- 내 기록은 휴대폰에 있고 서버 피드는 쪽 단위로 온다. 두 목록을 하나의 커서로 섞으면 복잡해지므로 **목록 맨 위에 "내 기록" 가로 줄(최근 10개, 휴대폰 데이터)을 두고, 그 아래를 서버 피드 무한 스크롤로 둔다.**
- 서버 피드의 `mine:true` 항목은 그대로 보이되 "내 기록" 표시를 붙인다(다른 사람이 보는 모습 확인용).
- 검색어는 두 부분에 같이 적용한다.
- 시간이 부족하면 가로 줄 대신 "내 기록은 기록장에서" 링크만 둔다(7절 축소안).

---

## 5. DB 마이그레이션 (V53, 추가만)

### 5.1 V53__explore_feed.sql
```sql
-- S15P31E109-912: 둘러보기 서버 피드. 추가만 한다(V1~V52 변경 없음). record_id에 FK를 걸지 않는다(record_video와 같은 이유:
-- 기록·계정이 지워진 뒤에도 사본을 찾아 지워야 한다).
CREATE TABLE app_service.feed_item (
  id             uuid PRIMARY KEY,
  card_key       text NOT NULL UNIQUE CHECK (card_key ~ '^[A-Za-z0-9_-]{1,40}$'),   -- follow.card_key와 같은 규칙
  source         text NOT NULL CHECK (source IN ('team','record')),
  record_id      uuid,                 -- source='record'
  user_id        uuid,
  client_id      text,
  source_upload_id uuid,               -- analysis_result_binding.source_upload_id
  team_by        text,                 -- source='team' 표시 이름
  team_steps     jsonb,                -- source='team' 단계(feed.ts에서 옮김)
  dish           text NOT NULL CHECK (char_length(dish) BETWEEN 1 AND 60),
  dish_norm      text GENERATED ALWAYS AS (regexp_replace(lower(dish), '\s', '', 'g')) STORED,
  duration_s     numeric(9,3) NOT NULL CHECK (duration_s > 0),
  step_count     int NOT NULL DEFAULT 0,
  portrait       boolean NOT NULL DEFAULT false,
  letterbox      boolean NOT NULL DEFAULT false,
  media_state    text NOT NULL DEFAULT 'pending' CHECK (media_state IN ('pending','ready','failed','removed')),
  media_error    text,
  video_bytes    bigint,
  published_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
  admin_hidden_at timestamptz, admin_hidden_reason text, admin_hidden_by text,
  removed_at     timestamptz,
  remove_reason  text CHECK (remove_reason IN ('record_deleted','account_deleted','source_purged','superseded')),
  CHECK ((source = 'record') = (record_id IS NOT NULL AND user_id IS NOT NULL AND client_id IS NOT NULL))
);
CREATE UNIQUE INDEX feed_item_one_per_record ON app_service.feed_item(record_id) WHERE removed_at IS NULL;
CREATE INDEX feed_item_recent ON app_service.feed_item(published_at DESC, id DESC) WHERE media_state='ready' AND removed_at IS NULL AND admin_hidden_at IS NULL;
CREATE INDEX feed_item_steps  ON app_service.feed_item(step_count DESC, id DESC)  WHERE media_state='ready' AND removed_at IS NULL AND admin_hidden_at IS NULL;
CREATE INDEX feed_item_short  ON app_service.feed_item(duration_s, id)           WHERE media_state='ready' AND removed_at IS NULL AND admin_hidden_at IS NULL;
CREATE INDEX feed_item_pending ON app_service.feed_item(published_at) WHERE media_state='pending';

-- 본인 숨김 이력. 최신 행이 현재 상태, 행이 없으면 보임(D1: 기본 공개).
CREATE TABLE app_service.feed_visibility_event (
  user_id    uuid NOT NULL REFERENCES app_service.app_user(id) ON DELETE CASCADE,
  client_id  text NOT NULL CHECK (client_id ~ '^[A-Za-z0-9_-]{1,64}$'),
  seq        int  NOT NULL CHECK (seq > 0),
  visible    boolean NOT NULL,
  changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (user_id, client_id, seq)
);
```
- 본인 숨김을 (사용자, 앱 기록 id) 쌍으로 두는 이유는 `record_tombstone`·`record_cover`와 같다(`V26`, `V34`). 피드 항목이 생기기 전에 끈 선택도 보존한다.
- 피드에서 보이는 조건은 조회 쿼리 한 곳(`FeedQuery.visible`)에 둔다. 조건은 `media_state='ready' AND removed_at IS NULL AND admin_hidden_at IS NULL AND 최신 visibility ≠ false AND NOT tombstone AND owner_id NOT LIKE 'deleted:%' AND NOT evaluation_record`다. 삭제는 정리 작업을 기다리지 않고 **즉시** 반영된다.

### 5.2 호환성과 무중단
- 새 표 2개와 색인만 만든다. 기존 표·뷰·함수는 손대지 않는다. 운영 표가 작아(record 98행) 색인 생성 잠금은 무시할 수준이다. 이전 jar로 되돌려도 새 표는 쓰이지 않을 뿐이라 안전하다(Flyway는 앞선 버전 jar에서 V53을 "미래 버전"으로 보므로 `spring.flyway.validate-on-migrate`·`ignore-migration-patterns` 설정을 배포 전에 확인한다. 기존 롤백 절차가 있으면 그대로 따른다).
- 옛 앱(오늘 이전 APK)은 새 API를 부르지 않으므로 그대로 동작한다. `/follows/counts`도 유지한다.
- 번호: 운영 최신이 V52(`flyway_schema_history` max=52)라 V53을 쓴다. 다른 열린 MR이 V53을 쓰는지 병합 직전에 `git grep V53 origin/master`와 열린 MR 목록으로 확인한다.

### 5.3 채우기와 정리 작업 (`FeedMediaWorker`, @Scheduled 1분, 단일 실행 락)
1. **후보 등록(멱등).** `analysis_result_binding`에서 기록마다 최신 바인딩을 고르고, 위 조건을 만족하는데 `feed_item`이 없으면 `pending`으로 넣는다. dish와 duration은 `record`에서, step_count는 최신 `step_revision`에서 가져온다. `card_key`는 `'u' || 앞 12자리 hex(id)`이고 충돌하면 다시 만든다.
2. **변환.** `pending` 1건을 골라 `VideoStore.describe`로 확정·sha를 확인한다. 이어 `download`를 임시 파일로 받고, 실제 sha256 비교 → ffmpeg(60분 제한, nice) → `<id>.mp4.tmp` fsync 후 원자 이동 → `ready`. 실패는 `failed` + `media_error`로 남기고 3회 재시도한 뒤 멈춘다. 원본이 `Gone`이면 `removed/source_purged`다.
3. **정리.** tombstone, `deleted:%`, 원본 purged인 항목은 `removed_at`과 이유를 적고 파일을 지운다. 지우는 범위는 `/srv/robotable-app/feed/` 아래 `<uuid>.(mp4|jpg)`로 제한한다(`VideoRetention.copyPath`와 같은 이름·폴더 검사). 본인 숨김과 관리자 숨김은 파일을 지우지 않는다(되돌릴 수 있게).
4. 팀 영상 9행은 V53에 넣지 않는다. 배포 뒤 1회 SQL(또는 `--app.feed.seed-team=<dir>` 실행 옵션)로 넣는다. 마이그레이션에 운영 데이터를 넣지 않기 위해서다.

### 5.4 15:00 QA 전 금지 사항
- 기존 표 변경, 열 삭제·이름 변경, NOT NULL 추가, 기존 뷰(`trainable_record` 등)·함수 교체.
- request-service 원본 삭제 규칙 변경, 원본 조각 이동·복사(app-service는 내부 API로 읽기만 한다).
- nginx·CSP·방화벽·CI 변경(진미리 님 담당).
- `record_cover`를 피드 표지로 공개. 본인 전용으로 약속한 자료다(V34 3행). 표지는 영상에서 새로 뽑는다.
- 변환 작업을 병렬·무제한 스레드로 실행.
- `app.feed.enabled=true`로 공개하는 것은 관리자 훑어보기(R2, 결정 5) 뒤에만 한다.

---

## 6. 앱 변경 (apps/cooking_app)

- **새 `src/lib/feedsvc.ts`.** `feedPage({sort,q,cursor})`가 `call()`(`appsvc.ts`)을 통해 Bearer로 호출한다. 응답의 상대 주소는 `root()` 기준 절대 주소로 바꾼다. 휴대폰은 `https://k15e109.p.ssafy.io`이고, 웹은 같은 도메인이다.
- **`explorelist.ts` 확장(순수 함수 + 단위 시험).**
  - `mergePage(pages, page)`: `id`로 중복을 제거한다.
  - `pageKey(sort,q)`
  - `shouldLoad(state)`: 읽는 중 깃발. `onEndReachedThreshold={1}`이 연달아 불러도 한 번만 요청한다.
  - 보던 자리 `left`에 `pages`와 `next_cursor`를 함께 둔다(`explorelist.ts:36`의 `ExploreView` 확장).
- **`explore.tsx`.**
  - `cards()`(`state.tsx:420-423`) 대신 서버 페이지를 쓴다. 내 기록은 위 가로 줄로 둔다(4.3절).
  - 정렬과 검색을 바꾸면 커서를 버린다. 검색은 300ms 늦게 보낸다.
  - `followCounts()` 호출(`explore.tsx:75`)과 클라이언트 정렬(`:76`)을 지운다.
  - "인기순"은 서버 피드가 있을 때만 보인다.
- **상태 화면**(`offline-audit-20261117.md` 3절과 같음).
  - 처음 불러올 때: 뼈대 줄 3개(무한 스피너 없음, 요청 제한 15초).
  - 비어 있을 때: "아직 올라온 요리 영상이 없어요" + 요리 찍기.
  - 실패: 이유(오프라인/서버/로그인 필요)와 다시 시도.
  - 로그인 안 함: "로그인하면 다른 참여자 요리를 볼 수 있어요"와 웹 공개 4편(결정 1).
  - 더 불러오기 실패: 목록 끝에 "더 불러오지 못했어요 · 다시" 줄을 둔다. 받은 줄은 유지한다.
- **오프라인 캐시.** 첫 쪽 응답(정렬별 `base`만)을 AsyncStorage `recipick-feed-v1:<계정>`에 받은 시각과 함께 저장한다. 오프라인이면 그 목록을 "HH:MM에 받은 목록이에요" 표시와 함께 보여 준다. 서명 주소는 만료되므로 영상과 표지는 "인터넷이 연결되어야 볼 수 있어요" 자리표시로 바꾸고, 단계 텍스트는 그대로 둔다. 계정이 바뀌면 지운다(`appsvc.ts` cash 캐시의 계정 분리 규칙 재사용).
- **영상 보기(`watch/[key].tsx`).** 지금은 `cardByKey`(`state.tsx:511`)로 찾는다. 서버 항목은 모듈 저장소 `feedCards`에도 넣고 `cardByKey`가 거기서도 찾게 한다. 재생 실패나 403(만료)이면 해당 쪽을 다시 받아 새 주소로 한 번 재시도하고, 그래도 안 되면 오류와 다시 버튼을 보여 준다. `Card.video`가 `{uri}`(`cards.ts:23`)이므로 expo-video는 바뀌지 않는다.
- **번들 영상 제거.**
  - `feed.ts`에서 9편 `require()`를 지운다. 결정 2를 따르면 `03c4a9ca` 1편만 `sample.ts`용으로 남기므로 APK는 약 −49MB이고, 모두 빼면 −55MB다. 이 값은 추정이며 빌드 후 실측한다.
  - `build_feed.py`는 서버 시드용 JSON(`feed-seed.json`: key, dish, by, duration, portrait, letterbox, steps)을 만들도록 바꾸거나, 오늘은 기존 `feed.ts` 값을 손으로 시드 SQL로 옮긴다.
  - `state.tsx:422`의 `...FEED`를 지우고, `sample.ts`의 `FEED` 의존을 단일 샘플 상수로 바꾼다.
- **웹 빌드 차이.**
  - 웹은 같은 도메인이라 서명 주소가 그대로 동작한다(CSP `media-src 'self'`).
  - 로그인하지 않았을 때는 `feed.web.ts` 4편으로 대체한다(결정 1). 이 4편은 이미 `/app/assets/` 공개 파일이다.
  - 웹은 탭 전환 때 스크롤 자리를 잊는 문제가 있어(`explore.tsx:100-108`) 페이지 배열을 모듈에 보관하는 것이 필수다.
- **카드 스위치(`card.tsx`).** "둘러보기에 보이기"를 두고 기본값은 켬이다. 아래에 "AI로 나눈 영상은 다른 참여자에게 보여요. 끄면 바로 숨겨져요."라고 적는다. 서버 연결이 없으면 바꾸지 못하게 하고 이유를 보여 준다(`WITHDRAW_FAILED`와 같은 방식).
- **APK.** 빌드 후 모집 페이지 링크 `/app/recipick.apk`를 덮어쓴다. 서명 키가 같은지 확인하고, `/var/backups/robotable_app/`에 백업한 뒤, 다시 받아 해시를 비교한다(AGENTS 규칙).

---

## 7. 관리와 개인정보 (최소)
- 관리자 숨김·해제 API와 기존 `/admin/` 대시보드의 목록 한 화면(표지, 요리 이름, 닉네임, 상태, 숨김 버튼)을 둔다. 시간이 부족하면 화면 대신 SQL 한 줄 절차를 운영 문서에 적는다(`UPDATE feed_item SET admin_hidden_at=now(), admin_hidden_reason=… WHERE card_key=…`).
- 신고 버튼은 오늘 범위에서 뺀다. 다음 Task에서 `feed_report(user_id, feed_id, reason, created_at)`과 "3명 신고 시 자동 숨김"을 검토한다.
- 노출은 닉네임만이다(2절). 닉네임은 2~20자 고유값이다(`V1` app_user). 표지와 영상에 얼굴이 나올 위험은 R2에 적었다.
- 로그에는 서명 주소의 `sig`를 남기지 않는다. 접근 로그에 쿼리가 남는 것은 nginx 기본 동작이며, 15분 만료로 위험을 줄인다.

---

## 8. 오늘 일정 (KST, 15:00 QA 전 병합·배포, D2)

| 시간 | Jira 크기 작업 | 산출 | 확인 |
|---|---|---|---|
| 06:00–09:00 | **912-a 백엔드**: V53, `FeedApi`(목록·미디어·본인 숨김·관리자 숨김), `FeedMediaWorker`(등록·변환·정리), 서명 HMAC 비밀(`app.feed.url-secret`, 환경 파일), `app.feed.enabled` 기본 false | MR 1 | 통합시험: keyset 4종 중복·누락 없음, 숨김·tombstone·deleted 즉시 제외, 서명 만료·위조 403, Range 206, 변환 실패 재시도 |
| 08:00–11:00 (병행) | **912-b 앱**: `feedsvc.ts`, `explorelist` 확장과 단위 시험, `explore.tsx` 상태 화면, `watch` 연결, 카드 스위치, 번들 제거(샘플 1편 유지) | MR 2 | `tsx --test`, 웹 빌드로 화면 확인 |
| 11:00–12:00 | **912-c 배포 1**: app-service 배포(피드 꺼짐), 변환 작업 시작, 팀 9편 시드 | 운영 V53, 변환 진행 | 진행 수 조회, CPU 부하 |
| 12:00–13:00 | **912-d 훑어보기**: 관리자가 34편을 보고 숨길 것을 숨긴 뒤 `app.feed.enabled=true` | 공개 시작 | 로그인 계정으로 목록·재생 |
| 13:00–14:30 | **912-e 배포 2**: 웹 빌드 배포, APK 빌드와 모집 링크 교체, Jira에 커밋·크기·해시 기록 | APK, 웹 | 실기기 1대에서 목록·무한 스크롤·재생·숨김 |
| 14:30–15:00 | 여유와 문제 수정 | — | — |

**시간이 모자라면 줄이는 순서(앞에서부터 뺀다)**
1. 관리자 대시보드 화면 → SQL 절차로 대체.
2. "내 기록" 가로 줄 → 기록장 링크로 대체.
3. `popular`, `short` 정렬 → `base`와 `steps`만.
4. 오프라인 캐시 → 실패 화면과 다시 시도만.
5. 번들 영상 제거와 APK 축소 → 이번에는 서버 피드만 추가하고 `feed.ts`를 남긴 채 다음 빌드에서 뺀다. 이 경우 목록 중복을 막기 위해 앱은 서버 피드가 있으면 번들 카드를 숨긴다.
6. 그래도 늦으면 앱 MR을 QA 뒤로 미루고, 백엔드만 피드를 끈 채 배포한다. 옛 앱에는 영향이 없다.

**빼면 안 되는 것:** 본인 숨김, 삭제·계정 삭제 즉시 제외, 관리자 숨김(SQL이라도), 서명 주소 검사, 변환 작업 자원 제한.

## 9. 위험
- HEVC 12편은 디코드가 느리거나 실패할 수 있다. 이 경우 `failed`로 남기고 피드에서 빠지며, 재시도 한도를 둔다.
- 변환이 15:00까지 끝나지 않으면 `ready`가 된 것만 보인다. 그 외 정상 동작이다.
- 원본에 자동 삭제 규칙이 없어(방침 100행) 피드는 원본이 남는 동안 계속 만들 수 있다. 앞으로 원본 보관 기간을 정하면 피드 사본의 보관 규칙도 함께 정해야 한다(피드 사본은 원본과 별개 파일).
- 서명 주소 15분 만료와 긴 영상(최대 9분) 사이 간극은 "재시도 시 목록 다시 받기"로 처리한다. 앱이 이를 빠뜨리면 재생 중간에 멈춘다.
- 동의 문구 불일치(R1)는 사용자 결정으로 진행하지만 방침 갱신이 늦어지면 기록으로 남겨야 한다.

## 부록: 실측 출처
- 운영 DB(읽기 전용):
  - `robotable_app_prod`: `record_video` 집계, `record` 98, steps 있음 65, tombstone 22, `record_cover` 18(평균 28KB), `analysis_result_binding` 39, `follow` 5행(팀 카드 5개 각 1), `participation_media_archive` 0, `usage_consent_event` video_use granted 1, Flyway 최신 52.
  - `robotable_service_prod`: 살아 있는 확정 업로드 52건 15,493MB, 해상도·코덱 분포, 성공 요청에 연결된 기록 37개. 앱 DB와 대조해 살아 있는 기록 34개·14명.
- 서버: `/srv/robotable-request/artifacts/uploads` 21GB, 디스크 249GB 여유, ffmpeg 6.1.1, 4 vCPU/15GB.
- nginx: `/app/` 정적(`k15e109-cooking-app.conf`), `/api/app/` 제한 없음·60s, `/internal/` 404, `k15e109_media` 120r/m 영역이 있음, CSP `media-src 'self' blob:`.
