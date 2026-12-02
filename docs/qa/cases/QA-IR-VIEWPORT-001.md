# QA-IR-VIEWPORT-001 · IR 화면 너비와 정책 분류

[Jira S15P31E109-702](https://ssafy.atlassian.net/browse/S15P31E109-702) · QA Epic687 / 점검Story688 / 이번 주 스프린트59372. **정의한 합성 화면 점검 완료**, Jira 2026-11-12 20:07 KST 완료. 구현679 전체는 진행 중이다.

## 절차·환경·결과

별도 IR 브랜치의 앱/API 구현 `dfb3bbb8c6`, 인수 `ac6a2a5ee3`의 오프라인 웹 출력과 루프백 합성 API를 Chrome에서 사용했다. 종이 모집 true/false/구버전 unknown 표시 및 radio 접근성 이름은 기존 19시 근거에 있다. 실제 개인 확인·현재 정책 활성·온라인 서약을 추정하지 않는다.

277×600 CSS viewport에서 모집 선택→요약 조회→상세 펼침을 관측했다. 문서 clientWidth/scrollWidth277/277, 합성 표시 요소 가로 넘침0이다. 별도360×780에서 임시 CSS zoom1.3을 적용했을 때360/360·넘침0과 설명 줄바꿈을 관측했다. 새 코드 변경은 없고 화면/서버를 종료하며 임시 설정을 복원했다.

[새 관측·온라인 서약과 분모 경계](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/76c91a2dab/docs/handoffs/S15P31E109-679/qa-online-pledge-ir-20261112-home/README.md), [기존 정책 표시·접근성 이름·핀치 관측](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ac6a2a5ee3/docs/handoffs/S15P31E109-679/qa-alignment-20261112-home/README.md). 별도 IR `76c91a2dab` push 및 Draft MR !518에 보존했다. 통합으로 병합하지 않았다.

## 한계

CSS zoom은 Chrome 메뉴 확대·OS 글꼴·TalkBack이 아니다. 이전130%핀치에서는 오른쪽이 보이는 영역 밖에 나갔으며 이 결과를 확대 접근성 합격으로 일반화하지 않는다. 실제 관리자 인증·운영 API·실기기·모든 긴 입력은 미검증이다. 현재 등록자·선정자·설문 응답 분모는 미구현이며 제출 코호트로 역산하지 않는다. 기존 종이 unknown과 새 온라인 서약 제안은 별도다.
