# 사람 분할 보존: 로컬 탐색 비교

목표는 ±1초 일대일 경계 F1 85%와 일대일 구간 평균 IoU 85%다. 사람 구간을 병합하거나 경계를 옮기지 않았다. **각 행은 한 선택 정책의 실제 결과**다. 서로 다른 정책의 F1과 IoU를 한 설정처럼 합치지 않는다. 현재 코호트는 개발에 노출되었으며 독립 최종 평가가 아니다.

유료 API 호출은 0회다. 로컬 CLIP·DINO의 실제 추론·재사용은 [이미지 특징 사용량](../feature_sets/20261020_local_clip_dino_2fps/usage_receipt.json), 동일 CLIP의 텍스트 66개 특징은 [별도 기록](../feature_sets/20261020_clip_action_text_v1/validation.json)에 있다. 수치 설정 수에는 같은 기준선·같은 예측이 반복될 수 있어 독립적인 방법/모델 수로 해석하지 않는다.

![같은 32편 정책의 실제 F1과 구간 IoU](same_cohort_tradeoff.svg)

## 32편 코호트

영상 구성과 fold가 다른 코호트의 수치를 직접 비교하지 않는다. `boundary_f1`과 `interval_iou`는 학습 fold에서 설정을 선택한 목표이며 표시된 F1/IoU 정의 자체를 바꾸지 않았다.

