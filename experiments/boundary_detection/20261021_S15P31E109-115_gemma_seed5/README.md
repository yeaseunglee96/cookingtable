# Gemma 비인과 TCN: 2seed와 5seed 비교

[S15P31E109-115](https://ssafy.atlassian.net/browse/S15P31E109-115), Epic1/대표Story31. 완료된109는 읽기 전용이며 후속5seed 확대 결과를 별도 보존한다.

기존104·205의8개 모델과 예측을 그대로 재사용하고, 결과를 보기 전 정한306·407·508의12개 모델을 학습한다. 총5seed×4개 원본그룹 fold=20개 모델이다. 각 새 모델은 기존과 같은400회 업데이트,1fps,32채널 비인과TCN,dilation1/2/4,train-only정규화/positive weight,validation BCE선택을 사용한다. 사람32편의451개 개별reviewed:true/419경계와 공통 시각 정렬을 그대로 사용한다.

각 영상의2개 또는5개 sigmoid 점수를 동일 가중 평균한 다음 같은 후보 순위를 계산한다. 주 지표는 분당4개±1초F1이며2/4/8개분·±0.5/1/3/5초 전체 결과와 개별seed를 공개한다. 최선seed 선택/부분집합 탐색/가중치조정/추가튜닝은 하지 않는다. seed가 늘었다고 항상 성능이 좋아지는 것은 아니다.

실행 전에 기존109의모든공개로컬해시와새입력을 확인하고 설정·소스·분할·환경을 protocol.json에 고정한다. `core_snapshot.py`는109의동결run.py와 바이트가 같은 복사본이며 기존 소스는 수정하지 않는다. 32편은 이미 개발에 노출된 자료다. seed5만으로 독립 최종 성능이나 통계적 유의성을 주장하지 않는다. 앙상블 추론 시TCN forward 수는2→5로2.5배이고 실제 종단간 지연은 측정하지 않는다. 새인코더/API/다운로드 없음.

저장소 루트에서 다음을 실행한다.

```powershell
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-115_gemma_seed5/run.py --run seed5_v1
& C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe experiments/boundary_detection/20261021_S15P31E109-115_gemma_seed5/verify.py --run seed5_v1
```

상태/결과는 runs/seed5_v1의protocol,progress,completion,report,verification 및 artifact_hashes를 따른다. 산출물은 로컬 미커밋·원격 미공유이며 기존 라벨/캐시/109증거를 덮어쓰지 않는다.
