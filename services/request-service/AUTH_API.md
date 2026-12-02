# 운영 로그인 토큰 검사 (`prod-jwt` 프로필)

관련 작업: S15P31E109-283 · 근거: 토큰 약속 초안 v0.1(**팀 합의 전**). 약속이 바뀌면 이 문서와 `ProdJwtSecurity.java`를 함께 고칩니다.

`prod-jwt` 프로필을 켜면 request-service는 로그인 담당이 서명한 접근 토큰(JWT)으로 고객을 확인합니다. 토큰의 `sub`가 그대로 `owner_id`가 되므로 API 코드는 바뀌지 않았습니다. `local-fixture` 프로필(alice·bob 같은 시험 계정)은 그대로 남아 있고, 두 프로필 모두 아닌 경우에는 지금처럼 모든 요청을 거절합니다.

## 검사하는 것

| 항목 | 규칙 | 실패하면 |
|---|---|---:|
| 서명 | RS256만. JWKS(`service.auth.jwks-uri`)의 공개키로 확인. `alg: none`, HS256은 읽기 전에 거절 | 401 |
| `iss` | `service.auth.issuer` (기본 `https://k15e109.p.ssafy.io/api/auth`) | 401 |
| `aud` | `service.auth.audience` (기본 `robotable-request`)를 포함 | 401 |
| `exp`·`nbf` | 시계 오차 60초 허용 | 401 |
| `sub` | owner_id UUID. 카카오·구글 ID를 그대로 넣은 토큰은 거절 | 401 |
| `kid` | `local-test-`로 시작하는 시험 도구 키는 거절(`service.auth.allow-local-test-keys=true`일 때만 허용) | 401 |
| `roles` | `CUSTOMER`가 있어야 `/api/v1/**` 사용 가능 | 403 |

## 열리는 경로

| 경로 | 사용자 토큰으로 |
|---|---|
| `/api/healthz` | 토큰 없이 열림 |
| `/api/v1/**` (연구 제외) | CUSTOMER 토큰으로 열림. 다른 owner의 자원은 404 |
| `/internal/v1/**`(워커), `/ops/v1/**`, `/api/v1/research/**` | **항상 403.** 토큰에 WORKER·OPS·RESEARCH가 있어도 열지 않습니다 |

워커·운영·연구 경로의 인증은 이번 범위 밖입니다. 이 프로필에서는 닫혀 있으므로, 운영에서 쓰려면 별도 인증을 먼저 만들어야 합니다.

## 설정

```properties
spring.profiles.active=prod-jwt
service.auth.jwks-uri=http://127.0.0.1:8020/api/auth/.well-known/jwks.json   # 같은 서버의 로그인 서비스. 비어 있으면 시작하지 않음
service.auth.issuer=https://k15e109.p.ssafy.io/api/auth
service.auth.audience=robotable-request
service.auth.allow-local-test-keys=false   # 운영에서는 항상 false
```

## 로컬에서 시험하기

`tools/auth_token_fixture/`의 시험 도구로 키와 토큰을 만들고 JWKS를 127.0.0.1에서 엽니다. 서비스는 `--service.auth.jwks-uri=http://127.0.0.1:18089/api/auth/.well-known/jwks.json --service.auth.allow-local-test-keys=true`로 띄웁니다.

자동 시험은 `ProdJwtSecurityIntegrationTest`입니다. 시험 안에서 키와 JWKS를 만들고, 실제 HTTP·Spring Security·임시 PostgreSQL 16으로 다음을 확인합니다.

- 정상 토큰의 `sub`가 `owner_id`로 저장되고, 다른 owner는 같은 요청을 조회·취소할 때 404를 받는다.
- 토큰 없음, 만료, iss·aud 불일치, UUID가 아닌 `sub`, 다른 키 서명, `local-test-` 키, `alg: none`, HS256은 401이다.
- 역할 없음·WORKER만 있는 토큰은 403이고, 어떤 역할을 넣어도 워커·ops·연구 경로는 403이다.

## 실제 로그인 서비스와 종단 확인 (S15P31E109-292)

