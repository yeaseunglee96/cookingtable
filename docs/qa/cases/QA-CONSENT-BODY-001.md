# QA-CONSENT-BODY-001 · 일반 동의 요청 본문 계약

[Jira S15P31E109-704](https://ssafy.atlassian.net/browse/S15P31E109-704) · QA Epic687 / 결함Story689 / 이번 주 스프린트59372. **요청 계약 결함 수정·한정 검증 완료**. 기존591 전체는 진행 중이다.

## 문제·수정

일반 `/usage-consent`가 URL뿐 아니라 본문에도 `purpose`를 보내 엄격한 서버 입력 검증에서400으로 거절됐다. 서버 검증을 완화하지 않고 앱이 `client_event_id`, `state`, `policy_version`만 전송하도록 수정했다. 같은 선택의 재시도 ID는 유지한다.

## 절차·환경·결과

Windows Chrome360×780 / 실제 일반Expo웹 / Temurin21.0.10 / 일회용 PostgreSQL16.13 V40 / 실제 로컬Spring HTTP. 앱 paper mode=0, 서버paper flag기본false이며 모든 계정·선택·이벤트는 명시적 합성 QA다.

후기 선택의 서버201을 프록시가503으로 바꾼 후 화면에서 재확인하면 같은ID/body로200을 받았다. 영상 미동의는201이고 GET의 후기granted seq1·영상withdrawn seq1은 독립적이며 paper effective가 없다. 이후 후기 철회는 **화면이 아닌 직접 HTTP**로201→동일ID200 duplicate=true를 확인했다. 최종 앱300/300·타입 검사 통과.

[실패 이력·실행 환경·화면·합성 로그·소스 해시](../../handoffs/S15P31E109-704/README.md), 구현·증거 `786af6d16d` 및LFS2개 push 완료. 최초fixture origin403·기존합성브라우저상태404·실제계약400·새helper가 빠진시험mock 실패를 구분해 보존했다.

## 남은 범위

실제 참여자 동의·철회, 기존 종이 unknown의 변환, 실제OAuth·기기·운영복구·기존자료보존/삭제를 검증하지 않았다. 일반설정의 변경/철회 진입 누락은 별도706으로 확인 중이며 이 Task의 계약 수정 결과로 UI 철회 완료를 주장하지 않는다.
