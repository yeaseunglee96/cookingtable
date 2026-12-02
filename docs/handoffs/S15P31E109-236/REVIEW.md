## 관련 작업

- Jira: [S15P31E109-236](https://ssafy.atlassian.net/browse/S15P31E109-236)
- 작업 종류: 작업 PC 종료 및 다음 컴퓨터 인계 문서·복구 자료 보존
- 대표 Story·Epic(참조만): Story29 / Epic1
- 담당자·스토리 포인트: 장효준 / 2

## 변경 내용

작업 중인 PC를 종료해도 다음 컴퓨터에서 코드·연구 중단 지점·전용 서비스 데이터를 복원할 수 있도록 단일 시작 문서를 제공합니다. 각 역할의 실제 최종 branch/commit과 독립 인계 문서를 연결합니다. 다른 역할의 브랜치를 이 MR에 병합하지 않습니다.

- 기준: origin/master ef4e6bfb8bbbcc87d5f82c49626f5f431831f2ea
- 결과: `docs/handoffs/S15P31E109-236/`
- 공개 대화·조율 기록 ZIP 602개 구성 파일의 개별 SHA 및 전체 SHA를 고정했습니다. 개인정보 인증 저장소·개인 .env·PEM·숨겨진 추론은 포함하지 않습니다.
- 사용자 참고 영상 두 개를 LFS로 보존했습니다. 참고 영상 속 수치는 이 프로젝트의 측정 결과가 아닙니다.

### 읽는 순서

1. [README.md](../blob/docs/S15P31E109-236-pc-handoff/docs/handoffs/S15P31E109-236/README.md): clone/LFS 범위와 역할별 재개 순서.
2. `resume-state.json`: 최종 remote commit, 모델 96/205 부분 중단 및 복원 bundle 위치.
3. 각 역할 branch의 PORTABLE_HANDOFF 또는 recovery/README: 실제 실행·복구 절차.
4. `verify_bundle.py` → `archive-manifest.json`: 보관 ZIP의 무결성과 공개 기록 범위.
5. `git-inventory.json`: 최종 remote head와 worktree 상태 표본. 대규모 sparse 상태는 개수와 20개 표본으로 제한합니다.

코드 읽기: http://127.0.0.1:8766/read/S15P31E109-236 (현재 PC의 임시 로컬 reader). 새 PC reader 복원은 서비스 인계 문서를 따릅니다.

```mermaid
flowchart LR
  A[이 인계 README] --> B[역할과 고정 commit 선택]
  B --> C[필요한 source와 LFS만 받기]
  C --> D[해시 검증]
  D --> E[별도 DB와 artifact 경로에 복원]
  D --> F[96/205 연구 체크포인트 확인]
  E --> G[작업을 선택해서 재개]
  F --> G
```

텍스트 흐름: 인계 문서 → 역할별 고정 commit → 필요한 LFS → 해시 확인 → 격리 복원/부분 체크포인트 확인 → 작업 선택. 과거 mailbox를 자동 재전송하지 않습니다.

## 완료 조건과 확인 결과

- [x] 네 역할이 필요한 최종 코드·증거·인계 자료를 원격으로 push하고 head를 확인했습니다.
- [x] 모델 체크포인트 독립 verifier: 전체 205개 frame/prompt hash, 검증된 96개 문맥 chain 및 거절 응답 보존 PASS. 새 호출 0회.
- [x] 서비스 담당의 새 독립 DB 복원: 26개 테이블·필수 파일 47개, native35 게시물과 품질 비교 6쌍 보존 PASS. DB/reader bundle fresh remote LFS hash PASS.
- [x] 루트 공개 기록 ZIP: 602개 구성 파일 SHA/크기, JSON 유효성 및 경로 검증 PASS. 자격증명 모양 문자열 추가 제거 후 검사 0건.
- [x] 인계 reader: 네 개 source의 manifest/hash/행 범위 로컬 preflight PASS. 실제 HTTP 검증은 MR 생성 전에 수행합니다.
- [x] 전용 서비스·PG, B2C/OPS preview, 연구 controller는 안전하게 중단했습니다. 사용자 AGY 창은 그대로 유지합니다.

## 결과 범위와 남은 일

- 결과 성격: 실행 결과·인계 문서. 모델 개선 완료나 새 성능 채택이 아닙니다.
- 14개 고정 개발 영상에서 cosine F1 0.450704로 mobile 0.501408보다 낮아 기각했습니다. 부분 205프레임 후보는 96개만 검증됐습니다.
- 원래 AGY 프로세스 메모리·로그인·개인 API 키는 다른 PC로 옮겨지지 않습니다. 기존 대화 복원이 안 되면 새 대화 epoch임을 기록해야 합니다.
- 비용 잔여 한도는 미확인 상태를 유지합니다. 오래된 grant/job/model 요청을 재실행하지 않습니다.
- 각 역할의 기존 MR은 독립 상태를 유지합니다. 병합·배포·EC2·CI/CD 변경은 수행하지 않았습니다.
- GitLab 인증 화면에서 Markdown/Mermaid 렌더링은 별도 검증하지 못했습니다. 원문 읽기 순서와 텍스트 흐름을 함께 제공합니다.

## Jira 완료 연동

- MR 역할: 최종 인계 자료 반영. 연구 Task193 등 다른 작업의 완료와 별개입니다.
- 완료 대상: 이 인계 Task236만. 병합하지 않았으며 Jira 완료 전이는 호출하지 않습니다.

Closes S15P31E109-236
