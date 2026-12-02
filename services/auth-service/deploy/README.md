# auth-service 서버 배포 순서 (k15e109)

관련 작업: S15P31E109-284 · 담당 진미리 · request-service 배포 준비(-289, 장효준)와 같은 모양으로 맞췄습니다.

**2026-10-29 09:1x 이 순서대로 k15e109에 설치했습니다(진미리).** 아래는 실제로 한 순서와 결과입니다.

| 파일 | 용도 |
|---|---|
| `postgres-setup.sql` | 전용 계정 `robotable_auth`, 데이터베이스 `robotable_auth_prod`. 비밀번호는 파일에 없음 |
| `make-signing-key.sh` | 토큰 서명 키를 서버에서 만듦(개인키는 서버 밖으로 안 나감, 덮어쓰지 않음) |
| `auth-service.env.example` | 환경 파일 예시. 이름만 있고 값은 비어 있음 |
| `robotable-auth.service` | systemd 유닛: 전용 사용자, 파일 시스템 전체 읽기 전용, 실패 시 재시작 |

| 누가 | 무엇을 |
|---|---|
| 진미리 | 전부(10/29): Java 17 설치, `postgres-setup.sql` 실행(계정·DB는 다른 서비스와 분리라 장효준님께 알리고 직접), 계정·폴더, 서명 키, 환경 파일, systemd, Nginx `/api/auth/`, 확인 |

## 이 PC에서 확인한 것 (2026-10-28)

| 확인 | 결과 |
|---|---|
| `systemd-analyze verify robotable-auth.service` (WSL Ubuntu) | 이 유닛에 대한 오류·경고 없음 |
| `make-signing-key.sh` (WSL, root) | 키 폴더 `750 root:robotable-auth`, 키 `640 root:robotable-auth`, PKCS#8, 두 번째 실행은 새 파일(덮어쓰지 않음), 임시 파일 안 남음 |
| 그 키를 서비스 코드(`SigningKeys`)가 읽는지 | 읽음: JWKS에 RSA·RS256·sig·kid, 공개 값만 |
| 통합 시험 | 14/14 (상위 README) |
| 실제 서버 설치·실행(2026-10-29) | jar SHA-256 `cfb3cf62e21e…`(커밋 `31daa65a7`)을 이 PC·서버에서 대조. DB 비밀번호는 서버에서 무작위로 만들어 환경 파일에만 넣음(출력 안 함). 카카오·구글 키는 이 PC 비공개 파일을 복사해 붙이고 복사본 삭제(값 출력 안 함). `systemd-analyze verify` 문제 없음, `robotable-auth` active·재시작 0, Flyway V1·V2 적용, 8020은 127.0.0.1만 |
| 실제 로그인(2026-10-29) | 사이트에서 카카오·구글 로그인 → `/app/` → 갱신 200, 토큰 kid가 사이트 JWKS에 있음, 앱 설정의 로그인·로그아웃 동작(로그아웃 후 갱신 401) |
| 관리자 역할(2026-10-29 12:36) | 커밋 `90ff6a87f` jar로 교체(이전 `auth-service.jar.bak-20261029-before-admin`), 환경 파일에 `AUTH_ADMIN_OWNERS`(팀 공용 계정 owner 1개, 값은 서버에만) 추가(이전 `auth-service.env.bak-20261029-before-admin`). 시작 기록 "1 admin owner(s) configured", healthz 200 |
| 휴대폰 앱 로그인(2026-10-29 14:47) | 커밋 `c198e8895` jar(SHA-256 `8e01e817fa34c020…`, 이 PC·서버 대조)로 교체(이전 `auth-service.jar.bak-20261029-before-applogin`). Flyway V3 적용, 환경 파일 변경 없음(딥링크 기본 `cooking-record://auth`). 밖에서: 웹·앱 시작 302, 다른 딥링크·challenge 없음 400, 모르는 code 400 `invalid_grant`, JWKS 200. 실제 안드로이드 왕복은 앱 완성 후 |

