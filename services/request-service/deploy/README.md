# request-service 서버 실행 인계 (k15e109)

관련 작업: S15P31E109-289 · 기준: 280(조각 업로드) + 283(운영 로그인 토큰 `prod-jwt`)

**이 폴더는 준비물과 순서입니다. 서버의 설치·실행은 사용자가 직접 합니다.** 이 문서를 만든 에이전트는 서버에 접속하거나 아무것도 바꾸지 않았습니다. 아래 순서는 이 PC에서 같은 jar·같은 환경 파일 형식·PostgreSQL 16으로 한 번 끝까지 돌려 본 것입니다([로컬 리허설](#로컬-리허설-결과)).

| 파일 | 용도 |
|---|---|
| `postgres-setup.sql` | 전용 DB 계정 `robotable_request`와 데이터베이스 `robotable_service_prod`. 비밀번호는 파일에 없음 |
| `request-service.env.example` | 환경 파일 예시. 이름만 있고 값은 비어 있음 |
| `robotable-request.service` | systemd 유닛 템플릿: 전용 사용자, 실패 시 재시작, `EnvironmentFile` |
| `NGINX_REQUEST.md` | 진미리님께 드릴 Nginx 요청 사항(조각 16MiB, `/api/v1` 전달, 타임아웃) |
| `local-rehearsal-20261028.json` | 이 PC 리허설 결과(비밀값 없음) |

서버 정보(조율 세션 확인): Ubuntu 24.04, t3.xlarge(vCPU 4, 메모리 16GB), GPU 없음, 디스크 여유 306GB, FFmpeg 6.1.1. Java·PostgreSQL 설치 여부는 아래 0단계에서 확인합니다.

## 0. 준비 확인 (읽기만 합니다)

```sh
lsb_release -ds; nproc; free -h
df -h /srv
java -version                 # 17 이상 필요(빌드 대상 Java 17). 없으면: sudo apt install openjdk-17-jre-headless
psql --version; systemctl is-active postgresql   # 없으면: sudo apt install postgresql  (Ubuntu 24.04 기본은 16)
ffprobe -version | head -1    # 6.1.1 확인됨
ss -ltnp | grep -E ':(8000|8010|5432)\b'          # 8000이 비어 있어야 함(app-service는 8010)
```

설치가 필요하면 설치 여부와 버전을 먼저 정하고 진행합니다. 이 문서는 패키지 설치를 대신하지 않습니다.

## 1. jar 만들기

개발 PC(또는 서버)의 저장소에서:

```sh
cd services/request-service
./mvnw -DskipTests package
sha256sum target/request-service-0.2.0-SNAPSHOT.jar      # 올린 파일과 같은지 서버에서 다시 비교
scp target/request-service-0.2.0-SNAPSHOT.jar <계정>@k15e109.p.ssafy.io:/tmp/request-service.jar
```

- 테스트(`./mvnw test`)는 PATH의 `ffmpeg`·`ffprobe`가 필요합니다. 이 PC에서는 conda `computer_vision` 환경의 것을 PATH 앞에 붙여 돌립니다.
- 서버에 올린 jar의 sha256을 기록해 둡니다. 같은 커밋에서 다시 빌드해도 해시가 같다는 보장은 확인하지 않았습니다.

## 2. 실행 계정과 폴더

```sh
sudo useradd --system --home-dir /srv/robotable-request --shell /usr/sbin/nologin robotable-request
sudo install -d -o robotable-request -g robotable-request -m 750 /srv/robotable-request /srv/robotable-request/artifacts
sudo install -d -o root -g root -m 755 /opt/robotable-request
sudo install -o root -g root -m 644 /tmp/request-service.jar /opt/robotable-request/request-service.jar
sudo install -d -o root -g robotable-request -m 750 /etc/robotable-request
df -B1 --output=avail /srv/robotable-request/artifacts   # 업로드 폴더가 있는 디스크의 여유(바이트)
```

**디스크 조건:** 서비스는 새 업로드 세션마다 "업로드 폴더 디스크 여유 < 영상 크기 + 20GiB"이면 507(`input_storage_full`)로 거절합니다. 보관 한도는 사용자당 10GiB·전체 200GiB(평생 누적, 정리 기능 없음)입니다. 306GB 여유에서 200GiB를 다 채워도 약 100GB가 남습니다. 저장 위치: `<artifact-root>/uploads/<upload_id>/<번호>.part`, 한 파일 업로드는 `<artifact-root>/inputs/`.

## 3. PostgreSQL 계정과 데이터베이스

```sh
sudo -u postgres psql -v ON_ERROR_STOP=1 -f services/request-service/deploy/postgres-setup.sql
sudo -u postgres psql -c '\password robotable_request'    # 여기서 비밀번호 입력. 명령줄·파일에 쓰지 않습니다
```

- 데이터베이스 이름은 **`robotable_service_`로 시작**해야 합니다. 서비스가 시작할 때 이름과 `recipe_pilot` 스키마가 없는지를 확인하고, 아니면 멈춥니다(연구 DB 보호). 시험용 `task209_` DB는 `local-fixture`에서만 받고, `prod-jwt`로 띄우면 거절합니다(`DedicatedDatabaseTest`).
- 스키마 `robotable_service`는 미리 만들지 않습니다. 서비스 첫 시작 때 Flyway V1이 만들고, 그 소유자가 `robotable_request`가 됩니다. 그래서 이 DB 안에서만 `CREATE` 권한을 줍니다. 슈퍼유저 권한은 없습니다.
- app-service(이예승)의 `app_service` 스키마와는 계정·DB를 나눕니다. app-service는 Flyway 기록을 `app_service` 스키마에 두고, request-service는 `public.flyway_schema_history`에 둡니다. 같은 DB에 둘 필요가 생기면 DB 이름 조건(`robotable_service_…`) 때문에 함께 정해야 합니다.
- 접속은 `127.0.0.1:5432` TCP + 비밀번호(scram-sha-256)입니다. Ubuntu 기본 `pg_hba.conf`의 `host all all 127.0.0.1/32 scram-sha-256` 줄로 됩니다. 확인: `sudo grep -nE '^host' /etc/postgresql/16/main/pg_hba.conf`

## 4. 환경 파일

```sh
sudo install -o root -g robotable-request -m 640 services/request-service/deploy/request-service.env.example /etc/robotable-request/request-service.env
sudo editor /etc/robotable-request/request-service.env      # 값 채우기
sudo grep -nE '^[A-Z_]+=$' /etc/robotable-request/request-service.env   # 아무것도 안 나와야 함
```

| 이름 | 넣을 값 |
|---|---|
| `SPRING_PROFILES_ACTIVE` | `prod-jwt` |
| `SERVICE_PORT` | `8000` (Nginx가 전달할 포트. 서비스는 항상 127.0.0.1에만 열림) |
| `SERVICE_DB_URL` | `jdbc:postgresql://127.0.0.1:5432/robotable_service_prod` |
| `SERVICE_DB_USER` / `SERVICE_DB_PASSWORD` | `robotable_request` / 3단계에서 정한 값 |
| `SERVICE_ARTIFACT_ROOT` | `/srv/robotable-request/artifacts` |
| `FFPROBE_BINARY` | `/usr/bin/ffprobe` (`command -v ffprobe`로 확인) |
| `SERVICE_AUTH_JWKS_URI` | `http://127.0.0.1:8020/api/auth/.well-known/jwks.json` (같은 서버의 로그인 서비스 내부 주소, 로그인 담당 권장값). 비어 있으면 시작하지 않음 |
| `SERVICE_AUTH_ISSUER` / `SERVICE_AUTH_AUDIENCE` | 토큰 약속의 `iss` / `robotable-request` (약속 초안 v0.1, 팀 합의 전) |
| `SERVICE_AUTH_ALLOW_LOCAL_TEST_KEYS` | **`false`**. `true`면 로컬 시험 키 토큰이 통과합니다 |
| `SERVICE_INTERNAL_KEY` (선택) | app-service와 나눠 쓰는 공유 키. 있어야만 영상 전달 내부 API(`/internal/v1/delivery/**`, [MEDIA_API.md](../MEDIA_API.md))가 켜집니다. 없으면 404 |

값을 비운 줄을 남기면 기본값이 아니라 빈 값이 들어갑니다. 그래서 위 `grep` 확인이 필요합니다.

## 5. systemd 등록과 시작

```sh
sudo install -m 644 services/request-service/deploy/robotable-request.service /etc/systemd/system/robotable-request.service
sudo systemd-analyze verify /etc/systemd/system/robotable-request.service
sudo systemctl daemon-reload
sudo systemctl enable --now robotable-request
systemctl status robotable-request --no-pager
```

유닛은 `robotable-request` 사용자로 `java -Xms256m -Xmx2g -jar /opt/robotable-request/request-service.jar`를 실행합니다. 실패하면 5초 뒤 다시 시작하고, 5분 안에 5번 실패하면 멈춥니다. 쓰기는 `/srv/robotable-request`만 됩니다(`ProtectSystem=strict`).

## 6. 마이그레이션 순서 확인

첫 시작 때 Flyway가 아래 순서로 한 번씩 적용합니다. 다시 시작하면 "up to date"로 아무것도 하지 않습니다. `clean`은 꺼져 있어 기존 데이터를 지우지 않습니다.

| 버전 | 내용 |
|---|---|
| V1 | `robotable_service` 스키마, 요청·시도 수명 주기 |
| V2 | 로컬 영상 입력·실행 상태 |
| V3 | 연구 등록부 |
| V4 | owner 기준 초안 게시 |
| V5 | 초안 권한 회수 감사 기록 |
| V6 | 품질 지표 비교 저장 |
| V7 | 조각 업로드(`upload_session`, `upload_part`, `media_input.storage_kind`) |

```sh
journalctl -u robotable-request -b --no-pager | grep -E 'Migrating|up to date|validated'
sudo -u postgres psql -d robotable_service_prod -c 'select version, description, success from flyway_schema_history order by installed_rank'
```

## 7. 동작 확인

```sh
curl -s -w '\n%{http_code}\n' http://127.0.0.1:8000/api/healthz           # 200, "status":"ok", artifact_storage.status "ready"
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/api/v1/capabilities   # 토큰 없으면 401
```

**시작 순서:** 로그인 서비스(`robotable-auth`)를 먼저 띄우고 `curl -s http://127.0.0.1:8020/api/auth/.well-known/jwks.json`이 키를 돌려주는지 본 뒤 이 서비스를 띄웁니다. 로그인 서비스 토큰과의 종단 확인은 로컬에서 `scripts/auth_service_e2e.sh`로 다시 돌릴 수 있습니다(`../AUTH_API.md`).

로그인 서비스가 실제 토큰을 발급하기 전에는 업로드를 끝까지 시험할 수 없습니다. 토큰이 생기면 `Authorization: Bearer <토큰>`으로 `GET /api/v1/capabilities`가 200이고 `resumable_upload.chunk_bytes`가 16777216인지 봅니다. 업로드 순서는 `../MEDIA_API.md`의 280 절을 따릅니다.

**이 프로필에서 닫혀 있는 것:** `prod-jwt`는 워커(`/internal/v1/**`)·운영(`/ops/v1/**`)·연구(`/api/v1/research/**`) 경로를 항상 403으로 막습니다. 워커 인증이 아직 없으므로 **서버에서는 업로드와 요청 접수까지만 되고 분석은 돌지 않습니다.** 워커 인증은 별도 작업입니다.

## 8. Nginx

Nginx·CI는 진미리님 담당입니다. 요청 사항은 [`NGINX_REQUEST.md`](NGINX_REQUEST.md)에 있습니다. 이 작업은 Nginx 설정을 바꾸지 않습니다.

## 9. 로그 보기

```sh
journalctl -u robotable-request -f                   # 실시간
journalctl -u robotable-request --since '10 min ago'
journalctl -u robotable-request -p warning -b        # 이번 부팅의 경고 이상
systemctl show robotable-request -p NRestarts        # 재시작 횟수
```

서비스는 영상 내용·토큰·비밀번호를 로그에 쓰지 않습니다. 시작 실패의 흔한 원인: 빈 환경 값, DB 이름 조건 불일치, `SERVICE_AUTH_JWKS_URI` 비어 있음, 8000 포트 사용 중, 업로드 폴더 권한.

## 10. 되돌리기

**첫 배포를 되돌릴 때** (데이터는 남깁니다):

```sh
sudo systemctl disable --now robotable-request
sudo rm /etc/systemd/system/robotable-request.service && sudo systemctl daemon-reload
```

서비스를 멈춘 뒤에도 Nginx 전달이 남아 있으면 `/api/v1` 요청은 502를 받습니다. 경로를 닫으려면 진미리님께 전달 설정 제거를 요청합니다. 데이터베이스 `robotable_service_prod`, 계정 `robotable_request`, 폴더 `/srv/robotable-request`, 환경 파일은 지우지 않습니다. 이것들을 지우는 것은 되돌릴 수 없는 일이라 별도 결정으로 합니다.

**새 버전에서 이전 jar로 되돌릴 때:**

```sh
sudo install -o root -g root -m 644 /opt/robotable-request/request-service.jar /opt/robotable-request/request-service.jar.prev   # 올리기 전에 미리 보관
sudo systemctl stop robotable-request
sudo mv /opt/robotable-request/request-service.jar.prev /opt/robotable-request/request-service.jar
sudo systemctl start robotable-request
```

jar를 되돌려도 **DB는 되돌아가지 않습니다.** 마이그레이션은 앞으로만 갑니다. 새 버전이 추가한 마이그레이션이 이미 적용된 DB에서 이전 jar가 시작되는지, 동작하는지는 시험하지 않았습니다. 새 마이그레이션이 들어간 버전을 올리기 전에는 DB 백업(`pg_dump`)을 먼저 해 둡니다.

## 로컬 리허설 결과

2026-10-28, 이 PC(Windows)에서 서버와 같은 순서를 돌렸습니다. Docker·WSL은 쓰지 않았습니다. 원본은 `local-rehearsal-20261028.json`입니다.

- **PostgreSQL:** 16.13(Maven 캐시의 zonky Windows 바이너리)으로 새 클러스터를 scram-sha-256, `127.0.0.1:55432`로 열었습니다. `postgres-setup.sql`은 그대로 실행했습니다.
- **jar와 환경 파일:** `./mvnw -DskipTests package`로 만든 jar를 썼습니다. 환경 파일은 `request-service.env.example`의 11개 이름을 모두 채웠습니다(`SERVICE_PORT=18000`, 로컬 시험 키 허용). 실행은 그 파일의 값만 JVM에 넘기는 방식(systemd `EnvironmentFile`과 같은 방식)이고, 같은 `java -Xms256m -Xmx2g -jar` 인자를 썼습니다.
- **토큰:** `tools/auth_token_fixture`의 로컬 시험 키와 JWKS(127.0.0.1:18089)를 썼습니다.

| 확인 | 결과 |
|---|---|
| 첫 시작: Flyway V1→V7 | 7개 모두 success, 스키마 `robotable_service` 소유자 `robotable_request`, 계정은 슈퍼유저·DB 생성 권한 없음 |
| 시작 → 첫 health 응답 | 6.28초(이 PC 1회) |
| `/api/healthz` | 200, `status: ok`, 저장소 `ready` |
| 토큰 없이 `/api/v1/capabilities` | 401 |
| 토큰으로 `/api/v1/capabilities` | 200, 조각 16,777,216바이트 |
| 업로드 세션 → 조각 0 PUT → 같은 조각 다시 PUT | 201(조각 1개) → 201 → 200(replay) |
| 상태 조회 → finalize | 조각 [0] → 200, `input_ref` 일치, 640×360·3.0초 |
| 고객 토큰으로 워커 경로 | 403 |
| 같은 DB로 다시 시작(JWKS 주소에 아무 서버도 없음) | Flyway "up to date", health 200, 토큰 없는 요청 401 |
| 토큰 없이 16MiB 본문 PUT(Nginx 요청서의 413 확인과 같은 요청, 서비스에 직접) | 401 |

**리허설과 서버의 차이:**
- systemd·`useradd`·`psql`·Nginx는 Windows에 없어서 실행하지 않았습니다.
  - SQL 파일은 psql 대신 JDBC 실행기로 같은 문장을 순서대로 돌렸습니다. `\connect`만 직접 처리했습니다.
  - 유닛 파일은 `systemd-analyze verify`를 아직 돌리지 않았습니다. 서버의 5단계에서 확인합니다.
- 업로드 영상은 합성 3초 영상(300,336바이트, 조각 1개)입니다. 16MiB 조각 여러 개와 실제 영상의 이어 올리기는 280의 시험에서 확인했습니다.
- JWKS에 연결되지 않을 때 토큰이 붙은 요청이 어떻게 응답하는지는 재지 않았습니다.
