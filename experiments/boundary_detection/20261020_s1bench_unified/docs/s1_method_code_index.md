# S1 조리 영상 경계 탐지 실험 코드 안내서

이 문서는 지금까지 이 작업 공간에서 시험한 S1 후보 탐지 방법론의 **코드 위치, 입력, 결과, 실행 조건**을 한곳에 모은 것이다. Python 소스 자체는 [전체 코드 보관본](s1_all_experiment_code.md)에 64개 파일 모두 수록했다. `outputs/`의 26개는 재현·평가용으로 정리된 코드, `work/`의 38개는 초기 버전과 데이터 검사·시각 검토·집계 보조 코드다. 아카이브 제작용 [build_s1_code_archive.py](../work/build_s1_code_archive.py)는 이 64개에서 제외했다. 두 위치에 같은 실험의 다른 버전이 있을 수 있으므로, 아래 표에서는 `outputs/`를 우선 가리킨다.

## 먼저 알아둘 평가 범위

- **단일 스테이크 영상 시험:** `U84grB8u_-k.mp4` 한 편을 대상으로 한 초기 KTS, PELT, DINOv3, 레시피 설명, 적응형 샘플링, 광류 융합 등의 파일럿이다. 사용자 설명 시각과 후기 화면 감사 시각이 섞여 있으므로, 이 결과를 아래 4편 시험과 합산하지 않는다.
- **라벨 영상 4편 시험:** 김치우동 3편과 청경채볶음 1편, 총 약 25.09분의 잠정 행동 시작 경계 33개를 평가한다. 주요 결과는 [종합 보고서](s1_experiment_synthesis.md)에 있다. 자막을 읽지 않는 중앙 조리 ROI를 사용했다.
- **평가값:** 정답 시각과 후보 시각을 허용 오차 안에서 일대일 매칭한 Recall@±0.5/±1/±3초, 맞힌 경계의 시각 오차, 후보 수를 비교한다. 라벨이 전체 경계를 빠짐없이 담았다고 확인되지 않았으므로 일반적인 precision/F1은 계산하지 않는다. 후보 수는 실제 VLM 호출 수가 아니다.
- **논문과의 관계:** AdaFrame, StepFormer, UBoCo/DDM, FlowGEBD 등을 참고한 파일럿은 저자 공식 코드나 학습 가중치의 재현으로 간주하지 않는다. 세부 차이는 각 코드의 첫 주석과 개별 보고서에 적었다.

## 실험 코드 지도

표의 `결과`는 현재 보관된 파일이다. `입력/선행`은 코드 실행 전 필요한 핵심 자료를 요약한다. 전체 소스와 정확한 경로·파라미터는 각 `.py` 링크에서 확인할 수 있다.

### 1. 기준선·프레임 차분·평가 공통 코드

| 코드 | 한 일 | 입력/선행 → 결과 |
|---|---|---|
| [reproduce_labeled_s1_benchmark.py](reproduce_labeled_s1_benchmark.py) | 라벨 4편에서 1·4fps 차분, 간단 광류, CLIP+KTS를 2·4·8개/분 후보 예산으로 비교 | 라벨 CSV·영상·로컬 CLIP·CUDA → [labeled_s1_benchmark.json](labeled_s1_benchmark.json), [보고서](labeled_s1_benchmark_report.md) |
| [reproduce_fast_frame_diff.py](reproduce_fast_frame_diff.py) | 스테이크 한 편의 4.17fps, 4×4 타일 프레임 차분 초기 시험 | 스테이크 영상 → [fast_frame_diff_results.json](fast_frame_diff_results.json) |
| [reproduce_flowgebd_matched_input_diff.py](reproduce_flowgebd_matched_input_diff.py) | FlowGEBD와 똑같은 160×160 입력으로 4fps 차분 재평가 | 4편 영상·기준선 JSON → [flowgebd_matched_input_diff.json](flowgebd_matched_input_diff.json) |
| [reproduce_6fps_frame_difference.py](reproduce_6fps_frame_difference.py) | 같은 차분 규칙에서 입력만 6fps로 바꿔 4fps와 비교 | 4편 영상·기준선 JSON → [frame_difference_6fps_results.json](frame_difference_6fps_results.json), [비교 보고서](frame_difference_4fps_vs_6fps_report.md) |
| [boundary_eval.py](boundary_eval.py) | 단일 스테이크 파일럿의 KTS·일대일 경계 매칭 공통 함수 | 다른 실험 코드에서 import |
| [reproduce_s1_synthesis_metrics.py](reproduce_s1_synthesis_metrics.py) | 저장된 4편 결과 JSON에서 예산별 탐지 수 재집계 | 기준선·국소 유사도 JSON → 표준 출력 |

