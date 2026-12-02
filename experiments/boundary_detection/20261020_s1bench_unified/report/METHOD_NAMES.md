# S1 방법 이름 사전

s1bench의 모든 방법 ID에 읽기 쉬운 이름을 붙였다. 결과 파일, 캐시, 코드는 원래 ID를 그대로 쓰고 보고서와 그림에는 아래 이름을 쓴다. 기계 판독용 목록은 같은 폴더의 `method_catalog.csv`다. 두 파일은 Robotable `s1_methods/tools/write_method_catalog.py`로 함께 생성한다.

## 이름 규칙

`<특징> · <후보 선택 방식> (변형)`

- **특징**: 각 프레임을 무엇으로 바꾸는가(Gemma, CLIP, PMSC, Lab colour, HSV histogram, Frame diff, Optical flow 등).
- **후보 선택 방식**: 그 특징에서 후보 시각을 어떻게 고르는가(KTS, PELT, split tree, local similarity, peaks 등).
- **변형**: 같은 계열의 방법을 구분하는 데 필요한 것만 적는다(비용 함수, 창 길이, 프레임 속도, 고정 설정).

예산: 따로 표시하지 않으면 모든 방법은 분당 2·4·8개 예산에서 k = round(분당 개수 × 영상 길이(초) / 60)개 안팎의 후보를 낸다.

## 용어

| 용어 | 뜻 |
|---|---|
| Gemma | EmbeddingGemma-2 프레임 임베딩(768차원, 이미지 토큰 280) |
| CLIP | OpenAI CLIP ViT-B/32 이미지 임베딩 |
| KTS | Kernel Temporal Segmentation. 각 구간 안의 프레임이 서로 비슷하도록 정확히 k개 절단을 동적 계획법으로 찾는다 |
| PELT | Pruned Exact Linear Time 변화점 탐색. 벌점이 절단 개수를 정한다. 예산형은 영상마다 k개가 나오도록 벌점을 탐색한다 |
| L2 / RBF | 구간 비용. 단순 제곱 거리(L2) 또는 가우시안 커널(RBF, gamma 계수 0.5) |
| split tree(분할 트리) | 비용 감소가 가장 큰 시간 구간부터 둘로 나누는 탐욕적 분할(키트의 temporal tree) |
| local similarity(국소 유사도) | 한 지점의 같은 쪽 유사도에서 건너편 유사도를 뺀 값(UBoCo/DDM 착안), 3초·8초 창 |
| window change(창 변화) | 각 지점 바로 앞뒤 창의 평균 사이 거리 |
| VideoTree | robotable_videotree 계층 K-means. 잎 군집이 바뀌는 지점을 절단으로 쓴다 |
| TW-FINCH | 시간 가중 FINCH 군집화(저자 코드) |
| RTP | 유사도 행렬의 체커보드 신규성 피크에서 재귀적으로 나누는 방식 |
| PMSC | Persistent multivariate state change. 색·질감·에지·움직임 통계의 평균·분산 변화를 평활해 쓴다 |
| LBP | Local binary pattern 질감 히스토그램 |
| ABD / Foote | ABD와 Foote 신규성 논문에서 가져온 인접 변화·체커보드 대비 점수(적용판) |
| FlowGEBD | WACV 2024 광류 기반 경계 검출기의 논문 근접 독립 구현 |
| centre(중앙) | 화면 중앙 타원 영역. 팬을 대신하는 고정 영역이며 추적하지 않는다 |
| kit penalty / threshold / k= | portable-transition-tests 키트의 고정 설정. 키트의 조리 영상 1편에 맞춘 값이며 예산을 맞추지 않는다 |
| (cap) / (target) | 예산형이지만 k보다 적게(cap) 또는 조금 많게(target) 낼 수 있는 방법 |

## 특징 계열별 이름 (59개)

### 기준선·대조군 (2개)

영상 내용을 쓰지 않는 균일 간격과, 샘플링한 모든 초를 후보로 내는 대조군이다. 다른 방법을 비교하는 눈금 역할을 한다.

