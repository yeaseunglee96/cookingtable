# 진행 중인 연구를 보존하면서 작업공간을 어떻게 정리할까

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 정리 계획 담당 · 2026-10-26 · 제안, 이동·삭제 미실행 |
| Jira | S15P31E109-205 · 대표 Story S15P31E109-29 · Epic S1 |
| 질문 | 기존 3세션의 작업과 경로 호환성을 유지하면서 탐색과 저장 구조를 어떻게 개선할 것인가 |
| 대상 | robotable_hj_workspace 상위 폴더 및 S15P31E109 저장소 |
| 정답 성격 | – 비교 없음 · reference_status=not_applicable |
| 평가 층 | 해당 없음, 폴더 구조 진단과 정리 계획 |
| 판독 주체 | 판독 없음, 파일 목록과 문서 확인 및 담당 세션 의견 |
| 매칭 · 허용 오차 | 해당 없음, 성능 평가 없음 |
| 예산 | 외부 모델 API 0회 · GPU 실행 0회 · 이동·삭제 0건 |
| 기준선 · 상한 | 현재 구조와 현행 지침 · 용량 절감 효과 미측정 |
| 개발 · 평가 분할 | 해당 없음, 데이터 분할 변경 없음 |
| 코드 · 자료 | 조사 기준 HEAD 6fb8d4ed3d28f5dd03a6e5895f0fd7e2eefd46c1 · inventory.json · 로컬 계획 |

![정리 실행 순서](flow.svg)

**그림 1.** 경로와 담당을 확인하고 안내를 정정한 다음, 신규 생성 위치를 고정하고 비활성 자료만 순차적으로 정리하는 제안이다. 실제 이전 완료를 표시하지 않는다.

## 요약

**쉽게 말하면:** 폴더 수보다 원본·실험 증거·재생성 자료의 경계와 최신 자료를 찾는 입구가 불명확한 것이 문제다. 기존 원본과 실행 경로를 보존하면서 안내를 먼저 고치고, 새 산출물이 생기는 위치부터 통일한다. 이후 실행 중이 아닌 자료만 작은 단위로 옮기고 검증한다.

Git 추적 파일 209,143개 중 data/ai_training_100_20261021에 121,096개가 있다. 해당 경로는 checkpoints 76,581개, clips 44,487개로 집중되어 있다. 이는 파일 수이며 실제 디스크 용량·중복·삭제 가능량은 아니다. 기존 checkpoint가 단순 캐시라는 결론도 내리지 않았다.

## 1. 질문과 범위

이번 산출물은 구조 실사, 3세션 의견 취합, 단계별 실행·검증·복구 계획이다. 기존 파일 이동·삭제, 학습·추론 재실행, 원본 영상 재인코딩, Git 이력 재작성, DB 적용은 하지 않는다. 현재 공통 AGENTS.md, experiments/index.csv 및 여러 실험/도구에 다른 세션 변경이 있으므로 별도 계획 경로만 선점했다.

관찰과 제안을 구분한다. 아래 목표 구조는 팀 합의·적용 완료가 아니다. 기존 3개 Codex 세션에 직접 요청하고 모두 회신을 받았다. 회신은 sessions.json에 보존한다. axMap bus 요청도 발송했으나 실제 의견 취합은 Codex 세션 간 직접 메시지로 완료했다.

| 담당 · Task | 실제 회신의 핵심 | 계획에 반영한 의존성 |
|---|---|---|
| 조율 · 198/199/201/203 | 역할·수명주기·색인부터 정리, 현황판과 공통 인덱스는 현재 작업 보존 | 로컬 8778 현황판, 8766 코드 읽기, 소스 SHA, NPZ fingerprint, PR 서식과 진행 중 변경 |
| 연구 · 193/200 | 실행 중 Run과 캐시·입력·원본을 보존, 물리 이전은 마지막 | 상대 import, __file__.parents, feature_path/media_path, 절대 경로 영수증, 코드 읽기 SHA, LFS OID |
| Spring DB · 194 | MR !94의 현재 경로 유지, 인계 한 폴더 안의 역할을 목록으로 구분 | server.py SPRING 고정 경로, live_status/contract_cases/observation_events, lesson 세 원본 SHA, 폴더 .gitattributes |

