# 로보터블 관리자 대시보드

팀 전용 관리자 화면입니다. 팀 서버 **https://k15e109.p.ssafy.io/admin/** 에 올라가 있고, Nginx 비밀번호로 막혀 있습니다(계정은 팀 안에서 직접 전달, 저장소에 없음).

2026-10-30 S15P31E109-245에서 Material 3 기준으로 새로 만들었습니다. 이전 검정 화면(로컬 실행 관측·과거 스냅샷)은 커밋 `682a4853b`까지의 이 폴더에 있고, 그때의 근거는 `handoff/`, `verification/`에 그대로 둡니다.

## 화면

| 순서 | 화면 | 보는 것 | 데이터 |
|---|---|---|---|
| 01 | 개요 | 지금 도는 Pod와 비용, axMap 유효 선점, 커밋을 영역별로 묶은 카드(30초마다 다시 읽음), 최근 실험 | `live/overview.json`(아래 `collect_overview.py`가 씀, 실제 값) |
| 02 | 방법론 | 좌우 나눔 레이아웃(왼쪽 제목·요약·목차 고정, 오른쪽 본문만 스크롤). S1~S4를 나눈 이유와 KTS·창 변화·TCN·S2 마진/안전망·채점 방법 설명 글(구글 블로그 모양, LY 기술 블로그식 빌드업). 도식 6개는 팀 SVG 규약(`data-step`·`data-label`·`flow-line`)으로 단계 재생 2026-11-10부터 예전 「방법 평가」 화면의 방법 11개(무엇을 하나·무엇으로 쟀나·점수 읽는 법·결과·장점·한계)도 이 글의 「방법별 결과」 두 절로 들어왔고, 두 설명이 다르게 적은 곳은 글 끝 표에 모았다. 예전 주소 `#/methods`는 이 글로 넘어온다 | `story.js`(손으로 쓴 글), `story_methods.js`(방법별 결과 절을 만듦), `method_cards.js`(방법별 수치, 근거 파일에서 손으로 옮김) |
| 03 | 영상과 라벨 | 맨 위 「오늘 라벨링」(2026-11-10 팀 라벨링: 영상마다 맡은 사람·제출 여부·모인 라벨 수, 사람별 남은 영상. 라벨 내용과 AI 결과는 싣지 않음), 라벨 진행 비율, 수집자·상태로 거른 영상 목록 | `live/labeling.json`(아래 `collect_labeling.py`가 씀), `video/manifest.csv`, `Dataset/manifest.csv`, 영상 폴더의 라벨 파일 이름 |
| 04 | 실험 기록 | 주제별 큰 카드, 검색, 행 목록 → 읽기 화면 | `experiments/index.csv`, 실험 폴더 README·`report/body.md` |
| 05 | 실험 나무 | 3일 자율 실험(2026-11-11~13)의 장부를 왼쪽 뿌리 → 오른쪽 가지·마디로 자라는 가로 나무로 봄(S15P31E109-771). 정점에는 마디 ID(`4-25`)만 쓰고 상태 여섯 가지(실행 중·판정 대기·통과·부분 통과·기각·취소·대기·보류)를 색·기호·테두리 모양으로 구분. 마우스를 올리거나 키보드로 고르면 이름·상태·한 줄 결과·Jira가 뜨고, 누르면 오른쪽(좁은 화면은 아래) 판에 가설·통과 기준·결과·판정 이유와 Jira·브랜치·MR·결과 커밋 링크. 끌어서 옮기기·휠·단추로 확대, 범례를 눌러 상태로 거르기, 화살표 키로 이동. `#/tree?open=<마디 ID>`로 그 마디를 연 채 엶 | `tree_data.js`(아래 `build_tree.py`가 장부 브랜치의 `TREE.md`·`JIRA_MAP.md`·`tree.json`으로 만듦) |
| – | 선점 현황 | axMap 장부로 지금 작업 중·반납 안 됨·영역별 활발함·최근 흐름을 봄. 읽기 전용 | `live/overview.json`(`collect_overview.py`가 5분마다 장부를 읽음) |
| 07 | 서버 상태 | 앱 서버 CPU·메모리·디스크(지금과 24시간), 판독 Pod 켜짐·GPU·시간당 비용, 판독 진행 중·성공·실패와 실패 이유·속도, Runpod 오늘·이번 주 사용액(15초마다 다시 읽음, 못 읽은 칸은 "수집 실패: 이유"). 아래에 공개 경로 6곳 응답 확인 | `live/server.json`(`tools/server_monitor/collect_server.py`가 30초마다 씀, 실제 값) + 실시간(브라우저) |
| 08 | 작업 상황 | 위는 상황판(목표·합격선·다음에 정할 것·세션별 진행), 아래는 작업 관리자(PC와 팀 서버의 CPU·메모리·GPU, 명세가 붙은 작업의 이름·목적·맡은 이·경과, 명세 없이 CPU 3% 이상 쓰는 프로세스). 10초마다 다시 읽음 | `live/state.json`(아래 `tools/job_monitor`가 씀, 실제 값) |
| 09 | 참여 모집 | 관리자 권한으로 예약자·남은 영상 편수·연결된 영상·두 축 별점·수정 전후 근거를 실시간 조회. 운영자가 근거와 이유를 적어 우수 참여자를 최대 5명 선정·취소. 예약 편수 기준 보상 예산 상한 미리보기 | `GET /api/app/v1/admin/participation`, `POST/DELETE .../selections/{registrationId}` (`Caller.Admin`, 서버 응답은 `no-store`) |
| 10 | 리워드 | 모집 참여자의 지급 대기 영상 카드(B안). 상단 상태 칸(판독 중·지급 대기·보류·보낼 것·받음·거절, 누르면 그 상태 목록). 카드를 누르면 전체 화면 검토(영상 + 단계 타임라인, 지급·보류·거절, 단축키 J 다음·K 이전·P 지급·H 보류·Esc 닫기). 아래 「보낼 것」은 지급했지만 아직 안 보낸 영상을 사람별로 묶어 네이버페이 송금 뒤 [보냄 기록], CSV 내려받기(브라우저에서 만듦). 1편 10,000원, 1인 최대 3편(S15P31E109-931) | `GET /admin/api/rewards?state=`, `POST .../{recordId}/pay·hold·reject·reopen·sent` (Nginx Basic 인증 → app-service 내부 키, 서버는 S15P31E109-930) |

