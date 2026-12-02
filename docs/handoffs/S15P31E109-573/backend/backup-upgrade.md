# 격리 업그레이드·백업·복구 시험

`ReviewUpgradeIntegrationTest`: 빈 PostgreSQL 16.13에서 Flyway 목표 V20만 적용하고 사용자 fixture를 넣은 뒤 같은 DB에서 현재 앱을 시작해 V21~V30을 적용했다. 기존 행 보존과 최종 V30을 확인했다. 운영 데이터 복제는 하지 않았다. V19는 현재 소스와 운영 이력 모두에 없는 번호 공백이다.

`ReviewBackupRestoreIntegrationTest`: 또 다른 임시 PostgreSQL 16.13의 fixture DB에서 검수 세션과 수락을 만들고, 앱을 종료한 뒤 `pg_dump -Fc`로 임시 파일을 만든다. 같은 임시 클러스터 안의 별도 빈 DB에 `pg_restore --no-owner --no-privileges`하고 새 앱을 실행하여 GET 결과와 동일 이벤트 재전송 200·단일 행을 확인했다. 테스트 1개 통과, 실패·오류·제외 0. dump와 두 DB는 테스트 전용이고 운영 DB나 사용자 영상은 포함하지 않는다.

임베디드 PostgreSQL 배포물에 dump/restore 유틸리티가 없어 [EDB의 Windows 16.15-1 바이너리 아카이브](https://get.enterprisedb.com/postgresql/postgresql-16.15-1-windows-x64-binaries.zip)를 임시 폴더에 받고, [EDB가 공개한 SHA-256](https://github.com/EnterpriseDB/edb-installers/issues/696) `25e6fcdfb8caec38691bf461125e7564508760666f7b8e5dc6a5f0818f58f81e`와 일치함을 확인한 뒤 bin만 풀었다. OS에 설치하거나 서비스 등록하지 않았다.

이 결과는 이 fixture의 스키마·검수 행 복구와 재시도를 보여 주며, 운영 전체 데이터·외부 영상 저장소·비밀 설정·운영 복구 시간 목표의 복구 검증이 아니다. 실제 운영 백업·복구 절차는 소유자의 별도 계획이 필요하다.

`ReviewMigrationConflictTest`는 별도 V28 fixture에 같은 사용자·판독의 최초 검수 2개를 넣고 V29 unique index 적용을 시도했다. 마이그레이션은 실패했고 두 원본 행이 남아 있으며 인덱스는 생성되지 않았다(1개 테스트 통과). 따라서 이미 중복이 있는 환경에서는 자동 병합·삭제 없이 중단된다. 운영 전 중복 여부와 수동 해결 절차를 확인해야 한다.
