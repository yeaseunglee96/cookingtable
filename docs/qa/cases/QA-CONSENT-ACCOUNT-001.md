# QA-CONSENT-ACCOUNT-001 · 동의 요청 중 계정 전환

[Jira 720](https://ssafy.atlassian.net/browse/S15P31E109-720)의 합성 QA 범위 완료. 수정 전 A 요청의 401 뒤 B 토큰으로 갱신되며 동의가 B에 재전송됐다. 수정 후 A→B는 B POST0, 같은 iss/sub의 A1→A2 갱신은 401→201, 응답 유실은 동일 이벤트 ID로 재시도200을 확인했다.

Chrome 실측 360×780·루프백 메모리 fixture·합성 계정. 앱 301개 시험과 타입 검사가 통과했다. [절차·환경·수정 전후 로그](../../handoffs/S15P31E109-720-consent-account/README.md), 커밋 `74d1b81064`. 실제 개인 동의·OAuth·운영·실기기는 미검증이며 [591](QA-CONSENT-001.md) 전체 완료가 아니다.
