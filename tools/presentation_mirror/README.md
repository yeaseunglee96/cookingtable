# 발표 시연 화면 자동 연결 (presentation_mirror)

서울 본선 발표 자료(`index_merged_v2.html`)에 두 실시간 화면을 띄우고, 발표 창을 새로고침(F5)하거나 전체화면으로 바꿔도 끊기지 않게 하는 도구입니다. Jira: S15P31E109-984.

| 발표 자료 칸 | 보여 줄 화면 | 받는 창 |
| --- | --- | --- |
| 16장 오른쪽 16:9 칸, V 키 전체 화면 덮개 (`data-slot="obs"`) | 상대의 Discord 영상통화 카메라 | Discord 통화 창(전체화면) |
| 33장 시연 휴대폰 틀 (slot 없음 = `phone`) | 발표자 휴대폰 화면 | scrcpy 미러링 창(제목 `CTMIRROR`) |

## 빠른 사용 (발표 당일)

1. 휴대폰을 USB로 연결하고 USB 디버깅을 허용합니다.
2. **통화 전에** `start_discord_presentation.bat`을 실행합니다. 켜져 있는 Discord를 종료하고 "가려져도 계속 그리기" 옵션으로 다시 켭니다.
3. Discord 통화에 들어가 상대 카메라를 띄우고, 그 영상을 Discord 안에서 전체화면으로 바꿉니다.
4. `start_presentation_keeper.bat`을 실행합니다. 발표 크롬이 열리고, 몇 초 안에 16장과 33장이 자동으로 연결됩니다.
5. 발표 창에서 F를 눌러 전체화면으로 바꿉니다. **자동 연결기 콘솔 창은 발표가 끝날 때까지 닫지 않습니다.**

새로고침(F5)해도 2~6초 안에 두 칸이 다시 연결됩니다. 발표 중에 M 키는 누르지 않습니다. 이 크롬에서는 M이 아무 창도 고르지 못합니다.

## 새 PC 준비 (한 번만)

| 항목 | 방법 |
| --- | --- |
| Python 3.10 이상 + `websockets` | `pip install websockets` |
| 크롬 | 기본 설치 경로(`Program Files\Google\Chrome`) |
| scrcpy | `winget install Genymobile.scrcpy` (adb 포함) |
| Discord 데스크톱 앱 | 기본 설치(`%LOCALAPPDATA%\Discord\app-*`) |
| 발표 자료 | `C:\Users\<사용자>\Desktop\발표\index_merged_v2.html` (다른 경로면 bat의 `DECK` 값을 고침) |
| 발표 자료 패치 | 아래 "발표 자료에 넣는 코드"가 들어 있는지 확인 |

## 동작 원리

### 1) 두 창을 공유 창 목록 없이 고르는 방법
- 크롬의 `getDisplayMedia`는 원래 공유 창 목록을 띄웁니다. `--auto-select-window-capture-source-by-title=<제목>` 옵션으로 띄운 크롬은 목록 없이 그 제목의 창을 바로 고릅니다.
- 그런데 이 옵션은 제목을 하나만 받습니다. 그래서 자동 연결기(`mirror_keeper.py`)는 제목을 존재하지 않는 값(`__CT_MIRROR_PICK__`)으로 정해 두고, 연결할 때마다 다음을 합니다.
  1. 연결할 창(Discord 또는 CTMIRROR)의 제목을 잠깐 `__CT_MIRROR_PICK__`으로 바꿉니다(Win32 `SetWindowTextW`).
  2. 크롬 원격 디버깅(`--remote-debugging-port=9333`)의 `Runtime.evaluate`(`userGesture: true`)로 페이지 안에서 `getDisplayMedia`를 부르고, 받은 스트림을 `window.__mirror.streams.obs` 또는 `.phone`에 넣은 뒤 `paintMirrors()`를 부릅니다.
  3. 창 제목을 원래대로 돌립니다.
- 2초마다 `window.__mirror.streams`를 읽어서, 살아 있는 트랙이 없는 칸이 있으면 다시 연결합니다. 새로고침에 강한 이유가 이것입니다.
- 최소화된 대상 창은 화면이 멈추므로, 연결 전에 활성화하지 않고 복원합니다(`SW_SHOWNOACTIVATE`). 다른 창 뒤에 가려진 것은 괜찮습니다.