Spring 담당은 당시 자체 claim이 없더라도 MR·현황판·lesson 참조 때문에 이동 보류를 요청했다. claim이 비어 있다는 사실만으로 이전 가능한 것으로 판정하지 않는다. 연구 담당은 AI50의 -128/-134/-193 계열 source/cache와 .git/lfs도 보존 대상으로 명시했다. 조율 담당의 현재 PR 서식·기존 MR 점검 범위는 이번 Task에서 수정하지 않는다.

## 2. 정답 자료

현재 규칙의 원본은 저장소 AGENTS.md 및 docs/team-convention.md이다. video/manifest.csv는 전체 영상 카탈로그, Dataset/manifest.csv는 검수 입력 연결, data/ai_training_100_20261021/manifest.json은 AI100 입력이다. 이 셋의 목적은 다르므로 폴더 이름이 비슷하다는 이유로 합치지 않는다.

영상 OID와 바이트, review JSON의 구간별 reviewed 값, 작성자별 참조, AI 처리 이력, CSV/JSON/audit와 과거 실패 기록을 보존한다. 사람 검수 상태를 바꾸지 않고 동일 작성자의 superseded export를 독립 참조로 세지 않는다. 이번 조사는 개별 라벨을 다시 평가하지 않았으므로 새 검수 완료 판정을 하지 않는다.

## 3. 방법과 비교 대상

### 상위 작업공간의 역할

| 현재 경로 | 권장 역할과 조치 |
|---|---|
| S15P31E109/ | 팀 공유 원본 저장소. 위치 유지 |
| local-data/ | 다운로드·로컬 실행의 비공유 자료. 작업별 Jira/날짜로 구분하고 공유 대상은 소유 목적지로 명시적으로 승격 |
| review-output/ | 로컬 검토 자료. 이 안의 실제 Git worktree와 일반 출력물을 먼저 목록으로 구분 |
| .handoff-worktrees/ | 등록된 Git worktree만 관리. 폴더 탐색기 이동·재귀 삭제 금지, 등록/미반영 상태 점검 후 git worktree 명령으로 정리 |
| distribution/ | 배포 묶음. 버전·빌드 SHA·체크섬·지원 환경 목록부터 추가 |
| sites/ | 별도 사이트 소스. 주 저장소와 독립 경계를 명시하고 연동/배포 참조 확인 전 이동 보류 |
| git-sync-recovery-20261016/ | 복구 증거. 실행 파일·index 백업 등이 있으므로 archive 후보로만 등록하고 미복구 작업 확인 |
| personal-notes/ | 개인 기록. 팀 결정을 나타내는 문서만 검토 후 docs/ 또는 research/decisions/로 승격 |
| tmp/ 및 저장소 tmp/ | 각각의 소유 범위 구분. 증거·DB 백업·등록 worktree가 섞여 있으므로 이름만으로 만료/삭제 금지 |
| node_modules/, .npm-cache/, package*.json | axMap 실행 환경. 경로 의존성 확인 전 유지; 재설치 가능 여부와 버전 확인 후 별도 환경 정리 |
| 루트 migration JSON/TXT | 과거 이동/라벨 백업의 보존 자료. 읽는 도구와 복구 관계 확인 후 archive/migrations/20261014/ 등으로 이전 후보 등록 |
| .env, .codex, AGENTS.md | 설정/규칙 진입점. 유지, 비밀 값 목록/복사/출력 금지 |

상위 루트에는 새 README/워크스페이스 지도를 두고 각 경로의 공유 여부·담당·보존 목적을 연결하는 안을 권장한다. cache/archive 등 새 폴더를 먼저 대량 생성하지 않고 실제로 분류·이전할 단위가 생길 때만 만든다.

### 저장소 목표 구조: 사용자 지정 이름으로 구분

2026-10-26 후속 지시에 따라 video는 원본, human_reviewed는 사람 검수 라벨, ai_generated는 AI 생성 라벨과 초안으로 구분한다. 철자는 human_reviewed로 통일한다. 아래는 수정한 목표 구조이며 물리 이전은 아직 하지 않았다.

