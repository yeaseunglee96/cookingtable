# 모집 평가 경계 최종 조합의 격리 웹 QA

2026-11-12 KST, Windows Chrome의 360×780 격리 headless 화면과 실제 Expo 웹 정적 산출물을 합성 로컬 서버로 검증했다. 앱 소스 스냅샷은 HEAD `ff97a45dded8d528db0ddc02d6f2877cab9ba286` 위의 당시 작업 파일 198개이며 [최종 스냅샷 해시](snapshot-hashes-final.json)에 기록했다. 검증 시 앱 작업 파일을 스냅샷과 모두 비교해 일치했다. 기존 APK와 예전 QA 자료는 덮지 않았다.

- failed·cancelled는 사용자가 다시 보내기를 누른 후 진행했고, queued는 상태 확인을 거쳐 succeeded 이후 신청 버튼이 나타났다.
- 합성 저장 실패 후 ‘저장 다시 확인’에서 요청 생성 POST가 1회였고, 다른 계정은 원래 계정 안내만 표시되며 업로드·신청 버튼이 보이지 않았다.
- 평가 기존 true는 전송 버튼이 없으면서 끄기가 가능했고, false는 켜기 조작이 비활성화됐다. 합성 화면에서 철회 클릭 후 false·비활성 상태와 consent PUT 1회를 확인했다. 이미 서버가 수신한 동의의 내용은 별도 서버 HTTP 시험으로 검증했다.
- 복원된 평가 기록도 ‘모집 평가 자료 · 학습 제외’로 표시되고 학습 전송이 없었다. 평가와 일반 기록 혼합 시 일괄 전송 확인은 일반 기록 1편만 표시했다. 일반 legacy는 이전 학습 상태·전송 버튼을 유지했다.
- [복원 평가 행](final-settings-restored.png), [혼합 일괄 확인](final-settings-mixed.png), [CSS 130% 신청 영역](final-zoom130.png)을 실제로 스크롤해 확인했다. 다른 합성 시나리오 PNG와 [결과](results-final.json), [철회 결과](withdraw-result-final.json)도 보존했다. OS 글자 확대나 물리기기 검증은 아니다.

실행: `snapshot.py`로 별도 스냅샷을 만들고 네트워크가 `{}`인 `robotable-apk-20261112` 컨테이너에서 `EXPO_OFFLINE=1 npx --no-install expo export --platform web --clear --output-dir /out/qa-evaluation-ui-final2`를 실행했다. `server.cjs`는 127.0.0.1에만 바인딩하고 CSP로 외부 연결을 차단한다. `run.cjs`와 `withdraw.cjs`는 합성 계정·영상만 사용한다. OAuth·운영 서버·모델·결제 호출은 없다.

초기 캐시 빌드는 이전 소스를 참조하는 흔적이 있어 결과에서 제외하고 `--clear`로 재빌드했다. 첫 화면 자동화는 해당 화면에 없는 문구를 기다리는 스크립트 조건 오류로 중단됐고 조건 수정 후 통과했다([이전 오류](failure.json)). 철회 자동화 첫 재실행에서는 로컬 스위치가 꺼졌으나 합성 consent PUT이 관찰되지 않았다. 로그인 표시를 기다린 후 재실행해 PUT을 확인했지만 첫 누락의 원인은 확정하지 않았다. 실제 인증·네이티브 저장소·화면을 연 채 계정 전환·실제 서버·실기기는 미검증이다. 모집 APK에서 일반 학습 진입 전체를 숨기는 후속 변경은 이 화면 증거에 포함되지 않는다.

컴퓨터 사용 도구는 초기화 시 커널 자산 경로 오류로 사용할 수 없어 독립 Chrome headless와 로컬 CDP로 대체했다. 화면 이미지는 합성 자료만 포함한다.
