# 업로드 관측 격리 QA 인수 기록

- 기준: `origin/feat/S15P31E109-572-upload-monitor`의 `8f58485dc0c7239f1675bdad365543d8257e887c`. 사전 계획 Jira 572 댓글 325244, 결과 댓글 325258. QA640과 QA641은 재현된 결함이며 수정 전이다. 운영 반영·병합·원격 모델 호출은 없었다.
- 자료: [합성 fixture와 시험 결과](upload-572-artifacts/). 직접 만든 합성 데이터만 포함하고 운영 사용자 데이터 및 자격증명은 포함하지 않았다. 두 dump는 실행 중인 격리 DB의 보존본이며 운영 DB 백업이 아니다.
- 독립 PostgreSQL 서버 16.13, pg_dump 16.15. 앱 스키마 SQL V1~V18, V20~V23과 서비스 V1~V9를 직접 적용했으며 Flyway 이력을 재현한 것은 아니다. 처음 16.15 클라이언트만 사용한 initdb가 `postgres.bki` 누락으로 실패했고 16.13 서버 배포본으로 성공했다. 첫 설정 시 embedded 배포본의 createdb 부재도 겪고 별도 클라이언트로 재실행했다. 원본 로그 보존.

## 관측 결과

- QA640: 최신 12개 서비스 업로드 밖으로 밀린 합성 업로드가 서비스 DB에 존재함을 읽기 조회로 확인했지만 화면 목록은 `영상 서버에 없음`이라고 표시했다. 서비스 최근 12개에 없다는 사실을 전체 부재로 해석한 결함이다. [화면](upload-572-artifacts/ui-window-limit.png), [조회 결과](upload-572-artifacts/window-limit.json). 제한 역할로 앱 ID의 존재를 별도 확인하거나 조회 범위 밖을 미확인으로 표시하는 방안을 검토한다.
- QA641: 손상되거나 누락된 generated_at과 10분 미래 시각을 모의했을 때 각각 NaN초, -초, 0초이면서 녹색 실시간으로 표시했다. [결과](upload-572-artifacts/timestamp-edge.json), [화면](upload-572-artifacts/ui-future-timestamp.png). 운영 발생 증거는 아니다.
- 수신·메타데이터 일치·해시 불일치·동의 철회·삭제·앱에만 존재하는 합성 상태 6종 표시와 재수집 결과를 확인했다. 단 메타데이터 일치는 실제 영상 바이트 존재를 입증하지 않는다. 수집 실패 경고와 이전 카드 유지, 오래된 스냅샷 표시도 확인했다. 한 번의 관측에서 DB 변경 이후 JSON 반영 4609ms, 화면 반영 4859ms였다. 일반적인 지연 보장은 아니다. [결과](upload-572-artifacts/ui-results.json).
- 제한 역할은 필요한 일부 컬럼 SELECT가 가능했고 owner 관련 컬럼 조회 및 INSERT는 42501로 거부됐다. [결과](upload-572-artifacts/privilege-results.json). 로컬 정적 서버는 인증 없이 열렸으며 운영 Nginx의 인증 상태는 시험하지 않았다.

## 복구와 이어받기

두 덤프 SHA-256: `upload572_app_fixture.dump` = `4f5efb49560d35c0c25ff3c152acecc19c68af0a3176c5a3852bd7b6f075b4b2`, `upload572_service_fixture.dump` = `c711af1edcbd67ffcb29ca1183cf6e165945fd89c11de4b9cfcc45a74506bead`. 격리 PostgreSQL에 별도의 빈 DB 두 개를 만들고 각 파일을 `pg_restore --no-owner --no-privileges --dbname <격리DB> <dump>`로 복원한다. 테스트 역할과 권한은 fixture-grants.sql을 격리 환경에 맞게 검토 후 적용한다. 운영 DB에 복원하지 않는다. seed SQL과 UI 시험 스크립트는 해당 디렉터리에 보존했으며 실제 실행 전 로컬 경로·포트 및 합성 DB 대상을 확인해야 한다.

기존 PC의 원본 자료는 `%TEMP%/robotable-572-isolated-8f58485`에 있고 격리 PostgreSQL 55472와 정적 HTTP 서버 18772는 소유 프로세스와 경로를 확인한 후 정상 종료했다. 데이터 디렉터리와 덤프는 보존했다. 재시작은 원본 자료의 `pg16` 디렉터리에 대해 해당 PostgreSQL 16.13 배포본의 `pg_ctl -D <pg16> -o "-h 127.0.0.1 -p 55472" -l <로그경로> start`를 쓰고, 정적 서버는 `python -m http.server 18772 --bind 127.0.0.1 --directory <원본자료>/tools/admin_dashboard`로 실행한다. 재시작 자체는 이번 인수에서 수행하지 않았다. 원본 572 브랜치와 운영 환경은 변경하지 않았다. 새 실험·기능 구현 및 검증 재개는 사용자 후속 지시를 기다린다.
