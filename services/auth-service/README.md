# 운영 로그인 담당 서비스 (auth-service)

S15P31E109-284 · 담당 진미리 · 상태: **1·2단계 로컬 시험 통과 · 카카오·구글 실제 로그인 확인(이 PC, 2026-10-28) · request-service·app-service 운영 검사와 교차 확인 통과 · **2026-10-29 k15e109 서버 배포, 실제 사이트에서 카카오·구글 로그인 확인**

**요약:** 카카오·구글 로그인을 이 서비스 한 곳에서 받고, 성공하면 우리 서명이 들어간 접근 토큰(JWT)을 줍니다. request-service(장효준)와 app-service(이예승)는 토큰의 서명만 검사하고 `sub`를 `owner_id`로 씁니다. 그래서 두 서비스는 카카오·구글을 몰라도 됩니다.

## 약속 (토큰 약속 초안 v0.1, 장효준 2026-10-28)

| 항목 | 값 |
|---|---|
| 서명 | RS256. 개인키는 이 서비스만 갖고, 다른 서비스는 공개키로 검사만 |
| 공개키 | `GET /api/auth/.well-known/jwks.json` (`kid` 포함, 5분 캐시) |
| `iss` | `https://k15e109.p.ssafy.io/api/auth` |
| `aud` | `["robotable-request", "robotable-app"]` |
| `sub` | 우리 `owner_id`(UUID). 카카오·구글 ID는 토큰에 넣지 않음 |
| `roles` | `["CUSTOMER"]` |
| 수명 | 접근 토큰 1시간(`iat`·`exp`·`jti`), 갱신 토큰 14일 |
| 개인정보 | 이름·이메일은 저장도, 토큰에 넣지도 않음 |

토큰 모양은 효준님 시험 도구 `tools/auth_token_fixture`(S15P31E109-283)와 같습니다.

## 주소

| 주소 | 하는 일 | 상태 |
|---|---|---|
| `GET /api/auth/.well-known/jwks.json` | 공개키 목록 | 구현 |
| `POST /api/auth/token/refresh` | 갱신 토큰 → 새 접근 토큰 + 새 갱신 토큰 | 구현 |
| `POST /api/auth/logout` | 그 로그인 전체 끝내기 | 구현 |
| `DELETE /api/auth/me` | 내 로그인 정보 모두 지우기: 카카오·구글 연결, 모든 로그인(기기), 안 쓴 앱 code. 갱신 토큰(웹 쿠키·앱 본문)으로 본인 확인, 204. 다시 로그인하면 새 사용자 번호 | 구현(S15P31E109-364, 서버 미배포) |
| `GET /api/auth/healthz` | DB와 서명 키 상태만(`ok`/`unavailable`), 버전·개수·kid 없음. 정상 200, 아니면 503 | 구현 |
| `GET /api/auth/oauth2/authorization/{kakao\|naver\|google}` | 로그인 시작(`?return_to=/app/...` 선택) | 구현 |
| `GET /api/auth/oauth2/callback/{kakao\|naver\|google}` | 개발자 콘솔에 등록할 콜백 | 구현 |
| `GET /api/auth/oauth2/authorization/{kakao\|naver\|google}?app_redirect=cooking-record://auth&app_challenge=<S256>` | 휴대폰 앱 로그인 시작. 끝나면 `cooking-record://auth?code=...`(실패는 `?error=login_failed`) | 구현(3단계, 서버 미배포) |
| `POST /api/auth/app/token` `{"code","code_verifier"}` | 앱의 1회용 code + verifier → 접근·갱신 토큰(JSON). 실패는 모두 400 `invalid_grant` | 구현(3단계, 서버 미배포) |

갱신 토큰은 웹(`/app/`)이면 `robotable_rt` 쿠키(`HttpOnly; Secure; SameSite=Strict; Path=/api/auth`)로 주고받고, 휴대폰 앱이면 JSON 본문(`{"refresh_token": "..."}`)으로 주고받아 기기의 보안 저장소에 둡니다.

## 안전장치