### 2. 외관 특징·분할·시간 샘플링

| 코드 | 한 일 | 입력/선행 → 결과 |
|---|---|---|
| [reproduce_kts.py](reproduce_kts.py) | 스테이크에서 CLIP 이미지 임베딩과 KTS 경계 | 스테이크 영상·로컬 CLIP → [kts_results.json](kts_results.json) |
| [reproduce_pelt.py](reproduce_pelt.py) | 같은 CLIP 특징에 PELT/고정 후보 수 DP 적용 | [clip_masked_1fps.npy](clip_masked_1fps.npy) → [pelt_results.json](pelt_results.json), [보고서](pelt_vs_kts_pilot.md) |
| [reproduce_dinov3_base_kts.py](reproduce_dinov3_base_kts.py) | KTS 특징을 CLIP에서 DINOv3 ViT-B/16으로 교체 | 승인된 DINOv3 모델·스테이크 영상 → [dinov3_base_vs_clip_kts_results.json](dinov3_base_vs_clip_kts_results.json) |
| [reproduce_kts_fps_ablation.py](reproduce_kts_fps_ablation.py) | KTS 입력 0.5·1·2·4fps 비교 | 스테이크 영상·로컬 CLIP → 코드상 `fps_ablation_results.json`; 게시 결과는 [kts_fps_ablation_results.json](kts_fps_ablation_results.json) |
| [reproduce_local_similarity_boundary.py](reproduce_local_similarity_boundary.py) | 4편의 전후 CLIP 자기유사도 변화로 후보 선택 | 4편 영상·기준선 JSON·로컬 CLIP → [local_similarity_boundary_results.json](local_similarity_boundary_results.json) |
| [reproduce_adaptive_sampling.py](reproduce_adaptive_sampling.py) | 캐시된 CLIP 특징을 이용한 관찰 프레임 예산의 사후 적응 선택 | CLIP 특징 NPY → [adaptive_sampling_results.json](adaptive_sampling_results.json), [보고서](adaptive_sampling_pilot.md) |
| [reproduce_clip_gpu_runtime_check.py](reproduce_clip_gpu_runtime_check.py) | CLIP 특징 추출 시간 확인 | 스테이크 영상·CLIP·CUDA → [clip_gpu_runtime_check.json](clip_gpu_runtime_check.json) |

### 3. 레시피 사전 정보·상호작용·움직임 융합

