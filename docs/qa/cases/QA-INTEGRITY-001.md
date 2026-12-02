# QA-INTEGRITY-001 · 검수 수락·수정 이력 무결성

[Jira S15P31E109-603](https://ssafy.atlassian.net/browse/S15P31E109-603) · 기존 근거 이관. 이번 작업에서 새 시험은 실행하지 않았다.

## 사전 조건과 입력

격리 PostgreSQL 16.13과 실제 HTTP·합성 검수 초안 및 revision. 개별 실행의 코드 커밋·정확 시각·주체는 미확인.

## 절차와 기대 결과

소유자의 정상 완료 체인과 타인 판독, 잘못된 revision, 빈 단계, 다른 세션 이벤트, 중복 완료를 요청 또는 직접 INSERT한다. 정상만 허용하고 충돌 이력은 수정·삭제 없이 거부되어야 한다.

## 원래 실행과 실제 결과

2026-11-11 기록은 비정상 참조 거절 및 정상 체인·계정 삭제를 확인했다. V30의 끊어진 참조로 V31이 실패한 뒤 원문 1행 보존을 확인했다. 첫 record revision API는 SQL 변수 한정 오류로 500이었고 수정 후 관련 API·role·무결성 4개 테스트가 통과했다.

[고정 원본 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/bc59052e9d4c282bbc20279febb7ac40f643bb71/docs/handoffs/S15P31E109-573/backend/event-integrity.md)은 이관 시 조회한 버전이며 개별 실행 코드 버전을 자동으로 증명하지 않는다.

## 미검증과 재시험

운영 DB에 V31을 적용한 결과가 아니다. 원본 데이터·허용오차·migration을 바꾸면 격리 자료로 실패와 정상 경계를 다시 시험한다.


## 2026-11-12 수정 버전 이력 확장 회차

Codex 조율 세션이 Windows Java 17의 임시 embedded PostgreSQL과 실제 로컬 HTTP·합성 자료로 최종 미커밋 소스를 재검증했다. 09:29 KST 실행한 `ReviewIntegrationTest`, `ReviewExportIntegrationTest`, `ReviewChangeTest` 각 1개, 총 3개 시험이 실패·오류·제외 0으로 끝났다. 단위 시험 하나에는 라벨·경계·구간 이동·분할·합치기·삭제의 허용/거부 검사가 함께 포함된다. 전체 서버 회귀를 뜻하지 않는다.

원본 또는 같은 사용자의 이전 검수에 속한 수정본 연결, 편집 전후 사슬, 동일 요청 재시도, 잘못된 사슬과 다른 사용자 거부 및 조회를 확인했다. 최종 파일 해시는 [실행 근거](../../handoffs/S15P31E109-573/backend/qa-revision-20261112-daytime/results.json), 계약은 [수정 이력 API](../../../services/app-service/REVIEW_REVISION_API.md)에 있다. 신규 V34는 이 격리 환경에만 적용했다. 운영 V33 이력은 수정하지 않았으며 앱 연결·반복 재요청·실제 운영은 별도 미완료다.

## 2026-11-12 반복 요청과 실제 큐 연결 회차

서버 4daafd8bbb에서 반복 요청과 구간 이동 검증의 서로 다른 시험 10개가 통과했고, 최종 HTTP 재전송 검사 1개를 다시 통과했다. 이어 앱 큐와 격리 서버의 실제 HTTP 연결에서 4가지 편집, 응답 유실 후 동일 ID 재전송, 후속 부모 연결을 확인했다.

[서버시험별결과](../../handoffs/S15P31E109-573/backend/qa-retry-chain-20261112/result.json), [실제큐연결QA](../../handoffs/S15P31E109-573/backend/qa-local-review-e2e-20261112/README.md). V34/V35는 운영 미반영이며 영상 일치·실제 사용자 검증은 완료가 아니다.
