# 추가로 대조한 임베딩 기록

이번 AI50 점수를 보기 전에 과거 보고서의 조건을 추가 대조했다. 인코더 선택은 Gemma로 유지했다. 아래 자료의 영상·라벨·가중치는 이번 학습과 평가에 넣지 않는다.

| 근거 | 실제 조건 | 관측 결과 | 사용 범위 |
|---|---|---|---|
| Git `652095c5f6d73b644e8b3c0dd8daacc33c645292`, s1bench ranking.csv | 같은 32편, 4후보/분, 경계 F1±5초 | Gemma KTS 57.76%, CLIP KTS 52.23% | 직접 비교 가능한 인코더 선정 근거 |
| Git `915e1be18964d91db46c6e97166a6954b46d74c2`, paper5_diff5_v1/report.md | 32편, 6후보/분 상한, 경계 F1±1초 | DINO PELT RBF 35.5%, DINO KTS 33.0%; 보조 ±5초는 52.1%, 52.0% | 예산이 달라 Gemma 4후보/분과 직접 순위화하지 않음 |
| 로컬 미커밋 실험109 matched_v2/report.md | 같은 32편·같은 TCN 폭·1FPS·4그룹 fold·2seed·400updates, 4후보/분 F1±1초 | Gemma 45.50%, MobileNet 40.16% | TCN 결합에 대한 보조 근거. Git 원격에 공유된 결과라고 주장하지 않음 |
| 로컬 실험91 full41_comparison_v2와 gap3_rescore_v1 | 41편, 고유 프레임 예산을 맞춘 경계 양쪽 관측 A | DINO 결합 TCN A1 54.3% | 경계 시각 F1과 다른 지표라 최고 임베딩 판정에 직접 쓰지 않음 |
| weekend 13편 보고서 | 중간 관측 예산, 관측률 A | DINO Foote 54.0%, DINO 앞뒤 53.5%, CLIP 앞뒤 52.6% | 다른 자료·관측 지표로 분리 |

따라서 **Git 기록에서 현재의 경계 검출 질문에 가장 직접적인 비교를 기준으로 Gemma를 선택했다**. 모든 데이터·지표에서 하나의 인코더가 최고라고 입증한 것은 아니다. 이번 AI50에는 새 Gemma 특징을 추출하고 기존 32편의 모델 가중치나 정규화 통계를 가져오지 않는다.

이번 실행은 공식 SentenceTransformer 구현·BF16 계산·FP32 저장이다. 과거 선정 근거의 FP32 전체 프레임 조건과 실행 정밀도를 구분한다. 실제 revision, 가중치 SHA, 정밀도 점검은 encoder-selection.json과 bf16-parity.json에 기록했다.
