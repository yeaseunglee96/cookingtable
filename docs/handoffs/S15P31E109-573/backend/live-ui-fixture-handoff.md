# 실행 중인 검수 UI fixture의 보존본

현재 PC의 루프백 `review_ui_fixture`를 종료하지 않은 상태에서 PostgreSQL `pg_dump -Fc --no-owner --no-privileges`로 내보냈다. 원본 서버 PostgreSQL 16.13, dump 도구 16.15, Flyway V30이다. 2026-11-11 보존 시점에 가상 계정 2개 외 다른 owner 0개, 검수 세션 5개·이벤트 6개였다. record·result_rating·read_usage·record_video·publish_media·publish_link·publish_post·my_voice 행은 모두 0개였다. 운영 DB, 실제 사용자 계정과 영상은 대상이 아니다.

- 파일: `live-ui-fixture-v30-20261111.dump`
- 크기: 173,012바이트
- SHA-256: `ab7561a75496584fb17a132e1a1cb851ee723f35502dcc2361dff15681099888`
- archive 목록은 `pg_restore --list`로 읽을 수 있음을 확인했다. 이 보존본 자체의 새 복원 시험은 하지 않았다. 별도 합성 fixture의 dump→별도 DB restore·GET·재시도 시험은 [backup-upgrade.md](backup-upgrade.md)에 있다.

다른 PC에서 PostgreSQL 16 계열의 **격리 서버**를 준비하고, 존재하지 않는 새 데이터베이스를 선택한 뒤 해당 환경의 인증 방식으로 아래를 실행한다. 기존 DB에 복원하거나 삭제하지 않는다.

```powershell
createdb -h 127.0.0.1 -p <격리포트> -U <격리관리자> review_ui_restore_20261111
pg_restore -h 127.0.0.1 -p <격리포트> -U <격리관리자> --no-owner --no-privileges -d review_ui_restore_20261111 .\live-ui-fixture-v30-20261111.dump
```

복원 후에도 이 데이터는 V30 시험 fixture다. 최신 코드의 V31 적용은 별도 검토·검증이 필요하며 이 인수 절차가 자동 재개, 운영 반영 또는 배포를 승인하지 않는다. 덤프에 담긴 화면 검수 내용은 테스트 이력이고 실제 사용자 평가나 모델 정확도가 아니다. 실행 중인 fixture 서버는 종료하지 않았다.
