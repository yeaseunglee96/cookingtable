# QA-UPLOAD-TIME-001 · 수집 시각 오류의 실시간 오표시

[Jira S15P31E109-641](https://ssafy.atlassian.net/browse/S15P31E109-641) · 관련 기존 작업 [572](https://ssafy.atlassian.net/browse/S15P31E109-572) · 상태: **실패 수정 후 격리 재검증 · 운영 미검증**.

## 사전 조건과 입력

고정 수집기·화면 `8f58485dc0c7239f1675bdad365543d8257e887c`, 별도 PostgreSQL 16.13과 격리 브라우저의 합성 출력. 정확한 실행 시각·주체와 원본 로그 경로는 보존 후 확인한다.

## 절차와 기대 결과

출력 `generated_at`을 누락, 무효 문자열, 현재보다 10분 미래로 각각 설정한다. 기대는 유효하지 않거나 비정상적인 시각을 정상 실시간으로 표시하지 않고 확인 필요를 표시하는 것이다.

## 기존 재현 보고

조율 세션의 격리 재현 보고: 세 경우 모두 녹색 실시간 상태가 보였고 시간은 각각 NaN·미상·0초로 나타났다. 별도 백엔드 세션의 [고정 인수 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b94cb44c07c5ad208ccf19157478fc5847f8f80b/docs/handoffs/S15P31E109-573/backend/upload-572-handoff.md)과 [합성 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b94cb44c07c5ad208ccf19157478fc5847f8f80b/docs/handoffs/S15P31E109-573/backend/upload-572-artifacts/timestamp-edge.json)를 대조했다. 2026-11-12 실행의 정확 시각은 미확인이다.

## 미검증과 재시험

### 수정 후 별도 격리 재검증

2026-11-12 [수정과 시험 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/1e74e69f63/docs/handoffs/S15P31E109-640-641/qa641.md)에 따르면 합성 JSON·로컬 HTTP·Edge 화면에서 누락, 무효, 시간대 없는 값, 미래 시각은 경고로 표시됐다. 정상 현재 시각은 녹색, 오래된 시각은 경고, 수집 실패는 오류로 표시됐다. 시계 차이를 경고할 뿐 어느 쪽 시계가 틀렸는지는 판정하지 않는다.

운영 데이터·운영 화면과 실제 운영 발생은 확인하지 않았다. 정확한 실행 시각·주체는 기록에서 확인되지 않았다. [공통 사전 계획](QA-UPLOAD-001.md).
