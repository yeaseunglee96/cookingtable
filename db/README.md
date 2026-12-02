# 로보터블 프로젝트 DB

이 문서는 프로젝트의 모든 DB가 어디에 있고 무엇을 저장하는지 보여 주는 입구 문서입니다. 2026-11-10, master `1df79172b6` 기준입니다.

- **실제 반영:** master에 병합된 Flyway 마이그레이션으로 만들어지는 서비스 DB 3개입니다. 로그인, 분석 요청, 앱이고 테이블은 62개입니다(앱 DB의 `reward` 스키마 10개 포함). **master 병합은 운영 서버 적용과 다릅니다.**
- **설계·시범:** 아직 master 마이그레이션이 아닌 설계안과 시범입니다. 분석 파이프라인, 분석 DB 시범, 계정 삭제가 여기에 속합니다.
- **연구용 개발 DB:** 이 `db/` 폴더의 `recipe_pilot`입니다. 각자 PC의 Docker에서 라벨링·실험 기록용으로 쓰며, 운영 DB가 아닙니다.

운영 서버에 실제로 어느 버전까지 적용됐는지는 저장소로는 알 수 없습니다. 서버에서 [5절 운영 반영 확인](#5-운영-반영-확인)의 쿼리로 확인합니다.

## 1. 프로젝트 DB 지도

![로보터블 DB 관계와 동작 흐름](docs/db-overview-20261109.svg)

**그림 1.** 로그인부터 업로드, 분석 요청, 워커 처리, 결과 발행, 앱 기록 저장까지의 동작 순서와 세 서비스 DB의 관계입니다. 아래쪽 점선 칸은 아직 운영 DB에 없는 설계·시범 단계입니다(2026-11-09). 원본은 텍스트 SVG라 고쳐서 다시 올리면 됩니다. 그림은 2026-11-09 기준이라 리워드(⑥)·평가(⑦)가 점선 칸에 있지만, 이 둘은 2026-11-10 master에 병합됐습니다(2-3·2-4절).

| 구분 | DB · 스키마 | 테이블 | 정의 위치 | 상태 |
|---|---|---|---|---|
| 실제 반영 | 로그인 · `auth_service` | 4 | `services/auth-service/.../db/migration` V1~V3 | master 병합 |
| 실제 반영 | 분석 요청 · `robotable_service` | 27 | `services/request-service/.../db/migration` V1~V7 | master 병합 |
| 실제 반영 | 앱 · `app_service` | 21 | `services/app-service/.../db/migration` V1~V14 | master 병합 |
| 실제 반영 | 앱 · `reward` (리워드, 현금성 포인트) | 10 + 뷰 1 | app-service V11 (!386) | master 병합, 기능 기본 꺼짐 |
| 설계·시범 | 분석 요청 · 분석 파이프라인 (`robotable_service`, 제안 V8) | 19 + 뷰 8 | `db/prototypes/analysis_pipeline_v1` (v1.4 master, v1.5 Draft !361) | 설계안, 운영 마이그레이션 아님 |
| 설계·시범 | 별도 DB `robotable_analysis_trial` | V1~V7 + 설계안 | 준비 스크립트 Draft !405 | 시범 준비 |
| 설계·시범 | 세 서비스 · 계정 삭제 | 설계안 | `db/prototypes/account_deletion_v1` (S15P31E109-522) | 설계 완료, 서비스 구현 전 |
| 연구용 | `robotable_research` · `recipe_pilot` | 30 + 뷰 3 | `db/schema.sql`, `db/migrations/` | 각자 PC Docker |

서비스 DB는 서비스마다 DB와 계정이 따로입니다(`services/*/deploy/postgres-setup.sql`). 그래서 **서비스 사이에는 외래 키가 없고**, 같은 값으로만 이어집니다.

```mermaid
flowchart LR
  OL["<b>로그인 DB</b><br/>auth_service.owner_link"]
  RQ["<b>분석 요청 DB</b><br/>robotable_service.request"]
  AU["<b>앱 DB</b><br/>app_service.app_user"]
  RC["<b>앱 DB</b><br/>app_service.record"]
  OL -->|"① owner_id"| RQ
  OL -->|"② owner_id"| AU
  AU -->|"user_id"| RC
  RQ -.->|"③ request_id"| RC
```

| 번호 | 이어지는 값 | 뜻 |
|---|---|---|
| ① | `owner_id` | 로그인 토큰의 `sub`. 분석 요청을 누가 했는지 구분합니다 |
| ② | `owner_id` | 같은 값으로 앱 사용자(`app_user`)를 찾습니다 |
| ③ | `request_id` | 앱 기록(`record`)이 분석 요청의 id를 값으로만 들고 있습니다. 서비스가 달라 외래 키는 없습니다(점선) |

> **주의:** 앱 서버는 앱이 보낸 `request_id`를 그대로 저장하고, 그 요청이 같은 사람(`owner_id`)의 것인지 확인하지 않습니다([AppApi.java](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/760b0fdf52b29cedb1b4df4c89a2771e565d88c5/services/app-service/src/main/java/com/robotable/app/AppApi.java#L91)). 두 DB를 이어 볼 때는 요청 소유자 확인과 불일치 대사가 필요합니다. [7절](#7-검토에서-나온-미해결-위험)의 후속 과제입니다.

## 2. 실제 반영된 서비스 DB

### 2-1. 로그인 DB · `auth_service` (4)

| 테이블 | 저장하는 것 |
|---|---|
| `owner_link` | 소셜 계정(kakao·google)과 우리 `owner_id`(UUID)의 연결. 이름·이메일·제공자 토큰은 두지 않음 |
| `refresh_token` | 갱신 토큰의 SHA-256 해시와 회전 기록. 재사용되면 같은 로그인 묶음 전체를 끊음 |
| `oauth_attempt` | 로그인 시작 한 번(state 해시, PKCE). 콜백에서 쓰면 지움 |
| `app_login_code` | 휴대폰 앱 로그인용 1회 코드 해시(60초) |

로그인 토큰의 `sub`가 `owner_id`이고, `aud`에 `robotable-request`·`robotable-app`이 함께 들어 있습니다. 다른 두 서비스는 이 `owner_id`로 사람을 구분합니다.

### 2-2. 분석 요청 DB · `robotable_service` (27)

영상 업로드부터 분석 결과 발행까지의 처리 흐름입니다.

```mermaid
erDiagram
  upload_session ||--o{ upload_part : "조각"
  upload_session |o--o| media_input : "확정되면"
  media_input ||--o{ request : "input_id"
  request ||--o{ attempt : "시도"
  attempt ||--o{ artifact : "결과 파일"
  request ||--o{ progress_observation : "진행 이력"
  request ||--o{ operation : "재시도·취소"
  request ||--o{ draft_authorization : "공개 허락"
  draft_authorization ||--o{ draft_publication : "공개본"
  request ||--o| draft_publication_head : "최신 공개본"
  request {
    uuid id PK
    text owner_id
    text idempotency_key
    uuid input_id FK
    text state "queued·running·publishing·succeeded·failed·cancelled"
    bigint revision
    uuid current_attempt FK
  }
  media_input {
    uuid id PK
    text owner_id
    char sha256
    bigint size_bytes
    text state "uploaded·finalized"
    text storage_kind "file·parts"
    text media_json "ffprobe 결과"
  }
  attempt {
    uuid id PK
    uuid request_id FK
    bigint epoch
    text state
    timestamptz lease_until
  }
  artifact {
    uuid id PK
    uuid attempt_id FK
    char sha256
    text state "staged·published"
  }
```

| 묶음 | 테이블 | 메모 |
|---|---|---|
| 처리 흐름 (9) | `upload_session`, `upload_part`, `media_input`, `request`, `attempt`, `artifact`, `operation`, `progress_observation`, `worker_presence` | 파일 바이트는 디스크(`SERVICE_ARTIFACT_ROOT`)에 두고 DB에는 sha256·크기·상태만 둡니다. 같은 `(owner_id, idempotency_key)`의 요청은 한 행입니다 |
| 공개 초안 (4) | `draft_authorization`, `draft_publication`, `draft_publication_head`, `draft_authorization_revocation` | 사용자 허락 → 공개본(버전) → 최신 공개본. 철회도 행으로 남깁니다 |
| 연구 기록 (14) | `research_campaign`, `research_observation`, `research_hypothesis`, `research_method`, `research_comparison_group`, `research_run`, `research_version`, `research_metric`, `research_usage`, `research_status_event`, `research_evidence`, `research_feedback`, `research_draft`, `research_metric_comparison` | 캠페인 → 비교 그룹 → 실행 → 버전·지표·사용량·근거. 실행 결과를 덮어쓰지 않고 관찰 시점마다 쌓습니다 |

### 2-3. 앱 DB · `app_service` (21)

```mermaid
erDiagram
  app_user ||--o{ record : "기록"
  record ||--o{ step_revision : "단계 버전"
  record ||--o{ consent_event : "학습 동의 이력"
  app_user ||--o{ score_event : "점수"
  app_user ||--o{ publish_media : "게시용 사진·숏폼"
  app_user {
    uuid id PK
    text owner_id UK
    text nickname UK
  }
  record {
    uuid id PK
    uuid user_id FK
    text client_id
    text dish
    uuid request_id "분석 요청 DB 값(외래 키 없음)"
  }
  step_revision {
    uuid record_id PK
    int revision PK
    text analyzer
    jsonb steps
    text confirm_mode "all·step"
  }
  publish_media {
    text id PK
    uuid user_id FK
    bytea bytes "파일 자체"
  }
```

- 사용자가 확정한 단계는 `step_revision.steps`(jsonb)에 버전마다 한 행씩 쌓고, 덮어쓰지 않습니다.
- 학습 동의는 `consent_event`의 최신 행이 현재 상태입니다.
- 이미지는 기본적으로 휴대폰에만 있습니다. 게시할 때만 `publish_media.bytes`에 원본 그대로 들어가고, 숏폼 mp4는 7일 뒤 지웁니다.
- 그림에서 뺀 표도 모두 `app_user`를 가리킵니다: `follow`(따라 했어요), `friendship`·`friend_code`(친구), `publish_link`(외부 게시 연결, 토큰 암호화), `publish_post`(올린 글 주소), `read_usage`(판독 사용량).
- **2026-11-10 병합분:**
  - `tts_usage`(V10): 숏폼 음성 멘트에 보낸 글자 수(S15P31E109-534)
  - `result_rating`(V12): 평가 모달 결과. 고칠 수 없고, 사람 검수 정답과 다른 출처(`app_user_rating`)
  - `step_read`·`step_read_draft`(V13): 판독 1회 ID와 앱이 등록한 초안(고칠 수 없음). `read_usage`·`step_revision`·`result_rating`에 `read_id`. 운영자는 `GET /admin/reads/{readId}`로 판독부터 동의·내보내기까지 봅니다
  - `export_policy`·`export_batch`·`export_item`·`export_check`(V14): 학습용 내보내기 기록과 학습 직전 확인. 철회 정책은 `exclude`(원본 보존 + 이미 내보낸 사본 포함 향후 학습 제외)
- `mission`은 주간 미션, `score_event`는 점수 장부입니다(같은 보상 두 번 방지는 `dedupe_key`). 랭킹은 `weekly_score` 뷰가 계산합니다.
- 영상 한 편이 DB에 무엇을 남기는지는 !375(병합)의 문서(`docs/reports/20261106_S15P31E109-465_app_pipeline_db_storage/`)에 예시 행과 함께 있습니다.

### 2-4. 리워드(현금성 포인트) · 앱 DB `reward` 스키마 (10)

- **상태:** 2026-11-10 master 병합(!386, Flyway `V11__reward.sql`). 기능은 기본으로 꺼져 있습니다(`REWARD_ENABLED=false`). 실제 송금은 별도 승인 없이 하지 않습니다.
- **실제 지급 주체:** 로보터블입니다. 운영 인수 사항은 `docs/handoffs/S15P31E109-509/`(!406 병합)에 있습니다.
- **테이블:** `campaign`, `submission`, `check_result`, `bonus`, `account`, `ledger`, `payout_method`, `payout`, `provider_event`, `admin_action`과 대사 뷰 `reconcile`입니다.
- **금액:** 기본 건당 1,000P입니다. 추가 리워드는 운영자가 확인한 뒤 줍니다. 인기 기준은 **인스타그램 게시물 조회수 10만 단위**이고 관리자가 확인한 뒤 줍니다(2026-11-09 장효준). 조회수 구간별 지급액과 7일 달성의 뜻은 아직 정하지 않았습니다.
- **DB가 지키는 규칙:** 같은 영상과 같은 달성은 한 번만, 건당 5만원 이하, 예산 초과 금지, 원장은 행 추가만, 잔액 음수 금지입니다.
- **설계와 검증:** `db/prototypes/reward_payout_v1/`(!382 병합)에 있습니다. PGlite 66/66, PostgreSQL 16 71/71입니다.

## 3. 설계·시범 단계 (아직 master 마이그레이션이 아님)

### 3-1. 분석 파이프라인 · 분석 요청 DB (제안 V8)

- **상태:** v1.4는 `db/prototypes/analysis_pipeline_v1/`에 있고 master에 들어갔습니다. 다만 운영 마이그레이션이 아니라 설계안입니다. v1.5(폐기·실패 재개·공개 읽기)도 !361로 master에 들어갔습니다.
- **테이블 19개:** `pipeline_run`, `stage_run`, `run_file`, `model_call`, `segment`, `segment_set`, `set_segment`, `step`, `segment_label`, `context_round`, `problem`, `resplit`, `resplit_part`, `problem_action`, `review_item`, `run_verdict`, `public_recipe`, `public_recipe_step`, `file_gc`
- **뷰 8개:** 내보내기·진행률·검수 목록 등입니다.
- **답 원문:** 모델 답 원문은 DB가 아니라 파일(`run_file`)에 두고, DB에는 해시와 위치만 남깁니다.
- **이름 겹침:** 연구용 DB에도 `pipeline_run`이 있지만, 그쪽은 `recipe_pilot.pipeline_run`이라 스키마와 DB가 달라 부딪히지 않습니다.

### 3-2. 분석 DB 시범 · 별도 DB `robotable_analysis_trial`

- 시범은 운영 request-service DB가 아니라 새 DB에서 합니다. 운영 DB에 설계안 표를 직접 만들면, 나중의 정식 V8 마이그레이션이 깨지기 때문입니다.
- 준비 스크립트는 `db/prototypes/analysis_pipeline_v1/trial_db.mjs`(Draft !405)입니다. V1~V7과 설계안 v1.5를 그대로 적용합니다.
- 운영 DB 이름은 거절하고, 같은 이름의 DB가 있으면 지우지 않고 멈춥니다.
- **정책 맞추기:** 시범 문서는 학습 동의 철회·탈퇴 때 업로드를 바로 지우자고 제안합니다. 동의 철회는 "원본 보존 + 향후 학습 제외"로 정해졌으므로(7절) 시범 문서를 그 결정에 맞춰 고쳐야 합니다. 탈퇴는 계정 삭제 절차를 따릅니다.

### 3-3. 계정 삭제 · 세 서비스 (설계안)

- 로그인 서버가 삭제 요청과 단계(차단 2, 지우기 3)를 기록하고, 실패하면 다시 합니다. 분석 요청 DB와 업로드 파일까지 지웁니다.
- 설계와 시험(PGlite 41/41, PostgreSQL 16 44/44)은 `db/prototypes/account_deletion_v1/`(S15P31E109-522)에 있습니다. 서비스 구현은 아직이고, 서비스끼리 삭제를 요청할 때의 인증 방식을 정해야 합니다.

## 4. 연구용 개발 DB · `robotable_research` (`recipe_pilot`)

이 폴더가 직접 관리하는 DB입니다. 운영 서버가 준비되기 전부터 팀원 각자의 PC에서 같은 PostgreSQL 스키마로 라벨링·실험 결과를 쌓아 왔습니다. 각 PC의 DB는 따로이며 자동으로 동기화되지 않습니다.

- `schema.sql`: 30개 테이블과 3개 뷰를 만드는 최초 생성본입니다. 그 전의 체크포인트(29개 테이블, 2개 뷰)에는 `migrations/001_model_call_usage.sql`을 추가로 적용합니다.
- 기본 DB는 **`robotable_research`**입니다. 팀 LFS 영상 10개의 전환 분석과 보정 이력이 들어 있습니다. **`robotable_demo`**는 합성 예제 전용입니다.
- 초기 FC06·중간 cooking-only 실험은 `archive/20261013_initial_experiments/`에 따로 백업했습니다. 기본 복원에는 넣지 않습니다.

![연구용 DB 관계와 처리 흐름 (2026-10-13 기록)](docs/db-overview.png)

위 그림은 **2026-10-13 기록**으로, 초기 FC06 실험 당시 연구용 DB(`recipe_pilot`)의 관계입니다. 행 수는 그때 값이고, 현재 행 수는 `snapshots/checkpoint.json`이 기준입니다. 30개 테이블 한 장 요약도 같은 날짜의 기록입니다(`docs/db-structure-summary-20261013.png`). 서비스 DB(2절)와는 다른 DB이며, 프로젝트 전체 그림은 1절의 그림 1입니다.

### 4-1. 사람 구간 라벨링 시작

저장소 루트의 `start-labeling.cmd` 또는 `python tools/manual_labeling/bootstrap.py`를 실행합니다.
- 필요한 영상만 Git LFS로 받고, Compose의 PostgreSQL을 준비합니다.
- `robotable_research.manual_labeling`에 등록 기록과 사람 수정 이력을 복원합니다. 기존 DB와 연구 테이블은 보존합니다.
- PC를 옮길 때는 `python tools/manual_labeling/checkpoint.py export` 후 체크포인트를 Git으로 공유합니다. 절차는 [수동 라벨링 안내](../tools/manual_labeling/README.md)에 있습니다.

### 4-2. Docker 없이 스키마 확인

Node.js 20 이상, 저장소 루트에서:

```powershell
cd db
npm ci
npm ci --prefix tests/runtime
npm run check
npm test
```

- `check`는 PGlite 임시 메모리 DB에 스키마·합성 예제·조회 SQL을 적용합니다.
- `test`는 외래 키, 시간 범위, 수정 이력, 검수 승인, 학습 내보내기, 평가 계산을 검증합니다.
- PGlite 검증은 운영 PostgreSQL의 동시 접속, 인증·권한, 배포·백업 검증을 대신하지 않습니다.

### 4-3. 로컬 PostgreSQL 실행과 복원

Docker Desktop을 Linux 컨테이너 모드로 켜고, 먼저 `git lfs pull`로 영상을 받은 뒤 저장소 루트에서 실행합니다.

```powershell
npm --prefix db run db:up
python -m pip install -r research/requirements.txt
python tools/handoff/handoff.py restore-assets
python tools/handoff/handoff.py restore-db
python tools/handoff/handoff.py check-db
npm --prefix db run db:check
```

- `db:up`은 `.env`가 없으면 로컬 비밀번호를 무작위로 만들고 PostgreSQL과 Adminer를 시작합니다. 기존 `.env`는 보존합니다.
- `restore-db`는 새 `robotable_research`를 만들고, 이미 있는 DB는 덮어쓰지 않습니다.

| 접속 항목 | 값 |
|---|---|
| Host | `127.0.0.1` |
| Port | `15432` 또는 `.env`의 `POSTGRES_PORT` |
| Database | `robotable_research` |
| User | `robotable` |
| Password | 로컬 `db/.env`의 `POSTGRES_PASSWORD` |
| Schema | `recipe_pilot` |

- SQL은 `recipe_pilot.video`처럼 스키마를 적어 씁니다. 컨테이너 안의 백엔드는 Compose 네트워크의 `db:5432`로 붙습니다.
- 포트는 그 PC의 localhost에만 열립니다. 이 Compose는 개발용 관리자 계정이라 운영에는 쓰지 않습니다.
- `postgres:18`은 메이저 태그입니다. 고정이 필요하면 `.env`의 `POSTGRES_IMAGE`에 검증한 태그나 digest를 씁니다.

### 4-4. 크롬에서 테이블 보기 (Adminer)

DB를 복원한 뒤 [DB 웹 관리 화면](http://127.0.0.1:18080/?pgsql=db&username=robotable&db=robotable_research&ns=recipe_pilot)을 엽니다. 포트 `18080`은 `.env`의 `ADMINER_PORT`로 바꿀 수 있습니다(`15432`는 DB 통신용이라 브라우저로 열리지 않음).

| 로그인 항목 | 값 |
|---|---|
| 시스템 | PostgreSQL |
| 서버 | `db` |
| 사용자 | `robotable` |
| 비밀번호 | 로컬 `db/.env`의 `POSTGRES_PASSWORD` |
| 데이터베이스 | `robotable_research` |

스키마를 `recipe_pilot`로 고르면 테이블과 뷰가 보입니다. `npm run db:down`으로 DB와 웹 화면을 함께 끕니다.

### 4-5. 실영상 결과와 토큰 사용량 조회

- `robotable_research`에는 `lfs480-transition-v1` 사전을 쓰는 팀 영상 10개의 결과가 있습니다. 원본 응답, 희소·조밀 프레임, 보정 전후 세트와 부모·증거 연결을 보존합니다. 최신 보정 결과는 `queries.transitions.sql`로 조회합니다.
- 테이블별 행 수와 백업 해시는 `snapshots/checkpoint.json`에 있습니다. 모든 신규 라벨은 Luna 제안이나 기계 보정이고, 사람 승인·학습 내보내기는 없습니다.
- 영상·프레임 파일은 LFS로 공유하고, DB에는 URI·해시·시각과 관계만 둡니다.

모델 호출의 토큰 사용량은 `model_call_usage`에 호출(실험·방법·반복 회차·배치·재시도)마다 영수증으로 남깁니다.

```powershell
python tools/handoff/sync_token_usage.py
python tools/handoff/sync_token_usage.py --watch --folder experiments/all_methods_20261013
```

```sql
SELECT * FROM recipe_pilot.model_usage_by_round
WHERE experiment_key = 'all_methods_20261013'
ORDER BY condition_key, repeat_index;
```

- 캐시 입력은 입력 토큰의 일부라 합계에 더하지 않습니다. `total_tokens = input_tokens + output_tokens`입니다.
- 사용량을 못 얻은 호출은 0이 아니라 NULL(`unavailable`)입니다. `complete_total_tokens`는 미측정 호출이 없을 때만 값이 있습니다.
- 상세 조회는 `queries.usage.sql`입니다. 토큰 수만으로 달러 비용을 추정하지 않습니다.

### 4-6. 합성 예제, 백업, 이전

```powershell
npm run db:seed        # robotable_demo에 합성 예시 한 번 (다시 하면 중복 ID로 실패·롤백)
npm run db:queries     # 합성 예시 기준 조회
python tools/handoff/handoff.py backup-db   # snapshots/robotable_research.sql.gz + checkpoint.json 갱신(LFS)
npm run db:backup -- robotable_research      # 로컬 백업(backups/, Git 제외)
```

- 기존 볼륨을 유지한 채 `.env` 비밀번호를 바꿔도 DB 계정 비밀번호는 바뀌지 않습니다. 스키마 SQL을 고쳐도 초기화 파일은 다시 적용되지 않으므로, 변경은 `migrations/`에 번호를 붙인 SQL로 추가합니다.
- 다른 PGlite 실험을 가져오는 도구는 `db:import`(기본 대상 `robotable_experiment_import`)입니다.
- 기존 PC에 합성 예제 DB `robotable`이 남아 있으면 `ALTER DATABASE robotable RENAME TO robotable_demo;`로 이름을 바꿉니다. 복원 명령은 기존 DB를 지우지 않습니다.
- 용어 사전과 레시피는 회사 미승인 초안입니다. DB의 `reviewer_id` 문자열만으로 사람의 승인을 증명하지 않습니다.

## 5. 운영 반영 확인

서비스 DB가 운영 서버에서 어느 버전까지 적용됐는지는 각 DB의 Flyway 기록으로 확인합니다.

Flyway 기록 표의 위치가 서비스마다 다릅니다. 로그인·앱 서비스는 자기 스키마에 두고(`spring.flyway.default-schema`), 분석 요청 서비스는 설정이 없어 `public`에 둡니다.

| DB | Flyway 기록 표 |
|---|---|
| 로그인 | `auth_service.flyway_schema_history` |
| 분석 요청 | `public.flyway_schema_history` (`robotable_service` 아님) |
| 앱 | `app_service.flyway_schema_history` |

```sql
-- 각 서비스 DB에서, 위 표의 이름으로
SELECT version, description, installed_on, success
  FROM app_service.flyway_schema_history ORDER BY installed_rank;
```

이 문서의 "실제 반영"은 master에 병합된 마이그레이션 기준입니다. 서버 적용 여부는 위 결과로 확인한 뒤 프로젝트 정보 시트에 적습니다.

## 6. 바꿀 때의 규칙

- **서비스 DB:** 해당 서비스의 `db/migration/`에 다음 번호(V8, V10 …)로 새 파일을 추가합니다. 이미 서버에 적용된 마이그레이션 파일은 고치지 않습니다. 운영 DB에 손으로 표를 만들지 않습니다.
- **설계안:** 먼저 `db/prototypes/<이름>/`에서 검증합니다. PGlite로 빠르게 확인하고, PostgreSQL 16에서 동시성까지 확인합니다. 그다음 서비스 마이그레이션으로 옮깁니다.
- **연구용 DB:** `db/migrations/`에 번호를 붙인 SQL로 추가하고, `schema.sql`은 최초 생성본으로 둡니다.
- 개인정보(계좌, 로그인 토큰 등)는 해시나 암호화 값만 둡니다. 비밀번호와 키는 `.env`와 서버 비밀 설정에만 둡니다.

## 7. 검토에서 나온 미해결 위험

2026-11-09 장효준 님 검토(master `760b0fdf` 코드 기준)에서 나온 것입니다. 코드로 사실은 확인했지만, 운영 DB에 실제로 데이터가 남았는지나 장애가 있었는지는 확인하지 않았습니다. 고치는 방향은 제안이고, 배포·삭제는 따로 결정한 뒤 진행합니다.

| 위험 | 지금 코드에서 확인한 것 | 제안 방향 |
|---|---|---|
| 계정 삭제 범위 (높음) | 앱은 앱 DB 삭제 뒤 로그인 DB 삭제만 부릅니다. 분석 요청 DB와 업로드 파일은 이 흐름에 없고, 중간에 실패하면 일부만 지워집니다([settings.tsx](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/760b0fdf52b29cedb1b4df4c89a2771e565d88c5/apps/cooking_app/src/app/%28tabs%29/settings.tsx#L138)) | 서버가 삭제 요청을 기록하고 서비스·파일별 상태와 재시도를 관리. 토큰 만료, 외부 게시물, 백업은 따로 처리 |
| 학습 동의 철회 뒤 사본 (높음) | 후보 CSV 내보내기는 내보내는 순간의 최신 동의만 봅니다(평가 내보내기도 같았습니다. 2026-11-10 V14부터 내보낸 것을 기록합니다). 이미 내보낸 사본과 학습 직전 동의는 관리하지 않습니다([CandidateExport.java](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/760b0fdf52b29cedb1b4df4c89a2771e565d88c5/services/app-service/src/main/java/com/robotable/app/CandidateExport.java#L53)) | 내보낸 기록 id·동의 버전·사본 위치를 남기고 학습 직전에 다시 확인. 보존·삭제 정책은 법률·약관 검토 후 확정 |
| 업로드 보존·용량 (높음) | 만료가 파일 삭제가 아니고, 업로드 세션 크기가 한도에 영구히 쌓입니다. 중단된 업로드도 한도를 씁니다([UploadSessions.java](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/760b0fdf52b29cedb1b4df4c89a2771e565d88c5/services/request-service/src/main/java/com/robotable/service/UploadSessions.java#L94)) | 보존 기간을 정한 뒤, 작업 중 파일을 보호하는 정리 대기열·재시도·삭제 확인과 DB·디스크 용량 대사 |
| 백업·복구 (높음) | 저장소의 복구 시험은 쓰기를 멈춘 로컬 실험뿐입니다. 운영 백업이 있는지는 모릅니다([request-service README](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/760b0fdf52b29cedb1b4df4c89a2771e565d88c5/services/request-service/README.md#L53)) | 세 DB와 영상·결과 파일·키의 책임자, 백업 주기·보존 기간을 정하고 격리 환경에서 DB와 파일을 함께 복원해 검증 |
| `request_id` 소유자 | 앱 서버가 소유자를 확인하지 않고 저장합니다(1절 주의) | 연결할 때 요청 소유자 확인과 불일치 대사 |

**결정과 설계안 (2026-11-09 갱신)**

| 위험 | 결정 | 설계안 | 운영 반영 |
|---|---|---|---|
| 계정 삭제 범위 | 탈퇴는 계정 삭제 절차로 전부 지움 | [`db/prototypes/account_deletion_v1/`](prototypes/account_deletion_v1/README.md) (S15P31E109-522) | 아직 없음. 세 서비스 구현 필요 |
| 학습 동의 철회 뒤 사본 | **원본 보존 + 이미 내보낸 사본을 포함해 향후 학습에서 제외(`exclude`)** | [`db/prototypes/export_consent_v1/`](prototypes/export_consent_v1/README.md) (S15P31E109-523) | master 반영(V14, !423, S15P31E109-530). 운영 서버 배포 전 |
| 업로드 보존·용량 | 프로젝트 기간 **1년** 보존. 이후는 로보터블이 인수해 결정 | 아직 없음 | 아직 없음 |
| 백업·복구 | 프로젝트 이후 방침은 로보터블이 인수해 결정. 서버 변경 전 백업과 복구 방법 확인은 팀이 함 | 아직 없음 | 미확인 |

설계안의 시험 통과는 서버 기능 구현·배포 완료가 아닙니다. "운영 반영" 칸이 채워질 때까지 위험은 남아 있습니다.

## 8. 주요 파일 (`db/` 폴더)

| 파일 | 역할 |
|---|---|
| `schema.sql`, `migrations/` | 연구용 DB 테이블·외래 키·제약·트리거·뷰 |
| `seed_example.sql`, `queries*.sql` | 합성 예시와 조회 예시 |
| `compose.yaml`, `.env.example` | 로컬 PostgreSQL·Adminer |
| `validate.mjs`, `tests/` | 서버 없이 실행하는 검증(PGlite) |
| `scripts/local-db.mjs`, `scripts/import-experiment.mjs` | 로컬 실행·백업, PGlite 실험 가져오기 |
| `export.schema.json`, `export.example.json` | 라벨 교환 형식과 합성 예시 |
| `snapshots/`, `archive/` | 연구용 DB 백업(LFS) |
| `prototypes/` | 서비스 DB 설계안: `analysis_pipeline_v1`, `recipe_schema_v1`, `reward_payout_v1`, `account_deletion_v1`, `export_consent_v1` |
| `docs/` | 프로젝트 DB 관계·동작 흐름(`db-overview-20261109.svg`), 연구용 DB 기록 그림(2026-10-13 PNG 두 장) |

초기화 SQL과 PostgreSQL 데이터 볼륨은 [Docker의 PostgreSQL 안내](https://docs.docker.com/guides/postgresql/)와 [공식 이미지 설명](https://hub.docker.com/_/postgres)을 따릅니다.