### 리워드 화면(`rewards.js`)

- 이름·전화번호는 서버 응답으로만 읽고 브라우저 저장소·URL에 쓰지 않습니다. 연락처가 지워진 사람(2026-12-01 이후)은 「연락처 삭제됨」으로 보입니다. CSV는 운영자가 [목록 내려받기]를 눌렀을 때만 브라우저 안에서 만듭니다.
- [지급]은 확인 창 한 번 뒤 바로 앱에 반영됩니다. 409 `cap_reached`는 「이 사람은 이미 3편을 받았어요」, 그 밖의 오류는 서버 메시지와 함께 알립니다. 거절은 사유(1~200자)가 필수입니다.
- 서버 없이 화면만 볼 때: `python tools/admin_dashboard/serve.py` 뒤 `http://127.0.0.1:8876/?mock=rewards#/rewards`. 목업은 주소가 127.0.0.1·localhost일 때만 켜지고, 운영 주소에서는 `?mock`을 붙여도 실제 API만 부릅니다. 목업 서버도 3편 상한·거절 사유 필수 규칙을 따릅니다.
- 시험: `node tools/admin_dashboard/test_rewards.cjs`(사람별 묶기·상태 개수·CSV, 호출 모양, 지급 성공·3편 상한, 권한 거부, 목업 제한).

### 참여 모집 화면의 개인정보와 권한

