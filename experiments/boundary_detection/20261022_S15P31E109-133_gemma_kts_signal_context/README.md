# Gemma·TCN·KTS 신호 곡선의 문맥 학습

[S15P31E109-133](https://ssafy.atlassian.net/browse/S15P31E109-133), Epic1 / 대표 Story31. 로컬 미커밋·미공유 실험.

**실행·검증 완료, 방법 채택 보류.** 주변 곡선 결합은 검증 F1 51.61%로 선택됐으나 개발테스트 F1 34.48%로 TCN단독36.36%보다 낮았다. TP14→25로 누락은 줄었지만 FP17→74로 늘었다. 같은 시점 결합37.59%보다도 낮아 이번 조건에서 주변 곡선 결합의 우위를 확인하지 못했다. [결과 보고서](runs/signal_context_v1/report.md) · [6편 전체 신호 그래프](runs/signal_context_v1/gallery.html) · [파이프라인 이미지](runs/signal_context_v1/figures/pipeline.png).

18모델7200updates, 학습·검증60.141초(인코더·영상디코딩 제외). 정상화18개 재계산, OOF그룹 제외, 과거Gram-KTS와60사례 동등성, 독립 greedy260행 매칭, 라벨없는 CPU6편 재현 최대오차2.92e-6<1e-5 및6개 수학 테스트 PASS. 같은 에이전트 세션의 별도 계산 검증이며 독립 사람/에이전트 검토는 아니다.

사용자 질문: Gemma에서 얻은 TCN과 KTS의 신호 주변 움직임을 함께 학습하면 경계 검출이 개선되는가?

시각화 그래프의 픽셀 대신 시간별 수치를 학습한다. 고정 Gemma 768차원에서 비인과 TCN의 확률곡선과 KTS 커널 산포 기반의 변화곡선을 만들고, 6채널 곡선에 두 번째 TCN을 적용한다. kernel3/dilation1·2·4는 입력 곡선 기준 앞뒤7초 문맥을 갖는다. KTS 자체는 비학습이며 전역 분할은 전체 영상을 사용한다.

기존 사람 개별 reviewed:true 32편/451구간만 사용한다. 역사적22훈련/4검증/6개발테스트와 source group 비중첩을 보존한다. 미검수 AI50은 사용하지 않는다. 기존6테스트는 이미 개발 노출된 자료로 독립 최종 일반화 평가가 아니다.

훈련 내부14그룹의4fold OOF를 새로 생성한다. OOF base는 held그룹을 정규화·가중치·학습·체크포인트 선택에서 모두 제외하며400업데이트 고정이다. 시드104/205평균을2차학습에 사용한다. 검증·테스트는 전체TRAIN22로 학습한 base2개를 쓴다. 최종 선택 이후 개발테스트를 추론하며 selection_freeze.json에 소스·체크포인트·임계값·방법선택을 고정한다.

비교는 TCN 단독, KTS 비학습 곡선, KTS 전역DP, TCN곡선만 문맥학습, KTS곡선만 문맥학습, 같은시점6채널 결합, ±7초6채널 문맥결합이다. 주지표는 검증선택 임계값+2초NMS의 micro F1±1초, 보조±3초다. 고정4후보/분은 별도로 보고한다. 검증 F1최대/FP최소/임계값최대순으로 선택하며 최종 결과로 바꾸지 않는다. 추가모델18개·총7200updates가 고정 예산이다. 새 인코더·API·다운로드는 없다.

실제 결과와 검증은 아래 Run에서 확인한다. 기존 완료 Run은 덮어쓰지 않는다. 다시 학습하려면 새로운 Run이름을 사용한다.

```powershell
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261022_S15P31E109-133_gemma_kts_signal_context/tests.py
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261022_S15P31E109-133_gemma_kts_signal_context/run.py --run signal_context_v1
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261022_S15P31E109-133_gemma_kts_signal_context/verify.py --run signal_context_v1
```

[설정](config.yaml) · [실제 결과](runs/signal_context_v1/report.md) · [곡선 갤러리](runs/signal_context_v1/gallery.html) · [OOF 기록](runs/signal_context_v1/oof_audit.json) · [선택 동결](runs/signal_context_v1/selection_freeze.json)

모든 입력 OID·라벨해시·Gemma캐시 메타데이터와 SHA는 Run protocol.json에 기록한다. 원본·라벨·캐시·reviewed 플래그를 수정하지 않는다. 학습/평가 코드는 로컬 스냅샷이며 Git HEAD에 포함됐다고 주장하지 않는다.
