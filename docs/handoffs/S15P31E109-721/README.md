# 참여 신청의 대기·재시도·계정 확인

S15P31E109-721 · 앱 Epic267 / Story268 / 관련709 / sprint59372. 기존 완료된709 로컬 연결에 대한 후속 수정이다. 이전 account-690의 원본 선점이 정상 만료된 뒤 2026-11-13 00:27 KST 구CLI 선점·status 확인 후 `apps/participant-guide-preview/a-participation.js`를 수정했다. 합성 시험만 수행했으며 실제 참여자 등록·동의·운영 배포가 아니다.

대기 중 체크와 신청 버튼을 잠그고 재진입을 막는다. 실패 후에는 모든 항목이 선택된 경우만 다시 보낼 수 있다. 서버 응답을 받으면 계정을 다시 확인하고 동일 계정일 때 접수 안내를 표시한다. 응답 뒤 계정이 달라지거나 확인이 실패하면 신청 당시 계정에 접수됐을 수 있다고 안내하고 현재 계정을 확인해 다시 시작하도록 한다. 전송 성공을 취소하거나 기존 저장을 지웠다고 단정하지 않는다. 응답 유실 후 같은 요청 ID와 선택을 재사용한다. 수정 소스 SHA-256 `e5b359d0376ecedd832aa8b4bf38482e07177b1dfd01ccc33f5ab6a66e1c3a7f`; `node --check` 및 `git diff --check` 통과.

## 원본 수정 후 검증

모든 회차는 Windows Chrome, 탭 생성 후 `innerWidth=360`, `innerHeight=780` 실측이다. 계정·항목·서약은 합성이다. 실제 OAuth·개인 동의·운영 데이터를 사용하지 않았다.

1. **응답 유실과 미선택 차단:** 고정 서비스 `6983d33aac4dda20b2cda159b6ed3e99d8096295`, 일회용 PostgreSQL16.13·Spring, [프록시](loss-proxy.cjs). 요청 중 체크 항목 비활성; 서버201을 프록시가 5초 뒤503으로 전달한 후 체크 해제 시 신청 버튼 비활성. 재선택 후 동일 ID·선택으로 서버200, 계정 재확인 GET200과 접수 안내. [로그](loss-log.json). 서버DB 직접 행수는 조회하지 않았다. 프록시19311·Spring19312·PostgreSQL60272는 loopback 전용이며 회차 후 포트·소유 프로세스 종료를 확인했다.
2. **전송 뒤 계정 변경:** 새 일회용 DB와 [프록시](switch-proxy.cjs). A POST201의 응답을 10초 지연해 B로 전환하자 신청 당시 계정에 접수됐을 수 있다는 안내. B 재조회 서약0·A 재방문 서약1과 항목3개 확인. [로그](switch-log.json). 가짜 토큰을 dev-header에 매핑한 시험이다. 프록시19311·Spring19312·PostgreSQL59275는 loopback 전용이며 회차 후 포트·소유 프로세스 종료를 확인했다.
3. **전송 전 전환과 응답 후 인증 실패:** [메모리 fixture](auth-fixture.cjs)에서 A 항목 선택 후 B 전환·신청은 POST0과 계정 변경 안내. 이후 B 신청 POST1의 합성 성공 응답 뒤 토큰 갱신503은 접수 가능성을 남기는 안내와 다시 시작을 표시했다. [최종 로그](auth-log.json). 메모리 fixture는 DB 저장을 구현하지 않는다. 19314 서버는 종료됐다.

모든 탭 종료와 viewport 원복을 확인했다. 스크린샷 파일은 없다. 실제 OAuth·실기기·운영·모든 계정 전환 경합과 법적 효력은 검증하지 않았으며 현재 모집 문서·연락처·설문·지급·배포는 별도 미완료다. 이전 수정 전 재현과 임시 후보·실패는 [709 후속 기록](../S15P31E109-573-709-delay-followup/README.md)에 보존한다.

## 읽기와 재현

원본 `a-participation.js`의 문서·인증 로드 → 체크와 `submitting` 상태 → POST 전 계정 재확인 → 동일 ID 전송 → 응답 후 계정 재확인·불확실 안내 순으로 읽는다. 서버 멱등 검사는 `ParticipationApi.register`를 참고한다. 수정 전후 경계와 로그는 위 세 회차를 따른다.

1·2회차는 고정 서비스의 추적 파일을 새 임시 폴더에 `git archive`로 추출하고 기존 [LocalParticipationRun](../S15P31E109-709/LocalParticipationRun.java)을 테스트 디렉터리에 복사해 오프라인 Maven으로 실행한다. 별도 새 임시 DB를 각 회차마다 사용한다. `loss-proxy.cjs` 또는 `switch-proxy.cjs`를 실행해 `http://127.0.0.1:19311/a.html`에서 절차를 따른다. 2회차의 `/_account/b`와 `/_account/a`는 합성 계정만 전환한다. 3회차는 `auth-fixture.cjs`의 19314와 `/_account/b`, `/_refresh/fail`로 조건을 만든다. 프록시의 정적 파일 경로는 이 PC 작업트리로 고정돼 있어 다른 PC에서는 명시적으로 조정해야 한다. 어떠한 fixture도 운영 서버에 연결하지 않는다.