`#/recruitment`는 앱 서버의 관리자 전용 API를 호출합니다. 브라우저가 `/app/`에서 관리자 계정으로 로그인해 받은 갱신 쿠키를 이용해 접근 토큰을 메모리에서만 받고, `Authorization: Bearer`로 요청합니다. 로그인하지 않았거나 관리자 권한이 없으면 예약자 연락처를 표시하지 않습니다. Nginx의 `/admin/` 비밀번호만으로 앱 서버 관리자 권한을 얻지는 않습니다.

신청자 이름·전화번호·이메일과 접근 토큰은 `data.js`, `live/*.json`, 브라우저 저장소, URL에 쓰지 않습니다. 서버가 연락처를 2026년 12월 1일 00시(한국 시각)에 폐기하면 화면에도 폐기 상태가 표시됩니다. 우수 선정 시 운영자는 실제 수정 전후 자료를 검토하고 근거 한 건과 10자 이상 판단 이유를 기록합니다. 선정·취소는 감사 이력만 남기며 보상 발송이나 결제를 실행하지 않습니다. 예산표는 예약 편수 기준 최대치이므로 실제 지급 대상 목록으로 쓰지 않습니다.

- 읽기 화면은 구글 블로그 형태입니다: 위치 표시, 큰 제목, Jira·날짜·상태 줄, 720px 한 단 본문, 왼쪽 목차(지금 읽는 절만 흰 알약으로 띄움). 글 안 상대 링크와 그림은 GitLab 원문으로 엽니다.
- 숫자는 저장소 파일을 그대로 옮긴 것입니다. 개인 사람 검수, AI 초안, 팀 결정 전 제안을 구분해 적고 섞지 않습니다.

## 디자인

- Material 3 색 역할·모양(모서리 8/12/16/28)·상태 표현을 따릅니다. Material 홈페이지처럼 왼쪽에 내비게이션 레일이 늘 보이고, 항목에 마우스를 올리면 옆에 그 화면의 세부 메뉴(절 바로 가기, 실험 주제 거르기)가 반투명 유리 판으로 펼쳐집니다. 휴대폰에서는 레일이 아래 막대로 바뀝니다. 밝게/어둡게/자동은 오른쪽 아래 구석에서 고릅니다.
- 글꼴: 라틴은 **Google Sans Flex**(구글 블로그 계열, OFL 1.1, fontsource 5.3.2 latin), 한글은 **LINE Seed Sans KR**(OFL 1.1, seed.line.me 2023-09-06 배포본). 둘 다 `assets/fonts/`에 묶어 서버 CSP(`font-src 'self'`)를 지킵니다. 출처는 `assets/SOURCE.md`.
- 기능이 다르면 모양도 다르게: 이동은 행·큰 카드, 거르기는 칩, 하나 고르기는 분할 단추, 행동은 둥근 버튼, 상태는 누를 수 없는 배지입니다. 영어 대문자만 쓰는 머리말은 쓰지 않습니다.

## 만들기·미리보기·올리기

```sh
python tools/admin_dashboard/build_data.py          # data.js 다시 만들기(모델 호출·LFS 내용 읽기 없음)
python tools/admin_dashboard/serve.py               # http://127.0.0.1:8876/ (서버와 같은 CSP 헤더)
K15_KEY=<서버 키 경로> bash tools/admin_dashboard/deploy.sh
```

`deploy.sh`는 `/var/www/admin_dashboard/`를 새 판으로 바꾸고 이전 판을 `/var/www/admin_dashboard.bak-<시각>/`로 남깁니다. 수집기 폴더가 있으면 `/var/www/admin_dashboard/live` → `/var/lib/robotable-monitor/live` 링크를 다시 겁니다. Nginx 설정(`/admin/` 블록)은 `infra/network/server/nginx/snippets/k15e109-web.conf`가 원본이며 담당은 진미리님입니다. 비밀번호 파일은 서버의 `/etc/nginx/k15e109-admin.htpasswd`에만 있습니다.

## 실험 나무 자료(`build_tree.py`)