| 실행 / 선택 정책 | P | R | F1 | 영상 평균 구간 IoU | 대칭 IoU | FP/분 | 설정 | 근거 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| W1 / boundary_f1 | 23.4% | 43.9% | 30.5% | 49.4% | 25.8% | 4.08 | 2,362 | [보고서](../runs/20261020_wave1_peaks_cpd/report.md) / [원본 비교](../runs/20261020_wave1_peaks_cpd/timeline_viewer.html) |
| W1 / interval_iou | 22.0% | 58.9% | 32.0% | 49.7% | 21.3% | 5.92 | 2,362 | [보고서](../runs/20261020_wave1_peaks_cpd/report.md) / [원본 비교](../runs/20261020_wave1_peaks_cpd/timeline_viewer.html) |
| W2 / boundary_f1 | 23.9% | 37.2% | 29.1% | 47.0% | 27.4% | 3.36 | 2,916 | [보고서](../runs/20261020_wave2_activity_slopes/report.md) / [원본 비교](../runs/20261020_wave2_activity_slopes/timeline_viewer.html) |
| W2 / interval_iou | 25.4% | 46.8% | 32.9% | 50.3% | 26.7% | 3.88 | 2,916 | [보고서](../runs/20261020_wave2_activity_slopes/report.md) / [원본 비교](../runs/20261020_wave2_activity_slopes/timeline_viewer.html) |
| W3 / boundary_f1 | 25.2% | 38.2% | 30.3% | 45.6% | 27.5% | 3.22 | 3,024 | [보고서](../runs/20261020_wave3_spatial8/report.md) / [원본 비교](../runs/20261020_wave3_spatial8/timeline_viewer.html) |
| W3 / interval_iou | 19.2% | 51.8% | 28.0% | 50.1% | 18.6% | 6.18 | 3,024 | [보고서](../runs/20261020_wave3_spatial8/report.md) / [원본 비교](../runs/20261020_wave3_spatial8/timeline_viewer.html) |
| W6 / boundary_f1 | 30.8% | 47.3% | 37.3% | 49.4% | 29.1% | 3.00 | 3,780 | [보고서](../runs/20261020_wave6_state_activity_fusion/report.md) / [원본 비교](../runs/20261020_wave6_state_activity_fusion/timeline_viewer.html) |
| W6 / interval_iou | 27.3% | 57.3% | 37.0% | 51.4% | 23.9% | 4.32 | 3,780 | [보고서](../runs/20261020_wave6_state_activity_fusion/report.md) / [원본 비교](../runs/20261020_wave6_state_activity_fusion/timeline_viewer.html) |
| W8 / boundary_f1 | 28.7% | 46.5% | 35.5% | 47.0% | 27.0% | 3.28 | 3,514 | [보고서](../runs/20261020_wave8_local_embeddings_full32/report.md) / [원본 비교](../runs/20261020_wave8_local_embeddings_full32/timeline_viewer.html) |
| W8 / interval_iou | 21.3% | 58.9% | 31.3% | 49.3% | 21.0% | 6.17 | 3,514 | [보고서](../runs/20261020_wave8_local_embeddings_full32/report.md) / [원본 비교](../runs/20261020_wave8_local_embeddings_full32/timeline_viewer.html) |
| W9 / boundary_f1 | 37.5% | 31.7% | 34.4% | 50.1% | 46.4% | 1.50 | 864 | [보고서](../runs/20261020_wave9_reference_dtw_full32/report.md) / [원본 비교](../runs/20261020_wave9_reference_dtw_full32/timeline_viewer.html) |
| W9 / interval_iou | 30.8% | 46.3% | 37.0% | 51.8% | 36.1% | 2.94 | 864 | [보고서](../runs/20261020_wave9_reference_dtw_full32/report.md) / [원본 비교](../runs/20261020_wave9_reference_dtw_full32/timeline_viewer.html) |
| W10 / boundary_f1 | 39.8% | 42.5% | 41.1% | 48.6% | 37.5% | 1.82 | 2,304 | [보고서](../runs/20261020_wave10_context_exemplar_full32/report.md) / [원본 비교](../runs/20261020_wave10_context_exemplar_full32/timeline_viewer.html) |
| W10 / interval_iou | 26.4% | 57.0% | 36.1% | 54.2% | 25.1% | 4.49 | 2,304 | [보고서](../runs/20261020_wave10_context_exemplar_full32/report.md) / [원본 비교](../runs/20261020_wave10_context_exemplar_full32/timeline_viewer.html) |
| W11 / micro_f1 | 30.8% | 47.3% | 37.3% | 49.4% | 29.1% | 3.00 | 12,082 | [보고서](../runs/20261020_wave11_balanced_selection/report.md) / [원본 비교](../runs/20261020_wave11_balanced_selection/inspection/timeline_viewer.html) |
| W11 / macro_video_f1 | 32.6% | 44.4% | 37.6% | 49.2% | 31.5% | 2.59 | 12,082 | [보고서](../runs/20261020_wave11_balanced_selection/report.md) / [원본 비교](../runs/20261020_wave11_balanced_selection/inspection/timeline_viewer.html) |
| W11 / density_macro_f1 | 29.1% | 51.8% | 37.3% | 50.5% | 26.7% | 3.57 | 12,082 | [보고서](../runs/20261020_wave11_balanced_selection/report.md) / [원본 비교](../runs/20261020_wave11_balanced_selection/inspection/timeline_viewer.html) |
| W11 / density_min_f1 | 30.4% | 39.4% | 34.3% | 48.2% | 32.0% | 2.55 | 12,082 | [보고서](../runs/20261020_wave11_balanced_selection/report.md) / [원본 비교](../runs/20261020_wave11_balanced_selection/inspection/timeline_viewer.html) |
| W11 / interval_iou | 27.3% | 57.3% | 37.0% | 51.4% | 23.9% | 4.32 | 12,082 | [보고서](../runs/20261020_wave11_balanced_selection/report.md) / [원본 비교](../runs/20261020_wave11_balanced_selection/inspection/timeline_viewer.html) |
| W12 / boundary_f1 | 29.4% | 36.0% | 32.4% | 44.7% | 31.3% | 2.45 | 2,910 | [보고서](../runs/20261020_wave12_local_flow/report.md) / [원본 비교](../runs/20261020_wave12_local_flow/timeline_viewer.html) |
| W12 / interval_iou | 19.1% | 62.1% | 29.2% | 47.8% | 17.1% | 7.44 | 2,910 | [보고서](../runs/20261020_wave12_local_flow/report.md) / [원본 비교](../runs/20261020_wave12_local_flow/timeline_viewer.html) |
| W14 / boundary_f1 | 30.2% | 28.9% | 29.5% | 43.8% | 34.1% | 1.88 | 1,162 | [보고서](../runs/20261020_wave14_clip_states_full32/report.md) / [원본 비교](../runs/20261020_wave14_clip_states_full32/timeline_viewer.html) |
| W14 / interval_iou | 23.5% | 37.7% | 29.0% | 46.6% | 26.9% | 3.47 | 1,162 | [보고서](../runs/20261020_wave14_clip_states_full32/report.md) / [원본 비교](../runs/20261020_wave14_clip_states_full32/timeline_viewer.html) |
| W16 / boundary_f1 | 26.4% | 42.5% | 32.5% | 44.3% | 26.4% | 3.36 | 4,618 | [보고서](../runs/20261020_wave16_embedding_residuals_full32/report.md) / [원본 비교](../runs/20261020_wave16_embedding_residuals_full32/timeline_viewer.html) |
| W16 / interval_iou | 20.7% | 55.6% | 30.2% | 46.3% | 18.7% | 6.03 | 4,618 | [보고서](../runs/20261020_wave16_embedding_residuals_full32/report.md) / [원본 비교](../runs/20261020_wave16_embedding_residuals_full32/timeline_viewer.html) |
| W17 / boundary_f1 | 29.3% | 37.5% | 32.9% | 45.2% | 31.1% | 2.56 | 930 | [보고서](../runs/20261020_wave17_audio_fusion/report.md) / [원본 비교](../runs/20261020_wave17_audio_fusion/timeline_viewer.html) |
| W17 / interval_iou | 19.4% | 69.0% | 30.3% | 47.7% | 15.1% | 8.10 | 930 | [보고서](../runs/20261020_wave17_audio_fusion/report.md) / [원본 비교](../runs/20261020_wave17_audio_fusion/timeline_viewer.html) |
| W18 / boundary_f1 | 28.7% | 44.4% | 34.9% | 48.5% | 28.2% | 3.12 | 972 | [보고서](../runs/20261020_wave18_late_fusion_numeric32/report.md) / [원본 비교](../runs/20261020_wave18_late_fusion_numeric32/timeline_viewer.html) |
| W18 / interval_iou | 22.3% | 64.0% | 33.1% | 50.3% | 19.8% | 6.30 | 972 | [보고서](../runs/20261020_wave18_late_fusion_numeric32/report.md) / [원본 비교](../runs/20261020_wave18_late_fusion_numeric32/timeline_viewer.html) |
| W19 / boundary_f1 | 36.5% | 43.9% | 39.9% | 47.2% | 34.3% | 2.16 | 1,296 | [보고서](../runs/20261020_wave19_late_fusion_all32/report.md) / [원본 비교](../runs/20261020_wave19_late_fusion_all32/timeline_viewer.html) |
| W19 / interval_iou | 22.8% | 63.0% | 33.4% | 50.8% | 20.1% | 6.05 | 1,296 | [보고서](../runs/20261020_wave19_late_fusion_all32/report.md) / [원본 비교](../runs/20261020_wave19_late_fusion_all32/timeline_viewer.html) |
| W20 / boundary_f1 | 36.5% | 43.9% | 39.9% | 47.2% | 34.3% | 2.16 | 1,296 | [보고서](../runs/20261020_wave20_late_fusion_balanced32/report.md) / [원본 비교](../runs/20261020_wave20_late_fusion_balanced32/timeline_viewer.html) |
| W20 / interval_iou | 22.8% | 63.0% | 33.4% | 50.8% | 20.1% | 6.05 | 1,296 | [보고서](../runs/20261020_wave20_late_fusion_balanced32/report.md) / [원본 비교](../runs/20261020_wave20_late_fusion_balanced32/timeline_viewer.html) |
| W21 / boundary_f1 | 37.8% | 41.5% | 39.6% | 49.3% | 36.8% | 1.93 | 432 | [보고서](../runs/20261020_wave21_adaptive_proposal_fusion32/report.md) / [원본 비교](../runs/20261020_wave21_adaptive_proposal_fusion32/timeline_viewer.html) |
| W21 / interval_iou | 28.2% | 60.9% | 38.5% | 52.4% | 24.5% | 4.38 | 432 | [보고서](../runs/20261020_wave21_adaptive_proposal_fusion32/report.md) / [원본 비교](../runs/20261020_wave21_adaptive_proposal_fusion32/timeline_viewer.html) |
| W22 / boundary_f1 | 38.0% | 41.8% | 39.8% | 49.3% | 36.8% | 1.93 | 432 | [보고서](../runs/20261020_wave22_adaptive_fusion_deduplicated32/report.md) / [원본 비교](../runs/20261020_wave22_adaptive_fusion_deduplicated32/timeline_viewer.html) |
| W22 / interval_iou | 28.2% | 60.9% | 38.5% | 52.9% | 24.7% | 4.38 | 432 | [보고서](../runs/20261020_wave22_adaptive_fusion_deduplicated32/report.md) / [원본 비교](../runs/20261020_wave22_adaptive_fusion_deduplicated32/timeline_viewer.html) |
| W23 / boundary_f1 | 35.0% | 36.0% | 35.5% | 47.8% | 34.6% | 1.90 | 2,080 | [보고서](../runs/20261020_wave23_spatial_dino32/report.md) / [원본 비교](../runs/20261020_wave23_spatial_dino32/timeline_viewer.html) |
| W23 / interval_iou | 18.0% | 50.8% | 26.6% | 46.3% | 19.1% | 6.56 | 2,080 | [보고서](../runs/20261020_wave23_spatial_dino32/report.md) / [원본 비교](../runs/20261020_wave23_spatial_dino32/timeline_viewer.html) |
| W24 / boundary_f1 | 20.7% | 45.3% | 28.5% | 45.2% | 21.2% | 4.90 | 154 | [보고서](../runs/20261020_wave24_global_endpoint32/report.md) / [원본 비교](../runs/20261020_wave24_global_endpoint32/timeline_viewer.html) |
| W24 / interval_iou | 18.8% | 54.2% | 27.9% | 44.6% | 16.7% | 6.62 | 154 | [보고서](../runs/20261020_wave24_global_endpoint32/report.md) / [원본 비교](../runs/20261020_wave24_global_endpoint32/timeline_viewer.html) |
| W25 / boundary_f1 | 26.6% | 36.3% | 30.7% | 44.2% | 29.0% | 2.84 | 2,170 | [보고서](../runs/20261020_wave25_recurrence_global32/report.md) / [원본 비교](../runs/20261020_wave25_recurrence_global32/timeline_viewer.html) |
| W25 / interval_iou | 19.1% | 38.2% | 25.5% | 43.2% | 21.2% | 4.58 | 2,170 | [보고서](../runs/20261020_wave25_recurrence_global32/report.md) / [원본 비교](../runs/20261020_wave25_recurrence_global32/timeline_viewer.html) |
| W26 / boundary_f1 | 33.2% | 43.4% | 37.6% | 48.4% | 32.7% | 2.48 | 576 | [보고서](../runs/20261020_wave26_adaptive_count_fusion32/report.md) / [원본 비교](../runs/20261020_wave26_adaptive_count_fusion32/timeline_viewer.html) |
| W26 / interval_iou | 29.5% | 54.2% | 38.2% | 48.1% | 25.6% | 3.67 | 576 | [보고서](../runs/20261020_wave26_adaptive_count_fusion32/report.md) / [원본 비교](../runs/20261020_wave26_adaptive_count_fusion32/timeline_viewer.html) |
| W27 / boundary_f1 | 39.4% | 42.0% | 40.6% | 48.2% | 37.0% | 1.83 | 3,456 | [보고서](../runs/20261020_wave27_spatial_context32/report.md) / [원본 비교](../runs/20261020_wave27_spatial_context32/timeline_viewer.html) |
| W27 / interval_iou | 26.8% | 57.8% | 36.6% | 54.4% | 25.1% | 4.47 | 3,456 | [보고서](../runs/20261020_wave27_spatial_context32/report.md) / [원본 비교](../runs/20261020_wave27_spatial_context32/timeline_viewer.html) |
| W28 / boundary_f1 | 39.4% | 42.0% | 40.6% | 48.2% | 37.0% | 1.83 | 5,184 | [보고서](../runs/20261020_wave28_absolute_context32/report.md) / [원본 비교](../runs/20261020_wave28_absolute_context32/timeline_viewer.html) |
| W28 / interval_iou | 26.8% | 57.8% | 36.6% | 54.4% | 25.1% | 4.47 | 5,184 | [보고서](../runs/20261020_wave28_absolute_context32/report.md) / [원본 비교](../runs/20261020_wave28_absolute_context32/timeline_viewer.html) |
| W29 / boundary_f1 | 40.2% | 43.0% | 41.5% | 48.0% | 36.7% | 1.81 | 1,296 | [보고서](../runs/20261020_wave29_context_neighbors32/report.md) / [원본 비교](../runs/20261020_wave29_context_neighbors32/timeline_viewer.html) |
| W29 / interval_iou | 27.0% | 57.5% | 36.8% | 51.9% | 23.9% | 4.39 | 1,296 | [보고서](../runs/20261020_wave29_context_neighbors32/report.md) / [원본 비교](../runs/20261020_wave29_context_neighbors32/timeline_viewer.html) |
| W30 / boundary_f1 | 33.2% | 39.9% | 36.2% | 45.6% | 32.4% | 2.27 | 6,922 | [보고서](../runs/20261020_wave30_local_mmd32/report.md) / [원본 비교](../runs/20261020_wave30_local_mmd32/timeline_viewer.html) |
| W30 / interval_iou | 23.6% | 58.5% | 33.6% | 48.1% | 20.5% | 5.36 | 6,922 | [보고서](../runs/20261020_wave30_local_mmd32/report.md) / [원본 비교](../runs/20261020_wave30_local_mmd32/timeline_viewer.html) |
| W31 / boundary_f1 | 40.2% | 43.0% | 41.5% | 48.0% | 36.7% | 1.81 | 3,888 | [보고서](../runs/20261020_wave31_balanced_context32/report.md) / [원본 비교](../runs/20261020_wave31_balanced_context32/timeline_viewer.html) |
| W31 / interval_iou | 27.0% | 57.5% | 36.8% | 51.9% | 23.9% | 4.39 | 3,888 | [보고서](../runs/20261020_wave31_balanced_context32/report.md) / [원본 비교](../runs/20261020_wave31_balanced_context32/timeline_viewer.html) |
| W32 / boundary_f1 | 37.5% | 52.7% | 43.8% | 52.5% | 33.2% | 2.49 | 1,728 | [보고서](../runs/20261020_wave32_proposal_context32/report.md) / [원본 비교](../runs/20261020_wave32_proposal_context32/timeline_viewer.html) |
| W32 / interval_iou | 31.3% | 62.1% | 41.6% | 54.5% | 27.6% | 3.85 | 1,728 | [보고서](../runs/20261020_wave32_proposal_context32/report.md) / [원본 비교](../runs/20261020_wave32_proposal_context32/timeline_viewer.html) |
| W33 / boundary_f1 | 44.5% | 44.9% | 44.7% | 47.6% | 37.9% | 1.58 | 5,184 | [보고서](../runs/20261020_wave33_relative_context32/report.md) / [원본 비교](../runs/20261020_wave33_relative_context32/timeline_viewer.html) |
| W33 / interval_iou | 28.9% | 59.7% | 38.9% | 54.1% | 26.1% | 4.16 | 5,184 | [보고서](../runs/20261020_wave33_relative_context32/report.md) / [원본 비교](../runs/20261020_wave33_relative_context32/timeline_viewer.html) |
| W34 / boundary_f1 | 39.3% | 52.3% | 44.9% | 54.1% | 35.4% | 2.28 | 3,456 | [보고서](../runs/20261020_wave34_motion_proposals32/report.md) / [원본 비교](../runs/20261020_wave34_motion_proposals32/timeline_viewer.html) |
| W34 / interval_iou | 29.0% | 61.8% | 39.5% | 54.8% | 25.8% | 4.28 | 3,456 | [보고서](../runs/20261020_wave34_motion_proposals32/report.md) / [원본 비교](../runs/20261020_wave34_motion_proposals32/timeline_viewer.html) |
| W35 / boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | 1.40 | 1,010 | [보고서](../runs/20261020_wave35_activity_fusion32/report.md) / [원본 비교](../runs/20261020_wave35_activity_fusion32/timeline_viewer.html) |
| W35 / interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | 3.91 | 1,010 | [보고서](../runs/20261020_wave35_activity_fusion32/report.md) / [원본 비교](../runs/20261020_wave35_activity_fusion32/timeline_viewer.html) |
| W36 / boundary_f1 | 44.1% | 48.7% | 46.3% | 50.5% | 38.9% | 1.75 | 1,730 | [보고서](../runs/20261020_wave36_query_calibration32/report.md) / [원본 비교](../runs/20261020_wave36_query_calibration32/timeline_viewer.html) |
| W36 / interval_iou | 31.9% | 66.8% | 43.1% | 57.9% | 28.2% | 4.05 | 1,730 | [보고서](../runs/20261020_wave36_query_calibration32/report.md) / [원본 비교](../runs/20261020_wave36_query_calibration32/timeline_viewer.html) |
| W37 / boundary_f1 | 50.7% | 49.6% | 50.2% | 49.1% | 41.7% | 1.36 | 2,596 | [보고서](../runs/20261020_wave37_archived_blend32/report.md) / [원본 비교](../runs/20261020_wave37_archived_blend32/timeline_viewer.html) |
| W37 / interval_iou | 33.5% | 65.2% | 44.2% | 57.5% | 28.8% | 3.66 | 2,596 | [보고서](../runs/20261020_wave37_archived_blend32/report.md) / [원본 비교](../runs/20261020_wave37_archived_blend32/timeline_viewer.html) |
| W38 / boundary_f1 | 48.8% | 50.1% | 49.5% | 49.5% | 40.4% | 1.49 | 2,020 | [보고서](../runs/20261020_wave38_directed_profiles32/report.md) / [원본 비교](../runs/20261020_wave38_directed_profiles32/timeline_viewer.html) |
| W38 / interval_iou | 32.5% | 65.6% | 43.4% | 57.5% | 27.8% | 3.86 | 2,020 | [보고서](../runs/20261020_wave38_directed_profiles32/report.md) / [원본 비교](../runs/20261020_wave38_directed_profiles32/timeline_viewer.html) |
| W39 / boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | 1.40 | 2,020 | [보고서](../runs/20261020_wave39_profile_shapes32/report.md) / [원본 비교](../runs/20261020_wave39_profile_shapes32/timeline_viewer.html) |
| W39 / interval_iou | 33.1% | 65.2% | 43.9% | 57.5% | 28.4% | 3.74 | 2,020 | [보고서](../runs/20261020_wave39_profile_shapes32/report.md) / [원본 비교](../runs/20261020_wave39_profile_shapes32/timeline_viewer.html) |
| W40 / boundary_f1 | 50.7% | 49.6% | 50.2% | 49.1% | 41.7% | 1.36 | 100 | [보고서](../runs/20261020_wave40_label_text_states32/report.md) / [원본 비교](../runs/20261020_wave40_label_text_states32/timeline_viewer.html) |
| W40 / interval_iou | 32.9% | 66.3% | 44.0% | 57.6% | 28.2% | 3.83 | 100 | [보고서](../runs/20261020_wave40_label_text_states32/report.md) / [원본 비교](../runs/20261020_wave40_label_text_states32/timeline_viewer.html) |
| W41 / boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | 1.40 | 2,692 | [보고서](../runs/20261020_wave41_content_profiles32/report.md) / [원본 비교](../runs/20261020_wave41_content_profiles32/timeline_viewer.html) |
| W41 / interval_iou | 33.1% | 65.2% | 43.9% | 57.5% | 28.4% | 3.74 | 2,692 | [보고서](../runs/20261020_wave41_content_profiles32/report.md) / [원본 비교](../runs/20261020_wave41_content_profiles32/timeline_viewer.html) |
| W42 / boundary_f1 | 50.2% | 50.4% | 50.3% | 50.9% | 43.5% | 1.41 | 3,364 | [보고서](../runs/20261020_wave42_joint_profiles32/report.md) / [원본 비교](../runs/20261020_wave42_joint_profiles32/timeline_viewer.html) |
| W42 / interval_iou | 33.9% | 67.3% | 45.1% | 58.3% | 30.2% | 3.72 | 3,364 | [보고서](../runs/20261020_wave42_joint_profiles32/report.md) / [원본 비교](../runs/20261020_wave42_joint_profiles32/timeline_viewer.html) |
| W43 / boundary_f1 | 48.0% | 50.4% | 49.1% | 49.8% | 40.9% | 1.55 | 3,364 | [보고서](../runs/20261020_wave43_late_profiles32/report.md) / [원본 비교](../runs/20261020_wave43_late_profiles32/timeline_viewer.html) |
| W43 / interval_iou | 33.1% | 65.4% | 43.9% | 57.6% | 28.3% | 3.75 | 3,364 | [보고서](../runs/20261020_wave43_late_profiles32/report.md) / [원본 비교](../runs/20261020_wave43_late_profiles32/timeline_viewer.html) |
| W44 / boundary_f1 | 47.5% | 50.6% | 49.0% | 50.4% | 41.2% | 1.58 | 3,364 | [보고서](../runs/20261020_wave44_view_profiles32/report.md) / [원본 비교](../runs/20261020_wave44_view_profiles32/timeline_viewer.html) |
| W44 / interval_iou | 33.1% | 65.2% | 43.9% | 57.5% | 28.4% | 3.74 | 3,364 | [보고서](../runs/20261020_wave44_view_profiles32/report.md) / [원본 비교](../runs/20261020_wave44_view_profiles32/timeline_viewer.html) |
| W45 / boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | 1.40 | 4,036 | [보고서](../runs/20261020_wave45_local_profiles32/report.md) / [원본 비교](../runs/20261020_wave45_local_profiles32/timeline_viewer.html) |
| W45 / interval_iou | 33.1% | 65.2% | 43.9% | 57.5% | 28.4% | 3.74 | 4,036 | [보고서](../runs/20261020_wave45_local_profiles32/report.md) / [원본 비교](../runs/20261020_wave45_local_profiles32/timeline_viewer.html) |
| W46 / boundary_f1 | 49.4% | 49.2% | 49.3% | 49.7% | 42.2% | 1.43 | 4,036 | [보고서](../runs/20261020_wave46_regional_joint32/report.md) / [원본 비교](../runs/20261020_wave46_regional_joint32/timeline_viewer.html) |
| W46 / interval_iou | 32.3% | 67.1% | 43.6% | 58.3% | 27.7% | 3.98 | 4,036 | [보고서](../runs/20261020_wave46_regional_joint32/report.md) / [원본 비교](../runs/20261020_wave46_regional_joint32/timeline_viewer.html) |
| W47 / boundary_f1 | 49.3% | 50.4% | 49.8% | 49.7% | 41.9% | 1.47 | 4,036 | [보고서](../runs/20261020_wave47_anchored_profiles32/report.md) / [원본 비교](../runs/20261020_wave47_anchored_profiles32/timeline_viewer.html) |
| W47 / interval_iou | 32.4% | 65.9% | 43.4% | 58.2% | 28.2% | 3.90 | 4,036 | [보고서](../runs/20261020_wave47_anchored_profiles32/report.md) / [원본 비교](../runs/20261020_wave47_anchored_profiles32/timeline_viewer.html) |
| W48 / boundary_f1 | 51.7% | 49.6% | 50.7% | 51.0% | 43.4% | 1.31 | 4,036 | [보고서](../runs/20261020_wave48_paired_profiles32/report.md) / [원본 비교](../runs/20261020_wave48_paired_profiles32/timeline_viewer.html) |
| W48 / interval_iou | 33.3% | 69.2% | 44.9% | 58.9% | 28.2% | 3.93 | 4,036 | [보고서](../runs/20261020_wave48_paired_profiles32/report.md) / [원본 비교](../runs/20261020_wave48_paired_profiles32/timeline_viewer.html) |
| W49 / boundary_f1 | 51.6% | 48.9% | 50.2% | 50.3% | 43.0% | 1.30 | 4,036 | [보고서](../runs/20261020_wave49_event_candidates32/report.md) / [원본 비교](../runs/20261020_wave49_event_candidates32/timeline_viewer.html) |
| W49 / interval_iou | 32.9% | 66.3% | 44.0% | 58.8% | 29.3% | 3.83 | 4,036 | [보고서](../runs/20261020_wave49_event_candidates32/report.md) / [원본 비교](../runs/20261020_wave49_event_candidates32/timeline_viewer.html) |
| W50 / boundary_f1 | 45.9% | 50.4% | 48.0% | 52.6% | 41.8% | 1.68 | 4,036 | [보고서](../runs/20261020_wave50_retrieved_profiles32/report.md) / [원본 비교](../runs/20261020_wave50_retrieved_profiles32/timeline_viewer.html) |
| W50 / interval_iou | 32.8% | 67.5% | 44.1% | 58.1% | 28.3% | 3.93 | 4,036 | [보고서](../runs/20261020_wave50_retrieved_profiles32/report.md) / [원본 비교](../runs/20261020_wave50_retrieved_profiles32/timeline_viewer.html) |
| W51 / boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | 1.17 | 2,066 | [보고서](../runs/20261020_wave51_border_changes32/report.md) / [원본 비교](../runs/20261020_wave51_border_changes32/timeline_viewer.html) |
| W51 / interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | 4.11 | 2,066 | [보고서](../runs/20261020_wave51_border_changes32/report.md) / [원본 비교](../runs/20261020_wave51_border_changes32/timeline_viewer.html) |
| W52 / boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | 1.17 | 2,066 | [보고서](../runs/20261020_wave52_occupancy_motifs32/report.md) / [원본 비교](../runs/20261020_wave52_occupancy_motifs32/timeline_viewer.html) |
| W52 / interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | 4.11 | 2,066 | [보고서](../runs/20261020_wave52_occupancy_motifs32/report.md) / [원본 비교](../runs/20261020_wave52_occupancy_motifs32/timeline_viewer.html) |
| W53 / boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | 1.17 | 2,738 | [보고서](../runs/20261020_wave53_reciprocal_profiles32/report.md) / [원본 비교](../runs/20261020_wave53_reciprocal_profiles32/timeline_viewer.html) |
| W53 / interval_iou | 34.4% | 65.9% | 45.2% | 58.4% | 30.1% | 3.55 | 2,738 | [보고서](../runs/20261020_wave53_reciprocal_profiles32/report.md) / [원본 비교](../runs/20261020_wave53_reciprocal_profiles32/timeline_viewer.html) |
| W54 / boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | 1.17 | 1,394 | [보고서](../runs/20261020_wave54_score_cases32/report.md) / [원본 비교](../runs/20261020_wave54_score_cases32/timeline_viewer.html) |
| W54 / interval_iou | 32.3% | 67.8% | 43.8% | 59.2% | 28.0% | 4.01 | 1,394 | [보고서](../runs/20261020_wave54_score_cases32/report.md) / [원본 비교](../runs/20261020_wave54_score_cases32/timeline_viewer.html) |
| W55 / boundary_f1 | 48.8% | 54.7% | 51.6% | 56.5% | 43.3% | 1.62 | 596 | [보고서](../runs/20261020_wave55_segment_paths32/report.md) / [원본 비교](../runs/20261020_wave55_segment_paths32/timeline_viewer.html) |
| W55 / interval_iou | 39.2% | 66.1% | 49.2% | 59.3% | 34.6% | 2.91 | 596 | [보고서](../runs/20261020_wave55_segment_paths32/report.md) / [원본 비교](../runs/20261020_wave55_segment_paths32/timeline_viewer.html) |
| W56 / boundary_f1 | 55.5% | 51.8% | 53.6% | 54.9% | 47.1% | 1.18 | 884 | [보고서](../runs/20261021_wave56_projected_paths32/report.md) / [원본 비교](../runs/20261021_wave56_projected_paths32/timeline_viewer.html) |
| W56 / interval_iou | 35.3% | 64.4% | 45.6% | 59.2% | 32.2% | 3.34 | 884 | [보고서](../runs/20261021_wave56_projected_paths32/report.md) / [원본 비교](../runs/20261021_wave56_projected_paths32/timeline_viewer.html) |
| W57 / boundary_f1 | 55.2% | 47.7% | 51.2% | 50.7% | 45.0% | 1.09 | 2,288 | [보고서](../runs/20261021_wave57_temporal_boundaries32/report.md) / [원본 비교](../runs/20261021_wave57_temporal_boundaries32/timeline_viewer.html) |
| W57 / interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | 4.11 | 2,288 | [보고서](../runs/20261021_wave57_temporal_boundaries32/report.md) / [원본 비교](../runs/20261021_wave57_temporal_boundaries32/timeline_viewer.html) |
| W58 / boundary_f1 | 52.5% | 51.1% | 51.8% | 53.1% | 46.1% | 1.31 | 4,556 | [보고서](../runs/20261021_wave58_motion_boundaries32/report.md) / [원본 비교](../runs/20261021_wave58_motion_boundaries32/timeline_viewer.html) |
| W58 / interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | 4.11 | 4,556 | [보고서](../runs/20261021_wave58_motion_boundaries32/report.md) / [원본 비교](../runs/20261021_wave58_motion_boundaries32/timeline_viewer.html) |
| W59 / boundary_f1 | 54.2% | 51.1% | 52.6% | 52.3% | 45.3% | 1.22 | 6,068 | [보고서](../runs/20261021_wave59_gated_appearance32/report.md) / [원본 비교](../runs/20261021_wave59_gated_appearance32/timeline_viewer.html) |
| W59 / interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | 4.11 | 6,068 | [보고서](../runs/20261021_wave59_gated_appearance32/report.md) / [원본 비교](../runs/20261021_wave59_gated_appearance32/timeline_viewer.html) |
| W60 / boundary_f1 | 53.5% | 51.1% | 52.3% | 51.6% | 44.0% | 1.26 | 10,604 | [보고서](../runs/20261021_wave60_multiscale_fusion32/report.md) / [원본 비교](../runs/20261021_wave60_multiscale_fusion32/timeline_viewer.html) |
| W60 / interval_iou | 33.5% | 65.2% | 44.2% | 58.6% | 29.7% | 3.67 | 10,604 | [보고서](../runs/20261021_wave60_multiscale_fusion32/report.md) / [원본 비교](../runs/20261021_wave60_multiscale_fusion32/timeline_viewer.html) |
## 13편 코호트

