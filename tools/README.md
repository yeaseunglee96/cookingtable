# 공통 도구

- manual_labeling/: 팀 PostgreSQL 도구
- personal_labeling/: 개인 브라우저 IndexedDB 도구
- dataset/: 영상/CSV 검증, DB 라벨 CSV 추출, 과거 경로 해석
- reports/: 기존 보고서 생성 도구
- database/: DB 이관 도구
- handoff/: 기존 연구 자료 백업/인수인계 도구

legacy_paths.json은 이전 경로에서 현재 경로로의 이동 목록입니다. 과거 자료의 원본 경로 기록을 덮어쓰지 않고 path_support.rebase로 현재 PC 경로를 해석합니다. 기존 수집/이관 도구는 과거 워크플로이므로 실행 전에 해당 작업 조건을 확인하세요.
