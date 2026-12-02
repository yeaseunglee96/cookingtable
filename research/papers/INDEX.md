# 논문·모델 조사 대장

같은 논문과 모델을 다시 조사하지 않으려고 만든 목록입니다. 새 조사를 시작하기 전에 이 파일에서 arXiv 번호나 모델 이름을 먼저 검색하고, 이미 있으면 그 항목의 판단과 근거부터 읽습니다.

## 쓰는 법

- 한 항목은 한 줄입니다. 다시 볼 일이 생기면 새 줄을 만들지 않고 그 줄의 판단을 고칩니다.
- **판단**은 세 가지 중 하나입니다.
  - **시험함:** 우리 자료로 실제로 돌려 본 적이 있습니다.
  - **후보:** 아직 돌리지 않았지만, 조건이 맞으면 시험합니다.
  - **제외:** 지금은 시험하지 않습니다. 이유를 같이 적습니다.
- **읽은 범위**는 초록, 본문 일부(도구가 긴 본문을 잘라 일부는 요약으로만 확인), 공식 페이지, 선택 절로 구분합니다.
- 근거의 "1차 문서"는 `소형모델_특수목적_이식_사례10_20261108.md`, "2차 문서"는 `소형모델_개선_조사_2차_20261108.md`, "설계 문서"는 `실험설계_고도화_20261108.md`입니다. 세 문서는 작업 공간의 `design_proposals/`에 있고 팀 저장소에는 들어 있지 않습니다.
- 논문의 수치와 우리 실측은 근거 문서에서 구분합니다. 이 대장에는 판단의 이유만 짧게 적습니다.

## 경계 검출·행동 분할·프레임 선별

