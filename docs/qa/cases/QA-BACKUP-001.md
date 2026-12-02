# QA-BACKUP-001 · 검수 DB 격리 업그레이드와 복구

[Jira S15P31E109-616](https://ssafy.atlassian.net/browse/S15P31E109-616) · 기존 기록 이관. 이 세션에서 새 시험이나 운영 접속은 하지 않았다.

## 사전 조건과 입력

별도 임시 PostgreSQL 16.13, V20 사용자 fixture, 또 다른 검수 세션·수락 fixture. 실행 커밋·정확 시각·주체는 미확인.

## 절차와 기대 결과

V20 fixture를 V30까지 올리고 기존 행을 확인한다. 별도 DB를 `pg_dump -Fc`한 뒤 빈 DB에 복원하고 앱을 재기동해 GET과 동일 이벤트 재전송을 확인한다. 충돌 fixture는 자동 삭제 없이 migration이 중단되어야 한다.

## 원래 실행과 실제 결과

2026-11-11 기록에서 기존 행·V30과 별도 dump/restore 뒤 GET·재전송 200 및 단일 행을 확인했다. V28 중복 최초 검수 2행의 V29 migration은 실패했고 두 행이 보존됐다.

[고정 원본](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bf3d7a7f5f4d51426a52e28719a0796089e80b2b/docs/handoffs/S15P31E109-573/backend/backup-upgrade.md)

## 별도 V32 고정본의 회귀

app-service 내용이 `269f33573e`와 일치하는 별도 전체 회귀에서 `ReviewUpgradeIntegrationTest`의 V20→V32와 `ReviewBackupRestoreIntegrationTest`가 각각 1개·실패 0·오류 0·skip 0으로 기록됐다. 위 V30 시험과 다른 회차다. [전체 회귀 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ad515868fe7dad76449ff101a0e6683f33a2913c/docs/handoffs/S15P31E109-573/backend/event-integrity.md). 원시 Surefire XML의 이식 가능 여부와 정확 시각·주체는 미확인이다.

## 미검증과 재시험

fixture의 특정 버전 범위이며 운영 전체 데이터·영상·비밀 설정·복구 시간 목표가 아니다. V32 전체 회귀는 별도 QA-SUITE-001이다. migration·backup 절차 변경 시 별도 격리 DB에서 재시험한다.

## 별도 운영 백업과 격리 복원

2026-11-12 운영 전환 직전 두 서비스를 중지하고 DB 연결 0을 확인한 뒤 각각 최종 백업했다. 그 최종 백업을 별도 격리 DB에 실제 복원해 app V26·auth V3을 확인하고 후보를 운영에 반영한 기록이다. 앞선 fixture 복원과 별도 회차다. [고정 운영 인수 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/a72d5ff952/docs/handoffs/S15P31E109-573/backend/production-deployment-20261112.md). 암호화 백업과 키가 같은 호스트에 있어 독립 장소 재해 백업은 아니며 영상·전체 복구 기능과 복구 시간 목표를 입증하지 않는다.
