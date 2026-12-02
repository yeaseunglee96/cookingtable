# 다음 컴퓨터에서 이어가기 · 2026-10-27

이 문서는 현재 PC의 작업을 안전하게 보존한 인계 시작점입니다. 코드와 데이터는 작업별 branch에 있으며 master 병합·배포는 하지 않았습니다. 최종 branch/commit·복구 자료의 정확한 경로는 함께 있는 `resume-state.json`을 먼저 확인하세요.

## 1. 이 인계 자료 받기

기존 저장소가 있으면 로컬 변경을 보존하고 `git fetch origin`부터 실행합니다. 새로 받는 경우 PowerShell 예시는 다음과 같습니다. 처음부터 모든 영상·실행 파일을 다운로드하지 않도록 LFS 자동 다운로드를 잠시 끕니다.

```powershell
$env:GIT_LFS_SKIP_SMUDGE = '1'
git clone --filter=blob:none --sparse --branch docs/S15P31E109-236-pc-handoff https://lab.ssafy.com/s15-final/S15P31E109.git S15P31E109
git -C S15P31E109 sparse-checkout set docs/handoffs/S15P31E109-236
git -C S15P31E109 lfs pull --include="docs/handoffs/S15P31E109-236/*.zip" --exclude=""
python S15P31E109/docs/handoffs/S15P31E109-236/verify_bundle.py
```

기존 저장소에서는 이 branch를 읽기 위한 별도 worktree를 만들 수 있습니다. 현재 작업 디렉터리를 강제로 전환하거나 reset하지 마세요.

```powershell
git fetch origin
git worktree add --detach ../pc-handoff origin/docs/S15P31E109-236-pc-handoff
```

검사 성공 후 `coordination-public-snapshot.zip`을 별도 폴더에 풀면 역할별 공개 대화, 조율 요청·회신, 당시 workspace 규칙과 인계 도구 원본을 읽을 수 있습니다. 이 ZIP은 기록이며 자동 실행·메일 재전송 대상이 아닙니다.

## 2. 읽는 순서와 작업 선택

1. `resume-state.json`: 최종 branch/commit, 안전한 중단 지점, 각 담당자의 인계 문서 경로.
2. 선택한 역할 branch의 인계 문서: 설치·실행·복구·원본 LFS 범위.
3. `git-inventory.json`: 원격 head와 worktree 상태의 종료 시점 목록. 깨끗한 독립 작업과 과거 중복/미적용 스냅샷을 구분합니다.
4. 필요할 때만 ZIP의 조율 기록·공개 대화·AGY index를 확인합니다. 메시지가 늦게 도착했어도 오래된 지시를 현재 지시로 재실행하지 않습니다.

역할별 코드는 같은 Git 저장소의 서로 다른 branch입니다. 모든 branch를 master에 임의 병합할 필요는 없습니다. 필요한 branch만 fetch/worktree로 받고 해당 담당 문서를 따라가세요. 기존 branch가 다른 worktree에서 사용 중이면 강제로 옮기지 말고 별도 재개 branch를 만듭니다.

## 3. 모델 연구 재개

현재 우선순위는 추가 UI·계약 작업보다 실제 모델 평가입니다. 새 평가에서는 이미 보고한 107초·120초 영상 두 건을 제외한 14개 개발 영상, 정답 경계 263개를 고정했습니다.

| 14개 영상의 저장 예측 평가 | 경계 F1, ±3초 | TP / FP / FN | 짧은 경계 누락 |
| --- | ---: | --- | --- |
| baseline | 0.467914 | 175 / 310 / 88 | 46 / 106 |
| mobile | 0.501408 | 178 / 269 / 85 | 49 / 106 |
| 균등 간격 | 0.374648 | 133 / 314 / 130 | 68 / 106 |
| 고정 cosine | 0.450704 | 160 / 287 / 103 | 54 / 106 |

cosine은 개선이 없어 기각했습니다. 이는 이미 노출된 개발 데이터의 저장 예측 비교이며 새 학습·독립 최종 시험·의미 정확도·처리 속도 향상으로 해석하지 않습니다. 100개 고정 random seed 결과도 저장돼 있습니다. seed나 임계값을 정답에 맞춰 고르지 않습니다.

205프레임 문맥 라벨 후보는 중단 시점의 `portable-checkpoint.json`과 마지막 검증된 context summary를 사용합니다. 미검증/거절 응답은 검증된 샘플에 합치지 않습니다. 전체 완료와 부분 완료를 구분하며 실제 검증 개수는 `resume-state.json` 및 모델 담당 문서가 기준입니다.

