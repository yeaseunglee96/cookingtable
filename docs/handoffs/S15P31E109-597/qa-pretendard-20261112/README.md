# 공통 UI Pretendard 적용과 화면 시험

2026-11-12 11시 KST, 작업 중인 통합 worktree에서 공통 theme의 제목·본문·보조 글·입력과 공통 Button·Chip·BackBar·Toast·Tag에 Pretendard를 적용했다. 모든 개별 화면이 적용 대상은 아니다. Regular와 Bold 원본을 앱에 함께 두고 OFL 1.1 저작권·라이선스를 동봉했다. `useFonts`는 비동기로 폰트를 불러오며 오류 시 화면을 막지 않는다. 기존 fontcap, 시스템 설정, 사람 평가 및 리워드 흐름은 수정하지 않았다. 기존 600과 700은 이번 공통 범위에서 Bold 파일로 표시하며 400은 Regular다. 로딩 실패 시 가족 이름이 없는 플랫폼 대체 글꼴로 표시될 수 있고, 기존 600/700 강조가 기본 400으로 약해지는 점은 미해결이다. 별도 플랫폼의 굵기 합성 동작은 주장하지 않는다.

서버 원본과 복사본의 SHA-256: Regular `6d0af5258997aec7354a6e340fc2325ba321c410ca48b3af858c8c3d6e92a324`, Bold `c16b88c670d23e83fa1170c954cbc4822d3b8dad3c3cde15d798a94b43d97985`, 라이선스 `8a2aba6114145294edbbce5998eab74320e7e07ce39999cc9f95ae2967d2eb9e`. 앱 이미지 LFS 포인터가 Metro의 이미지 검사에 실패해 지정 이미지 17개만 이 worktree에서 복원했고, 각 파일의 HEAD LFS OID와 SHA-256 일치 결과는 `lfs-images.json`에 있다. 영상 MP4는 내려받지 않았다.

## 재현과 결과

- Windows x64, Node 24.18, Chrome headless, Expo 웹 개발 서버, Playwright 1.65.0. 테스트 시 확인한 HEAD는 `f98c56e2e223a6528d6a840a908b6475e03989a5`이며 해당 실행은 폰트 변경이 아직 커밋되지 않은 작업 파일을 사용했다. 정확한 소스 해시는 `source-hashes.json`에 있다.
- `apps/cooking_app`에서 `npm run typecheck` 통과. 이전 최초 명령은 현재 디렉터리를 잘못 지정해 폰트 복사에 실패했고, 저장소 루트 기준으로 다시 복사한 뒤 타입검사를 재실행했다.
- 같은 폴더에서 `npx expo start --web --port 19083 --offline`으로 서버를 띄운 뒤, 별도 셸에서 `npm install --prefix "$env:TEMP/codex-fontqa" --no-save --no-package-lock playwright@1.65.0` 및 저장소 루트 기준 `node docs/handoffs/S15P31E109-597/qa-pretendard-20261112/browser.cjs` 실행. 외부 서비스 요청을 차단하고 테스트 화면의 실제 설정 탭에서 시험 기능을 연 뒤 `s.input` TextInput과 공통 Button을 사용했다. 저장·전송 버튼은 누르지 않았다.
- `browser-result.json`과 세 장의 캡처는 Chrome 360×780 기본, CSS 130% 확대 모사, 두 TTF 요청 강제 실패를 기록한다. 기본과 확대에서 두 글꼴과 ionicons가 loaded, 입력의 계산된 family는 Pretendard, 버튼은 PretendardBold, 문서 가로 폭 360으로 확인했다. 폰트 파일을 차단한 경우 두 글꼴은 error이고 화면과 입력·버튼 접근은 유지되며 ionicons는 loaded였다. 굵은 별칭 파일은 Bold 실제 파일을 직접 사용하므로 웹 계산 `font-weight`는 400으로 나타난다.
- 확대 캡처에서 긴 서버 주소 placeholder와 하단 탭 일부가 잘리는 기존 가독성 한계가 관찰됐다. 표시 방식은 별도 화면 후속 작업이다. 웹의 CSS zoom은 Android 시스템 글씨 확대를 재현하지 않는다. 실기기, native 폰트 로딩·오류·접근성, 전체 화면, 스크린리더, 실제 이용자 시험과 운영 배포는 검증하지 않았다.