| 새 이름 | 기존 ID | 후보 선택 방식 | 입력 | 예산 | 출처 | 메모 |
|---|---|---|---|---|---|---|
| Uniform spacing | `uniform` | 균일 간격 | - | 분당 2/4/8개 | S1 아카이브 | 내용 기준선. 영상 내용을 쓰지 않는다 |
| Every second | `ptt_dense` | 모든 샘플 | 1fps | 전체 | portable-transition-tests 키트 | 재현율 상한. 내부의 모든 초 |

### 픽셀 움직임 (14개)

픽셀 수준의 변화를 본다. 프레임 차분, 광류, 움직임 급증이 여기에 속한다.

| 새 이름 | 기존 ID | 후보 선택 방식 | 입력 | 예산 | 출처 | 메모 |
|---|---|---|---|---|---|---|
| Frame diff · 4 fps | `frame_difference_4fps` | 신호 피크 선택 | 4fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 | 상위 4개 타일 변화 + onset 점수 |
| Frame diff · 1 fps | `frame_difference_1fps` | 신호 피크 선택 | 1fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 |  |
| Frame diff · 4 fps, 160 px | `frame_difference_4fps_160` | 신호 피크 선택 | 4fps, crop 160×160 축소 | 분당 2/4/8개 | S1 아카이브 | FlowGEBD와 같은 입력 |
| Frame diff · 6 fps, 160 px | `frame_difference_6fps_160` | 신호 피크 선택 | 6fps, crop 160×160 축소 | 분당 2/4/8개 | S1 아카이브 |  |
| Frame diff · 4 fps + refine | `frame_difference_4fps_refined` | 신호 피크 선택 | 4fps + 원본 fps 국소 구간 | 분당 2/4/8개 | S1 아카이브 | 원본 프레임에서 시각 보정 |
| Frame diff + colour shift · hybrid | `multiscale_hybrid_4fps` | 신호 피크 선택 | 4fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 | 빠른 변화:느린 변화 후보 3:1 할당 |
| Optical flow · 4 fps | `optical_flow_4fps` | 신호 피크 선택 | 4fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 | Farneback 광류 상위 타일 크기 |
| Gray · adjacent change (2 fps) | `e109_gray_adjacent` | 신호 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Centre motion · 5 s window change | `e109_feature_motion` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Centre motion · burst | `e109_entry_proxy` | 신호 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py | 최대값 필터를 거친 중앙 움직임(재료 투입 대리 지표) |
| Centre motion burst × state change | `e109_entry_x_persistence` | 신호 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| FlowGEBD · flow magnitude | `flowgebd_fn` | 신호 피크 선택 | 4fps, crop 160×160, 패치 41개 | 분당 2/4/8개 + 원본 후보 | S1 아카이브 | 논문 근접 독립 구현 |
| FlowGEBD · point-track loss | `flowgebd_pt` | 신호 피크 선택 | 4fps, crop 160×160, 패치 41개 | 분당 2/4/8개 + 원본 후보 | S1 아카이브 |  |
| FlowGEBD · combined | `flowgebd_ensemble` | 신호 피크 선택 | 4fps, crop 160×160, 패치 41개 | 분당 2/4/8개 + 원본 후보 | S1 아카이브 |  |

### 색·질감 통계 (17개)

직접 설계한 색·질감·에지 통계를 쓴다. 장효준 주말 벤치마크(run.py)의 순위 방법이며 2fps로 계산한다.