영상 구성과 fold가 다른 코호트의 수치를 직접 비교하지 않는다. `boundary_f1`과 `interval_iou`는 학습 fold에서 설정을 선택한 목표이며 표시된 F1/IoU 정의 자체를 바꾸지 않았다.

| 실행 / 선택 정책 | P | R | F1 | 영상 평균 구간 IoU | 대칭 IoU | FP/분 | 설정 | 근거 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| W4 / boundary_f1 | 43.4% | 38.9% | 41.0% | 36.4% | 31.4% | 2.06 | 3,514 | [보고서](../runs/20261020_wave4_local_embedding_pilot/report.md) / [원본 비교](../runs/20261020_wave4_local_embedding_pilot/timeline_viewer.html) |
| W4 / interval_iou | 28.0% | 77.1% | 41.1% | 53.9% | 20.2% | 8.06 | 3,514 | [보고서](../runs/20261020_wave4_local_embedding_pilot/report.md) / [원본 비교](../runs/20261020_wave4_local_embedding_pilot/timeline_viewer.html) |
| W5 / boundary_f1 | 28.4% | 47.3% | 35.5% | 46.9% | 27.7% | 4.84 | 864 | [보고서](../runs/20261020_wave5_reference_dtw_pilot/report.md) / [원본 비교](../runs/20261020_wave5_reference_dtw_pilot/timeline_viewer.html) |
| W5 / interval_iou | 27.0% | 59.9% | 37.2% | 50.3% | 23.9% | 6.58 | 864 | [보고서](../runs/20261020_wave5_reference_dtw_pilot/report.md) / [원본 비교](../runs/20261020_wave5_reference_dtw_pilot/timeline_viewer.html) |
| W7 / boundary_f1 | 48.7% | 37.0% | 42.1% | 36.6% | 36.0% | 1.58 | 2,304 | [보고서](../runs/20261020_wave7_context_exemplar_pilot/report.md) / [원본 비교](../runs/20261020_wave7_context_exemplar_pilot/timeline_viewer.html) |
| W7 / interval_iou | 31.9% | 78.2% | 45.4% | 55.4% | 23.4% | 6.78 | 2,304 | [보고서](../runs/20261020_wave7_context_exemplar_pilot/report.md) / [원본 비교](../runs/20261020_wave7_context_exemplar_pilot/timeline_viewer.html) |
| W13 / boundary_f1 | 35.5% | 53.4% | 42.7% | 43.3% | 28.2% | 3.94 | 1,162 | [보고서](../runs/20261020_wave13_clip_states_pilot/report.md) / [원본 비교](../runs/20261020_wave13_clip_states_pilot/timeline_viewer.html) |
| W13 / interval_iou | 23.0% | 51.9% | 31.9% | 41.3% | 20.3% | 7.06 | 1,162 | [보고서](../runs/20261020_wave13_clip_states_pilot/report.md) / [원본 비교](../runs/20261020_wave13_clip_states_pilot/timeline_viewer.html) |
| W15 / boundary_f1 | 35.8% | 45.8% | 40.2% | 42.4% | 28.9% | 3.34 | 4,618 | [보고서](../runs/20261020_wave15_embedding_residuals_pilot/report.md) / [원본 비교](../runs/20261020_wave15_embedding_residuals_pilot/timeline_viewer.html) |
| W15 / interval_iou | 27.5% | 60.3% | 37.8% | 48.0% | 22.8% | 6.46 | 4,618 | [보고서](../runs/20261020_wave15_embedding_residuals_pilot/report.md) / [원본 비교](../runs/20261020_wave15_embedding_residuals_pilot/timeline_viewer.html) |

## 밀도와 실제 장면

[밀도 균형의 회복·손실 검토](../runs/20261020_wave11_balanced_selection/visual_review.md)에서는 촘촘한 사람 분할을 유지한 채 선택 기준의 손익을 확인했다. [라벨 빈도·밀도별 전후 비교](../runs/20261020_wave6_state_activity_fusion/comparison_with_previous/report.md)도 보존했다. 빈도는 의미 클래스 통합이 아닌 정규화 문자열 빈도이며, 의미 라벨을 예측하지 않는 S1에서 클래스 precision/F1을 임의로 만들지 않았다.

[입력 자르기 원본 감사](../runs/20261020_preprocessing_geometry_audit/report.md)와 각 실행의 `visual_review.md`에서 숫자가 맞아도 작업 의미를 검증한 것이 아닌 사례, 지속적인 움직임 중 단계 전환, 조리 대기 시작 누락을 기록했다. 사람의 새 검수와 에이전트 표본 검토는 구별한다.

현재 완료된 32편 기본 선택 정책 중 관측 최고 F1은 53.6% (`20261021_wave56_projected_paths32 / boundary_f1`), 최고 구간 IoU는 59.3% (`20261020_wave55_segment_paths32 / interval_iou`)다. 이는 서로 다른 정책의 사후 관측이며 최종 독립 평가가 아니다. 85% 도달 여부를 이 구분 없이 합쳐 발표하지 않는다.


## Saved-condition analyses

These subordinate conditions reuse completed saved results; they are not new independent runs. Settings are selected on training folds. W35 activity-fusion families have unequal grids (144 versus432);their differences are not isolated equal-grid effects. Main automatic selection and restricted conditional policies are distinct. All current videos are development-exposed; choosing a promising condition here is not independent final confirmation.

