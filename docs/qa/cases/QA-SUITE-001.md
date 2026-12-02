# QA-SUITE-001 · 고정 app-service 전체 회귀와 건너뜀

[Jira S15P31E109-605](https://ssafy.atlassian.net/browse/S15P31E109-605) · 기존 근거 이관. 이번 작업에서 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 PostgreSQL과 가짜 모델의 app-service 고정본. 개별 정확 시각·실행 주체는 미확인. 원시 로그는 원래 PC 임시 경로이며 지속 접근 가능 여부 미확인.

## 절차와 기대 결과

소스 snapshot과 실행 환경을 고정하고 전체 suite를 실행한다. 실패·오류·skip을 각각 세고 별도 후속 테스트를 전체 suite 결과와 혼합하지 않는다.

## 원래 실행과 실제 결과

2026-11-11 기록: cbcb405e18b6 고정본 235개 중 실패 1·오류 0·skip 7. V32 업그레이드 기대값 수정 후 app-service가 269f33573e와 Git blob 일치하는 고정본에서 236개·실패 0·오류 0·skip 8. 제외는 수동 capacity 1, 수동 short 렌더 4, 성능 벤치 1, 음성 조건 1, video sweep 조건 1이다.

[고정 원본 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bc59052e9d4c282bbc20279febb7ac40f643bb71/docs/handoffs/S15P31E109-573/backend/event-integrity.md)은 이관 시 조회한 버전이며 개별 실행 코드 버전을 자동으로 증명하지 않는다.

## 미검증과 재시험

skip은 통과가 아니다. 후속 2ca16b9c74 코호트 보완과 동의 정책 경계는 위 전체 실행에 포함되지 않으며 별도 격리 검증이다. 원시 로그 확보 후 경로를 보강하고 소스·환경 변경 시 고정본 전체와 별도 제외 항목을 재시험한다.