실험 나무 화면은 `tree_data.js` 하나만 읽는다. 이 파일은 `build_tree.py`가 장부 브랜치 `docs/S15P31E109-563-experiment-tree`의 `docs/experiment-tree/20261111/` 세 파일로 만든다. 장부 파일은 읽기만 하고 고치지 않는다.

- `TREE.md`(원본): 마디 칸(부모·상태·가설·통과 기준·결과·판정과 이유·결과 커밋)을 그대로 옮긴다. 다른 두 파일과 어긋나면 이쪽을 따른다.
- `JIRA_MAP.md`: 마디별 브랜치·MR·결과 커밋과 커밋의 역할(결과, 실행 전 고정, MR 병합).
- `tree.json`: 장부에 Jira 줄이 없는 마디의 Jira 키를 채운다.

상태 색은 장부의 상태 칸과 판정 칸 맨 앞 굵은 글로 정한다(`classify`): 상태가 실행 중 → 실행 중, 판정 대기 → 판정 대기, 상태에 "취소" → 기각·취소, 판정이 "부분 통과"로 시작 → 부분 통과, 판정이 통과·측정 끝·"쓸 수 있다"로 시작하거나 "확인할 후보" → 통과, 판정에 기각·채택 없음·채택 안 함 → 기각·취소, 대기·보류 → 대기·보류. 장부 「조율 상태」에 "연 마디 `ID` \"이름\""으로만 적히고 「마디 목록」에 칸이 아직 없는 마디(예: 막 연 `4-25`)는 실행 중으로 넣고, 부모가 적혀 있지 않아 ID 앞자리 가지 아래에 두며 화면에 그렇게 적는다(`pending_from_coord`). 화면의 판정 글은 장부 글을 그대로 보여 주므로 분류가 거칠어도 원문을 확인할 수 있다. 원격에서 지워진 브랜치(병합 뒤 삭제)는 `git ls-remote`로 걸러 링크 대신 "원격에서 지워짐"으로 적는다.

```sh
python tools/admin_dashboard/build_tree.py --fetch          # 장부 브랜치를 받아 다시 만들기(LFS 내용은 받지 않음)
python tools/admin_dashboard/build_tree.py --dir <장부 폴더>  # 이 PC의 장부 worktree를 그대로 읽기
```

`build_data.py`도 끝에서 이 변환을 한 번 부른다(장부 브랜치를 못 읽으면 이전 `tree_data.js`를 둔다).

## 실험 나무 화면 갱신 절차(사용자 지시 2026-11-13, S15P31E109-771)

- **언제:** 장부(`TREE.md`)에 가지나 마디가 새로 생기거나, 마디의 상태·판정이 바뀔 때마다. 조율 세션이 장부를 push한 직후에 한다.
- **무엇을, 어떻게:** 갱신할 때마다 **새 MR 하나**를 만들고 본문을 채워 **GitLab에서 병합**한 뒤 운영에 배포한다. 로컬에서 master로 병합해 직접 push하지 않는다. 아래 명령 한 줄이 이 일을 차례로 한다.

```sh
K15_KEY=<서버 키 파일 경로> bash tools/admin_dashboard/update_tree.sh S15P31E109-<번호> "<무엇이 바뀌었나 한 문장>"
#  예) ... update_tree.sh S15P31E109-563 "마디 4-25를 닫고 판정을 넣음"
bash tools/admin_dashboard/update_tree.sh S15P31E109-563 "확인" --dry-run   # 장부와 master 자료가 다른지만 본다(MR 안 만듦)
```

  1. `origin/master`와 장부 브랜치를 받는다(LFS 내용은 받지 않음).
  2. master의 `build_tree.py`로 `tree_data.js`를 임시 폴더에 새로 만든다. master의 자료와 같으면(만든 시각만 다르면) MR을 만들지 않고 끝낸다.
  3. 임시 색인으로 `origin/master` 위에 `tree_data.js` 한 파일만 바꾼 커밋을 만들고 새 브랜치 `docs/S15P31E109-<번호>-tree-refresh-<시각>`으로 push해 MR을 만든다. 제목은 `S15P31E109-<번호>: 실험 나무 화면 자료를 장부 최신으로 갱신함(<한 문장>)`이고 `tools/title_policy/check.py`로 검사한다. 본문(무엇을 왜·바뀐 것·확인한 것·한계, 마디 수와 상태별 수, 장부 커밋)을 채운다. 작업 폴더를 바꾸지 않으므로 어느 worktree에서 돌려도 된다.
  4. `glab mr merge`로 GitLab에서 병합하고 MR 상태가 `merged`인지 다시 읽는다(`GITLAB_TOKEN`은 비우고, `glab auth login`은 하지 않는다).
  5. 병합된 master의 대시보드 폴더를 `git archive`로 꺼내 `deploy.sh`로 배포한다. `K15_KEY`가 없거나 셋째 인자로 `--no-deploy`를 주면 병합까지만 한다.