- **갱신 토큰 회전:** 갱신할 때마다 새 갱신 토큰을 주고 쓴 것은 은퇴시킵니다. 은퇴한 토큰이 다시 오면 누군가 복사본을 가진 것이라 그 로그인 전체(같은 family)를 끊습니다.
- **해시만 저장:** DB에는 갱신 토큰의 SHA-256만 둡니다. DB가 새어도 토큰으로 쓸 수 없습니다.
- **같은 실패 답:** 없는·만료된·끊긴·재사용된 갱신 토큰은 모두 같은 401(`invalid_refresh_token`)입니다. 어느 경우인지 알려 주지 않습니다.
- **키 교체:** 새 키로 바꿀 때 이전 키 파일을 `AUTH_PREVIOUS_KEY_FILE`에 두면 JWKS에 두 키가 함께 올라갑니다. 접근 토큰 수명(1시간)보다 오래 두었다가 뺍니다. 2048비트보다 약한 키와 같은 키를 두 번 넣는 것은 시작할 때 거부합니다.
- **로그인 위조 방지(state):** 시작할 때 만든 무작위 state를 서버에 해시로 10분 두고, 같은 값을 이 브라우저에만 HttpOnly 쿠키로 줍니다. 콜백은 둘이 같고 한 번도 안 쓴 것일 때만 받습니다. 남의 브라우저로 로그인을 끝내게 하는 공격(login CSRF)과 재사용을 막습니다.
- **PKCE:** 시작마다 비밀 verifier를 만들어 서버에만 두고, 카카오·구글에는 그 해시(S256)만 보냅니다. 중간에 code를 가로채도 토큰으로 바꿀 수 없습니다.
- **휴대폰 앱 로그인(3단계):** 앱이 만든 verifier의 해시(`app_challenge`)만 시작할 때 받습니다. 돌아갈 주소는 설정한 딥링크(`AUTH_APP_REDIRECT`, 기본 `cooking-record://auth`) 하나와 정확히 같을 때만 받고, 다르면 카카오·구글로 보내기 전에 400입니다. 로그인이 끝나면 쿠키 대신 1회용 code(60초, DB에는 해시만)를 딥링크로 줍니다. code는 맞든 틀리든 한 번 시도하면 지워지므로, 같은 scheme을 등록한 다른 앱이 가로채도 verifier 없이는 바꿀 수 없습니다. 그 뒤 갱신·로그아웃은 기존 `/token/refresh`·`/logout`에 `{"refresh_token": "..."}` 본문으로 합니다.
- **돌아갈 주소 제한:** `return_to`는 `/app/` 아래 경로만 받습니다(다른 사이트로 보내는 open redirect 방지).
- **카카오·구글 토큰은 버림:** code를 서버끼리 바꿔 계정 번호만 읽고, 카카오·구글이 준 토큰은 저장하지 않습니다. 실패는 모두 `/app/?login=failed` 하나로 보이고, 서버 기록에는 카카오 오류 코드(예: `KOE010`)만 남깁니다.
- **만료 데이터 정리:** 매일 04:10 KST(04:30 DB 백업 직전)에 끝난 로그인 시도와 **만료 후 하루가 지난** 갱신 토큰을 지웁니다. 하루를 더 두는 이유: 그동안은 훔친 복사본이 다시 와도 "이미 쓴 토큰"으로 알아보고 로그인 전체를 끊을 수 있게.
- **계정 삭제(`DELETE /me`):** 갱신에 쓸 수 있는 토큰으로만 지울 수 있습니다(없는·만료·끊긴 토큰은 같은 401, 은퇴한 토큰은 갱신과 같이 그 로그인을 끊고 401). 앱은 자기 데이터를 먼저 지운 뒤(app-service `DELETE /me`, 접근 토큰 필요) 이것을 부릅니다. 이미 나간 접근 토큰은 만료(1시간)까지 남지만, 앱 데이터가 지워져 쓸 곳이 없습니다.
- **밖에서 직접 접속 불가:** `127.0.0.1:8020`에서만 받고 Nginx `/api/auth/`가 전달합니다.

## 카카오·구글 앱 설정

