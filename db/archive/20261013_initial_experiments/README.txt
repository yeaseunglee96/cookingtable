초기 실험 정리 전 백업 (2026-10-13)

robotable_fc06.sql.gz는 정리 직전 robotable_fc06의 recipe_pilot 전체 백업입니다.
FC06 초기 실험, 중간 cooking-only 실험, 최종 transition 실험이 함께 들어 있습니다.
checkpoint.json에는 백업 해시, 테이블별 행 수와 이전 PC 경로를 기록했습니다.
이 백업은 기본 복원 대상이 아닙니다. 초기 실험을 확인할 때만 별도 DB로 복원하세요.
experiments 폴더의 과거 실험 결과·호출 기록과 원본 자산도 비교 근거로 보존했습니다.

저장소 루트에서 과거 DB 복원:
python tools/handoff/handoff.py restore-db --database robotable_history --checkpoint db/archive/20261013_initial_experiments/checkpoint.json

현재 데이터의 기본 DB는 robotable_research입니다.
기본 복원: python tools/handoff/handoff.py restore-db
이 DB에는 lfs480-transition-v1 용어 사전을 쓰는 팀 영상 10개의 분석만 포함합니다.
기본 분석의 원본 응답, 조밀/희소 프레임, 보정 전후 라벨, 부모 세트와 증거 연결은 보존합니다.
현재 DB의 schema 이름은 recipe_pilot, 사용자 이름은 robotable입니다.

이전 커밋을 사용하던 PC에서 이전:
1. git pull 및 git lfs pull을 실행합니다.
2. python tools/handoff/handoff.py restore-assets를 실행합니다.
3. python tools/handoff/handoff.py restore-db로 새 robotable_research를 복원합니다.
4. python tools/handoff/handoff.py check-db와 python tools/dataset/audit_lfs_transitions.py --final --offline을 실행합니다.
5. ROBOTABLE_DB 환경 변수가 이전 이름으로 설정돼 있다면 robotable_research로 바꿉니다.
기존 robotable_fc06은 자동 삭제하지 않습니다. 공유된 백업 이후 작업이 있는지 먼저 확인하세요.

기존 볼륨에서 robotable 합성 예제 DB의 이름을 바꾸는 SQL (postgres DB에서 실행):
ALTER DATABASE robotable RENAME TO robotable_demo;
이때 robotable DB에 열린 세션을 먼저 닫으세요. 새 빈 Docker 볼륨은 자동으로 robotable_demo를 만듭니다.
