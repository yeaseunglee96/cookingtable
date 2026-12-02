# 보고서용 표 (16편, 실행 20261027_v1)

자동 생성. 보고서 5·6절에 옮겨 쓴다.

## 5절 결과 표

| 조건 | 역할 | 분당 판독 프레임 | 토큰 (대조군 대비) | F1 ±5초 | F1 ±1초 | 정밀도 | 재현율 | 짧은 구간 재현율 | ΔF1 대 대조군 [95%] | ΔF1 대 상한 [95%] | 라벨 유사도 개선율 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|
| control | 대조군 | 67.7 | 1.00 | 0.674 | 0.549 | 0.583 | 0.797 | 0.908 | – | -0.038 [-0.075, -0.005] | 0.347 | 1회 · 영상 16편 |
| full_s1batch | 상한 | 59.9 | 1.07 | 0.712 | 0.590 | 0.687 | 0.738 | 0.943 | +0.038 [+0.005, +0.078] | – | 0.351 | 1회 · 영상 16편 |
| m0_n15_b0 | 실험군 | 7.9 | 0.29 | 0.569 | 0.250 | 0.742 | 0.462 | 0.494 | -0.105 [-0.158, -0.043] | -0.143 [-0.211, -0.069] | 0.292 | 1회 · 영상 16편 |
| m2_nnone_b0 | 실험군 | 18.2 | 0.48 | 0.641 | 0.508 | 0.701 | 0.591 | 0.747 | -0.032 [-0.064, +0.003] | -0.070 [-0.109, -0.031] | 0.327 | 1회 · 영상 16편 |
| m2_n8_b0 | 실험군 | 23.4 | 0.53 | 0.709 | 0.526 | 0.743 | 0.678 | 0.839 | +0.036 [-0.004, +0.077] | -0.002 [-0.035, +0.030] | 0.334 | 1회 · 영상 16편 |
| m5_nnone_b0 | 실험군 | 31.0 | 0.66 | 0.698 | 0.581 | 0.732 | 0.668 | 0.839 | +0.025 [-0.008, +0.065] | -0.013 [-0.041, +0.013] | 0.345 | 1회 · 영상 16편 |
| m3_n5_b0 | 실험군 | 30.7 | 0.64 | 0.703 | 0.530 | 0.711 | 0.696 | 0.874 | +0.030 [-0.004, +0.067] | -0.009 [-0.034, +0.021] | 0.346 | 1회 · 영상 16편 |

재현성 점검 (같은 영상 다시 판독):

- control@repeat: F1 ±5초 0.783 (영상 2편 · 같은 영상 본 판독과 비교는 영상별 표 참고)
- m2_n8_b0@repeat: F1 ±5초 0.744 (영상 2편 · 같은 영상 본 판독과 비교는 영상별 표 참고)

## 판정 기준 적용 (설계 4절, 잠정치)

- 마진·안전망 선택: 상한 대비 ΔF1 95% 하한 ≥ -0.05인 조합 ['m2_n8_b0', 'm5_nnone_b0', 'm3_n5_b0'] → 토큰이 가장 적은 조합 **m2_n8_b0**
- 주 비교 m2_n8_b0 대 대조군: ΔF1 95% 하한 -0.004 (기준 ≥ -0.05), 토큰 절약 47% (기준 ≥ 30%) → **대신할 후보**

## 영상별 F1 ±5초