## 0. 준비 확인 (읽기만)

```sh
java -version                                   # 17 이상
systemctl is-active postgresql
ss -ltnp | grep -E ':(8000|8010|8020|5432)\b'   # 8020이 비어 있어야 함
```

## 1. jar

```sh
cd services/auth-service && ./mvnw -DskipTests package
sha256sum target/auth-service-0.1.0-SNAPSHOT.jar
scp target/auth-service-0.1.0-SNAPSHOT.jar <계정>@k15e109.p.ssafy.io:/tmp/auth-service.jar   # 서버에서 sha256 다시 비교
```

## 2. 실행 계정과 폴더

```sh
sudo useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin robotable-auth
sudo install -d -o root -g root -m 755 /opt/robotable-auth
sudo install -o root -g root -m 644 /tmp/auth-service.jar /opt/robotable-auth/auth-service.jar
sudo install -d -o root -g robotable-auth -m 750 /etc/robotable-auth
```

서비스는 디스크에 쓰지 않습니다(상태는 모두 DB). 그래서 쓰기 폴더가 없습니다.

## 3. PostgreSQL (장효준님)

```sh
sudo -u postgres psql -v ON_ERROR_STOP=1 -f services/auth-service/deploy/postgres-setup.sql
sudo -u postgres psql -c '\password robotable_auth'        # 비밀번호는 여기서만 입력
```

첫 시작 때 Flyway가 `auth_service` 스키마와 V1(연결 표·갱신 토큰), V2(로그인 시도)를 만듭니다. 다른 서비스 DB와 계정·DB가 나뉘어 서로 읽지 못합니다.

## 4. 서명 키

```sh
sudo sh services/auth-service/deploy/make-signing-key.sh
# key: /etc/robotable-auth/keys/signing-YYYYMMDD-HHMMSS.pem   ← 이 경로를 5단계에 넣음
```

## 5. 환경 파일

```sh
sudo install -o root -g robotable-auth -m 640 services/auth-service/deploy/auth-service.env.example /etc/robotable-auth/auth-service.env
sudo editor /etc/robotable-auth/auth-service.env
sudo grep -nE '^[A-Z_]+=$' /etc/robotable-auth/auth-service.env     # 아무것도 안 나와야 함
```

| 이름 | 넣을 값 |
|---|---|
| `AUTH_SERVICE_PORT` | `8020` |
| `AUTH_DB_URL` | `jdbc:postgresql://127.0.0.1:5432/robotable_auth_prod` |
| `AUTH_DB_USER` / `AUTH_DB_PASSWORD` | `robotable_auth` / 3단계 값 |
| `AUTH_ISSUER` | `https://k15e109.p.ssafy.io/api/auth` (request-service `SERVICE_AUTH_ISSUER`, app-service `APP_AUTH_ISSUER`와 같아야 함) |
| `AUTH_PUBLIC_BASE_URL` | `https://k15e109.p.ssafy.io` (콜백이 `…/api/auth/oauth2/callback/kakao`가 됨 — 카카오 콘솔에 이미 등록) |
| `AUTH_SIGNING_KEY_FILE` | 4단계 경로 |
| `KAKAO_CLIENT_ID` / `KAKAO_CLIENT_SECRET` | 카카오 콘솔 REST API 키 / 클라이언트 시크릿(카카오 로그인 줄). 채팅·Git에 쓰지 않음 |
| `GOOGLE_…` | 쓸 때만 `#`을 지우고 넣음 |

## 6. systemd

```sh
sudo install -m 644 services/auth-service/deploy/robotable-auth.service /etc/systemd/system/robotable-auth.service
sudo systemd-analyze verify /etc/systemd/system/robotable-auth.service
sudo systemctl daemon-reload && sudo systemctl enable --now robotable-auth
journalctl -u robotable-auth -b --no-pager | grep -E 'Migrating|up to date|Started'
```

