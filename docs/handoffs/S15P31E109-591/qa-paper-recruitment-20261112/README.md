# 종이 동의 테스트 모집 정책

새 `paper_test` 모집과 서버 명시 설정 `app.paper-test.enabled=true`가 함께 활성이고, 해당 모집이 현재 리워드에서 선택되는 열려 있는 모집일 때만 종이 모집 정책을 사용한다. V39 기본값과 서버 기본값은 모두 false다. 모집은 `recruitment_only` 그대로이며 종료는 2026-11-18 23:59:59 KST 이내다. 기존 모집을 이 정책으로 변경하지 않고, 실제 모집 생성이나 운영 설정은 이 작업에서 하지 않았다.

가입 전 `GET /rewards/paper-test-policy?campaign_id=...`는 활성 여부·모집 ID·종료 시각·정책상 동의 유효·`paper_recruitment` 근거·무기한 보관·학습 내보내기 제외를 제공한다. 개인 종이 제출 확인은 `unknown`이다. 사용 동의 조회의 `state`와 `last_event`는 실제 이력을 그대로 반환하고, 명시된 활성 모집에서만 별도 `effective` 정책 값을 표시한다. 개인 클릭 동의 이벤트나 학습 동의를 만들지 않고 평가 기록은 계속 학습 내보내기에서 제외한다. 리워드 `G1_recruitment_basis`는 기존 모집 기준 그대로 통과하며 지급식은 바꾸지 않았다.

공개 정책 조회와 사용 동의 응답은 `services/app-service/openapi.yaml`에 명시했다. 테스트 서버를 별도로 구성할 때만 flag를 켜고 관리자 새 모집 생성에서 `paper_test:true`, `consent_basis:recruitment_only`, 평가 만료일 null 및 기간 제한을 명시한다. 테스트 빌드는 정확한 모집 ID와 서버 응답 전체를 확인하며, 서버 미지원·오류·기간 종료 시 테스트 정책을 확인할 수 없다고 처리한다. 일반 빌드와 서버 기본값은 false다. 이 설명은 실제 서버 설정이나 모집 생성의 실행 기록이 아니다.

등록된 테스트 평가 영상은 설정을 끄거나 모집이 종료된 뒤에도 만료·30일·철회·직접 취소·교체 및 기존 정리 큐로 삭제하지 않는다. 과거 candidate_video 서버 사본도 같은 모집 기록과 연결되면 철회·30일 자동 삭제에서 보호한다. 다만 사용자의 명시 기록·계정 삭제는 기존대로 우선한다. 미등록 실패 업로드는 기존 취소 큐로 정리하고, 등록됐으나 오래 미완료인 업로드는 기존 확인 후 폐기 절차를 유지한다. 보호 대상이 이미 정리 큐에 있으면 큐 행이 남아 순회 때마다 건너뛴다. 큐는 전체를 순회하므로 다른 항목을 막지는 않지만 반복 조회가 남는다.

2026-11-12 17:32 KST까지 로컬 임베디드 PostgreSQL·가짜 영상 서비스로 전용 1개, 기존 사용 동의 1개, 평가 영상 1개, 모집 리워드 1개가 모두 통과했다. [결과 XML](results.xml)은 시험명과 시간만 남겼고 파싱을 확인했다. 전용 시험은 공개 정책·기존 동의 이력·학습 제외·G1·미등록 정리·직접 취소·교체·기존 큐·30일 경과 서버 사본 보존 및 기록 삭제를 확인한다. 일반 모집과 기존 동의·영상 회귀도 함께 실행했다.

```powershell
$env:JAVA_HOME='C:/Users/SSAFY/tools/jdk-17.0.19+10'
$env:Path="$env:JAVA_HOME/bin;$env:Path"
$env:MAVEN_OPTS='-XX:ActiveProcessorCount=2 -Xmx768m'
$env:JAVA_TOOL_OPTIONS='-XX:ActiveProcessorCount=2 -Xmx768m'
Set-Location services/app-service
./mvnw.cmd -q '-Dtest=PaperTestRecruitmentIntegrationTest,UsageConsentIntegrationTest,EvaluationMediaIntegrationTest,RecruitmentRewardIntegrationTest' test
```

초기 전용 시험은 Spring 프록시의 필드를 바꿔 실제 대상 플래그가 바뀌지 않아 실패했다. 테스트에서 실제 대상 객체를 바꾸도록 고치고 전체를 다시 실행했다. 양성 fixture는 실제 서버 시계와 11월 18일 종료를 사용하므로 그 이후에는 활성 양성 검증을 같은 조건으로 재현할 수 없다. 만료 뒤에는 정책 `active:false`와 기존 영상 보존·새 등록 거절을 검증하고, 과거 양성 증거는 이 결과로 보존한다. 공개 배포 전에 테스트 빌드·서버 flag를 끄고 일반 흐름을 재검증해야 하며, flag를 꺼도 과거 보관 자료를 자동 삭제하거나 개인 DB 이력을 변경하지 않는다. 운영 배포·실제 개인 동의 확인·실기기·모델 호출은 미검증이다.
