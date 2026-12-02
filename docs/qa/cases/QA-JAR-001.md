# QA-JAR-001 · 배포 후보 JAR의 격리 기동

[Jira S15P31E109-615](https://ssafy.atlassian.net/browse/S15P31E109-615) · 기존 기록 이관. 이 세션에서 새 시험이나 운영 접속은 하지 않았다.

## 사전 조건과 입력

소스 2f6c100935의 서비스 tree에서 JDK 21로 `-DskipTests package`한 app·auth 후보. app SHA-256 `215a69506df18debe7f0f7da5a667fb46dcc6061e8b132b34fd4d47cfb75e6a2`, auth SHA-256 `37db3785cadf5687ae29161bd003d8457a322fc88a94a1b1847db95a7330bef3`. 별도 빈 합성 DB와 loopback, 모델·SMTP 비활성. 개별 기동 시각·실행 주체 미확인.

## 절차와 기대 결과

각 JAR을 격리 DB에 기동하고 마이그레이션과 기본 HTTP를 확인한다. app은 V32·합성 사용자 201·조회 200, auth는 V5·health 200·메일 비활성 및 signup 503이어야 한다.

## 원래 실행과 실제 결과

2026-11-12 기록은 위 결과를 확인했고 JAR 종료 후 해시가 같았다. 기존 PostgreSQL 클러스터와 새 합성 DB는 남겨 두었으며 두 JAR listener만 종료했다. 패키징 초기 offline 시도는 의존성 부재로 실패 후 재시도 성공했다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bf3d7a7f5f4d51426a52e28719a0796089e80b2b/docs/handoffs/S15P31E109-573/backend/service-jar-candidates.md)

## 미검증과 재시험

위 회차는 새 DB 기동이며 운영 업그레이드·실제 메일·OAuth·모델 판독·배포가 아니다. `-DskipTests`는 전체 테스트 성공이 아니다. 후보 바이트나 마이그레이션 변경 시 별도 격리 DB로 재시험한다.

## 별도 운영 반영과 공개 확인

2026-11-12 사용자 승인 후 별도 후보 `e298db0241`을 운영에 반영했다. app V26→V33, auth V3→V5 이력 성공 및 서비스 active를 기록했다. 08:04경 공개 HTTPS 인증 health 200에서 database·signing_key OK, 메일 기능 200에서 enabled=false, 무인증 사용자·동의·검수 조회 401을 확인했다. [고정 운영 인수 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/a72d5ff952/docs/handoffs/S15P31E109-573/backend/production-deployment-20261112.md). 이 확인은 실제 로그인 사용자 검수, OAuth, 메일 전달, 모델 호출이나 운영 부하 검증이 아니다. 위 격리 후보와 별도의 코드·JAR·회차다.