AGY의 기존 PC PID·세션 ID는 이력입니다. 다음 PC에서 같은 실행 중 프로세스가 있다고 가정하지 않습니다. 사용자가 AGY를 열고 로그인한 뒤 기존 대화 복구 가능 여부를 확인하고, 불가능하면 공개 context summary·원본 SHA·PTS·이전 응답으로 명시적인 새 대화 epoch를 시작합니다. 다른 대화인데 같은 대화였다고 기록하지 않습니다. 검증된 0..N 샘플을 다시 호출하거나 오래된 미완료 요청을 자동 재전송하지 않습니다.

AI 라벨링은 문맥 유지 AGY, 모델 기반 벤치마크는 `gemini-3.8-flash` / `medium` 설정을 유지합니다. API 키는 새 PC의 개인 `.env`로 설정합니다. 기존 비용 한도를 초기화하지 않으며, 미확인 사용량을 0으로 바꾸지 않습니다. 재개는 사용자의 새 지시 후 진행합니다.

## 4. 서비스·DB·앱 복구

프런트 Git만으로 기존 HTTP request ID가 복구되지는 않습니다. 서비스 담당의 **전용 로컬 DB + 필수 artifact** 복구 bundle과 최종 composite 실행 안내를 함께 사용해야 합니다. 다음 PC에서 검증된 별도 경로/DB로 복원하고, 다른 연구·라벨 DB를 덮어쓰지 않습니다. 실행 중 PostgreSQL 데이터 디렉터리를 복사하거나 새 disposable fixture를 띄워 기존 ID가 생겼다고 가정하지 않습니다.

- B2C: 최종 Task225 branch의 `apps/b2c-mobile/PORTABLE_HANDOFF.md`에서 네 개 branch·Node/npm·19008 실행·원본 LFS 범위를 확인합니다.
- OPS: 최종 Task235 branch의 `tools/admin_dashboard/handoff/20261027/README.md`에서 열 개 작업 branch·8875 GET 전용 실행·고정 reader ZIP을 확인합니다.
- 서비스/reader: `resume-state.json`이 지정하는 service handoff에서 composite source, V1..V6 migration, DB/file bundle, 상대 경로 reader registry, 8000/8766 시작 절차를 확인합니다.

필요한 영상만 지정 경로로 `git lfs pull --include=... --exclude=""` 하세요. Node `node_modules`, Python 환경, 빌드 결과, OS별 임시 경로는 새 PC에서 정상 설치·빌드합니다. Windows junction·실행 중 PID·로그인 자격증명은 이 인계로 이동하지 않습니다.

## 5. 유지할 검증 경계

- 실제 native35 사례: 고객 요청 `85732eb3-5149-47e8-853e-7fd177e05e52`, 미검수 AI 초안 게시물 `3112e1fe-0f76-406a-bb0b-1609ffe3f8d4` revision 1. 공개 초안 11,585바이트/SHA `3ce1cc6969d4b35a2705094b8312668dee7fcadb3a444aff89f714c29d76524f`, 별도 미디어 검사 914바이트/SHA `96e703f0e54a8c6d7b421d79834ee8e7ecf943bd43b70b1fcf22e28c4efb1fa0`입니다. 새 추론·레시피 생성·사람 검수 완료가 아닙니다.
- 품질 비교: 관측 `ddc84531-5271-40ae-9dae-b2471269a4c5`의 GT19/±3초 저장 예측 6쌍은 지표별 8개 고정 조건으로 검증됐습니다. 방법/설정/모델/예측 구현은 비교 대상입니다. provider 미확인은 추론 재현성 한계이고 비용·지연·일반화 비교는 별도입니다.
- 기존 22개 run 객체·조건·사용량은 보존됐습니다. 상태 재보고는 새 실험·상태 전이가 아닙니다. 전체 registry 수와 최근 observation 반환 수를 합치지 않습니다.
- 과거 `bc6...` 실패는 이후 새 성공 사례가 나왔다고 소급 성공으로 바꾸지 않습니다. 실제 원인 미확인 범위를 유지합니다.
- MR 생성·push와 merge/Jira 완료/EC2 배포는 다릅니다. 이 인계에서 병합·배포는 하지 않았습니다.

## 6. 보관 범위

`archive-manifest.json`은 조율/공개 대화 ZIP의 SHA와 각 파일 SHA를 제공합니다. Codex 공개 user/assistant 대화와 요청·회신을 보존하며 숨겨진 추론·인증 저장소·개인 `.env`·PEM·원본 영상은 이 ZIP에 넣지 않았습니다. 필요한 영상·DB는 역할별 LFS/복구 bundle로 분리됩니다.

AGY 기록은 담당자가 저장한 공개 라벨링 교환 범위이며 전체 콘솔 덤프가 아닙니다. index에 완전 응답 보유 여부와 제외 범위를 명시했습니다. 코드를 읽는 도구와 과거 실행 스크립트는 자동 재개 명령이 아닙니다.