| Saved condition / objective | P | R | F1 | Interval IoU | Symmetric IoU | Evidence |
|---|---:|---:|---:|---:|---:|---|
| neighbor_ablation/k1/boundary_f1 | 39.4% | 42.0% | 40.6% | 48.2% | 37.0% | [condition comparison](../runs/20261020_wave29_context_neighbors32/neighbor_ablation/report.md) |
| neighbor_ablation/k1/interval_iou | 27.4% | 58.0% | 37.2% | 52.1% | 24.0% | [condition comparison](../runs/20261020_wave29_context_neighbors32/neighbor_ablation/report.md) |
| neighbor_ablation/k3/boundary_f1 | 42.0% | 46.1% | 43.9% | 51.6% | 38.2% | [condition comparison](../runs/20261020_wave29_context_neighbors32/neighbor_ablation/report.md) |
| neighbor_ablation/k3/interval_iou | 25.7% | 54.7% | 35.0% | 49.9% | 22.8% | [condition comparison](../runs/20261020_wave29_context_neighbors32/neighbor_ablation/report.md) |
| neighbor_ablation/k7/boundary_f1 | 38.2% | 40.8% | 39.4% | 45.8% | 34.9% | [condition comparison](../runs/20261020_wave29_context_neighbors32/neighbor_ablation/report.md) |
| neighbor_ablation/k7/interval_iou | 28.2% | 60.9% | 38.5% | 52.7% | 23.8% | [condition comparison](../runs/20261020_wave29_context_neighbors32/neighbor_ablation/report.md) |
| bank_ablation/all_bank/boundary_f1 | 40.2% | 43.0% | 41.5% | 48.0% | 36.7% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation/report.md) |
| bank_ablation/all_bank/interval_iou | 27.0% | 57.5% | 36.8% | 51.9% | 23.9% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation/report.md) |
| bank_ablation/balanced_bank/boundary_f1 | 42.8% | 45.3% | 44.0% | 49.4% | 37.3% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation/report.md) |
| bank_ablation/balanced_bank/interval_iou | 28.0% | 60.4% | 38.2% | 51.9% | 23.9% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation/report.md) |
| bank_ablation_fixed3/all_bank/boundary_f1 | 42.0% | 46.1% | 43.9% | 51.6% | 38.2% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation_fixed3/report.md) |
| bank_ablation_fixed3/all_bank/interval_iou | 25.7% | 54.7% | 35.0% | 49.9% | 22.8% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation_fixed3/report.md) |
| bank_ablation_fixed3/balanced_bank/boundary_f1 | 42.8% | 45.3% | 44.0% | 49.4% | 37.3% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation_fixed3/report.md) |
| bank_ablation_fixed3/balanced_bank/interval_iou | 28.3% | 59.7% | 38.4% | 51.5% | 24.3% | [condition comparison](../runs/20261020_wave31_balanced_context32/bank_ablation_fixed3/report.md) |
| negative_pool_conditions/proposals/boundary_f1 | 36.1% | 54.4% | 43.4% | 51.9% | 31.5% | [condition comparison](../runs/20261020_wave32_proposal_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/proposals/interval_iou | 32.9% | 61.6% | 42.9% | 55.3% | 29.4% | [condition comparison](../runs/20261020_wave32_proposal_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/uniform/boundary_f1 | 37.9% | 52.5% | 44.0% | 53.1% | 34.4% | [condition comparison](../runs/20261020_wave32_proposal_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/uniform/interval_iou | 32.7% | 59.7% | 42.2% | 54.4% | 29.5% | [condition comparison](../runs/20261020_wave32_proposal_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/proposals/boundary_f1 | 46.2% | 47.5% | 46.8% | 48.9% | 39.4% | [condition comparison](../runs/20261020_wave33_relative_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/proposals/interval_iou | 30.9% | 63.7% | 41.7% | 55.8% | 27.5% | [condition comparison](../runs/20261020_wave33_relative_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/uniform/boundary_f1 | 36.3% | 48.2% | 41.4% | 51.8% | 34.3% | [condition comparison](../runs/20261020_wave33_relative_context32/negative_pool_conditions/report.md) |
| negative_pool_conditions/uniform/interval_iou | 29.4% | 58.0% | 39.0% | 53.6% | 27.1% | [condition comparison](../runs/20261020_wave33_relative_context32/negative_pool_conditions/report.md) |
| descriptor_conditions/centered_transition/boundary_f1 | 42.3% | 48.7% | 45.3% | 49.5% | 36.7% | [condition comparison](../runs/20261020_wave33_relative_context32/descriptor_conditions/report.md) |
| descriptor_conditions/centered_transition/interval_iou | 27.9% | 59.9% | 38.1% | 52.9% | 25.4% | [condition comparison](../runs/20261020_wave33_relative_context32/descriptor_conditions/report.md) |
| descriptor_conditions/transition/boundary_f1 | 37.5% | 52.7% | 43.8% | 52.5% | 33.2% | [condition comparison](../runs/20261020_wave33_relative_context32/descriptor_conditions/report.md) |
| descriptor_conditions/transition/interval_iou | 31.3% | 62.1% | 41.6% | 54.5% | 27.6% | [condition comparison](../runs/20261020_wave33_relative_context32/descriptor_conditions/report.md) |
| descriptor_conditions/unit_difference/boundary_f1 | 43.1% | 42.2% | 42.7% | 47.3% | 37.7% | [condition comparison](../runs/20261020_wave33_relative_context32/descriptor_conditions/report.md) |
| descriptor_conditions/unit_difference/interval_iou | 28.9% | 59.4% | 38.9% | 53.2% | 26.3% | [condition comparison](../runs/20261020_wave33_relative_context32/descriptor_conditions/report.md) |
| negative_pool_conditions/proposals/boundary_f1 | 43.8% | 47.3% | 45.5% | 50.3% | 38.4% | [condition comparison](../runs/20261020_wave34_motion_proposals32/negative_pool_conditions/report.md) |
| negative_pool_conditions/proposals/interval_iou | 29.7% | 61.6% | 40.1% | 55.3% | 28.2% | [condition comparison](../runs/20261020_wave34_motion_proposals32/negative_pool_conditions/report.md) |
| negative_pool_conditions/uniform/boundary_f1 | 39.9% | 54.9% | 46.2% | 55.7% | 35.6% | [condition comparison](../runs/20261020_wave34_motion_proposals32/negative_pool_conditions/report.md) |
| negative_pool_conditions/uniform/interval_iou | 29.0% | 61.8% | 39.5% | 54.8% | 25.8% | [condition comparison](../runs/20261020_wave34_motion_proposals32/negative_pool_conditions/report.md) |
| encoder_conditions/clip/boundary_f1 | 43.6% | 50.1% | 46.6% | 49.8% | 38.2% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/clip/interval_iou | 34.0% | 62.5% | 44.1% | 55.6% | 30.0% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_mean/boundary_f1 | 37.9% | 53.0% | 44.2% | 53.0% | 33.9% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_mean/interval_iou | 31.4% | 61.1% | 41.5% | 54.4% | 27.6% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_spatial_rp256/boundary_f1 | 39.6% | 50.6% | 44.4% | 49.5% | 33.7% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_spatial_rp256/interval_iou | 24.2% | 64.7% | 35.2% | 52.1% | 21.0% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_tile_motion/boundary_f1 | 39.3% | 52.3% | 44.9% | 54.1% | 35.4% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_tile_motion/interval_iou | 29.0% | 61.8% | 39.5% | 54.8% | 25.8% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_tile_uniform/boundary_f1 | 38.3% | 54.9% | 45.1% | 54.5% | 34.0% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_tile_uniform/interval_iou | 29.7% | 64.4% | 40.7% | 55.0% | 25.3% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_tile_variance/boundary_f1 | 41.2% | 52.0% | 46.0% | 53.3% | 36.7% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| encoder_conditions/dino_tile_variance/interval_iou | 29.5% | 62.3% | 40.0% | 54.9% | 27.6% | [condition comparison](../runs/20261020_wave34_motion_proposals32/encoder_conditions/report.md) |
| family_conditions/hybrid_boundary_f1/boundary_f1 | 50.7% | 49.6% | 50.2% | 49.1% | 41.7% | [condition comparison](../runs/20261020_wave35_activity_fusion32/family_conditions/report.md) |
| family_conditions/hybrid_boundary_f1/interval_iou | 32.4% | 65.6% | 43.4% | 57.3% | 27.3% | [condition comparison](../runs/20261020_wave35_activity_fusion32/family_conditions/report.md) |
| family_conditions/hybrid_interval_iou/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave35_activity_fusion32/family_conditions/report.md) |
| family_conditions/hybrid_interval_iou/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave35_activity_fusion32/family_conditions/report.md) |
| family_conditions/profile_only/boundary_f1 | 39.1% | 54.7% | 45.6% | 53.4% | 35.5% | [condition comparison](../runs/20261020_wave35_activity_fusion32/family_conditions/report.md) |
| family_conditions/profile_only/interval_iou | 31.9% | 61.6% | 42.0% | 54.9% | 28.6% | [condition comparison](../runs/20261020_wave35_activity_fusion32/family_conditions/report.md) |
| family_conditions/hybrid_boundary_f1/boundary_f1 | 46.4% | 51.1% | 48.6% | 52.7% | 39.4% | [condition comparison](../runs/20261020_wave36_query_calibration32/family_conditions/report.md) |
| family_conditions/hybrid_boundary_f1/interval_iou | 32.3% | 67.5% | 43.7% | 58.3% | 28.4% | [condition comparison](../runs/20261020_wave36_query_calibration32/family_conditions/report.md) |
| family_conditions/hybrid_interval_iou/boundary_f1 | 40.9% | 56.8% | 47.6% | 54.8% | 35.5% | [condition comparison](../runs/20261020_wave36_query_calibration32/family_conditions/report.md) |
| family_conditions/hybrid_interval_iou/interval_iou | 31.9% | 66.8% | 43.1% | 57.9% | 28.2% | [condition comparison](../runs/20261020_wave36_query_calibration32/family_conditions/report.md) |
| family_conditions/profile_only/boundary_f1 | 39.5% | 55.8% | 46.2% | 54.0% | 36.5% | [condition comparison](../runs/20261020_wave36_query_calibration32/family_conditions/report.md) |
| family_conditions/profile_only/interval_iou | 31.3% | 60.1% | 41.2% | 54.6% | 28.7% | [condition comparison](../runs/20261020_wave36_query_calibration32/family_conditions/report.md) |
| family_conditions/hybrid_boundary_f1/boundary_f1 | 44.9% | 50.8% | 47.7% | 51.1% | 37.0% | [condition comparison](../runs/20261020_wave37_archived_blend32/family_conditions/report.md) |
| family_conditions/hybrid_boundary_f1/interval_iou | 31.2% | 69.5% | 43.0% | 58.4% | 26.9% | [condition comparison](../runs/20261020_wave37_archived_blend32/family_conditions/report.md) |
| family_conditions/hybrid_interval_iou/boundary_f1 | 45.6% | 49.9% | 47.7% | 50.9% | 37.5% | [condition comparison](../runs/20261020_wave37_archived_blend32/family_conditions/report.md) |
| family_conditions/hybrid_interval_iou/interval_iou | 31.6% | 68.3% | 43.2% | 58.3% | 27.5% | [condition comparison](../runs/20261020_wave37_archived_blend32/family_conditions/report.md) |
| family_conditions/profile_only/boundary_f1 | 38.2% | 60.9% | 46.9% | 56.4% | 34.7% | [condition comparison](../runs/20261020_wave37_archived_blend32/family_conditions/report.md) |
| family_conditions/profile_only/interval_iou | 31.5% | 65.4% | 42.5% | 57.2% | 27.4% | [condition comparison](../runs/20261020_wave37_archived_blend32/family_conditions/report.md) |
| family_conditions/direction10/boundary_f1 | 44.9% | 52.7% | 48.5% | 53.5% | 41.6% | [condition comparison](../runs/20261020_wave38_directed_profiles32/family_conditions/report.md) |
| family_conditions/direction10/interval_iou | 30.7% | 61.6% | 41.0% | 55.5% | 26.9% | [condition comparison](../runs/20261020_wave38_directed_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave38_directed_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave38_directed_profiles32/family_conditions/report.md) |
| family_conditions/radial6/boundary_f1 | 47.7% | 50.1% | 48.9% | 50.2% | 41.3% | [condition comparison](../runs/20261020_wave38_directed_profiles32/family_conditions/report.md) |
| family_conditions/radial6/interval_iou | 30.9% | 69.2% | 42.8% | 56.2% | 25.1% | [condition comparison](../runs/20261020_wave38_directed_profiles32/family_conditions/report.md) |
| family_conditions/centered4/boundary_f1 | 40.4% | 49.4% | 44.4% | 52.4% | 38.4% | [condition comparison](../runs/20261020_wave39_profile_shapes32/family_conditions/report.md) |
| family_conditions/centered4/interval_iou | 29.3% | 62.3% | 39.9% | 54.9% | 26.3% | [condition comparison](../runs/20261020_wave39_profile_shapes32/family_conditions/report.md) |
| family_conditions/centered_unit4/boundary_f1 | 38.1% | 52.0% | 44.0% | 54.1% | 36.9% | [condition comparison](../runs/20261020_wave39_profile_shapes32/family_conditions/report.md) |
| family_conditions/centered_unit4/interval_iou | 27.7% | 64.9% | 38.8% | 55.7% | 24.3% | [condition comparison](../runs/20261020_wave39_profile_shapes32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave39_profile_shapes32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave39_profile_shapes32/family_conditions/report.md) |
| family_conditions/generic22/boundary_f1 | 32.0% | 30.1% | 31.0% | 45.5% | 35.1% | [condition comparison](../runs/20261020_wave40_label_text_states32/family_conditions/report.md) |
| family_conditions/generic22/interval_iou | 18.8% | 37.7% | 25.1% | 43.8% | 26.2% | [condition comparison](../runs/20261020_wave40_label_text_states32/family_conditions/report.md) |
| family_conditions/training_labels/boundary_f1 | 21.8% | 27.2% | 24.2% | 41.7% | 26.5% | [condition comparison](../runs/20261020_wave40_label_text_states32/family_conditions/report.md) |
| family_conditions/training_labels/interval_iou | 14.7% | 44.9% | 22.1% | 42.7% | 15.8% | [condition comparison](../runs/20261020_wave40_label_text_states32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/fixed4/boundary_f1 | 44.6% | 53.5% | 48.6% | 53.8% | 40.4% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/fixed4/interval_iou | 31.3% | 65.4% | 42.3% | 57.3% | 27.3% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/nearest4/boundary_f1 | 43.6% | 54.9% | 48.6% | 54.2% | 39.9% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/nearest4/interval_iou | 30.3% | 64.9% | 41.3% | 55.3% | 25.9% | [condition comparison](../runs/20261020_wave41_content_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/joint25/boundary_f1 | 44.2% | 52.0% | 47.8% | 52.8% | 40.7% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/joint25/interval_iou | 32.3% | 64.9% | 43.1% | 57.4% | 29.1% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/joint50/boundary_f1 | 46.3% | 53.7% | 49.7% | 53.3% | 41.3% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/joint50/interval_iou | 32.3% | 68.7% | 44.0% | 58.0% | 27.7% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave42_joint_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/both/boundary_f1 | 45.5% | 53.7% | 49.2% | 53.3% | 40.8% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/both/interval_iou | 34.1% | 60.4% | 43.6% | 55.6% | 30.7% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/either/boundary_f1 | 47.0% | 54.4% | 50.4% | 53.5% | 42.7% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/either/interval_iou | 32.7% | 66.1% | 43.8% | 57.6% | 28.6% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/late50/boundary_f1 | 44.3% | 53.2% | 48.4% | 52.1% | 38.7% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/late50/interval_iou | 32.9% | 65.9% | 43.9% | 58.0% | 29.1% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave43_late_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/fixed4/boundary_f1 | 44.6% | 53.5% | 48.6% | 53.8% | 40.4% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/fixed4/interval_iou | 31.3% | 65.4% | 42.3% | 57.3% | 27.3% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/fullassignment4/boundary_f1 | 44.5% | 53.2% | 48.5% | 53.4% | 40.0% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/fullassignment4/interval_iou | 31.4% | 63.5% | 42.0% | 56.6% | 28.7% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/fullfixed4/boundary_f1 | 45.2% | 53.9% | 49.2% | 54.1% | 40.4% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/fullfixed4/interval_iou | 31.6% | 62.5% | 42.0% | 56.7% | 29.4% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave44_view_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/center4/boundary_f1 | 42.9% | 53.5% | 47.6% | 53.7% | 39.4% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/center4/interval_iou | 30.5% | 63.2% | 41.1% | 55.4% | 26.4% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/contrast4/boundary_f1 | 39.4% | 54.7% | 45.8% | 55.7% | 37.3% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/contrast4/interval_iou | 29.0% | 61.8% | 39.5% | 54.4% | 25.5% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/fixed4/boundary_f1 | 44.6% | 53.5% | 48.6% | 53.8% | 40.4% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/fixed4/interval_iou | 31.3% | 65.4% | 42.3% | 57.3% | 27.3% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/top4/boundary_f1 | 42.9% | 55.4% | 48.3% | 54.3% | 39.1% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/top4/interval_iou | 30.9% | 62.1% | 41.3% | 55.3% | 27.4% | [condition comparison](../runs/20261020_wave45_local_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/center75/boundary_f1 | 47.9% | 54.2% | 50.8% | 53.2% | 42.3% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/center75/interval_iou | 33.5% | 66.8% | 44.6% | 59.0% | 29.2% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/contrast75/boundary_f1 | 41.2% | 54.9% | 47.1% | 55.4% | 38.9% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/contrast75/interval_iou | 31.0% | 63.7% | 41.7% | 55.6% | 27.3% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/top75/boundary_f1 | 51.5% | 48.0% | 49.7% | 49.9% | 44.0% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/top75/interval_iou | 28.5% | 66.6% | 39.9% | 57.0% | 25.6% | [condition comparison](../runs/20261020_wave46_regional_joint32/family_conditions/report.md) |
| family_conditions/assignment4/boundary_f1 | 44.4% | 56.3% | 49.7% | 55.0% | 40.2% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/assignment4/interval_iou | 30.8% | 64.2% | 41.7% | 54.4% | 26.2% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/diag2/boundary_f1 | 51.1% | 50.4% | 50.7% | 52.8% | 45.0% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/diag2/interval_iou | 29.6% | 68.5% | 41.4% | 57.8% | 26.0% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/boundary_f1 | 50.0% | 49.4% | 49.7% | 49.0% | 42.0% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/legacy4/interval_iou | 32.0% | 64.9% | 42.8% | 57.0% | 27.1% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/warp1/boundary_f1 | 46.6% | 51.8% | 49.0% | 52.8% | 40.6% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/warp1/interval_iou | 30.2% | 67.8% | 41.8% | 57.7% | 26.5% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/warp2/boundary_f1 | 53.3% | 49.9% | 51.5% | 49.3% | 42.7% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/warp2/interval_iou | 29.5% | 66.8% | 40.9% | 57.1% | 26.1% | [condition comparison](../runs/20261020_wave47_anchored_profiles32/family_conditions/report.md) |
| family_conditions/groupmean/boundary_f1 | 45.9% | 49.4% | 47.6% | 51.1% | 41.0% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/groupmean/interval_iou | 32.0% | 65.9% | 43.1% | 56.1% | 26.8% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/groupmedian/boundary_f1 | 49.3% | 50.6% | 49.9% | 52.0% | 42.8% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/groupmedian/interval_iou | 30.6% | 64.4% | 41.5% | 55.4% | 26.0% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/paired1/boundary_f1 | 40.2% | 58.0% | 47.5% | 56.2% | 37.0% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/paired1/interval_iou | 34.5% | 63.0% | 44.6% | 56.6% | 31.3% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/paired3/boundary_f1 | 42.1% | 54.2% | 47.4% | 52.8% | 37.9% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/paired3/interval_iou | 28.5% | 66.6% | 39.9% | 57.1% | 25.3% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/paired7/boundary_f1 | 42.7% | 54.2% | 47.7% | 54.4% | 39.4% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/paired7/interval_iou | 32.2% | 66.1% | 43.3% | 57.2% | 28.3% | [condition comparison](../runs/20261020_wave48_paired_profiles32/family_conditions/report.md) |
| family_conditions/all/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/all/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/episode_peak/boundary_f1 | 56.7% | 46.5% | 51.1% | 49.9% | 44.3% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/episode_peak/interval_iou | 40.0% | 54.7% | 46.2% | 54.7% | 37.5% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/episode_start/boundary_f1 | 54.0% | 44.6% | 48.9% | 48.6% | 43.3% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/episode_start/interval_iou | 37.4% | 51.1% | 43.2% | 53.6% | 36.4% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/peaks/boundary_f1 | 55.7% | 48.0% | 51.5% | 51.2% | 45.1% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/peaks/interval_iou | 33.2% | 64.7% | 43.9% | 57.7% | 29.4% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/prom025/boundary_f1 | 54.0% | 43.9% | 48.4% | 46.9% | 42.1% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/prom025/interval_iou | 36.9% | 58.2% | 45.2% | 55.3% | 33.9% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/prom050/boundary_f1 | 55.5% | 42.5% | 48.1% | 44.8% | 40.5% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/prom050/interval_iou | 40.5% | 53.0% | 45.9% | 53.3% | 37.1% | [condition comparison](../runs/20261020_wave49_event_candidates32/family_conditions/report.md) |
| family_conditions/clip3/boundary_f1 | 46.9% | 56.8% | 51.3% | 55.3% | 41.3% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/clip3/interval_iou | 32.0% | 67.3% | 43.4% | 56.3% | 26.6% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/dino3/boundary_f1 | 46.8% | 57.0% | 51.4% | 55.7% | 42.0% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/dino3/interval_iou | 31.6% | 66.6% | 42.8% | 56.0% | 26.3% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/mix1/boundary_f1 | 44.8% | 53.9% | 48.9% | 55.3% | 41.7% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/mix1/interval_iou | 33.3% | 66.8% | 44.4% | 56.0% | 27.0% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/mix3/boundary_f1 | 47.0% | 57.0% | 51.6% | 55.0% | 41.7% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/mix3/interval_iou | 34.3% | 65.2% | 44.9% | 56.4% | 29.3% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/mix7/boundary_f1 | 47.9% | 53.0% | 50.3% | 53.6% | 42.3% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/mix7/interval_iou | 32.1% | 66.1% | 43.2% | 57.1% | 27.6% | [condition comparison](../runs/20261020_wave50_retrieved_profiles32/family_conditions/report.md) |
| family_conditions/background_border/fixed/boundary_f1 | 33.8% | 54.2% | 41.7% | 51.1% | 29.1% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/background_border/fixed/interval_iou | 29.3% | 61.3% | 39.7% | 53.4% | 24.2% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/background_border/q95/boundary_f1 | 41.9% | 42.5% | 42.2% | 43.5% | 34.7% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/background_border/q95/interval_iou | 29.8% | 64.2% | 40.7% | 55.4% | 25.4% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/color_border/fixed/boundary_f1 | 35.0% | 56.1% | 43.1% | 54.3% | 32.3% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/color_border/fixed/interval_iou | 29.2% | 63.0% | 39.9% | 54.0% | 24.6% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/color_border/q95/boundary_f1 | 37.7% | 45.3% | 41.2% | 48.8% | 34.9% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/color_border/q95/interval_iou | 30.2% | 65.2% | 41.3% | 54.9% | 25.1% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/mixed_border/fixed/boundary_f1 | 37.7% | 56.6% | 45.2% | 53.3% | 33.7% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/mixed_border/fixed/interval_iou | 29.3% | 63.2% | 40.1% | 54.7% | 24.6% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/mixed_border/q95/boundary_f1 | 41.8% | 45.1% | 43.4% | 49.2% | 38.1% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/mixed_border/q95/interval_iou | 30.8% | 66.3% | 42.0% | 55.5% | 25.2% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave51_border_changes32/family_conditions/report.md) |
| family_conditions/background/signed/boundary_f1 | 48.9% | 44.4% | 46.6% | 48.1% | 40.7% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/background/signed/interval_iou | 31.3% | 67.5% | 42.8% | 56.2% | 25.8% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/background/unordered/boundary_f1 | 48.2% | 44.4% | 46.2% | 48.3% | 40.2% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/background/unordered/interval_iou | 29.8% | 64.2% | 40.7% | 56.3% | 25.4% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/color/signed/boundary_f1 | 44.3% | 54.9% | 49.0% | 56.9% | 41.8% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/color/signed/interval_iou | 30.1% | 64.9% | 41.1% | 56.5% | 25.7% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/color/unordered/boundary_f1 | 47.1% | 49.2% | 48.1% | 49.8% | 40.8% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/color/unordered/interval_iou | 30.5% | 65.9% | 41.7% | 56.3% | 25.9% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/mixed/signed/boundary_f1 | 41.0% | 58.2% | 48.1% | 57.1% | 38.2% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/mixed/signed/interval_iou | 29.1% | 65.4% | 40.2% | 57.4% | 25.6% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/mixed/unordered/boundary_f1 | 40.9% | 58.7% | 48.2% | 56.8% | 37.2% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/mixed/unordered/interval_iou | 30.6% | 66.1% | 41.9% | 57.5% | 26.5% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave52_occupancy_motifs32/family_conditions/report.md) |
| family_conditions/one_way/boundary_f1 | 48.1% | 53.2% | 50.5% | 53.5% | 42.1% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/one_way/interval_iou | 33.6% | 70.2% | 45.4% | 59.5% | 29.1% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/reverse1/boundary_f1 | 41.8% | 61.6% | 49.8% | 57.5% | 38.7% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/reverse1/interval_iou | 33.6% | 67.1% | 44.8% | 59.6% | 29.5% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/reverse3/boundary_f1 | 37.8% | 61.1% | 46.7% | 55.1% | 34.7% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/reverse3/interval_iou | 30.9% | 69.5% | 42.7% | 55.7% | 25.5% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/reverse7/boundary_f1 | 44.6% | 52.5% | 48.2% | 53.6% | 39.5% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/reverse7/interval_iou | 28.5% | 68.0% | 40.1% | 55.9% | 24.2% | [condition comparison](../runs/20261020_wave53_reciprocal_profiles32/family_conditions/report.md) |
| family_conditions/context_center/group_min/boundary_f1 | 47.9% | 48.7% | 48.3% | 49.6% | 40.6% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_center/group_min/interval_iou | 35.9% | 69.2% | 47.3% | 58.9% | 30.8% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_center/pooled/boundary_f1 | 50.0% | 44.2% | 46.9% | 47.1% | 39.5% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_center/pooled/interval_iou | 32.1% | 69.7% | 44.0% | 58.0% | 27.1% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_raw/group_min/boundary_f1 | 47.8% | 49.2% | 48.5% | 48.9% | 40.4% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_raw/group_min/interval_iou | 33.0% | 69.9% | 44.9% | 58.2% | 27.4% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_raw/pooled/boundary_f1 | 48.7% | 50.1% | 49.4% | 50.0% | 41.2% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/context_raw/pooled/interval_iou | 33.5% | 68.5% | 45.0% | 58.4% | 29.0% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_center/group_min/boundary_f1 | 43.5% | 52.3% | 47.5% | 54.2% | 39.8% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_center/group_min/interval_iou | 33.5% | 63.7% | 43.9% | 56.5% | 29.7% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_center/pooled/boundary_f1 | 47.0% | 45.1% | 46.0% | 46.2% | 37.7% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_center/pooled/interval_iou | 32.4% | 64.4% | 43.1% | 56.2% | 28.4% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_raw/group_min/boundary_f1 | 47.6% | 52.7% | 50.1% | 54.2% | 41.8% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_raw/group_min/interval_iou | 31.3% | 67.5% | 42.8% | 58.3% | 27.1% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_raw/pooled/boundary_f1 | 48.1% | 53.0% | 50.4% | 53.7% | 41.3% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/point_raw/pooled/interval_iou | 31.1% | 67.5% | 42.6% | 58.1% | 26.7% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 31.8% | 67.5% | 43.2% | 58.7% | 27.2% | [condition comparison](../runs/20261020_wave54_score_cases32/family_conditions/report.md) |
| family_conditions/query_halves/boundary_f1 | 49.2% | 52.3% | 50.7% | 54.8% | 44.4% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/query_halves/interval_iou | 39.2% | 61.3% | 47.9% | 57.6% | 36.1% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/query_whole/boundary_f1 | 49.1% | 53.0% | 51.0% | 55.5% | 45.0% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/query_whole/interval_iou | 30.3% | 64.9% | 41.3% | 58.4% | 27.6% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_halves_a0/boundary_f1 | 50.7% | 52.7% | 51.7% | 57.9% | 46.7% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_halves_a0/interval_iou | 36.4% | 61.3% | 45.7% | 60.4% | 34.7% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_halves_a025/boundary_f1 | 54.9% | 51.8% | 53.3% | 56.5% | 48.9% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_halves_a025/interval_iou | 33.1% | 66.3% | 44.1% | 57.8% | 30.1% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_halves_a1/boundary_f1 | 55.6% | 50.6% | 53.0% | 55.1% | 47.2% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_halves_a1/interval_iou | 29.7% | 63.7% | 40.5% | 54.7% | 27.6% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_whole_a0/boundary_f1 | 47.2% | 55.8% | 51.1% | 56.2% | 42.2% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_whole_a0/interval_iou | 41.5% | 64.9% | 50.6% | 59.4% | 36.6% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_whole_a025/boundary_f1 | 54.6% | 52.0% | 53.3% | 55.1% | 46.5% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_whole_a025/interval_iou | 31.3% | 67.1% | 42.7% | 56.4% | 29.2% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_whole_a1/boundary_f1 | 53.9% | 50.8% | 52.3% | 55.0% | 45.9% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/reference_whole_a1/interval_iou | 33.1% | 62.8% | 43.4% | 55.9% | 31.3% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 42.2% | 54.2% | 47.4% | 53.0% | 38.0% | [condition comparison](../runs/20261020_wave55_segment_paths32/family_conditions/report.md) |
| family_conditions/global_projected/query_halves/boundary_f1 | 51.0% | 52.7% | 51.9% | 54.7% | 44.5% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/query_halves/interval_iou | 29.7% | 63.5% | 40.4% | 56.7% | 27.1% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/query_whole/boundary_f1 | 50.7% | 52.0% | 51.4% | 54.6% | 44.9% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/query_whole/interval_iou | 30.7% | 63.2% | 41.3% | 58.0% | 28.9% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/reference_halves_a0/boundary_f1 | 52.6% | 53.0% | 52.8% | 55.2% | 46.0% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/reference_halves_a0/interval_iou | 31.6% | 63.5% | 42.2% | 58.9% | 29.2% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/reference_halves_a025/boundary_f1 | 54.1% | 52.0% | 53.0% | 55.8% | 47.0% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/reference_halves_a025/interval_iou | 38.3% | 58.7% | 46.4% | 57.9% | 36.6% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/query_halves/boundary_f1 | 50.7% | 52.5% | 51.6% | 55.2% | 45.2% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/query_halves/interval_iou | 29.8% | 65.4% | 41.0% | 57.9% | 27.0% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/query_whole/boundary_f1 | 49.7% | 52.3% | 50.9% | 54.9% | 45.1% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/query_whole/interval_iou | 30.6% | 64.7% | 41.5% | 58.2% | 28.1% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/reference_halves_a0/boundary_f1 | 54.6% | 52.7% | 53.6% | 55.5% | 47.1% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/reference_halves_a0/interval_iou | 35.5% | 61.6% | 45.0% | 59.4% | 33.3% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/reference_halves_a025/boundary_f1 | 55.2% | 49.2% | 52.0% | 53.4% | 45.8% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/positioned/reference_halves_a025/interval_iou | 32.7% | 64.0% | 43.3% | 56.0% | 28.5% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 42.2% | 54.2% | 47.4% | 53.0% | 38.0% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/query_halves/boundary_f1 | 50.8% | 52.3% | 51.5% | 55.0% | 45.2% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/query_halves/interval_iou | 29.6% | 63.7% | 40.4% | 56.8% | 27.2% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/query_whole/boundary_f1 | 50.0% | 52.7% | 51.3% | 55.1% | 45.2% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/query_whole/interval_iou | 30.7% | 64.0% | 41.5% | 57.7% | 28.5% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/reference_halves_a0/boundary_f1 | 53.3% | 53.5% | 53.4% | 56.4% | 46.6% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/reference_halves_a0/interval_iou | 40.7% | 61.1% | 48.9% | 59.2% | 37.7% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/reference_halves_a025/boundary_f1 | 52.6% | 51.6% | 52.0% | 54.8% | 45.7% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/sorted/reference_halves_a025/interval_iou | 32.3% | 63.5% | 42.8% | 55.7% | 28.9% | [condition comparison](../runs/20261021_wave56_projected_paths32/family_conditions/report.md) |
| family_conditions/global_projected/augmented/proposals/boundary_f1 | 57.5% | 45.6% | 50.9% | 47.6% | 42.6% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/augmented/proposals/interval_iou | 36.8% | 50.4% | 42.5% | 49.9% | 33.4% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/augmented/uniform/boundary_f1 | 56.0% | 46.8% | 51.0% | 49.9% | 44.1% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/augmented/uniform/interval_iou | 40.2% | 51.6% | 45.2% | 49.6% | 35.3% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/exact/proposals/boundary_f1 | 59.0% | 44.4% | 50.7% | 47.8% | 44.2% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/exact/proposals/interval_iou | 23.3% | 62.5% | 33.9% | 46.2% | 25.5% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/exact/uniform/boundary_f1 | 58.1% | 44.6% | 50.5% | 47.5% | 43.4% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/global_projected/exact/uniform/interval_iou | 24.1% | 62.5% | 34.8% | 46.5% | 26.5% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/augmented/proposals/boundary_f1 | 55.1% | 48.7% | 51.7% | 51.8% | 44.9% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/augmented/proposals/interval_iou | 44.0% | 53.0% | 48.1% | 52.6% | 39.4% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/augmented/uniform/boundary_f1 | 55.6% | 47.7% | 51.3% | 49.5% | 43.7% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/augmented/uniform/interval_iou | 36.7% | 52.7% | 43.2% | 51.3% | 34.0% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/exact/proposals/boundary_f1 | 50.5% | 47.3% | 48.8% | 49.2% | 41.6% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/exact/proposals/interval_iou | 45.4% | 51.6% | 48.3% | 51.0% | 39.9% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/exact/uniform/boundary_f1 | 57.7% | 45.8% | 51.1% | 49.3% | 44.5% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/positioned/exact/uniform/interval_iou | 23.4% | 63.0% | 34.1% | 47.2% | 26.9% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 42.2% | 54.2% | 47.4% | 53.0% | 38.0% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/augmented/proposals/boundary_f1 | 55.1% | 48.9% | 51.8% | 52.3% | 45.6% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/augmented/proposals/interval_iou | 43.8% | 53.5% | 48.1% | 53.1% | 39.8% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/augmented/uniform/boundary_f1 | 55.2% | 47.7% | 51.2% | 50.6% | 44.6% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/augmented/uniform/interval_iou | 23.5% | 64.0% | 34.4% | 48.0% | 26.3% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/exact/proposals/boundary_f1 | 57.4% | 47.0% | 51.7% | 50.0% | 44.9% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/exact/proposals/interval_iou | 37.9% | 51.6% | 43.7% | 50.5% | 34.6% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/exact/uniform/boundary_f1 | 56.8% | 44.6% | 50.0% | 48.7% | 44.1% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/sorted/exact/uniform/interval_iou | 23.1% | 61.6% | 33.6% | 46.2% | 26.2% | [condition comparison](../runs/20261021_wave57_temporal_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/augmented/proposals/boundary_f1 | 54.9% | 48.0% | 51.2% | 50.1% | 44.1% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/augmented/proposals/interval_iou | 29.4% | 53.2% | 37.9% | 50.9% | 29.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/augmented/uniform/boundary_f1 | 52.3% | 49.6% | 50.9% | 51.8% | 45.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/augmented/uniform/interval_iou | 33.2% | 51.3% | 40.3% | 49.2% | 32.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/exact/proposals/boundary_f1 | 58.6% | 44.9% | 50.8% | 47.3% | 43.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/exact/proposals/interval_iou | 37.2% | 49.6% | 42.5% | 47.4% | 32.3% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/exact/uniform/boundary_f1 | 56.7% | 45.6% | 50.5% | 48.7% | 44.4% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_contrast/exact/uniform/interval_iou | 46.8% | 50.1% | 48.4% | 49.0% | 39.7% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/augmented/proposals/boundary_f1 | 50.1% | 48.2% | 49.1% | 50.3% | 43.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/augmented/proposals/interval_iou | 40.5% | 52.5% | 45.7% | 50.9% | 38.4% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/augmented/uniform/boundary_f1 | 57.3% | 51.6% | 54.3% | 52.3% | 46.9% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/augmented/uniform/interval_iou | 27.2% | 60.1% | 37.5% | 50.5% | 26.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/exact/proposals/boundary_f1 | 52.3% | 43.7% | 47.6% | 45.7% | 40.9% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/exact/proposals/interval_iou | 24.6% | 60.6% | 35.0% | 45.5% | 26.2% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/exact/uniform/boundary_f1 | 59.3% | 46.5% | 52.1% | 47.4% | 43.9% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/hof_profile/exact/uniform/interval_iou | 24.6% | 61.8% | 35.2% | 46.3% | 26.2% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/augmented/proposals/boundary_f1 | 54.8% | 48.0% | 51.1% | 50.1% | 44.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/augmented/proposals/interval_iou | 29.6% | 53.9% | 38.2% | 49.7% | 27.8% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/augmented/uniform/boundary_f1 | 52.7% | 49.6% | 51.1% | 51.6% | 45.4% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/augmented/uniform/interval_iou | 40.9% | 56.3% | 47.4% | 53.0% | 39.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/exact/proposals/boundary_f1 | 58.6% | 44.9% | 50.8% | 47.3% | 43.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/exact/proposals/interval_iou | 37.2% | 49.6% | 42.5% | 47.4% | 32.3% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/exact/uniform/boundary_f1 | 56.5% | 45.6% | 50.5% | 48.7% | 44.4% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_contrast/exact/uniform/interval_iou | 46.5% | 50.1% | 48.2% | 49.0% | 39.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/augmented/proposals/boundary_f1 | 49.1% | 47.7% | 48.4% | 50.6% | 43.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/augmented/proposals/interval_iou | 37.6% | 54.9% | 44.6% | 51.6% | 37.5% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/augmented/uniform/boundary_f1 | 56.5% | 50.8% | 53.5% | 50.4% | 45.1% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/augmented/uniform/interval_iou | 26.6% | 61.8% | 37.2% | 52.0% | 25.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/exact/proposals/boundary_f1 | 52.1% | 43.4% | 47.4% | 45.4% | 40.7% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/exact/proposals/interval_iou | 24.5% | 60.4% | 34.8% | 45.3% | 26.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/exact/uniform/boundary_f1 | 59.3% | 46.5% | 52.1% | 47.4% | 43.9% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/joint_profile/exact/uniform/interval_iou | 24.7% | 61.8% | 35.3% | 46.3% | 26.3% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/augmented/proposals/boundary_f1 | 54.4% | 47.0% | 50.4% | 50.2% | 43.8% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/augmented/proposals/interval_iou | 30.4% | 50.6% | 38.0% | 48.3% | 30.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/augmented/uniform/boundary_f1 | 49.7% | 51.8% | 50.7% | 52.1% | 42.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/augmented/uniform/interval_iou | 32.5% | 58.2% | 41.7% | 54.1% | 31.8% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/exact/proposals/boundary_f1 | 55.1% | 43.7% | 48.7% | 46.1% | 42.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/exact/proposals/interval_iou | 20.7% | 66.6% | 31.6% | 44.9% | 21.6% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/exact/uniform/boundary_f1 | 53.7% | 45.6% | 49.3% | 48.8% | 43.5% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_contrast/exact/uniform/interval_iou | 22.4% | 61.1% | 32.8% | 45.0% | 22.4% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/augmented/proposals/boundary_f1 | 55.9% | 48.4% | 51.9% | 50.4% | 44.1% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/augmented/proposals/interval_iou | 33.7% | 54.7% | 41.7% | 51.1% | 31.3% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/augmented/uniform/boundary_f1 | 51.1% | 52.0% | 51.5% | 52.9% | 45.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/augmented/uniform/interval_iou | 31.9% | 69.5% | 43.7% | 59.9% | 29.7% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/exact/proposals/boundary_f1 | 61.6% | 45.6% | 52.4% | 47.5% | 43.5% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/exact/proposals/interval_iou | 22.2% | 67.1% | 33.4% | 45.4% | 21.8% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/exact/uniform/boundary_f1 | 58.9% | 47.5% | 52.6% | 48.1% | 44.7% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/mbh_profile/exact/uniform/interval_iou | 26.1% | 66.8% | 37.6% | 48.9% | 25.9% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 42.2% | 54.2% | 47.4% | 53.0% | 38.0% | [condition comparison](../runs/20261021_wave58_motion_boundaries32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/proposals/boundary_f1 | 55.3% | 47.3% | 51.0% | 51.0% | 44.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/proposals/interval_iou | 35.0% | 52.3% | 42.0% | 51.1% | 32.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/uniform/boundary_f1 | 51.3% | 46.8% | 48.9% | 48.7% | 42.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/uniform/interval_iou | 36.5% | 54.4% | 43.7% | 52.2% | 34.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/proposals/boundary_f1 | 55.2% | 44.4% | 49.2% | 47.3% | 42.1% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/proposals/interval_iou | 23.6% | 61.3% | 34.0% | 45.1% | 24.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/uniform/boundary_f1 | 55.7% | 43.2% | 48.7% | 45.4% | 41.4% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/uniform/interval_iou | 24.3% | 61.8% | 34.9% | 45.5% | 25.9% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/proposals/boundary_f1 | 59.8% | 48.2% | 53.4% | 51.5% | 46.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/proposals/interval_iou | 28.5% | 53.9% | 37.3% | 51.8% | 29.2% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/uniform/boundary_f1 | 52.9% | 52.7% | 52.8% | 54.0% | 46.1% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/uniform/interval_iou | 33.8% | 65.4% | 44.6% | 57.9% | 30.2% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/exact/proposals/boundary_f1 | 57.0% | 42.0% | 48.4% | 44.8% | 40.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/exact/proposals/interval_iou | 24.9% | 61.6% | 35.5% | 44.8% | 27.2% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/exact/uniform/boundary_f1 | 54.3% | 45.3% | 49.4% | 48.4% | 43.9% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_profile/exact/uniform/interval_iou | 24.7% | 62.3% | 35.4% | 47.5% | 28.4% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/proposals/boundary_f1 | 54.7% | 48.9% | 51.6% | 51.6% | 44.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/proposals/interval_iou | 36.9% | 53.5% | 43.7% | 52.3% | 33.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/uniform/boundary_f1 | 56.5% | 48.4% | 52.2% | 50.3% | 44.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/uniform/interval_iou | 37.3% | 53.5% | 44.0% | 52.1% | 34.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/proposals/boundary_f1 | 55.2% | 45.8% | 50.1% | 49.6% | 44.2% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/proposals/interval_iou | 37.4% | 50.8% | 43.1% | 50.5% | 34.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/uniform/boundary_f1 | 57.6% | 46.1% | 51.2% | 49.3% | 44.7% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/uniform/interval_iou | 23.3% | 62.3% | 33.9% | 46.9% | 26.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/proposals/boundary_f1 | 59.4% | 47.5% | 52.8% | 48.8% | 44.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/proposals/interval_iou | 45.8% | 50.8% | 48.2% | 48.8% | 38.1% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/uniform/boundary_f1 | 60.3% | 44.6% | 51.3% | 48.6% | 45.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/uniform/interval_iou | 45.1% | 49.9% | 47.4% | 50.1% | 39.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/exact/proposals/boundary_f1 | 61.3% | 44.2% | 51.3% | 45.8% | 42.3% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/exact/proposals/interval_iou | 23.9% | 61.8% | 34.5% | 45.7% | 23.9% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/exact/uniform/boundary_f1 | 53.6% | 43.9% | 48.3% | 46.9% | 41.3% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/content_profile/exact/uniform/interval_iou | 24.4% | 61.6% | 35.0% | 47.0% | 26.7% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/proposals/boundary_f1 | 56.1% | 47.5% | 51.4% | 50.5% | 44.9% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/proposals/interval_iou | 34.4% | 53.5% | 41.8% | 53.4% | 32.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/uniform/boundary_f1 | 53.3% | 48.0% | 50.5% | 50.3% | 43.3% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/uniform/interval_iou | 33.8% | 53.5% | 41.4% | 51.1% | 31.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/proposals/boundary_f1 | 59.9% | 41.1% | 48.7% | 42.8% | 40.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/proposals/interval_iou | 23.5% | 60.9% | 33.9% | 44.6% | 24.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/uniform/boundary_f1 | 59.5% | 45.6% | 51.6% | 48.5% | 44.3% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/uniform/interval_iou | 24.2% | 61.6% | 34.7% | 46.5% | 27.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/proposals/boundary_f1 | 56.7% | 48.2% | 52.1% | 50.4% | 45.2% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/proposals/interval_iou | 39.0% | 56.3% | 46.1% | 51.6% | 34.7% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/uniform/boundary_f1 | 55.9% | 49.6% | 52.6% | 52.0% | 45.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/uniform/interval_iou | 34.2% | 66.3% | 45.2% | 59.1% | 30.9% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/proposals/boundary_f1 | 58.6% | 43.2% | 49.7% | 43.8% | 41.4% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/proposals/interval_iou | 24.8% | 61.6% | 35.4% | 44.8% | 27.1% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/uniform/boundary_f1 | 60.1% | 48.2% | 53.5% | 49.5% | 45.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/uniform/interval_iou | 24.3% | 63.2% | 35.1% | 46.9% | 27.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/proposals/boundary_f1 | 59.1% | 45.6% | 51.5% | 49.6% | 45.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/proposals/interval_iou | 33.4% | 48.2% | 39.5% | 48.4% | 32.2% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/uniform/boundary_f1 | 54.4% | 47.0% | 50.4% | 49.8% | 44.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/uniform/interval_iou | 35.5% | 57.8% | 44.0% | 53.4% | 32.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/proposals/boundary_f1 | 55.3% | 42.5% | 48.0% | 44.8% | 40.9% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/proposals/interval_iou | 24.2% | 59.4% | 34.4% | 44.4% | 26.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/uniform/boundary_f1 | 52.4% | 43.9% | 47.8% | 46.2% | 41.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/uniform/interval_iou | 24.3% | 61.1% | 34.8% | 46.2% | 26.4% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/proposals/boundary_f1 | 59.8% | 46.1% | 52.0% | 47.4% | 42.7% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/proposals/interval_iou | 37.1% | 51.1% | 43.0% | 50.0% | 34.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/uniform/boundary_f1 | 55.0% | 48.2% | 51.4% | 51.6% | 45.1% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/uniform/interval_iou | 33.4% | 62.3% | 43.5% | 57.1% | 30.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/proposals/boundary_f1 | 56.0% | 43.2% | 48.8% | 46.2% | 42.6% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/proposals/interval_iou | 24.4% | 60.6% | 34.8% | 44.7% | 27.4% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/uniform/boundary_f1 | 60.0% | 45.8% | 52.0% | 48.3% | 44.8% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/uniform/interval_iou | 24.1% | 61.8% | 34.7% | 45.6% | 27.1% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 42.2% | 54.2% | 47.4% | 53.0% | 38.0% | [condition comparison](../runs/20261021_wave59_gated_appearance32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/proposals/boundary_f1 | 55.3% | 47.3% | 51.0% | 51.0% | 44.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/proposals/interval_iou | 35.0% | 52.3% | 42.0% | 51.1% | 32.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/uniform/boundary_f1 | 51.3% | 46.8% | 48.9% | 48.7% | 42.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/augmented/uniform/interval_iou | 36.5% | 54.4% | 43.7% | 52.2% | 34.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/proposals/boundary_f1 | 55.2% | 44.4% | 49.2% | 47.3% | 42.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/proposals/interval_iou | 23.6% | 61.3% | 34.0% | 45.1% | 24.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/uniform/boundary_f1 | 55.7% | 43.2% | 48.7% | 45.4% | 41.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_contrast/exact/uniform/interval_iou | 24.3% | 61.8% | 34.9% | 45.5% | 25.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/proposals/boundary_f1 | 59.8% | 48.2% | 53.4% | 51.5% | 46.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/proposals/interval_iou | 28.5% | 53.9% | 37.3% | 51.8% | 29.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/uniform/boundary_f1 | 52.9% | 52.7% | 52.8% | 54.0% | 46.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/augmented/uniform/interval_iou | 33.8% | 65.4% | 44.6% | 57.9% | 30.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/exact/proposals/boundary_f1 | 57.0% | 42.0% | 48.4% | 44.8% | 40.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/exact/proposals/interval_iou | 24.9% | 61.6% | 35.5% | 44.8% | 27.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/exact/uniform/boundary_f1 | 54.3% | 45.3% | 49.4% | 48.4% | 43.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/active_profile/exact/uniform/interval_iou | 24.7% | 62.3% | 35.4% | 47.5% | 28.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/proposals/boundary_f1 | 54.7% | 48.9% | 51.6% | 51.6% | 44.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/proposals/interval_iou | 36.9% | 53.5% | 43.7% | 52.3% | 33.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/uniform/boundary_f1 | 56.5% | 48.4% | 52.2% | 50.3% | 44.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/augmented/uniform/interval_iou | 37.3% | 53.5% | 44.0% | 52.1% | 34.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/proposals/boundary_f1 | 55.2% | 45.8% | 50.1% | 49.6% | 44.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/proposals/interval_iou | 37.4% | 50.8% | 43.1% | 50.5% | 34.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/uniform/boundary_f1 | 57.6% | 46.1% | 51.2% | 49.3% | 44.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_contrast/exact/uniform/interval_iou | 23.3% | 62.3% | 33.9% | 46.9% | 26.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/proposals/boundary_f1 | 59.4% | 47.5% | 52.8% | 48.8% | 44.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/proposals/interval_iou | 45.8% | 50.8% | 48.2% | 48.8% | 38.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/uniform/boundary_f1 | 60.3% | 44.6% | 51.3% | 48.6% | 45.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/augmented/uniform/interval_iou | 45.1% | 49.9% | 47.4% | 50.1% | 39.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/exact/proposals/boundary_f1 | 61.3% | 44.2% | 51.3% | 45.8% | 42.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/exact/proposals/interval_iou | 23.9% | 61.8% | 34.5% | 45.7% | 23.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/exact/uniform/boundary_f1 | 53.6% | 43.9% | 48.3% | 46.9% | 41.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/content_profile/exact/uniform/interval_iou | 24.4% | 61.6% | 35.0% | 47.0% | 26.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/augmented/proposals/boundary_f1 | 51.8% | 54.7% | 53.2% | 55.3% | 45.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/augmented/proposals/interval_iou | 37.5% | 63.5% | 47.2% | 59.1% | 35.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/augmented/uniform/boundary_f1 | 52.0% | 53.0% | 52.5% | 55.2% | 46.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/augmented/uniform/interval_iou | 37.0% | 62.3% | 46.4% | 58.3% | 34.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/exact/proposals/boundary_f1 | 55.1% | 48.9% | 51.8% | 52.3% | 45.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/exact/proposals/interval_iou | 41.8% | 53.2% | 46.8% | 51.4% | 37.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/exact/uniform/boundary_f1 | 55.8% | 49.6% | 52.5% | 51.8% | 46.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/maximum/exact/uniform/interval_iou | 43.5% | 52.0% | 47.4% | 50.8% | 38.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/augmented/proposals/boundary_f1 | 58.7% | 46.5% | 51.9% | 48.1% | 43.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/augmented/proposals/interval_iou | 37.7% | 52.0% | 43.7% | 50.4% | 34.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/augmented/uniform/boundary_f1 | 57.8% | 46.8% | 51.7% | 48.9% | 44.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/augmented/uniform/interval_iou | 45.9% | 51.8% | 48.7% | 50.8% | 39.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/exact/proposals/boundary_f1 | 58.8% | 44.9% | 50.9% | 47.8% | 43.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/exact/proposals/interval_iou | 23.8% | 61.1% | 34.2% | 45.6% | 26.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/exact/uniform/boundary_f1 | 59.6% | 45.3% | 51.5% | 48.8% | 45.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/mean/exact/uniform/interval_iou | 23.9% | 61.6% | 34.4% | 46.9% | 26.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/augmented/proposals/boundary_f1 | 56.8% | 46.1% | 50.9% | 48.5% | 43.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/augmented/proposals/interval_iou | 37.0% | 51.8% | 43.1% | 50.8% | 34.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/augmented/uniform/boundary_f1 | 56.7% | 47.5% | 51.7% | 50.7% | 45.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/augmented/uniform/interval_iou | 45.3% | 51.6% | 48.2% | 51.2% | 40.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/exact/proposals/boundary_f1 | 58.7% | 45.8% | 51.5% | 48.6% | 44.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/exact/proposals/interval_iou | 23.8% | 61.6% | 34.4% | 46.4% | 26.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/exact/uniform/boundary_f1 | 58.9% | 45.8% | 51.5% | 49.3% | 45.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/both/median/exact/uniform/interval_iou | 23.9% | 61.8% | 34.5% | 47.0% | 27.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/augmented/proposals/boundary_f1 | 53.9% | 51.3% | 52.6% | 53.0% | 45.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/augmented/proposals/interval_iou | 41.6% | 57.0% | 48.1% | 55.1% | 38.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/augmented/uniform/boundary_f1 | 53.9% | 49.6% | 51.7% | 52.9% | 45.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/augmented/uniform/interval_iou | 43.2% | 55.1% | 48.4% | 52.7% | 38.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/exact/proposals/boundary_f1 | 54.7% | 46.8% | 50.5% | 49.8% | 44.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/exact/proposals/interval_iou | 43.7% | 52.0% | 47.5% | 51.8% | 39.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/exact/uniform/boundary_f1 | 57.6% | 47.7% | 52.2% | 50.2% | 45.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/maximum/exact/uniform/interval_iou | 43.8% | 52.3% | 47.7% | 51.0% | 38.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/augmented/proposals/boundary_f1 | 55.8% | 48.2% | 51.7% | 50.8% | 44.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/augmented/proposals/interval_iou | 43.9% | 52.7% | 47.9% | 51.4% | 38.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/augmented/uniform/boundary_f1 | 56.7% | 48.7% | 52.4% | 51.3% | 46.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/augmented/uniform/interval_iou | 37.9% | 53.2% | 44.2% | 51.4% | 34.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/exact/proposals/boundary_f1 | 56.3% | 46.1% | 50.7% | 49.2% | 44.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/exact/proposals/interval_iou | 22.2% | 63.0% | 32.9% | 46.0% | 26.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/exact/uniform/boundary_f1 | 58.0% | 46.1% | 51.3% | 49.5% | 45.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/mean/exact/uniform/interval_iou | 23.6% | 62.5% | 34.3% | 47.0% | 27.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/augmented/proposals/boundary_f1 | 55.5% | 47.3% | 51.0% | 50.2% | 44.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/augmented/proposals/interval_iou | 43.8% | 52.7% | 47.9% | 51.4% | 38.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/augmented/uniform/boundary_f1 | 56.7% | 47.7% | 51.8% | 50.3% | 45.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/augmented/uniform/interval_iou | 44.7% | 52.5% | 48.3% | 51.0% | 39.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/exact/proposals/boundary_f1 | 56.3% | 46.8% | 51.1% | 49.8% | 44.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/exact/proposals/interval_iou | 23.3% | 62.5% | 33.9% | 46.8% | 26.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/exact/uniform/boundary_f1 | 58.4% | 47.3% | 52.2% | 50.0% | 45.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/contrast/median/exact/uniform/interval_iou | 23.5% | 62.5% | 34.2% | 47.2% | 26.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/augmented/proposals/boundary_f1 | 56.4% | 49.4% | 52.7% | 50.9% | 45.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/augmented/proposals/interval_iou | 41.3% | 54.2% | 46.9% | 50.9% | 36.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/augmented/uniform/boundary_f1 | 56.1% | 48.0% | 51.7% | 51.6% | 45.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/augmented/uniform/interval_iou | 38.4% | 52.7% | 44.5% | 51.9% | 36.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/exact/proposals/boundary_f1 | 57.1% | 44.2% | 49.8% | 47.2% | 43.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/exact/proposals/interval_iou | 38.3% | 50.4% | 43.5% | 48.7% | 34.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/exact/uniform/boundary_f1 | 58.0% | 45.8% | 51.2% | 49.9% | 45.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/maximum/exact/uniform/interval_iou | 46.3% | 50.1% | 48.1% | 50.6% | 40.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/augmented/proposals/boundary_f1 | 58.1% | 46.1% | 51.4% | 48.1% | 43.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/augmented/proposals/interval_iou | 23.2% | 62.5% | 33.9% | 46.4% | 23.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/augmented/uniform/boundary_f1 | 58.6% | 44.6% | 50.7% | 47.3% | 43.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/augmented/uniform/interval_iou | 46.4% | 50.1% | 48.2% | 49.9% | 39.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/exact/proposals/boundary_f1 | 59.7% | 42.7% | 49.8% | 45.7% | 42.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/exact/proposals/interval_iou | 22.8% | 60.9% | 33.1% | 44.1% | 25.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/exact/uniform/boundary_f1 | 59.1% | 43.4% | 50.1% | 46.8% | 43.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/mean/exact/uniform/interval_iou | 24.3% | 61.1% | 34.8% | 46.6% | 26.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/augmented/proposals/boundary_f1 | 59.2% | 46.1% | 51.8% | 46.8% | 43.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/augmented/proposals/interval_iou | 35.0% | 50.8% | 41.5% | 48.7% | 31.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/augmented/uniform/boundary_f1 | 59.8% | 45.8% | 51.9% | 49.8% | 46.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/augmented/uniform/interval_iou | 45.8% | 50.1% | 47.8% | 51.0% | 40.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/exact/proposals/boundary_f1 | 60.4% | 43.7% | 50.7% | 46.0% | 42.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/exact/proposals/interval_iou | 24.4% | 60.6% | 34.7% | 45.4% | 26.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/exact/uniform/boundary_f1 | 59.0% | 43.9% | 50.3% | 47.0% | 43.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/content/profile/median/exact/uniform/interval_iou | 24.1% | 60.9% | 34.6% | 46.3% | 25.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/augmented/proposals/boundary_f1 | 51.6% | 54.9% | 53.2% | 55.7% | 45.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/augmented/proposals/interval_iou | 37.4% | 66.3% | 47.8% | 58.8% | 32.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/augmented/uniform/boundary_f1 | 49.6% | 56.6% | 52.8% | 57.3% | 44.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/augmented/uniform/interval_iou | 33.4% | 71.4% | 45.5% | 58.8% | 28.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/exact/proposals/boundary_f1 | 56.9% | 50.1% | 53.3% | 52.6% | 45.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/exact/proposals/interval_iou | 41.0% | 54.7% | 46.8% | 54.0% | 38.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/exact/uniform/boundary_f1 | 49.6% | 53.5% | 51.4% | 54.9% | 44.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/maximum/exact/uniform/interval_iou | 33.2% | 63.5% | 43.6% | 57.6% | 29.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/augmented/proposals/boundary_f1 | 59.9% | 45.3% | 51.6% | 49.2% | 44.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/augmented/proposals/interval_iou | 45.8% | 50.4% | 48.0% | 50.6% | 40.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/augmented/uniform/boundary_f1 | 54.5% | 48.0% | 51.0% | 50.6% | 44.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/augmented/uniform/interval_iou | 42.8% | 52.7% | 47.3% | 50.9% | 38.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/exact/proposals/boundary_f1 | 56.6% | 44.2% | 49.6% | 45.7% | 42.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/exact/proposals/interval_iou | 25.0% | 61.3% | 35.5% | 45.9% | 27.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/exact/uniform/boundary_f1 | 54.0% | 45.6% | 49.4% | 47.9% | 42.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/mean/exact/uniform/interval_iou | 24.8% | 62.1% | 35.4% | 46.8% | 27.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/augmented/proposals/boundary_f1 | 60.6% | 44.9% | 51.6% | 47.5% | 44.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/augmented/proposals/interval_iou | 45.9% | 50.6% | 48.1% | 50.4% | 40.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/augmented/uniform/boundary_f1 | 54.2% | 48.0% | 50.9% | 50.2% | 43.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/augmented/uniform/interval_iou | 42.9% | 55.8% | 48.5% | 52.7% | 38.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/exact/proposals/boundary_f1 | 56.3% | 44.6% | 49.8% | 47.1% | 42.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/exact/proposals/interval_iou | 25.1% | 61.8% | 35.7% | 46.6% | 28.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/exact/uniform/boundary_f1 | 58.5% | 43.4% | 49.9% | 45.7% | 42.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/both/median/exact/uniform/interval_iou | 24.9% | 62.3% | 35.6% | 46.7% | 27.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/augmented/proposals/boundary_f1 | 53.0% | 50.8% | 51.9% | 53.1% | 45.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/augmented/proposals/interval_iou | 31.0% | 63.2% | 41.6% | 56.8% | 29.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/augmented/uniform/boundary_f1 | 51.9% | 51.6% | 51.7% | 53.3% | 44.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/augmented/uniform/interval_iou | 33.4% | 63.2% | 43.7% | 55.7% | 30.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/exact/proposals/boundary_f1 | 57.2% | 46.5% | 51.3% | 50.2% | 44.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/exact/proposals/interval_iou | 39.1% | 51.6% | 44.5% | 50.6% | 35.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/exact/uniform/boundary_f1 | 55.2% | 47.0% | 50.8% | 50.4% | 44.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/maximum/exact/uniform/interval_iou | 43.3% | 52.5% | 47.5% | 51.3% | 38.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/augmented/proposals/boundary_f1 | 59.9% | 44.9% | 51.3% | 48.1% | 43.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/augmented/proposals/interval_iou | 45.4% | 50.4% | 47.7% | 50.3% | 39.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/augmented/uniform/boundary_f1 | 54.6% | 47.0% | 50.5% | 49.7% | 43.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/augmented/uniform/interval_iou | 23.5% | 63.2% | 34.2% | 47.3% | 25.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/exact/proposals/boundary_f1 | 61.6% | 43.0% | 50.6% | 46.0% | 42.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/exact/proposals/interval_iou | 19.8% | 65.6% | 30.4% | 43.1% | 21.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/exact/uniform/boundary_f1 | 53.6% | 44.2% | 48.4% | 46.5% | 41.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/mean/exact/uniform/interval_iou | 24.1% | 61.1% | 34.5% | 45.7% | 26.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/augmented/proposals/boundary_f1 | 59.8% | 46.1% | 52.0% | 48.7% | 44.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/augmented/proposals/interval_iou | 37.6% | 51.6% | 43.5% | 51.0% | 35.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/augmented/uniform/boundary_f1 | 54.0% | 46.8% | 50.1% | 49.3% | 43.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/augmented/uniform/interval_iou | 42.6% | 52.5% | 47.1% | 51.0% | 38.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/exact/proposals/boundary_f1 | 60.9% | 41.3% | 49.2% | 41.3% | 38.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/exact/proposals/interval_iou | 24.2% | 60.6% | 34.6% | 44.4% | 26.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/exact/uniform/boundary_f1 | 53.9% | 44.6% | 48.8% | 47.0% | 42.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/contrast/median/exact/uniform/interval_iou | 24.0% | 61.3% | 34.5% | 45.6% | 26.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/augmented/proposals/boundary_f1 | 51.8% | 52.0% | 51.9% | 53.8% | 44.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/augmented/proposals/interval_iou | 32.6% | 64.9% | 43.4% | 56.3% | 29.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/augmented/uniform/boundary_f1 | 50.0% | 55.6% | 52.7% | 56.9% | 45.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/augmented/uniform/interval_iou | 31.5% | 72.1% | 43.8% | 58.6% | 27.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/exact/proposals/boundary_f1 | 55.7% | 46.8% | 50.8% | 50.4% | 45.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/exact/proposals/interval_iou | 24.8% | 63.7% | 35.7% | 47.5% | 27.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/exact/uniform/boundary_f1 | 56.1% | 51.3% | 53.6% | 52.8% | 46.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/maximum/exact/uniform/interval_iou | 36.0% | 62.3% | 45.6% | 56.2% | 32.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/augmented/proposals/boundary_f1 | 59.9% | 47.7% | 53.1% | 50.5% | 46.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/augmented/proposals/interval_iou | 47.1% | 52.5% | 49.7% | 51.9% | 41.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/augmented/uniform/boundary_f1 | 55.0% | 50.8% | 52.9% | 53.1% | 47.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/augmented/uniform/interval_iou | 39.1% | 60.6% | 47.6% | 56.1% | 37.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/exact/proposals/boundary_f1 | 55.6% | 44.2% | 49.2% | 46.2% | 41.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/exact/proposals/interval_iou | 19.9% | 67.1% | 30.7% | 43.6% | 21.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/exact/uniform/boundary_f1 | 60.0% | 45.8% | 52.0% | 49.1% | 45.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/mean/exact/uniform/interval_iou | 24.1% | 64.7% | 35.1% | 47.1% | 27.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/augmented/proposals/boundary_f1 | 59.5% | 49.2% | 53.9% | 51.2% | 46.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/augmented/proposals/interval_iou | 44.2% | 52.3% | 47.9% | 50.8% | 40.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/augmented/uniform/boundary_f1 | 54.1% | 50.4% | 52.2% | 52.9% | 46.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/augmented/uniform/interval_iou | 37.8% | 59.9% | 46.4% | 56.5% | 36.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/exact/proposals/boundary_f1 | 55.8% | 45.1% | 49.9% | 46.9% | 41.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/exact/proposals/interval_iou | 21.2% | 67.3% | 32.2% | 44.9% | 21.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/exact/uniform/boundary_f1 | 56.1% | 45.1% | 50.0% | 46.7% | 43.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/fusion/paired/profile/median/exact/uniform/interval_iou | 24.3% | 63.2% | 35.1% | 45.4% | 27.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/proposals/boundary_f1 | 56.1% | 47.5% | 51.4% | 50.5% | 44.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/proposals/interval_iou | 34.4% | 53.5% | 41.8% | 53.4% | 32.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/uniform/boundary_f1 | 53.3% | 48.0% | 50.5% | 50.3% | 43.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/augmented/uniform/interval_iou | 33.8% | 53.5% | 41.4% | 51.1% | 31.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/proposals/boundary_f1 | 59.9% | 41.1% | 48.7% | 42.8% | 40.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/proposals/interval_iou | 23.5% | 60.9% | 33.9% | 44.6% | 24.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/uniform/boundary_f1 | 59.5% | 45.6% | 51.6% | 48.5% | 44.3% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_contrast/exact/uniform/interval_iou | 24.2% | 61.6% | 34.7% | 46.5% | 27.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/proposals/boundary_f1 | 56.7% | 48.2% | 52.1% | 50.4% | 45.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/proposals/interval_iou | 39.0% | 56.3% | 46.1% | 51.6% | 34.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/uniform/boundary_f1 | 55.9% | 49.6% | 52.6% | 52.0% | 45.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/augmented/uniform/interval_iou | 34.2% | 66.3% | 45.2% | 59.1% | 30.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/proposals/boundary_f1 | 58.6% | 43.2% | 49.7% | 43.8% | 41.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/proposals/interval_iou | 24.8% | 61.6% | 35.4% | 44.8% | 27.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/uniform/boundary_f1 | 60.1% | 48.2% | 53.5% | 49.5% | 45.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/paired_profile/exact/uniform/interval_iou | 24.3% | 63.2% | 35.1% | 46.9% | 27.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/proposals/boundary_f1 | 59.1% | 45.6% | 51.5% | 49.6% | 45.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/proposals/interval_iou | 33.4% | 48.2% | 39.5% | 48.4% | 32.2% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/uniform/boundary_f1 | 54.4% | 47.0% | 50.4% | 49.8% | 44.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/augmented/uniform/interval_iou | 35.5% | 57.8% | 44.0% | 53.4% | 32.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/proposals/boundary_f1 | 55.3% | 42.5% | 48.0% | 44.8% | 40.9% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/proposals/interval_iou | 24.2% | 59.4% | 34.4% | 44.4% | 26.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/uniform/boundary_f1 | 52.4% | 43.9% | 47.8% | 46.2% | 41.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_contrast/exact/uniform/interval_iou | 24.3% | 61.1% | 34.8% | 46.2% | 26.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/proposals/boundary_f1 | 59.8% | 46.1% | 52.0% | 47.4% | 42.7% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/proposals/interval_iou | 37.1% | 51.1% | 43.0% | 50.0% | 34.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/uniform/boundary_f1 | 55.0% | 48.2% | 51.4% | 51.6% | 45.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/augmented/uniform/interval_iou | 33.4% | 62.3% | 43.5% | 57.1% | 30.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/proposals/boundary_f1 | 56.0% | 43.2% | 48.8% | 46.2% | 42.6% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/proposals/interval_iou | 24.4% | 60.6% | 34.8% | 44.7% | 27.4% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/uniform/boundary_f1 | 60.0% | 45.8% | 52.0% | 48.3% | 44.8% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/quiet_profile/exact/uniform/interval_iou | 24.1% | 61.8% | 34.7% | 45.6% | 27.1% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/regrid_joint75/boundary_f1 | 54.8% | 50.1% | 52.4% | 52.5% | 45.5% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |
| family_conditions/regrid_joint75/interval_iou | 42.2% | 54.2% | 47.4% | 53.0% | 38.0% | [condition comparison](../runs/20261021_wave60_multiscale_fusion32/family_conditions/report.md) |

Observed conditional F1 maximum: 54.3% (family_conditions/hof_profile/augmented/uniform/boundary_f1). [Evidence and available original-video inspection](../runs/20261021_wave58_motion_boundaries32/r/timeline_viewer.html). This does not meet85%. Read density and exact-string rarity slices alongside overall F1; no independent confirmation.


관찰된 조건부 구간 IoU 최고는60.38% (reference_halves_a0/interval_iou)이며,그 정책의 경계 F1은45.69%다. [같은 정책의 근거](../runs/20261020_wave55_segment_paths32/family_conditions/report.md). 다른 정책의 최고 F1과 하나의 설정처럼 묶지 않는다.85% 미달이며 반복 개발 자료의 관찰치다.


상위 [전체 화면 동결 DINO 추출 사용량](../feature_sets/20261020_dino_letterbox_2fps_attempt2/usage_receipt.json)은 새 letterbox 이미지17,762개와 기존 크롭 대조16개,총17,778이미지/1,125배치 forward다. 유료 API는0회다. 요약·캐시 재사용 단계의 모델 호출0을 상위 추출의0으로 해석하지 않는다.

아직 완료 검증이 없는 실행: 20261021_wave61_local_prominence32_v2. 결과 표에는 포함하지 않았다.


## Preserved failed executions

These stopped attempts are excluded from completed scores and listed separately from pending work. Their source/log history remains in Git.

- [20261021_wave61_local_prominence32](../runs/20261021_wave61_local_prominence32/execution_failure.json): KeyError 'score_archive_run'