- **확인:** 운영 https://k15e109.p.ssafy.io/admin/#/tree 머리말의 「자료 기준: 브랜치 … 커밋 …」이 방금 push한 장부 커밋이고, 「화면 자료를 만든 시각」이 방금인지 본다.
- 화면 코드(`tree_view.js`·`tree.css`·`build_tree.py`)를 고칠 때는 이 스크립트가 아니라 보통 작업처럼 Jira 작업·브랜치·MR을 만든다.

## 라벨링 현황 수집기(`collect_labeling.py`)

영상 화면의 「오늘 라벨링」 값은 PC에서 도는 `collect_labeling.py`가 만든다. 읽는 것은 둘뿐이다.

- 배정표: 작업 폴더의 `drafts/20261110_labeling_assignment.md`(저장소 밖)의 「클립 | 구분 | 라벨러 …」 표. 누가 어떤 영상을 맡았는지.
- 원격 브랜치의 **파일 이름**: `video/ek100_review/` 아래 CSV 가운데 이름에 클립 ID와 `label`(또는 `labels`)이 들어 있으면 그 영상의 제출로 본다(`.ai-draft.csv` 제외). 사람마다 이름을 다르게 붙여서 순서는 따지지 않는다(`<클립>_labels_<이름>.csv`, `labels_<이름>_<클립>.csv`, `<클립>_<이름>_label.csv` 모두 인정). 누구 것인지는 파일 이름 → 브랜치 이름 → 커밋 작성자 순서로 배정표의 이름(또는 `collect_labeling.py`의 `ALIASES` 영문 표기)과 맞춘다. 끝내 못 맞춘 파일은 버리지 않고 화면의 「확인 필요」 표에 파일 이름·브랜치·사유로 보인다. 오늘 배정표에 없는 영상의 라벨 파일은 개수만 센다. 제출 시각은 그 파일이 올라온 커밋 시각이다.

라벨 파일의 내용(단계 이름, 나눈 시각)과 AI 초안(`*.ai-draft.csv`)은 열지 않는다. 아직 라벨링하지 않은 사람이 다른 사람의 라벨이나 AI 결과를 보면 서로 영향을 받지 않은 라벨이 아니게 되기 때문이다. `labeling.json`에는 클립 이름, 사람 이름, 제출 여부, 제출 시각, 개수만 들어간다.

```sh
python tools/admin_dashboard/collect_labeling.py --once            # 한 번만(live/labeling.json)
python tools/admin_dashboard/collect_labeling.py --every 120 --push  # 2분마다 git fetch 후 다시 세고 팀 서버로 전송
python -m unittest tools/admin_dashboard/test_collect_labeling.py    # 배정표 읽기·제출 판단·내용 미포함 시험(10개)
```

