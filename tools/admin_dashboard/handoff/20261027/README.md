# OPS — 다른 PC 이어가기 (2026-10-27)

이번 인수인계는 기존 결과 보존/공유만 수행했습니다. 새 UI·모델·실험·서비스 변경은 없습니다. 최신 소스는 `feat/S15P31E109-235-research-reading-clarity`; 이 문서 추가 전 head는 `a34e60489dfbc88ad2a9215d362c66fc5aaccc36`입니다. 최종 handoff commit은 이 문서를 포함한 원격 branch HEAD로 확인합니다. MR132는 target232, 모든 OPS MR은 미병합이며 Jira는 InProgress입니다. merge/deploy/EC2/CI설정 변경은 승인하지 않았습니다.

## 받아서 시작

Git/Git LFS, Python3, Node.js가 필요합니다. OPS 화면은 npm 설치 없이 동작합니다. 전체 미디어를 받지 않도록 sparse checkout과 제한된 LFS pull을 권장합니다. 기존 clone이면 먼저 개인 변경을 보존하고 새 worktree를 사용하세요.

```powershell
$env:GIT_LFS_SKIP_SMUDGE='1'
git clone --filter=blob:none --no-checkout https://lab.ssafy.com/s15-final/S15P31E109.git robotable-ops
cd robotable-ops
git config core.autocrlf false
git sparse-checkout set --no-cone /tools/admin_dashboard/ /tools/code_reader/ /tools/reports/md_report/fonts/ /docs/team-convention.md /docs/jira-merge-integration.md /AGENTS.md /.gitattributes
git checkout feat/S15P31E109-235-research-reading-clarity
git lfs pull --include="tools/admin_dashboard/**"
python tools/admin_dashboard/serve_runtime.py --port 8875
```

열기: http://127.0.0.1:8875/#research 또는 #runtime. `serve_runtime.py`는 loopback8875/static allowlist/기존127.0.0.1:8000 고정 GET proxy만 제공합니다. 기존 `serve.py`는 기본 Git fetch/pull이 있으므로 자동 실행하지 마세요. 이 인수인계는 서비스/DB를 기동하거나 worker를 실행하지 않습니다.

새 PC의 서비스8000 및 전용 PostgreSQL/결과파일 이전·복구는 서비스 담당 인수인계를 따릅니다. 이 소스 branch만 받아서는 기존 실행중 DB·private artifacts가 이동하지 않습니다. 서비스 담당 브랜치의 단일 최신HEAD가 현재 로컬 composite 실행상태 전부와 같다고 추정하지 마세요. 모델/서비스/B2C Task branch와 composite pinned worker/DB 복구 순서는 서비스 handoff가 권위입니다. 새 PC에서 외부 origin/포트/보안 allowlist를 임의로 확장하지 마세요.

OPS 인증은 승인된 로컬 서비스의 최소 read-only OPS 계정을 정상 폼에 입력합니다. 브라우저 메모리만 사용하고 bundle/문서/URL/localStorage에 비밀번호를 넣지 않습니다. 공용 fixture/worker 권한을 복사하지 마세요. 인증 전 미연결 설명은 정상 상태이며 화면을 위해 인증을 우회하지 않습니다. `.env`, API키, SSH키, DB인증/덤프는 이 묶음에 없습니다.

## Task 의존 순서와 원격 확인

`branch-audit-before-handoff.json`은 아래10개 branch의 실제 local/remote 전체SHA가 일치한 시점입니다. 최종235는 이 handoff commit이 추가됩니다.

| 순서 | Task / MR | 의존 대상 |
|---|---|---|
|1|211 /105|기존 redesign 기반 로컬 runtime observer|
|2|213 /108|211, service214 research GET|
|3|220 /117|213, service218 storage health|
|4|222 /119|220, 역사 provenance/10분환산 범위|
|5|224 /120|222, 연구 관측 설명|
|6|227 /124|224, 연구 worksheet/역할 pipeline|
|7|230 /126|227, 메뉴 현재/과거 구분|
|8|231 /128|230, service228 publication projection|
|9|232 /130|231, service233 metric-specific comparisons|
|10|235 /132|232, 방법/값/척도 차트 가독성|

최신235는 위 OPS 변경을 포함합니다. 중간 branch를 임의 merge/cherry-pick하여 gate/reader pins를 덮지 마세요. source pin은 각 Task frozen snapshot으로 따로 유지합니다. remote 비교 예:

```powershell
git rev-parse HEAD
git ls-remote origin refs/heads/feat/S15P31E109-235-research-reading-clarity
```

## 고정 reader 재구성

`frozen-readers.zip`은 10개 Task의 선언된 source/lesson 원본 바이트입니다. 일반 checkout의 newline 변환이나 최신파일로 과거 pin을 다시 계산하지 않도록 ZIP에 보존했습니다. `frozen-readers-index.json`에 각 파일 SHA·snapshot digest·원래 root를 기록했습니다. 기존 PC roots는 변경하지 않았습니다. `.zip`은 binary Git object, `.png`는 기존 LFS 규칙으로 공유합니다.

사용자가 고른 **새 빈 디렉터리**에만 복원하세요. 예시 `reader-snapshots-new`가 이미 있으면 다른 새 이름을 쓰고 과거 파일을 덮어쓰지 마세요.

```powershell
python -m zipfile -e tools/admin_dashboard/handoff/20261027/frozen-readers.zip reader-snapshots-new
```

