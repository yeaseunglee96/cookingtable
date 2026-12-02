# 논문 기반 5방식과 차분 5방식의 동일 예산 경계 비교

Jira: S15P31E109-90 · 사용자 요청: 2026-10-20 · 실행: `runs/20261020_paper5_diff5_v1/`

고지혁의 원본 구현을 확보하지 못한 상태에서 사용자가 논문에서 방법을 가져와 비교하도록 지시했다. 따라서 이 실행은 **고지혁 벤치마크의 재현이 아닌 논문 기반 대체 비교**다. 사용자가 확정한 차분 5방식과 논문 기반 5설정을 비교한다. 5개의 서로 다른 논문을 재현했다는 뜻이 아니며 PELT-L2/RBF는 같은 검색 알고리즘에 다른 비용을 적용한 설정이다.

## 고정 범위

- 기존 `20261019_fixed_labels_v1`의 32편·451개 구간·419개 내부 경계를 보존한다. 같은 문구의 연속 분할도 합치지 않는다. 개인 사람 검수 라벨을 이 벤치의 정답으로 가정하며 팀 합의본으로 승격하지 않는다.
- 후보 상한은 영상 길이로 정한 `ceil(길이 × 분당 예산/60)`이며 분당 1/3/6/12개를 모두 평가한다. 기본 표는 **분당 6개·±1초**다. ±0.5초를 함께 보고하고 ±2/5초는 보조 진단으로만 둔다. 정답 개수·문구·경계 시각은 검출기에 전달하지 않는다.
- 입력 시각은 2fps 격자다. 모든 경계는 최대 일대일 매칭 후 총 절대 오차를 최소화한다. 독립 검증은 정렬된 시퀀스 DP로 같은 목적함수를 계산한다.
- 기존 차분 5방식은 저장된 후보 시각을 해시로 고정하여 **재평가**한다. 새로 특징을 추출해 다시 실행한 것으로 표시하지 않는다. 과거 합산 수치와 일치하는지 별도 검산한다.
- 논문 기반 5방식은 같은 `facebook/dinov2-base` revision `f9e44c814b77203eaa57a6bdbbd535f21ede1415`의 정규화 patch-mean 특징을 공유한다. 기존 13편 캐시를 원본·캐시 해시로 검증해 재사용하고 19편은 동일 가중치·pooling으로 CPU 추출한다. 과거/현재 라이브러리 버전 차이는 `feature_protocol.json`에 남긴다. 특징 표현의 효과와 분할 알고리즘의 효과를 완전히 분리한 요인 실험은 아니다.
- 새 생성형 API 호출·모델 학습은 없다. 유료 API 0회와 로컬 DINO 추론량을 구분한다. 원본 영상 작업 파일은 LFS 포인터 상태를 유지하고 다운로드한 원본 객체를 읽는다.

## 정확한 10개 설정

| ID | 입력 표현 | 경계 선택 | 원문과 다른 부분 |
|---|---|---|---|
| gray_adjacent | 흑백 인접 차분 | 점수 순위·1초 NMS | 기존 실행 재평가 |
| hsv_full | 전체 화면 HSV 히스토그램 | 점수 순위·1초 NMS | 기존 실행 재평가 |
| hsv_center_proxy | 중앙 타원 HSV 히스토그램 | 점수 순위·1초 NMS | 자동 팬 검출·추적 아님 |
| lab_tw5 | 전체 화면 Lab 통계 | 전후 각 5초 평균 차이·1초 NMS | **특징 창 5초와 매칭 오차 ±1초는 별개** |
| hsv_tw5 | 전체 화면 HSV 히스토그램 | 전후 각 5초 비교·1초 NMS | 기존 실행 재평가 |
| dino_foote_novelty | 정규화 DINO patch-mean | Gaussian checkerboard 자기유사도 novelty·1초 NMS | Foote의 오디오 방법을 영상 특징에 적용. Gaussian 폭·전후 5초·예산 순위 선택은 이번 설정. 처음/끝 5초는 완전 문맥이 없어 0점 |
| dino_kts_linear | 같은 DINO | 선형 커널 구간 내 산포의 고정 개수 동적 계획법 | Potapov의 KTS 핵심 목적함수. 원문의 Fisher 특징·BIC 자동 개수 선택·SVM 요약은 사용하지 않음. 개수는 영상 길이 예산 |
| dino_bottomup_l2 | 같은 DINO | 인접 구간의 L2 산포 증가가 작은 순으로 병합 | Keogh의 Bottom-up 계열을 ruptures의 구간 상수 L2 비용으로 적용. 원문의 PLR·SWAB 전체 재현 아님 |
| dino_pelt_l2_budget | 같은 DINO | PELT·구간 평균 L2 비용 | 정답 없이 벌점 탐색으로 예산 상한 충족. 고정 개수 DP와 다르며 개수 점프 시 부족분 유지 |
| dino_pelt_rbf_budget | 같은 DINO | PELT·RBF 커널 구간 산포 | 같은 벌점 정책. RBF gamma는 특징 거리 중앙값 규칙 |

KTS·PELT는 `ruptures.KernelCPD`의 고정 개수 DP와 벌점 PELT 경로를 각각 호출한다. 설치된 소스에서 경로를 확인했고 작은 전분할 탐색으로 목적함수를 검산했다. Bottom-up은 `ruptures.BottomUp(model='l2', min_size=2, jump=1)`이다. 모든 최소 구간은 1초다. 실제 후보 수가 적은 경우 같은 실제 개수의 HSV·균일 기준선을 추가하며 부족분을 균일 후보로 채우지 않는다.