- 서버로 보내는 길은 개요 수집기와 같다(ssh로 서버의 `monitor.py receive`, 받는 이름 목록에 `labeling.json` 추가). 서버 수집기를 이 판으로 갱신해야 받는다(`tools/job_monitor/install_server.sh`).
- `git fetch`는 LFS 내용을 받지 않는다. 받기에 실패하면 이 PC에 마지막으로 받아 둔 브랜치로 세고 화면에 그렇게 적는다.
- 저장 파일(`<클립>.project.json`)만 올리고 CSV로 내보내지 않은 라벨은 「라벨 저장됨(CSV 제출 전)」으로 따로 세고 끝낸 것으로 본다. 저장 파일은 다른 브랜치에도 딸려 있어 이름만으로는 누구 것인지 알 수 없으므로, 주인이 확인된 브랜치만 `collect_labeling.py`의 `SAVED_BRANCHES`에 적는다(지금은 장효준의 `exp/S15P31E109-524-labels-janghyojoon`).
- 배정표가 「(이름 제출됨)」이라고 적었는데 원격에 그 사람의 파일이 없으면 「배정표에만 제출」로 따로 보이고 제출 수에 넣지 않는다.
- 수집기가 10분 넘게 값을 쓰지 않으면 화면이 멈췄다고 알린다. 현황 파일이 없으면 「0건」이 아니라 「읽지 못했습니다」로 보인다.

## 개요 수집기(`collect_overview.py`)

개요 화면의 값은 이 PC에서 도는 수집기 하나가 모읍니다. 읽기만 하며 Pod를 만들거나 끄지 않습니다.

```sh
python tools/admin_dashboard/collect_overview.py --once         # 한 번만
python tools/admin_dashboard/collect_overview.py --summaries --push   # 60초마다, 영역별 Claude 요약(유료) 포함, 팀 서버로 전송
python -m unittest tools/admin_dashboard/test_collect_overview.py
```

- Pod는 60초, 청구는 10분, git·선점은 5분마다 읽습니다. 키(`RUNPOD_API_KEY`, `ANTHROPIC_API_KEY`)는 수집기에서만 쓰고 `overview.json`에는 넣지 않습니다.
- 커밋은 고친 파일 경로로 영역을 정합니다(`AREAS`). `experiments/index.csv`처럼 거의 모든 커밋이 건드리는 파일은 빼고, 경로로 못 정하면 같은 티켓의 다수 영역을 따릅니다.
- 요약은 `claude-haiku-5-5`로, 새 커밋이 있는 카드만 카드당 1시간에 1번, 하루 96번까지 호출합니다. 실패도 호출 한 번으로 셉니다. 입력은 커밋 제목뿐이고, 화면에 AI 작성 표시와 원자료 링크를 함께 붙입니다.
- 구역마다 `state`로 「읽지 못함」을 구분합니다. 수집기가 5분 넘게 멈추면 화면이 지금 값이 아니라고 알립니다. Pod 종료 예상은 근거 기록을 찾지 못해 「모름」으로 표시합니다.
- `--push`를 붙이면 매 회차 값을 ssh로 팀 서버의 `monitor.py receive`에 보냅니다(`~/.robotable-monitor.json` 사용, 새 포트 없음). 서버의 `live/overview.json`을 화면이 읽습니다. PC나 수집기가 멈추면 서버 화면에 멈췄다고 표시됩니다.

## 작업 관리자 수집기(`tools/job_monitor`)

작업 상황 화면의 값은 `tools/job_monitor/monitor.py` 하나가 모읍니다. 서버에 새 포트를 열지 않고 ssh만 씁니다.

| 어디서 | 무엇이 | 하는 일 |
|---|---|---|
| 팀 서버 | systemd 서비스 `robotable-monitor`(`monitor.py serve --every 5`, CPU 5%·메모리 128MB 제한) | 5초마다 서버를 재고, PC가 보낸 `pc.json`·`status.json`과 합쳐 `/var/lib/robotable-monitor/live/state.json`을 씀 |
| PC | 예약 작업 `RobotableMonitorPush`(`monitor.py push --every 5`, pythonw) | 5초마다 PC를 재서 ssh로 서버의 `monitor.py receive`에 보냄. 끊기면 30초 뒤 다시 붙음 |
| 서버 `receive` | ssh 표준 입력 | `pc.json`·`status.json` 두 이름만, 2MB 미만 JSON 객체만 씀 |

