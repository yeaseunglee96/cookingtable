# 교차 확인: auth-service 토큰 → request-service·app-service 운영 검사

auth-service의 **실제 서명 코드**(`SigningKeys` + `TokenIssuer`)로 만든 토큰과 JWKS를, 다른 두 서비스의 운영 검사 모드에 넣어 봅니다. 서비스 코드는 서로 섞지 않고, 시험 파일만 잠깐 복사했다가 지웁니다.

## 결과 (2026-10-28, 진미리, 이 PC: Windows · JDK 17.0.20 · 임시 PostgreSQL 16)

| 검사하는 쪽 | 버전 | 결과 |
|---|---|---|
| app-service `app.auth.mode=prod-jwt` (이예승, -286) | master `4c94873e0` | **1/1 통과**: 사용자 생성 201·`/me` 200, B는 A의 기록 404, 변조 토큰 401, 토큰 없음 401 |
| request-service `prod-jwt` 프로필 (장효준, -283 !189) | `feat/S15P31E109-283-prod-jwt` `d5c35ca86` | **1/1 통과**: 요청 생성 201·조회 200, B는 A의 요청 404, 변조 토큰 401, 토큰 없음 401 |

토큰을 만든 auth-service 버전: `4540831d5`. 두 쪽 모두 `kid`가 `local-test-`로 시작하지 않아 운영 기본값(시험 키 거절) 그대로 통과했습니다.

## 다시 해 보기

```sh
# 1) 토큰·JWKS 만들기 (auth-service 폴더에서, 키는 이 PC 임시 폴더에만)
X=$(mktemp -d); openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out $X/signing.pem
./mvnw -q package -DskipTests && ./mvnw -q dependency:build-classpath -Dmdep.outputFile=$X/cp.txt -Dmdep.includeScope=runtime
java -cp "$(cat $X/cp.txt):target/classes" crosscheck/Export.java $X       # Windows는 ':' 대신 ';'

# 2) 검사하는 쪽에 시험 파일을 잠깐 복사해 실행 (커밋하지 않음)
cp crosscheck/AppServiceCrossTest.java.txt ../app-service/src/test/java/com/robotable/app/CrossAuthServiceTest.java
(cd ../app-service && ./mvnw test -Dtest=CrossAuthServiceTest -Dxdir=$X); rm ../app-service/src/test/java/com/robotable/app/CrossAuthServiceTest.java
cp crosscheck/RequestServiceCrossTest.java.txt ../request-service/src/test/java/com/robotable/service/CrossAuthServiceTest.java
(cd ../request-service && ./mvnw test -Dtest=CrossAuthServiceTest -Dxdir=$X); rm ../request-service/src/test/java/com/robotable/service/CrossAuthServiceTest.java
rm -rf $X
```

토큰 수명이 1시간이라 1)과 2)는 한 시간 안에 이어서 합니다.
