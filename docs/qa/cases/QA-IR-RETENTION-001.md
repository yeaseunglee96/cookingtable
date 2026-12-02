# QA-IR-RETENTION-001 · 영상 정리 표기 전후 IR 귀속

[Jira S15P31E109-705](https://ssafy.atlassian.net/browse/S15P31E109-705) · QA Epic687 / 점검Story688 / 스프린트59372. **한정 합성 점검 완료**, Jira2026-11-12 20:17 KST 완료. 기본 영구보존 정책이나 실제 영상 자료는 변경하지 않았다.

## 절차·환경

별도 IR `b40b1c579a`의 app-service Git archive와 합성 시험을 Windows Temurin21.0.11·임시 embedded PostgreSQL16.13·루프백 HTTP로 실행했다. 같은 사용자·모집·제출·판독·검수 사건·수정본을 두고 summary/detail을 조회한 후 격리DB `record_video.purged_at`·`purge_reason`만 바꾸고 같은 기간/관측 마감으로 다시 조회했다.

## 결과·근거

시험1개 통과, 실패/오류/건너뜀0. 전체15.435초는 영상 처리 지연시간이 아니다. 두 조회에서 제출1·유일판독연결1·유일체인1·체인사건1·상세세션/수정본 각1, 원행 보존과 HTTP200/no-store를 확인했다. 지급·응답률·비용null, 출처unknown, 영상일치unverified를 그대로 유지했다.

[절차·합성 시험·결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/fca7c594cb/docs/handoffs/S15P31E109-679/qa-ir-video-retention-pair-20261112/README.md). 별도 IR 증거 `fca7c594cb` push, Draft MR !518 유지. 통합 브랜치로 병합하지 않았다.

## 미검증

실제 영상 바이트·삭제·retention 작업기·export·기록/계정 삭제·운영·실제 사람 평가나 지급을 검증하지 않았다. 이 시험의 해시는 예시이며 영상 바이트 동일성이나 실제 모델 입력을 증명하지 않는다. 679 전체 완료나 운영 정리 안전성의 보장이 아니다.