| 새 이름 | 기존 ID | 후보 선택 방식 | 입력 | 예산 | 출처 | 메모 |
|---|---|---|---|---|---|---|
| PMSC · 5 s | `e109_pmsc_full_w5` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py | Lab·LBP·에지·움직임 통계의 평균·분산 변화, 평활 |
| PMSC · 3 s | `e109_pmsc_full_w3` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| PMSC · 8 s | `e109_pmsc_full_w8` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| PMSC · 5 s, no smoothing | `e109_pmsc_full_no_persistence` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py | 지속성 평활 끔 |
| PMSC · colour only, 5 s | `e109_pmsc_color_w5` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py | Lab 통계만 사용 |
| Lab colour · 5 s window change | `e109_lab_tw5` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Lab colour · 5 s window change (centre) | `e109_lab_center_tw5` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py | e109_feature_color와 같은 계산 |
| Centre colour · 5 s window change | `e109_feature_color` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py | e109_lab_center_tw5와 같은 계산 |
| Centre texture (LBP) · 5 s window change | `e109_feature_texture` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Centre edges · 5 s window change | `e109_feature_shape` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Centre features · rank fusion | `e109_feature_fusion` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py | 색·질감·에지·움직임 순위 평균 |
| HSV histogram · 5 s window change | `e109_hsv_tw5` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py | 창 평균의 Bhattacharyya 거리 |
| HSV histogram · adjacent change | `e109_hsv_full` | 신호 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| HSV histogram · adjacent change (centre) | `e109_hsv_center_proxy` | 신호 피크 선택 | 2fps, 320px, 중앙 타원 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Lab colour · ABD-style adjacent change | `e109_abd_style_lab` | 신호 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py | 5초 평활, 인접 코사인 |
| Lab colour · Foote-style 5 s contrast | `e109_foote_style_lab` | 국소 변화 점수 + 피크 선택 | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 | 장효준 주말 run.py |  |
| Lab colour · PELT (penalty grid) | `e109_pelt_lab_fixed_grid` | 벌점 기반 분할(고정 설정) | 2fps, 320px, 전체 프레임 | 분당 2/4/8개 (상한) | 장효준 주말 run.py | 고정 벌점 4개의 합집합, k보다 적게 반환 |

### CLIP 임베딩 (4개)

조리 영역 crop을 CLIP ViT-B/32로 임베딩해 쓴다. 1fps.

| 새 이름 | 기존 ID | 후보 선택 방식 | 입력 | 예산 | 출처 | 메모 |
|---|---|---|---|---|---|---|
| CLIP · KTS | `clip_kts_1fps` | 최적 분할 | 1fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 | ViT-B/32, 아카이브 CLIP+KTS |
| CLIP · PELT (L2) | `clip_pelt_budget` | 최적 분할 | 1fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 | 아카이브 reproduce_pelt.py 규칙, 최소 3초 |
| CLIP · PELT (RBF) | `clip_rbf_pelt_budget` | 최적 분할 | 1fps, 조리 영역 crop | 분당 2/4/8개 | s1bench 신규 | CLIP 특징의 RBF 비용 |
| CLIP · local similarity | `clip_local_similarity_1fps` | 국소 변화 점수 + 피크 선택 | 1fps, 조리 영역 crop | 분당 2/4/8개 | S1 아카이브 | UBoCo/DDM 착안 대리 방법, 3초·8초 |

### Gemma 임베딩 (22개)

EmbeddingGemma-2 이미지 임베딩(이미지 토큰 상한 280)을 쓴다. 원본 해상도 전체 프레임, 1fps, FP32.

