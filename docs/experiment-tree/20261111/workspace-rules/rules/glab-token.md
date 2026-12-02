> **사본입니다.** 원본은 작업 폴더의 `rules/glab-token.md`(이 PC `C:/Users/SSAFY/Desktop/robotable_hj_workspace/rules/glab-token.md`)이고, 2026-11-11 12:12(한국 시간)에 복사했습니다. 작업 폴더는 Git 저장소가 아니어서 다른 PC에 원본이 없을 수 있어 두었습니다. 원본이 있으면 원본이 맞습니다.

# GitLab(glab) 토큰은 Claude와 함께 쓴다 — 사용자 지시, 2026-10-29

- 이 PC의 glab 로그인(lab.ssafy.com, `rleaderjoon`)은 Claude Code와 Codex가 **같은 토큰 하나**를 함께 쓴다. 토큰 이름은 `claude-codex-glab-S15P31E109`(권한 `api`, 만료 2026-11-28)이고 Windows keyring에 저장돼 있다.
- Codex는 **새 개인 토큰을 만들거나 `glab auth login`으로 다시 로그인하지 않는다.** keyring 칸이 하나뿐이라 다시 로그인하면 Claude 쪽 토큰을 덮어쓴다(2026-10-29에 실제로 한 번 덮어썼다).
- glab은 `C:\Users\SSAFY\AppData\Local\Programs\glab\glab.exe` 에 있다. 실행 전에 `GITLAB_TOKEN` 환경 변수를 비운다 — 만료된 옛 값이 남아 있으면 keyring 토큰보다 먼저 쓰여 401이 난다. 확인: `glab auth status --hostname lab.ssafy.com`, `glab api personal_access_tokens/self` 의 `name` 이 위 이름인지 본다.
- 401·만료 등으로 토큰이 안 되면 스스로 고치지 말고 사용자에게 알린다. 토큰 값은 출력·기록·커밋하지 않는다.
