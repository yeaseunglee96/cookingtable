# W32 fixed-candidate ranking diagnosis

## 밀도에 대한 해석

원래 W32의32편 경계 선택을 모두 정확히 재현한 뒤, 정답419개·동일한 후보6,807개에서 순위만 평가했다. 이는 경계 수 제한·근접 후보 억제 전의 **일대일 all-points precision-envelope AP**이며 실제 분할 F1이나 새 검출기 성능이 아니다. 동일 점수는 한꺼번에 포함하고, 한 정답 주변의 여러 후보를 여러 적중으로 세지 않았다. 전체6,807개 임계값의 매칭 수를 두 알고리즘으로 확인했다.

| 사람 분할 밀도 | 영상 | 실제 점수의 영상 평균 AP | 모든 점수가 같을 때 영상 평균 AP |
|---|---:|---:|---:|
| 듬성: 분당2개 미만 | 10 | 23.83% | 3.10% |
| 중간: 분당2–4개 미만 | 15 | 29.30% | 5.59% |
| 촘촘: 분당4개 이상 | 7 | 30.54% | 10.48% |

AP도 밀도에서 자유롭지 않다. 모든 후보에 같은 점수를 줘도 촘촘한 영상의 값이 높다. 이 대조값은 **무작위 순위의 기대값이 아니다**. 높은 dense AP만으로 촘촘한 분할에서 의미 판단이 더 정확하다고 결론내리지 않는다. [동일 후보·동일 정답의 밀도별 대조표](density_baseline_comparison.csv), [영상별 대조](per_video_density_baseline.csv), [독립 매칭 검증](density_baseline_validation.json)을 추가했다.

종합 AP18.64%와 영상 평균 AP27.86%도 같은 집계가 아니다. 영상별 정답 수 가중과 영상 간 점수 척도의 차이가 모두 영향을 줄 수 있다. 이 차이만으로 보정 실패의 원인을 입증하지는 않는다. 경계만 출력하는 방법에서 행동 클래스 AP를 만들지 않았다. 실제 F1·영상 평균 F1·밀도별 P/R/F1·FP/분·대칭 구간 IoU와 함께 볼 보조 진단이다. 사람451구간·419경계와 ±1초 F1 85% 목표는 그대로이며, AP를85% 목표로 바꾸지 않는다.

All-points precision-envelope AP on raw candidates before spacing/caps;duplicates compete. Pooled fold-selected scores are not cross-video calibrated. AP is not F1 or new detector performance;no GT-derived threshold deployed.

Pooled one-to-one AP: 18.64%;mean video AP: 27.86%;all-equal-score AP on same universe: 5.72%.
Candidate coverage is404/419 references,not a deployable detector result. Original32 selected DP timestamp arrays reproduced exactly. No new encoder forward or paid call.

| Human density | Videos | Mean video AP |
|---|---:|---:|
| sparse | 10 | 23.83% |
| middle | 15 | 29.30% |
| dense | 7 | 30.54% |

![Raw candidate precision-recall envelope](precision_recall.svg)

Every exact score tie is included as one threshold group. Every threshold TP count was independently matched by two algorithms. Uncovered GT stays in the recall denominator. Labels and tolerance unchanged.

This adds a ranking diagnostic to precision/recall/F1,density slices,FP/minute and symmetric IoU. It cannot replace actual selected-boundary evaluation,prove semantic detail is bad,or establish independent generalization. No semantic class AP is inferred from boundary-only outputs.

[All candidate scores](candidate_scores.csv),[threshold curves](precision_recall.csv),[per-video AP](per_video.csv),[reconstruction evidence](score_reconstruction_validation.json),[matching validation](validation.json).
