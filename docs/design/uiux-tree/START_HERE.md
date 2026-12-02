# 여기서 시작: UI/UX 작업 나무 이어받기

이 파일만 읽고 다른 PC나 새 세션에서 앱 화면 작업을 이어 갈 수 있게 쓴 문서다. 진행 상태와 다음 할 일은 같은 폴더의 `TREE.md`에 있다.

## 1. 지금 무엇을 하고 있나

요리 기록 앱(`apps/cooking_app`, Expo/React Native)의 화면을 고친다. 최근 작업은 "영상을 올리고 분석을 기다리는 동안"(가지 U1)이고, 다음은 휴대폰에서 실제 모습 확인(U1-5)과 "단계 나누기 이후 확인·고치기·평가"(가지 U2) 중에서 사용자가 고른다.

## 2. 일하는 순서

1. **시안 먼저.** 바꾸기 전에 시안을 만들어 보여 준다. 스스로 열리는 HTML 한 파일로 만들고(외부 스크립트·이미지 링크 없이, 그림은 base64로 넣기), 앱의 색과 실제 문구를 쓴다. 휴대폰으로 원격 연결한 사용자에게도 열리도록 파일 하나로 보낸다. 여러 화면을 한 파일에 둘 때는 CSS 클래스 이름이 페이지 배치용 이름과 겹치지 않게 한다(U1-3의 `flow` 충돌로 막대 한 칸이 밀렸다).
2. **사용자가 고르면** 이 장부에 결정을 적고, 마디마다 Jira Task를 만든다(Epic S15P31E109-267, 담당 장효준 accountId `712020:8add216b-59c8-4141-b56e-ebbba33be183`, 스토리 포인트, 한국어 제목 `[앱][프론트] …`). 시안 파일은 `mockups/<날짜>_<주제>/`에 넣는다.
3. **구현:** 격리 작업 공간과 브랜치(`feat/S15P31E109-<키>-<설명>`)에서 고치고, 고치기 전에 axMap으로 경로를 잡는다. `apps/cooking_app`에서 `npx tsc --noEmit`과 `npm test`가 통과해야 한다.
4. **웹 확인:** `npx expo start --web --port 8099`를 띄우고 375px 폭에서 본다. 진행 중 상태처럼 만들기 어려운 화면은 잠깐 `(globalThis as any).__splitJobs = splitJobs;` 같은 개발용 줄을 넣어 상태를 만들고, **커밋 전에 반드시 지운다.** 화면을 직접 다시 불러오면 메모리 상태가 사라지니 앱 안 이동(홈 카드 누르기)으로 들어간다.
5. **병합:** 사용자가 "바로 master에 merge"라고 하면 **MR을 만들고 리뷰를 기다리지 않고 바로 병합한다.** master에 직접 push하지 않는다. 병합 **전에** Jira를 장효준 계정으로 완료로 옮기고 결과 댓글을 단다(GitLab–Jira 연동 계정이 박재현이라, 연동이 닫으면 박재현이 한 것처럼 남는다). MR은 내장 브라우저의 GitLab(lab.ssafy.com)에서 만든다. 로그인은 SSAFY 공통 로그인이라 자주 풀린다.
6. **APK:** 네이티브 코드를 바꿨거나 사용자가 써 보려면 Docker로 빌드한다(아래 3절). 새 APK는 **모집 페이지 링크 `recipick.apk`를 덮어쓴다**(따로 시험 링크를 만들지 않는다).
7. **기록:** 이 장부의 마디 표와 "기록"을 고치고, Jira에 커밋·MR·검증·미확인 항목을 남긴다. 실기기에서 보지 않은 것은 "미확인"으로 쓴다.

## 3. APK 빌드와 모집 링크 교체

```bash
cd apps/cooking_app
tr -d '\r' < tools/build-apk.sh > dist-native/b.sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$PWD:/src:ro" -v "$PWD/dist-native:/out" eclipse-temurin:17-jdk bash /out/b.sh
```

- Docker Desktop이 꺼져 있으면 먼저 켠다. 처음에는 다운로드 때문에 15~20분 걸린다. Windows Git이 스크립트를 CRLF로 받아서 `tr`로 고친 사본을 쓴다. 임시 폴더의 파일을 마운트하면 폴더로 붙어 실패한다.
- 결과 `dist-native/cooking-release.apk`(Git 밖). 새 레이아웃이 들어갔는지는 `resources.arsc` 안의 리소스 이름으로 확인한다(릴리스 빌드는 파일 이름을 줄인다).
- 교체 전: v2 서명 인증서가 지금 `recipick.apk`와 같은지 확인한다(디버그 키, SHA-256 `fac61745…033b9c`). 같아야 설치된 휴대폰이 덮어쓰기로 업데이트된다.
- 교체: 이전 파일을 서버 `/var/backups/robotable_app/recipick.apk.bak-<시각>`에 백업하고 `sudo install -o root -g root -m 644`로 `/var/www/cooking_app/recipick.apk`를 바꾼 뒤, 링크에서 다시 받아 SHA-256을 비교한다. SSH 키 위치는 작업 폴더 `AGENTS.md`의 "Local AWS SSH access".

## 4. 넘어오지 않는 것

- 작업 폴더의 `design_proposals/`(시안 원본)는 Git 밖이다. Git에는 `mockups/`의 사본이 있다.
- 작업 폴더 규칙(`AGENTS.md`)과 자동 메모리는 Git 밖이다. 이 파일 2·3절이 UI/UX 작업에 필요한 규칙을 옮겨 둔 것이다.
- `dist-native/`의 APK, Docker 이미지, 내장 브라우저 로그인.
