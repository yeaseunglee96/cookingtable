# QA 사례 색인

기존 시험의 결과와 앞으로 실행할 계획을 시나리오 단위로 찾는 색인이다. Jira 작업의 상태와 시험 결과는 서로 다르다. 원본 기록을 지우거나 기존 구현 작업을 완료 처리하지 않는다.

2026-11-12 집 PC 재개 시 Jira 작업 상태를 별도 열로 확인했다. `완료`는 해당 Task의 범위에 대한 상태이며 모든 환경의 QA 통과를 뜻하지 않는다. 실제 시험 범위·결과·한계는 기존 열과 사례 본문을 따른다. QA 에픽은 [687](https://ssafy.atlassian.net/browse/S15P31E109-687), 점검 Story는 [688](https://ssafy.atlassian.net/browse/S15P31E109-688), 결함 Story는 [689](https://ssafy.atlassian.net/browse/S15P31E109-689)이다. [이번 주 스프린트와 조회 기록](jira-status-20261112-home.json).


| 사례 ID | Jira | 시나리오 | 시험 상태 | 근거 구분 | Jira 작업 상태 |
|---|---|---|---|---|---|
| QA-CONSENT-ACCOUNT-001 | [S15P31E109-720](https://ssafy.atlassian.net/browse/S15P31E109-720) | [동의 요청 중 계정 전환](cases/QA-CONSENT-ACCOUNT-001.md) | 합성 A→B 차단·같은 계정 갱신·재시도 확인 | Chrome360·앱301·타입, 실제 OAuth 미검증 | 완료 |
| QA-V41-EVALUATION-HTTP-001 | [S15P31E109-719](https://ssafy.atlassian.net/browse/S15P31E109-719) | [평가 영상 삭제와 학습 제외](cases/QA-V41-EVALUATION-HTTP-001.md) | V41 포함 격리 HTTP 회귀 확인 | 가짜 업로드·JUnit1, 실제 저장소·운영 미검증 | 완료 |
| QA-V41-PRESERVATION-001 | [S15P31E109-718](https://ssafy.atlassian.net/browse/S15P31E109-718) | [기존 동의와 평가 경계 보존](cases/QA-V41-PRESERVATION-001.md) | V40→V41 합성 행·정책 경계 확인 | 격리 DB·JUnit1, 실제 삭제·운영·IR 결합 미검증 | 완료 |
| QA-VOICE-STATUS-001 | [S15P31E109-717](https://ssafy.atlassian.net/browse/S15P31E109-717) | [목소리 상태 조회 오류 안내](cases/QA-VOICE-STATUS-001.md) | 합성 503·재시도200·401 재확인 | Chrome360×780 실측·관련 단위·타입, 실제 기기 미검증 | 완료 |
| QA-CONSENT-SETTINGS-001 | [S15P31E109-706](https://ssafy.atlassian.net/browse/S15P31E109-706) | [일반 설정의 선택·철회 복구](cases/QA-CONSENT-SETTINGS-001.md) | 일반 설정 UI→HTTP 철회·paper 요청0 통과 | 합성QA·모드별 재시작, 앱300개·타입 검사 | 완료 |
| QA-IR-CUTOFF-001 | [S15P31E109-707](https://ssafy.atlassian.net/browse/S15P31E109-707) | [관측 마감과 재요청 체인 귀속](cases/QA-IR-CUTOFF-001.md) | 격리 DB·HTTP 경계1개 통과 | 고정 두 제출, 관측마감1µs 전/동시/후; 후일 추가 영향 미측정 | 완료 |
| QA-CONSENT-BODY-001 | [S15P31E109-704](https://ssafy.atlassian.net/browse/S15P31E109-704) | [일반 동의 요청 본문 계약](cases/QA-CONSENT-BODY-001.md) | 계약400 수정·합성 웹/HTTP 통과 | 앱300·타입 검사, 선택UI·응답유실 재시도·직접HTTP철회 | 완료 |
| QA-IR-RETENTION-001 | [S15P31E109-705](https://ssafy.atlassian.net/browse/S15P31E109-705) | [영상 정리 표기 전후 IR 귀속](cases/QA-IR-RETENTION-001.md) | 격리 DB·HTTP 전후 비교1개 통과 | 같은 영상행 purged 상태만 변경, 실제 삭제/worker 미실행 | 완료 |
| QA-IR-ERROR-001 | [S15P31E109-703](https://ssafy.atlassian.net/browse/S15P31E109-703) | [IR 서버 오류 안내](cases/QA-IR-ERROR-001.md) | 수정 후 관련12개·타입 검사·합성 화면 통과 | 별도 IR Chrome390, HTTP500 전후·빈 결과·403/404 | 완료 |
| QA-IR-VIEWPORT-001 | [S15P31E109-702](https://ssafy.atlassian.net/browse/S15P31E109-702) | [IR 화면 너비와 정책 분류](cases/QA-IR-VIEWPORT-001.md) | 정의한 합성 화면 범위 통과 | 별도 IR Chrome277·360/CSS1.3, 실제 기기·OS글꼴 미검증 | 완료 |
| QA-ACCOUNT-RACE-001 | [S15P31E109-700](https://ssafy.atlassian.net/browse/S15P31E109-700) | [계정 전환 뒤 늦은 연결 응답과 저장](cases/QA-ACCOUNT-RACE-001.md) | 수정 후 합성 회귀·로컬 웹 확인 통과 | 11/12 어댑터9조건·앱299개·Chrome360 합성 인증 | 완료 |
| QA-NATIVE-001 | [S15P31E109-576](https://ssafy.atlassian.net/browse/S15P31E109-576) | [Android 단계 편집의 키보드 표시와 복원](cases/QA-NATIVE-001.md) | 실패 수정 후 제한 범위 재검증 | 기존 증거 이관, 새 실행 아님 | 해야 할 일 |
| QA-REVIEW-001 | [S15P31E109-589](https://ssafy.atlassian.net/browse/S15P31E109-589) | [검수 중복 요청과 응답 유실 복구](cases/QA-REVIEW-001.md) | 제한 범위 통과 | 기존 증거 + 11/12 낮 제한 범위 재시험 | 완료 |
| QA-FRAME-001 | [S15P31E109-590](https://ssafy.atlassian.net/browse/S15P31E109-590) | [불만족 구간 PTS 프레임 합집합](cases/QA-FRAME-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-CONSENT-001 | [S15P31E109-591](https://ssafy.atlassian.net/browse/S15P31E109-591) | [후기·영상 활용 동의와 정책 버전](cases/QA-CONSENT-001.md) | 종이 정책·합성 음성 서버 경로 제한 통과 | 11/12 실제 multipart·ffmpeg, 개인 클릭 이력 null/0 | 진행 중 |
| QA-AUTH-001 | [S15P31E109-592](https://ssafy.atlassian.net/browse/S15P31E109-592) | [이메일 가입 확인과 암호 복구](cases/QA-AUTH-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-REVIEW-UI-001 | [S15P31E109-593](https://ssafy.atlassian.net/browse/S15P31E109-593) | [검수 수락·수정·재라벨 요청](cases/QA-REVIEW-UI-001.md) | 로컬 접수·큐 재시도 통과 | 11/12 저녁 Chrome→격리 서버201·별도 큐 재시도 | 완료 |
| QA-A11Y-001 | [S15P31E109-594](https://ssafy.atlassian.net/browse/S15P31E109-594) | [검수 화면의 웹 접근성 상태](cases/QA-A11Y-001.md) | 실패 수정 후 재검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-HUMAN-001 | [S15P31E109-595](https://ssafy.atlassian.net/browse/S15P31E109-595) | [빠른 중복 조작과 문제 구간 입력](cases/QA-HUMAN-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-NATIVE-002 | [S15P31E109-596](https://ssafy.atlassian.net/browse/S15P31E109-596) | [오프라인 비샘플 초안 강제 종료 복구](cases/QA-NATIVE-002.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-VIEWPORT-001 | [S15P31E109-597](https://ssafy.atlassian.net/browse/S15P31E109-597) | [검수 화면 크기 변경과 의견 유지](cases/QA-VIEWPORT-001.md) | 사용자 지정 Chrome 범위 통과 | 11/12 22시 고정 앱·네 크기·의견 유지·화면6장 | 완료 |
| QA-COST-001 | [S15P31E109-598](https://ssafy.atlassian.net/browse/S15P31E109-598) | [운영 판독 비용과 외부 가격 비교 조건](cases/QA-COST-001.md) | 비교 미실행 | 기존 증거 이관, 새 실행 아님 | 해야 할 일 |
| QA-OWNER-001 | [S15P31E109-599](https://ssafy.atlassian.net/browse/S15P31E109-599) | [늦은 영상 식별과 판독 소유권](cases/QA-OWNER-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-COHORT-001 | [S15P31E109-600](https://ssafy.atlassian.net/browse/S15P31E109-600) | [동질 모델 코호트의 분모와 미측정 값](cases/QA-COHORT-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-CAPACITY-001 | [S15P31E109-601](https://ssafy.atlassian.net/browse/S15P31E109-601) | [합성 100계정 검수 중복 방지](cases/QA-CAPACITY-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-NATIVE-003 | [S15P31E109-602](https://ssafy.atlassian.net/browse/S15P31E109-602) | [Android 큰 글씨의 단계 이름](cases/QA-NATIVE-003.md) | 실패 수정 후 제한 범위 재검증 | 기존 증거와 계획 이관 | 완료 |
| QA-INTEGRITY-001 | [S15P31E109-603](https://ssafy.atlassian.net/browse/S15P31E109-603) | [검수 수락·수정 이력 무결성](cases/QA-INTEGRITY-001.md) | 실패 수정 후 제한 범위 재검증 | 기존 증거 + 11/12 낮 제한 범위 재시험 | 완료 |
| QA-SUITE-001 | [S15P31E109-605](https://ssafy.atlassian.net/browse/S15P31E109-605) | [고정 app-service 전체 회귀와 건너뜀](cases/QA-SUITE-001.md) | 실패 후 수정·전체 통과, 8개 제외 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-NOVICE-001 | [S15P31E109-604](https://ssafy.atlassian.net/browse/S15P31E109-604) | [독립 초보자 모델의 첫 사용 관찰](cases/QA-NOVICE-001.md) | AI 관찰 · 요청 조건 일부 미확인 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-CONTENT-001 | [S15P31E109-606](https://ssafy.atlassian.net/browse/S15P31E109-606) | [입력하지 않은 요리 정보의 공유 글 단정](cases/QA-CONTENT-001.md) | 제한 범위 검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-SHORT-001 | [S15P31E109-607](https://ssafy.atlassian.net/browse/S15P31E109-607) | [숏폼의 원본 소리와 화면 맞춤](cases/QA-SHORT-001.md) | 제한 범위 검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-PAYOUT-001 | [S15P31E109-608](https://ssafy.atlassian.net/browse/S15P31E109-608) | [가상 지급 응답 유실과 원장 조회](cases/QA-PAYOUT-001.md) | 제한 범위 검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-MANUAL-001 | [S15P31E109-609](https://ssafy.atlassian.net/browse/S15P31E109-609) | [오프라인 수동 분할 안내](cases/QA-MANUAL-001.md) | 웹 앞·중간 연속 관측 · Android 원조건 미완료 | 기존 Android + 11/12 Chrome360 합성31초 영상 | 해야 할 일 |
| QA-UNDO-001 | [S15P31E109-610](https://ssafy.atlassian.net/browse/S15P31E109-610) | [단계 이름 되돌리기](cases/QA-UNDO-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-FILE-001 | [S15P31E109-611](https://ssafy.atlassian.net/browse/S15P31E109-611) | [잘못된 영상 파일 선택 안내](cases/QA-FILE-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-MANUAL-002 | [S15P31E109-612](https://ssafy.atlassian.net/browse/S15P31E109-612) | [오프라인 수동 분할과 기기 저장](cases/QA-MANUAL-002.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-DELETE-001 | [S15P31E109-613](https://ssafy.atlassian.net/browse/S15P31E109-613) | [기기 기록 삭제 취소와 확정](cases/QA-DELETE-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-PERMISSION-001 | [S15P31E109-614](https://ssafy.atlassian.net/browse/S15P31E109-614) | [카메라·마이크 권한 거절 복구](cases/QA-PERMISSION-001.md) | 실패 수정 후 제한 범위 재검증 | 기존 실행 결과 이관 | 완료 |
| QA-JAR-001 | [S15P31E109-615](https://ssafy.atlassian.net/browse/S15P31E109-615) | [배포 후보 JAR의 격리 기동](cases/QA-JAR-001.md) | 격리 기동 · 별도 운영 공개 확인 | 회차별 기존 증거 이관 | 완료 |
| QA-BACKUP-001 | [S15P31E109-616](https://ssafy.atlassian.net/browse/S15P31E109-616) | [검수 DB 격리 업그레이드와 복구](cases/QA-BACKUP-001.md) | 격리 복구 · 별도 운영 백업 복원 | 회차별 기존 증거 이관 | 완료 |
| QA-APK-001 | [S15P31E109-617](https://ssafy.atlassian.net/browse/S15P31E109-617) | [ARM64 APK 16KB 정적 호환성](cases/QA-APK-001.md) | 정적 검사 통과 · 실기기 미검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-PROD-AUTH-001 | [S15P31E109-618](https://ssafy.atlassian.net/browse/S15P31E109-618) | [운영 인증 DB 읽기 전용 버전·권한 관측](cases/QA-PROD-AUTH-001.md) | 과거 권한 관측 · 별도 운영 공개 확인 | 회차별 기존 증거 이관 | 완료 |
| QA-REWARD-JWT-001 | [S15P31E109-619](https://ssafy.atlassian.net/browse/S15P31E109-619) | [서명 사용자 JWT와 가상 지급](cases/QA-REWARD-JWT-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-ACCOUNT-001 | [S15P31E109-620](https://ssafy.atlassian.net/browse/S15P31E109-620) | [두 계정 기록 권한과 탈퇴](cases/QA-ACCOUNT-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-REWARD-FAULT-001 | [S15P31E109-621](https://ssafy.atlassian.net/browse/S15P31E109-621) | [가상 출금 장애 롤백과 재시도](cases/QA-REWARD-FAULT-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-UPLOAD-001 | [S15P31E109-572](https://ssafy.atlassian.net/browse/S15P31E109-572) | [업로드 수집과 관리자 화면](cases/QA-UPLOAD-001.md) | 격리 부분 실행 · 운영 미검증 | 기존 작업 재사용, 별도 실행 | 완료 |
| QA-DRAFT-NAV-001 | [S15P31E109-622](https://ssafy.atlassian.net/browse/S15P31E109-622) | [뒤로가기와 새 영상 진입 시 수정 초안](cases/QA-DRAFT-NAV-001.md) | 웹 실패 수정 후 재검증 · Android 기본 경로 관찰 | 기존 시험·계획 이관 | 완료 |
| QA-ADMIN-KEYBOARD-001 | [S15P31E109-623](https://ssafy.atlassian.net/browse/S15P31E109-623) | [관리자 대화상자 키보드 이동](cases/QA-ADMIN-KEYBOARD-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-ADMIN-PROXY-001 | [S15P31E109-624](https://ssafy.atlassian.net/browse/S15P31E109-624) | [로컬 관리자 프록시 허용 범위](cases/QA-ADMIN-PROXY-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-AUTH-CAPACITY-001 | [S15P31E109-625](https://ssafy.atlassian.net/browse/S15P31E109-625) | [공유 주소의 합성 100계정 가입](cases/QA-AUTH-CAPACITY-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-RECORD-SYNC-001 | [S15P31E109-626](https://ssafy.atlassian.net/browse/S15P31E109-626) | [재로그인 뒤 기존 기록 동기화](cases/QA-RECORD-SYNC-001.md) | 실패 수정 후 제한 범위 재검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-RANK-001 | [S15P31E109-627](https://ssafy.atlassian.net/browse/S15P31E109-627) | [기록장과 주간 순위의 기준 일치](cases/QA-RANK-001.md) | 기존 관찰 후 제한 범위 재검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-ONBOARD-001 | [S15P31E109-628](https://ssafy.atlassian.net/browse/S15P31E109-628) | [첫 시작 버튼의 화면 전환](cases/QA-ONBOARD-001.md) | 기존 관찰 후 제한 범위 재검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-SEARCH-001 | [S15P31E109-629](https://ssafy.atlassian.net/browse/S15P31E109-629) | [긴 검색과 필터 빈 상태](cases/QA-SEARCH-001.md) | 기존 관찰 후 제한 범위 재검증 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-ROLE-001 | [S15P31E109-630](https://ssafy.atlassian.net/browse/S15P31E109-630) | [검수 전용 비소유 DB 역할](cases/QA-ROLE-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-EXPORT-001 | [S15P31E109-631](https://ssafy.atlassian.net/browse/S15P31E109-631) | [관리자 검수 내보내기의 가명과 범위](cases/QA-EXPORT-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-API-ERROR-001 | [S15P31E109-632](https://ssafy.atlassian.net/browse/S15P31E109-632) | [잘못된 구간과 이벤트 참조 거절](cases/QA-API-ERROR-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-CAPTION-001 | [S15P31E109-633](https://ssafy.atlassian.net/browse/S15P31E109-633) | [숏폼 자막의 촬영 길이와 확인 정보](cases/QA-CAPTION-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-RECORD-RESPONSE-001 | [S15P31E109-634](https://ssafy.atlassian.net/browse/S15P31E109-634) | [기록 수정 응답 유실과 재시도](cases/QA-RECORD-RESPONSE-001.md) | 제한 범위 통과 | 기존 증거 이관, 새 실행 아님 | 완료 |
| QA-VOICE-001 | [S15P31E109-636](https://ssafy.atlassian.net/browse/S15P31E109-636) | [목소리 등록의 취소와 오류 안내](cases/QA-VOICE-001.md) | 격리 부분 관찰 · OS 선택기 후속 중단 | 기존 실행 이관 | 해야 할 일 |
| QA-ERROR-REPORT-001 | [S15P31E109-635](https://ssafy.atlassian.net/browse/S15P31E109-635) | [오류 보고 중복과 관리자 접근](cases/QA-ERROR-REPORT-001.md) | 격리 시험 통과 · 전체 범위 미검증 | 새 격리 시험 및 계획 | 완료 |
| QA-DEVICE-FOLD-001 | [S15P31E109-637](https://ssafy.atlassian.net/browse/S15P31E109-637) | [실제 폴더블 접힘과 입력 보존](cases/QA-DEVICE-FOLD-001.md) | 계획 · 미실행 | 기능 조사 기반 계획 | 해야 할 일 |
| QA-DEVICE-IOS-001 | [S15P31E109-638](https://ssafy.atlassian.net/browse/S15P31E109-638) | [iPhone Safari 검수 화면과 입력 보존](cases/QA-DEVICE-IOS-001.md) | 계획 · 미실행 | 기능 조사 기반 계획 | 해야 할 일 |
| QA-UPLOAD-LIMIT-001 | [S15P31E109-640](https://ssafy.atlassian.net/browse/S15P31E109-640) | [최근 조회 범위 밖 업로드의 누락 오표시](cases/QA-UPLOAD-LIMIT-001.md) | 수정 후 격리 재검증 · 운영 미검증 | 실패와 별도 재검증 이관 | 완료 |
| QA-UPLOAD-TIME-001 | [S15P31E109-641](https://ssafy.atlassian.net/browse/S15P31E109-641) | [수집 시각 오류의 실시간 오표시](cases/QA-UPLOAD-TIME-001.md) | 수정 후 격리 재검증 · 운영 미검증 | 실패와 별도 재검증 이관 | 완료 |

[사례 상세](cases/QA-NATIVE-001.md) · [작성 규칙](README.md) · [추적 체계 작업](https://ssafy.atlassian.net/browse/S15P31E109-575)

## 2026-11-12 낮 후속 근거

- [모집 기준 V36 및 기존 이력 이행](../handoffs/S15P31E109-591/qa-recruitment-consent-20261112/README.md): 앱 추가 동의 제거, 기존 정책·이력 보존.
- [평가 영상 서버·앱 경계](../handoffs/S15P31E109-591/qa-evaluation-media-20261112/README.md): 서버 `13732b46ea`와 앱 `b50945a24d` 게시, 앱 231건·타입 검사 통과. 단계 출처 재조회와 지연 저장 복구를 검증했다. 설정의 평가 기록 학습 동의·전송 및 복원 후 목적 표시가 추가 발견되어 보강 중이며 전체 완료가 아니다. Jira591 댓글326555.
- [평가 영상 격리 화면 QA](../handoffs/S15P31E109-574/qa-evaluation-ui-20261112/README.md): 고정 스냅샷에서 실패·취소 재전송, 상태 확인, 저장 재확인·계정 불일치 안내 및 360px/CSS 130% 확인. 최신 앱 전체 소스 조합과 실기기는 미검증이다. Jira574 댓글326505.
- [참고 APK 두 빌드](../handoffs/S15P31E109-574/qa-apk-build-20261112/README.md): 소스·자산·서명·정렬 검증, 최신 모집 후보와 실기기 검증은 아님. Jira574 댓글326380.
- [통합 MR 정리](../handoffs/S15P31E109-573/coordination/mr-cleanup-20261112/README.md): !500 원본 변경62파일 인수 후 병합 없이 닫음. 원본 브랜치와 후속 증거 보존, QA 전체 완료가 아님.
- [IR 모집 집계 감사](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/128f5ed69b5555b0e517023b3dffc395d289b899/docs/handoffs/S15P31E109-679/cohort-audit-20261112.md): 별도 !518의 캠페인 혼합·분모·귀속 한계, 후속 구현 전 감사. 실제 모집 성과나 시험 통과 아님.

## 2026-11-12 14:40 후속 검증

- [모집 앱 신규 학습 차단·철회](../handoffs/S15P31E109-591/qa-recruitment-mode-20261112/README.md): ebd1f6ce03, 앱240건·타입 검사·소스200파일·격리 웹9시나리오. 이전 delivery 없는 평가 철회 결함을 수정했으며 과거 실패 기록은 보존한다. Jira591 댓글326828·574 댓글326829. 실기기·운영 전체 조합은 미검증.
- [IR 재라벨 체인](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/2153aa63ba3a4d37591a42b098e88c9e41758e93/docs/handoffs/S15P31E109-679/qa-relabel-chain-20261112.md): 별도 !518, 반복 결과·소유권·다중 제출·삭제 경계 합성 시험. 최종 IR1개 통과, 직접/체인 합산 금지. Jira679 댓글326854. 관리자 실화면은 CUA URL 판별 오류로 미검증.

## 2026-11-12 15시 게시 근거

- [ARM64 모집 QA 후보](../handoffs/S15P31E109-574/qa-apk-ebd1-20261112/README.md): ebd1 고정 입력/서명/정렬 검증. 실기기·운영 호환성 미검증. Jira574 댓글326938.
- [저장 순서 보호](../handoffs/S15P31E109-591/qa-storage-barrier-20261112.md): 82efe 첫 마디, 앱244/장벽4/typecheck. 화면 복구는 후속 구현이며 APK 미포함. Jira591 댓글326939.
- [IR 최신 웹 빌드](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/157a43aac859c542cc515dc1ced27acd172fedd8/docs/handoffs/S15P31E109-679/qa-admin-web-build-20261112/README.md): 입력194/자산26/맵6 검증. 실제 UI·인증·큰 글씨 미검증. Jira679 댓글326973.

## 2026-11-12 15시 40분 후속 근거

- [서버 선택 UUID 제출 계약](../handoffs/S15P31E109-591/qa-reward-idempotency-20261112/README.md): fb72ca45ab, 전용·모집·동시성19개 통과. 동일 키 복구와 소유권·캠페인 경계 검증. 운영 지원으로 가정하지 않는다. Jira591 댓글327045.
- [앱 기한·늦은 저장 보호](../handoffs/S15P31E109-591/qa-reward-bounded-20261112.md): f86a2eb54, 앱264/typecheck, 화면 로직12개 모사. 실제 React 화면·실기기 미검증이며 v1 연동은 후속 구현 중이다. Jira591 댓글327063.
- [추가 서버 회귀](../handoffs/S15P31E109-591/qa-reward-idempotency-20261112/extra-regression-20261112/README.md): 63d432a912, 기존 리워드14개·평가영상1개 통과. 격리 DB와 가짜 HTTP를 사용했고 운영·실제 지급·실기기 미검증이다. Jira591 댓글327093, MR494 댓글3055998.


## 2026-11-12 17시 이후 검증과 정책 전환

- [제출 v2 실제 앱 어댑터 HTTP](../handoffs/S15P31E109-591/qa-reward-binding-http-20261112/README.md): 고정 요청·수정 버전 및 동일 키 재조회. loopback·가짜 인증 범위, 운영 미검증. Jira591 댓글327244.
- [마스터 사진 보존과 V35~V38 재번호](../handoffs/S15P31E109-591/qa-migration-renumber-20261112/README.md): 격리 시험4개, SQL 내용 불변·버전 중복 없음. 옛 번호 적용 DB 자동 호환 미검증. Jira591 댓글327476.
- [접근성 이름과 모집 기준](../handoffs/S15P31E109-574/qa-accessibility-g1-20261112/README.md): 앱283개·타입 검사, 장식 아이콘과 상태 이름 분리. 실제 TalkBack 미검증. Jira574 댓글327525.
- [IR 상세·실제 클라이언트 HTTP·모바일 브라우저](https://lab.ssafy.com/s15-final/S15P31E109/-/tree/c80797c59be705ebac10dbdfdf66ef359e56e33d/docs/handoffs/S15P31E109-679/qa-ir-detail-ui-20261112): 별도 !518, 앱217개/typecheck 및 격리서버 HTTP, Chrome360×780 합성 화면과 가로 넘침 없음. 130% 확대 키 입력 실패로 미검증. 실제 OAuth·TalkBack·기기·운영 미검증. Jira679 댓글327557.

사용자 최신 지시로 이 PC의 APK 빌드는 중단한다. 남은 QA는 휴대폰 비율의 브라우저로 수행하며 실제 기기 시험과 구분한다. 17:08 종이 동의 공지에 따른 명시 테스트 모집 예외는 별도 구현 중이고 위 과거 시험을 새 정책 검증으로 간주하지 않는다.


## 2026-11-12 퇴근 인수의 종이 모집 정책

- [서버 종이 모집과 보관](../handoffs/S15P31E109-591/qa-paper-recruitment-20261112/README.md): 91e43c5f64, 격리4개 회귀. 일반 기본off·개인이력보존·과거사본/영상 보호·명시삭제 유지. Jira591327666.
- [테스트 앱 동의 UI와 정책 확인](../handoffs/S15P31E109-574/qa-paper-recruitment-20261112/README.md): a30dd016aa, 앱289/typecheck/360x780합성Chrome. Metro이전번들실패와캐시초기화 재검증 보존. Jira574327681.
- [목소리 종이 근거](../handoffs/S15P31E109-591/qa-paper-voice-20261112/README.md): d34e464cba, V40기존이력보존·MockMvc multipart·합성변환1개. 실제음성·ffmpeg·네트워크·기기 미검증.

전체 종료·재개 방법과 남은 QA는 [퇴근 인수](../handoffs/S15P31E109-573/coordination/README.md)의 최신 절을 따른다.

2026-11-12 후속 상태: 추적 체계 Task **575 완료**(54개 사례 연결·작성 규칙·로컬 근거 링크 확인). 미완료 사례를 완료로 바꾼 뜻은 아니다. 572는 기존 완료를 유지하고 누락됐던 이번 주 스프린트59372에 배정했다.