- 카카오(2026-10-28, 진미리 계정의 개발용 앱 "레시픽"): 플랫폼 키 → REST API 키 → 카카오 로그인 리다이렉트 URI에 `https://k15e109.p.ssafy.io/api/auth/oauth2/callback/kakao`, `http://localhost:8020/api/auth/oauth2/callback/kakao`. 카카오 로그인 ON, 동의항목 없음(회원번호만), 클라이언트 시크릿 ON
- 키는 `KAKAO_CLIENT_ID`(REST API 키)·`KAKAO_CLIENT_SECRET`(카카오 로그인 클라이언트 시크릿)로 서버 환경 파일에만 둡니다. `KOE010 invalid_client`면 시크릿이 콘솔 값과 다른 것입니다(재발급 뒤 예전 값, 비즈니스 인증 줄의 값 등)
- 구글(2026-10-28, 진미리 계정의 Google Cloud 프로젝트 `recipick-login`, 앱 이름 "레시픽"): Google 인증 플랫폼 → 대상 "외부"·**테스트 모드**(테스트 사용자로 등록한 계정만 로그인 가능, 최대 100명) → 클라이언트 "웹 애플리케이션", 승인된 리디렉션 URI `https://k15e109.p.ssafy.io/api/auth/oauth2/callback/google`, `http://localhost:8020/api/auth/oauth2/callback/google`. 범위 `openid`만이라 구글 앱 인증 심사가 필요 없음. 키는 `GOOGLE_CLIENT_ID`·`GOOGLE_CLIENT_SECRET`
- 네이버(S15P31E109-691): 네이버 개발자 센터 애플리케이션의 "네이버 로그인" API → 서비스 URL `https://k15e109.p.ssafy.io`, Callback URL `https://k15e109.p.ssafy.io/api/auth/oauth2/callback/naver`(로컬 시험은 `http://localhost:8020/api/auth/oauth2/callback/naver` 추가). 키는 `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`이며 카페 자동 게시와 같은 앱을 써도 됩니다. 네이버는 PKCE를 받지 않아 토큰 요청에 state를 함께 보내고, 계정 ID는 응답의 `response.id`입니다. 앱이 "개발 중"이면 등록한 멤버만 로그인할 수 있습니다
- 시연 전에 시연에 쓸 구글 계정을 "대상 → 테스트 사용자"에 추가하거나, 앱을 "게시"해 누구나 쓰게 합니다(게시해도 `openid`만이면 심사 없음)
- **회사로 넘길 때:** 지금 앱은 개발·시연용입니다. 카카오 회원번호는 앱마다 다르게 나오므로, 실제 사용자를 받기 전에 회사 계정의 앱으로 옮기고 키만 바꿉니다(코드 변경 없음). 옮기면 기존 시험 사용자는 새 사용자로 잡힙니다

## 실행 (로컬)

```sh
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out .local/signing.pem   # 이 PC 전용, Git에 안 들어감
AUTH_SIGNING_KEY_FILE=.local/signing.pem AUTH_DB_URL=jdbc:postgresql://127.0.0.1:5432/<db> AUTH_DB_USER=<user> AUTH_DB_PASSWORD=<pw> ./mvnw spring-boot:run
```

실제 카카오 로그인까지 이 PC에서 확인하려면 `.local/oauth.env`에 키를 적고(Git에 안 들어감) 임시 DB로 띄웁니다.

```sh
./mvnw -q test-compile dependency:build-classpath -Dmdep.outputFile=target/test-cp.txt -Dmdep.includeScope=test
java -cp "target/test-classes;target/classes;$(cat target/test-cp.txt)" com.robotable.auth.LocalDevRun   # macOS·Linux는 ';' 대신 ':'
# 브라우저: http://localhost:8020/api/auth/oauth2/authorization/kakao
```

서버에서는 서명 키 파일을 서비스 계정만 읽을 수 있게(`chmod 600`) 두고, DB 계정은 `auth_service` 스키마 권한만 줍니다. 키·비밀번호는 서버 환경 파일에만 두고 Git·Jira·쪽지에 쓰지 않습니다.

## 시험

```sh
./mvnw verify
```

`AuthServiceIntegrationTest` 11개 + `OAuthLoginIntegrationTest` 7개(가짜 카카오 서버로 전체 로그인 흐름, 앱 로그인 3개 포함) = 18개. `AuthServiceIntegrationTest`는 임시 PostgreSQL 16과 임시 RSA 키로 실제 HTTP를 띄우고, 발급한 토큰을 **Spring Security의 Nimbus 검사기**(request-service가 쓰는 종류)로 우리 JWKS 주소에서 공개키를 받아 검사합니다. 서명한 코드로 스스로 검사하지 않습니다.

