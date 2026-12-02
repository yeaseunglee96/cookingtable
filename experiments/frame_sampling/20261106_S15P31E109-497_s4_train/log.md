# 실행 기록 — S15P31E109-497

v4 학생 판독, v5 두 바퀴 학습, v6 비교를 완료했다. 최종 수치·판단은 README.md와 result.json을 따른다.

## 사전 고정과 준비

- 기존 S3 ep2로 train36을 새로 판독하고 기존 Luna 레시피 경계로 S4 전용 2B LoRA를 학습한다. 새 대형 모델 답변을 생성하지 않는다.
- 기준 브랜치 `exp/S15P31E109-496-s4-distill-gates`, 작업 브랜치 `exp/S15P31E109-497-s4-train`.
- 기존 훈련창에 짧은 영상5개와 불완전 마지막 창이 없었다. 보유 day8/day9 tar 파일 목록에서 train36의 3초 간격 9,561장이 모두 존재함을 확인하고 1,210개 창(부분창28개)으로 재구성했다.
- 학습 코어137개. 3초 양자화 경계가 겹치면 한 시각으로 합치고 원본과 오차를 보존한다. 끝 관측의 양자화 최대오차2초를 기록한다.
- dev10의 모든 3초 시각이 존재하며 train/dev clip 교집합은 없다. 기존 split lock과 AI 참조 provenance를 유지한다. final18은 GPU 패키지에 포함하지 않는다.
- 회귀4개 통과: 긴 영상의 후반 관측 보존, 코어 연속 연결, 같은 관측 시각으로 겹친 교사 경계 기록, 잘못된 경계 거부와 일대일 매칭.

## 보존한 시도

| Run | 경과 | 종료 확인 | 다음 수정 |
| --- | --- | --- | --- |
| v1 | 프레임 복원 경로가 day8만 가리킴을 준비 중 발견 | Pod 부재 확인 | 기존 day1/day6/day8/day9 위치 복원 |
| v2 | 기존 창에서 짧은 영상5개·꼬리 창이 빠진 것을 준비 중 발견 | Pod 부재 확인 | train36 전체 3초 시각으로 재구성 |
| v3 | Python spawn이 최상위 GPU 초기화를 다시 실행해 초기화 실패 | Pod 부재 확인 | GPU 작업을 main 진입점 안으로 격리 |
| v4 | 수정 실행, 현재 판독 중 | 실행 중 | 원시 출력과 체크포인트를 보존하며 비교까지 진행 |

v3의 `EXIT_CODE`는 0이지만 `DONE.json`이 없고 실제 traceback이 있으므로 성공으로 세지 않았다. 최종 성공 판정은 완료 manifest·실제 학습 보고서·어댑터 재로딩·비교 산출물로 확인한다.

모든 시도의 시간과 비용은 당일 승인20달러에서 합산한다. v4는 같은 EU-RO-1 볼륨에 시간당 $0.57 PRO 4000 Blackwell 한 대를 붙였고 제어기는 $0.65/시간으로 보수 예약한다. 자정 이후에도 기존 사용료를 초기화하지 않는다. 내부 자기 Pod 조회 인증은 HTTP200 확인했고 외부 감시기는 별도로 삭제 후 부재를 확인한다. 전체 공급자 청구 원문은 로컬에 두며 합계·쿼리 범위·추정은 budget/shutdown에 보존한다.

## 실제 실행 명령

비밀 키는 개인 설정 파일에서 읽으며 명령행·Git·출력에는 쓰지 않는다. 아래 제어기 실행은 유료 Pod를 생성하므로 완료한 Run 이름을 재사용하지 않는다.

```sh
python -m unittest discover -s experiments/frame_sampling/20261106_S15P31E109-497_s4_train -p 'test_*.py'
python -m compileall -q experiments/frame_sampling/20261106_S15P31E109-497_s4_train
bash -n experiments/frame_sampling/20261106_S15P31E109-497_s4_train/start.sh
python experiments/frame_sampling/20261106_S15P31E109-497_s4_train/controller.py \
  --attempt v4 --gpu 'NVIDIA RTX PRO 4000 Blackwell' --reserved-rate .65 --max-minutes 55
```

Pod 내부 순서는 `start.sh → read_s3.py → train.py → evaluate.py`다. 같은 어댑터를 S3와 S4 양쪽에 올리지 않는다. S4는 원본 2B에서 새 언어 LoRA를 학습한다. 결과를 회수한 뒤 로컬에서만 다음 채점을 수행한다.

```sh
python experiments/frame_sampling/20261106_S15P31E109-497_s4_train/score.py --run v4
python experiments/frame_sampling/20261106_S15P31E109-497_s4_train/audit.py --run v4
```

기존 Luna 결과는 추가 호출 없이 재계산해 micro F1 ±5초0.37537, ±2초0.20528을 재현했다. 이번 기본2B/LoRA와 표현·프롬프트가 달라 직접적인 모델 우열 근거로 사용하지 않는다. 개발 선택은 영상별 macro F1로 고정하고 micro도 함께 보고한다.