human_reviewed는 생성자가 사람이라는 뜻이 아니라 각 구간의 reviewed:true가 확인된 검수 참조라는 뜻이다. AI 초안을 사람이 검수했어도 ai_generated의 과거 초안과 provenance는 보존하고 human_reviewed의 특정 export/revision이 그 초안을 참조하도록 연결한다. 서로 다른 작성자는 별도로 유지한다. 일부 구간만 검수했으면 검수된 구간만 참조에 포함하고 전체 파일을 검수 완료로 승격하지 않는다. 팀 합의본과 개인 검수본도 구분한다.

사용자 후속 정정: 사람 검수에 자동으로 큰 가중치를 주지 않는다. human_reviewed와 ai_generated는 출처/작업 상태 분류이며 품질 등급이나 학습 가중치가 아니다. 사람 검수 16편을 전체 자료의 대표 정답·자동 우선 입력으로 삼거나 검수 여부만으로 기존 세트를 재분할하지 않는다. 사람과 AI 모두 라벨 정의·경계 기준·버전·일관성·목적 적합성을 별도로 확인한다. 실험 입력과 분할은 원본 그룹·노출 이력·고정 manifest를 기준으로 추적하고, 서로 다른 참조로 얻은 수치를 같은 정답 기준으로 합치지 않는다. 현재 AI100 의사라벨 사용 승인은 유지하며 이번 정정으로 어떤 검수 플래그나 기존 분할도 변경하지 않는다.

```text
S15P31E109/
  README.md                    # 사람용 시작점: 라벨링 / 데이터 / 연구 / 도구
  AGENTS.md, CLAUDE.md          # 에이전트 진입점
  LabelingStudio.exe           # 사용자 진입점 유지
  video/                       # 영상 원본과 원본 카탈로그
  human_reviewed/              # 명시 검수 라벨 + review/audit + 참조 manifest
  ai_generated/                # AI 초안/라벨 + provenance + 처리 영수증
  data/                        # 분할/학습 입력 정의, 파생자료 정책은 후속 실사
  methods/                     # 재사용이 검증된 방법 구현
  experiments/<주제>/<날짜_Task_질문>/
    README.md, run.py, config.yaml
    runs/<run-id>/             # 해당 실행의 설정·결과·실패·영수증
    report/                    # 해당 실험의 대표 설명
  research/                    # 논문 / 조사 / 방법 선택 근거
  docs/
    design/                    # 구현 전 시스템/API/DB 설계
    coordination/              # 세션 역할·의존·진행 조율
    handoffs/                  # 신규 인수인계의 단일 목적지 제안
    reports/                   # 여러 실험을 종합한 보고서
    templates/                 # 공용 문서 생성 규칙
  tools/<역할>/                # 공용 실행 도구; 실행 데이터와 구분
  db/                          # 현재 DB와 과거 prototype의 경계 유지
  presentations/               # 발표 소스와 전달본
  tests/                       # 공통 검증
  tmp/                         # 비공유 임시 자료, 증거·worktree 별도 목록
```

서비스 구현 디렉터리는 실제 Spring/API 구현 Task가 시작될 때 경계를 정한다. 이번 정리를 이유로 빈 backend/frontend/services 폴더나 새 영구 브랜치를 만들지 않는다. methods/가 작다는 이유로 실험 코드를 대량 이동하지 않고 두 번째 실사용에서 재사용 경계와 API가 확인된 부분만 추출한다.

현재 Dataset/은 human_reviewed/로 대응시키는 이전 후보이나 회사 제공 정답 등 작성·검수 절차가 다른 자료까지 자동 편입하지 않는다. Dataset manifest/metadata의 모든 참조를 먼저 분류한다. 현재 video 옆 project.json·ai-draft.csv·audit.jsonl은 앱의 저장 계약이므로 바로 옮기지 않고 앱/이전경로 resolver를 함께 바꾸는 후속 구현으로 다룬다. AI100 자료에는 원본·클립·프레임·checkpoint·라벨이 섞여 있어 data 전체를 ai_generated로 이름만 바꾸지 않는다. 영상은 원본/파생 관계를, 프레임·특징은 재생성 정책을, AI 라벨은 ai_generated 대응을 각각 목록화한다.