| 시험 | 확인하는 것 |
|---|---|
| jwksPublishesOnlyThePublicKey | JWKS에 RSA·RS256·sig·kid가 있고 개인키 값(`d`·`p`·`q`…)이 없음 |
| accessTokenFollowsTheContract | 서명·`iss`·`aud`·UUID `sub`·`roles`·1시간·`jti`, 이름·이메일 없음 |
| sameProviderAccountKeepsItsOwnerAndProvidersDoNotMix | 같은 카카오 계정은 같은 owner, 같은 번호라도 구글은 다른 owner, 모르는 provider 거부 |
| refreshRotatesAndReuseEndsTheWholeLogin | 갱신하면 새 토큰, 쓴 토큰 재사용 시 두 토큰 모두 401, `no-store` |
| webKeepsTheRefreshTokenInAStrictHttpOnlyCookie | 웹 응답 본문에 갱신 토큰 없음, 쿠키 속성 4가지 |
| logoutEndsTheLogin | 로그아웃 후 갱신 401, 쿠키 지움, 두 번 해도 204 |
| storesNoRawRefreshTokens | DB에 원문 없음, 해시만 있음 |
| keyRotationPublishesBothKeysAndRejectsWeakOrRepeatedKeys | 키 교체 때 JWKS 2개, 같은 키·1024비트 키 거부 |
| healthSaysOkWithoutDetails | healthz 200, 항목은 status·database·signing_key 세 개뿐, `no-store` |
| cleanupRemovesOnlyFinishedAttemptsAndLongExpiredTokens | 끝난 로그인 시도·만료 하루 지난 토큰·만료된 앱 code만 지움. 막 만료된 토큰과 살아 있는 토큰·시도·code는 남음 |

`OAuthLoginIntegrationTest`: 가짜 카카오가 client id·secret·redirect URI·PKCE verifier를 진짜처럼 검사합니다. 전체 로그인 → `/app/...`로 돌아가며 갱신 쿠키 → 접근 토큰, 같은 계정 재로그인은 같은 owner, 다른 브라우저(쿠키 없음·다름)와 state 재사용은 실패, PKCE 불일치 실패, `return_to` 외부 주소 차단, 꺼진 provider 404. 앱 로그인: 딥링크로 code가 오고 쿠키는 없음, 틀린 verifier는 400이고 그 code는 진짜 앱도 다시 못 씀, 맞는 verifier는 토큰 JSON(`no-store`), 재사용·만료 code 400, 본문 갱신 200, 웹과 같은 owner. 다른 주소(`https://…`, 다른 경로, 뒤에 붙인 쿼리)·challenge 없음·짧은 challenge는 시작부터 400, 카카오 실패는 `cooking-record://auth?error=login_failed`.

## 실제 카카오 로그인 확인 (2026-10-28, 이 PC)

`LocalDevRun`으로 띄우고 브라우저에서 카카오 동의 화면("레시픽 · 회원번호 제공")을 거쳐 `/app/`으로 돌아왔습니다. 그 쿠키로 `/token/refresh` 200, 접근 토큰 헤더 RS256·`typ` JWT·`kid` 있음, `iss`·`aud` 2개·`sub` UUID·`roles` CUSTOMER·1시간, 이름·이메일·닉네임 없음, 응답 본문에 갱신 토큰 없음. 첫 시도 두 번은 `KOE010`(시크릿 불일치)으로 실패했고, 시크릿을 재발급해 넣은 뒤 성공했습니다.

## 실제 구글 로그인 확인 (2026-10-28, 이 PC)

같은 방법으로 구글 계정 선택 → `/app/` 복귀 → `/token/refresh` 200, 토큰 claim은 약속 7개(`iss`·`aud`·`sub`·`roles`·`iat`·`exp`·`jti`) 외에 없음(이름·이메일 없음). 첫 시도에 성공. 같은 실행에서 카카오도 다시 성공(실패 기록 0건).

## 다른 서비스와 교차 확인

이 서비스가 서명한 토큰을 request-service(`prod-jwt`, !189)와 app-service(`prod-jwt`, -286)의 운영 검사에 넣어 둘 다 통과했습니다(정상 200·201, 남의 자원 404, 변조·없음 401). 방법과 버전은 [crosscheck/README.md](crosscheck/README.md)에 있습니다.

## 남은 일

- 서버: `auth_service` 스키마·전용 계정(장효준님께 요청), systemd, Nginx `/api/auth/`
- 휴대폰 앱 로그인(딥링크·PKCE): 서버 쪽 구현·시험 완료(2026-10-29), k15e109 배포와 실제 안드로이드 앱 확인 남음. 앱 쪽(브라우저 열기·딥링크 받기·보안 저장소)은 이예승
