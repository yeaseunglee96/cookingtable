# 로그인 토큰 시험 도구

request-service의 운영 토큰 검사를 로컬에서 시험하려고, 약속대로 생긴 **접근 토큰(JWT)** 을 만듭니다. 서명 키는 이 PC에서 새로 만든 **로컬 시험용 키**이고, 서버의 키와는 관계없습니다.

관련 작업: S15P31E109-283 · 근거: 토큰 약속 초안 v0.1(`tmp/coordination-20261028/auth-token-contract.md`, **팀 합의 전**). 약속이 바뀌면 이 도구도 함께 고칩니다.

## 무엇을 만드나요?

| 항목 | 값 |
|---|---|
| 서명 | RS256(RSA 2048). 개인키는 `.local/private-key.pk8.pem`, 공개키는 `.local/jwks.json` |
| `kid` | `local-test-` + JWK 지문(RFC 7638) 앞 16자. 서버 키와 헷갈리지 않게 항상 이 접두어를 붙입니다 |
| `iss` | `https://k15e109.p.ssafy.io/api/auth` (`--iss`로 바꿀 수 있음) |
| `aud` | `["robotable-request", "robotable-app"]` |
| `sub` | owner_id UUID |
| `roles` | `["CUSTOMER"]` |
| 수명 | 1시간(`iat`, `exp`), `jti`는 토큰마다 새 UUID |

`.local/`은 Git에 들어가지 않습니다(`.gitignore`). 이 키나 JWKS를 서버 설정에 넣지 마세요. 로컬 키로 만든 토큰이 서버에서 통과하게 됩니다.

## 사용법

JDK 17만 있으면 되고, 다른 라이브러리는 필요 없습니다. 저장소 루트에서 실행합니다.

```sh
java tools/auth_token_fixture/TestTokens.java keygen                 # 처음 한 번
java tools/auth_token_fixture/TestTokens.java issue --sub 3f6c...-uuid # 정상 토큰 한 개
java tools/auth_token_fixture/TestTokens.java cases > tokens.json      # 정상·거절 사례 묶음
java tools/auth_token_fixture/TestTokens.java serve-jwks --port 18089  # 127.0.0.1에서 JWKS 제공
java tools/auth_token_fixture/TestTokens.java selftest                 # 도구 자체 검사, 통과하면 종료 코드 0
```

`serve-jwks`는 `http://127.0.0.1:18089/api/auth/.well-known/jwks.json`을 루프백에서만 엽니다. request-service의 JWKS 주소를 이곳으로 맞추면 로컬에서 운영 검사 모드를 돌려 볼 수 있습니다.

## 사례 묶음(`cases`)

각 사례에는 request-service가 돌려줘야 할 HTTP 상태를 함께 적었습니다. 이 값은 약속 초안에서 정한 **기대값**이고, 서비스가 실제로 그렇게 동작한다는 증명은 아닙니다.

| 사례 | 기대 상태 | 이유 |
|---|---:|---|
| `valid_customer` | 200 | 약속대로 만든 정상 토큰 |
| `valid_other_owner` | 200 | 다른 owner. 첫 owner의 자원은 404여야 함 |
| `expired` | 401 | 120초 전에 만료(허용 시계 오차 60초 초과) |
| `wrong_issuer` | 401 | `iss`가 다름 |
| `wrong_audience` | 401 | `aud`에 `robotable-request`가 없음 |
| `no_customer_role` | 403 | 로그인은 됐지만 `roles`에 CUSTOMER가 없음 |
| `worker_role_only` | 403 | 사용자 토큰으로 워커 권한을 얻을 수 없음 |
| `non_uuid_subject` | 401 | `sub`가 UUID가 아님(카카오·구글 ID를 그대로 넣은 경우) |
| `signed_by_other_key` | 401 | `kid`는 같지만 다른 개인키로 서명 |
| `unknown_kid` | 401 | JWKS에 없는 `kid` |
| `alg_none` | 401 | 서명 없는 토큰 |
| `alg_hs256_confusion` | 401 | 공개키를 HMAC 비밀키로 쓴 토큰. RS256만 받아야 함 |

## 확인한 것과 한계

- `selftest`는 임시 폴더에 키를 만들고, JWKS 글자에서 공개키를 다시 만든 뒤 12개 사례를 검사합니다. 정상 2개는 통과하고, 거절 10개는 각각 기대한 이유로 걸러지는지 봅니다.
- 이 검사기는 도구에 들어 있는 작은 검사기입니다. Spring Security(Nimbus) 같은 실제 검사기로 확인하는 일은 request-service 시험에서 합니다.
- 401/403 구분(`no_customer_role`·`worker_role_only`는 403)은 약속 초안 기준입니다. 팀 합의에서 바뀔 수 있습니다.