## 7. 확인

```sh
curl -s -w '
%{http_code}
' http://127.0.0.1:8020/api/auth/healthz   # {"status":"ok","database":"ok","signing_key":"ok"} 200
curl -s http://127.0.0.1:8020/api/auth/.well-known/jwks.json      # keys[0].kid 가 있고 "d" 가 없어야 함
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' http://127.0.0.1:8020/api/auth/oauth2/authorization/kakao   # 302 kauth.kakao.com
```

Nginx `/api/auth/`를 연 뒤(진미리, infra/network): 브라우저에서 `https://k15e109.p.ssafy.io/app/` → 설정 → "카카오로 로그인" → 앱으로 돌아와 로그인 상태가 되는지, `https://k15e109.p.ssafy.io/api/auth/.well-known/jwks.json` 200.

그다음 request-service·app-service 환경 파일에 JWKS 주소를 넣으면 운영 토큰 검사가 연결됩니다. 같은 서버 안이므로 **`http://127.0.0.1:8020/api/auth/.well-known/jwks.json`**을 권합니다(Nginx·인증서·요청 수 제한을 거치지 않음). `iss`는 그대로 공개 주소 `https://k15e109.p.ssafy.io/api/auth`입니다.

| 서비스 | JWKS | issuer |
|---|---|---|
| request-service | `SERVICE_AUTH_JWKS_URI=http://127.0.0.1:8020/api/auth/.well-known/jwks.json` | `SERVICE_AUTH_ISSUER=https://k15e109.p.ssafy.io/api/auth` |
| app-service | `APP_AUTH_JWKS_URI=http://127.0.0.1:8020/api/auth/.well-known/jwks.json` | `APP_AUTH_ISSUER=https://k15e109.p.ssafy.io/api/auth` |

로그인 서비스가 늦게 뜨거나 재시작 중이면 두 서비스가 공개키를 못 받아 잠깐 401이 날 수 있습니다. 그래서 로그인 서비스를 먼저 올리고 두 서비스를 올리는 순서를 권합니다.

## 서명 키 바꾸기

1. `make-signing-key.sh`로 새 키를 만듭니다.
2. 환경 파일에서 `AUTH_PREVIOUS_KEY_FILE`에 지금 키 경로, `AUTH_SIGNING_KEY_FILE`에 새 키 경로를 넣고 재시작합니다. JWKS에 두 키가 함께 나옵니다.
3. 1시간(접근 토큰 수명) + 5분(JWKS 캐시)이 지나면 `AUTH_PREVIOUS_KEY_FILE`을 다시 `#` 처리하고 재시작합니다. 옛 키 파일은 지워도 됩니다.

키가 새어 나갔다면 2단계를 건너뛰고 바로 새 키만 넣어 재시작합니다(모든 접근 토큰이 무효, 사용자는 갱신 쿠키로 다시 받음). **그다음 request-service·app-service도 재시작합니다**(`sudo systemctl restart robotable-request` 등). 두 서비스는 JWKS를 몇 분(라이브러리 기본 5분) 기억하므로, 재시작하지 않으면 빠진 키로 서명한 토큰이 그동안 통과합니다(장효준 !200 시험에서 관찰, 2026-10-28).

## 로그

```sh
journalctl -u robotable-auth -f
journalctl -u robotable-auth -b | grep 'oauth login failed'     # 실패 이유(예: KOE010 = 카카오 시크릿 불일치)
```

서비스는 토큰·키·카카오 계정 번호를 로그에 쓰지 않습니다.

## 되돌리기

```sh
sudo systemctl disable --now robotable-auth
```

Nginx `/api/auth/` 전달이 남아 있으면 로그인 주소가 502가 됩니다(전달 설정은 infra/network에서 되돌림). DB·계정·키·환경 파일은 지우지 않습니다. 지우는 것은 되돌릴 수 없어 따로 정합니다.