| 코드 | 한 일 | 입력/선행 → 결과 |
|---|---|---|
| [reproduce_clip_recipe.py](reproduce_clip_recipe.py) | YOLO 대신 CLIP 음식·단계 문장 유사도 사용 | CLIP 특징 NPY·로컬 CLIP → [clip_recipe_results.json](clip_recipe_results.json), [보고서](clip_recipe_pilot.md) |
| [reproduce_ordered_recipe_alignment_test.py](reproduce_ordered_recipe_alignment_test.py) | 스테이크 단계 문장과 CLIP 프레임의 단조 순서 정렬 | CLIP 특징 NPY·로컬 CLIP → [ordered_recipe_alignment_results.json](ordered_recipe_alignment_results.json) |
| [reproduce_hoi_proxy.py](reproduce_hoi_proxy.py) | 피부색·도구 근접으로 손·물체 상호작용을 대리 측정 | 스테이크 영상·로컬 CLIP → [hoi_proxy_results.json](hoi_proxy_results.json) |
| [reproduce_flow_boundary.py](reproduce_flow_boundary.py) | 패치별 움직임 크기의 가벼운 광류 후보 | 스테이크 영상 → [flow_boundary_results.json](flow_boundary_results.json), [보고서](flow_and_fusion_pilot.md) |
| [reproduce_fusion_boundary.py](reproduce_fusion_boundary.py) | KTS·광류·객체 영역 외관의 고정 규칙 융합 | CLIP·광류 결과·객체 특징 NPY → [fusion_boundary_results.json](fusion_boundary_results.json) |
| [reproduce_budgeted_boundary_test.py](reproduce_budgeted_boundary_test.py) | KTS·모션 후보 풀의 고정 예산 점수·커버리지 | CLIP 특징 NPY·광류 JSON → [budgeted_boundary_results.json](budgeted_boundary_results.json) |
| [reproduce_short_action_rescue.py](reproduce_short_action_rescue.py) | 짧은 동작을 위해 KTS 후보에 국소 모션 후보 추가 | 스테이크 영상·DINO/KTS 결과 → [short_action_rescue_results.json](short_action_rescue_results.json) |

### 4. FlowGEBD 관련 구현 세대

| 코드 | 구현 범위 | 입력/선행 → 결과 |
|---|---|---|
| [reproduce_flowgebd_pt_fn_pilot.py](reproduce_flowgebd_pt_fn_pilot.py) | 초기 **간이 버전**: 공유 화면 광류, 이동 10초 정규화, 100후보 선택 | 4편 영상·기준선 JSON → [flowgebd_pt_fn_results.json](flowgebd_pt_fn_results.json), [파일럿 보고서](flowgebd_pt_fn_pilot.md) |
| [reproduce_flowgebd_paper_near.py](reproduce_flowgebd_paper_near.py) | **논문 근접 독립 구현**: 10초 클립, 41개 패치별 PT/FN, 클립별 L2 정규화, 0.5초 군집; 원본 후보와 100후보를 함께 평가 | 4편 영상·기준선 JSON → [flowgebd_paper_near_results.json](flowgebd_paper_near_results.json), [비교 보고서](flowgebd_fairer_validation_report.md) |

논문 근접 구현도 공식 저자 코드가 아니다. 원본 FN은 후보 1,608개로 33개 잠정 경계를 모두 ±0.5초 내 포함했지만, 100개로 줄이면 11/33이었다. 같은 입력의 4fps 차분은 18/33이었다. 따라서 `원본 후보 포괄률`과 `동일 비용의 선택 성능`을 구분해 해석해야 한다.

### 5. 다중 시간척도·시각 보정·별도 평가

| 코드 | 한 일 | 입력/선행 → 결과 |
|---|---|---|
| [reproduce_s1_multiscale_test.py](reproduce_s1_multiscale_test.py) | 빠른 변화와 지속 외관 변화에 후보 예산 배분 | 스테이크 영상 → [s1_multiscale_results.json](s1_multiscale_results.json) |
| [evaluate_s1_multiscale.py](evaluate_s1_multiscale.py) | 다중 시간척도 후보를 단일 리뷰어 가시 경계와 비교 | 저장된 후보 JSON → [s1_multiscale_evaluation.json](s1_multiscale_evaluation.json) |
| [evaluate_s1_change_only.py](evaluate_s1_change_only.py) | 행동 이름을 제외하고 S1 경계 시각만 재평가 | 다중 시간척도·차분·광류·KTS JSON → [s1_change_only_evaluation.json](s1_change_only_evaluation.json) |
| [reproduce_local_timestamp_refinement.py](reproduce_local_timestamp_refinement.py) | 기존 4fps 차분 후보 주변 원본 프레임을 촘촘히 읽어 시각 보정 | 4편 영상·기준선 JSON → [local_timestamp_refinement_results.json](local_timestamp_refinement_results.json), [보고서](local_timestamp_refinement_report.md) |

