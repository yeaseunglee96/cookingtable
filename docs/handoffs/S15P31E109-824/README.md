# E안 따뜻한 팬 상태바 아이콘

기존 시스템 업로드 아이콘 대신 사용자가 선택한 E안 팬 벡터를 사용한다. `SplitKeepAliveService.build`의 공통 smallIcon 지정 한 곳을 바꿔 진행·완료 알림에 적용한다. 런처 아이콘, 진행률·타이머·종료 조건과 데이터 로직은 변경하지 않는다.

읽기 순서: `ic_status_warm_pan.xml` → `SplitKeepAliveService.build`. 구현 커밋 `47d4ddba040df0a314f0f347a10973d2a422b901`, [소스 고정 코드 읽기](http://127.0.0.1:8766/read/S15P31E109-824).

릴리스 빌드 성공(2분 59초). APK manifest·DEX·native wait·Expo 등록·R8 검사 통과. AAPT에서 `drawable/ic_status_warm_pan`과 컴파일된 팬·김 경로를 확인했다. 기존 배포본과 서명 SHA-256 `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`가 일치한다.

APK는 106,254,952바이트, SHA-256 `5799f96818290eca4600eacfbde54130f3b37681dde8e784f9cbe5217984c315`. 실기기에 삭제 없이 업데이트했고 설치 APK 해시 일치 및 기존 9단계 결과·0/9 확인 상태 보존을 확인했다.

서버·모델 요청 없이 별도 QA 패키지에서 동일 native service로 합성 진행 알림을 발생시켰다. 홈 전환 후 실제 상태바에서 팬과 김 형태를 확인했다. 아래는 해당 앱 영역만 자른 실제 화면이다. 전체 알림창 원본은 개인 알림이 있어 Git에 게시하지 않는다. QA 패키지는 검증 후 제거했다. 실제 신규 영상 분석은 이번 아이콘 변경 검증에 포함하지 않는다.

![실제 상태바의 E안 팬 아이콘](warm-pan-device.png)

![합성 진행 알림의 앱 영역](notification.png)

병합은 GitLab MR로 진행한다. 배포 시 기존 공개 APK를 백업한 뒤 교체하고 공개 URL 재다운로드 해시를 비교한다. 웹·서버 JAR·DB 변경은 없다. 배포 결과는 Jira S15P31E109-824 댓글에 남긴다.