무거운 작업은 명세를 붙여 실행하면 화면에 이름·목적·맡은 이가 같이 보입니다.

```sh
python tools/job_monitor/monitor.py run --name "<무엇>" --purpose "<왜>" --owner "<사람·세션>" --goal "<큰 질문>" -- <명령>
python tools/job_monitor/monitor.py attach --pid <PID> --name ... --purpose ... --owner ...   # 이미 도는 작업
python tools/job_monitor/monitor.py sample                                                      # 지금 상태 한 번(점검)
python -m unittest tools/job_monitor/test_monitor.py                                            # 가리기·attach 끝남 시험(9개)
K15_KEY=<서버 키 경로> bash tools/job_monitor/install_server.sh                                  # 서버 설치·갱신
```

- 명세는 작업 등록 폴더(`ROBOTABLE_JOBS_DIR`, 기본 `~/.robotable-jobs`, 서버 `/var/lib/robotable-monitor/jobs`)에 JSON 한 개씩 둡니다. 끝난 지 6시간이 넘으면 화면에서 빠집니다.
- `attach`한 작업은 종료 코드를 알 수 없습니다. 프로세스가 처음 안 보인 때를 명세의 `ended`로 적고 「끝남(종료 코드 모름)」으로 보이며, 6시간 뒤 화면에서 빠집니다. `run`으로 띄운 작업의 프로세스가 기록 없이 사라지면 「프로세스 없음」입니다.
- PC 설정(키 경로·서버 주소·상황판 파일)은 저장소 밖 `~/.robotable-monitor.json`에만 둡니다. 윈도우는 psutil이 필요합니다(공용 가상환경에 있음).
- 화면에 보내는 명령 줄(등록 작업과 등록 안 된 프로세스, 300자까지)은 `redact()`가 가립니다. 가리는 대상은 `-i <경로>`, `*.pem` 경로, 이름에 key가 든 경로, `…KEY=`·`…TOKEN=`·`…PASSWORD=`·`…SECRET=`의 값, `--token`·`--password`·`--secret`·`--api-key` 뒤 값이며 모두 「…」로 바꿉니다. 명세 파일 원본은 그대로입니다. 이 목록에 없는 모양의 비밀은 가려지지 않으니, 비밀 값을 명령 인자로 넘기지 마세요.

## 서버 화면 수집기(`tools/server_monitor`, S15P31E109-847)

팀 서버에서 systemd 서비스 `robotable-server`로 돌며 30초마다 `/var/lib/robotable-monitor/live/server.json`을 씁니다. 화면은 `/admin/live/server.json`으로 읽습니다(기본 인증 뒤).

```sh
K15_KEY=<서버 키 경로> bash tools/server_monitor/install_server.sh   # 권한(grants.sql)·수집기·서비스 설치·갱신
python -m unittest tools/server_monitor/test_collect_server.py
```

- 앱 서버 자원은 `/proc`와 디스크 통계에서 직접 잽니다. 24시간 기록은 5분 평균 288칸이고 `/var/lib/robotable-monitor/server_history.json`에 남아 재시작해도 이어집니다.
- 판독 Pod 켜짐은 판독 주소(`/etc/robotable-monitor/server.env`의 `READER_BASE_URL`, 설치 때 app-service 설정에서 주소만 옮김)에 키 없이 GET을 보내 401·200이면 켜짐, 404·502·연결 실패면 응답 없음으로 봅니다.
- GPU·시간당 비용·사용액은 Runpod REST(`api.runpod.io/v2/pods`, `/v2/billing`)를 읽습니다. 키는 `/etc/robotable-monitor/runpod.env`(root:robotable-monitor 640, 읽기 전용 키 `dashboard-readonly`)에서 systemd가 넣고, 파일이 없거나 거부되면 화면에 이유가 나옵니다. 키 값은 출력·기록·커밋하지 않습니다.
- 판독 Pod GPU(S15P31E109-851)는 같은 키로 Runpod GraphQL `pod.latestTelemetry.averageGpuMetrics`를 30초마다 읽습니다(키에 GraphQL 읽기 권한 필요, 지금 키는 `dashboard-readonly-gpu`). GPU 사용률과 함께 보이는 `memoryUtilization`은 VRAM 점유율이 아니라 **메모리 대역폭 사용률**입니다. VRAM 점유량(GB)은 API에 필드가 없어 판독 서버 쪽에서 따로 모아야 합니다.
- 판독 처리는 새 분석 경로 `robotable_service.request`(`recipe-steps-v1`)와 그 경로에 묶이지 않은 이전 `app_service.step_read`를 더합니다. 새 경로 실패(예: `recipe_process_uncertain`)는 판독 행이 생기지 않아 통계 화면(`tools/stats_monitor`)에는 잡히지 않습니다. DB에는 읽기 전용 역할 `robotable-monitor`로만 붙고 `grants.sql`이 필요한 열만 엽니다.

