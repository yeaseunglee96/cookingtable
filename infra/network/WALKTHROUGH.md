# -190 서버 네트워크 읽기 안내

S15P31E109-190 · 진미리 · 기준 커밋 `3154d27cb`(이 문서의 줄 번호·해시는 모두 이 커밋 기준)

팀 코드 읽기 도구(`tools/code_reader`)는 `.conf`·셸 스크립트·systemd 파일을 보여 주지 않아서, 같은 원칙(커밋 고정·파일 SHA-256·줄 범위·흐름 순서)으로 이 문서에 적었다. 링크를 누르면 GitLab에서 그 커밋의 그 줄로 간다.

```mermaid
flowchart LR
  B["브라우저·휴대폰 앱·작업자"] -->|"443 TLS"| N{"Nginx (k15e109)"}
  N -->|"IP·다른 이름"| X["TLS 거절 / 444"]
  N -->|"/ → 302"| A["/app/ 정적 파일"]
  N -->|"/api/ · /api/v1/inputs · /api/v1/uploads/"| R["request-service :8000"]
  N -.->|"/api/app/ (보류)"| P["app-service :8010"]
  N -.->|"/api/auth/ (배포 때)"| U["auth-service :8020"]
  N -->|"/internal/ · /ops/"| Z["404"]
  R --> D[("PostgreSQL 127.0.0.1:5432")]
  P --> D
  U --> D
  D -.->|"매일 04:30 KST"| K["백업 /var/backups/k15e109-db"]
```

