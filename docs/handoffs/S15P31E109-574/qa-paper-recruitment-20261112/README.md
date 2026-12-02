# 종이 안내 테스트 모집 앱 QA

일반 빌드는 기본적으로 종이 테스트 모드가 꺼져 기존 동의·약관 화면을 유지한다. 별도 테스트 웹 빌드에서만 `EXPO_PUBLIC_PAPER_TEST_MODE=1`과 명시 캠페인 ID를 설정한다. 시작 시 인증 전 공개 policy GET으로 캠페인 ID·active·종이 정책 근거·정책상 적용·개인 확인 unknown·무기한 보관·학습 export false·종료 시각을 모두 확인한다. 오류·구버전·응답 지연·불일치·만료는 기존 약관 선택 화면으로 보내지 않고 확인 실패/재시도로 막는다. 최대 60초와 foreground 복귀·종료 시각에 재검증한다.

재검증이 안 되면 이미 마운트된 앱 상태는 보존하고 해당 화면을 display:none·포인터/접근성 숨김 처리해 상호작용을 막는다. 테스트에서는 종이 안내문 항목의 정책상 적용을 설명하며 개인이 종이를 제출했거나 앱에서 동의했다는 개인 이벤트를 만들지 않는다. 가입·카드·설정·직접 동의 진입의 동의 UI를 숨기고 테스트 보관 문구는 기간 제한 없음으로 표기한다. 기존 기록·계정·이전 동의값을 지우거나 바꾸지 않는다. 일반 빌드는 원래 문구·선택 화면을 보존한다.

목소리 녹음 등록은 사용자가 직접 요청할 때만 기존 동작을 유지한다. 테스트에서는 서버에 모집 ID를 포함해 종이정책용 문장을 요청하고 등록 시 `consent=false`와 모집 ID를 보낸다. 자동 녹음·업로드·음성 생성이나 가짜 개인 클릭 이력은 없다. 서버의 별도 MyVoice 종이 근거 계약이 적용되지 않으면 해당 등록은 실패하며 서버 구현·연동 시험을 별도로 확인해야 한다.

## 검증

Windows x64, 로컬 Node. `apps/cooking_app`에서 `npm test` 289/289 통과. 종이 정책 단위·합성 6개는 기본 off, 미지원/불일치/만료/무응답 차단, 일반·테스트 목소리 요청 필드 구분, 재검증 중 앱 상태 보존, 동의 직접 진입의 선택 폼 미마운트와 요청 0을 확인한다. 테스트는 React hooks/JSX와 응답을 모사하며 실제 음성·개인 계정·운영·모델 호출은 없다.

가상 policy를 주는 loopback 서버와 CSP `connect-src self`에서 360×780 Chrome으로 가입·설정·직접 동의 경로를 확인했다. 정책이 활성일 때 종이 정책 문구가 보이고 동의 선택 UI는 없었다. 비활성으로 바꾸고 만료 후 재검증 시 차단 안내·재시도만 접근성 스냅샷에 남았고 기존 로그인 버튼의 상위 요소 computed display는 none이었다. Tab은 숨긴 영역에 포커스하지 않았다. fixture 요청 집계는 policy GET과 auth capability GET만 있었고 POST는 0이다. 최초 export는 Metro 캐시가 이전 `flex:1`을 반환해 숨김 실패를 확인했으며, 별도 `--clear` 웹 export에서 번들 코드와 화면을 재확인했다. 최초 waitFor는 대상이 나타나기 전 timeout이었고 만료 뒤 별도 관측했다. 시각 확대·TalkBack·실기기와 실제 종이 제출자 확인은 미검증이다.

테스트 여부는 개별 서명 확인이 아닌 명시 빌드 설정과 서버 모집 정책에서 결정된다. 실제 종이 제출자만 링크를 받는 운영 절차에 의존하며 서버는 `individual_confirmation:unknown`을 반환한다. 공용 배포 전 별도 flag를 끄고 원래 동의 정책을 복원해야 한다. 실제 운영 활성·계정 삭제·데이터 삭제는 하지 않았다.

초기 esbuild 구문 확인 명령은 bundle 없이 external 옵션을 사용해 실패했고 올바른 명령으로 구문 분석이 통과했다. 일부 초기 스크립트 실행은 작업 디렉터리 상대경로 오류로 실패했으며 정확 경로로 재실행했다. 최종 타입/HTTP 서버 연동 및 소스 해시는 아래에 기록한다.

## 최종 고정 및 재현

2026-11-12 17:39 KST 기준 `npx tsc --noEmit` 종료 코드 0, `npm test` 289/289, `git diff --check` 통과. 대상 13개 파일 SHA-256은 `source-sha256.txt`에 기록했다. 웹 스냅샷은 기준 `a6c5cb04b1eb4409c0df6c8c6377430dfd8dc76a`의 앱 209개 파일과 검증된 LFS 자산을 사용하고 수정 앱 소스 11개를 덧씌웠다. 소스 11개는 현 작업 파일과 바이트 일치했다. 스냅샷 package.json은 새 테스트 등록만 빠진 기준 버전이며 런타임 의존성은 같다.

재현: `python docs/handoffs/S15P31E109-574/qa-paper-recruitment-20261112/snapshot.py`로 격리 복사한 뒤 snapshot 앱 디렉터리에서 `EXPO_OFFLINE=1 EXPO_NO_TELEMETRY=1 CI=1 EXPO_PUBLIC_PAPER_TEST_MODE=1 EXPO_PUBLIC_PAPER_TEST_CAMPAIGN=paper-fixture npx --no-install expo export --clear --platform web --output-dir ../qa-paper-web-v3`를 실행한다. Windows에서는 환경변수를 해당 셸에 맞게 설정한다. `web-fixture.py`는 127.0.0.1 전용 합성 정책이며 외부 API 요청을 허용하지 않는다. 웹 fixture 서버는 시험 후 종료했다.

서버 담당은 공개 정책의 격리 HTTP/DB 회귀 4종을 통과했다고 보고했다. 음성 V40은 별도 구현 및 합성 WAV/변환 대역의 메서드·DB 시험 중이며 앱 multipart HTTP 연결, 실제 ffmpeg 및 실제 음성 검증은 수행하지 않았다. 가입 버튼을 통한 실제 가입과 130% 배율도 검증하지 않았다. 이 결과는 운영 적용이나 실기기 확인이 아니다.