## 파일

| 파일 | 내용 |
|---|---|
| `index.html`, `app.css`, `app.js`, `theme.js`, `story.js` | 화면과 방법론 글. 인라인 스크립트 없음(서버 CSP `script-src 'self'`) |
| `widgets.js`, `widgets.css` | 위젯 에셋(지금 상태를 한눈에 보는 카드). 서버 화면 「한눈에」에서 쓴다. 언제 쓰는지는 `DESIGN_SYSTEM.md` 9절 |
| `server_view.js`, `server.css` | 서버 화면의 지표 격자(시안 A 벤토 「자세히」와 위젯 「한눈에」). `live/server.json`의 실제 값만 쓰고, 못 읽으면 수집 실패와 이유를 보인다. 그래프는 칸의 실제 크기로 다시 그린다 |
| `jobs_view.js`, `jobs.css` | 작업 상황 화면(08). `live/state.json`만 읽고, 모든 글은 이스케이프해서 넣는다. 로컬 `serve.py`에는 `live/`가 없어 「값을 읽지 못했습니다」가 보이는 것이 정상 |
| `servers.html`, `servers.css`, `servers.js` | 서버 지표 화면 시안 5개 비교 페이지(`/admin/servers.html`, 값은 모두 예시). 사용자가 고르면 본 화면의 「서버」에 옮기고 지운다 |
| `flow_diagram.js`, `flow_diagram.css` | 단계 자료를 SVG로 그리는 재사용 도구. `FlowDiagram.svg(자료, 칸 수)`로 부르며 팀 SVG 규약을 따른다 |
| `improvement_loop.js` | 자동 개선 화면의 단계·구현 상태 자료. 코드 상태가 바뀌면 손으로 고치고 확인 커밋도 함께 바꾼다 |
| `overview_view.js`, `overview.css`, `collect_overview.py` | 개요 화면과 수집기. 수집기 결과는 `live/`에 쓰고 Git에 올리지 않는다 |
| `story_methods.js`, `method_cards.js`, `method_cards.css` | 방법론 글의 「방법별 결과」 두 절. `method_cards.js`가 수치, `story_methods.js`가 글 형식, CSS가 그림(점·95% 구간·기준선) |
| `labeling_view.js`, `labeling.css`, `collect_labeling.py`, `test_collect_labeling.py` | 영상 화면의 「오늘 라벨링」과 수집기·시험. 결과는 `live/labeling.json` |
| `data.js` | `build_data.py`가 만든 데이터. 손으로 고치지 않음 |
| `tree_view.js`, `tree.css`, `tree_data.js`, `build_tree.py`, `update_tree.sh` | 실험 나무 화면(가로 나무), 그 자료, 장부 → 자료 변환, 갱신 한 번에 하기(새 MR·병합·배포) |
| `build_data.py` | 저장소 파일 → `data.js` |
| `serve.py`, `deploy.sh` | 미리보기, 서버 올리기 |
| `assets/fonts/` | 묶은 글꼴과 OFL 원문 |
| `handoff/`, `verification/` | 이전 화면(S15P31E109-211~235)의 보존 근거 |
