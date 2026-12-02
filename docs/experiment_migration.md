# 2026-10-14 실험 폴더 정리

기존 36개 상위 폴더를 실험 28개 기록과 지원 자료 8개 기록으로 구분했습니다. experiments/에는 boundary_detection, frame_sampling, image_packing, preprocessing, review_loop, archive의 6개 계열을 두고, 기존 실험 폴더 이름은 유지했습니다. [전체 인덱스](../experiments/index.csv)와 [실험 안내](../experiments/README.md)를 먼저 확인하세요.

## 보존 원칙

- 원본 JSON/JSONL/CSV/측정 특징/프롬프트/호출 로그 등 근거 파일 13,262개는 SHA256 기준으로 동일합니다.
- 초기/실패 실행과 모델 참조 초안은 보존하고, 참조 초안을 독립 사람 정답으로 표시하지 않았습니다.
- 입력 프레임/시트 이미지, SQLite 실행 캐시를 삭제하지 않았습니다. 폴더 구조 정리와 디스크 용량 정리는 별도입니다.
- DB 설계 초안은 db/prototypes/recipe_schema_v1/에 보존했습니다. 현재 스키마는 교체하지 않았고 동일한 부속 파일도 역사 기록으로 유지했습니다. DB 내용을 수정하지 않았습니다.
- 모델 호출, 새 벤치마크 실행, Git 이력 재작성은 하지 않았습니다.
- 다른 작업이 점유한 AGENTS.md, 루트 .gitattributes/.gitignore, 개인 라벨링 및 데스크톱 도구 파일은 수정하지 않았습니다. 이동한 지원 자료의 자체 .gitattributes로 원래 실험 파일의 바이트 보존 규칙을 유지합니다.

## 경로와 코드

이전 경로 158개는 tools/dataset/legacy_paths.json으로 현재 위치에 연결됩니다. Python path_support.py와 Node path_support.cjs로 예전 기록을 읽으며, 원본 기록 안의 경로 문자열을 덮어쓰지 않습니다. 코드, 문서와 보고서 링크는 새 경로로 갱신했습니다. temporal_structure의 저장소 루트 및 동적 import 경로 누락도 수정했습니다.

## 검증

- 인덱스 36행, 의존 기록, 대표 결과 파일, 6개 계열, 158개 경로 매핑 검사 통과.
- 근거 파일 13,262개의 이동 전/후 SHA256 일치. 로컬 해시 스냅샷은 tmp/experiment-layout-before.json에 보관합니다.
- 기존에 연결되던 보고서 링크 217개 중 새로 깨진 링크 없음.
- Python 코드 69개 및 Node 코드 35개의 구문 검사 통과.
- 실험 구조/Windows 기록 경로/동적 Python import 테스트 4개, Node 기록 경로/URI 테스트 3개 통과.
- 이동한 기존 S1 비교 실행기의 --help 및 영상 10개 inventory 연결 확인.

재검증:

    python tools/dataset/validate_experiments.py
    python tools/dataset/validate_experiments.py --snapshot tmp/experiment-layout-before.json
    python -m unittest discover -s tests -p test_experiment_layout.py
    node --test tests/test_recorded_paths.cjs

모든 과거 벤치마크와 DB 실험을 재실행한 검증은 아닙니다.

## 폴더 이동 목록

| 이전 | 현재 |
|---|---|
| experiments/all_methods_20261013 | experiments/boundary_detection/all_methods_20261013 |
| experiments/s1_five_methods_20261013 | experiments/boundary_detection/s1_five_methods_20261013 |
| experiments/steak_roi_embeddings_20261013 | experiments/boundary_detection/steak_roi_embeddings_20261013 |
| experiments/temporal_structure | experiments/boundary_detection/temporal_structure |
| experiments/fixed_camera_pilot | experiments/frame_sampling/fixed_camera_pilot |
| experiments/hs_v_ablation | experiments/frame_sampling/hs_v_ablation |
| experiments/pan_full_hsv | experiments/frame_sampling/pan_full_hsv |
| experiments/fc06_budget_diagnosis | experiments/frame_sampling/fc06_budget_diagnosis |
| experiments/feature_statistics | experiments/frame_sampling/feature_statistics |
| experiments/1080p_packing_20261013 | experiments/image_packing/1080p_packing_20261013 |
| experiments/480p_pack4_vs8_20261012 | experiments/image_packing/480p_pack4_vs8_20261012 |
| experiments/lfs_packing_benchmark_20261012 | experiments/image_packing/lfs_packing_benchmark_20261012 |
| experiments/qhd4_native_20261012 | experiments/image_packing/qhd4_native_20261012 |
| experiments/luna_packing_integrated_20261012 | experiments/image_packing/luna_packing_integrated_20261012 |
| experiments/preprocessing_benchmark | experiments/preprocessing/preprocessing_benchmark |
| experiments/gpu_resident_diff | experiments/preprocessing/gpu_resident_diff |
| experiments/bulgogi_luna | experiments/review_loop/bulgogi_luna |
| experiments/bulgogi_tracked | experiments/review_loop/bulgogi_tracked |
| experiments/single_video_review_loop_fc06 | experiments/review_loop/single_video_review_loop_fc06 |
| experiments/single_video_review_loop_fc06_session_luna | experiments/review_loop/single_video_review_loop_fc06_session_luna |
| experiments/youtube_smoke | experiments/archive/pilots/youtube_smoke |
| experiments/bulgogi_smoke | experiments/archive/pilots/bulgogi_smoke |
| experiments/bulgogi_continuous | experiments/archive/pilots/bulgogi_continuous |
| experiments/lfs_1fps_luna_20261012 | experiments/archive/pilots/lfs_1fps_luna_20261012 |
| experiments/lfs_cooking_only_20261012 | experiments/archive/reference_labels/lfs_cooking_only_20261012 |
| experiments/lfs_transition_windows_20261012 | experiments/archive/reference_labels/lfs_transition_windows_20261012 |
| experiments/visual_action_annotations | experiments/archive/reference_labels/visual_action_annotations |
| experiments/legacy | experiments/archive/legacy |
| experiments/continuous_candidates | research/collections/continuous_candidates |
| experiments/fixed_camera_collection | research/collections/fixed_camera_collection |
| experiments/methodology_review | research/decisions/methodology_review |
| experiments/project_analysis | docs/analysis/project_analysis |
| experiments/recipe_schema_v1 | db/prototypes/recipe_schema_v1 |
| experiments/db_usage_audit | docs/audits/db_usage_audit |
| experiments/label_review_db_audit | docs/audits/label_review_db_audit |
| experiments/session_handoff | docs/handoff/session_handoff |

추가 확인: 이동 전 HEAD와 이동 후 스테이징의 근거 파일 13,262개 Git blob ID도 모두 동일합니다. 파일 시스템의 SHA256 검사뿐 아니라 커밋될 원본 내용 보존도 확인했습니다.
