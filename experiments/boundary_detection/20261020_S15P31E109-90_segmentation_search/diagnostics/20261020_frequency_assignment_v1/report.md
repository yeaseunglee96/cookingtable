# 빈도별 hit의 최대TP 매칭 정책 민감도

Fixed published predictions only;group-hit sensitivity over all maximum-TP assignments,not uncertainty under the one specific current distance/tie rule. Not a confidence interval or new segmentation method.

기존 예측/정답/설정은 고정했다. 아래 범위는 모든 최대TP 일대일 매칭에서 해당 빈도층 hit를 최소/최대로 하는 범위다. 현재의 특정 거리/동점 규칙 자체가 불확정이라는 뜻이나 통계적 신뢰구간이 아니다. 각 층의 상한은 별도로 구하므로 함께 더해 새TP로 사용할 수 없다. 전체TP/P/R/F1은 바뀌지 않는다.

| 방법 / 목표 | 허용초 | 빈도층 | 현재 hit/전체 | 최대TP 매칭 허용범위 |
|---|---:|---|---:|---:|
| joint75/boundary_f1 | 1 | singleton | 56/107 | 56~57 |
| joint75/boundary_f1 | 1 | 2_to_4 | 47/102 | 46~50 |
| joint75/boundary_f1 | 1 | at_least_5 | 107/210 | 104~107 |
| joint75/boundary_f1 | 3 | singleton | 64/107 | 61~68 |
| joint75/boundary_f1 | 3 | 2_to_4 | 54/102 | 49~64 |
| joint75/boundary_f1 | 3 | at_least_5 | 123/210 | 114~127 |
| joint75/interval_iou | 1 | singleton | 81/107 | 81~83 |
| joint75/interval_iou | 1 | 2_to_4 | 65/102 | 64~65 |
| joint75/interval_iou | 1 | at_least_5 | 137/210 | 136~137 |
| joint75/interval_iou | 3 | singleton | 90/107 | 89~92 |
| joint75/interval_iou | 3 | 2_to_4 | 80/102 | 74~84 |
| joint75/interval_iou | 3 | at_least_5 | 163/210 | 159~168 |
| retrieved_mix3/boundary_f1 | 1 | singleton | 67/107 | 67~68 |
| retrieved_mix3/boundary_f1 | 1 | 2_to_4 | 53/102 | 51~55 |
| retrieved_mix3/boundary_f1 | 1 | at_least_5 | 119/210 | 117~120 |
| retrieved_mix3/boundary_f1 | 3 | singleton | 76/107 | 74~79 |
| retrieved_mix3/boundary_f1 | 3 | 2_to_4 | 66/102 | 59~75 |
| retrieved_mix3/boundary_f1 | 3 | at_least_5 | 142/210 | 134~149 |
| retrieved_mix3/interval_iou | 1 | singleton | 80/107 | 79~81 |
| retrieved_mix3/interval_iou | 1 | 2_to_4 | 64/102 | 62~67 |
| retrieved_mix3/interval_iou | 1 | at_least_5 | 129/210 | 127~130 |
| retrieved_mix3/interval_iou | 3 | singleton | 89/107 | 88~91 |
| retrieved_mix3/interval_iou | 3 | 2_to_4 | 73/102 | 65~79 |
| retrieved_mix3/interval_iou | 3 | at_least_5 | 155/210 | 150~162 |

빈도는 원문 소문자/공백 정규화 문자열 기준이다. 의미 클래스별 precision/F1을 만들지 않으며 GT를 합치거나 수정하지 않는다. 새 분할 방법/성능/완료run이 아니다. 주±1초F185%목표와 기존50완료/최고52.37%를 유지한다.