### 2) 발표 창 전체화면에서 Discord 카메라가 회색이 되는 문제
- 단일 모니터에서 발표 크롬을 전체화면으로 하면 Discord 창이 완전히 가려집니다. 그러면 Discord(Electron)는 가려진 창이라고 판단해 영상 그리기를 멈추고, 카메라 자리가 회색(#212121)이 됩니다.
- Discord를 `--disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows --disable-renderer-backgrounding` 옵션으로 켜면 해결됩니다(`start_discord_presentation.bat`). 재시작하면 통화가 끊기므로 통화 전에 실행합니다.
- 자동 연결기는 시작할 때 Discord에 이 옵션이 붙어 있는지 확인하고, 없으면 콘솔에 경고를 냅니다.

### 3) Discord UI를 잘라 내고 카메라만 칸에 꽉 채우기 (발표 자료 쪽)
- 받은 Discord 창에는 위쪽 방송 모드 배너, 아래쪽 메시지 입력줄, 검은 여백이 같이 들어옵니다. 배너를 닫으면 영상 위치도 바뀝니다.
- 그래서 발표 자료 안에서 1초마다 프레임을 320px 캔버스로 줄여 읽고, "거의 검정(RGB 합 < 36)인 픽셀이 95% 이상인 줄"을 띠로 보고 그 사이의 가장 긴 구간을 영상 영역으로 잡습니다. 가로·세로 모두 이렇게 찾고, 두 번 연속 같은 값이 나올 때만 적용합니다(깜빡임 방지).
- 잡은 영역을 가운데 기준으로 기본 1.15배 더 확대합니다. 발표 중 `]` 키로 확대, `[` 키로 축소할 수 있고 범위는 1.0~2.0배입니다.
- 영역 크기가 원본의 40%보다 작으면 자르지 않고 원래 모양으로 보여 줍니다(카메라가 아주 어두울 때 등).
- 마이크 꺼짐 아이콘처럼 영상 **안쪽**에 겹쳐 그려지는 표시는 남습니다.

## 발표 자료에 넣는 코드

`deck_autocrop_snippet.js`의 내용을 발표 자료 HTML 스크립트에서 `window.__mirror = { streams, paintMirrors };` 줄 **바로 아래**에 넣습니다. 앞에 정의된 `deck`, `streams` 변수를 그대로 씁니다. 이미 들어 있는지는 `OBS 칸 자동 자르기(2026-11-22)` 문구로 검색해 확인합니다.

자동 연결기가 기대하는 발표 자료 쪽 약속은 다음과 같습니다.
- `window.__mirror = { streams: { obs, phone }, paintMirrors }`가 노출되어 있어야 합니다.
- 16장 칸 `video.mirror[data-slot="obs"]`, 휴대폰 틀 `video.mirror`(slot 없음)가 있어야 합니다.

## 문제가 생길 때

| 증상 | 확인할 것 |
| --- | --- |
| 콘솔에 "발표 탭 없음"이 반복됨 | 크롬이 9333 포트로 떴는지 확인합니다. 같은 프로필의 크롬이 이미 켜져 있으면 옵션이 무시되므로, 그 크롬을 닫고 bat을 다시 실행합니다. |
| 한 칸만 연결되고 다른 칸이 비어 있음 | 대상 창이 있는지 확인합니다. Discord는 통화 창, 휴대폰은 `CTMIRROR` 창이 필요하고, 휴대폰은 `adb devices`에 `device`로 보여야 합니다. |
| 16장 카메라가 회색 | Discord를 `start_discord_presentation.bat`으로 켰는지, 상대 카메라가 켜져 있는지 확인합니다. |
| 16장에 Discord UI가 보임 | 발표 자료에 자동 자르기 코드가 들어 있는지 확인하고, Discord 영상을 Discord 안에서 전체화면으로 바꿉니다. |
| 휴대폰 틀에 Discord 카메라가 나옴 | 휴대폰 칸이 끊기면 `paintMirrors`가 obs 스트림으로 대신 채웁니다. scrcpy 창이 다시 뜨면 자동으로 바로잡힙니다. |

## Claude가 이어서 작업할 때

1. 이 문서를 읽고 "새 PC 준비" 표를 하나씩 확인합니다(설치 여부, 발표 자료 경로, 스니펫 포함 여부).
2. 사용자에게 Discord 통화를 끊어도 되는지 확인한 뒤 `start_discord_presentation.bat`을 실행합니다.
3. `start_presentation_keeper.bat`을 실행하거나 `python -u mirror_keeper.py --deck <발표 자료 경로>`를 백그라운드로 띄우고 로그에 `연결: obs`와 `연결: phone`이 찍히는지 봅니다.
4. 검증은 `http://127.0.0.1:9333/json`의 발표 탭에 붙어 `window.__mirror.streams`의 트랙 상태(`live`)를 읽고, `Page.captureScreenshot`으로 16장과 33장을 찍어 봅니다.
5. `location.reload()`로 새로고침해 보고, 두 칸이 다시 연결되는지 로그로 확인합니다.