| 새 이름 | 기존 ID | 후보 선택 방식 | 입력 | 예산 | 출처 | 메모 |
|---|---|---|---|---|---|---|
| Gemma · KTS | `egemma_kts_1fps` | 최적 분할 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | s1bench 신규 | 커널 시간 분할, 정확히 k개 절단, 최소 3초 |
| Gemma · PELT (L2) | `ptt_l2_pelt_budget` | 최적 분할 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | s1bench 신규 | 키트 PELT 풀이기, k에 맞도록 벌점 탐색, 최소 2초 |
| Gemma · PELT (RBF) | `ptt_rbf_pelt_budget` | 최적 분할 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | s1bench 신규 | RBF 커널 비용(gamma 0.5), k에 맞도록 벌점 탐색 |
| Gemma · split tree (L2) | `ptt_l2_tree` | 탐욕적 분할 트리 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | portable-transition-tests 키트 | L2 비용 감소가 가장 큰 구간부터 이분할 |
| Gemma · split tree (RBF) | `ptt_rbf_tree` | 탐욕적 분할 트리 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | portable-transition-tests 키트 | RBF 비용 감소가 가장 큰 구간부터 이분할 |
| Gemma · split tree (K-means) | `ptt_kmeans_tree` | 탐욕적 분할 트리 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | portable-transition-tests 키트 | 노드마다 2-means 후 시간 절단으로 투영 |
| Gemma · local similarity | `egemma_local_similarity_1fps` | 국소 변화 점수 + 피크 선택 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | s1bench 신규 | 같은 쪽 유사도 − 건너편 유사도, 3초·8초 창 |
| Gemma · window change | `egemma_window_change_1fps` | 국소 변화 점수 + 피크 선택 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | robotable_videotree | 앞뒤 3초 평균의 코사인 거리 |
| Gemma · change peaks | `ptt_visual_peaks` | 국소 변화 점수 + 피크 선택 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | portable-transition-tests 키트 | 인접 L2 분할 이득의 피크 순위 |
| Gemma · VideoTree | `egemma_tree_1fps` | 군집화 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | robotable_videotree | 계층 K-means 잎이 바뀌는 지점, 샘플 중간점 시각 |
| Gemma · K-means grouping | `egemma_grouping_1fps` | 군집화 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 (상한) | robotable_videotree | 평면 군집 4개, k보다 적게 반환 |
| Gemma · K-means switches | `ptt_flat_kmeans_ranked` | 군집화 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 | portable-transition-tests 키트 | 군집 k+1개, 전환 지점을 분할 이득으로 순위화 |
| Gemma · TW-FINCH | `ptt_twfinch` | 군집화 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 분당 2/4/8개 (목표) | portable-transition-tests 키트 | 저자 코드, 목표 군집 k+1개, k를 넘을 수 있음 |
| Gemma · PELT (RBF, kit penalty) | `ptt_rbf_pelt` | 벌점 기반 분할(고정 설정) | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 벌점 0.75 (키트의 조리 영상 1편에 맞춘 값) |
| Gemma · PELT (L2, kit penalty) | `ptt_l2_pelt` | 벌점 기반 분할(고정 설정) | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 벌점 0.35 |
| Gemma · binary segmentation (kit penalty) | `ptt_binary_seg` | 벌점 기반 분할(고정 설정) | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 벌점 0.35 |
| Gemma · bottom-up segmentation (kit penalty) | `ptt_bottomup_seg` | 벌점 기반 분할(고정 설정) | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 벌점 0.35 |
| Gemma · graph change points (kit penalty) | `ptt_graph` | 그래프 변화점 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | g.SBS + ep-BIC 적용판, k-MST, 순열 999회 |
| Gemma · K-means (k=16) | `ptt_kmeans` | 군집화 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 영상 길이와 관계없는 고정 k |
| Gemma · time-weighted K-means (k=24) | `ptt_time_kmeans` | 군집화 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 시간 특징 가중치 2 |
| Gemma · RTP parsing (kit threshold) | `ptt_rtp` | 국소 변화 점수 + 피크 선택 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 체커보드 신규성 피크에서 재귀 분할 |
| Gemma · sliding window (kit threshold) | `ptt_sliding_window` | 국소 변화 점수 + 피크 선택 | 1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280 | 키트 고정값 | portable-transition-tests 키트 | 반경 5, 이득 임계값 0.5 |

## 기존 ID → 새 이름 (알파벳순)

