# app-service 서버 실행 인계 (k15e109)

관련 작업: S15P31E109-305 · 기준: S15P31E109-266(뼈대)·273(미션·동의·me)·286(운영 로그인 토큰 `prod-jwt`) · 형식: request-service [deploy](../../request-service/deploy/README.md)(S15P31E109-289)

**이 폴더는 준비물과 순서입니다. 서버의 설치·실행은 사람이 직접 합니다.** 이 문서를 만든 에이전트는 서버에 접속하지 않았습니다. 아래 순서는 이 PC에서 같은 jar·같은 환경 파일 형식·PostgreSQL 16으로 한 번 돌려 본 것입니다([로컬 리허설](#로컬-리허설-결과)).

| 파일 | 용도 |
|---|---|
| `postgres-setup.sql` | 전용 DB 계정 `robotable_app`과 데이터베이스 `robotable_app_prod`. 비밀번호는 파일에 없음 |
| `app-service.env.example` | 환경 파일 예시. 이름만 있고 값은 비어 있음 |
| `robotable-app.service` | systemd 유닛 템플릿: 전용 사용자, 실패 시 재시작, 힙 512MiB |
| `NGINX_APP.md` | 진미리님께 드릴 Nginx 요청(`/api/app/` → `127.0.0.1:8010`) |
| `local-rehearsal-20261029.json` | 이 PC 리허설 결과(비밀값 없음) |

## 0. 준비 확인 (읽기만 합니다)

```sh
java -version                                  # 17 이상 (진미리님 확인: openjdk 17.0.20.1 설치됨)
systemctl is-active postgresql; psql --version
ss -ltnp | grep -E ':(8010|8020|5432)\b'        # 8010이 비어 있어야 함, 8020은 로그인 서비스
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8020/api/auth/.well-known/jwks.json   # 200
```

## 1. jar 만들기

```sh
cd services/app-service
./mvnw test                     # 통합 시험(내장 PostgreSQL)
./mvnw -DskipTests package
sha256sum target/app-service-0.1.0-SNAPSHOT.jar
scp target/app-service-0.1.0-SNAPSHOT.jar <계정>@k15e109.p.ssafy.io:/tmp/app-service.jar
```

## 2. 실행 계정과 폴더

```sh
sudo useradd --system --home-dir /srv/robotable-app --shell /usr/sbin/nologin robotable-app
sudo install -d -o robotable-app -g robotable-app -m 750 /srv/robotable-app
sudo install -d -o root -g root -m 755 /opt/robotable-app
sudo install -o root -g root -m 644 /tmp/app-service.jar /opt/robotable-app/app-service.jar
sudo install -d -o root -g robotable-app -m 750 /etc/robotable-app
```

app-service는 파일을 쓰지 않습니다(영상은 request-service가 받음). `/srv/robotable-app`은 작업 폴더로만 씁니다.

## 3. PostgreSQL 계정과 데이터베이스

```sh
sudo -u postgres psql -v ON_ERROR_STOP=1 -f services/app-service/deploy/postgres-setup.sql
sudo -u postgres psql -c '\password robotable_app'      # 여기서 비밀번호 입력. 명령줄·파일에 쓰지 않습니다
```

- request-service(`robotable_request` / `robotable_service_prod`)와 계정·DB를 나눕니다.
- 스키마 `app_service`와 Flyway 기록 표는 서비스가 첫 시작 때 만들고, 소유자는 `robotable_app`이 됩니다. 미리 만들지 않습니다. `public`에는 아무것도 만들지 않습니다.

## 4. 환경 파일

```sh
sudo install -o root -g robotable-app -m 640 services/app-service/deploy/app-service.env.example /etc/robotable-app/app-service.env
sudo editor /etc/robotable-app/app-service.env
sudo grep -nE '^[A-Z_]+=$' /etc/robotable-app/app-service.env   # 아무것도 안 나와야 함
```

| 이름 | 넣을 값 |
|---|---|
| `APP_SERVICE_PORT` | `8010` (서비스는 항상 127.0.0.1에만 열림) |
| `APP_DB_URL` | `jdbc:postgresql://127.0.0.1:5432/robotable_app_prod` |
| `APP_DB_USER` / `APP_DB_PASSWORD` | `robotable_app` / 3단계에서 정한 값 |
| `APP_AUTH_MODE` | **`prod-jwt`** (`dev-header`는 인터넷에 열면 안 됨) |
| `APP_AUTH_JWKS_URI` | `http://127.0.0.1:8020/api/auth/.well-known/jwks.json` |
| `APP_AUTH_ISSUER` | `https://k15e109.p.ssafy.io/api/auth` |
| `APP_AUTH_ALLOW_LOCAL_TEST_KEYS` | **`false`** |

토큰 `aud`는 코드에 `robotable-app`으로 고정되어 있고, 로그인 서비스는 `aud = ["robotable-request", "robotable-app"]`으로 발급합니다(auth-service `TokenIssuer.java`, S15P31E109-284 브랜치에서 확인).

## 5. 시작과 확인

```sh
sudo install -m 644 services/app-service/deploy/robotable-app.service /etc/systemd/system/robotable-app.service
sudo systemctl daemon-reload && sudo systemctl enable --now robotable-app
journalctl -u robotable-app -n 50 --no-pager    # "Successfully applied 1 migration", "Started Application"
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8010/api/app/v1/me   # 401 (토큰 없음) = 정상
```

그다음 [NGINX_APP.md](NGINX_APP.md)를 진미리님께 전달하고, 연결 뒤 `https://k15e109.p.ssafy.io/api/app/v1/me`도 401인지 확인합니다. 앱에서 설정 → 팀 앱 서비스 → 로그인 → 연결하기로 끝까지 확인합니다.

**되돌리기:** `sudo systemctl disable --now robotable-app`. DB는 그대로 남습니다(지우지 않음).

## 로컬 리허설 결과

2026-10-29, 이 PC(Windows, Java 17) + Docker `postgres:16-alpine`(16.15). 자세한 값은 [local-rehearsal-20261029.json](local-rehearsal-20261029.json).

| 확인 | 결과 |
|---|---|
| `postgres-setup.sql` (ON_ERROR_STOP) | 성공 |
| 시작·마이그레이션 | 3.5초, `app_service` v1 적용, 소유자 `robotable_app`, `public` 표 0개 |
| 열린 주소 | `127.0.0.1`만 |
| `/me` 토큰 없음 · `X-Owner-Id`만 · 잘못된 Bearer | 모두 **401** |

확인하지 못한 것: 실제 로그인 토큰으로 200(브라우저 로그인 필요), systemd 유닛(Windows), Nginx 연결.