### 이 세션의 스토리지 관리 역할

사용자는 이 세션을 로컬·Runpod S3·EC2 저장소·Git LFS 관리 담당으로 지정했다. thread ID는 01a1764c-5eac-7410-a1e3-e8d47628c22a이며 기존 3세션에 역할을 통보했다. 담당 범위와 승인 경계는 storage_role.json에 보존한다. 이번 턴에는 원격 저장소 목록/접속/사용량을 조회하지 않았으며 연결·백업 완료로 표시하지 않는다.

| 영역 | 이 세션의 책임 | 최초 점검 산출물 |
|---|---|---|
| 로컬 | 원본/사본/캐시/worktree 위치, 용량·중복·복구·임시자료 수명 | 실경로·사용자·크기·해시·보존 등급 목록 |
| Git LFS | 추적 규칙, OID, 로컬/원격 가용성, 필요한 자료만 fetch, 업로드·복원 검증 | 포인터/실제 파일/원격 객체 대응과 미공유 자료 목록 |
| Runpod S3 | 실제 사용 중인 볼륨/버킷·리전/endpoint·객체 경로·전송/무결성·사본 | 연결 가능한 범위의 읽기 전용 자산 지도, 작업별 입출력 위치 |
| EC2 저장소 | 연결 디스크·마운트·공유 경로, 영속/임시 구분, 스냅샷/복구·공간 | 실제 인스턴스/볼륨/마운트/백업 대응과 확인 시각 |
| 공통 | OID/해시 기반 원본 위치와 복제본 관계, 전송 기록, 사용량·비용, 보존 정책 | storage registry와 전송/검증 기록, 사실과 미확인 항목 구분 |

다음 작업은 읽기 전용으로 각 저장소의 실제 위치·가용성·사용량·원본/사본 관계를 확인하는 것이다. 모델 담당은 필요한 입력·출력·캐시 조건을, Spring 담당은 저장 계약·서비스 참조를, 조율 담당은 공통 인덱스와 일정 의존성을 전달한다. 이 세션이 이동 매핑과 무결성·복구를 조율한다. 관리 담당 지정은 신규 유료 자원 생성이나 기존 원격 데이터 일괄 삭제·Git 이력 재작성의 실행 지시와 구분한다.

## 4. 측정 방법

Git 추적 목록은 git ls-files -z를 UTF-8로 해석해 계수하고, 로컬 최상위 목록·git worktree list·axMap claim을 교차 확인한다. inventory.json은 조사 시점 스냅샷이다. 용량·중복 여부는 후속 실사에서 파일 크기와 SHA256/LFS OID로 확인한다. 같은 이름이나 비슷한 파일 수를 중복 증거로 사용하지 않는다.

각 이동 후보는 source, destination, kind, owner_task, active_session, tracked_or_local, source_sha256_or_oid, bytes, reference_consumers, action, verification, rollback 필드로 기록한다. 기준 manifest와 snapshot 해시는 고정하고 active claim 경로는 후보에서 제외한다. 실제 이동은 dry-run 매핑을 먼저 검토한 뒤 수행한다.

## 5. 결과

설계 단계이므로 이전 결과·용량 절감 실측은 없다. 아래는 현재 관찰이다.

| 범위 | 추적 파일 수 | 반복 수 · 범위 |
|---|---:|---|
| 전체 | 209143 | 조사 시점 1회, tracked 목록 |
| data | 121096 | 조사 시점 1회 |
| experiments | 45922 | 조사 시점 1회 |
| video | 32851 | 조사 시점 1회 |
| tools | 8108 | 조사 시점 1회 |
| docs | 222 | 조사 시점 1회 |

### 구체적인 정리 대상