| 이름 | 연도 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| Timestamp Supervision (Li 외) | 2021 | [arXiv 2103.06669](https://arxiv.org/abs/2103.06669) | 논문 | 미기록 | 검토 문서 참조 | 후보 | 약한 라벨 학습의 참고 자료. 사람 라벨을 새로 만들지 않는 규칙 안에서만 적용 가능 | [review](2021_li_timestamp_supervision/review.md), S15P31E109-97 |
| UBoCo | 2022 | [arXiv 2111.14799](https://arxiv.org/abs/2111.14799) | 논문 | 2026-10-26 이전 | 선택 절 | 후보 | 재귀 유사도 파서는 S1 보충 연구로만 제안. 운영 채택 보류 | [review](2022_uboco/review.md), S15P31E109-193 |
| EfficientGEBD | 2024 | [arXiv 2407.12622](https://arxiv.org/abs/2407.12622) | 논문 | 2026-10-20 | 선택 절 | 후보 | soft target과 시간 특징은 우선 검증. 압축 영역 모델 전환은 후순위 | [review](2024_efficientgebd/review.md), [압축 검토](efficient_gebd_compressed/review.md), S15P31E109-101·193 |
| GEBD 벤치마크와 주석 불확실성 (Shou 외) | 2021 | [arXiv 2101.10511](https://arxiv.org/abs/2101.10511) | 논문 | 2026-10-20 | 검토 문서 참조 | 제외 | 주석 원칙과 평가 축의 참고 자료. 재현 대상 아님 | [review](gebd_annotation_uncertainty/review.md), S15P31E109-101 |
| DiffGEBD | 2025 | [arXiv 2508.12084](https://arxiv.org/abs/2508.12084) | 논문 | 2026-10-20 | 검토 문서 참조 | 제외 | 반복 샘플링 비용이 소형·저지연 서비스에 맞지 않음. 모델 교체 보류 | [review](gebd_diffusion_2025/review.md), S15P31E109-101 |
| Rethinking Video Summary Evaluation | 2019 | [arXiv 1903.11328](https://arxiv.org/abs/1903.11328) | 논문 | 2026-10-20 | 검토 문서 참조 | 제외 | 평가 편향 감사 원칙만 적용. 새 지표는 채택하지 않음 | [review](rethinking_video_summary_evaluation/review.md), S15P31E109-101 |
| IG-VLM | 2024 | [arXiv 2403.18406](https://arxiv.org/abs/2403.18406) | 논문 | 미기록 | 검토 문서 참조 | 시험함 | 격자 입력은 우리 판독에서 넓은 화면·1인칭 영상에 실패한 기록이 있음 | [review](2024_kim_ig_vlm/review.md), S15P31E109-97 |
| VideoAgent | 2024 | [arXiv 2403.10517](https://arxiv.org/abs/2403.10517) | 논문 | 미기록 | 검토 문서 참조 | 후보 | S2 적응형 선별의 참고 자료 | [review](2024_wang_videoagent/review.md), S15P31E109-97 |
| BOLT | 2025 | [arXiv 2503.21483](https://arxiv.org/abs/2503.21483) | 논문 | 미기록 | 검토 문서 참조 | 후보 | S2 프레임 선별의 참고 자료 | [review](2025_liu_bolt/review.md), S15P31E109-97 |
| AKS | 2025 | [arXiv 2502.21271](https://arxiv.org/abs/2502.21271) | 논문 | 미기록 | 검토 문서 참조 | 후보 | 판단 후 분할이 우리 적응형 이분 탐색과 같은 모양 | [review](2025_tang_aks/review.md), S15P31E109-97 |
| VideoTree | 2024 | [arXiv 2405.19209](https://arxiv.org/abs/2405.19209) | 논문 | 미기록 | 검토 문서 참조 | 후보 | S2 프레임 선별의 참고 자료 | [review](2025_wang_videotree/review.md), S15P31E109-97 |
| FV-Action | 2026 | [arXiv 2608.08315](https://arxiv.org/abs/2608.08315) | 논문 | 미기록 | 검토 문서 참조 | 후보 | 학습 없는 시간 구간 찾기. 동료 심사 전 v1 | [review](2026_huang_fv_action/review.md), S15P31E109-97 |
| STITCH | 2026 | [arXiv 2608.27929](https://arxiv.org/abs/2608.27929) | 논문 | 2026-11-09 | 본문 일부 | 제외 | 고정 영상 인코더에 변화점 검출을 쓰는 방식으로 EG2 + KTS와 같은 계열. Task 504에서 Luna 결합 뒤 이득이 없었음 | S15P31E109-505 |
| ZeProM | 2026 | [arXiv 2606.21579](https://arxiv.org/abs/2606.21579) | 논문 | 2026-11-09 | 본문 일부 | 후보 | VLM만으로 절차 오류·행동 분할. Qwen3.5-35B-A3B로 EgoPER 편집 80.1·CaptainCook4D 69.6. 단계 판단의 직접 근거 | 단계 판단 후보 문서 |
| Efficient Video Sampling | 2025 | [arXiv 2510.14624](https://arxiv.org/abs/2510.14624) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 중복 토큰 제거로 호스팅 VLM 속도 개선. 지금은 처리 능력이 병목이 아님 | S15P31E109-505 |
| XComp | 2026 | [arXiv 2604.14149](https://arxiv.org/abs/2604.14149) | 논문 | 2026-11-09 | 검색 요약 | 제외 | 장면을 토큰 하나로 압축하는 긴 영상 질의응답용. 대상 이름 약점과 반대 방향 | S15P31E109-505 |
| Less is More (적응형 프레임 가지치기) | 2025 | [arXiv 2508.03337](https://arxiv.org/abs/2508.03337) | 논문 | 2026-11-09 | 검색 요약 | 제외 | 질의응답용 선별. 우리는 1초 간격 판독을 줄일 때 점수가 떨어졌음 | S15P31E109-376 |
| Kernel 변화점 모델 선택 (Arlot 외) | 2012 | [arXiv 1202.3878](https://arxiv.org/abs/1202.3878) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 변화점 수를 벌점으로 정하는 근거. 영상별 경계 수 시험에 사용 | S15P31E109-505 |
| KTS 재검토 (Afham 외) | 2023 | [arXiv 2309.11569](https://arxiv.org/abs/2309.11569) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 영상별 구간 수를 벌점으로 정하는 KTS 사용례 | S15P31E109-505 |
| ASRF | 2020 | [arXiv 2007.06866](https://arxiv.org/abs/2007.06866) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 경계로 과분할을 줄인 근거. 지도 학습 모델 기준이라 후처리 발상만 참고 | S15P31E109-505 |
| ASOT | 2024 | [arXiv 2404.01518](https://arxiv.org/abs/2404.01518) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 후처리로 MS-TCN++ F1@10 80.1→84.4 보고(50Salads). 우리 라벨 시계열에 적용 가능성 미확인 | S15P31E109-505 |
| 유사도 기반 행동 분할 후처리 | 2025 | [arXiv 2502.10713](https://arxiv.org/abs/2502.10713) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 구간 평활화와 경계 보정을 후처리로 적용. 경계 보정의 기여는 작다고 보고 | S15P31E109-505 |
| 경계 지도와 구간 규제 | 2026 | [arXiv 2604.01859](https://arxiv.org/abs/2604.01859) | 논문 | 2026-11-09 | 검색 요약 | 제외 | 학습 손실이라 기존 출력 후처리에 쓸 수 없음 | S15P31E109-505 |
| 에너지 기반 약지도 행동 분할 | 2019 | [arXiv 1909.13155](https://arxiv.org/abs/1909.13155) | 논문 | 2026-11-09 | 검색 요약 | 제외 | 행동 수를 함께 추론하지만 순서 정답을 학습에 사용. 라벨 변화율 규칙과 비교할 자료 아님 | S15P31E109-505 |
| Ego-Only | 2023 | [arXiv 2301.01380](https://arxiv.org/abs/2301.01380) | 논문 | 2026-11-09 | 검색 요약 | 제외 | EK100 배경 오류 분석의 참고 자료 | S15P31E109-505 |

## 대상 이름 인식

| 이름 | 연도 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| EgoNCE++ (EgoHOIBench) | 2024 | [arXiv 2405.17719](https://arxiv.org/abs/2405.17719) | 논문 | 2026-11-09 | 본문 일부 | 제외 | 하드 네거티브가 동사는 크게 올리지만 명사는 1점 안팎. 501 a2 무효 결과와 같은 방향 | S15P31E109-505 |
| Dexterous Focus (손 중심 크롭, Chavis 외) | 2025 | [arXiv 2506.00827](https://arxiv.org/abs/2506.00827) | 논문 | 2026-11-09 | 조사 논문의 인용만 | 후보 | 손 크롭이 단계 인식을 올렸다는 인용. 우리 손 검출기는 확실한 동작 초의 38%만 찾아 대안 필요 | S15P31E109-374·505 |
| AwaRes | 2026 | [arXiv 2603.16932](https://arxiv.org/abs/2603.16932) | 논문 | 2026-11-09 | 본문 일부 | 후보 | 저해상도로 본 뒤 필요한 영역만 고해상도로 읽음. 학습과 KV 캐시가 필요해 2B 호스팅 때만 해당. Luna API에는 발상만 적용 | S15P31E109-505 |
| CropVLM | 2026 | [CVPR 2026 워크숍](https://openaccess.thecvf.com/content/CVPR2026W/GRAIL-V/papers/Carvalho_CropVLM_Learning_to_Zoom_for_Fine-Grained_Vision-Language_Perception_CVPRW_2026_paper.pdf) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 외부 크롭 정책이라 API 모델에도 적용 가능. 원문 접근 실패로 수치 미확인 | S15P31E109-505 |
| Dragonfly | 2024 | [arXiv 2406.00977](https://arxiv.org/abs/2406.00977) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 다중 해상도 입력의 근거. 수치 미확인 | S15P31E109-505 |
| Zoom Consistency | 2026 | [arXiv 2604.15376](https://arxiv.org/abs/2604.15376) | 논문 | 2026-11-09 | 본문 | 제외 | GUI 요소 찾기 전용이고 신호가 약함(AUC 약 0.6) | S15P31E109-505 |
| 1인칭 VLM 조사 논문 (Zamani 외) | 2026 | [arXiv 2608.18671](https://arxiv.org/abs/2608.18671) | 조사 논문 | 2026-11-09 | 본문 일부 | 제외 | 참고 문헌 출발점. 시험 대상 아님 | S15P31E109-505 |
| 객체·VLM 어포던스 행동 인식 (Boix-Aldeguer 외) | 2026 | [arXiv 2611.07673](https://arxiv.org/abs/2611.07673) | 논문 | 2026-11-09 | 본문 일부 | 제외 | MECCANO에서 VLM 추가 이득 Top-1 +0.84. 물체 이름은 검출기가 정함 | S15P31E109-505 |

## 사람 주석 천장·레시피 단계 품질

| 이름 | 연도 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| EPIC-KITCHENS-100 | 2020 | [arXiv 2006.13256](https://arxiv.org/abs/2006.13256) | 데이터 논문 | 사용 중 | 본문 일부 | 시험함 | 평가 정답. 구간당 작업자 5명이지만 경계 일치 수치는 공개되지 않음. 겹치는 구간 28.1% | S15P31E109-505 |
| Know-Show | 2025 | [arXiv 2512.05513](https://arxiv.org/abs/2512.05513) | 벤치마크 | 2026-11-09 | 검색 요약 | 제외 | 사람끼리 시작 0.4초·끝 0.7초 차이라는 참고값만 사용 | S15P31E109-505 |
| HD-EPIC | 2025 | [arXiv 2502.04144](https://arxiv.org/abs/2502.04144) | 데이터 논문 | 2026-11-09 | 검색 요약 | 후보 | 다중 작업자 일치로 거른 주석. 새 다운로드가 필요해 평가 세트 확대 때만 검토 | S15P31E109-505 |
| YouCook2 | 2018 | [공식 페이지](http://youcook2.eecs.umich.edu/) | 데이터 | 2026-11-09 | 2차 인용만 | 후보 | 사람이 쓴 요리 단계 시간과 문장. 레시피 단계 평가의 공개 정답 후보. 접근 조건 미확인 | S15P31E109-505 |
| RecipeGen | 2025 | [arXiv 2506.06733](https://arxiv.org/abs/2506.06733) | 벤치마크 | 2026-11-09 | 본문 일부 | 제외 | 이미지·영상 생성 평가용. 판독 품질 측정에 맞지 않음 | S15P31E109-505 |
| R-CoV | 2026 | [arXiv 2604.20696](https://arxiv.org/abs/2604.20696) | 논문 | 2026-11-09 | 본문 일부 | 후보 | 물체 언급을 영역으로 재검증해 환각 감소. Qwen2.5-VL POPE F1 84.19→86.83. 단계 검증 패스의 근거 | S15P31E109-505 |
| Chain-of-Verification | 2023 | [arXiv 2309.11495](https://arxiv.org/abs/2309.11495) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 초안을 검증 질문으로 고치는 방식. 단계 검증 패스의 근거 | S15P31E109-505 |
| vLLM Model Runner V2 | 2026 | [블로그](https://vllm.ai/blog/2026-03-24-mrv2) | 서빙 엔진 | 2026-11-09 | 공식 블로그 | 후보 | 비동기 처리로 처리량 향상 보고(텍스트 모델). v0.18 기준 LoRA 미지원이라 어댑터 병합이 전제 | S15P31E109-505 |

## 평가 지표·단계 완료 판정

근거의 "지표 제안"은 작업 공간 `design_proposals/자동라벨_목적지표_제안_20261109.md`입니다.

| 이름 | 연도 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| CaptainCook4D | 2023 | [arXiv 2312.14556](https://arxiv.org/abs/2312.14556) | 데이터 | 2026-11-09 | 본문 일부 | 후보 | 단계 시작·끝과 온도·시간 오류가 있는 공개 정답. 단계 통과 판단의 주 자료 후보 | 지표 제안 |
| Post-Training VLMs for Mistake Detection | 2026 | [arXiv 2608.28406](https://arxiv.org/abs/2608.28406) | 논문 | 2026-11-09 | 본문 일부 | 후보 | CaptainCook4D로 만든 단계 판정 벤치마크와 GRPO 방식 | 지표 제안 |
| EgoPER | 2024 | 미기록 | 데이터 | 2026-11-09 | 2차 인용만 | 후보 | 요리 5종 오류 영상. CaptainCook4D의 보조 자료 후보 | 지표 제안 |
| VidOSC·HowToChange | 2023 | [arXiv 2312.11782](https://arxiv.org/abs/2312.11782) | 논문·데이터 | 2026-11-09 | 검색 요약 | 후보 | 상태 변화 위치 평가. 상태 변화 인식 지표 후보 | 지표 제안 |
| Look for the Change | 2022 | [arXiv 2203.11637](https://arxiv.org/abs/2203.11637) | 논문 | 2026-11-09 | 검색 요약 | 후보 | 설명 문장만으로 상태 변화 학습 | S15P31E109-505 |
| FailBench | 2026 | [arXiv 2609.03611](https://arxiv.org/abs/2609.03611) | 벤치마크 | 2026-11-09 | 본문 일부 | 후보 | 로봇 성공 판정. Qwen3-VL-2B 균형 정확도 0.53으로 소형 모델 약점 경고 | 지표 제안 |
| GVL | 2024 | [arXiv 2411.04549](https://arxiv.org/abs/2411.04549) | 논문 | 2026-11-09 | 본문 일부 | 후보 | 진행도와 시간 순서의 순위 상관(VOC). 정답 없는 건강 점검에 사용 | 지표 제안 |
| ProcVLM | 2026 | [arXiv 2605.08774](https://arxiv.org/abs/2605.08774) | 논문 | 2026-11-09 | 본문 일부 | 후보 | 단계 기반 진행도, VOC·MCC 사용 | 지표 제안 |
| Reliability without Validity | 2026 | [arXiv 2606.19544](https://arxiv.org/abs/2606.19544) | 논문 | 2026-11-09 | 본문 일부 | 후보 | LLM 판정기 검증 절차(κ·일관성·위치 편향) 채택 후보 | 지표 제안 |
| Rating Roulette | 2025 | [arXiv 2510.27106](https://arxiv.org/abs/2510.27106) | 논문 | 2026-11-09 | 검색 요약 | 후보 | LLM 판정기 실행 간 불안정. 온도 0이 사람 일치를 해칠 수 있다는 보고 | 지표 제안 |
| LLM 합의와 사람 판단의 차이 (Said·Villaneau) | 2026 | [ACL Anthology](https://aclanthology.org/2026.cas-1.11/) | 논문 | 2026-11-09 | 초록 | 제외 | Dawid-Skene 추정 90.7% 대 사람 기준 71.0%. LLM 합의를 정확도로 쓰지 않는 근거로 보관 | 지표 제안 |
| Calibrate, Don't Curate | 2026 | [arXiv 2605.09702](https://arxiv.org/abs/2605.09702) | 논문 | 2026-11-09 | 본문 일부 | 후보 | 공개 사람 정답 소량으로 판정기 보정 | 지표 제안 |

## 소형 모델 특수 목적 학습

| 이름 | 연도 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| LLaVAction | 2025 | [arXiv 2503.18712](https://arxiv.org/abs/2503.18712) | 논문 | 2026-11-08 | 본문 일부 | 시험함 | 하드 네거티브를 언어 출력으로만 학습한 501 a2는 무효. 시각 인코더까지 학습할 때만 재시도 | 1차 문서 사례 1, 2차 문서 2절 |
| LaViLa | 2022 | [arXiv 2212.04501](https://arxiv.org/abs/2212.04501) | 논문 | 2026-11-08 | 본문 일부 | 제외 | 가짜 라벨의 양보다 교사 품질이 관건. 데이터 확대는 하위 순위 | 1차 문서 사례 2 |
| Distilling VLMs on Millions of Videos | 2024 | [arXiv 2401.06129](https://arxiv.org/abs/2401.06129) | 논문 | 2026-11-08 | 본문 일부 | 제외 | 가짜 캡션 1%에서 포화. 라벨 양 늘리기는 근거 약함 | 1차 문서 사례 3 |
| Time-R1 | 2025 | [arXiv 2503.13377](https://arxiv.org/abs/2503.13377) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 경계 보상 강화학습의 근거. 결합 상한이 작아 $3 이내 시범까지만 권함 | 1차 문서 사례 4, 2차 문서 10.4절 |
| VideoChat-R1 | 2025 | [arXiv 2504.06958](https://arxiv.org/abs/2504.06958) | 논문 | 2026-11-08 | 본문 일부 | 후보 | Time-R1과 같음 | 1차 문서 사례 5, 2차 문서 10.4절 |
| LLaVA-Hound DPO | 2024 | [arXiv 2404.01258](https://arxiv.org/abs/2404.01258) | 논문 | 2026-11-08 | 본문 일부 | 제외 | 정답을 선호 답으로 둔 단순 변형은 원문에서도 실패. 하위 순위 | 1차 문서 사례 6 |
| PaliGemma | 2024 | [arXiv 2407.07726](https://arxiv.org/abs/2407.07726) | 논문 | 2026-11-08 | 본문 일부 | 시험함 | 해상도 축은 501의 640px 시험과 일치. 개발 점수는 올랐지만 잠금 점수는 오르지 않음 | 1차 문서 사례 7, 2차 문서 2절 |
| Distilling Step-by-Step | 2023 | [arXiv 2305.02301](https://arxiv.org/abs/2305.02301) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 교사의 이유를 보조 출력으로 학습. Luna 추가 호출 비용 확인 필요 | 1차 문서 사례 8 |
| GKD | 2023 | [arXiv 2306.13649](https://arxiv.org/abs/2306.13649) | 논문 | 2026-11-08 | 본문 일부 | 제외 | Luna의 logit을 얻을 수 없음. 열린 교사를 쓸 때만 적용 가능 | 1차 문서 사례 9 |
| LoRA Learns Less and Forgets Less | 2024 | [arXiv 2405.09673](https://arxiv.org/abs/2405.09673) | 논문 | 2026-11-08 | 본문 일부 | 시험함 | r128 시험이 무효여서 어댑터 용량 가설 기각 | 1차 문서 사례 10, 2차 문서 2절 |
| Video-STaR | 2024 | [arXiv 2407.06189](https://arxiv.org/abs/2407.06189) | 논문 | 2026-11-08 | 본문 일부 | 제외 | 라벨 양·자기 학습은 우리 정체 기록과 맞지 않음. 보조 근거로만 사용 | 1차 문서 참고 항목 |
| Visual-RFT | 2025 | [arXiv 2503.01785](https://arxiv.org/abs/2503.01785) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 2B에서 세밀한 이름 구별을 강화학습이 개선한 직접 사례 | 2차 문서 사례 11 |
| EgoVLM | 2025 | [arXiv 2506.03097](https://arxiv.org/abs/2506.03097) | 논문 | 2026-11-08 | 본문 일부 | 제외 | 같은 자료에서 SFT와 강화학습이 동률인 반례로 보관 | 2차 문서 사례 12 |
| TinyLLaVA-Video-R1 | 2025 | [arXiv 2504.09641](https://arxiv.org/abs/2504.09641) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 강화학습 시범을 하면 KL 없음·오답 벌점 설정을 참고 | 2차 문서 사례 13, 10.4절 |
| SmolVLM | 2025 | [arXiv 2504.05299](https://arxiv.org/abs/2504.05299) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 640px 타일을 강하게 압축해 토큰 수를 448px 수준으로 맞추는 시험의 근거 | 2차 문서 사례 14 |
| Apollo | 2024 | [arXiv 2412.10360](https://arxiv.org/abs/2412.10360) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 장면당 토큰을 줄이고 장면 수를 늘리는 방향의 근거 | 2차 문서 사례 15 |
| VideoLLaMA3 | 2025 | [arXiv 2501.13106](https://arxiv.org/abs/2501.13106) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 비슷한 패치를 지워 고해상도 토큰을 줄이는 방법(DiffFP)의 근거 | 2차 문서 사례 16 |
| NVILA | 2024 | [arXiv 2412.04468](https://arxiv.org/abs/2412.04468) | 논문 | 2026-11-08 | 본문 일부 | 후보 | 언어 LoRA에 시각 LayerNorm 학습만 더하는 가장 싼 시각 쪽 조정 | 2차 문서 사례 17 |
| MEDit-Bench | 미기록 | 미기록 | 논문 | 2026-11-08 | 초록 수준 | 후보 | 컷 F1 보상 발상의 참고 자료. 본문 미확인 | 2차 문서 10.4절 |
| ARC-Chapter | 미기록 | 미기록 | 논문 | 2026-11-08 | 초록 수준 | 제외 | 경계 보상 강화학습이 SFT보다 F1 +0.8에 그친 반례로 보관. 본문 미확인 | 2차 문서 10.4절 |

## 모델

공개일·가격·라이선스와 우리 입력에 맞는지는 [2026-11-09 모델 점검표](model_check_20261109.md)에 있습니다.

| 이름 | 공개 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| Qwen3.5-2B | 2026-02 | [HF](https://huggingface.co/Qwen/Qwen3.5-2B) | 열린 가중치 VLM | 사용 중 | 공식 페이지 | 시험함 | 현재 앱 판독 후보. 학습본 EK100 잠금 약 0.60에서 정체 | S15P31E109-435·499·501·503 |
| Qwen3.5-27B | 2026-02 | [컬렉션](https://huggingface.co/collections/Qwen/qwen35) | 열린 가중치 VLM | 사용 중 | 공식 페이지 | 시험함 | EK100 사람 정답에서 S1보다 경계 이득 없음 | 2026-11-07 판독기 교체 기록 |
| Qwen3.5-4B·9B | 2026-02 | [4B](https://huggingface.co/Qwen/Qwen3.5-4B), [9B](https://huggingface.co/Qwen/Qwen3.5-9B) | 열린 가중치 VLM | 2026-11-09 | 공식 페이지 | 제외 | 27B도 경계 이득이 없어, 크기만 키워 +0.02를 기대할 근거 없음 | 점검표 |
| Qwen3.6-27B | 2026-04 | [HF](https://huggingface.co/Qwen/Qwen3.6-27B) | 열린 가중치 VLM | 2026-11-09 | 공식 페이지 | 후보 | 교사 후보. 같은 크기의 새 세대이지만 우리 과제의 이득 근거 없음 | 점검표 |
| Qwen3.8-27B | 2026-08 | [HF](https://huggingface.co/Qwen/Qwen3.8-27B) | 열린 가중치 VLM | 2026-11-09 | 공식 페이지 | 후보 | 27B 계열의 최신판. 시험한다면 이 모델 하나만 | 점검표 |
| Gemma 4 E2B·E4B | 2026-04(2차 출처) | [E2B](https://huggingface.co/google/gemma-4-E2B-it), [E4B](https://huggingface.co/google/gemma-4-E4B-it) | 열린 가중치 VLM | 2026-11-09 | 공식 페이지, 기술 보고서 일부 | 후보 | 소형 경쟁 후보. 영상 벤치마크가 공개되지 않아 효과 근거 없음 | 점검표 |
| PLM (Perception Language Model) | 2025-04 | [저장소](https://github.com/facebookresearch/perception_models) | 열린 가중치 VLM | 2026-11-09 | 저장소 README | 제외 | FAIR 연구용 라이선스로 표시되어 서비스 사용이 불확실 | 점검표 |
| Claude Sonnet 5.5 | 2026-09 | [문서](https://platform.claude.com/docs/en/about-claude/models/overview) | API | 사용 중 | 공식 페이지 | 시험함 | 앱 판독·요리 판별·묶기에 사용 중. 현재 최신 Sonnet | 점검표, D18·D19 |
| Claude Haiku 5.5 | 미기재 | [가격](https://platform.claude.com/docs/en/about-claude/pricing) | API | 2026-11-09 | 공식 페이지 | 후보 | Sonnet의 20분의 1 가격. 앱 판독 대체 시험 가치 있음 | 점검표 |
| GPT-6 Luna | 2026-09 | [문서](https://developers.openai.com/api/docs/models/gpt-6-luna) | API | 사용 중 | 공식 페이지 | 시험함 | 교사·경계 판독. 현재 Luna 등급의 유일한 모델 | 점검표, S15P31E109-503 |
| GPT-6.1 Terra·Sol | Terra 2026-10(2차 출처) | [Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol) | API | 2026-11-09 | 공식 페이지, 2차 벤치마크 | 시험함 | Terra로 120장 1초 판독: EK100 개발 +0.0285, 잠금 +0.0056(95% 구간 −0.0084~+0.0193). 판단 불가, Luna 유지. Sol은 미시험 | 점검표, S15P31E109-505 |
| Gemini 3.8 Flash | 2026-09 | [변경 기록](https://aistudio.google.com/docs/changelog) | API | 사용 중 | 공식 페이지 | 시험함 | 벤치마크 지정 모델. 최신 Flash | 점검표, AGENTS.md |
| EmbeddingGemma 2 | 미기재 | [문서](https://ai.google.dev/gemma/docs/embeddinggemma) | 임베딩 | 사용 중 | 공식 페이지 | 시험함 | S1 + Luna에 더해도 EK100 잠금 +0.0017(95% 구간 −0.0027~+0.0061). 경계 운영안 유지 | S15P31E109-504 README |
| CLIP ViT-B/16 | 2021 | [HF](https://huggingface.co/openai/clip-vit-base-patch16) | 임베딩 | 사용 중 | 공식 페이지 | 시험함 | S1 영상 특징 | S1 실험 기록 |
| SigLIP 2 | 2025-02 | [arXiv 2502.14786](https://arxiv.org/abs/2502.14786) | 임베딩 | 2026-11-09 | 초록·공식 페이지 | 제외 | Task 504에서 영상 특징 교체 효과가 Luna 결합 뒤 사라짐. Luna 없는 경로를 다시 열 때만 검토 | 점검표, S15P31E109-504 |
| Perception Encoder | 2025-04 | [저장소](https://github.com/facebookresearch/perception_models) | 임베딩 | 2026-11-09 | 저장소 README | 제외 | SigLIP 2와 같은 이유. Luna 없는 경로를 다시 열 때만 검토 | 점검표, S15P31E109-504 |
| DINOv3 | 2025-08 | 미기록 | 임베딩 | 2026-11-09 | 검색 결과만 | 후보 | 이미지끼리 비교에 강하다는 2차 출처만 확인. 라이선스 미확인 | 점검표 |
| Gemini Robotics ER 2 | 2026-07 | [문서](https://aistudio.google.com/docs/robotics-overview) | API | 2026-11-09 | 공식 페이지 | 후보 | 진행도·성공 판정을 공식 기능으로 명시. 공개 벤치 없음. 시험은 사용자 결정 | 단계 판단 후보 문서 |
| Cosmos-Reason2 (2B·8B·32B) | 2025-12 | [8B](https://huggingface.co/nvidia/Cosmos-Reason2-8B) | 열린 가중치 VLM | 2026-11-09 | 8B 공식 페이지 | 후보 | 물리 추론 특화. 카드는 Transformers만 명시 | 단계 판단 후보 문서 |
| Molmo2 (4B·8B) | 2025-12 | [arXiv 2601.10611](https://arxiv.org/abs/2601.10611), [8B](https://huggingface.co/allenai/Molmo2-8B) | 열린 가중치 VLM | 2026-11-09 | 공식 페이지, 본문 일부 | 후보 | 영상 특화, vLLM 사용법 있음. 학습 자료 일부 비상업 조건 확인 필요 | 단계 판단 후보 문서 |
| RoboReward (4B·8B) | 2026-01 | [arXiv 2601.00675](https://arxiv.org/abs/2601.00675) | 로봇 VLM | 2026-11-09 | 본문 일부 | 제외 | FailBench에서 8B 0.62로 범용 모델보다 낮음. 라이선스 미확인 | 단계 판단 후보 문서 |
| Hy-Embodied-VLM-1.0 | 2026 | 미기록 | 로봇 VLM | 2026-11-09 | FailBench 인용만 | 제외 | FailBench 0.61로 범용 모델보다 낮음 | 단계 판단 후보 문서 |
| Gemma-4-31B-it | 2026-04 | [HF](https://huggingface.co/google/gemma-4-31B-it) | 열린 가중치 VLM | 2026-11-09 | FailBench 인용 | 후보 | FailBench 0.75로 열린 가중치 최고(요약 확인) | 단계 판단 후보 문서 |
| Cosmos 3 | 2026-05 | [블로그](https://blogs.nvidia.com/blog/open-world-models-physical-ai/) | World model | 2026-11-09 | 검색 요약 | 제외 | 단계 판단을 평가한 자료 없음 | 단계 판단 후보 문서 |

## 서빙·학습 도구

| 이름 | 연도 | 원문 | 종류 | 처음 본 날 | 읽은 범위 | 판단 | 이유 | 근거 |
|---|---|---|---|---|---|---|---|---|
| vLLM 0.33 | 2026 | [릴리스](https://github.com/vllm-project/vllm/releases) | 서빙 엔진 | 사용 중 | 공식 페이지 | 시험함 | D26에서 PRO 4500 동시 16편 실패 0. 현재 최신 안정판 | D26 |
| vLLM 인코더 분리(EPD) | 2025 | [블로그](https://vllm.ai/blog/vllm-epd) | 서빙 기법 | 2026-11-09 | 검색 요약 | 제외 | 동시 수십 편 이상에서 이득. 지금 수요에서 결정을 바꾸지 않음 | 점검표 |
| TRL GRPOTrainer | 2026 | [문서](https://huggingface.co/docs/trl) | 학습 도구 | 2026-11-08 | 공식 문서 일부 | 후보 | 강화학습 시범용. Qwen3.5는 시험된 목록에 없음 | 2차 문서 10.4절 |
| ms-swift GRPO | 2026 | [이슈 9130](https://github.com/modelscope/ms-swift/issues/9130) | 학습 도구 | 2026-11-08 | 이슈 | 후보 | TRL이 실패할 때의 대안 | 2차 문서 10.4절 |
