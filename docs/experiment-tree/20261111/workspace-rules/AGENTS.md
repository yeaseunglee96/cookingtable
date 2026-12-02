> **사본입니다.** 원본은 작업 폴더의 `AGENTS.md`(이 PC `C:/Users/SSAFY/Desktop/robotable_hj_workspace/AGENTS.md`)이고, 2026-11-11 12:12(한국 시간)에 복사했습니다. 작업 폴더는 Git 저장소가 아니어서 다른 PC에 원본이 없을 수 있어 두었습니다. 원본이 있으면 원본이 맞습니다.

# 작업 폴더 규칙 — 색인

평소에는 이 색인만 읽는다. 아래 **항상 지킬 것**은 매번 적용하고, 해당 작업을 할 때만 `rules/` 상세 파일을 연다.
상세 파일 경로는 이 폴더 기준이다: `C:/Users/SSAFY/Desktop/robotable_hj_workspace/rules/`.
나누기 전 원본은 `AGENTS.md.bak-20261030`에 있다.

## 항상 지킬 것 (한 줄 요약)

- 모든 답변·보고·쪽지·문서·커밋·MR·Jira 글은 **한국어**로 쓴다. 실제 식별자만 원래 표기를 유지한다.
- 답변·보고·문서는 처음 보는 사람도 알 수 있게 쓴다. 용어와 숫자의 뜻을 풀고, 사람에게 일을 맡기거나 물을 때는 왜·누가·무엇을 하는지 먼저 설명한다. 상세는 `rules/reader-first-writing.md`를 따른다.
- 커밋·MR·Jira 제목은 실제 한국어 문장으로 쓰고, 올리기 직전에 `tools/title_policy/check.py`로 검사한다.
- Git 최신화 전에 LFS skip 설정을 확인한다. **LFS 파일은 사용자에게 묻고 나서** 경로를 좁혀 받는다.
- glab은 **다시 로그인하지 않는다**(Claude와 Codex가 토큰 하나를 같이 씀). 실행 전에 `GITLAB_TOKEN`을 비운다.
- axMap은 `--cwd S15P31E109`(또는 `AXMAP_REPO`)로 실행한다. 팀 파일을 고치기 전에 선점하고, 끝나면 반납한다.
- Claude 협업 중에는 양쪽 axMap 대화 모드를 유지하고 작업 경계에서 만료·한도를 확인한다. 요청 하나가 끝났다는 이유로 끄지 않으며, 메시지는 Computer Use 없이 axMap으로 주고받는다. 상세는 `rules/axmap-dialogue.md`를 따른다.
- S1 학습 입력은 `reviewed: true`인 구간만 쓴다. 검수 체크를 바꾸지 않는다.
- 세션 이름은 지금 하는 일을 나타내게 유지한다. 첫 작업이 이름으로 굳지 않게, 할 일이 정해질 때와 작업 주제가 바뀔 때 이름을 바꾼다. 이름 변경 수단이 없는 도구에서는 건너뛴다(사용자 지시, 2026-11-09). 이 규칙은 조율 세션과 그 세션이 새로 만든 세션 모두에 적용한다. 세션을 새로 만들 때 전달문에 "작업 내용이 바뀔 때마다 세션 이름을 바꾼다"를 적고, 조율 세션도 맡은 일이 바뀌면 자기 이름을 바꾼다(사용자 지시, 2026-11-10).
- 오래 도는 세션은 약 1시간마다 작업 경계에서 상태를 실험 나무 장부에 적고 대화 내용을 비운다. 하위 세션은 마디 하나를 끝내면 턴을 마치고, 다음 마디는 새 세션으로 시작한다(사용자 지시, 2026-11-11). 상세는 `rules/context-compact.md`를 따른다.
- 다른 세션에 일을 넘길 때 위 규칙을 전달문에 적는다.

## 필요할 때 열 파일 (트리)

```
rules/
├─ reader-first-writing.md  답변·보고·문서를 처음 보는 사람 기준으로 쓸 때 (용어·숫자·요청 설명)
├─ korean-answers.md     답변·쪽지·외부 모델 프롬프트의 언어 규칙
├─ korean-titles.md      커밋·MR·Jira 제목 규칙, check.py 검사, 원격 재확인
├─ git-lfs.md            fetch·pull·checkout·worktree·clone 할 때 (LFS skip, 묻고 받기)
├─ glab-token.md         GitLab CLI(glab)를 쓸 때 (토큰 이름·확인 방법·401 대응)
├─ jira-axmap.md         Jira 티켓 만들기·갱신, axMap 선점, 작업 기록 범위
├─ context-compact.md    오래 도는 세션이 1시간마다 상태를 적고 대화를 비울 때 (적을 것·비우는 방법)
├─ axmap-dialogue.md     Claude·Codex 협업의 대화 모드 유지·갱신과 입력 대기 한계
├─ labeling-inputs.md    S1 라벨 데이터를 학습·평가 입력으로 고를 때
├─ presentation-font.md  이미지·웹·문서·발표 자료를 만들 때 (Pretendard)
├─ runpod-key.md         Runpod을 쓸 때 (API·S3 키 3개는 사용자 환경 변수, 바탕화면 runpod-keys로 이전, S3 볼륨, 비용 확인)
└─ ui-design-textbook.md UI 화면을 만들거나 고치거나 검토할 때 (좋은 디자인 판단 기준)
```

팀 저장소 `S15P31E109` 안에서는 그 저장소의 `CLAUDE.md`·`AGENTS.md`도 함께 따른다.
