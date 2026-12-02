# 평가자 계정용 시험 이메일 로그인 켜기 (S15P31E109-835)

작성: 2026-11-16 모진성 · 관련: S15P31E109-570(원본, 장효준), S15P31E109-755(평가자 계정 데이터)

## 요약

auth-service에 장효준이 11-11에 만든 아이디(이메일)·비밀번호 로그인 API(`/api/auth/local`)를 옮겼다. 운영 기본값은 **꺼짐**이다. 아래 두 값을 넣고 auth-service만 다시 띄우면, 지금 배포된 앱(11-16 02:42 APK)의 로그인 화면에 "시험용 이메일 로그인"과 "시험용 이메일 가입" 버튼이 나온다. 앱 APK와 DB 마이그레이션은 바꾸지 않는다(`auth_service.local_account` 표는 V4로 이미 있다).

## 운영에 넣을 값 (auth-service 환경 변수)

```sh
AUTH_LOCAL_TEST_ENABLED=true
AUTH_LOCAL_SIGNUP_ALLOW=@cook.test
```

- `AUTH_LOCAL_SIGNUP_ALLOW`: 가입을 받을 주소. 정확한 주소(`eval1@cook.test`) 또는 `@도메인`(그 도메인 전체)을 쉼표로 구분한다. 목록 밖 주소의 가입은 403(`signup_closed`)이다. 비우면 아무도 가입할 수 없고, 이미 만든 계정의 로그인만 된다.
- `.test`는 실제로 쓰이지 않는 예약 도메인이라 남의 메일 주소와 겹치지 않는다.

## 켠 뒤 확인

```sh
curl -s https://k15e109.p.ssafy.io/api/auth/local/capabilities
# {"enabled":true}
curl -s -o /dev/null -w "%{http_code}\n" -X POST -H 'Content-Type: application/json' \
  -d '{"email":"someone@example.com","password":"not-a-real-password"}' \
  https://k15e109.p.ssafy.io/api/auth/local/signup
# 403 (목록 밖 주소라 계정이 생기지 않는다)
```

## 평가자 계정 만들기

1. 앱 로그인 화면의 "시험용 이메일 가입"으로 `eval1@cook.test`처럼 목록 안 주소로 가입한다. 비밀번호는 12자 이상이다.
2. 비밀번호는 Q/A 채널에만 올린다. Jira, Git, 쪽지에는 적지 않는다.
3. 계정을 다 만든 뒤 `AUTH_LOCAL_SIGNUP_ALLOW`를 비우고 다시 띄우면 가입이 닫힌다(선택).

## 되돌리기

`AUTH_LOCAL_TEST_ENABLED`를 지우고 다시 띄우면 capabilities가 `enabled=false`가 되어 버튼이 사라지고, 가입과 로그인은 404가 된다. 이미 로그인한 휴대폰은 토큰이 끝날 때까지 쓸 수 있다. 만든 계정은 DB에 남으므로, 지우려면 그 계정으로 앱에서 계정 삭제를 한다.

## 알고 쓸 한계

- 이메일 주인 확인과 비밀번호 찾기가 없다. 비밀번호를 잊으면 새 계정을 만든다.
- 요청 제한은 이메일 로그인과 같은 DB 기반 제한이다. 접속 주소마다 분당 20번(`AUTH_EMAIL_RATE_LIMIT_IP_PER_MINUTE`)인데 프록시 뒤라 모든 휴대폰이 한 주소로 보여 전체가 나눠 쓴다. 계정(이메일)마다 분당 5번이 따로 있어, 한 사람이 비밀번호를 틀려도 다른 평가자는 막히지 않는다.
- 목록 밖 주소로 가입하면 앱에는 "현재 이메일 로그인을 사용할 수 없어요."가 나온다(앱이 403을 따로 구분하지 않는다).
- 570 브랜치에 있던 `local-direct-auth` 프로필 조건은 빼고, 대신 가입 허용 목록을 넣었다. 그래서 꺼짐일 때 capabilities는 404 대신 `enabled=false`를 주고, 가입·로그인은 404다. 앱은 두 경우 모두 버튼을 숨긴다.
