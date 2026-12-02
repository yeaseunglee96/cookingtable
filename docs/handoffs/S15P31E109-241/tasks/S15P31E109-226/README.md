**연구 비교 가능 여부 변경을 실행 목록에도 반영**

현재까지의 구현·조사 내용을 팀원이 먼저 볼 수 있도록 공유합니다. **중간 공유이며 Jira 완료를 요청하지 않습니다.**

관련 작업: [S15P31E109-226](https://ssafy.atlassian.net/browse/S15P31E109-226) · 원래 작업: [S4][기준합의] 연구 비교 가능 상태 변경의 실행 목록 일관성 검증·수정

## 무엇을 하고 싶었나요?

비교 가능 상태를 갱신해도 실행 목록과 상세 상태가 어긋날 수 있었습니다.

## 작업 흐름과 이번 공유 범위

![S15P31E109-226의 목적·현재 범위·남은 일](https://lab.ssafy.com/s15-final/S15P31E109/-/raw/fix/S15P31E109-226-research-eligibility/docs/handoffs/S15P31E109-241/tasks/S15P31E109-226/scope.png)

*이 작업을 설명하기 위해 새로 만든 도식입니다. 실제 실행 화면이나 새 검증 결과로 제시하지 않습니다.*

비교 가능 상태 변경과 관련 조회의 일관성을 검사하고 수정했습니다. 기존 실행·원본 조건·측정값을 임의로 바꾸지 않았습니다.

## 어디까지 됐고, 무엇이 남았나요?

실제 새 환경에서 기존 DB 복원과 조회 확인이 필요합니다. 비교 가능 여부가 모든 지표의 공정성을 보장하지 않습니다.

이 PR에는 현재까지 구현·조사한 부분과 기존 검증 근거를 공유합니다. 기능 구현, 실제 새 PC 연결, 연구 전체 완료와 운영 배포는 각각 구분합니다. 기존 Jira 상태를 유지하고 자동 종료 명령을 넣지 않습니다.

## 코드 따라 읽기: 여기서 시작하세요

연구 보고가 **비교 가능 → 비교 불가**로 바뀌었는데, 운영 화면만 바뀌고 연구자 실행 목록에는 과거 값이 남던 문제입니다. 다음 순서는 사람이 이해하기 위한 읽기 순서입니다.

1. **접수 흐름부터:** `ResearchRegistry.java`의 `ingest(actor, key, input)`를 엽니다. 같은 요청은 기존 접수 결과를 반환하고, 새 요청만 `storeGroup`으로 넘기는 분기를 확인합니다.
2. **비교 가능 여부 판단:** `ResearchDto.java`의 `eligible(Group g)` → `eligible(Conditions c)`를 읽습니다. 명시적인 `false`(비교 불가)가 우선이며, `true`(비교 가능)는 사람 검수나 품질 합격이 아닙니다.
3. **실제 수정 지점:** `ResearchRegistry.java`의 `storeGroup(...)`을 읽습니다. 비교 조건이 바뀌면 거부하고, 조건이 같으면 기존 그룹의 `comparison_eligible`(비교 가능 여부)을 `UPDATE`로 갱신합니다. 원본 관측 이력은 보존합니다.
4. **두 조회의 차이:** 같은 파일의 `observation(...)`과 `runs(...)`를 비교합니다. 전자는 최신 보고로 판단하고 후자는 저장된 그룹 상태를 읽습니다. 3번의 갱신이 빠지면 두 결과가 어긋납니다.
5. **재발 방지 테스트:** `ResearchEligibilityIntegrationTest.java`의 `assertReads` → `acceptedFalsePersistsAcrossOldReplayAndSameDatabaseRecovery` → `laterGroupConflictRollsBackEarlierEligibilityChange`를 읽습니다. 두 조회의 일치, 과거 요청 재전송, 앱 재시작, 충돌 시 변경 전체 취소를 확인합니다.

앞의 두 실행 파일은 `services/request-service/src/main/java/com/robotable/service/`, 테스트 파일은 `services/request-service/src/test/java/com/robotable/service/`에 있습니다. 함수·파일·필드 이름만 코드 대조를 위해 원래 표기를 유지했습니다.

[코드 MR 도우미에서 순서대로 읽기](http://127.0.0.1:8766/read/S15P31E109-226)

## 검토할 근거와 이어서 작업할 위치

- [docs/handoffs/S15P31E109-226/mr.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/S15P31E109-226/mr.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [개발 재개 안내](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/S15P31E109-237/README.md): 이 PC의 폴더·화면 실행·기존 DB 복원·모델 연구 재개 순서.
- [통합 검증 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/S15P31E109-237/validation.json): 앱·운영·서비스·코드 도우미의 실제 통합 검사와 최초 실패·재검증 범위. 이 작업만의 독립 최종 평가로 해석하지 않습니다.

**리뷰에서 봐 주세요:** 목적에 비해 구현·자료의 공유 범위가 적절한지, 남은 조건을 완료로 오해할 표현이 없는지 확인해 주세요.

## 용어 주석

- **PR/MR:** 작업 내용을 검토하고 다른 브랜치에 반영하기 위한 요청입니다. 현재 GitLab에서는 MR이라고 표시합니다.
- **코드 MR 도우미(reader):** 변경 이유와 해당 코드를 단계별로 읽는 로컬 도구입니다. 과거 코드 보관 폴더(frozen root)는 설명 당시 원본을 유지하기 위한 것입니다.
- **DB 변경 이력 V1~V6:** 요청 기본 구조→영상 입력·실행 관측→연구 결과 등록→고객 초안 게시→권한 철회 감사→저장 품질 비교 순서입니다. 앱·AI 모델의 버전 번호가 아닙니다.
- **1fps·경계 F1:** 초당 한 장 관찰·사람 분할점과 예측 분할점의 일치도에서 누락과 불필요한 후보를 함께 반영한0~1점수입니다. 의미 설명의 정확도와 구분합니다.
- **WIP:** 작업 중인 미완성 결과입니다. 별도234는 아직 실제 적용·화면 검증 전인 코드 도우미 시안이라 이번 실행 버전에서 제외합니다. 과거 서비스 보관본도 최신 실행 소스와 구분합니다.
- 그림의 이전 PC 화면과 도식은 이번 PC의 현재 연결 상태·사람 품질 승인·운영 배포를 증명하지 않습니다.
