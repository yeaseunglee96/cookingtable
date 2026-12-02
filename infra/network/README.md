# 팀 서버 네트워크 (k15e109.p.ssafy.io)

담당: 진미리 (Jira [S15P31E109-190](https://ssafy.atlassian.net/browse/S15P31E109-190)). DB·데이터·작업 관리 API는 장효준 담당.
이 폴더의 `server/`는 서버에 실제로 적용된 설정의 사본이다. 서버를 바꾸면 이 폴더도 같이 고쳐 커밋한다.

보안 점검: [OWASP Top 10:2025 기준 팀 서버 점검](OWASP_TOP10_2025.md) (2026-11-05, 분류 10개마다 막는 방법·근거·남은 일)

## 지금 상태 (2026-10-25)

| 항목 | 값 |
|---|---|
| 주소 | `https://k15e109.p.ssafy.io` (13.209.14.22, 서울 리전 Lightsail t3.xlarge, Ubuntu 24.04.4) |
| 열린 포트 | 22(SSH, 키 로그인만), 80·443(Nginx). UFW와 Lightsail 방화벽 둘 다 |
| 닫힌 포트 | 5432(PostgreSQL, 127.0.0.1 전용), 8000(API, 127.0.0.1 전용) — 밖에서 닿지 않아야 한다 |
| HTTPS | Let's Encrypt, 이메일 미등록, certbot 자동 갱신(타이머), 만료 2027-01-23 |
| http | 도메인으로 오면 https로 301 이동, IP로 오면 응답 없이 끊음(444) |
| 보안 헤더 | HSTS(1일), nosniff, X-Frame-Options SAMEORIGIN, Referrer-Policy. Nginx 버전 숨김 |
| SSH 보호 | fail2ban: 10분 안에 5번 실패한 주소를 10분 차단 |
| 사용량 기록 | vnstat(네트워크 전송량 일·월별, 2026-10-25부터) |

## API 연결 규칙 (장효준님과 합의, 2026-10-27 실제 API 경로로 갱신)

외부 요청은 주소를 그대로 둔 채 `127.0.0.1:8000`으로 넘긴다(접두사를 바꾸지 않는다). 경로는 `services/request-service/openapi.json`을 따른다.

| 경로 | 본문 최대 | 시간 제한 | 요청 수 제한 | 용도 |
|---|---:|---:|---|---|
| `/api/` | 10MB | 60초 | 없음 | 앱·고객 API (`/api/healthz`, `/api/v1/**`) |
| `/api/v1/inputs` (정확히 이 주소) | 34MB | 본문 수신 120초, 버퍼링 없이 바로 전달 | 없음 | 앱 영상 업로드. API 한도 32MiB(`MEDIA_API.md`)에 multipart 여유를 더함. finalize·조회는 `/api/` 규칙 |
| `/api/v1/uploads/` (아래 전체) | 20MB | 본문 수신 120초, 버퍼링 없이 바로 전달 | 없음 | 조각 이어 올리기(장효준 10/28 결정): 조각 하나 ≤ 16MiB, 영상 전체 ≤ 400MiB는 API가 검사. 시작 요청 `= /api/v1/uploads`는 1MB |
| `/internal/` | — | — | — | **밖에서 막음(404), 2026-10-28 15:2x 서버 반영.** 장효준님 -289 요청: request-service `prod-jwt`가 워커 경로를 403으로 막고 워커 인증이 아직 없으므로 Nginx에서 한 겹 더 막음. 워커 인증이 생기면 다시 연다 |
| `/ops/` | — | — | — | **밖에서 막음(404), 서버 반영.** 위와 같은 이유. 관리 대시보드를 붙일 때 운영 인증과 함께 다시 정함 |
| `/api/app/` | 1MB | 60초 | 없음 | 요리기록 앱 서비스(이예승, `services/app-service`, 127.0.0.1:8010). 2026-10-28 분담 합의. **수정안만, 서버 미반영.** 운영 로그인이 붙은 뒤에 연다(이예승님 10/28 요청: 지금은 시험용 `X-Owner-Id` 헤더를 그대로 믿어 열면 남의 기록·동의를 바꿀 수 있음) |
| `/api/auth/` | 16KB | 30초 | IP당 분당 60, 순간 30 | 로그인 담당(진미리, `services/auth-service`, 127.0.0.1:8020, S15P31E109-284): 카카오·구글 로그인, 토큰 갱신·로그아웃, 공개키(JWKS). **2026-10-29 서버 반영.** request·app 서비스는 JWKS를 127.0.0.1:8020에서 직접 읽음 |
| `/admin/` | | | | 관리 대시보드 정적 화면(`/var/www/admin_dashboard/`, `tools/admin_dashboard/deploy.sh`). 팀 전용이라 Nginx 비밀번호(아이디 `robotable`, 비밀번호는 저장소 밖에서 전달). **2026-10-30 서버 반영(장효준, S15P31E109-245)** |
| `/app/` | | | | 요리기록 앱 웹 빌드(`/var/www/cooking_app/`). 설정은 `apps/cooking_app/deploy/nginx-cooking-app.conf` |

- 처음 합의한 `/api/uploads/`(2GB)와 `/api/worker/`는 API가 쓰지 않아 지웠다(2026-10-27 장효준님 서버 점검).
- 2026-10-27 확인: 서버에 12MB를 `POST /api/v1/inputs`로 보내면 API에 닿기 전에 Nginx가 413을 낸다(그 경로가 `/api/` 10MB 규칙에 걸림). 위 `/api/v1/inputs` 줄이 이 문제를 고친다.
- 요청 수 제한 값은 시작값이다. 팀 PC는 같은 싸피 공인 IP를 나눠 쓸 수 있어 작업자 쪽을 넉넉히 잡았다. 폴링 간격이 정해지면 다시 맞춘다. 넘으면 429.
- API로 넘기는 헤더: `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`.
- 보안 헤더는 Nginx가 붙이므로 API에서 같은 헤더를 또 넣지 않는다.
- 2026-10-28 09:3x 서버 반영(진미리): 위 표 전부(`/admin/` 제외). 백업 `/root/nginx-20261028-before-190.tgz`(`/etc/nginx` 전체). `k15e109-api.conf`·`k15e109-web.conf`·`conf.d/k15e109-limits.conf`를 올리고 server 블록 include를 `k15e109-cooking-app.conf` → `k15e109-web.conf`로 바꿨다. `nginx -t` 통과 후 reload. 확인: 12MB `POST /api/v1/inputs`는 Nginx를 통과(API 없어 502, 전에는 413), 40MB는 413, `/api/healthz`·`/internal/v1/`·`/ops/v1/` 502(API 미가동), `/admin/` 404, `/app/` 200, IP로 HTTPS는 TLS 거절(curl 35).
- 같은 날 `/app/` 재배포: master `e0c9adca7` 웹 빌드(앱 테스트 9개 통과). 이전 판은 `/var/www/cooking_app.old`. `/app/`·`/app/explore`·`/app/settings` 200, 브라우저 콘솔 오류 없음.
- 같은 날 09:5x(이예승님 요청): 첫 주소 `/`를 `/app/`으로 임시 이동(302, `k15e109-web.conf`의 `location = /`). 백업 `snippets/k15e109-web.conf.bak-20261028-before-root`, `nginx -t` 통과 후 reload. 확인: `/` 302 → `/app/` 200, 보안 헤더 유지, `/index.html`·`/api/`·`/admin/`은 그대로, http는 https로 301.
- 같은 날 10:1x `/app/` 재배포(이예승님 요청): master `2ca77de09`(-260 알림·배지, -261 주간 미션, -262 주간 랭킹). 새 의존성 `expo-notifications` 때문에 `npm ci` 다시 실행, 앱 테스트 21개 통과·`tsc --noEmit` 오류 0. 이전 판은 `/var/www/cooking_app.old`. 확인: `/` 302, `/app/`·`/app/explore`·`/app/settings`·`/app/ranking` 200, 홈에 미션·랭킹 카드, 소스맵 0, 브라우저 콘솔 오류 없음.
- 같은 날 11:4x 조각 업로드 경로 서버 반영(장효준님 결정): `/api/v1/uploads/` 20MB·버퍼링 없음, 시작 요청 `= /api/v1/uploads` 1MB. 서버에는 `/api/app/` 블록을 뺀 사본을 올렸다(운영 로그인 뒤에 연다). 백업 `snippets/k15e109-api.conf.bak-20261028-before-uploads`, `nginx -t` 통과 후 reload. 확인: 16MiB `PUT /api/v1/uploads/x/parts/0` Nginx 통과(API 미가동 502), 25MB 413, 12MB `POST /api/v1/uploads` 413, 다른 `/api/v1/...` 12MB 413(10MB 그대로), `/api/app/v1/me`는 `/api/` 규칙으로 request-service 쪽(앱 서비스 미공개), `/` 302, `/app/` 200.
- 같은 날 15:2x `/internal/`·`/ops/` 외부 차단(404) 서버 반영(장효준님 -289 요청): 서버에는 `/api/app/`·`/api/auth/` 블록을 뺀 사본(각 서비스 배포 때 반영). 백업 `snippets/k15e109-api.conf.bak-20261028-before-internal-ops`, `nginx -t` 통과 후 reload. 확인: `/internal/v1/…`·`/ops/v1/…` 404, `/api/healthz`·`/api/v1/capabilities` 502(API 미가동), 16MiB 조각 PUT Nginx 통과(502), `/` 302, `/app/` 200, 보안 헤더 유지.
- 같은 날 16:1x 보안 점검(읽기만) → 보완 4개 서버 반영(진미리). 백업 `/root/backup-20261028-before-sec2/`. `nginx -t`·`sshd -t` 통과 후 reload, 새 SSH 접속 OK.
  - 점검에서 좋았던 것: 비밀번호·키보드 로그인 꺼짐, root 키 없음, 인증 시도 3, UFW 22·80·443만, 5432는 127.0.0.1, PostgreSQL scram-sha-256, fail2ban(누적 차단 7), 자동 보안 업데이트 켜짐, 인증서 2027-01-23·certbot 타이머, TLS 1.0·1.1 거절, 버전 숨김, TRACE·OPTIONS 405, `/app/.env`·`/app/.git/config`는 실제 파일이 아니라 앱 첫 화면(SPA)이 나옴(해시 동일), 8000·8010·8020 등 외부 차단, 로그인 서비스 비밀값은 Git 기록·로그 어디에도 없음
  - 고친 것 1: 우리 도메인으로 TLS를 연 뒤 다른 Host 헤더를 보내면 기본 Nginx 환영 페이지(200)가 나왔음 → 기본 443 서버에 `return 444`(이제 응답 없이 끊음)
  - 고친 것 2: `/index.nginx-debian.html`(기본 환영 페이지 파일)이 200 → 파일 제거(404)
  - 고친 것 3: HSTS 1일 → 30일(`max-age=2592000`, includeSubDomains 없음)
  - 고친 것 4: SSH `PermitRootLogin without-password` → `no`
  - 남은 것: 보안 업데이트 33개·재부팅(커널·libc) — 장효준님과 시간 조율 중
- **2026-11-05 10:3x 커널 네트워크 설정 강화(진미리, S15P31E109-426, 사용자 승인):** `/etc/sysctl.d/99-k15e109-network.conf` — `send_redirects` 1→0(라우터가 아님), `rp_filter` 2(느슨)→1(엄격), all·default·ens5 모두. 백업 `/root/backup-20261105-sysctl/before.txt`(이전 값). 확인: PostgreSQL·request-service·auth-service 응답, 인스턴스 메타데이터·밖으로 나가는 HTTPS, 외부 점검 전부 통과. 되돌리기: 파일을 지우고 `sudo sysctl --system`.
- **2026-11-05 10:18 SSH 접속 계정을 ubuntu로 제한(진미리, S15P31E109-422, 사용자 승인):** `60-k15e109-hardening.conf`에 `AllowUsers ubuntu`. 로그인 셸이 있는 root·postgres·deploy(-196 CI 초안, 키 없음)는 SSH로 못 들어옴. Lightsail 브라우저 SSH도 ubuntu라 콘솔 접근은 그대로. 백업 `/root/backup-20261105-ssh/`, 적용 전 3분 뒤 자동 되돌리기(`systemd-run`)를 걸고 `sshd -t` → reload → 새 접속 성공 확인 뒤 취소. 확인: `sshd -T` allowusers ubuntu, ubuntu 새 접속 성공, deploy 거절.
- **2026-11-05 09:43 OWASP Top 10:2025 점검과 스캐너 차단(진미리, S15P31E109-415, 사용자 승인):** [점검표](OWASP_TOP10_2025.md). `snippets/k15e109-deny.conf`(숨김 경로·스크립트 확장자 404)를 `k15e109-web.conf`에서 include, fail2ban `k15e109-scan`(10분 3번 → 하루 차단, SSAFY 출구 주소 제외) 추가. 백업 `/root/backup-20261105-owasp/`, `nginx -t`·`fail2ban-client -t` 통과 후 reload. 확인: `/app/.env`·`/x.php` 404, `/.well-known/` 정상 404, `/app/`·`/app/settings`·앱 묶음 JS·`/legal/privacy`·`/api/auth/healthz` 200, `/admin/` 401, 외부 점검 전부 통과, 서버 보고서 경고 0(24시간 스캐너 요청 20건·13개 주소).
- **2026-10-30 16:2x `/design/` 켜기 — UI 판단 기준 디자인 시스템 페이지(장효준, S15P31E109-366, 사용자 승인):** `tools/design_system/deploy.sh`로 페이지 파일을 `/var/www/design_system/`(root 644)에 올리고 `k15e109-web.conf`에 `/design/` 블록을 더했다. `/admin/`과 같은 비밀번호 파일, 같은 요청 제한 영역 `k15e109_admin`(두 경로의 시도가 합쳐서 세어짐), `add_header` 없음(서버 공통 보안 헤더·사이트 CSP 유지), `expires -1`. 처음 반영(16:2x)에는 `limit_req`가 빠져 있어 16:4x에 더했다. 백업 `snippets/k15e109-web.conf.bak-20261030-before-design`(·`-before-design-comment`·`-before-design-limit`), 매번 `nginx -t` 통과 후 reload(실패하면 백업으로 되돌리게 함). 확인(밖에서): `/design` 301, 비밀번호 없이 401, 맞는 비밀번호 200(화면·스크립트·데이터·글꼴), 없는 파일 404, 비밀번호 없이 동시 60회 → 401 35·429 25, HSTS·X-Frame-Options·CSP 유지, `/admin/` 200·`/app/` 200·`/legal/privacy` 200·`/api/auth/healthz` 200으로 다른 경로 변화 없음, 서버 파일과 저장소 파일 md5 `fcbf1cbc` 일치.
- **2026-10-30 15:0x 개인정보처리방침·약관 한국어 줄바꿈(진미리, S15P31E109-359, 사용자 승인):** 휴대폰에서 "자/동으로"처럼 단어 중간에서 줄이 바뀌어, 두 페이지 인라인 `<style>`에 `word-break: keep-all; overflow-wrap: break-word`, 문단 `text-wrap: pretty`, 제목 `balance`를 더함(문구 변화 없음). 서버 사본이 master와 같음을 확인한 뒤 `/root/backup-20261030-before-legal-v4/`에 `terms.html`·`privacy-v4-before-wrap.html` 백업, `root:root 644`로 교체. 확인(밖에서): `/legal/privacy(.html)`·`/legal/terms(.html)` 200, `/` 302·`/app/` 200·`/api/healthz` 200, 보안 헤더 유지, 서버와 저장소 md5 일치(`01ec7a67`, `e8c6509e`).
- **2026-10-30 14:5x 개인정보처리방침 v4 공개 — 계정 삭제·기록 되살리기·친구(진미리, S15P31E109-357, 이예승님 -351·-352 반영, 사용자 승인):** 2절 수집 항목에 친구 코드·친구 관계·"따라 했어요" 기록, 목적에 다른 휴대폰에서 기록 되살리기를 더하고 "친구 목록은 받지 않음"을 카카오·구글 친구 목록으로 좁힘. 5절은 앱의 설정 → 계정 삭제(`AppApi.deleteMe`)가 바로 지우는 것과 남는 것(로그인 연결 정보, 서버로 보낸 영상 → 메일 요청)을 나눔. 서버 사본이 저장소 v3+백업 문구판(md5 `1b3115b1`)과 같음을 확인한 뒤 백업 `/root/backup-20261030-before-legal-v4/`, `root:root 644`로 교체. 확인(밖에서): `/legal/privacy.html`·`/legal/privacy`·`terms.html` 200, `/` 302·`/app/` 200·`/api/healthz` 200, HSTS·nosniff·CSP 유지, 서버와 저장소 md5 `8310a0f1` 일치.
- **2026-10-30 10:5x /admin/ 비밀번호 대입 막기와 SSH 차단 규칙 보강(진미리, S15P31E109-347, 사용자 승인):** /admin/에 비밀번호 시도 제한이 없었고, SSH 키 접속 시도가 하루 수십 건인데 fail2ban 차단이 0건이었음(기본 모드는 키만 쓰는 접속 시도를 세지 않음). `conf.d/k15e109-limits.conf`에 `/admin/` 전용 영역 `k15e109_admin`(IP당 분당 30), `k15e109-web.conf`의 `/admin/` 블록에 `limit_req ... burst=40 nodelay`(한 화면 파일 8개 안팎이라 평소엔 걸리지 않음). fail2ban에 `nginx-http-auth` 감옥 추가(`/var/log/nginx/error.log`의 비밀번호 틀림·없는 사용자, 10분 10회 → 30분 차단. 차단되면 그 IP는 사이트 전체(80·443)가 막히고 팀이 SSAFY 출구 IP 하나를 같이 쓸 수 있어 느슨하게 잡음), `sshd`는 `mode = aggressive`. 백업 `/root/backup-20261030-before-admin-guard/`, `nginx -t`·`fail2ban-client -t` 통과 후 reload·재시작(실패하면 백업으로 되돌리게 함). 확인: 동시 80회 요청 → 401 28·429 52, 틀린 비밀번호 1회 → fail2ban 실패 1 집계, `/` 302·`/app/` 200·`/legal/privacy.html` 200·`/api/auth/healthz` 200 변화 없음. `k15e109-web.conf`는 장효준님 !252의 `/admin/` 켜기 판에 한 줄만 더한 것이라 두 MR이 겹쳐도 같은 내용.
- **2026-10-30 10:2x `/admin/` 켜기 — 관리자 대시보드(장효준, S15P31E109-245, 사용자 승인):** 대시보드 파일을 `/var/www/admin_dashboard/`(root 644)에 올리고, `/etc/nginx/k15e109-admin.htpasswd`(root:www-data 640, 아이디 `robotable`, apr1 해시, 비밀번호는 저장소·채팅에 없음)를 만든 뒤 `k15e109-web.conf`의 `/admin/` 주석을 풀었다. 블록에 `add_header`를 넣지 않아 서버 공통 보안 헤더·사이트 CSP가 그대로 붙고, `expires -1`(Cache-Control: no-cache)만 더했다. 서버 사본이 저장소와 같음을 확인한 뒤 백업 `snippets/k15e109-web.conf.bak-20261030-before-admin`, `nginx -t` 통과 후 reload(실패하면 백업으로 되돌리게 함). 확인(밖에서): `/admin` 301, `/admin/` 비밀번호 없이·틀린 비밀번호 401, 맞는 비밀번호 200(화면·스크립트·데이터·글꼴), 없는 파일 404, HSTS·nosniff·X-Frame-Options·CSP 유지, `/` 302·`/app/` 200·`/legal/privacy` 200·`/api/auth/healthz` 200·`/internal/` 404로 다른 경로 변화 없음, 서버 파일과 저장소 파일 md5 일치.
- **2026-10-30 09:1x DB 백업 서버 밖 암호화 보관·주간 복구 연습 설치, 방침 문구 공개(진미리, S15P31E109-339, 사용자 승인):** 서버에 `age` 1.1.1 설치, 공개키 `/etc/k15e109-backup/recipients.txt`, 암호화본 폴더 `/var/backups/k15e109-db-offsite`(postgres:ubuntu 2750), 백업 스크립트·유닛 교체(이전 판 `/root/backup-20261030-before-offsite/`), 복구 연습 스크립트·서비스·타이머 설치·enable. 바로 실행한 결과: 백업 3개 DB와 암호화본 `k15e109-db-20261030-001649.tar.age`(124K) ok, 복구 연습 app 10표 22행·auth 5표 65행·service 28표 11행 모두 일치, 남은 임시 DB 0. PC 작업 스케줄러 `k15e109-backup-pull` 등록, 가져와서 age 인증·tar 목록(DB 3개와 계정 파일) 확인, 다시 실행하면 "nothing new", **한 바이트 바꾼 파일은 age가 거부(exit 1)** — 처음 판은 파이프에서 tar 종료 코드만 봐서 이 경우를 놓쳤기에 age를 따로 한 번 더 검사하도록 고침. 개인정보처리방침 5절에 "암호화한 백업본을 운영 담당자 PC에도 같은 기간 보관, 키는 운영 담당자만", 6절에 "암호화 사본은 국내 운영 담당자 PC" 추가(백업 `/root/backup-20261030-before-legal-v3b/`, 200·문구 확인, 서버·저장소 md5 일치).
- **2026-10-30 06:2x 개인정보처리방침·약관 v3 공개 — 안드로이드 앱 로그인(진미리, 이예승님 S15P31E109-318·-333 앱 로그인 반영, 사용자 승인):** "앱은 아직 로그인 없음" 문구를 고침. 방침 3절: 앱도 카카오·구글 로그인 가능(로그인 기능이 들어간 판부터), 앱은 쿠키 없이 갱신 토큰을 기기 보안 저장소에만 보관, 로그아웃 시 기기·서버에서 삭제. 약관: "웹과 안드로이드 앱에서 로그인". 시행일 10월 30일. 서버 사본이 v2와 같음(md5)을 확인한 뒤 백업 `/root/backup-20261030-before-legal-v3/`, `root:root 644`로 교체. 확인: `/legal/privacy.html`·`terms.html` 200, 새 문구·시행일 반영, 서버와 저장소 사본 md5 일치.
- **2026-10-29 15:1x CSP를 사이트용·/app용으로 분리, /app 담당 이예승(진미리, 이예승님 15:02 제안, 사용자 승인):** 공통 `k15e109-security-headers.conf`에서 CSP를 빼서 `k15e109-site-csp.conf`(server 수준, /legal·/api 등, 진미리)와 `k15e109-app-csp.conf`(/app의 네 location, 이예승)로 나눔. `k15e109-cooking-app.conf`(서버 사본을 이 폴더에 추가)는 각 location에서 공통 헤더 + /app CSP를 include, 바깥 `/app/`에도 추가. 백업 `/root/backup-20261029-before-csp-split/`, `nginx -t` 통과 후 reload. 확인: /app/·/app/settings·index.html·favicon.ico·_expo 묶음·/legal·/api/auth/healthz·/api/v1/capabilities 8개 응답 헤더가 분리 전과 글자까지 같음. 이후 `/var/www/cooking_app` 교체와 `k15e109-app-csp.conf`는 이예승님이 직접(백업·`nginx -t`·쪽지 알림, default-src·object-src·base-uri·frame-ancestors 유지, 바깥 도메인 추가는 먼저 상의).
- **2026-10-29 15:1x `/app/` 재배포 — PC에서 영상 높이 제한(진미리, 이예승님 14:58 쪽지·S15P31E109-308, 사용자 승인):** master `05c015554`(결과 화면 영상 높이를 창의 45%로 제한) 웹 빌드(시험 38개·tsc 통과, source map 0개, 28MB)로 `/var/www/cooking_app` 교체, 이전 판(`36d622db8`)은 `cooking_app.old`. 확인: 사이트가 새 묶음(`__common-00e1a605…`)을 줌, 제목 "레시픽", CSP `connect-src 'self' blob:` 유지·위반 없음, `/app/`·`/legal/`·`/api/auth/healthz` 200, `/api/v1/capabilities`·`/api/app/v1/me` 401.
- **2026-10-29 15:0x CSP `connect-src`에 `blob:` 추가(진미리, 이예승님 14:54 쪽지, 사용자 승인):** 웹 /app에서 고른 영상(blob: 주소)을 `fetch`로 읽어 IndexedDB에 저장하는데 `connect-src 'self'`가 막아 기록장 저장·블로그·SNS 카드 버튼이 동작하지 않았음. `connect-src 'self' blob:`로 바꿈(blob:은 페이지 안에서 만든 주소라 나가는 곳은 늘지 않음). 백업 `k15e109-security-headers.conf.bak-20261029-blob`, `nginx -t` 통과 후 reload. 확인: 응답 헤더 반영, 실제 사이트에서 blob: fetch 성공, `/app/`·`/legal/`·`/api/auth/healthz` 200.
- **2026-10-29 14:4x 휴대폰 앱 로그인 배포(진미리, -284 `c198e8895`, 사용자 승인):** `/opt/robotable-auth/auth-service.jar` 교체(이전 `auth-service.jar.bak-20261029-before-applogin`), 재시작 후 Flyway V3(`oauth_attempt.app_challenge`, `app_login_code`) 적용, healthz 200. 환경 파일 변경 없음(딥링크 기본값 `cooking-record://auth`). Nginx 변경 없음(`/api/auth/` 그대로). 확인(밖에서): 웹 카카오 시작 302, 앱 시작(카카오·구글) 302, 다른 딥링크·challenge 없음 400, 모르는 code 교환 400 `invalid_grant`, JWKS 200. 실제 안드로이드 앱 왕복은 이예승님 앱 쪽 완성 후.
- **2026-10-29 14:4x 개인정보처리방침·약관 정정 공개(진미리, 이예승님 11:21 검토 반영, 사용자 승인):** 적용 대상에 안드로이드 앱(`com.robotable.cooking`), 앱 서비스 수집 항목을 실제 코드대로(자동·수정 단계 구간, 공유 표시 설정, 서버 처리 번호), "안드로이드 앱의 기기 권한" 절 신설(카메라·마이크·사진·동영상·알림, 앱은 아직 로그인 없음), 이후 절 번호 조정. 약관에 "안드로이드 앱은 아직 로그인 없음". 백업 `/root/backup-20261029-before-legal-v2/`. `/legal/privacy.html`·`terms.html` 200, 새 문구 확인. **앱 로그인이 앱에 들어가면 "아직 로그인 없음" 문구를 다시 고칠 것.**
- **2026-10-29 14:3x `/app/` 재배포 — 레시픽 이름·약관 링크(진미리, 이예승님 11:59 요청):** master `36d622db8`을 웹으로 빌드(시험 38개 통과, tsc 통과, source map 0개, 28MB)해 `/var/www/cooking_app`과 바꿈. 이전 판(`27166d7e1`)은 `/var/www/cooking_app.old`에 둠(되돌리기: 두 폴더 이름 바꾸기). 확인(밖에서): `/app/` 제목 "레시픽", 설정 화면에 개인정보처리방침·서비스 약관 링크, `/legal/privacy.html`·`terms.html` 200, 콘솔 오류는 로그인 전 `/api/auth/token/refresh` 401뿐(정상).
- **2026-10-29 12:4x `/api/app/` 연결(진미리, 이예승님 12:32 쪽지·S15P31E109-305):** 이예승님이 app-service(`robotable-app`, 127.0.0.1:8010, `APP_AUTH_MODE=prod-jwt`)를 서버에 올린 뒤 요청(`services/app-service/deploy/NGINX_APP.md`)대로 `k15e109-api.conf`에 `/api/app/` 블록을 넣음. 경로 유지, `Authorization` 그대로, **`X-Owner-Id` 헤더 비움**(시험용 헤더라 서비스가 잘못된 모드로 떠도 밖에서 행세 못 함), 본문 1m. 연결 전 서버 안에서 8010 `/me` 401·위장 헤더 401 확인. 백업 `snippets/k15e109-api.conf.bak-20261029-before-app`, `nginx -t` 통과 후 reload(실패하면 백업으로 되돌리게 함). 밖에서: `/api/app/v1/me` 401, 위장 헤더 401, 엉터리 토큰 401, `/api/auth/healthz` 200, `/app/` 200, `/internal/` 404, HSTS·CSP 헤더 유지. 저장소 사본은 서버 파일과 같게 맞춤. 실제 로그인 토큰으로 연결하기 200은 앱에서 확인 예정.
- **2026-10-29 12:36 로그인 서비스 관리자 역할 반영(진미리, S15P31E109-284 `90ff6a87f`):** 팀 공용 관리자 구글 계정(진미리가 만들어 팀에 직접 공유, 비밀번호는 저장소·채팅에 없음)으로 한 번 로그인해 생긴 owner_id를 `/etc/robotable-auth/auth-service.env`의 `AUTH_ADMIN_OWNERS`에 넣음. 이 계정의 토큰만 `roles=[CUSTOMER, ADMIN]`. jar SHA-256 앞 16자 `65e16644047fff3f`(이 PC·서버 대조), 백업 `auth-service.jar.bak-20261029-before-admin`·`auth-service.env.bak-20261029-before-admin`. 재시작 6초, 로그 `1 admin owner(s) configured`, healthz·JWKS 200. request-service는 user 토큰에서 CUSTOMER만 읽어 ADMIN으로 넓어지는 권한 없음.
- **2026-10-29 10:4x `/app/` 재배포와 CSP 강제 전환(진미리, 이예승님 10:27 쪽지):** master `27166d7e1`(-297 로그인 문구 "로그인했어요"·구글 로그인 버튼) 웹 빌드 28MB, 소스맵 0. 이전 판은 `/var/www/cooking_app.old`. 이예승님이 `fastly.jsdelivr.net`(바코드 wasm, 웹은 카메라 화면 없음)·`exp.host`(푸시 토큰, 웹은 알림 부품 안 부름)를 웹에서 쓰지 않는다고 확인해서, 두 주소를 넣지 않고 `k15e109-security-headers.conf`의 헤더 이름만 `Content-Security-Policy-Report-Only` → `Content-Security-Policy`로 바꿈. 서버 사본이 저장소 이전 판과 같음을 확인한 뒤 백업 `snippets/k15e109-security-headers.conf.bak-20261029-csp`, `nginx -t` 통과 후 reload. 확인: `/app/`·`/legal/privacy`·`/api/auth/healthz` 200에 강제 CSP 헤더, 실제 사이트 홈·둘러보기·설정(팀 앱 서비스 → 카카오·구글 로그인 버튼 보임)·`/legal/privacy`에서 CSP 위반 0(콘솔 오류는 로그인 전 갱신 401뿐). 휴대폰 확인은 이예승님께 부탁.
- **2026-10-29 아침 점검(읽기만)·정정:** 그동안 "보안 업데이트 33개 대기"라고 적었지만 정확하지 않았다. 보안 업데이트는 자동 업데이트(`unattended-upgrades`)가 10/23에 이미 설치했다(openssh·sudo·libc6·systemd·openssl·커널 등). 남은 33개는 `-security`가 아닌 일반 업데이트(apparmor·cloud-init·krb5·netplan 등)다. 다만 새 커널 `7.0.0-1014`와 `libc6`는 **재부팅해야 적용**된다(지금 실행 중 `7.0.0-1012`, `/var/run/reboot-required`). 재부팅은 여전히 필요하지만 급한 정도는 낮다. 같은 점검: 서비스 모두 active·실패한 유닛 없음, 디스크 2%, `certbot renew --dry-run` 성공, 밤사이 SSH 실패 5회(누적 차단 9), IP 접속 스캐너는 444, Nginx 오류는 API 미가동 502뿐, 장효준님 서비스 아직 미설치.
- **2026-10-29 09:4x DB 백업 설치(진미리):** 로그인 서비스로 첫 실제 DB(`robotable_auth_prod`)가 생겨 `server/backup/` 3개 파일을 설치하고 타이머를 켬. 첫 백업 성공(`robotable_auth_prod` 12KB·globals, 600 postgres). **백업본을 임시 DB로 복원해 원본과 같음 확인**(연결 2·토큰 5), 임시 DB 삭제. 다음 자동 실행 04:30 KST(+최대 10분).
- **2026-10-29 09:49 재부팅(진미리, 장효준·이예승님께 공지 후):** 재부팅 전 확인 — 다른 접속 없음, `ssh.socket` enabled·22번 대기(재부팅 뒤 SSH 자동 시작), 새 커널 기본 부팅, `nginx -t`·`sshd -t` 통과. `systemctl reboot` 후 **약 12초 만에 부팅**, 커널 `7.0.0-1012` → **`7.0.0-1014`**, `/var/run/reboot-required` 사라짐. 복귀 확인: ssh·nginx·postgresql·fail2ban·로그인 서비스(재시작 0)·백업 타이머·자동 업데이트·certbot 타이머 모두 active, 실패한 유닛 없음, 스왑 4GB·swappiness 10 유지, UFW active, `/`·`/app/`·`/legal/`·`/api/auth/healthz`·JWKS 정상, `/internal/` 404, IP HTTPS 거절, 5432·8020 외부 차단, 보안 헤더 유지.
- **2026-10-29 09:5x 개인정보처리방침·서비스 약관 공개, 구글 로그인 앱 게시(진미리):** `server/www/legal/privacy.html`·`terms.html`을 `/var/www/legal/`에 올리고 `k15e109-web.conf`에 `/legal/` 블록(정적, 스크립트 없음). 백업 `/root/backup-20261029-before-legal/`, `nginx -t` 통과 후 reload. `/legal/privacy`·`/legal/terms` 200. 내용은 실제 동작 기준(기본은 기기 저장, 카카오 회원번호·구글 계정 번호만, 이름·이메일 안 받음, 쿠키 2개, 갱신 토큰 만료+1일 삭제, 백업 14일, 제3자 제공 없음, AWS 서울). 구글 인증 플랫폼(프로젝트 `recipick-login`) 브랜딩에 홈페이지·방침·약관 링크를 넣고 **"테스트 중" → "프로덕션 단계"로 게시**(로고 없음·도메인 1개·`openid`만이라 구글 심사 없음). 이제 모든 구글 계정이 로그인 가능. 카카오는 처음부터 누구나 가능.
- **2026-10-29 09:1x 로그인 서비스 연결(진미리, -284):** Java 17(`openjdk-17-jre-headless` 17.0.20.1, 그 패키지만) 설치. 로그인 서비스(`robotable-auth`, 127.0.0.1:8020)는 -284 `deploy/` 순서로 올림. Nginx: `k15e109-api.conf`에 `/api/auth/` 블록(서버 사본은 `/api/app/`만 빼고 올림), `conf.d/k15e109-limits.conf`에 `k15e109_auth` 영역(분당 60). 백업 `/root/backup-20261029-before-auth/`, `nginx -t` 통과 후 reload. 확인(밖에서): healthz 200, JWKS 200(5분 캐시), 카카오 시작 302·state 쿠키 `HttpOnly·Secure·SameSite=Lax`, 잘못된 콜백 → `/app/?login=failed`, 모르는 제공자 404, 40KB 본문 413, 짧게 40번 → 429 9번, 8020 외부 차단. **실제 사이트에서 카카오·구글 로그인 → `/app/` → 갱신 200**, 토큰 kid가 사이트 JWKS에 있음.
- 같은 날 09:2x `/app/` 재배포(이예승님 10/28 요청): master `233bdab57`(웹 카카오 로그인 연결 포함), 앱 시험 38개·타입 검사 통과, 소스맵 0, 인라인 스크립트 0. 실제 사이트에서 설정 → 팀 앱 서비스 → 기존 로그인 인식("카카오로 로그인했어요") → 로그아웃 후 갱신 401, CSP 보고 전용 위반 0. 주의: 새 빌드에 `fastly.jsdelivr.net`(바코드 스캔 wasm)·`exp.host`(푸시 토큰) 주소가 들어 있음 — 웹 화면에서는 불리지 않았지만 CSP를 강제로 바꾸기 전에 이예승님과 확인.
- **2026-10-29 08:5x 스왑 4GB 추가(진미리, 장효준님 10/28 제안):** `/swapfile`(600 root) 4GB, `/etc/fstab`에 `/swapfile none swap sw 0 0`, `/etc/sysctl.d/99-k15e109-swap.conf`에 `vm.swappiness=10`(메모리를 먼저 쓰고 넘칠 때만 스왑). 백업 `/root/fstab.bak-20261029-before-swap`. `systemctl daemon-reload` 후 `swapfile.swap` active로 재부팅 뒤에도 켜짐, 서비스 모두 active·`/app/` 200. 재부팅 없이 적용(서비스 중단 없음). 메모리 15GB 중 0.7GB 사용 중이라 지금은 스왑 0B 사용.
- 같은 날 16:5x CSP(보고 전용)·Permissions-Policy 서버 반영(진미리): `k15e109-security-headers.conf`. 백업 `snippets/k15e109-security-headers.conf.bak-20261028-before-csp`, `nginx -t` 통과 후 reload.
  - 정책은 `/app` 배포본(2ca77de09)을 분석해 만듦: 스크립트 모두 같은 주소·인라인 없음, 웹에서 eval 안 씀, 스타일은 실행 중 주입(`'unsafe-inline'`), 영상 `'self'`·`blob:`, API 같은 주소
  - 먼저 이 PC에서 **강제 모드**로 켜고 홈·둘러보기·영상 보기(재생)·설정·랭킹·기록장·촬영 화면, `blob:` 영상·`data:` 이미지를 열어 위반 0. 서버 반영 뒤 실제 `/app`에서도 위반 0, 영상 재생 정상
  - 2026-10-29 강제로 바꿈(위 10:4x 기록). 앱 설정의 "서버 주소"를 다른 곳으로 바꾸는 시험은 강제 모드에서 막힘(의도한 동작)
- 2026-10-27 17:58 서버 반영(진미리): `/app/`만. master `34546218e` 웹 빌드를 `/var/www/cooking_app/`(28MB, 영상 4편)에 올리고, `/etc/nginx/snippets/k15e109-cooking-app.conf`(예승님 파일 그대로)를 server 블록에 직접 include했다. 백업 `default.bak-20261027-before-app`, `nginx -t` 통과 후 reload. 확인: `/app/`·`/app/explore` 200, 보안 헤더·캐시 헤더 정상, mp4 Range 206. 업로드 34MB·`/internal/v1`·`/ops/v1`·`/admin/`은 아직 반영 전이며, 반영할 때 이 include를 `k15e109-web.conf`로 옮긴다.

## 파일 위치

| 저장소 | 서버 |
|---|---|
| `server/nginx/snippets/k15e109-api.conf` | `/etc/nginx/snippets/k15e109-api.conf` |
| `server/nginx/snippets/k15e109-proxy-headers.conf` | `/etc/nginx/snippets/k15e109-proxy-headers.conf` |
| `server/nginx/snippets/k15e109-security-headers.conf` | `/etc/nginx/snippets/k15e109-security-headers.conf` |
| `server/nginx/conf.d/k15e109-hardening.conf` | `/etc/nginx/conf.d/k15e109-hardening.conf` |
| `server/nginx/conf.d/k15e109-limits.conf` | `/etc/nginx/conf.d/k15e109-limits.conf` (요청 수 제한 영역) |
| `server/nginx/snippets/k15e109-web.conf` | `/etc/nginx/snippets/k15e109-web.conf` (`/admin/`, `/design/`, `/app/` 포함) |
| `apps/cooking_app/deploy/nginx-cooking-app.conf` | `/etc/nginx/snippets/k15e109-cooking-app.conf` (예승님 파일을 그대로 복사) |
| (저장소에 없음) | `/etc/nginx/k15e109-admin.htpasswd` — 서버에서 `htpasswd`로 만든다 |
| `server/nginx/sites-available/default` | `/etc/nginx/sites-available/default` (certbot이 관리하는 부분 포함) |
| `server/ssh/sshd_config.d/60-k15e109-hardening.conf` | `/etc/ssh/sshd_config.d/60-k15e109-hardening.conf` (반영 전: `sudo sshd -t` 후 reload, 기존 접속은 끊지 않고 새 접속 확인) |
| `server/fail2ban/jail.d/k15e109-sshd.local` | `/etc/fail2ban/jail.d/k15e109-sshd.local` |
| `server/sysctl/99-k15e109-network.conf` | `/etc/sysctl.d/99-k15e109-network.conf` (redirect 보내기 끄기·출발지 검사 엄격, S15P31E109-426) |
| `server/nginx/snippets/k15e109-deny.conf` | `/etc/nginx/snippets/k15e109-deny.conf` (숨김 파일·스크립트 경로 404, `k15e109-web.conf`에서 include, S15P31E109-415) |
| `server/fail2ban/filter.d/k15e109-scan.conf`, `server/fail2ban/jail.d/k15e109-scan.local` | `/etc/fail2ban/filter.d/k15e109-scan.conf`, `/etc/fail2ban/jail.d/k15e109-scan.local` (스캐너 하루 차단, S15P31E109-415) |
| `server/www/index.html` | `/var/www/html/index.html` |
| `server/ufw-status.txt` | `sudo ufw status verbose` 결과 |

인증서와 키(`/etc/letsencrypt/`)는 저장소에 넣지 않는다. 서버 접속 키(PEM)도 넣지 않는다.

## 점검

밖에서, 아무 PC에서나(SSH 불필요):

```sh
bash infra/network/check_network.sh --no-api   # API 배포 전 (/api/healthz 502 허용)
bash infra/network/check_network.sh            # API 배포 후 (/api/healthz 200 필수)
```

HTTPS·인증서 만료일·http 이동·IP 차단·보안 헤더·`/api/healthz`·포트(22/80/443 열림, 5432/8000 닫힘)를 보고, 하나라도 틀리면 종료 코드 1을 낸다.

## 주간 사용량 점검

싸피 공지가 주 단위 사용량 확인을 요구한다. 서버 키가 있는 사람이 한 주에 한 번 돌린다(서버는 바꾸지 않고 읽기만 한다).

```sh
K15_KEY=<서버 키 파일 경로> bash infra/network/server_report.sh
```

디스크, 데이터 전송량(vnstat 월·일별, 재부팅해도 남음), 보안 업데이트·재부팅 필요 여부, 서비스(nginx·postgresql·fail2ban·vnstat·certbot.timer), fail2ban 차단 수, 인증서 만료, 오늘 Nginx 요청·5xx 수, 22/80/443 말고 공개 주소에서 열린 TCP 포트가 있는지, UFW 규칙을 보여 준다. 키 파일 경로는 저장소에 적지 않는다. vnstat은 2026-10-25부터 기록한다.

2026-10-30(S15P31E109-361)부터 같은 스크립트가 아래도 본다. 끝에 경고 목록을 모아 보여 주고, 경고가 하나라도 있으면 종료 코드 1을 낸다.

- 보안 업데이트 대기 수(일반 업데이트와 따로)
- 서버 밖 백업: PC가 가져갈 암호화 파일이 36시간 안에 있는지, 주간 복구 연습의 마지막 결과와 다음 시각
- fail2ban 감옥 전부(`sshd`, `nginx-http-auth`)의 실패·차단 수, 오늘 429(요청 제한) 수
- **저장소 사본 = 서버가 실제로 쓰는 파일**: Nginx·SSH·fail2ban 설정, 백업 스크립트·유닛, 법률 문서 19개를 md5로 비교. 설정 파일은 주석·빈 줄·윈도 줄바꿈을 빼고 비교한다. 다르면 누가 한쪽만 고친 것이니 고치기 전에 먼저 비교한다.
- 이 PC가 백업을 가져오는 PC면 예약 작업 `k15e109-backup-pull`의 마지막 결과


## DB 백업

**지금(2026-10-30, S15P31E109-339):** 서버에서 매일 04:30 KST 백업, **암호화본을 진미리 PC가 매일 가져감**, **매주 월 05:00 KST 임시 DB에 실제 복구 연습**. 아래 2026-10-28 설명은 처음 만들 때 기록입니다.

**상태:** 2026-10-28 진미리가 만들고 이 PC(WSL Ubuntu, PostgreSQL 14)에서 백업·복원까지 시험했습니다. 서버에는 아직 서비스 DB(`robotable_*`)가 없어서 설치하지 않았습니다.

| 파일 | 서버 위치 | 하는 일 |
|---|---|---|
| `server/backup/k15e109-db-backup` | `/usr/local/sbin/k15e109-db-backup` | `robotable_*` DB마다 `pg_dump -Fc`, `pg_restore --list`로 읽히는지 확인 뒤 저장. 계정 정보는 비밀번호 없이(`--no-role-passwords`). 14일 지난 백업만 지움. 여유 5GB 미만이면 건너뛰고 실패로 끝남 |
| `server/backup/k15e109-db-backup.service` | `/etc/systemd/system/` | `postgres` 사용자로 실행(비밀번호 없음), 백업 폴더만 쓰기 가능 |
| `server/backup/k15e109-db-backup.timer` | `/etc/systemd/system/` | 매일 04:30 KST, 재부팅으로 놓치면 다음 부팅 때 실행 |

**이 PC에서 확인한 것:** 서비스 DB 2개만 백업하고 다른 DB는 건너뜀, 파일 600·폴더 700(소유 postgres), 20일 된 백업은 지우고 다른 파일은 남김, **새 DB로 복원한 표가 원본과 같음(5000행·내용 해시 일치)**, 계정 파일에 비밀번호 없음, 디스크 부족 시 실패로 끝남, `systemd-analyze verify` 오류 없음.

설치(서비스 DB가 생긴 뒤, 진미리):

```sh
sudo install -m 755 server/backup/k15e109-db-backup /usr/local/sbin/k15e109-db-backup
sudo install -d -o postgres -g postgres -m 700 /var/backups/k15e109-db
sudo install -m 644 server/backup/k15e109-db-backup.service server/backup/k15e109-db-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now k15e109-db-backup.timer
sudo systemctl start k15e109-db-backup.service && journalctl -u k15e109-db-backup -n 20 --no-pager   # 첫 백업 바로 확인
```

되살리기(먼저 **새 DB에** 풀어 보고, 맞으면 서비스를 멈추고 바꿈):

```sh
sudo -u postgres createdb restore_check
sudo -u postgres pg_restore -d restore_check /var/backups/k15e109-db/<db>/<db>-YYYYMMDD-HHMMSS.dump
# 확인 뒤: 서비스 멈춤 → 기존 DB 이름 바꿔 보관(ALTER DATABASE … RENAME) → restore_check 이름을 원래 이름으로 → 서비스 시작
```

**한계(2026-10-28):** 백업이 같은 디스크에 있어서 서버를 통째로 잃는 경우는 못 막았습니다. 2026-10-30 아래 서버 밖 보관으로 보완했습니다. 서버가 Lightsail이라(인스턴스 프로필 `AmazonLightsailInstanceProfile`) S3를 쓸 수 없고, 스냅샷은 AWS 콘솔 권한이 없어 PC로 가져오는 방식을 골랐습니다.

### 서버 밖 암호화 보관 (S15P31E109-339)

| 파일 | 위치 | 하는 일 |
|---|---|---|
| `server/backup/k15e109-db-backup` | 서버 `/usr/local/sbin/` | 그날 만든 덤프·계정 파일을 tar로 묶어 **age 공개키로 암호화**해 `/var/backups/k15e109-db-offsite/k15e109-db-<UTC시각>.tar.age`(640, 폴더 `postgres:ubuntu` 2750)에 둠. 14일 지나면 지움. 공개키 파일 `/etc/k15e109-backup/recipients.txt`가 없으면 이 단계만 건너뜀 |
| `pc/k15e109-backup-pull.ps1` | 진미리 PC `%USERPROFILE%\.k15e109-backup\pull.ps1` | 작업 스케줄러 `k15e109-backup-pull`(매일 09:30·로그인 때, 놓치면 다음 기회에)이 실행. 새 암호화본만 `%USERPROFILE%\k15e109-backups\`로 복사 → **디스크에 평문을 쓰지 않고** age 인증과 tar 목록 확인 → 통과한 것만 남김. 14일 보관, 기록은 같은 폴더 `pull.log` |

- **열쇠:** 비밀키는 진미리 PC `%USERPROFILE%\.k15e109-backup\key.txt`(본인만 읽기)에만 있고 서버에는 공개키만 있습니다. 서버가 털려도 PC 사본은 못 풀고, PC를 잃으면 서버 원본이 남습니다. **비밀키는 PC 밖 안전한 곳(개인 비밀번호 관리자 등)에도 사람이 직접 한 부 보관해야** PC와 서버를 동시에 잃어도 복구할 수 있습니다. 저장소·채팅·쪽지에 올리지 않습니다.
- **SSH:** Windows 기본 `ssh.exe`는 팀 `.pem`의 파일 권한을 거부해서 Git for Windows의 ssh(`C:\Program Files\Git\usr\bin`)를 씁니다. `.pem` 권한은 바꾸지 않았습니다.
- **풀기(복구 때):** `age -d -i key.txt k15e109-db-<시각>.tar.age | tar -xf -` → 나온 `<db>/<db>-<시각>.dump`를 위 "되살리기" 순서로 새 DB에 먼저 풉니다. 새 서버라면 `globals-<시각>.sql`로 역할부터 만들고 비밀번호는 각 서비스 env에서 다시 넣습니다.

### 주간 복구 연습 (S15P31E109-339)

| 파일 | 서버 위치 | 하는 일 |
|---|---|---|
| `server/backup/k15e109-db-restore-drill` | `/usr/local/sbin/` | DB마다 최신 덤프를 임시 DB `k15e109_drill_<db>`(백업 대상 `robotable_%`에 안 걸리는 이름)에 `--exit-on-error`로 실제 복구 → **덤프에 쓰인 표별 행 수 = 복구된 표별 행 수** 확인 → 임시 DB 삭제(실패해도 trap으로 삭제). 표 이름·개수만 기록하고 내용은 남기지 않음 |
| `server/backup/k15e109-db-restore-drill.service` · `.timer` | `/etc/systemd/system/` | `postgres` 사용자, 매주 월 05:00 KST(일 20:00 UTC) |

결과 보기: `journalctl -u k15e109-db-restore-drill -n 20 --no-pager`. 실패하면 서비스가 failed로 남아 `systemctl --failed`에 보입니다.

## 바꾸는 방법

1. 이 폴더의 파일을 고친다.
2. 서버에 복사한 뒤 `sudo nginx -t`로 문법을 확인하고, 통과하면 `sudo systemctl reload nginx`. fail2ban은 `sudo systemctl restart fail2ban`.
3. `check_network.sh`로 밖에서 확인한다.
4. 커밋하고 Jira -190에 남긴다. Nginx·UFW는 진미리가 바꾸기로 했으니 다른 사람이 바꿀 때는 먼저 쪽지를 준다.

되돌리기: 서버에 바꾸기 전 백업이 있다 — `/etc/nginx/sites-available/default.bak-20261025-before-api`, `...-before-default-deny`, `...-before-headers`. 백업으로 되돌린 뒤 `nginx -t` → `reload`.

## 조심할 것

- **UFW에서 22번을 지우거나 막지 않는다.** 서버에 다시 들어갈 방법이 없어진다. `iptables`, `poweroff`, `shutdown`, `rm -rf /`도 싸피 공지상 금지에 가깝다.
- 재부팅은 장효준님(DB 작업)과 시간을 맞춘다. Nginx·PostgreSQL·fail2ban은 부팅 시 자동 시작으로 설정돼 있다.
- 요금: Lightsail 정액 요금제지만 데이터 전송량이 포함량을 넘으면 추가 요금이 붙는다. 영상 업로드·다운로드가 많아지면 주 단위로 전송량을 본다. 예상 금액을 넘는 요금은 교육생 부담이라 빌링 알람이 필요하다(설정 여부 확인 중).

## 남은 일

- 장효준님 API 배포 후 `check_network.sh`(옵션 없이) 통과 확인
- 일반 업데이트 33개(보안 아님) — 급하지 않음. 재부팅·스왑·DB 백업은 10/29 완료
- `/admin/` 켜기 — 대시보드를 `/var/www/admin_dashboard/`에 올리고 htpasswd를 서버에서 만든 뒤 `k15e109-web.conf` 주석을 풀고 `nginx -t` 후 reload
- 2026-10-27 보안 점검(읽기만) 뒤 수정안 — 같은 날 21:4x 서버 반영(진미리). 백업 `sites-available/default.bak-20261027-before-reject`, `sshd_config.bak-20261027-before-hardening`. `nginx -t`·`sshd -t` 통과 후 reload, 기존 접속 유지한 채 새 SSH 접속 OK, `check_network.sh --no-api` 전부 통과, `https://13.209.14.22/`·다른 SNI는 TLS 단계에서 거절(curl 35):
  - HTTPS를 IP(`https://13.209.14.22/`)나 다른 Host 이름으로 열면 사이트가 그대로 보인다(200). http는 이미 444로 막힌다. `sites-available/default`에 443 기본 서버(`ssl_reject_handshake on`)를 추가했다.
  - SSH: X11 전달 꺼짐, 접속당 인증 시도 6 → 3, 로그인 대기 30초. 비밀번호 로그인은 이미 꺼져 있고 root 키는 AWS 기본값(ubuntu로 로그인하라는 안내만 내보냄)이다.
  - 그대로 좋음: 열린 포트 22·80·443(5432는 127.0.0.1), fail2ban 동작(누적 차단 7), 자동 보안 업데이트 켜짐, 인증서 2027-01-23까지·certbot 자동 갱신, 공개 `/app` 빌드에 키·내부 주소·소스맵·팀원 이름 없음.
  - 남음: 커널·libc 업데이트로 재부팅 필요(`/var/run/reboot-required`), 장효준님과 시간 조율.
- 작업자·운영 요청 수 제한 값 조정 — 작업자 폴링 간격이 정해지면
- HSTS 기간 늘리기 — HTTPS가 문제없이 돌면
