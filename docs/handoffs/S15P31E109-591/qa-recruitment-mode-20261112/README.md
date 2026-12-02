# 모집 평가 모드와 기존 동의 철회 검증

2026-11-12 KST, Windows 작업 트리에서 최신 앱 `npm test` 240건과 `npm run typecheck`가 통과했다. 모집 평가 모드는 신규 학습 동의와 일반 학습 영상 전송을 막고, 기존 기록의 동의 철회와 사람의 단계 확인·수정·평가, 리워드 평가 업로드는 유지한다. 과거 동의 이력과 저장된 학습 기본값을 자동으로 바꾸지 않으며 새 초안은 과거 true 기본값을 상속하지 않는다. 일반 legacy 서버의 학습 API를 전체 차단하지 않는다.

평가 기록의 기존 true 철회는 `delivery`가 없어도 서버 응답을 확인한 뒤에만 기기에서 false가 된다. 비활성 연결·미로그인·401·403·503·네트워크 실패 및 다른 계정에서는 true가 유지된다. 원래 계정이 기록된 경우 같은 인증 토큰으로 확인하고, 계정이 달라지면 쓰지 않는다. 인증이 제한시간 뒤에 돌아와도 서버 요청을 시작하지 않는 합성 시험을 포함한다. 소유자 정보가 없는 복원 기록은 서버의 인증된 기록 소유권 검사를 따른다. legacy 기록의 기존 철회 동작은 유지한다.

일반 기록 동기화는 모집모드에서 학습 동의를 자동 재기록하지 않는다. `send`와 `deliver` 함수도 네트워크 호출 전에 일반 학습 전송을 막는다. 사용자가 평가 요청을 시작하는 경로는 별도로 유지된다. 서버가 이미 받은 요청은 시간 제한만으로 취소됐다고 추정하지 않는다.

격리된 Chrome headless 360×780과 `--clear` Expo 웹 빌드, 합성 서버로 [9개 시나리오](results-final.json)를 통과했다. 설정의 신규 학습 기본값·일반 전송이 보이지 않고 기존 true만 ‘이전 학습 동의 끄기’로 표시됐다. [정상 철회](final-settings-eval-after.png)는 합성 consent PUT 1회 후 기록이 목록에서 사라졌고, [다른 계정](final-settings-foreign-after.png)과 [미로그인](final-settings-noauth-after.png)은 PUT 없이 true와 안내를 유지했다. [CSS 130%](final-settings-zoom130.png), 카드의 기존 동의와 과거 true 기본값을 가진 [새 초안 저장](final-card-draft-after.png), [리워드 평가 상태](final-reward-evaluation.png)도 확인했다. 새 초안은 train=false로 저장되고 동의 PUT은 없었다.

스냅샷은 HEAD `e3424098442acb3e6bd2fa80a77df66b809c035f` 위 당시 앱 파일 200개이며 미추적 `recruitmentMode.ts`와 `recruitmentMode.test.ts`를 명시 포함했다. [최종 해시](snapshot-hashes-final2.json)를 현재 파일과 비교해 모두 일치했다. 네트워크가 없는 컨테이너에서 `EXPO_OFFLINE=1 npx --no-install expo export --platform web --clear --output-dir /out/qa-recruitment-mode-final2`로 빌드했고, `server.cjs`는 localhost와 CSP로 격리했다. `run.cjs`는 합성 자료만 사용한다. 실제 OAuth·운영 서버·모델·결제 호출과 배포는 없다.

초기 화면 자동화는 실제 체크박스가 `aria-checked` 대신 `checked`를 사용하는데 전자만 읽어 실패했다([초기 실패](failure.json)). 두 속성을 모두 읽도록 시험기를 고친 후 재실행했다. 실제 네이티브 저장소·물리기기·OS 글자 확대와 실서버 통합은 미검증이다. 최초 평가 기록 철회 QA에서 PUT이 누락된 사건은 당시 `delivery` 없는 기록의 서버 응답을 무시하는 실제 결함을 발견한 근거로 이전 문서에 보존하며, 이번 마디에서 별도로 수정했다.