| 순서 | 무엇 | 파일 · 줄 | SHA-256(앞 12자) |
|---|---|---|---|
| 1 | 브라우저가 https://k15e109.p.ssafy.io 로 들어온다 | [default 116–148](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/sites-available/default#L116-148) | `bed0243b924c` |
| 2 | 우리 이름이 아닌 접속은 TLS 단계에서 끊는다 | [default 159–165](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/sites-available/default#L159-165) | `bed0243b924c` |
| 3 | 모든 응답에 붙는 보안 헤더 | [k15e109-security-headers.conf 4–15](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/snippets/k15e109-security-headers.conf#L4-15) | `21a8020c6af6` |
| 4 | 첫 주소와 웹 화면 | [k15e109-web.conf 3–18](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/snippets/k15e109-web.conf#L3-18) | `2b3c90ac1998` |
| 5 | API 경로를 서비스별로 나눈다 | [k15e109-api.conf 4–44](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/snippets/k15e109-api.conf#L4-44) | `db3c0bb94218` |
| 6 | 앱 서비스·로그인 서비스 경로(서버에는 아직 없음) | [k15e109-api.conf 45–67](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/snippets/k15e109-api.conf#L45-67) | `db3c0bb94218` |
| 7 | 요청 수 제한 영역 | [k15e109-limits.conf 3–7](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/nginx/conf.d/k15e109-limits.conf#L3-7) | `a3ec775346f5` |
| 8 | SSH 접속 강화 | [60-k15e109-hardening.conf 5–13](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/ssh/sshd_config.d/60-k15e109-hardening.conf#L5-13) | `a27606bcce7c` |
| 9 | DB 백업(서비스 DB가 생기면 설치) | [k15e109-db-backup 22–39](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/3154d27cb728f62a60f184a36834d1380ec01b5c/infra/network/server/backup/k15e109-db-backup#L22-39) | `cf222b09f749` |

## 단계별 설명

### 1. 브라우저가 https://k15e109.p.ssafy.io 로 들어온다

443 server 블록이 인증서(Let's Encrypt)로 TLS를 받고, 우리 설정 조각 세 개(API·보안 헤더·웹)를 include한다. http(80)는 같은 파일 아래쪽 블록이 https로 301.

- 파일: `infra/network/server/nginx/sites-available/default` 116–148행 · SHA-256 `bed0243b924cb6306913e109f753bebc7274b47c46280642ed37db42b384f23e`

### 2. 우리 이름이 아닌 접속은 TLS 단계에서 끊는다

IP나 다른 이름(SNI)으로 오면 ssl_reject_handshake로 인증서도 보여 주지 않고 끊는다. 우리 이름으로 TLS를 연 뒤 다른 Host를 보내면 return 444(10/28 보안 점검에서 추가).

- 파일: `infra/network/server/nginx/sites-available/default` 159–165행 · SHA-256 `bed0243b924cb6306913e109f753bebc7274b47c46280642ed37db42b384f23e`

### 3. 모든 응답에 붙는 보안 헤더

HSTS 30일, nosniff, iframe은 같은 사이트만, Referrer 축소, CSP는 먼저 보고 전용(배포본을 분석해 만들고 로컬 강제 모드로 위반 0 확인), Permissions-Policy로 카메라·마이크는 우리 페이지만.

- 파일: `infra/network/server/nginx/snippets/k15e109-security-headers.conf` 4–15행 · SHA-256 `21a8020c6af691a56aa02b2d7b7d663218e6f5e51db545231ae9a15f7eba6b70`

### 4. 첫 주소와 웹 화면

/ 는 /app/ 으로 302(임시라 나중에 소개 페이지로 바꿀 수 있음). /admin/ 은 대시보드 파일·비밀번호 파일이 생길 때까지 주석으로 보류. /app/ 은 예승님 cooking-app 설정을 include.

- 파일: `infra/network/server/nginx/snippets/k15e109-web.conf` 3–18행 · SHA-256 `2b3c90ac1998ef32ca170bc66a94454c912704e38aaa50ce967a536d6fe126be`

### 5. API 경로를 서비스별로 나눈다

/api/ → request-service(127.0.0.1:8000, 10MB). /api/v1/inputs 34MB·버퍼링 없음, /api/v1/uploads/ 조각 20MB·버퍼링 없음. /internal/·/ops/ 는 밖에서 404(prod-jwt가 403, 워커 인증 전).

- 파일: `infra/network/server/nginx/snippets/k15e109-api.conf` 4–44행 · SHA-256 `db3c0bb9421869561cfdc18b7ab0810ff0e61a8332e4045d478273584a9552c8`

### 6. 앱 서비스·로그인 서비스 경로(서버에는 아직 없음)

/api/app/ → app-service(8010, 운영 로그인 붙은 뒤 반영), /api/auth/ → auth-service(8020, 분당 60 제한). 더 긴 접두사라 /api/ 보다 먼저 잡힌다. 서버 사본에서는 이 두 블록을 빼고 올렸다.

- 파일: `infra/network/server/nginx/snippets/k15e109-api.conf` 45–67행 · SHA-256 `db3c0bb9421869561cfdc18b7ab0810ff0e61a8332e4045d478273584a9552c8`

### 7. 요청 수 제한 영역

http 영역에 IP별 제한 구역 세 개를 둔다(작업자 초당 20, 운영 초당 5, 로그인 분당 60). 넘으면 429.

- 파일: `infra/network/server/nginx/conf.d/k15e109-limits.conf` 3–7행 · SHA-256 `a3ec775346f55718b730e86c3a1a81b51135a93274ad2943884518af2cb867ad`

### 8. SSH 접속 강화

키 로그인만, X11 끔, 연결당 인증 3번, 로그인 대기 30초, root 로그인 금지. TCP 전달은 DB 터널 때문에 남김.

- 파일: `infra/network/server/ssh/sshd_config.d/60-k15e109-hardening.conf` 5–13행 · SHA-256 `a27606bcce7c9ebaef44c7a046fb022eb4653df0929c42260c3e400e7cfb2fa1`

### 9. DB 백업(서비스 DB가 생기면 설치)

robotable_* DB마다 pg_dump -Fc → pg_restore --list로 읽히는지 확인한 뒤에만 이름을 바꿔 저장. 계정 정보는 비밀번호 없이. 14일 지난 것만 지움. WSL PostgreSQL에서 새 DB로 복원해 원본과 같음을 확인.

- 파일: `infra/network/server/backup/k15e109-db-backup` 22–39행 · SHA-256 `cf222b09f749321a3d323f48e96780a275edb536c1d9f3357981a2add605855e`

## 확인한 것

- 서버 반영은 모두 백업 → `nginx -t`/`sshd -t` 통과 → reload 순서, 실제 접속으로 확인(README의 날짜별 기록).
- 서버에 아직 없는 블록(`/api/app/`, `/api/auth/`)은 서버 설정 사본에 넣어 `nginx -t` 통과만 확인.
- 백업 스크립트는 WSL Ubuntu PostgreSQL 14에서 백업·복원(원본과 내용 해시 일치)까지 시험.
