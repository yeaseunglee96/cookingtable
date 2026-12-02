# S1 경계 검출: 문맥 재라벨 34원본 재학습·벤치 (2026-10-28)

- **결과·해설**: [상세 실험 보고서](report/analysis.md)와 [MR !167](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/167). 보고서는 게시 전 초안의 실험 근거와 그래프를 보존합니다.
- **질문**: 새 문맥 재라벨에서 S1의 recall이 낮은 것은 출력 수 때문인가? 새 라벨로 학습하면 F1이 얼마나 오르나?
- **결론(제안)**: 출력 수 때문이었습니다(같은 예산에서 frozen 0.949/0.168 ≈ 새 모델 0.947/0.168). HGB + 4fps 움직임 특징으로 원본 단위 교차검증 F1 ±3초는 0.286 → 0.792(운영점 A)입니다. precision 우선 운영점 B는 P 0.890 / F1 0.740입니다.
- **정답 성격**: AI 문맥 라벨(사람 검수 아님). ±3초 F1은 무정보 격자로도 0.743이 나와 포화됩니다. 비교는 ±1·±0초를 함께 봅니다.

| 파일 | 역할 |
|---|---|
| `build_dataset.py` | pilot20·until1740·이어하기 재라벨 → `data/context_labels.json` |
| `extract_motion.py` / `extract_flow.py` / `extract_hand.py` / `extract_convnext.py` | 4fps 움직임·HSV / 광류 / 피부색 손 대리 / ConvNeXt-Tiny 특징 (로컬 캐시, Git 제외). ConvNeXt는 CPU torch venv에서 실행 |
| `bench.py` | 원본 단위 5-fold 벤치. 모든 방법·운영점·매칭 |
| `report.py` | 그림 6개(SVG)와 `report/summary.json` |
| `runs/*.json` | 실행별 지표, fold 파라미터, 클립별 예측·점수 |

`runs/` 목록: `v1_baselines`(±3초 목적함수의 초기 실행, 보존), `v2_all`, `v3_stack`, `v4_motion`, `v5_flow`, `v6_seed1/2`, `v7_p90`, `v8_all_cohort`, `v9_hand`, `v10_convnext`, `v11_obj3`(±3초 목적함수 민감도), `v12_learning_curve`(학습 원본 25/50/75%). v2부터 decoder 목적함수는 ±1초 F1입니다.