| 관찰 | 먼저 할 일 | 실제 이전 조건 |
|---|---|---|
| README가 웹/DB 라벨링을 기본으로 설명 | LabelingStudio.exe와 현행 규칙을 연결 | 안내 정정은 별도 좁은 claim으로 실행 |
| Dataset README 구조 예시에 Dataset/videos/ 잔존 | 실제 manifest path가 video/를 가리키는 구조로 설명 정정 | 원본은 이동하지 않음 |
| docs/handoff/와 docs/handoffs/ 공존 | 새 문서 목적지는 handoffs/로 제안하고 기존 문서는 인덱스로 연결 | 링크·코드 읽기 해시·MR 참조를 조사한 뒤 구 문서만 소규모 이전 |
| tools/labeling_handoff에 추적 파일 7926개 | 코드·복구 스냅샷·실행상태의 종류를 실사 | checkpoint 증거는 보존, 재생성 가능한 실행 캐시만 로컬 이전 검토 |
| AI100 checkpoints에 추적 파일 76581개 | manifest가 쓰는 입력과 과거 기록/중간 산출물의 계보 작성 | 학습 종료와 복구 검증 후 보존 등급별 아카이브; 일괄 삭제 금지 |
| 실험별 결과와 docs/reports 양쪽 존재 | 단일 실험 설명은 해당 experiment/report, 종합 보고는 docs/reports로 신규 생성 규칙 제안 | 기존 evidence는 두고 대표 링크만 정함 |
| README 대표 결과가 과거 실험을 최신으로 안내 | 최신 권장/진행중/과거 참고를 분리한 포인터 목록 작성 | experiments/index.csv는 조율 담당과 순차 반영 |
| review-output와 tmp에 실제 worktree 존재 | git worktree 목록을 워크스페이스 지도에 표시 | branch·dirty·unmerged·활성 세션 점검 후 정식 worktree 정리 |

## 6. 무엇을 놓쳤나 (사례)

놓치기 쉬운 것은 파일 이름에 tmp/cache/checkpoint가 있어도 복구 이력 또는 실행 영수증일 수 있다는 점이다. 현재 worktree는 .handoff-worktrees 외에 review-output와 저장소 tmp 아래에도 등록되어 있다. 이 경로들을 일반 출력 폴더처럼 이동하면 Git 연결과 상대 경로가 깨질 수 있다. 문서상의 낡은 경로를 고치는 작업과 실제 데이터를 옮기는 작업을 분리한다.

## 7. 다음 단계에 주는 것 (제안)

| 순서 | 범위 · 산출물 | 조율과 통과 조건 |
|---|---|---|
| 0 | 현재 지도, 세션/claim, Git dirty/worktree, 후보 목록 고정 | 실행 중 원본·실험·현황판·Spring 인계 경로 이동 보류 |
| 1 | 루트 README, Dataset README, docs 안내의 최신화 | 링크 존재와 실제 실행 진입점 확인, 담당 claim 양도 후 수정 |
| 2 | 신규 파일 생성 규칙 적용 | 문서 목적지·실험 Run 단위·캐시와 증거 보존 등급·owner Task를 기록 |
| 3 | 비활성 로컬 migration/QA/복구 자료 정리 | 해시·소유자·독립 백업·복원 가능성 확인 후 1묶음씩 이전, 매핑 보존 |
| 4 | 문서 중복과 도구 실행자료 정리 | 상대 링크·server allowlist·lesson hash·MR 링크 검증, 과거 근거는 보존 |
| 5 | 대량 자료 저장 정책 실험 | 소규모 표본으로 받기·캐시 재생성·실패 복원 시간을 실측한 후 결정 |

0~2는 안내와 신규 생성 정책 위주로 진행 중 연구에 미치는 영향을 줄일 수 있다. 3~5의 실제 일정은 세션 작업 종료 및 파일 크기/참조 실사를 보고 확정한다. 외부 저장소/객체 저장소·LFS 정책 변경은 별도 설계·권한·운영 조건 확인 후 검토한다. 파일이 많다는 이유로 Git에서 즉시 빼거나 이력을 다시 쓰지 않는다.

재발 방지: 파일을 만드는 Task가 최종 경로·상태·대표 결과·보존 등급을 정하고, 새 실험은 기존 주제 아래 질문별 폴더와 Run을 사용한다. 자동 생성한 HTML/그림은 원고 옆에 둔다. 공유 캐시는 입력 OID·추출 코드·설정 해시로 식별하고 성공/실패/중단을 보존한다. 인덱스와 README의 수치·최신 상태는 원본 근거를 링크하며 사람이 확인하지 않은 검수/채택을 표시하지 않는다.