위 표는 `outputs/*.py` **26개 전부**를 한 번씩 기록한다. 실험 소스의 전체 본문은 [코드 보관본](s1_all_experiment_code.md)의 `outputs/` 장에서 볼 수 있다.

## `work/`의 초기·검토 코드

`work/`에는 실험을 처음 짠 버전과 증거 이미지·집계표 제작 코드 38개가 남아 있다. 38개 모두 [코드 보관본](s1_all_experiment_code.md)의 `work/` 장에 원문을 넣었다. 주된 역할은 다음과 같다.

| 역할 | 파일 예시 |
|---|---|
| 초기 구현·대안 | `kts_experiment.py`, `pelt_experiment.py`, `flow_boundary_pilot.py`, `flowgebd_paper_near.py`, `research_fast_diff.py`, `fps_ablation.py` |
| 라벨·지표 집계 | `inspect_labeled_videos.py`, `summarize_labeled_s1.py`, `summarize_s1_metrics.py`, `build_fast_diff_evaluation.py`, `build_short_action_rescue_evaluation.py`, `build_semantic_experiment_metrics.py` |
| 프레임 화면 검토 | `make_contact.py`, `make_fusion_review.py`, `make_semantic_audit_sheets.py`, `make_semantic_detail_sheets.py`, `make_flow20_semantic_check.py`, `make_fast_diff_semantic_check.py` |
| 6fps 실행 시간 보정 | `remeasure_6fps_last_video.py`: 컴퓨터 중단으로 부풀린 마지막 영상 시간을 동일 후보 재현 후 교체 |

## 현재 환경에서 재현할 때

이 코드는 `C:\Users\SSAFY\miniforge3\envs\computer_vision\python.exe`와 같은 환경의 NumPy, OpenCV, PyTorch, Transformers, ffmpeg를 전제로 작성됐다. DINOv3 실험은 별도 모델 접근 권한이 필요하다. 일부 스크립트는 `outputs/`의 JSON·NPY 캐시를 먼저 읽는다. 각 코드의 파일 상수와 첫 주석을 확인한 뒤 실행해야 한다.

```powershell
$project = 'C:\Users\SSAFY\Documents\Codex\2026-10-14\c-users-ssafy-ssafy-s15p31e109-video'
$py = 'C:\Users\SSAFY\miniforge3\envs\computer_vision\python.exe'
Set-Location -LiteralPath $project
& $py .\outputs\reproduce_flowgebd_paper_near.py
& $py .\outputs\reproduce_flowgebd_matched_input_diff.py
& $py .\outputs\reproduce_6fps_frame_difference.py
```

위 세 코드는 현재 영상 폴더에서 **정확한 파일명으로 한 개씩 찾도록** 작성돼 있다. 2026-10-19 확인 시 비교 대상 4편은 각각 한 개씩 존재한다. 같은 날 `labels*.csv`는 **46개**로 늘어났기 때문에, 과거 4개를 전제로 `assert len(label_files) == 4`를 쓰는 `reproduce_labeled_s1_benchmark.py`는 현 폴더에서 그대로 재실행하면 중단된다. 또한 스테이크 `U84grB8u_-k.mp4`는 현재 영상 폴더에서 발견되지 않아, 그 파일을 하드코딩한 단일 영상 실험은 입력 영상을 다시 지정해야 한다. 초기 FlowGEBD·국소 유사도·시각 보정 코드는 영상이 예전 부모 폴더에 있다고 가정하므로 현재 폴더 배치에 맞춰 경로 확인이 필요하다.

이 문서는 **기존 코드와 결과를 정리한 것**이며 전 실험을 다시 실행했다는 뜻이 아니다. 실행할 때는 라벨 CSV를 후보 생성에 사용하지 않는지, 원본 영상과 캐시의 프레임 범위가 일치하는지, 결과 파일이 이전 결과를 덮어쓰는지 먼저 확인해야 한다. 코드만으로 유효성이 보장되지 않는 부분은 [종합 보고서](s1_experiment_synthesis.md)의 한계와 함께 읽는다.
