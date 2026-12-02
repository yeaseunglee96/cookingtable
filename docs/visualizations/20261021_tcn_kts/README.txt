TCN과 KTS 방법·파이프라인 시각화
작성: 2026-10-21 / Jira S15P31E109-112

바로 보기
  tcn_vs_kts_pipeline.png : 2400×2180 최종 이미지, Pretendard 글꼴이 픽셀에 반영됨
  tcn_vs_kts_pipeline.svg : 확대·편집용 벡터 이미지, Pretendard Regular/Bold 내장
  preview.png            : 1200×1090 미리보기
  render.py              : 두 형식을 재생성하는 편집 가능한 Python 원본
  fonts/                 : 재생성용 Pretendard TTF/WOFF2 및 라이선스

전체 경로
C:\Users\SSAFY\Desktop\robotable_hj_workspace\S15P31E109\docs\visualizations\20261021_tcn_kts\tcn_vs_kts_pipeline.png
C:\Users\SSAFY\Desktop\robotable_hj_workspace\S15P31E109\docs\visualizations\20261021_tcn_kts\tcn_vs_kts_pipeline.svg

핵심 해석
1. Gemma는 특징 추출기이고, TCN과 KTS는 그 특징의 시간적 구조를 처리한다.
   따라서 'Gemma를 TCN으로 교체'가 아니라 'Gemma 특징 + TCN 검출기'다.
2. KTS는 커널로 시점 간 유사도를 계산하고 구간 내부 산포가 작아지는 분할을
   동적계획법으로 찾는다. 저장소 구현은 선형 커널 z_i·z_j, 고정 경계 개수 k,
   최소 구간 길이 3샘플이다. 표준 KTS의 자동 분할 개수 선택 변형과 구분했다.
   구간별 응집도 합을 최대화하는 구현은, 전체 diagonal 합이 고정일 때 구간
   내부 산포 합을 최소화하는 목적과 동등하다. 라벨로 경계 검출기를 학습하지
   않지만, 후보 개수와 최소 길이 같은 설정은 필요하다.
3. 이번 TCN 입력은 L2 정규화한 고정 임베딩과 절대 직전 차분의 결합이다.
   train만으로 표준화하고, 개별 reviewed:true 구간 내부 시작 경계 ±0.5초에
   target을 부여한다. weighted BCE로 학습하고 validation BCE로 checkpoint를
   선택한다. 추론에는 특징과 가중치를 사용하며 정답 라벨은 필요하지 않다.
4. TCN은 일반적인 시간축 합성곱 신경망 계열이다. Bai 등의 대표 TCN은 causal
   구성이지만 Task109는 symmetric padding을 사용하는 noncausal 변형이다.
   kernel=3, dilation=1/2/4의 잔차 3층으로 특징 문맥은 t-7…t+7이다.
   직전 차분 때문에 실제 입력 영상의 가장 먼 과거는 t-8이 된다.
   projection과 출력 1×1 합성곱은 시간 수용영역을 늘리지 않는다.
5. TCN 출력 logit을 sigmoid 점수로 바꾸고, 국소 peak 우선·나머지 점수순으로
   예산만큼 후보를 선택한다. 첫·마지막 sample은 BCE 및 후보에서 제외한다.
   이 후보는 후속 분석용 전이 제안이며 조리 동작 의미를 확정한 라벨은 아니다.
6. Task109는 Gemma/MobileNet 특징을 같은 비인과 TCN으로 비교한다.
   1fps·32편·4fold·2seed·400 업데이트를 맞췄지만 입력 차원과 projection
   파라미터 수, 원 인코더 입력조건은 다르다. 이 결과만으로 KTS/TCN 차이나
   특징 추출기만의 순수 인과효과를 단정할 수 없다. 기존 KTS·105 결과는
   별도 참고이며 동일 실험 결과로 섞지 않는다. 그림은 성능 비교표가 아니다.

정답과 범위
  Task109가 고정한 개인별 reviewed:true 32편/451구간/419내부경계 계약을 설명한다.
  라벨 원본과 체크박스를 읽거나 변경하여 데이터 범위를 확장하지 않았다.
  해당 32편은 개발에 노출된 자료이며 미접촉 독립 최종 평가가 아니다.
  heatmap은 개념도이며 실제 측정된 유사도나 경계를 표시하지 않는다.

실제 로컬 근거 (저장소 루트 기준)
  experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/README.md
  experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/config.yaml
  experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/run.py
    Head, load_inputs, 후보 선택 및 학습/평가 경로
  experiments/boundary_detection/20261020_s1bench_unified/s1bench/methods.py
    kts_boundaries, egemma_kts_1fps

원 논문 및 저자 프로젝트
  KTS: Potapov, Douze, Harchaoui, Schmid (ECCV 2014),
       Category-specific video summarization
       https://thoth.inrialpes.fr/people/potapov/med_summaries.html
       https://hal.inria.fr/hal-01022967
  TCN: Bai, Kolter, Koltun (2018),
       An Empirical Evaluation of Generic Convolutional and Recurrent Networks
       for Sequence Modeling
       https://arxiv.org/abs/1803.01271
  논문의 원 구성과 현재 저장소의 변형을 구분해 설명했다.

재생성 (Python + Pillow)
  python docs/visualizations/20261021_tcn_kts/render.py
  번들 fonts/를 우선 사용하므로 폴더 전체를 보존하면 재생성할 수 있다.

검증 및 조율
  PNG 직접 열어 한국어·수식·흐름·레이아웃의 잘림/겹침이 없는지 육안 확인.
  실제 코드/config와 kernel/dilation/수용영역/후처리 조건 대조.
  axMap: Task109 세션 mcp-24412의 경로 선점과 작업 확인 후, 20261021T005644Z
  쪽지로 구현 맥락 확인 요청. 문서 작성 시점까지 회신 없음; 코드로 독립 확인.
  이번 변경은 독립 docs/visualizations/20261021_tcn_kts 경로만 사용했다.
  라벨·실험 실행·모델 다운로드·유료 API·push·MR·게시 없음.
  최종 산출물은 로컬 미커밋·미공유 파일이며 원격 파일 URL을 만들지 않았다.
