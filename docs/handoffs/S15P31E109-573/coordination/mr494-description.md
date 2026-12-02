참여자가 라벨 결과를 카드 저장 없이 검수하고, 무수정 수락·수정 후 완료·불만족·재라벨 요청을 구분해 남기도록 구현했습니다. 예정된 100명 모집을 위한 준비이며 실제 참여자 만족도와 경제적 효과는 아직 측정하지 않았습니다.

관련 작업: S15P31E109-573 `[앱][백엔드]`, S15P31E109-574 `[앱][프론트]`. 변경 유형은 Spring/DB·제품/UI·QA·IR 근거입니다. 진행 중인 Draft이며 병합하지 않았습니다. 사용자 승인과 최종 백업·격리 복원 확인 후 08:03 운영 서버를 반영했습니다. 아래는 08:41 인수용 설명이며 원격 MR도 08:13 현재 상태로 갱신·재확인했습니다.

### 달라지는 동작

- 원본 판독과 검수 버전을 연결하고 수정·문제 구간·재라벨 요청과 후속 응답을 보존합니다. 미응답은 만족으로 세지 않으며 겹친 문제 구간은 검증된 원본 프레임의 합집합으로 계산합니다.
- 후기 및 영상·음성의 IR 활용 동의를 각각 선택·철회합니다. 만족 응답과 동의를 묶지 않으며 이전 문안의 동의를 새 문안의 유효 동의로 승격하지 않습니다.
- 이메일 가입·확인·암호 복구와 암호화된 발송함을 추가했습니다. 발송 설정이 없으면 사용할 수 있다고 표시하지 않습니다. 카카오·구글 경로는 유지합니다.
- 수정 입력란을 가리던 Android 키보드 배치를 고쳤고, 큰 글씨에서도 단계 이름을 읽을 수 있게 했습니다. 이름만 되돌려도 미확인 상태는 유지합니다. 웹 선택·펼침 상태를 보조기술용 속성에 반영했습니다. 샘플은 미리 준비한 결과라고 안내하고 직접 나누기를 자동 분석처럼 표시하지 않습니다. 카메라 권한을 반복 거부하면 설정으로 안내하고 복귀 시 갱신합니다. 홈에서 미완료 단계를 이어 볼 수 있으며 다른 영상을 시작하기 전에 교체 여부를 확인합니다.

### 확인한 범위

| 검증 | 결과와 조건 |
| --- | --- |
| app-service 전체 회귀 | e298db0241 고정본 240개, 실패·오류 0, 조건부 제외 12. 인증 33개 통과. 별도 백업·프레임 4개 및 합성 코호트 2개 통과 |
| 앱 | 764eec324c 타입 검사와 191개 시험 통과. 실제 Edge에서 검수·가입 복구·동의 및 접근성 상태 확인 |
| 합성 100개 검수·계정 | 로컬 PostgreSQL·로컬 메일 조건에서 통과. 운영 성능 또는 실제 100명 후기 아님 |
| Android | a37 키보드 수정·복원과 세 화면 크기, f2b308a4b6의 설치 후 초안 복원·글꼴 200%·이름 되돌리기·수동 준비를 API36 x86 에뮬레이터에서 확인. 675 안내 문구도 native 확인. a787 카메라 반복 거부·설정 복귀, 4b9 뒤로가기 이어하기·교체 취소·확인창 강제 종료 후 초안 복구 확인. 실기기 아님 |
| 운영 읽기 검증 | 초기 V20 검증 이후 별도 팀 변경으로 운영 V26 확인. 해당 tombstone 이력을 유지하고 검수 migration을 V27–33으로 배치하여 최종 app V33/auth V5 반영. 외부 health200, 이메일 비활성, 무인증401 확인 |

QA 항목별 Jira와 Git 색인은 S15P31E109-575의 [Draft MR !500](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/500)에서 정리 중입니다. 사전 시험 조건·기대 결과·실행 근거를 연결하고 기록 이관과 재시험을 구분합니다.

### 남은 의존성과 검토 사항

실제 운영 V26/V3에서 V33/V5로 반영했습니다. 기존 운영 V26 삭제 이력 마이그레이션과 충돌하지 않게 후보를 조정했고, Flyway 이력은 조작하지 않았습니다. 서비스 소스는 통합 92ca64635f에서 배포 e298db0241과 동일합니다. 실제 메일 발송 서비스, 카카오·구글 운영 로그인, 배포 서명, 개인 영상 판독, 물리 기기와 5060 참여자 검증은 미완료입니다. 운영 판독 상한 10회는 100명 모집 준비와 맞지 않지만 변경하지 않았습니다.

원가 자료는 공개 가격·토큰 기반 구성요소 추정·미측정을 구분합니다. 동일 사양 외주 견적, 청구서 기반 전체 원가, 구매자의 지불의사는 검증되지 않았습니다. 후기만으로 모델 정확도나 비용 절감 효과를 증명하지 않습니다.

검토할 질문: 검수 이력과 별도 활용 동의가 참여 안내와 일치하는가? 반영된 검수 API의 실제 로그인 사용자 흐름이 정상인가? 실제 발송·로그인·서명·판독 예산을 갖춘 배포 조건이 충족됐는가?

<details><summary>코드 읽기와 재현 근거</summary>

- [백엔드 코드 읽기 스냅샷](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/tools/code_reader/lessons/S15P31E109-573.json), [앱 코드 읽기 스냅샷](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/tools/code_reader/lessons/S15P31E109-574.json): 커밋·파일 해시·행 범위를 고정했습니다. 로컬 읽기 서버 경로는 `http://127.0.0.1:8768/read/S15P31E109-573` 및 `/read/S15P31E109-574`입니다.
- [이어서 작업할 상태](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-573/coordination/checkpoint.json)
- [DB 전체 회귀와 실패 이력](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-573/backend/event-integrity.md)
- [이메일 구현과 한계](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-573/auth/README.md)
- [Android 수정 전후 근거](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-573/coordination/native-qa/results-after-keyboard-fix.json)
- [초안 교체·강제 종료 재시험](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/92285eaa5c/docs/handoffs/S15P31E109-573/coordination/native-qa/draft-navigation-results.json)
- [권한 거부·설정 복귀 수정 후 시험](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/0f7acdb905/docs/handoffs/S15P31E109-573/coordination/native-qa/permission-after-fix.json)
- [앱 실제 조작 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-574/progress.md)
- [시장 자료와 비교 조건](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/feat/S15P31E109-573-review-ir-qa/docs/handoffs/S15P31E109-573/coordination/market/robotable_market_report_2026-11-11.md)

</details>
