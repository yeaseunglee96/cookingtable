# QA-UPLOAD-LIMIT-001 · 최근 조회 범위 밖 업로드의 누락 오표시

[Jira S15P31E109-640](https://ssafy.atlassian.net/browse/S15P31E109-640) · 관련 기존 작업 [572](https://ssafy.atlassian.net/browse/S15P31E109-572) · 상태: **실패 수정 후 격리 재검증 · 운영 미검증**.

## 사전 조건과 입력

별도 PostgreSQL 16.13 두 DB, 합성 업로드와 고정 수집기 `8f58485dc0c7239f1675bdad365543d8257e887c`, 격리 브라우저. 정확한 실행 시각·주체와 원본 로그 경로는 보존 후 확인한다.

## 절차와 기대 결과

서비스 DB에 존재하는 업로드를 최신 12건 조회 범위 밖으로 밀고 앱 DB에 연결된 해당 기록을 수집·표시한다. 기대는 조회 범위 밖과 실제 부재를 구분하고, 부재가 확인되지 않았다면 미확인으로 표시하는 것이다.

## 기존 재현 보고

조율 세션의 격리 재현 보고: 실제 서비스 DB에 존재하는 행이 `missing_in_service=true`로 합쳐져 화면에 영상 서버에 없다고 표시됐다. 별도 백엔드 세션의 [고정 인수 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b94cb44c07c5ad208ccf19157478fc5847f8f80b/docs/handoffs/S15P31E109-573/backend/upload-572-handoff.md)과 [합성 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b94cb44c07c5ad208ccf19157478fc5847f8f80b/docs/handoffs/S15P31E109-573/backend/upload-572-artifacts/window-limit.json)를 대조했다. 2026-11-12 실행의 정확 시각은 미확인이다.

## 미검증과 재시험

### 수정 후 별도 격리 재검증

2026-11-12 [수정과 시험 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/1bd082dbf7/docs/handoffs/S15P31E109-640-641/qa640.md)에 따르면 PostgreSQL 16.13 합성 DB에서 서비스에 존재하지만 최근 12건 밖인 행을 실제 수집기와 Edge 화면이 미확인으로 표시했다. 레거시 입력·일치 행·빈 입력도 확인했다. `service_lookup: recent_window_unmatched`를 추가하고 기존 `missing_in_service`는 호환용으로 유지한다. 새 수집기와 화면을 함께 전환해야 하며 구 화면은 오표시할 수 있다.

운영 발생이나 배포·서버 UI 인증·사용자 검수는 확인하지 않았다. 개별 ID 전체 DB 조회와 영상 바이트 존재도 검증하지 않는다. 정확한 실행 시각·주체는 기록에서 확인되지 않았다. [공통 사전 계획](QA-UPLOAD-001.md).