향후 새 인계 묶음은 원고/계약, 불변 증거, 생성한 열람본, 원격 게시 근거, 현재 상태 포인터의 역할을 첫 README에서 구분한다. 필요하면 source/evidence/generated/publication 하위 구조를 새 Task부터 사용하되 공용 렌더러의 원고·그림 상대 링크와 맞춘다. 현재 Spring 인계 33개 파일은 그대로 두고 문서 목록으로 구분하는 것이 담당 권고다. 파일 역할별 폴더를 무조건 늘리는 규칙으로 적용하지 않는다.

## 8. 한계

디스크 용량·Git 객체/LFS 원격 크기·정확한 중복률·모든 참조 소비자·삭제 가능량은 측정하지 않았다. 전체 파일 해시 검증과 dataset/experiment 회귀 검증은 이번 읽기 전용 진단에서 실행하지 않았다. 미커밋 작업과 실시간 상태는 조사 뒤 변할 수 있다. 담당 회신은 의견이며 타 세션의 사람 승인이나 팀 전체 합의가 아니다. 커밋·push·MR·배포는 이번 계획 산출물에서 실행하지 않았다.

## 9. 재현

저장소 루트에서 다음 읽기 전용 명령으로 현재 상태를 재확인한다.

```powershell
git status --short
git ls-files -z
git worktree list --porcelain
$env:AXMAP_REPO = (Get-Location).Path
axmap status --json
```

실제 이전 시에는 변경 범위에 맞춰 python tools/dataset/validate.py --hash, python -m unittest discover -s tests -p test_dataset.py, node --test tests/test_label_csv.cjs를 수행한다. 실험 경로가 바뀌면 python tools/dataset/validate_experiments.py, python -m unittest discover -s tests -p test_experiment_layout.py, node --test tests/test_recorded_paths.cjs를 수행한다. 문서/도구는 내부 링크, 코드 읽기 source SHA·line anchor, 현황판 조회, 대표 실행 한 건의 캐시 읽기까지 확인한다. 과거 영수증을 재작성하지 않고 legacy_paths/path_support 호환을 갱신한다.

Spring 담당의 구체 검증 권고는 git cat-file --filters로 LF 필터 적용 원본 SHA 확인, lesson의 세 소스 API 200 및 누락 시 409, 현황판의 세 참조 파일/API, strict 문서 검사와 desktop/mobile 화면, LFS 대상 5개의 fetch/SHA 확인이다. 이는 향후 이전 시의 검사 계획이며 이번 Task에서 그 운영 검사를 수행한 결과가 아니다. 폴더의 .gitattributes도 이전 매핑에 포함한다.

복구는 매핑 파일을 기준으로 destination 해시가 이전 원본과 같고 source가 비어 있을 때만 역방향 이동한다. 작업 중 새 파일·다른 세션 변경이 생기면 덮어쓰지 않고 중단한다. DB checkpoint는 export/import 절차로 검증하고 DB volume을 폴더 정리 대상으로 취급하지 않는다. 삭제는 별도 검토이며 검증된 아카이브 이동 성공을 곧바로 삭제 승인으로 해석하지 않는다.

| 항목 | 값 |
|---|---|
| 입력 해시 | 기준 HEAD와 inventory.json의 조사 목록 식별 |
| 설정 파일 | 기존 AGENTS.md 및 team-convention, 신규 설정 변경 없음 |
| 결과 위치 | 이 디렉터리의 body.md, body.html, inventory.json, sessions.json |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 최초 계획 | 구조 실사 및 기존 세션 조율 요청 | 실제 이전·용량 개선 없음 |
| 2026-10-26 | 분류와 담당 역할 수정 | 사용자 지시: video / human_reviewed / ai_generated 및 스토리지 관리 세션 지정 | 목표 구조·담당 범위 갱신, 기존 경로/라벨 상태·원격 자원 변경 없음 |
| 2026-10-26 | 사람 검수 가중 해석 정정 | 사용자 지시: 사람 검수도 일관성을 보장하지 않음 | 검수는 provenance이며 자동 품질 우선순위·가중·재분할 근거가 아님. 기존 flags/분할 보존 |
