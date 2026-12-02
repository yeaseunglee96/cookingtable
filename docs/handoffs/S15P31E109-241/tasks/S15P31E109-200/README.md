**AI100 기준선을 고정하고 개선 실험의 조건을 비교**

현재까지의 구현·조사 내용을 팀원이 먼저 볼 수 있도록 공유합니다. **중간 공유이며 Jira 완료를 요청하지 않습니다.**

관련 작업: [S15P31E109-200](https://ssafy.atlassian.net/browse/S15P31E109-200) · 원래 작업: [S1][벤치마크] AI 원본100·129클립의 고정 기준선과 모델 개선 비교

## 무엇을 하고 싶었나요?

AI 의사라벨 자료의 출처·노출 이력과 여러 실험 조건을 구분해야 했습니다.

## 작업 흐름과 이번 공유 범위

![S15P31E109-200의 목적·현재 범위·남은 일](https://lab.ssafy.com/s15-final/S15P31E109/-/raw/research/S15P31E109-200-ai100-fixed-20261026-032608/docs/handoffs/S15P31E109-241/tasks/S15P31E109-200/scope.png)

*이 작업을 설명하기 위해 새로 만든 도식입니다. 실제 실행 화면이나 새 검증 결과로 제시하지 않습니다.*

AI 원본100·129클립에 대한 고정 비교 조건과 기존 실험 결과·실패·비용 범위를 보존했습니다. AI 라벨을 사람 검수 정답으로 바꾸지 않았습니다.

## 어디까지 됐고, 무엇이 남았나요?

채택할 방법의 독립 평가와 비용·지연의 같은 조건 비교가 남았습니다. 이 자료 보존은 새 학습이나 새 모델 평가가 아닙니다.

이 PR에는 현재까지 구현·조사한 부분과 기존 검증 근거를 공유합니다. 기능 구현, 실제 새 PC 연결, 연구 전체 완료와 운영 배포는 각각 구분합니다. 기존 Jira 상태를 유지하고 자동 종료 명령을 넣지 않습니다.

## 어떤 데이터인가요?

이 작업은 AI100 원본100개·129클립과 기존 AI 의사라벨을 대상으로 한 기준선·개선 비교입니다. 개인 사람 라벨 개발 영상의 후속 볶음밥205초/96개 진행률과 다른 자료입니다. AI 출처와 미검수 상태를 그대로 보존합니다.

## 검토할 근거와 이어서 작업할 위치

- [experiments/boundary_detection/20261026_S15P31E109-200_ai100/cpu_tree_complement_report.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/experiments/boundary_detection/20261026_S15P31E109-200_ai100/cpu_tree_complement_report.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [experiments/boundary_detection/20261026_S15P31E109-200_ai100/cpu_tree_native_union_report.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/experiments/boundary_detection/20261026_S15P31E109-200_ai100/cpu_tree_native_union_report.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [experiments/boundary_detection/20261026_S15P31E109-200_ai100/dedupe_native_union_report.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/experiments/boundary_detection/20261026_S15P31E109-200_ai100/dedupe_native_union_report.md): 이 작업의 원본 설명·구현·기존 검증 근거.
- [experiments/boundary_detection/20261026_S15P31E109-200_ai100/full_mobile_union_report.md](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/docs/S15P31E109-241-team-sharing/experiments/boundary_detection/20261026_S15P31E109-200_ai100/full_mobile_union_report.md): 이 작업의 원본 설명·구현·기존 검증 근거.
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
