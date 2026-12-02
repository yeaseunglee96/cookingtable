/* 방법론별 설명과 도달 수준. 수치는 2026-11-09에 각 카드의 sources 파일에서 직접 대조해 옮겼다.
   손으로 옮긴 이유: 근거의 절반이 아직 master에 없는 실험 브랜치와 저장소 밖 local-data에 있어 build_data.py가 읽을 수 없다.
   서로 다른 데이터·정답·지표로 잰 값은 한 축에 놓지 않는다. 그래서 차트는 카드 안에만 있고 카드끼리의 순위는 만들지 않는다.
   파일에 없는 값은 lo/hi 또는 v를 비워 "측정 없음"으로 그린다. */
window.METHOD_CARDS = {
  groups: [
    { title: "단계가 끝났는지 판단", note: "영상을 보며 지금 다음 단계로 넘어가도 되는지 정합니다." },
    { title: "단계 경계 찾기", note: "영상 전체에서 동작이 바뀌는 시각을 찾습니다." },
  ],
  cards: [
    {
      id: "timetable", group: 0, name: "고정 시간표",
      plain: "영상을 보지 않습니다. 다른 참가자들이 그 단계에 걸린 시간을 받아, 단계가 시작되고 정해진 시간이 지나면 끝났다고 판단합니다.",
      headline: "어떤 규칙도 목표에 닿지 못했습니다", headsub: "가장 늦춘 95% 규칙도 끝나기 전에 넘어가는 비율이 11.6%로, 목표 10% 이하를 넘습니다.",
      pros: ["화면을 판단하는 모델과 GPU 비용이 없습니다.", "화면을 보는 방법이 이겨야 할 기준선이 됩니다."],
      cons: ["사람마다 걸리는 시간이 달라 빨리 넘기면 끝나기 전에 넘어가고, 늦추면 끝난 뒤 기다립니다.", "단계 시작 시각을 안다고 가정했습니다. 서비스에서는 이 시각도 추정해야 합니다.", "사람 머리에 단 카메라 영상이라 회사 설비의 값은 이 자료로 알 수 없습니다."],
      data: { target: "CaptainCook4D(사람이 레시피대로 요리한 공개 영상)", count: "녹화 384개, 참가자 8명, 단계 5,413개", truth: "사람이 표시한 단계 끝 시각. 「올바르게 끝남」이 아니라 「사람이 끝낸 시점」입니다." },
      criteria: "자기 자신을 뺀 다른 참가자의 소요 시간으로 시간표를 만들고, 평균·75%·90%·95% 분위수 네 규칙을 시험했습니다. 목표는 사전에 정한 조기 통과 10% 이하입니다.",
      score: [
        { name: "조기 통과율", meaning: "단계가 끝나기 전에 넘어간 단계의 비율입니다.", range: "0~100%, 낮을수록 좋음", chance: "해당 없음. 목표는 10% 이하" },
        { name: "끝난 뒤 대기", meaning: "제때 넘어간 단계에서 실제로 끝난 뒤 더 기다린 시간의 중앙값입니다.", range: "0초 이상, 짧을수록 좋음", chance: "해당 없음" },
      ],
      charts: [
        { title: "조기 통과율 (낮을수록 좋음)", min: 0, max: 50, ticks: [0, 10, 25, 50], unit: "%", refs: [{ at: 10, label: "목표 10% 이하" }], rows: [
          { label: "평균 시간", v: 41.2 }, { label: "75% 분위수", v: 29.3 }, { label: "90% 분위수", v: 16.7 }, { label: "95% 분위수", v: 11.6 } ] },
        { title: "끝난 뒤 대기 중앙값 (짧을수록 좋음)", min: 0, max: 40, ticks: [0, 20, 40], unit: "초", rows: [
          { label: "평균 시간", v: 12.5 }, { label: "75% 분위수", v: 17.5 }, { label: "90% 분위수", v: 26.8 }, { label: "95% 분위수", v: 34.8 } ] },
      ],
      ciNote: "이 표의 신뢰구간은 측정 없음입니다.",
      sources: [{ ref: "exp/S15P31E109-506-step-pass-baseline", path: "20261109_S15P31E109-506_step_pass_baseline/README.md" }],
    },
    {
      id: "vlm-runpod", group: 0, name: "영상 모델에게 끝났는지 묻기 (Runpod)",
      plain: "1초마다 뽑은 360p 사진 8장과 「이 단계를 끝냈는가」라는 지시문을 영상 이해 AI 모델에 줍니다. 모델이 답한 「예」의 확률이 두 번 연속 기준값을 넘으면 끝났다고 판단합니다. 추가 학습은 하지 않았습니다.",
      headline: "네 모델 모두 고정 시간표에 불합격", headsub: "시간표는 끝난 뒤 23.4초를 기다렸고, 모델은 모두 대기 중앙값이 상한 60초에 걸렸습니다.",
      pros: ["추가 학습이 필요 없습니다.", "화면을 보므로 사람마다 다른 속도를 원리상 따라갈 수 있습니다."],
      cons: ["이번 지시문과 입력으로는 끝난 뒤와 끝나기 전을 거의 구별하지 못했습니다.", "「단계 판단이 불가능하다」가 아니라 「이 지시문과 입력으로 학습 없이 묻는 방식이 안 된다」는 뜻입니다.", "사람 머리에 단 카메라 영상이라 회사 설비에 그대로 적용되지 않습니다."],
      data: { target: "CaptainCook4D 72편(요리 24종 × 3)", count: "단계 1,014개 중 오류 표시가 없는 656개. Gemma-4-31B만 그중 300개 표본", truth: "사람이 표시한 단계 끝 시각. 단계 시작 시각도 사람 주석에서 받았습니다." },
      criteria: "단계 시작 5초 뒤부터 끝난 뒤 60초까지 5초마다 묻습니다. 합격선은 같은 조기 통과율에서 대기 중앙값이 시간표보다 짧고, 그 차이의 95% 구간 상한이 0보다 작은 것입니다.",
      score: [
        { name: "AUROC", meaning: "끝난 뒤 시점 하나와 끝나기 전 시점 하나를 뽑았을 때, 끝난 뒤의 점수가 더 높을 확률입니다. 합격 지표가 아니라 결과를 본 뒤 원인을 살핀 진단값입니다.", range: "0~1, 높을수록 좋음", chance: "0.5가 찍기 수준. 0.5보다 낮으면 끝나기 전에 오히려 「예」를 더 답한 것입니다." },
        { name: "끝까지 통과 못 함", meaning: "끝난 뒤 60초가 지나도 끝났다고 판단하지 못한 단계의 비율입니다. 이때 대기는 60초로 계산합니다.", range: "0~100%, 낮을수록 좋음", chance: "해당 없음" },
      ],
      charts: [
        { title: "AUROC (높을수록 좋음)", min: 0.3, max: 0.7, ticks: [0.3, 0.5, 0.7], digits: 3, refs: [{ at: 0.5, label: "찍기 수준 0.5" }], rows: [
          { label: "Qwen3.5-2B", v: 0.436, ciMissing: true, note: "질의 13,870개" }, { label: "Qwen3.5-9B", v: 0.592, ciMissing: true, note: "질의 13,870개" }, { label: "Gemma 4 E4B", v: 0.423, ciMissing: true, note: "질의 13,870개" }, { label: "Gemma-4-31B", v: 0.473, ciMissing: true, note: "다른 표본, 질의 6,329개" } ] },
        { title: "끝까지 통과 못 한 단계 (낮을수록 좋음)", min: 0, max: 100, ticks: [0, 50, 100], unit: "%", rows: [
          { label: "Qwen3.5-2B", v: 71.8 }, { label: "Qwen3.5-9B", v: 56.6 }, { label: "Gemma 4 E4B", v: 72.8 }, { label: "Gemma-4-31B", v: 41.5, note: "다른 표본" } ] },
      ],
      ciNote: "Gemma-4-31B는 단계 300개 표본이라 다른 세 모델과 같은 줄에서 순위를 매기지 마세요.",
      sources: [{ ref: "exp/S15P31E109-506-step-pass-baseline", path: "20261109_S15P31E109-506_step_pass_baseline/README.md, runs/judge_auc.json" }],
    },
    {
      id: "vlm-local", group: 0, name: "Qwen3.5-2B 이 PC 소량 시험",
      plain: "위와 같은 질문을 이 PC의 GPU에서 소량으로 돌렸습니다. 기본 Qwen3.5-2B와, 다른 실험(동작 읽기)에서 학습한 어댑터 T4를 끼운 모델이 끝났는지 구별하는지와 메모리·속도를 확인합니다.",
      headline: "둘 다 찍기 수준을 넘지 못했습니다", headsub: "사진 8장 입력의 AUROC는 기본 0.441, T4 어댑터 0.314입니다. T4의 95% 구간 상한 0.409는 0.5보다 낮습니다.",
      pros: ["이 PC의 GPU에서 사진 16장까지 메모리 약 5GB로 돌았고, 8장이면 질의 1건에 1초 남짓 걸렸습니다.", "실패한 질의가 없었습니다."],
      cons: ["합격 판정용이 아니라 방향 확인용 소량 시험입니다.", "Runpod 시험(vLLM)과 추론 환경이 달라(이 PC는 transformers) 위 카드의 값과 같은 비교선에 놓으면 안 됩니다.", "T4는 이 질문을 위해 학습한 어댑터가 아닙니다."],
      data: { target: "CaptainCook4D 72편의 오류 없는 단계에서 무작위 추출", count: "단계 60개 × (끝나기 전 질의 1개 + 끝난 뒤 질의 1개) = 조건마다 질의 120개. 32장 조건은 24개", truth: "사람이 표시한 단계 끝 시각. 끝 전후 5초 안의 모호한 시점은 뺐습니다." },
      criteria: "같은 지시문으로 「예」 확률을 받아 AUROC를 냅니다. 95% 구간은 단계 단위로 다시 뽑기 1,000회입니다. 사전 합격선은 없습니다.",
      score: [{ name: "AUROC", meaning: "끝난 시점의 점수가 안 끝난 시점보다 높을 확률입니다.", range: "0~1, 높을수록 좋음", chance: "0.5가 찍기 수준" }],
      charts: [
        { title: "기본 Qwen3.5-2B의 AUROC", min: 0.2, max: 0.7, ticks: [0.2, 0.5, 0.7], digits: 3, refs: [{ at: 0.5, label: "찍기 수준 0.5" }], rows: [
          { label: "마지막 8장", v: 0.441, lo: 0.361, hi: 0.522 }, { label: "시작 4장+마지막 4장", v: 0.434, lo: 0.372, hi: 0.493 }, { label: "마지막 16장", v: 0.48, lo: 0.4, hi: 0.549 }, { label: "마지막 32장", v: 0.472, lo: 0.312, hi: 0.66, note: "질의 24개" } ] },
        { title: "T4 어댑터의 AUROC", min: 0.2, max: 0.7, ticks: [0.2, 0.5, 0.7], digits: 3, refs: [{ at: 0.5, label: "찍기 수준 0.5" }], rows: [
          { label: "마지막 8장", v: 0.314, lo: 0.22, hi: 0.409 }, { label: "시작 4장+마지막 4장", v: 0.39, lo: 0.321, hi: 0.45 }, { label: "마지막 16장", v: 0.394, lo: 0.302, hi: 0.468 }, { label: "마지막 32장", ciMissing: true } ] },
      ],
      sources: [{ ref: "저장소 밖 작업 폴더", path: "local-data/2b-local-trial/ base.jsonl, t4.jsonl, base32.jsonl, summ.py, trial.py" }],
    },
    {
      id: "embed-kts", group: 1, name: "영상 특징 + 자르기 알고리즘 (학습 없음)",
      plain: "1초마다 뽑은 사진을 숫자 묶음(특징)으로 바꾸고, 그 변화가 큰 곳을 자르기 알고리즘이 경계로 고릅니다. 기준인 Gemma · KTS는 Gemma 모델의 특징을 KTS(변화 지점을 찾는 통계 알고리즘)로 자릅니다.",
      headline: "Gemma · KTS가 이 시험의 기준입니다", headsub: "분당 경계 4개, ±3초에서 F1은 정답 A 0.586, 정답 B 0.656입니다. 균일 간격보다 높습니다.",
      pros: ["학습과 API 호출 없이 로컬에서 돕니다.", "새 후보를 잴 때 비교 기준으로 쓸 수 있습니다."],
      cons: ["영상 수가 적고(A 16편, B 13편) 두 정답 세트는 11편이 겹칩니다.", "둘 다 이전 실험에 노출된 개발 자료입니다.", "A는 개인 검수, B는 작성 절차가 기록되지 않은 시트로, 팀 합의 정답이 아닙니다."],
      data: { target: "회사 요리 영상", count: "정답 A: Dataset 16편. 정답 B: 회사 시트 13편(기준 방법 저장 범위)", truth: "A는 개인이 사람 검수한 라벨, B는 회사 정답 시트(사람 라벨, 절차 미기록)" },
      criteria: "방법마다 분당 경계 4개를 내게 하고, 정답 경계와 ±3초 안에서 하나씩 짝을 지어 채점합니다. 같은 개수를 일정 간격으로 찍은 균일 간격이 기준선입니다.",
      score: [{ name: "F1", meaning: "찍은 경계가 얼마나 맞았는지(정밀도)와 정답 경계를 얼마나 찾았는지(재현율)를 합친 점수입니다. 경계 위치만 보고 동작 이름은 보지 않습니다.", range: "0~1, 높을수록 좋음", chance: "고정값 없음. 이 시험의 균일 간격이 A 0.279, B 0.354" }],
      charts: [
        { title: "정답 A (Dataset 16편) F1", min: 0, max: 0.8, ticks: [0, 0.4, 0.8], digits: 3, refs: [{ at: 0.279, label: "균일 간격 0.279" }], rows: [
          { label: "Gemma · KTS", v: 0.586, ciMissing: true, note: "기준" }, { label: "PMSC 색·움직임", v: 0.517 }, { label: "CLIP 전체 · KTS", v: 0.507 }, { label: "배경차분", v: 0.503 }, { label: "YOLO 손", v: 0.386 } ] },
        { title: "정답 B (회사 시트 13편) F1", min: 0, max: 0.8, ticks: [0, 0.4, 0.8], digits: 3, refs: [{ at: 0.354, label: "균일 간격 0.354" }], rows: [
          { label: "Gemma · KTS", v: 0.656, ciMissing: true, note: "기준" }, { label: "PMSC 색·움직임", v: 0.656 }, { label: "CLIP 전체 · KTS", v: 0.609 }, { label: "배경차분", v: 0.609 }, { label: "YOLO 손", v: 0.442 } ] },
      ],
      ciNote: "개별 F1의 신뢰구간은 측정 없음입니다. 보고서에는 Gemma · KTS와의 차이 구간만 있습니다. A와 B는 정답이 달라 서로 비교하지 않습니다.",
      sources: [{ ref: "master", path: "experiments/boundary_detection/20261028_S15P31E109-301_s1_method_families/report/body.md" }],
    },
    {
      id: "encoder", group: 1, name: "논문의 영상 인코더로 바꾸기",
      plain: "위 방법에서 사진을 숫자로 바꾸는 부분을 최근 논문의 인코더(IVN, PE-Core 등)로 바꾸고, 자르는 방식은 그대로 둡니다. Gemma · KTS보다 나아지는지를 봅니다.",
      headline: "회사 시트에서만 IVN이 앞섰습니다", headsub: "IVN · 창 2초는 정답 B에서 +0.059로 구간이 0을 넘었지만, 정답 A에서는 차이가 확인되지 않았습니다.",
      pros: ["학습 없이 인코더만 바꿔 시험할 수 있습니다."],
      cons: ["인코더마다 입력 방식을 하나만 시험했습니다.", "영상 수가 적고 개발 노출 자료입니다.", "두 정답에서 결과가 엇갈려 하나를 고를 근거가 부족합니다."],
      data: { target: "회사 요리 영상", count: "정답 A 16편, 정답 B 13편(11편 겹침)", truth: "A는 개인 사람 검수, B는 회사 정답 시트(절차 미기록)" },
      criteria: "Gemma · KTS와의 F1 차이와 그 95% 구간을 봅니다. 구간 하한이 0보다 크면 앞선다고 읽습니다.",
      score: [{ name: "F1 차이", meaning: "후보 F1에서 Gemma · KTS F1을 뺀 값입니다. 0이면 같습니다.", range: "−1~+1, 클수록 좋음", chance: "0이 차이 없음" }],
      charts: [
        { title: "정답 A: Gemma · KTS와의 F1 차이", min: -0.1, max: 0.12, ticks: [-0.1, 0, 0.1], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }], rows: [
          { label: "IVN · 창 2초", v: 0.007, lo: -0.059, hi: 0.056 }, { label: "IVN · 창 3초", v: 0.017, lo: -0.033, hi: 0.058 }, { label: "PE-Core · 창 3초", v: 0.041, lo: -0.019, hi: 0.091 }, { label: "V-JEPA 2 · KTS", v: -0.041, lo: -0.09, hi: 0.004 } ] },
        { title: "정답 B: Gemma · KTS와의 F1 차이", min: -0.1, max: 0.12, ticks: [-0.1, 0, 0.1], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }], rows: [
          { label: "IVN · 창 2초", v: 0.059, lo: 0.014, hi: 0.096 }, { label: "IVN · 창 3초", v: 0.053, lo: 0.017, hi: 0.084 }, { label: "PE-Core · 창 3초", v: 0.009, lo: -0.039, hi: 0.047 }, { label: "V-JEPA 2 · KTS", v: 0.006, lo: -0.049, hi: 0.038 } ] },
      ],
      sources: [{ ref: "master", path: "experiments/boundary_detection/20261028_S15P31E109-302_s1_paper_encoders/report/body.md" }],
    },
    {
      id: "supervised", group: 1, name: "회사 정답으로 학습한 TCN",
      plain: "CLIP 사진 특징(초당 2장)과 움직임 특징(초당 4장)을 입력으로 받아, 시간 축을 훑는 신경망 TCN이 회사 정답 시트를 보고 경계를 학습합니다. 요리 단위로 나눠 학습에 안 쓴 요리에서 채점합니다.",
      headline: "목표 F1 0.9에 못 미쳤습니다", headsub: "±3초에서 0.800입니다. 설정을 바꿔도 0.78~0.80에서 멈췄습니다.",
      pros: ["API 호출 없이 로컬 GPU에서 돕니다.", "같은 시트에서 학습 없는 Gemma · KTS보다 약 0.10 높습니다."],
      cons: ["회사 시트 15편이 학습과 평가에 모두 쓰인 개발 자료입니다.", "남은 차이는 경계 찾기가 아니라 초 단위 동작 인식에 있다고 분석됐습니다."],
      data: { target: "회사 요리 영상 15편(5개 요리 × 3)", count: "경계 475개, 분당 약 6개", truth: "회사 제공 정답 시트(사람 라벨, 작성자·검수 절차 미기록)" },
      criteria: "요리 단위 5분할 교차 검증으로 재고, 정답과 하나씩 짝지어 채점합니다. 목표는 F1 0.9입니다.",
      score: [{ name: "F1", meaning: "맞게 찍은 정도와 정답을 찾은 정도를 합친 점수입니다. 허용 시간이 길수록 쉬워집니다.", range: "0~1, 높을수록 좋음", chance: "측정 없음" }],
      charts: [
        { title: "허용 시간별 F1", min: 0, max: 1, ticks: [0, 0.5, 1], digits: 3, refs: [{ at: 0.9, label: "목표 0.9" }, { at: 0.943, label: "정답 동작 상태로 낸 천장 0.943" }], rows: [
          { label: "±1초", v: 0.709 }, { label: "±3초", v: 0.8 }, { label: "±5초", v: 0.832 } ] },
      ],
      ciNote: "이 표의 신뢰구간은 측정 없음입니다.",
      sources: [{ ref: "master", path: "experiments/boundary_detection/20261022_S15P31E109-139_segmentation_toward90/REPORT.md" }],
    },
    {
      id: "s1-motion", group: 1, name: "S1 경계 강도 + 움직임 학습",
      plain: "S1은 영상 AI 호출 없이 CLIP 사진 특징만으로 경계 강도를 계산합니다. 여기에 초당 4장의 움직임 정보를 더해 학습한 것이 이 방법입니다.",
      headline: "토큰 없이 조금 나아졌습니다", headsub: "주 점수가 0.582에서 0.597로 올랐고, 차이 +0.016의 95% 구간 하한은 +0.002입니다.",
      pros: ["AI 호출 비용이 없습니다(입력 토큰 0).", "토큰 없이 S1 단계를 개선한 유일한 방법입니다."],
      cons: ["이득이 작습니다.", "Luna 판독과 결합할 때는 개발 자료에서 추가 이득이 없었습니다.", "잠금 세트가 여러 번 재사용돼 처음 보는 자료의 확인은 아닙니다."],
      data: { target: "EPIC-KITCHENS-100(사람 시점 요리 공개 영상)", count: "잠금 평가 35편, 174.8분", truth: "EPIC-KITCHENS-100 공식 사람 주석" },
      criteria: "출발점 S1과의 주 점수 차이와 95% 구간을 봅니다. 구간 하한이 0보다 크면 나아졌다고 읽습니다.",
      score: [{ name: "주 점수", meaning: "동작 경계 최고 F1과 대상 경계 최고 F1의 평균입니다(±2초). 이 차트는 S1과의 차이를 보여 줍니다.", range: "0~1, 높을수록 좋음", chance: "같은 개수 무작위 F1: 동작 0.445~0.461, 대상 0.325~0.341. 평균 형태의 값은 측정 없음" }],
      charts: [
        { title: "S1(주 점수 0.582)과의 차이", min: -0.04, max: 0.04, ticks: [-0.04, 0, 0.04], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }], rows: [
          { label: "움직임 학습", v: 0.016, lo: 0.002, hi: 0.031 }, { label: "같은 학습, 움직임 없음", v: 0.001, lo: -0.018, hi: 0.017 }, { label: "손 영역 결합", v: -0.011, lo: -0.031, hi: 0.012 } ] },
      ],
      sources: [{ ref: "master", path: "experiments/boundary_detection/20261102_S15P31E109-375_s1_strength/README.md" }],
    },
    {
      id: "s1-luna", group: 1, name: "S1 + Luna 영상 판독",
      plain: "AI 모델 Luna가 영상을 보고 지금 무슨 동작인지 문장으로 씁니다. 라벨이 바뀌는 시점과 문장 뜻의 거리를 S1의 경계 강도와 합칩니다.",
      headline: "S1보다 주 점수가 0.041 올랐습니다", headsub: "주 점수 0.623입니다. 일정 간격 찍기보다도 ±2초에서 +0.138 높습니다.",
      pros: ["S1 대비 이득의 95% 구간이 0을 넘습니다.", "짧은 허용 시간에서 일정 간격보다 잘 맞힙니다."],
      cons: ["영상 1분에 입력 약 1.7만 토큰을 씁니다.", "6초 간격으로 줄이면 이득이 사라집니다.", "허용 시간이 ±5초면 일정 간격과의 차이가 +0.032로 줄어듭니다.", "사람 시점 영상에서 잰 값이고, 잠금 세트는 여러 번 채점돼 처음 보는 자료의 확인은 아닙니다."],
      data: { target: "EPIC-KITCHENS-100", count: "잠금 평가 35편, 174.8분", truth: "EPIC-KITCHENS-100 공식 사람 주석" },
      criteria: "S1과의 주 점수 차이를 봅니다. 또 같은 개수를 일정 간격으로 찍은 것과 비교하며, 구간은 참가자 단위 재표집 2,000회입니다.",
      score: [{ name: "주 점수 차이", meaning: "동작·대상 경계 F1의 평균에서 비교 대상을 뺀 값입니다.", range: "−1~+1, 클수록 좋음", chance: "0이 차이 없음" }],
      charts: [
        { title: "S1과의 주 점수 차이 (±2초)", min: -0.04, max: 0.08, ticks: [0, 0.08], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }], rows: [
          { label: "사진 120장, 1초", v: 0.041, lo: 0.024, hi: 0.061 }, { label: "3초 장면", v: 0.025, lo: 0.009, hi: 0.04 }, { label: "6초 장면", v: -0.01, lo: -0.028, hi: 0.007 } ] },
        { title: "같은 개수 일정 간격과의 F1 차이", min: 0, max: 0.2, ticks: [0, 0.1, 0.2], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }], rows: [
          { label: "±1초", v: 0.1663, lo: 0.1386, hi: 0.195 }, { label: "±2초", v: 0.1381, lo: 0.1106, hi: 0.1658 }, { label: "±3초", v: 0.0692, lo: 0.0435, hi: 0.0971 }, { label: "±5초", v: 0.032, lo: 0.0046, hi: 0.0586 } ] },
      ],
      sources: [
        { ref: "master", path: "experiments/boundary_detection/20261102_S15P31E109-375_s1_strength/README.md" },
        { ref: "exp/S15P31E109-501-2b-plateau", path: "20261107_ek100_2b_reading/README.md" },
        { ref: "exp/S15P31E109-519-boundary-baseline", path: "20261109_S15P31E109-519_boundary_baseline/README.md" },
      ],
    },
    {
      id: "qwen-reader", group: 1, name: "S1 + Qwen3.5-2B 판독",
      plain: "Luna 대신 작은 모델 Qwen3.5-2B가 영상을 읽어 동작 문장을 쓰고, 이를 S1과 합칩니다. Luna가 쓴 라벨로 추가 학습한 판본을 시험했습니다. 서빙 후보는 T4 어댑터(언어 부분만 학습)를 FP8(가중치를 줄인 형식) 모델에 끼운 것입니다.",
      headline: "S1 대비 하한이 간신히 0을 넘었습니다", headsub: "T4 어댑터 + FP8은 주 점수 0.599, 차이 +0.017이고 95% 구간 하한은 +0.001입니다.",
      pros: ["Luna보다 작은 모델이라 직접 서빙을 노릴 수 있습니다.", "T4 어댑터는 FP8에서도 이득이 유지됐습니다."],
      cons: ["개발 자료에서 0.557~0.563, 잠금 자료에서 0.60 부근으로 정체했습니다.", "S1 + Luna 1초의 이득 +0.041에 못 미칩니다.", "시각+언어 합친 T3는 FP8에서 하한을 잃었습니다.", "이 점수는 경계 위치를 재며, 단계가 끝났는지 판단하는 능력과는 다른 시험입니다."],
      data: { target: "EPIC-KITCHENS-100", count: "잠금 평가 35편, 174.8분", truth: "EPIC-KITCHENS-100 공식 사람 주석" },
      criteria: "S1(0.582)과의 주 점수 차이를 봅니다. 사전 판정은 95% 구간 하한이 0보다 큰지입니다.",
      score: [{ name: "주 점수 차이", meaning: "동작·대상 경계 F1의 평균에서 S1의 값을 뺀 값입니다.", range: "−1~+1, 클수록 좋음", chance: "0이 차이 없음" }],
      charts: [
        { title: "S1(주 점수 0.582)과의 차이", min: -0.03, max: 0.05, ticks: [0, 0.05], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }], rows: [
          { label: "기본 2B, 3초", v: 0.003, lo: -0.019, hi: 0.022 }, { label: "LoRA 학습, 3초", v: 0.005, lo: -0.017, hi: 0.024 }, { label: "T3 시각+언어 학습", v: 0.018, lo: 0.001, hi: 0.035 }, { label: "T3 재구성(FP8)", v: 0.014, lo: -0.006, hi: 0.032 }, { label: "T4 어댑터 + FP8", v: 0.017, lo: 0.001, hi: 0.032 } ] },
      ],
      sources: [{ ref: "exp/S15P31E109-501-2b-plateau", path: "20261107_ek100_2b_reading/README.md" }],
    },
    {
      id: "third-person", group: 1, name: "S1 + Luna, 3인칭 영상 확인",
      plain: "사람 시점 영상에서 효과가 있던 S1 + Luna가 고정 카메라처럼 3인칭으로 찍은 영상에서도 통하는지 공개 영상으로 확인합니다.",
      headline: "판단 불가입니다", headsub: "판정 기준인 ±2초에서 차이 +0.021이지만 95% 구간 하한이 −0.017로 0을 넘지 못했습니다.",
      pros: ["회사 설비와 비슷한 시점을 공개 사람 주석으로 시험했습니다."],
      cons: ["3인칭과 320×240 저해상도가 섞여 있어 원인을 나눌 수 없습니다.", "회사 영상의 정확도를 직접 잰 시험이 아닙니다.", "60편으로 가려낼 수 있는 최소 차이는 약 0.045입니다."],
      data: { target: "Breakfast(아침 식사 준비 공개 영상)", count: "확인용 60편, 1회 채점", truth: "Breakfast 공개 사람 주석" },
      criteria: "사전 합격선은 ±2초에서 S1과의 차이가 0.02 이상이고 95% 구간 하한이 0보다 큰 것입니다. ±3초와 ±5초는 보조 값입니다.",
      score: [{ name: "F1 차이", meaning: "S1 + Luna의 F1에서 S1의 F1을 뺀 값입니다. 이 데이터의 S1은 ±2초에서 0.2756입니다.", range: "−1~+1, 클수록 좋음", chance: "0이 차이 없음" }],
      charts: [
        { title: "S1과의 F1 차이", min: -0.04, max: 0.12, ticks: [0, 0.12], digits: 3, signed: true, refs: [{ at: 0, label: "차이 없음" }, { at: 0.02, label: "합격선 차이 0.02" }], rows: [
          { label: "±2초 (판정)", v: 0.021, lo: -0.017, hi: 0.057 }, { label: "±3초 (보조)", v: 0.045, lo: 0.01, hi: 0.081 }, { label: "±5초 (보조)", v: 0.065, lo: 0.031, hi: 0.097 } ] },
      ],
      sources: [{ ref: "exp/S15P31E109-503-3rdperson-boundary", path: "20261108_S15P31E109-503_3rdperson_boundary/MR.md" }],
    },
  ],
};