각 `reader-snapshots-new/S15P31E109-NNN`은 source 경로와 해당 lesson을 포함한 read-only root입니다. 서비스 소유 Task215 code-reader `feat/S15P31E109-215-code-reader-editor` / `50100f4237926862f705b942e2ced1657f043ed9`의 `--lesson-worktree JIRA_KEY=ABSOLUTE_PATH`에 각 root를 등록합니다. 기존 등록을 지우지 마세요. 새 PC에 별도 reader checkout/worktree를 준비한 뒤 예시:

```powershell
# reader215 checkout에서 실행; 실제 새 PC 절대경로로 치환
python tools/code_reader/server.py --port 8766 --lesson-worktree S15P31E109-235=C:/work/robotable-ops/reader-snapshots-new/S15P31E109-235
```

여러 Task는 옵션을 반복합니다. shared reader 관리/재시작은 서비스 담당과 조율합니다. 구버전 base reader는 이 옵션이 없으므로 최신215를 사용합니다. http://127.0.0.1:8766/read/S15P31E109-235 및 `/api/code-reading/v1/walkthroughs/S15P31E109-235/sources/chart`에서 digest/SHA/줄범위를 확인합니다. mismatch409는 실패로 남기고 핀을 임의 재계산하지 마세요. 실제 이 PC에서는 235 manifest/page+7sources200/fullrawSHA/ranges PASS했습니다. 복원은 새 PC에서 아직 실행하지 않았습니다.

## 실제 결과와 역사/미측정 경계

- Task235: 79Node+11Python=90PASS. 실제1440x1000desktop/390x844mobile;3방법/값/0–1척도 표시·미측정≠0·표선택 보존. 이미지의 값은 그 시점 저장 결과이며 현재 API 수치라고 주장하지 않습니다.
- Task232: 실제6개 저장 GT19/±3초 품질 비교만8불변조건으로 검증했습니다. method/config/model/예측구현은 treatment, 분모규칙은 예측수동일성이 아닙니다. providerunknown은 추론재현성 한계로 남고 legacyfalse/다른 지표gate는 보존합니다. semantic/human/final/causal 품질 승격이 아닙니다.
- Task231: native35 AI 게시rev1/35미검수 samples/11585bytes와 미디어rev8/120CPUframes/914bytes를 별도 표시했습니다. 기존 AGY draft 게시이며 새추론/사람검수가 아닙니다. 당시ID/해시는 기존 verification proof에 있습니다. 재게시/새 grant/새 job은 하지 마세요.
- 역사43영상/77순위, research snapshot, 실제 runtime은 서로 다른 모집단/clock입니다. source/producer/DB/API 관측시각을 섞지 마세요. server300s 전체 aggregate만 throughput으로 쓰고 recent50행으로 전체처리량을 계산하지 않습니다. E2E(SQL acceptance→publication), queue wait, probe/decode/process, receipt history는 다른 범위입니다. bounded decode는 fullvideo/model/S4전체시간이 아닙니다.
- service/research reset 및 이후 실제 상태는 서비스 handoff가 권위입니다. 과거 v3/v9/v11/메시지를 현재라고 다시 import/게시하지 않습니다. 한국어 current-summary080402 원본은 `??`로 손상되어 UI에 반영하지 않았습니다.

## 화면·평가 증거와 남은 일

`screenshots/` 6개는 실제 과거 화면입니다. 차트235 desktop/mobile, 품질232 desktop/mobile, publication231, pipeline227을 선택했습니다. screenshot 촬영시점과 독립성을 `evidence-index.json`에 구분합니다.

`review-and-historical-receipts.zip`에는 원문 리뷰3개·기존MR본문·이전 미채택 Task213 관측3개를 바이트 그대로 보존합니다. blind230은 DOM/accessibility3메뉴이며 screenshot 파일/인증후검증이 없습니다. blind235는 no-brief Luna가3방법/값을 식별했지만 tab ownership 제한후 **image-only** 대체평가입니다. DOM/mobile/상호작용/과학적검증 PASS로 확대하지 않습니다. 큰 UX 개선/새 기능은 보류 상태입니다.

현재 변경은 handoff 추가뿐이며 기존235 reader의 pinned7파일은 바꾸지 않았습니다. 원래 미추적3파일 `verification/task213-{artifact-observation,coordination-observation,v2-view-mapping}.json`은 최신자료로 채택하지 않고 로컬에 보존합니다. 그 원본은 ZIP에도 포함돼 다른 PC로 이동할 수 있습니다. privateenv/videos/DB/artifacts는 의도적으로 이 branch에 넣지 않았습니다. 새 PC에서 필요하면 담당자의 별도 비밀보존/DB이전 지침을 따르세요.

최종MR132/이전MR은 미병합입니다. 최종title/body push option은 제출했으나 인증된 GitLab Draft flag/본문렌더링의 독립 readback은 미확인입니다. 포팅 중 남은 일은 서비스/DB복구→정상OPS로그인→현재GET확인→필요시기존검사뿐이며 새 실험은 시작하지 않습니다.

검사가 필요할 때(코드/환경 변화가 있을 경우만):

```powershell
node --test tools/admin_dashboard/test_chart_readability.js tools/admin_dashboard/test_metric_comparison.js tools/admin_dashboard/test_contextual_publication.js tools/admin_dashboard/test_navigation_scope.js tools/admin_dashboard/test_runtime_contract.cjs tools/admin_dashboard/test_storage_health.cjs tools/admin_dashboard/test_research_contract.cjs tools/admin_dashboard/test_research_view.cjs tools/admin_dashboard/test_research_sheet.cjs
python -m unittest discover -s tools/admin_dashboard -p 'test_*.py'
```

이 포장작업은 기존90PASS를 다시 실행하지 않았습니다. ZIP/rawSHA 및 LFS/비밀 검사, 원격HEAD 확인만 추가했습니다.