| video_id | 담당 | control | full_s1batch | m0_n15_b0 | m2_nnone_b0 | m2_n8_b0 | m5_nnone_b0 | m3_n5_b0 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 03c4a9ca683f | 박재현 | 0.800 | 0.909 | 0.545 | 0.783 | 0.870 | 0.909 | 0.870 |
| 07562391322b | 진미리 | 0.842 | 0.824 | 0.643 | 0.706 | 0.706 | 0.706 | 0.778 |
| 237df28acd31 | 진미리 | 0.733 | 0.769 | 0.537 | 0.605 | 0.727 | 0.696 | 0.723 |
| 42eb79bb7b8d | 박재현 | 0.703 | 0.774 | 0.714 | 0.839 | 0.828 | 0.828 | 0.727 |
| 4dfe8fdaf17a | 박재현 | 0.735 | 0.864 | 0.562 | 0.688 | 0.895 | 0.857 | 0.842 |
| 6ab41cfcdba4 | 진미리 | 0.512 | 0.588 | 0.400 | 0.467 | 0.562 | 0.533 | 0.571 |
| 714664eea0a8 | 진미리 | 0.727 | 0.667 | 1.000 | 0.667 | 0.667 | 0.667 | 0.667 |
| a4662d08597e | 박재현 | 0.578 | 0.526 | 0.471 | 0.550 | 0.526 | 0.550 | 0.550 |
| aa528944a4a3 | 진미리 | 0.594 | 0.561 | 0.531 | 0.500 | 0.545 | 0.597 | 0.545 |
| ae125f5dd5b3 | 박재현 | 0.678 | 0.694 | 0.462 | 0.625 | 0.731 | 0.667 | 0.625 |
| ca2f567d41c9 | 박재현 | 0.618 | 0.571 | 0.611 | 0.615 | 0.700 | 0.600 | 0.683 |
| cb17d5707819 | 박재현 | 0.419 | 0.439 | 0.571 | 0.414 | 0.452 | 0.471 | 0.485 |
| d9d173a08b13 | 진미리 | 0.723 | 0.895 | 0.645 | 0.788 | 0.909 | 0.909 | 0.909 |
| dccab305e722 | 박재현 | 0.800 | 0.914 | 0.593 | 0.774 | 0.774 | 0.774 | 0.849 |
| e278c5b57242 | 진미리 | 0.882 | 0.875 | 0.609 | 0.786 | 0.867 | 0.875 | 0.875 |
| e65db103d9c6 | 진미리 | 0.625 | 0.720 | 0.600 | 0.636 | 0.720 | 0.750 | 0.741 |

## 놓친 정답 경계 원인 (그림 5)

| 조건 | 관측 안 함 | 판독 오류 | 구간화 | 합계 |
|---|---:|---:|---:|---:|
| control | 1 | 57 | 0 | 58 |
| full_s1batch | 1 | 71 | 3 | 75 |
| m0_n15_b0 | 103 | 41 | 10 | 154 |
| m2_nnone_b0 | 71 | 44 | 2 | 117 |
| m2_n8_b0 | 25 | 64 | 3 | 92 |
| m5_nnone_b0 | 46 | 45 | 4 | 95 |
| m3_n5_b0 | 2 | 82 | 3 | 87 |

## 6절 사례 후보 (m2_n8_b0이 놓친 정답 경계 전체)

