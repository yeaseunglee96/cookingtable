# app·auth 배포 후보 JAR의 소스와 검증 범위

2026-11-12 00:20 KST, 커밋 `2f6c1009357d772591384aa12b1dbc16a7996c50`에서 두 서비스만 별도 임시 스냅샷으로 추출해 JDK Temurin 21.0.11과 Maven `-DskipTests package`로 패키징했다. 이후 확인한 HEAD `2d4d32f14b75`에서도 두 서비스의 Git tree는 아래와 같았다. 빌드 중 운영 DB 접속·서비스 재시작·유료 모델 호출은 없었고 두 JAR을 운영에 올리지 않았다.

| 후보 | 소스 tree | 크기 | SHA-256 |
|---|---|---:|---|
| app-service | `1ebaf539e9c1e3be5a9b8a1381ce01f67a54bf19` | 79,547,582 bytes | `215a69506df18debe7f0f7da5a667fb46dcc6061e8b132b34fd4d47cfb75e6a2` |
| auth-service | `a590c44c4cd714b9cc3975c2d7c1abef8dd51680` | 26,498,738 bytes | `37db3785cadf5687ae29161bd003d8457a322fc88a94a1b1847db95a7330bef3` |

임시 위치는 이 PC의 `%TEMP%/robotable-candidate-2f6c100935/services/{app-service|auth-service}/target/{app-service|auth-service}-0.1.0-SNAPSHOT.jar`이며 같은 루트에 `candidate-manifest.json`을 저장했다. 이 JAR은 Git에 포함되지 않아 다른 PC에서 쓰려면 별도로 전달하거나 같은 소스로 빌드하고 해시를 다시 확인해야 한다. 최초 app 패키징의 offline 시도는 jar 플러그인 의존성이 로컬 캐시에 없어 실패했다. 실패 로그를 보존한 뒤 공개 Maven 저장소에서 의존성을 받아 같은 스냅샷으로 재시도해 성공했고 auth 패키징은 이어서 offline 성공했다. 패키징 로그는 각각 `%TEMP%/robotable-candidate-app-2f6c.log`, `robotable-candidate-app-2f6c-online.log`, `robotable-candidate-auth-2f6c.log`다.

두 파일은 Spring Boot 실행 아카이브 구조이며 app에는 V1~V18·V20~V32, auth에는 V1~V5 migration이 들어 있다. 외부 경로명 검사에서 `.pem`, `.p12`, `.pfx`, `.key`, `.env` 항목은 없었다. 이 파일명 확인은 의존성의 모든 바이트나 비밀 누출을 완전히 감사했다는 뜻이 아니다. `-DskipTests` 패키징은 새 전체 테스트 성공이 아니다. JAR 자체의 별도 격리 기동 결과는 아래에 기록한다.

세 Maven 로그와 각 JAR의 프로젝트 `BOOT-INF/classes`를 주요 API 키 형태·개인키 PEM 표식·DB 비밀번호 할당 패턴으로 검사했다. 로그와 app 클래스에서 해당 패턴은 없었다. auth의 개인키 표식 1건은 [SigningKeys.java](../../../../services/auth-service/src/main/java/com/robotable/auth/SigningKeys.java)의 PEM 형식 검사 문자열로 확인했으며 키 본문이 아니다. 실제 값은 출력하지 않았다. 이는 정해진 패턴과 프로젝트 클래스의 제한적 검사이며 제3자 의존성을 포함한 모든 비밀의 부재를 증명하지 않는다.

기존 격리 회귀의 정확한 범위는 다음과 같다.

- app `269f33573e` 서비스 고정본 전체 suite는 236개 중 실패·오류 0, skip 8이다. 이후 실제 서비스 코드가 달라진 코호트 집계와 동의 정책 재확인 경계는 각각 별도 PostgreSQL·HTTP 회귀를 통과했다. 계정 삭제 후 재전송과 구간 입력 실수도 이후 별도 검증했다. [상세](event-integrity.md), [동의](usage-consent.md), [휴먼에러](human-error-qa.md).
- auth는 공유 IP 제한 설정이 포함된 전체 suite 32개 통과 후 전달 헤더 우회 방지 1개를 별도로 통과했다. 후보의 auth tree는 그 checkpoint 이후 변경되지 않았다. 앱과 loopback SMTP를 이용한 합성 가입·복구와 조건을 명시한 100계정 시험도 통과했다. 실제 메일 제공자·운영 OAuth 로그인은 검증하지 않았다. [상세](../auth/README.md).

이 후보를 적용할지와 실제 적용 순서는 [운영 준비·복귀 계획](production-readiness.md)을 따른다. 특히 app V20에서 후보를 기동하면 V21의 reward 함수 교체를 포함해 V32까지 경유할 수 있고, auth V3에서는 V4/V5가 적용될 수 있다. 운영 호환·백업·복귀 계획, 이메일 공급자/발신 주소, OAuth 등록 범위, 유료 판독 예산과 상한이 결정되지 않았다. 이 기록은 운영 배포 또는 DB 변경의 실행 결과가 아니다.

## 후보 JAR 격리 기동 확인

실행 전 같은 임시 루트의 `jar-smoke-plan.json`에 두 SHA와 예상 결과를 기록했다. 기존 loopback 검수 fixture의 PostgreSQL 16.13 클러스터에 별도의 빈 합성 DB 두 개를 만들고, 후보 JAR을 각각 `127.0.0.1:18981`과 `:18982`에서 기동했다. 운영 설정·운영 자격증명은 사용하지 않았고 테스트용 임시 RSA 서명키만 생성했다. 모델 판독과 SMTP는 비활성으로 두었다.

- app JAR: 새 DB에서 Flyway 최종 V32 성공, 개발자 헤더의 합성 사용자 생성 201 및 `/api/app/v1/me` 200. app에는 별도 health endpoint가 없으므로 이 DB 연결 HTTP 확인을 사용했다. `read_usage`는 0건이었다.
- auth JAR: 새 DB에서 Flyway 최종 V5 성공, `/api/auth/healthz` 200 및 database/signing_key `ok`, `/api/auth/email/capabilities`는 `enabled=false`, 비활성 signup은 503이었다. 이메일 계정·outbox는 0건이었다.

종료 후 두 JAR의 SHA는 위와 동일했고, 두 JAR 프로세스의 listener만 종료했다. 기존 18975 검수 fixture와 해당 임시 PostgreSQL은 유지했고 새 합성 DB도 그 클러스터에 남겨 두었다. 테스트용 서명키는 두 프로세스 종료 뒤 제거했다. 계획·결과 JSON과 `jar-smoke-app.log`, `jar-smoke-auth.log`는 위 임시 루트에 있다. 로그의 주요 API 키·개인키 표식 패턴 검사에는 일치가 없었다. 이 시험은 새 DB에서 후보 바이너리의 기동·마이그레이션·기본 HTTP 경로만 확인하며, 기존 운영 DB 업그레이드·실 OAuth·실 메일 전달·유료 판독·실기기를 검증하지 않는다.
