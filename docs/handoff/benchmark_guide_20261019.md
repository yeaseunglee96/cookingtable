# 고지혁 님께: E109 벤치마크 자료 읽기 안내

정리일: 2026-10-19 · 전달: 장효준 · 기준: `master`의 기존 실험 결과

장효준의 개발·벤치마크 자료를 먼저 읽을 순서로 모았다. 비교 맥락에 필요한 진미리의 앞뒤 구간 비교 실험은 작성자를 별도로 표시했다. 이번 정리는 기존 결과를 연결하는 안내이며 새 실험·모델 호출·라벨 수정은 하지 않았다.

## 먼저 볼 자료: 10분 요약 → 40쪽 해설 → 원자료

1. **[최신 동일 예산 벤치마크 README](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/README.md)**: 연구 질문, 공통 예산, 결과와 한계를 먼저 확인한다.
2. **[40쪽 시각 해설 PDF](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/output/pdf/s1_benchmark_illustrated_guide.pdf)**: 방법 원리·용어·그래프·실측 결과를 함께 보는 주 자료다. Jira [S15P31E109-31](https://ssafy.atlassian.net/browse/S15P31E109-31), 병합 [MR !23](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/23).
3. **[전체 관측 조건 CSV](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/all_conditions.csv)**와 **[영상별 점수 CSV](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/per_video_scores.csv)**: 합산 결과가 특정 영상에 치우치는지 확인한다.
4. **[S2 비교 원자료](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/s2_comparison_summary.json)**와 **[경계 실패 원장](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/boundary_failure_ledger.csv)**: 관측 개선이 실제 판독 개선으로 이어졌는지, 놓친 경계의 원인이 무엇인지 확인한다.

GitLab에서 Markdown·CSV·JSON은 바로 읽을 수 있다. PDF는 미리보기 또는 다운로드로 열고, 과거 HTML 보고서는 내려받은 저장소에서 연다. 읽기만 할 때 GPU·Docker·API 키·전체 영상 다운로드는 필요하지 않다. HTML의 그림 일부는 별도 LFS/연구 에셋이 있어야 표시될 수 있다.

## 최신 실험에서 확인한 사실

| 항목 | 범위와 해석 |
|---|---|
| 입력 | 총 13편, 약 64.42분. 개발 2편·경계 43개, 평가 11편·경계 213개 |
| 비교 | S1 비모델 24조건 + 임베딩 7조건, 최종 관측 예산 0.25/0.5/1 fps 상당 |
| 기록 수 | 13편 × 31조건 × 3예산 = 1,209개 관측 조건. 후보 매칭 결과도 1,209행이며 API 요청 수가 아님 |
| 평가 방식 | 분당 3개 후보, ±1/2/5초 일대일 매칭. 실제 관측은 모든 방식의 최종 프레임 수를 맞추고 공통 10초 안전망을 사용 |
| 중간 예산 결과 | 평가 경계 전후 관측률: Foote-style DINO 115/213(54.0%), DINO 앞뒤 114/213(53.5%), CLIP 앞뒤 112/213(52.6%), HSV 앞뒤 102/213(47.9%), 균일 35/213(16.4%) |
| S2 결과 | 같은 3편·0.25fps 상당에서 균일/PMSC/Lab/DINO/CLIP 비교. 적응형 4방식 모두 각 영상의 mIoU가 균일보다 낮았음 |
| 실제 모델 사용 | Gemini 3.8 Flash, thinking medium. 벤치 요청 95회(유효 배치 90, 실패 5), 1,354,038토큰. 사전 점검 1회·1,508토큰은 별도 |
| 검산 | 입력 라벨 해시 13개, 특징·임베딩 캐시 각 13개, 관측 예산·매칭·실패 기록을 저장 |

위 관측률은 **경계 양쪽을 1초 이하 간격으로 볼 기회**다. 사건 인식 정확도나 레시피 전체 정확도가 아니다. S2는 3편·1회·거친 행동 분류·단순 시간 유지 복원의 탐색 결과이므로 일반적인 방법 우열을 확정하지 않는다. 작은 점수 차이로 최종 우승 방법을 선언하지 않는다.

중앙 타원 ROI는 자동 팬 검출·추적이 아니고, Foote/ABD 변형은 원 논문 전체 재현이 아니다. 자동 팬 추적 성능은 미측정이다. CLIP/DINO 중심 crop과 전체 화면 색 특징은 보는 영역이 달라, 특징 종류 하나만의 인과 효과로 비교할 수 없다.

숫자와 범위의 근거: [실행 요약](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/experiment_summary.json), [검산 결과](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/validation.json), [프로토콜](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/protocol.json), [후보 규칙 보충](../../experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/selection_scope_addendum.json). 초기 프로토콜의 모델 호출 0회는 초기 비모델 단계의 기록이며 이후 임베딩/S2 단계까지 0회였다는 뜻이 아니다.

## 주제별 과거 실험: 무엇을 알아보기 위해 했는가

과거 결과는 최신 13편 벤치마크와 데이터·예산·참조 라벨·모델 조건이 다르다. 아래 점수를 하나의 순위표로 합치지 않는다.

| 주제 | 먼저 열 자료 | 질문·범위 | 해석할 때 주의 |
|---|---|---|---|
| 불고기 77조건 완주 비교 | [HTML](../../experiments/boundary_detection/all_methods_20261013/report.html) · [순위 CSV](../../experiments/boundary_detection/all_methods_20261013/ranking.csv) · [PDF](../reports/pdf/all_methods_completed_20261013/benchmark_completed.pdf) | 불고기 986초 한 편에서 후보 생성·입력 방식과 후속 VLM 결과 비교 | 고정 개발 참조는 사람 GT가 아님. 경계 F1·구간 IoU·복원 실패율의 합성 점수는 최신 관측률과 다른 지표 |
| 다영상 S1 다섯 방법 | [HTML](../../experiments/boundary_detection/s1_five_methods_20261013/report.html) · [요약 JSON](../../experiments/boundary_detection/s1_five_methods_20261013/summary.json) | 영상 10개의 라벨된 전환 창에서 S1 비교 | 모델 제안 참조. 전체 영상의 독립 사람 정답 정확도로 해석하지 않음 |
| 스테이크 ROI·임베딩 | [결과·방법 설명](../../experiments/boundary_detection/steak_roi_embeddings_20261013/RESULTS.md) | 138시점 × 4표현의 캐시 임베딩, 3,632설정 비교. 수동 crop/YOLOE crop/마스크와 시간 구조의 영향 | 참조 36개는 어시스턴트 검토 초안. 한 영상에서 선택하고 평가한 탐색 결과. 고정 ROI이며 팬 이동 추적 아님 |
| PMSC 개발 실험 | [방법·결과](../../experiments/boundary_detection/persistent_multivariate_20261015/methodology.md) · [실행 안내](../../experiments/boundary_detection/persistent_multivariate_20261015/README.md) | 김치우동 3편, 2fps, 색·질감·형상·시간 변화와 지속성 제거 실험 | `labels.codex.csv`는 사람 GT 아님. 개발 F1을 제품 정확도로 주장하지 않음 |
| HSV 특징과 프레임 예산 | [고정 카메라 파일럿](../../experiments/frame_sampling/fixed_camera_pilot/report.html) · [HS/V 제거 실험](../../experiments/frame_sampling/hs_v_ablation/report.html) · [팬/전체 화면](../../experiments/frame_sampling/pan_full_hsv/report.html) · [짧은 투입 누락 진단](../../experiments/frame_sampling/fc06_budget_diagnosis/report.html) · [특징 통계](../../experiments/frame_sampling/feature_statistics/report.html) | 색·밝기·영역·후보 중첩·안전망 예산을 바꾸며 무엇을 놓치는지 확인 | 개발 표본이며 독립 사람 정답 기반의 확정 성능이 아님 |
| 해상도·이미지 묶음·토큰 | [입력 묶음 비교](../../experiments/image_packing/lfs_packing_benchmark_20261012/report.html) · [480p 4/8장](../../experiments/image_packing/480p_pack4_vs8_20261012/report.html) · [1080p 후속 비교](../../experiments/image_packing/1080p_packing_20261013/report.html) · [통합 JSON](../../experiments/image_packing/luna_packing_integrated_20261012/integrated_results.json) | 해상도·시트 장수·호출 문맥이 판독과 입력 토큰에 미치는 영향 | 모델 출력 일치도와 사람 정답 정확도를 구분. 무효 출력·재시도 포함 여부를 각 요약에서 확인 |
| CPU/GPU 전처리 | [전처리 비교](../../experiments/preprocessing/preprocessing_benchmark/report.html) · [GPU 상주 차분](../../experiments/preprocessing/gpu_resident_diff/report.html) | 디코딩·리사이즈·색 특징·전송 비용, GPU에 프레임을 유지하는 차분 경로 | 해당 노트북·반복 warm 실행의 경과 시간. GPU 상주 실험은 Y 채널 차분으로 HSV 실험과 다른 계산이며 의미 정확도 미측정 |
| 모델 검토·DB 연결 | [불고기 파이프라인](../../experiments/review_loop/bulgogi_tracked/report.html) · [FC06 완료 기록](../../experiments/review_loop/single_video_review_loop_fc06_session_luna/report.html) · [앞선 백엔드 실패](../../experiments/review_loop/single_video_review_loop_fc06/report.html) | 후보→판독→구간화→재관측→DB 저장 연결과 실패 복구 | 모델 제안·루프 완료를 사람 채택이나 최종 정답으로 해석하지 않음 |
| 동료의 연결 실험: 진미리 | [앞뒤 비교 README](../../experiments/boundary_detection/20261013_S15P31E109-19_s1_two_window/README.md) · [실행 보고](../../experiments/boundary_detection/20261013_S15P31E109-19_s1_two_window/runs/20261014_bench/report.md) | Lab/CLIP/DINO 앞뒤 비교와 PELT. 최신 벤치 설계의 비교 맥락 | 작성자 진미리. 볶음밥 기계 참조·스테이크 MR 참조·리조또 개인 사람 라벨을 구분. 전부 장효준 작성 자료로 귀속하지 않음 |

[방법론 통합 PDF](../reports/pdf/methodology_benchmark_20261013/benchmark_report.pdf)는 과거 자료를 함께 보는 보조 문서다. 현재 결론과 평가 범위는 최신 13편 실험의 README·프로토콜을 먼저 확인한다.

전체 누락 점검과 나머지 초기 실행·지원 기록은 [실험/지원 기록 인덱스](../../experiments/index.csv)에서 찾는다. `status`, `reference_status`, `report_path`, `depends_on`을 함께 읽는다. `recorded_result`는 임의로 완료를 확정한 상태가 아니다.

## 현재 Dataset과 과거 벤치 입력의 관계

- 현재 검수본은 [Dataset 안내](../../Dataset/README.md)와 [manifest](../../Dataset/manifest.csv)에 있다. 이 정리 시점에는 32편·451구간이며 개인 사람 검수본이다. 팀 consensus와 동일시하지 않는다.
- 최신 벤치의 **과거 실행 입력은 13편**이다. 현재 Dataset 32편으로 소급 교체하거나 과거 라벨 해시를 새 파일로 덮어쓰지 않는다.
- 과거 결과의 원본 경로가 이동했더라도 JSON/JSONL 영수증을 수정하지 않는다. [경로 별칭](../../tools/dataset/legacy_paths.json)과 [path_support](../../tools/dataset/path_support.py)가 읽을 때 연결한다.
- 초기 모델 참조·AI 초안과 후속 사람 검수본은 서로 다른 버전이다. 사람이 나중에 검수했더라도 과거 실행을 사람 정답으로 평가했다고 다시 표시하지 않는다.

## 다른 PC에서 읽기와 검증을 시작하는 방법

기존 작업을 저장한 뒤 저장소를 최신화한다. 로컬 수정이 없다면 `git pull --ff-only`로 받을 수 있다. 자료를 읽는 데 `restore-assets`, DB 복원, 전체 `git lfs pull`은 필요하지 않다.

PDF가 `version https://git-lfs.github.com/spec/v1`로 시작하는 작은 텍스트라면 아래처럼 필요한 PDF만 받는다. 이미 PDF가 내려와 있으면 생략한다.

```powershell
git lfs pull --include="experiments/boundary_detection/20261016_S15P31E109-31_weekend/output/pdf/s1_benchmark_illustrated_guide.pdf" --exclude=""
```

저장소 루트에서 결과 파일·현재 경로 연결을 점검하는 명령은 다음과 같다. 새 모델 호출은 하지 않는다.

```powershell
python tools/dataset/validate_experiments.py
python experiments/boundary_detection/20261016_S15P31E109-31_weekend/test_protocol.py
```

프로토콜 테스트에는 Python·NumPy가 필요하다. 별도의 전체 영상 다운로드는 필요하지 않으며 저장된 라벨과 경로를 확인한다. 일반 자료 열람에는 Python 설치도 필요하지 않다.

`run.py`, `embed.py`, `s2_probe.py`, `run_experiment.py`는 단순 열람용 명령이 아니다. 원본·모델·실행 환경이 필요하거나 유료 호출·결과 쓰기가 발생할 수 있다. 새 실행은 새 `runs/<run-id>/`와 입력·코드·라벨 해시를 고정해 과거 실행과 분리한다. 과거 실행을 검산하는 `validate_run.py`도 기존 `validation.json`을 기록하므로 원본 폴더에 그대로 실행해 영수증을 덮어쓰지 않는다.

## 다음 실험을 설계할 때 이어받을 내용

1. 현재 개인 사람 검수본에서 개발/평가 입력과 라벨 해시를 새로 고정한다. 과거 13편 실행은 비교 기록으로 보존한다.
2. 같은 최종 프레임 예산에서 균일을 기준선으로 유지하고, S1 경계 관측 기회와 S2 판독·최종 구간 성능을 따로 보고한다.
3. 합산값뿐 아니라 영상별 결과와 짧은 재료 투입·느린 상태 변화·실패 사례를 함께 확인한다.
4. 실행 시간·GPU 메모리·실제 모델/설정·유효/실패 요청·토큰을 기록한다. 미측정은 0으로 쓰지 않는다.
5. 새 보고서는 [팀 공통 보고서 양식](../templates/benchmark_report/README.md)을 사용한다. 예시 그림의 가상 수치는 실제 실험 결과와 구분한다.

검토 의견은 사용한 실험 ID, 예산, 참조 라벨 성격, 영상 ID와 함께 남기면 후속 비교에 바로 연결할 수 있다.
