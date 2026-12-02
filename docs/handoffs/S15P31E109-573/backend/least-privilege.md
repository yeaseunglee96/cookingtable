# 격리 DB 권한 분리 시험과 운영 전환 초안

운영 관측은 `robotable_app`이 superuser·CREATEDB·CREATEROLE·BYPASSRLS가 아니지만 `app_service`의 기존 29개 테이블 소유자이며 스키마 CREATE 권한이 있음을 보여 줬다. PUBLIC의 해당 스키마 USAGE/CREATE와 테이블 DML은 확인 범위에서 없었다. 소유권·권한 메타데이터만 조회했으며 운영 쓰기는 시험하지 않았다.

## 격리 시험

별도 PostgreSQL 16.13에서 postgres가 V1~V30을 적용하고 비소유 로그인 역할 `review_runtime`을 만들었다. Flyway를 끈 별도 Spring 실행에 다음 권한만 부여해 실제 HTTP 검수 시작과 명시 수락이 각각 201이었다.

```sql
GRANT USAGE ON SCHEMA app_service TO review_runtime;
GRANT SELECT ON app_service.app_user, app_service.owner_tombstone, app_service.step_read_draft TO review_runtime;
GRANT SELECT, UPDATE ON app_service.step_read TO review_runtime;
GRANT SELECT, INSERT, UPDATE ON app_service.review_session TO review_runtime;
GRANT SELECT, INSERT ON app_service.review_event TO review_runtime;
```

`UPDATE` 권한은 해당 API의 `FOR UPDATE` 잠금에 필요하다. review_session의 불변 trigger는 실제 UPDATE를 거부한다. 이 역할의 `CREATE TABLE app_service...`도 거부됐다. `ReviewLeastPrivilegeIntegrationTest` 1개 통과. 이는 **검수 시작·수락에 한정된 실험 권한**이며 앱의 업로드, 계정 삭제, 작업, 스케줄러, 관리자·내보내기 등 전체 기능에 필요한 권한을 증명하지 않는다. 암호는 임시 테스트 역할에만 사용했다.

## 운영 전환 제안 — 미적용

1. 운영 소유자가 서비스별 실제 SQL·시퀀스·함수·스케줄러 권한을 격리 복제본에서 관측하고, 별도 migrator가 DDL과 Flyway를 맡고 runtime은 비소유 계정으로 DML만 수행하도록 필요한 권한 목록을 검토한다. 위 SQL은 완성된 운영 GRANT 목록이 아니다.
2. 기존 계정과 설정을 보존하고, 격리 환경에서 migration→runtime 기동→핵심 기능·동시성·계정 삭제·회수·재시작을 확인한다. Flyway runtime 비활성화와 자격 증명 공급은 운영 담당자가 결정한다.
3. 운영 반영 전 백업·복구 리허설과 서비스 중단/전환 계획, 역할·소유권·default privileges·rollback 담당자를 확정한다. 실제 적용은 승인된 운영 절차를 따른다.
4. 전환 후 장애 시 기존 계정/설정으로 서비스를 되돌리고 상태를 확인한다. 데이터·권한 이력은 보존하며, 신규 역할이나 테이블을 지우는 방법을 자동 rollback으로 가정하지 않는다.

운영에서 GRANT/REVOKE, 계정 생성, 소유권 변경, 서비스 재시작이나 배포를 수행하지 않았다.
