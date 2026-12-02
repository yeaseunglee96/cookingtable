# QA-DRAFT-NAV-001 · 뒤로가기와 새 영상 진입 시 수정 초안

[Jira S15P31E109-622](https://ssafy.atlassian.net/browse/S15P31E109-622) · 상태: **웹 실패 수정 후 재검증 · Android 기본 경로 관찰**. Android force-stop 복구 [596](https://ssafy.atlassian.net/browse/S15P31E109-596) 및 웹 뒤로가기 관찰과 다른 질문이다.

## 사전 조건과 입력

격리된 Android 에뮬레이터 또는 브라우저, 합성 비샘플 영상 A와 미확인 수정 이름·원본 URI를 가진 초안, 별도 합성 영상 B를 준비한다. 개인 영상·운영 계정은 사용하지 않는다. 실제 실행 시 정확한 코드·APK 해시·OS·화면·시각·주체와 저장 상태의 전후 증거를 기록한다. 각 진입 경로는 독립 fixture로 시작한다.

## 절차와 기대 결과

1. A의 수정된 미확인 결과에서 Android 시스템 뒤로가기 또는 브라우저 뒤로가기로 홈에 간다. 이어하기 표시와 A의 수정 이름·미확인 상태·원본 URI 복원을 확인한다.
2. 각각 새 fixture에서 갤러리, 기본 촬영, 샘플, 따라찍기를 연다. 기존 초안이 대체될 수 있으면 사전에 분명한 안내와 선택이 있어야 한다.
3. 대체를 취소하고 A의 이름·미확인 상태·원본 URI가 보존되는지 UI와 저장 상태를 전후 대조한다. Android와 웹의 결과를 따로 기록한다.

## 현재 관찰과 한계

기존 에뮬레이터 관찰에서 수정 결과의 Android 뒤로가기 후 홈에 이어하기가 보이지 않았다. [소스 조사](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b2640d54245d24d683f402bc90631b2acf1ab384/docs/handoffs/S15P31E109-574/progress.md)는 기존 초안의 deferred 상태에 따른 표시와 새 유효 갤러리 파일 선택 시 `setDraft(null, uri)` 경로를 기록한다. 이전 저장 데이터의 실제 전후는 확인하지 않아 초안 유실 결함을 확정하지 않는다. 샘플은 원래 복원 대상이 아니므로 비샘플과 구분한다.

## 웹 확인창 추가 실수 회귀

사전 계획 뒤 별도 소스 `4b9e4838c3`의 Edge 360×780·API 차단·합성 A에서 샘플 시작을 30ms 간격 두 번 눌러 확인창 하나를 관찰했다. 열린 지 700ms 뒤 바깥 클릭과 별도 Escape 닫기에서 각각 A가 남았고 이어하기가 됐다. 이후 명시 교체를 30ms 간격 두 번 눌러 샘플 analyze URL과 기존 로컬 초안 제거를 확인했다. 최초 URL 전환 대기는 시간 초과됐고 대기 조건을 바꿔 재실행했다. [고정 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7d3379c3ec79ce93a19510c18e948eff992241e2/docs/handoffs/S15P31E109-574/evidence/draft-extra-human.json) · [실패와 재실행 기록](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/7d3379c3ec79ce93a19510c18e948eff992241e2/docs/handoffs/S15P31E109-574/progress.md). 정확 시각·주체는 미확인이다. 웹 Escape는 Android 시스템 뒤로가기 취소나 서버 이력 검증을 뜻하지 않는다.

## Android 확인창 시스템 Back 추가 회차

2026-11-12 01:19 KST 코드 `4b9e4838c3a5a76fd2976e466761ce1e7f52eb29`, API36 x86_64·1080×2340 density480·오프라인 합성 31초 영상에서 샘플 교체 확인창이 열린 상태로 Android 시스템 Back을 눌렀다. 확인창만 닫히고 홈 이어하기가 남았으며 재진입 시 같은 영상·1단계·0/1 미확인을 관찰했다. 이 회차는 기본 이름의 초안이며 수정 이름 보존은 앞선 native 회차다. 143·148은 UI idle 실패로 PNG만 확보했다. 실행 주체는 원본에서 미확인이다. [별도 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/b97738a209a6a8f637cb96d7717b6ce683d66811/docs/handoffs/S15P31E109-573/coordination/native-qa/draft-system-back-results.json). 물리 기기와 서버 이벤트는 미검증이다.

## 실행 결과와 재시험

2026-11-12 별도 조율 기록: Edge 360×780, API 차단, 합성 A/B에서 수정 전 브라우저 뒤로가기 뒤 이어하기와 교체 경고가 없었고, 유효한 B 선택 후 A의 로컬 초안이 사라졌다. [수정 전 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ad515868fe7dad76449ff101a0e6683f33a2913c/docs/handoffs/S15P31E109-574/evidence/draft-back-replace-before.json). 정확한 실행 시각·주체 및 수정 전 실행 코드 커밋은 원본에서 미확인이다.

수정 코드 `4b9e4838c3a5a76fd2976e466761ce1e7f52eb29` 관련 회귀에서는 뒤로가기 뒤 이어하기 표시, 갤러리·샘플 교체 취소 시 A 수정명 보존, 명시 교체 후 로컬 초안 제거를 확인했다. [수정 후 결과](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ad515868fe7dad76449ff101a0e6683f33a2913c/docs/handoffs/S15P31E109-574/evidence/draft-back-replace-after.json). 서버 이력 전후 HTTP와 기본 촬영·따라찍기는 이 실행에서 시험하지 않았다.

Android API36 x86_64 [사전 계획](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/ad515868fe7dad76449ff101a0e6683f33a2913c/docs/handoffs/S15P31E109-573/coordination/native-qa/draft-navigation-plan.json)에 따른 별도 회차가 2026-11-12 01:12 KST에 실행됐다. 코드 `4b9e4838c3a5a76fd2976e466761ce1e7f52eb29`, x86_64 APK SHA-256 `3d5d67f507b8b3f3e6c6f69448245596c00904bc58ac44a8d3523e32a8937e2a`, 1080×2340 density480·오프라인·합성 31초 영상이다. 실행 주체는 원본에서 미확인이다. [결과와 증거](https://lab.ssafy.com/s15-final/S15P31E109/-/blob/92285eaa5ced0b4cdbebcab46a135bd8ec44f3f7/docs/handoffs/S15P31E109-573/coordination/native-qa/draft-navigation-results.json).

Android 뒤로가기 후 이어하기와 수정명·0/1 유지, 갤러리·샘플·촬영 교체 취소, 확인창에서 강제 종료 후 수정명·0/1 복원을 관찰했다. 마지막 명시 교체는 입력 화면으로 전환했다. 취소마다 저장소를 직접 조회하지 않았고 누적 후 재시작 UI로 보존을 확인했다. 같은 합성 원본을 재선택했으며 다른 영상 A/B의 교체는 위 Edge 시험과 구분한다.

따라찍기 실제 녹화 완료, 빠른 동시 교체, 물리 기기와 운영 서버 이벤트는 미검증이다. 새 회차에서 이 경로들을 따로 확인한다.