| 기존 ID | 새 이름 |
|---|---|
| `clip_kts_1fps` | CLIP · KTS |
| `clip_local_similarity_1fps` | CLIP · local similarity |
| `clip_pelt_budget` | CLIP · PELT (L2) |
| `clip_rbf_pelt_budget` | CLIP · PELT (RBF) |
| `e109_abd_style_lab` | Lab colour · ABD-style adjacent change |
| `e109_entry_proxy` | Centre motion · burst |
| `e109_entry_x_persistence` | Centre motion burst × state change |
| `e109_feature_color` | Centre colour · 5 s window change |
| `e109_feature_fusion` | Centre features · rank fusion |
| `e109_feature_motion` | Centre motion · 5 s window change |
| `e109_feature_shape` | Centre edges · 5 s window change |
| `e109_feature_texture` | Centre texture (LBP) · 5 s window change |
| `e109_foote_style_lab` | Lab colour · Foote-style 5 s contrast |
| `e109_gray_adjacent` | Gray · adjacent change (2 fps) |
| `e109_hsv_center_proxy` | HSV histogram · adjacent change (centre) |
| `e109_hsv_full` | HSV histogram · adjacent change |
| `e109_hsv_tw5` | HSV histogram · 5 s window change |
| `e109_lab_center_tw5` | Lab colour · 5 s window change (centre) |
| `e109_lab_tw5` | Lab colour · 5 s window change |
| `e109_pelt_lab_fixed_grid` | Lab colour · PELT (penalty grid) |
| `e109_pmsc_color_w5` | PMSC · colour only, 5 s |
| `e109_pmsc_full_no_persistence` | PMSC · 5 s, no smoothing |
| `e109_pmsc_full_w3` | PMSC · 3 s |
| `e109_pmsc_full_w5` | PMSC · 5 s |
| `e109_pmsc_full_w8` | PMSC · 8 s |
| `egemma_grouping_1fps` | Gemma · K-means grouping |
| `egemma_kts_1fps` | Gemma · KTS |
| `egemma_local_similarity_1fps` | Gemma · local similarity |
| `egemma_tree_1fps` | Gemma · VideoTree |
| `egemma_window_change_1fps` | Gemma · window change |
| `flowgebd_ensemble` | FlowGEBD · combined |
| `flowgebd_fn` | FlowGEBD · flow magnitude |
| `flowgebd_pt` | FlowGEBD · point-track loss |
| `frame_difference_1fps` | Frame diff · 1 fps |
| `frame_difference_4fps` | Frame diff · 4 fps |
| `frame_difference_4fps_160` | Frame diff · 4 fps, 160 px |
| `frame_difference_4fps_refined` | Frame diff · 4 fps + refine |
| `frame_difference_6fps_160` | Frame diff · 6 fps, 160 px |
| `multiscale_hybrid_4fps` | Frame diff + colour shift · hybrid |
| `optical_flow_4fps` | Optical flow · 4 fps |
| `ptt_binary_seg` | Gemma · binary segmentation (kit penalty) |
| `ptt_bottomup_seg` | Gemma · bottom-up segmentation (kit penalty) |
| `ptt_dense` | Every second |
| `ptt_flat_kmeans_ranked` | Gemma · K-means switches |
| `ptt_graph` | Gemma · graph change points (kit penalty) |
| `ptt_kmeans` | Gemma · K-means (k=16) |
| `ptt_kmeans_tree` | Gemma · split tree (K-means) |
| `ptt_l2_pelt` | Gemma · PELT (L2, kit penalty) |
| `ptt_l2_pelt_budget` | Gemma · PELT (L2) |
| `ptt_l2_tree` | Gemma · split tree (L2) |
| `ptt_rbf_pelt` | Gemma · PELT (RBF, kit penalty) |
| `ptt_rbf_pelt_budget` | Gemma · PELT (RBF) |
| `ptt_rbf_tree` | Gemma · split tree (RBF) |
| `ptt_rtp` | Gemma · RTP parsing (kit threshold) |
| `ptt_sliding_window` | Gemma · sliding window (kit threshold) |
| `ptt_time_kmeans` | Gemma · time-weighted K-means (k=24) |
| `ptt_twfinch` | Gemma · TW-FINCH |
| `ptt_visual_peaks` | Gemma · change peaks |
| `uniform` | Uniform spacing |

## 참고

- `e109_lab_center_tw5`와 `e109_feature_color`는 같은 계산(중앙 타원 Lab 통계 15개의 5초 창 변화)이다. 후보가 항상 같으므로 비교할 때는 하나만 쓴다.
- ID 접두어: `egemma_`·`ptt_`는 Gemma 특징, `clip_`은 CLIP 특징을 쓴다. `e109_`는 장효준 run.py의 순위 결과를 s1bench 예산으로 가져온 것이다. 나머지는 S1 아카이브 방법이다.