설치된 ruptures 1.1.10의 native Gaussian 경로는 `exp(-clip(float32(gamma * squared_distance), 0.01, 100))`을 대각선에도 적용한다. Python `CostRbf` 클래스의 대각선 1과 다르므로 이를 같은 비용이라고 가정해 검증하지 않는다. `audit_optimizers.py`는 실제 native 커널의 Gram 행렬을 독립 재구성하고 가지치기 없는 DP로 KTS 고정 개수 128개·PELT 선택 벌점 256개의 목적함수를 대조한다. 패키지의 native 라이브러리·C 소스 해시도 남긴다. 이는 이번 실행의 수치 구현이며 수학적으로 변형 없는 RBF 원식이라고 부르지 않는다.

## 출처

확인 범위는 KTS 원문 §3.1·Algorithm 1, PELT 원문 §2–3·Algorithm 2, Keogh 원문 §2.3, DINOv2 특징/공개 모델 정보 및 연결한 구현 문서다. Foote 원문은 검색에 노출된 원문 텍스트와 MSAF의 Gaussian checkerboard 구현을 확인했으며 원문 PDF 전체 직접 열람·오디오 실험 재현을 완료한 것으로 표시하지 않는다. KTS의 HAL PDF는 접근 제한이 있어 동일 원문의 [PDF 사본](https://scispace.com/pdf/category-specific-video-summarization-1b12h05j4f.pdf)에서 알고리즘 절을 확인했다.

- Potapov, Douze, Harchaoui, Schmid (ECCV 2014), **Category-specific Video Summarization**, §3.1: [저자 프로젝트·코드](https://thoth.inrialpes.fr/people/potapov/med_summaries.html), [원문](https://hal.inria.fr/hal-01022967). 구간 커널 산포 목적함수를 사용하며 요약 파이프라인 전체를 재현하지 않는다.
- Foote (ICME 2000), **Automatic Audio Segmentation Using a Measure of Audio Novelty**: [DOI](https://doi.org/10.1109/ICME.2000.869637), [MSAF 구현의 Gaussian checkerboard](https://github.com/urinieto/msaf/blob/main/msaf/algorithms/foote/segmenter.py). 논문·구현의 자기유사도 개념을 확인하고 독립 작성했다. 오디오 특징·후처리·기본 Gaussian 폭은 그대로 복사하지 않았다.
- Keogh, Chu, Hart, Pazzani (ICDM 2001), **An Online Algorithm for Segmenting Time Series**, §2.3: [저자 원문](https://www.cs.ucr.edu/~eamonn/icdm-01.pdf), [Bottom-up 구현 문서](https://centre-borelli.github.io/ruptures-docs/user-guide/detection/bottomup/).
- Killick, Fearnhead, Eckley (JASA 2012), **Optimal Detection of Changepoints With a Linear Computational Cost**, §3·Algorithm 2: [원문](https://arxiv.org/html/1101.1438v3), [PELT 문서](https://centre-borelli.github.io/ruptures-docs/user-guide/detection/pelt/).
- [KernelCPD 구현](https://centre-borelli.github.io/ruptures-docs/code-reference/detection/kernelcpd-reference/), [L2 비용](https://centre-borelli.github.io/ruptures-docs/user-guide/costs/costl2/), [RBF 비용](https://centre-borelli.github.io/ruptures-docs/user-guide/costs/costrbf/).
- Oquab et al. (2023), **DINOv2: Learning Robust Visual Features without Supervision**: [원문](https://arxiv.org/html/2304.07193v1). 공개 가중치를 고정하여 사용하며 이번 조리 경계를 학습하지 않는다.

## 실행·산출물

```powershell
python -m unittest discover -s experiments/boundary_detection/20261020_S15P31E109-90_paper_top10 -p test_methods.py -v
python experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/prepare.py --run-id <새ID>
python experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/extract.py --run-id <새ID>
python experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/run.py --run-id <새ID>
python experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/validate.py --run-id <새ID>
python experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/audit_optimizers.py --run-id <새ID>
python experiments/boundary_detection/20261020_S15P31E109-90_paper_top10/report.py --run-id <새ID>
```

`prepare.py`는 새 폴더만 생성한다. 특징·검출 단계는 각자의 별도 프로토콜에 실행 파일·설정 해시를 작업 전에 기록한다. 초기 준비 프로토콜의 코드 목록을 이후 검출 코드의 고정 버전으로 소급하지 않는다. 실패한 실행을 덮어쓰지 않는다. 이 실행의 코드는 로컬 작성이며 커밋·원격 공유를 수행했다고 주장하지 않는다.

`report.md`, `aggregate_scores.csv`, `per_video_scores.csv`, `predictions.json`, `boundary_events_primary.csv`가 결과다. `same_count_controls.csv`는 실제 출력 개수를 맞춘 보조 비교다. `hypothetical_context_coverage.csv`는 후보 ±1/3/5초 문맥의 겹침을 제거한 시간 점유율이며 실제 LLM 입력량·토큰·정확도·비용 절감이 아니다. `comparison.html`은 영상·예산·허용 오차별 10개 방법의 시각 비교다.

현재 코호트는 기존 개발에서 노출됐다. 원 논문 점수 재현·독립 최종 평가·행동 의미 인식·로봇 작업 성공·전체 영상 LLM 대비 우월성은 주장하지 않는다. ±5초의 높은 점수만으로 채택하지 않는다.
