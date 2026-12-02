# 업로드 표시 오류 인수

두 작업은 [Draft MR !512](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/512)에서 572 원본 `8f58485dc0c7239f1675bdad365543d8257e887c`과 비교한다. 원격 브랜치 `feat/S15P31E109-640-641-upload-observation`에 640 수정 `1bd082dbf7`, 641 수정 `1e74e69f63`, 코드 읽기 자료와 결합 회귀가 있다. 운영 화면 배포와 병합은 하지 않았다.

[QA640](qa640.md)은 최근 12건에 없는 항목을 서버 전체에 없다고 단정하던 문제, [QA641](qa641.md)은 무효·미래 수집 시각도 녹색 실시간으로 보이던 문제다. 두 시험은 격리 합성 데이터와 Edge를 사용했다. 640은 실제 파일 존재를 판정하지 않는다. 구 화면은 레거시 플래그를 여전히 부재로 잘못 표시할 수 있으므로 새 수집기와 새 화면의 전환 범위를 함께 검토해야 한다. 641은 시계 차이를 경고하지만 어느 시스템이 틀렸는지는 알 수 없다.

## 다시 실행하기

별도 worktree에서 `python tools/upload_monitor/tests/test_recent_window.py`와 `python tools/upload_monitor/tests/test_freshness_ui.py`를 실행한다. Python Playwright와 로컬 Edge가 필요하다. 기본 시험은 합성 입력과 루프백 HTTP만 사용한다. 실제 격리 DB를 추가로 검증하려면 별도 573 브랜치의 [572 인수 문서](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-573/backend/upload-572-handoff.md)의 보존 dump를 **별도 격리 DB**에 복원하고 제한 역할·PG 환경변수와 `UPLOADS_QA_ISOLATED=1`을 설정한다. 운영 DB에 복원하거나 접속하지 않는다. 기존 캡처를 덮지 않으려면 별도 `UPLOADS_QA_EVIDENCE_DIR`를 지정한 경우에만 PNG가 생성된다.

고정 코드 읽기 자료는 `tools/code_reader/lessons/S15P31E109-640.json`과 `S15P31E109-641.json`이다. 이 worktree에서 `python tools/code_reader/server.py --port 8771`을 실행한 뒤 `/read/S15P31E109-640`, `/read/S15P31E109-641`을 연다. 소스는 `1e74e69f630db8ca8aac66ac018fc3ea44260e5b`의 Git 객체와 SHA-256에 고정돼 있다. 이전 PC의 임시 코드 읽기 서버와 격리 DB는 영구 서비스가 아니다.

Jira 사전 계획은 640 댓글 325355, 641 댓글 325354이고 실제 결과는 각각 325363, 325362에 있다. 원격 제목·Draft·대상 브랜치·본문과 종료 지시가 없음을 UI에서 확인했다. 사용자·개인 영상·유료 모델을 사용하지 않았다.