## 완료 시점 추가 기록

v4의 판독1,210창은 실패0이었다. 학습 진입은 revision 미지정 오프라인 캐시 오류로 멈췄다. 같은 버전 tokenizer의 기본 반환형이 BatchEncoding인 것도 로컬에서 확인해 명시 목록으로 구성했다. 전체137코어 최대1,770토큰·접두부 마스킹 검증 뒤 v5를 실행했다.

v5는 v4 판독을 검증해 그대로 사용하고 2바퀴·70단계·290.13초 학습을 완료했다. 기본 모델 세 번째 개발 영상의 중복 시각으로 엄격 비교가 멈춰 v6에서 공통 정렬·중복 제거를 적용했다. 원시 계약 위반과 보정 전후 점수를 모두 보존했다. 모델 선택에는 아직 보지 않은 학습 모델 점수를 쓰지 않은 상태에서 수정했다.

```sh
python controller.py --attempt v5 --gpu 'NVIDIA RTX PRO 4000 Blackwell' --reserved-rate .65 --max-minutes 35 --reuse-s3-prefix s4train497/20261106_v4
python controller.py --attempt v6 --gpu 'NVIDIA RTX PRO 4000 Blackwell' --reserved-rate .65 --max-minutes 30 --reuse-s3-prefix s4train497/20261106_v4 --reuse-train-prefix s4train497/20261106_v5
```

위 제어기의 python은 boto3가 설치된 개인 venv(/home/agent/.local/share/runpod-tools-venv/bin/python)를 사용했다. v6은 기존18개 호출도 정확한 프롬프트 일치 후 재사용했다. 129개 고유 S4 호출과 전체30개 결과를 완료했고 형식 실패로 제외한 영상은0이다. 개발6으로 ep2를 선택한 뒤 기노출 확인4에서 비교했다. final18은 사용하지 않았다.

내용 검수에서 연속 구간 요약이 버려져 pour bowl이 빠지는 구현 문제를 찾았다. 원본30개를 별도 JSONL로 보존하고 summary_parts·문구를 재조립했다. 경계 배열·정규화·결과·선택 해시가 모두 불변임을 확인했으며 새 추론은0이었다. 원문 묶음만으로 채점을 재현해도 동일했다.

확인 macroF1±5는0.199109→0.404202, 정밀도0.128477→0.425000, 재현율0.445833→0.399306이다. 경계수172→51(참조48), 맞춘수20→19이므로 새 경계 발견 증가로 해석하지 않는다. 원시 중복을 포함한 ep2 F1은0.371795다. 같은 경계 수의 사후 균일·기본 일부선택·무작위 진단은 선택과 모델 변경에 사용하지 않았다.

만든 Pod6개 모두 부재 확인했고 현재 활성 Pod0이다. 새 예약단가 추정$0.6930, 이전 포함$11.820677, 승인 한도$20을 유지했다. 내부 조회200·삭제시도·외부 부재 확인을 분리했다. 가중치는 v5 private 볼륨에 보존하고 기존 S3는 바꾸지 않았다. 보고서는 P 양식 정적 HTML·PDF로 공유한다.

## 2026-11-07 내용 대조와 판단 정정

사용자 요청에 따라 시간 경계를 감점하지 않고10편의 기존 Luna 참조·같은 S3 Luna 묶기·선택2B ep2를 대조했다. 원문과 파일 해시는 recipe_content_review.json에 남겼다. 주요 조리 흐름이 남아 있어 레시피 초안 가치가 있다는 판단이며, 명시적 투입·용기·코팅 관계의 손실/불확실성은 따로 적었다. 원래 참조와 공유 S3의 재료 충돌을2B만의 손실로 분류하지 않았다. 캐시 이미지 두 장의 제한적인 에이전트 관찰은 전수 사실 검증이 아니다. 기존 보류 판단은 decision_before_content_review.json에 보존하고 decision.json·agent_review.json·README를 정정했다. ep2 재선택·새 추론·Pod 생성은 없으며 result.json과 경계는 변경하지 않았다. 새 PDF는 원래4쪽 PDF를 덮어쓰지 않고 별도 파일로 생성한다.

내용 대조 후 PDF 재생성과 검증은 다음 명령으로 수행했다. P 검사 오류·경고0, 내장 글꼴·데스크톱2단/모바일1단·5쪽 페이지 경계 및 내용 숫자 포함을 확인했다. 원래4쪽 PDF와 result.json·calls.jsonl·참조·공유 입력은 HEAD 대비 바이트 불변을 확인했다. 10편×3출처의 파일 SHA-256도 재대조했다.

```sh
python experiments/frame_sampling/20261106_S15P31E109-497_s4_train/export_pdf.py --pdf-name S4_레시피내용_재검토_20261107.pdf --validation-name pdf_validation_content_review.json
```