위 시험은 이 서비스가 직접 만든 토큰으로 검사합니다. `AuthServiceEndToEndTest`는 한 걸음 더 나가, **진미리님의 로그인 서비스(`services/auth-service`, !191)를 빌드한 jar 그대로 별도 프로세스로 띄우고** 그 서비스가 발급한 토큰으로 검사합니다. 로그인 서비스 코드는 복사하거나 고치지 않습니다.

```sh
scripts/auth_service_e2e.sh [auth-service 폴더]   # 기본값: ../auth-service
```

스크립트는 로그인 서비스를 `./mvnw package`로 빌드하고 `-Dauth.service.jar=<jar>`로 이 시험을 돌립니다. 이 값이 없으면 시험은 건너뛰므로 평소 `./mvnw test`는 로그인 서비스 빌드에 기대지 않습니다. 키는 시험마다 새로 만드는 2048비트 RSA 임시 파일이고, DB는 임시 PostgreSQL 16, 카카오는 127.0.0.1의 가짜 서버(client id·secret·redirect URI·PKCE를 검사)입니다. 서버 접속·운영 키·실제 카카오는 쓰지 않습니다.

| 순서 | 실제로 하는 일 | 기대 |
|---|---|---|
| 1 | 카카오 로그인 시작 → 콜백 → `/token/refresh`로 받은 접근 토큰 | 헤더 RS256·`typ` JWT·`kid`가 로그인 서비스 JWKS의 키, `iss`, `aud` = `["robotable-request","robotable-app"]`, UUID `sub`, `roles` CUSTOMER, 1시간. 요청 생성 201·조회 200, DB `owner_id` = `sub` |
| 2 | 다른 카카오 계정으로 로그인, 같은 계정으로 다시 로그인 | 서로의 요청 조회·취소 404, 같은 계정은 같은 `sub` |
| 3 | 같은 키·`kid`로 한 가지만 틀린 토큰, 실제 토큰의 서명·본문 변조 | 만료·다른 `iss`·`aud` 없음·`robotable-app`만·서명 변조·`sub` 바꿔치기 모두 401 |
| 4 | `roles`가 비었거나 WORKER만 있거나 없는 토큰 | 403 |
| 5 | 갱신 | 새 `jti`, 같은 `sub`로 200. 쓴 갱신 토큰을 다시 내면 그 로그인 전체가 401 |
| 6 | 로그인 서비스를 새 키 + 이전 키로 다시 시작(이 서비스는 그대로) | 갱신 토큰은 DB에 있어 살아남고, 새 토큰의 `kid`가 바뀜. 이 서비스는 모르는 `kid`를 보고 JWKS를 다시 받아 200, 이전 키 토큰도 200 |

### 키 교체·로그아웃 때 알아 둘 것

- **빠진 키는 바로 거절되지 않습니다.** 6단계 뒤 로그인 서비스에서 이전 키를 빼고 다시 띄운 직후, 이전 키로 서명한 토큰은 이 서비스에서 여전히 200이었습니다(2026-10-28 한 번 관찰, 시험에는 넣지 않음). 이 서비스가 JWKS를 캐시하기 때문입니다. Nimbus 10.9.1의 기본 캐시 수명은 5분입니다(`JWKSourceBuilder.DEFAULT_CACHE_TIME_TO_LIVE`). 이 서비스의 실제 만료 시점은 재지 않았습니다. 키가 새어 급히 빼야 하면 이 서비스도 다시 시작합니다.
- **접근 토큰은 로그아웃·갱신 재사용으로 끊기지 않습니다.** 이 서비스는 서명과 claim만 보므로, 로그인 서비스가 그 로그인을 끊어도 이미 나간 접근 토큰은 `exp`(1시간)까지 통과합니다(5단계에서 확인). 약속 초안 v0.1이 정한 동작입니다.
- **시작 순서:** JWKS는 첫 토큰 검사 때 받으므로, 로그인 서비스가 없어도 이 서비스는 시작하고 health는 200입니다. 운영에서는 로그인 서비스를 먼저 띄웁니다.
