# 검수 경계 기반 S1 지도 학습 · 완료

[Jira S15P31E109-91](https://ssafy.atlassian.net/browse/S15P31E109-91)

청경채 새 검수본을 포함해 41편·42개 개인 참조·525개 체크 구간으로 차분, MobileNet 벡터, DINO 벡터와 결합 S1을 학습했다. 동일 영상·출처는 같은 폴드에 묶었다. 공통 32편(419개 내부 경계)과 확장 41편(483개)을 별도 보고한다. 원본 라벨이나 검수 체크는 변경하지 않았다.

영상마다 고유 프레임 수를 정확히 맞춘 2,269장 비교에서 A는 native DINO PELT RBF 38.3%, 균일 프레임 쌍 9.6%, 차분 TCN 48.4%, 소형 벡터 TCN 52.1%, 소형 결합 TCN 51.5%, DINO 결합 TCN 54.3%였다. **저예산 S1의 추가 가치는 확인했지만, 고예산에서는 균일 선택이 더 강한 구간이 있다.**

- [최종 비교 보고서](runs/20261020_full41_comparison_v2/report.md) · [판단·모델·실패 사례](CONCLUSION.md)
- [A–고유 프레임 곡선](runs/20261020_full41_comparison_v2/budget_curves.png)
- [최종 전체 자료 학습 모델 설명](runs/20261020_final41_s1_v1/protocol.json)
- [41편 사례 점검](runs/20261020_visual_cases41_v2/assistant_visual_review.md)
- [현재 체크 자료 감사](runs/20261020_cohort_audit_v2/cohort.json)

## 해석

A는 `left < 사람 경계 <= right`이며 `right-left <= 1초`인 관측 기회다. 의미·의도·동작명·최종 분할 정확도가 아니다. 예산은 중복 제거한 관측 프레임 수다. 전체 영상의 2fps 특징 추출 비용은 별도다. 생성형/VLM API 호출은 0회다.

결과는 이미 개발에 노출된 자료의 출처 그룹 교차 검증이다. 독립 최종 테스트로 부르지 않는다. v1의 영상 끝 반올림 경계 오류를 정정하고 체크포인트 선택까지 다시 실행한 **v2만 최종 수치**로 사용한다. 과거 실행은 그대로 보존했다.

## 소형 모델 실행

Python 3.12 / torch 2.7.1 / torchvision 0.22.1 환경을 사용했다. Windows GPU 환경 전체는 `environment-lock-windows.txt`에 기록했다. 최소 추론 의존성은 torch, torchvision, numpy, opencv-python-headless, imageio-ffmpeg다. PyTorch는 해당 장비의 CUDA/CPU 빌드에 맞춰 설치한다.

저장소 또는 공유 ZIP 루트에서 실행한다. 출력 파일이 이미 있으면 덮어쓰지 않는다.

```powershell
$s1 = 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
python "$s1/predict_video.py" --video 'INPUT.mp4' --checkpoint "$s1/runs/20261020_final41_s1_v1/small_s1.pt" --encoder "$s1/runs/20261020_final41_s1_v1/mobilenet_encoder.pt" --budget-fps 0.25 --output 's1-observations.json'
```

출력은 2fps의 시각별 S1 점수와 선택 시각이다. 가변 프레임 영상은 실제 길이를 `--duration-s`로 명시할 수 있다. 인코더 가중치는 로컬에서 읽는다. 최종 전체 자료 학습 가중치 자체의 일반화 점수는 따로 측정하지 않았으며, 위 수치는 같은 레시피의 OOF 모델 결과다. 현재 CLI는 오프라인 VOD 프로토타입이며 일괄 디코딩하므로 매우 긴 영상에는 메모리 사용량도 확인해야 한다.

## 재현·검증

정식 학습 실행은 `20261020_full41_mobile_v2`, `20261020_full41_dino_v2`, 비학습은 `20261020_nonlearned_dino_rbf_41_v2`, 전체 자료 최종 모델은 `20261020_final41_s1_v1`이다. 각 protocol, 학습/검증/평가 목록, 해시, 체크포인트, OOF 점수, 선택 프레임을 보존했다. `corrected_pipeline.py`, `train_v2.py`, `baselines_v2.py`, `report_v2.py`가 수정된 실행 코드다. 기존 실행 폴더에는 덮어쓰지 않는다.

두 인코더 합계 96개 분할 영수증, 선택 조건 17,666개, 참조 포착 판정 218,284개를 독립 재계산하고 OOF 시드 평균도 다시 조립했다. 원영상 추론과 캐시 특징 추론은 432개 시점에서 점수 차이 0, 선택 시각 동일로 검산했다.

코드는 로컬 미커밋 상태다. 보고서·곡선·소형 모델 공유 묶음은 Jira 첨부로 공유하며 Git 푸시·병합은 하지 않았다. 팀 공유용 한 장 파이프라인은 별도 [S15P31E109-92](https://ssafy.atlassian.net/browse/S15P31E109-92)에 PNG/SVG로 첨부했다.
