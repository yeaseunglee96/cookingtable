# 고정 예측의 영상별 경계 개수 상한

**GT를 바꾸지 않는 사후 진단**이다. 영상 i에서 일대일 TP는 아무리 시간을 잘 옮겨도 min(예측 수, GT 수) 이하다. 따라서 현재 영상별 예측 수를 유지한 micro F1 상한은 2Σmin(Pi,Gi)/(ΣPi+ΣGi)다. 실제 검출 성능이나 달성 가능한 알고리즘 점수가 아니다. 영상 간 개수를 합친 단순 상한과 달리 다른 영상의 예측으로 이 영상의 GT를 맞출 수 없다는 제약을 포함한다.

| 방법 | 밀도 | 현재 F1 | 영상별 개수 고정 F1 상한 | 영상별 과잉 / 부족 | 85%가 가능해지기 위한 최소 개수 편집(oracle) |
|---|---|---:|---:|---:|---:|
| 20261020_wave10_context_exemplar_full32 | all | 41.1% | 81.1% | 96 / 68 | 30 |
| 20261020_wave10_context_exemplar_full32 | under_2_per_min | 32.9% | 64.8% | 77 / 0 | 52 |
| 20261020_wave10_context_exemplar_full32 | 2_to_4_per_min | 39.9% | 92.7% | 19 / 9 | 0 |
| 20261020_wave10_context_exemplar_full32 | at_least_4_per_min | 49.8% | 77.4% | 0 / 59 | 18 |
| 20261020_wave22_adaptive_fusion_deduplicated32 | all | 39.8% | 80.3% | 107 / 66 | 36 |
| 20261020_wave22_adaptive_fusion_deduplicated32 | under_2_per_min | 33.2% | 63.7% | 81 / 0 | 56 |
| 20261020_wave22_adaptive_fusion_deduplicated32 | 2_to_4_per_min | 40.0% | 91.6% | 26 / 7 | 0 |
| 20261020_wave22_adaptive_fusion_deduplicated32 | at_least_4_per_min | 45.2% | 77.4% | 0 / 59 | 18 |
| 20261020_wave25_recurrence_global32 | all | 30.7% | 78.1% | 185 / 32 | 70 |
| 20261020_wave25_recurrence_global32 | under_2_per_min | 23.3% | 55.3% | 115 / 0 | 90 |
| 20261020_wave25_recurrence_global32 | 2_to_4_per_min | 30.9% | 84.3% | 70 / 0 | 4 |
| 20261020_wave25_recurrence_global32 | at_least_4_per_min | 36.8% | 88.9% | 0 / 32 | 0 |
| 20261020_wave6_state_activity_fusion | all | 37.3% | 69.6% | 273 / 50 | 176 |
| 20261020_wave6_state_activity_fusion | under_2_per_min | 27.8% | 47.0% | 160 / 0 | 135 |
| 20261020_wave6_state_activity_fusion | 2_to_4_per_min | 42.1% | 76.9% | 113 / 0 | 47 |
| 20261020_wave6_state_activity_fusion | at_least_4_per_min | 39.3% | 81.5% | 0 / 50 | 9 |

과잉은 각 영상에서 max(Pi−Gi,0), 부족은 max(Gi−Pi,0)를 더한 값이다. 두 값은 현재 실제 FP/FN과 다르다. 위치를 이미 완벽하게 맞춘다는 비현실적인 조건에서 계산한 개수 불균형이다.

최소 개수 편집은 부족한 영상에 후보 하나를 추가하거나 과잉인 영상에서 하나를 제거하는 oracle 편집의 하한이다. 현재 TP가 이미 위 상한과 같다고 가정하고, 가능한 추가/제거 수를 전부 비교했다. 실제 알고리즘의 오차는 더 클 수 있다. 이 계산에 사용하는 GT 개수는 진단 전용이며 테스트 영상의 검출기에 입력할 수 없다.

상한이 85%보다 낮으면 현재 예측의 시간 위치만 보정해서는 85%에 도달할 수 없다. 상한이 높아도 실제 달성을 보장하지 않는다. 사람의 촘촘함/듬성함을 오류로 분류하거나 GT를 병합하지 않는다. 기본 목표는 계속 ±1초 F1 85%다. 유료 호출·새 모델 추론은 0회다.
