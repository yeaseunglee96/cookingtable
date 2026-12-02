**여러 작업의 책임·근거·공유 경로를 한곳에서 연결**

현재까지의 구현·조사 내용을 팀원이 먼저 볼 수 있도록 공유합니다. **중간 공유이며 Jira 완료를 요청하지 않습니다.**

관련 작업: [S15P31E109-198](https://ssafy.atlassian.net/browse/S15P31E109-198) · 원래 작업: [S1][기준합의] 모델 자동 개선·Spring 준비 병행 운영의 Git·Jira 전략 고도화

## 무엇을 하고 싶었나요?

모델·Spring 준비·화면 작업의 상태와 원본 근거가 서로 다른 문서에 분산돼 있었습니다.

## 작업 흐름과 이번 공유 범위

![S15P31E109-198의 목적·현재 범위·남은 일](https://lab.ssafy.com/s15-final/S15P31E109/-/raw/docs/S15P31E109-198-operating-strategy/docs/handoffs/S15P31E109-241/tasks/S15P31E109-198/scope.png)

*이 작업을 설명하기 위해 새로 만든 도식입니다. 실제 실행 화면이나 새 검증 결과로 제시하지 않습니다.*

작업 역할과 관측 근거를 묶는 현황판, Jira·Git 공유 규칙, 변경 종류별 PR 작성 안내와 계약 설명을 정리했습니다.

## 어디까지 됐고, 무엇이 남았나요?

이전 PC의 저장 상태를 현재 실시간 상태로 혼동하지 않도록 새 환경에서 자료를 갱신하고, 각 실행 경로를 실제로 확인해야 합니다.

이 PR에는 현재까지 구현·조사한 부분과 기존 검증 근거를 공유합니다. 기능 구현, 실제 새 PC 연결, 연구 전체 완료와 운영 배포는 각각 구분합니다. 기존 Jira 상태를 유지하고 자동 종료 명령을 넣지 않습니다.

## 검토할 근거와 이어서 작업할 위치

- [docs/handoffs/20261026_S15P31E109-198_coordination_v2/body.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/20261026_S15P31E109-198_coordination_v2/body.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR100.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR100.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR101.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR101.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR94.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/docs/handoffs/20261026_S15P31E109-198_coordination_v2/pr_descriptions/MR94.md): 이 작업의 원본 설명·구현·기존 검증 근거.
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
