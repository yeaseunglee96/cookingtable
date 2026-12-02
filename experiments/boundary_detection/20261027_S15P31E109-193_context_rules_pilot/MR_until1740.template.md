## 현재 결과와 마감

사용자 요청으로 기존20원본 이후 남은AI100을 네 사용자AGY 콘솔에서17:40KST까지 판독합니다.17:25에 새 전송을 중단하고17:40까지 기존 요청을 회수한 뒤Git에 완료·미완료를 나눠 정리합니다. 전체80원본 완료나 사람 의미 검수를 뜻하지 않습니다.

현재 추가 완료 원본 {completed_originals}개·클립 {completed_clips}개·구조 회수 {validated_chunks}묶음·고유 core {validated_core_images}이미지, 전송 {dispatched_requests}요청입니다. 미검증·거절 {pending_count}요청은 UUID·원문·재개 위치를 별도로 보존합니다. 갱신 시각 {at}, 마감 도달 {cutoff_reached}.

회수 core 중 입력 범위 준수는 {scope_clean_core_images}장,범위 이탈로 격리한 것은 {scope_deviation_core_images}장입니다. 이는 사람 의미 검수 완료 수가 아닙니다.

## 고정 조건과 근거

- 같은v4 회차 보존 규칙·1fps·32core+2overlap·영상별 콘솔 고정·새 클립 초기화. 이전20원본35클립은 중복 처리하지 않습니다.
- 완료·준비·제출·부분·범위 이탈·형식 거절·미회수 요청을 구분합니다. 기존 labels/project/reviewed 상태는 변경하지 않고 시작한 클립의 해시를 검사합니다.
- source/selection/rules SHA,4개PID·실제 대화,실제JPEG 영수증·공개 최종응답·schema를 검증합니다. 미확정 요청을 자동 재전송하지 않습니다.
- [마감 판독 보고서](experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/report/until1740.md), 같은 실험 runs/until1740-v1/의 protocol·selection·checkpoint-summary·verification 및 clips의 원문·이미지·요청 영수증, [코드 읽기](http://127.0.0.1:18766/read/S15P31E109-193).
- 공용P/Pretendard·strict 오류0/경고0·Chrome 렌더·고정 코드 읽기 HTTP200 확인. 실제 모델 정체·청구usage·비용은 미확인,새 모델 프로세스·직접API0.

<details><summary>이전 파일럿과 벤치 보존·한계</summary>

이전20원본 라벨링·고정 예측 벤치·후보 억제 완화의 protocol·소스·결과·실패 영수증을 보존합니다. 억제3→1초의17원본 결과는107→144후보,P90.65→90.28/R22.93→30.73%이며 운영 채택하지 않았습니다. 현재 continuation은 새 라벨링이며 재학습·새 벤치가 아닙니다.

미검수AI·TRAIN 개발 노출·짧은 길이 우선 마감 편향·1fps 미관측·의미 오류 반례가 남아 있습니다. 자기 공개 이력 조회는 격리하고 다른 외부 파일·schema 오류는 원문 보존 후 작업자를 멈춥니다. 사용자 콘솔은 종료하지 않습니다. 남은 영상과 미확정UUID부터 원래 대화에서 재개해야 합니다. 전체100 완료·정확도·서비스 비용 개선·운영 승격·병합을 주장하지 않습니다. Task193은 계속 진행 중입니다.

초기 체크포인트의 MR본문 한국어 인코딩 오류를 확인해 UTF8 템플릿으로 수정했습니다. 이전 소스와 수정 영수증을 보존하며 라벨 원문·모델 요청은 변경하지 않았습니다. 원격 본문·자동 종료 문구 확인은 별도 영수증에 남깁니다.

</details>
