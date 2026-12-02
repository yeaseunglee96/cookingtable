> **사본입니다.** 원본은 작업 폴더의 `rules/runpod-key.md`(이 PC `C:/Users/SSAFY/Desktop/robotable_hj_workspace/rules/runpod-key.md`)이고, 2026-11-11 12:12(한국 시간)에 복사했습니다. 작업 폴더는 Git 저장소가 아니어서 다른 PC에 원본이 없을 수 있어 두었습니다. 원본이 있으면 원본이 맞습니다.

# Runpod 키 위치와 쓰는 법 — 사용자 지시, 2026-11-05

## 키 위치 (값은 어디에도 쓰지 않는다)

| 환경 변수 (Windows **사용자** 범위) | 무엇 | 형식 |
|---|---|---|
| `RUNPOD_API_KEY` | Runpod API 키 (MCP·runpodctl·REST) | `rpa_…` 50자 |
| `RUNPOD_S3_ACCESS_KEY` | 네트워크 볼륨 S3 API 액세스 키(사용자 ID) | `user_…` 32자 |
| `RUNPOD_S3_SECRET_KEY` | 네트워크 볼륨 S3 API 시크릿 | `rps_…` 50자 |

- 키 값을 파일·저장소·채팅·로그·Jira·쪽지에 쓰지 않는다. 확인할 때도 값을 출력하지 않고, 있는지·접두·길이만 본다.
- 셸이 앱 시작 전 값을 모르면 레지스트리 `HKCU\Environment`에서 읽는다. 예: Python `winreg`, PowerShell `[Environment]::GetEnvironmentVariable(이름, "User")`.
- **다른 컴퓨터로 옮기기:** 바탕화면 `C:\Users\SSAFY\Desktop\runpod-keys\`
  - `runpod-keys.env`: 평문 키 세 개. Git 밖에 있다.
  - `import-runpod-keys.ps1`: 사용자 환경 변수로 등록하는 스크립트
  - `읽어주세요.txt`
  - 이 폴더를 Git 저장소 안으로 옮기거나 커밋하지 않는다.

## Runpod MCP

- Claude Code 사용자 범위(`~/.claude.json`)의 `runpod` 서버다. `npx -y @runpod/mcp-server@4.9.1`로 실행하고, env에는 `${RUNPOD_API_KEY}` 참조만 있다.
- 키를 바꾸면 Claude 앱을 다시 시작한다.

## S3 네트워크 볼륨

- 볼륨: `f1fzlowvs2` (`cooking-clips-129-S15P31E109-176`), 데이터센터 EU-RO-1, 120GB(2026-11-05에 40GB에서 확장, 사용자 승인). 줄일 수는 없다.
- S3 엔드포인트: `https://s3api-eu-ro-1.runpod.io/`, 버킷은 볼륨 ID, 리전은 `EU-RO-1`.
- 기존 폴더: `cooking-clips-129/`(약 25.3GB), `flora-results/`(약 0.27GB). 지우거나 덮어쓰지 않는다. 435 실험 파일은 `s15p31e109-435/` 아래에 둔다.
- Pod에 붙이려면 Pod도 EU-RO-1에 만들어야 한다. EU-RO-1에는 L40S가 없다(2026-11-05 조회).

## 발급 화면과 비용

- 키 발급·폐기: Runpod 콘솔 **Credentials**(`https://console.runpod.io/user/credentials`)의 **API Keys** / **S3 API Keys** 탭. 설정(`/user/settings`)에는 없다. 키 생성·폐기는 사용자가 직접 한다.
- Pod 생성·실행은 사용자가 승인한 상한 안에서만 한다(2026-11-05: 하루 30달러). 과금이 시작되기 전에 GPU 종류·시간·예상 금액을 확인받고, 끝나면 Pod를 종료한다.
- 다른 세션(Codex 포함)에 Runpod 작업을 넘길 때 이 파일을 알린다. 키 값은 전달하지 않는다.