| video_id | 담당 | 시각 | 정답 앞 → 뒤 | 뒤 구간 길이 | 원인 | S1 후보까지 | 판독 앞 / 뒤 |
|---|---|---:|---|---:|---|---:|---|
| 07562391322b | 진미리 | 1:10 | Cooking onions and garlic → Adding vegetables | 1.0초 | 관측 안 함 | 9.0초 | – / Cooking onions |
| 07562391322b | 진미리 | 1:11 | Adding vegetables → Cooking vegetables | 8.1초 | 관측 안 함 | 8.0초 | – / Cooking onions |
| 237df28acd31 | 진미리 | 2:40 | Cooking pasta with sauce → Adding seasoning | 1.0초 | 관측 안 함 | 9.0초 | – / Adding seasoning |
| 237df28acd31 | 진미리 | 4:17 | Cooking pasta in sauce → Mixing ingredients | 30.1초 | 관측 안 함 | 7.5초 | Cooking spaghetti / – |
| 237df28acd31 | 진미리 | 5:33 | Mixing ingredients → Cooking pasta in sauce | 7.5초 | 관측 안 함 | 22.1초 | – / Cooking spaghetti |
| 237df28acd31 | 진미리 | 5:41 | Cooking pasta in sauce → Cooking pasta in sauce | 14.6초 | 관측 안 함 | 14.6초 | – / Cooking spaghetti |
| 42eb79bb7b8d | 박재현 | 3:54 | Mixing ingredients → Leaving to cook | 10.7초 | 관측 안 함 | 10.7초 | Cooking beef / – |
| 4dfe8fdaf17a | 박재현 | 4:28 | Adding parmesan cheese → Leaving to cook | 2.0초 | 관측 안 함 | 4.0초 | Adding parmesan cheese / – |
| 6ab41cfcdba4 | 진미리 | 1:30 | Add rice and stir-fry with the mixture → Season and stir-fry the rice | 30.1초 | 관측 안 함 | 26.0초 | Frying rice / – |
| a4662d08597e | 박재현 | 6:58 | Cooking udon in broth → Turning off stove | 1.8초 | 관측 안 함 | 1.1초 | Cooking soup / – |
| aa528944a4a3 | 진미리 | 1:11 | Leaving to cook → Mixing ingredients | 4.9초 | 관측 안 함 | 7.5초 | – / Cooking onions |
| aa528944a4a3 | 진미리 | 1:33 | Mixing ingredients → Leaving to cook | 24.9초 | 관측 안 함 | 6.7초 | – / Cooking ingredients |
| aa528944a4a3 | 진미리 | 2:47 | Adding cheese → Adding seasoning | 8.1초 | 관측 안 함 | 7.9초 | – / Cooking ingredients |
| aa528944a4a3 | 진미리 | 3:41 | Adding rice → Leaving to cook | 6.2초 | 관측 안 함 | 5.3초 | – / Cooking ingredients |
| aa528944a4a3 | 진미리 | 4:41 | Leaving to cook → Mixing ingredients | 12.7초 | 관측 안 함 | 31.8초 | Cooking ingredients / – |
| aa528944a4a3 | 진미리 | 4:54 | Mixing ingredients → Leaving to cook | 28.6초 | 관측 안 함 | 44.5초 | – / Cooking ingredients |
| aa528944a4a3 | 진미리 | 5:33 | Mixing ingredients → Leaving to cook | 26.1초 | 관측 안 함 | 36.7초 | – / Cooking ingredients |
| aa528944a4a3 | 진미리 | 5:59 | Leaving to cook → Mixing ingredients | 24.6초 | 관측 안 함 | 10.6초 | – / Cooking ingredients |
| ae125f5dd5b3 | 박재현 | 1:09 | Adding onions → Cooking onions | 22.2초 | 관측 안 함 | 3.6초 | – / Cooking onions |
| ae125f5dd5b3 | 박재현 | 1:49 | Cooking ingredients → Leaving to cook | 29.6초 | 관측 안 함 | 13.7초 | – / Cooking shrimp, mushrooms, and bacon |
| ae125f5dd5b3 | 박재현 | 4:24 | Leaving to cook → Mixing ingredients | 22.2초 | 관측 안 함 | 20.7초 | Cooking risotto / – |
| ae125f5dd5b3 | 박재현 | 4:46 | Mixing ingredients → Leaving to cook | 8.6초 | 관측 안 함 | 19.1초 | – / Cooking risotto |
| ca2f567d41c9 | 박재현 | 5:27 | Leaving to cook → Mixing ingredients | 17.0초 | 관측 안 함 | 16.3초 | – / Cooking risotto |
| cb17d5707819 | 박재현 | 2:09 | Season the rice and finish with greens → Add the chopped meat and combine | 10.5초 | 관측 안 함 | 10.5초 | Stir-frying rice / – |
| e65db103d9c6 | 진미리 | 3:46 | String ingredients and Cooking fried rice → Adding greens | 5.0초 | 관측 안 함 | 105.2초 | Cooking ingredients / – |
| 237df28acd31 | 진미리 | 2:35 | Cooking pasta with sauce → Adding seasoning | 1.0초 | 구간화 | 7.0초 | Cooking spaghetti / Adding seasoning |
| d9d173a08b13 | 진미리 | 0:44 | Adding onions → Leaving to cook | 8.0초 | 구간화 | 0.0초 | Heating oil / Cooking onions |
| dccab305e722 | 박재현 | 0:20 | Cooking eggs → Cooking eggs | 3.0초 | 구간화 | 2.0초 | Adding egg / Frying egg |
| 03c4a9ca683f | 박재현 | 0:12 | Heating the oiled wok → Tilting the wok | 9.5초 | 판독 오류 | 1.0초 | Heating oil / Heating oil |
| 03c4a9ca683f | 박재현 | 1:23 | Adding bok choy → Stirring bok choy | 27.5초 | 판독 오류 | 10.0초 | Cooking bok choy / Cooking bok choy |
| 07562391322b | 진미리 | 0:05 | Empty pan on stove → Heating pan | 3.0초 | 판독 오류 | 0.0초 | Preheating pan / Preheating pan |
| 07562391322b | 진미리 | 1:19 | Cooking vegetables → Leaving to cook | 46.9초 | 판독 오류 | 0.1초 | Cooking onions / Cooking onions |
| 07562391322b | 진미리 | 3:02 | Cooking beef and vegetables → Leaving to cook | 11.0초 | 판독 오류 | 0.0초 | Cooking beef / Cooking beef |
| 07562391322b | 진미리 | 3:58 | Cooking beef and vegetables → Leaving to cook | 11.0초 | 판독 오류 | 0.0초 | Cooking beef / Cooking beef |
| 237df28acd31 | 진미리 | 0:01 | Preheating pan → Turning on stove | 2.0초 | 판독 오류 | 7.0초 | Preheating pan / Preheating pan |
| 237df28acd31 | 진미리 | 0:03 | Turning on stove → Heating pan | 5.0초 | 판독 오류 | 5.0초 | Preheating pan / Preheating pan |
| 237df28acd31 | 진미리 | 3:03 | Mixing ingredients → Cooking pasta in sauce | 36.0초 | 판독 오류 | 0.2초 | Cooking spaghetti / Cooking spaghetti |
| 237df28acd31 | 진미리 | 3:39 | Cooking pasta in sauce → Mixing ingredients | 6.0초 | 판독 오류 | 11.7초 | Cooking spaghetti / Cooking spaghetti |
| 237df28acd31 | 진미리 | 3:45 | Mixing ingredients → Cooking pasta in sauce | 32.3초 | 판독 오류 | 5.8초 | Cooking spaghetti / Cooking spaghetti |
| 237df28acd31 | 진미리 | 4:47 | Mixing ingredients → Cooking pasta in sauce | 36.9초 | 판독 오류 | 0.4초 | Cooking spaghetti / Cooking spaghetti |
| 237df28acd31 | 진미리 | 5:24 | Cooking pasta in sauce → Mixing ingredients | 9.4초 | 판독 오류 | 31.5초 | Cooking spaghetti / Cooking spaghetti |
| 42eb79bb7b8d | 박재현 | 3:01 | Cooking meat and vegetables → Adding enoki mushrooms | 5.3초 | 판독 오류 | 1.3초 | Cooking beef / Cooking beef |
| 42eb79bb7b8d | 박재현 | 3:07 | Adding enoki mushrooms → Adding enoki mushrooms | 22.0초 | 판독 오류 | 1.0초 | Cooking beef / Cooking beef |
| 42eb79bb7b8d | 박재현 | 3:29 | Adding enoki mushrooms → Leaving to cook | 9.9초 | 판독 오류 | 0.0초 | Cooking beef / Cooking beef |
| 42eb79bb7b8d | 박재현 | 3:38 | Leaving to cook → Mixing ingredients | 15.5초 | 판독 오류 | 0.1초 | Cooking beef / Cooking beef |
| 4dfe8fdaf17a | 박재현 | 4:17 | Cooking spaghetti → Adjusting heat | 7.0초 | 판독 오류 | 7.0초 | Cooking spaghetti / Cooking spaghetti |
| 6ab41cfcdba4 | 진미리 | 2:29 | add soy sauce and stir-fry the rice → Add shrimp and greens and finish the rice | 19.0초 | 판독 오류 | 20.0초 | Frying rice / Frying rice |
| a4662d08597e | 박재현 | 0:59 | Cooking kimchi and onions → Leaving to cook | 20.6초 | 판독 오류 | 0.1초 | Cooking meat and onions / Cooking meat and onions |
| a4662d08597e | 박재현 | 1:19 | Leaving to cook → Cooking kimchi and onions | 25.8초 | 판독 오류 | 0.3초 | Cooking meat and onions / Cooking meat and onions |
| a4662d08597e | 박재현 | 1:45 | Cooking kimchi and onions → Leaving to cook | 5.7초 | 판독 오류 | 0.6초 | Cooking meat and onions / Cooking meat and onions |
| a4662d08597e | 박재현 | 1:51 | Leaving to cook → Mixing ingredients | 8.0초 | 판독 오류 | 5.1초 | Cooking meat and onions / Cooking meat and onions |
| a4662d08597e | 박재현 | 1:59 | Mixing ingredients → Leaving to cook | 16.9초 | 판독 오류 | 0.1초 | Cooking meat and onions / Cooking meat and onions |
| a4662d08597e | 박재현 | 2:16 | Leaving to cook → Cooking kimchi and onions | 25.5초 | 판독 오류 | 0.0초 | Cooking meat and onions / Cooking meat and onions |
| a4662d08597e | 박재현 | 3:04 | Leaving to cook → Adding sauce | 12.3초 | 판독 오류 | 2.0초 | Cooking soup / Cooking soup |
| a4662d08597e | 박재현 | 3:32 | Mixing ingredients → Leaving to cook | 154.5초 | 판독 오류 | 0.1초 | Cooking soup / Cooking soup |
| a4662d08597e | 박재현 | 6:06 | Leaving to cook → Mixing ingredients | 13.4초 | 판독 오류 | 1.4초 | Cooking soup / Cooking soup |
| a4662d08597e | 박재현 | 6:20 | Mixing ingredients → Leaving to cook | 18.0초 | 판독 오류 | 12.1초 | Cooking soup / Cooking soup |
| a4662d08597e | 박재현 | 6:38 | Leaving to cook → Mixing ingredients | 6.0초 | 판독 오류 | 0.1초 | Cooking soup / Cooking soup |
| a4662d08597e | 박재현 | 6:44 | Mixing ingredients → Leaving to cook | 9.3초 | 판독 오류 | 0.1초 | Cooking soup / Cooking soup |
| a4662d08597e | 박재현 | 6:53 | Leaving to cook → Cooking udon in broth | 4.8초 | 판독 오류 | 1.3초 | Cooking soup / Cooking soup |
| aa528944a4a3 | 진미리 | 0:51 | Adding onions → Leaving to cook | 6.4초 | 판독 오류 | 0.5초 | Cooking onions / Cooking onions |
| aa528944a4a3 | 진미리 | 0:57 | Leaving to cook → Mixing ingredients | 4.4초 | 판독 오류 | 1.0초 | Cooking onions / Cooking onions |
| aa528944a4a3 | 진미리 | 1:02 | Mixing ingredients → Leaving to cook | 9.2초 | 판독 오류 | 5.3초 | Cooking onions / Cooking onions |
| aa528944a4a3 | 진미리 | 1:16 | Mixing ingredients → Leaving to cook | 2.9초 | 판독 오류 | 2.6초 | Cooking onions / Cooking onions |
| aa528944a4a3 | 진미리 | 1:58 | Leaving to cook → Mixing ingredients | 14.2초 | 판독 오류 | 1.1초 | Cooking ingredients / Cooking ingredients |
| aa528944a4a3 | 진미리 | 2:12 | Mixing ingredients → Leaving to cook | 11.9초 | 판독 오류 | 11.7초 | Cooking ingredients / Cooking ingredients |
| aa528944a4a3 | 진미리 | 3:56 | Adding seasoning → Mixing ingredients | 14.5초 | 판독 오류 | 0.1초 | Cooking ingredients / Cooking ingredients |
| aa528944a4a3 | 진미리 | 4:10 | Mixing ingredients → Leaving to cook | 31.2초 | 판독 오류 | 0.6초 | Cooking ingredients / Cooking ingredients |
| aa528944a4a3 | 진미리 | 5:23 | Leaving to cook → Mixing ingredients | 10.1초 | 판독 오류 | 46.9초 | Cooking ingredients / Cooking ingredients |
| ae125f5dd5b3 | 박재현 | 1:42 | Adding ingredients → Cooking ingredients | 7.7초 | 판독 오류 | 6.0초 | Cooking shrimp, mushrooms, and bacon / Cooking shrimp, mushrooms, and bacon |
| ae125f5dd5b3 | 박재현 | 2:44 | Adding rice → Pressing rice | 11.2초 | 판독 오류 | 5.1초 | Cooking risotto / Cooking risotto |
| ae125f5dd5b3 | 박재현 | 3:45 | Mixing ingredients → Leaving to cook | 4.5초 | 판독 오류 | 0.2초 | Cooking risotto / Cooking risotto |
| ae125f5dd5b3 | 박재현 | 4:04 | Mixing ingredients → Leaving to cook | 20.3초 | 판독 오류 | 0.4초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 0:53 | Adding onions → Cooking onions | 21.8초 | 판독 오류 | 0.9초 | Cooking onions / Cooking onions |
| ca2f567d41c9 | 박재현 | 2:48 | Pressing rice → Leaving to cook | 33.6초 | 판독 오류 | 0.6초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 3:22 | Leaving to cook → Mixing ingredients | 29.5초 | 판독 오류 | 1.0초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 3:51 | Mixing ingredients → Leaving to cook | 27.5초 | 판독 오류 | 0.6초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 4:19 | Leaving to cook → Mixing ingredients | 13.3초 | 판독 오류 | 2.1초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 4:32 | Mixing ingredients → Leaving to cook | 55.3초 | 판독 오류 | 2.7초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 5:44 | Mixing ingredients → Leaving to cook | 50.9초 | 판독 오류 | 0.6초 | Cooking risotto / Cooking risotto |
| ca2f567d41c9 | 박재현 | 6:35 | Leaving to cook → Mixing ingredients | 28.0초 | 판독 오류 | 4.6초 | Cooking risotto / Cooking risotto |
| cb17d5707819 | 박재현 | 1:18 | Add rice and stir-fry → Season the rice and finish with greens | 51.0초 | 판독 오류 | 1.5초 | Stir-frying rice / Stir-frying rice |
| d9d173a08b13 | 진미리 | 0:53 | Adding bacon, Adding garlic → Adding garlic | 2.0초 | 판독 오류 | 1.0초 | Adding bacon and mushrooms / Adding bacon and mushrooms |
| d9d173a08b13 | 진미리 | 5:41 | Cooking pasta → Adjusting heat | 15.0초 | 판독 오류 | 15.0초 | Cooking onions, bacon, mushrooms, sauce, and spaghetti / Cooking onions, bacon, mushrooms, sauce, and spaghetti |
| dccab305e722 | 박재현 | 0:06 | Adding egg → Cooking eggs | 1.0초 | 판독 오류 | 2.0초 | Adding egg / Adding egg |
| dccab305e722 | 박재현 | 0:31 | Cooking eggs → Adding eggs | 1.0초 | 판독 오류 | 6.0초 | Frying egg / Frying egg |
| dccab305e722 | 박재현 | 0:32 | Adding eggs → Cooking eggs | 33.0초 | 판독 오류 | 7.0초 | Frying egg / Frying egg |
| dccab305e722 | 박재현 | 1:08 | Cooking eggs and vegetables → Adding vegetables | 1.0초 | 판독 오류 | 3.0초 | Frying egg and vegetables / Frying egg and vegetables |
| dccab305e722 | 박재현 | 1:09 | Adding vegetables → Cooking vegetables and eggs | 15.0초 | 판독 오류 | 4.0초 | Frying egg and vegetables / Frying egg and vegetables |
| dccab305e722 | 박재현 | 1:28 | Cooking vegetables and eggs → Cooking vegetables, eggs, and cheese | 19.0초 | 판독 오류 | 4.0초 | Frying egg, vegetables and cheese / Frying egg, vegetables and cheese |
| e278c5b57242 | 진미리 | 0:01 | Empty pan on stovetop → Heating pan | 3.0초 | 판독 오류 | 3.0초 | Preheating pan / Preheating pan |
| e278c5b57242 | 진미리 | 2:25 | Cooking meat and vegetables → Leaving to cook | 26.6초 | 판독 오류 | 0.4초 | Cooking meat and aromatics / Cooking meat and aromatics |
