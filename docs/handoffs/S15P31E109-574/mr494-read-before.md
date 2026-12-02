# MR !494 읽기 전 보존

2026-11-11 KST 기존 Chrome 로그인 상태에서 읽기 전용 확인. 원격: https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/494

제목: `Draft: S15P31E109-573: APK 검수 이력과 IR 측정 근거를 준비한다`
상태: Open / Draft. 본문은 20:31 KST에 수정된 것으로 표시됐다.

## 보이는 본문 원문

진행 중: S15P31E109-573/574. 카드 저장 없이 명시 수락·수정·문제 구간·재라벨 요청을 남기고, 영상/판독 버전별 분모와 재시도·복구를 검증한다. 격리 PostgreSQL HTTP 및 합성 UI 증거이며 운영 V20은 미배포, 실제 사용자 만족도·최신 APK 설치는 미검증이다. IR 비용은 공개 견적 참고·기록 토큰 단가환산·미측정 완전원가를 구분한다. 읽기 순서와 재개 기록: docs/handoffs/S15P31E109-573/coordination/README.md 및 tools/code_reader/lessons/S15P31E109-573.json, S15P31E109-574.json. 병합/배포/Task 종료 없음.

이슈 키들은 원 화면에서 Jira 링크다. 본문 표면에 자동 종료 명령은 없었고 GitLab 위젯은 두 이슈를 `Mentions issues`로 표시했다. 자동 종료 설정 전체에 대한 API 검증은 아니다. 읽을 당시 Draft로 merge blocked, source는 master보다 28 commits 뒤라고 표시됐다. 원격 설정을 바꾸지 않았다. 표기된 운영 V20·최신 APK 등은 본문 작성 당시의 문장이며 현재 상태의 재검증 결과가 아니다.

## 23:30 설명 갱신 후 확인

사용자 범위로 준비된 `docs/handoffs/S15P31E109-573/coordination/mr494-description.md`의 내용을 기존 Chrome 로그인으로 MR 설명에 반영했다. 저장 직후 원격 페이지에서 제목은 위와 같은 한국어 Draft, 상태는 Open, reviewer는 None이었다. 본문 제목·표·검토 질문이 렌더링됐고 접는 근거 목록을 열어 링크들이 표시되는 것을 확인했다. GitLab 위젯은 두 Jira 작업을 `Mentions issues`로 표시했고 본문에 자동 종료 지시가 보이지 않았다. 승인·병합·작업 종료·담당자 변경은 수행하지 않았다. 화면 이미지는 CUA 결과로 확인했으나 파일 경로가 제공되지 않아 PNG로 보존하지 못했다. 원격 링크 각 대상의 존재 여부는 이 확인에 포함하지 않는다.

## 00:27 최신 설명 재갱신

원격 기존 설명과 573 소유 `coordination/mr494-description.md`를 대조해 변경된 정책 재확인·큰 글씨/이름 되돌리기/수동 준비, f2b 대 675 검증 범위, app/auth DB 읽기 상태 및 QA Draft MR !500 연결을 반영했다. 저장 후 제목·Open/Draft와 표 렌더링을 확인했고 GitLab 위젯은 573·574·575를 `Mentions issues`로 표시했다. 본문 종료 지시는 보이지 않았고 승인·병합·리뷰어 변경은 없었다. 스크린샷은 도구 출력으로 확인했으나 PNG 파일로 보존하지 못했다.
