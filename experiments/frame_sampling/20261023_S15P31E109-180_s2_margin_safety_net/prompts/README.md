# S3 판독 프롬프트

담당: 진미리 (설계 S15P31E109-180 부록 A, Jira S15P31E109-185). 판독기는 `../read.py`, 기록은 `../reads/`.

| 버전 | 상태 | 바꾼 점 |
|---|---|---|
| `s3_frame_v1.txt` | 파일럿 1편 판독(714664eea0a8), 합격 기준 미달 | 아래 출처에서 앞 라벨 참고 문장과 시각 표기를 빼고, 표기 고정 규칙과 `flags` 칸을 더함 |
| `s3_frame_v2.txt` | 파일럿 1편 판독, 실패 1장·토큰 예산 초과 | label을 재료 분류 단어(단수)와 고정 동사로만 씀 |
| `s3_frame_v3.txt` | **확정 (본 판독 `20261024_v1`)** | v2 규칙 유지, 문장 축약, 세 키 필수 명시 |

## v1 출처와 차이

- 출처: 라벨링 앱의 1fps 판독 프롬프트(`tools/labeling_desktop/policy.py`의 `PROMPT_POLICY`, recipe-stage-events-v1)와 앱이 저장한 요청 원문(`video/**/prompts/00000000.txt`).
- 뺀 것: "previous label" 참고 문장, "sampled at N seconds" 시각 표기. 설계상 프레임마다 따로 판독하므로 다른 프레임의 정보가 들어가면 안 된다.
- 더한 것: 설계 4절의 세 칸 출력(`label`·`description`·`flags`)과 "보이지 않는 재료·행동을 추측하지 않는다". 표기 고정 규칙(단계 `Cooking <내용물>`, 사건 `Adding/Removing/Transferring <재료>`·`Turning on/off stove`·`Adjusting heat`·`Opening/Closing lid`, 조리 장면이 없으면 `No cooking visible`).
- 그대로 둔 것: 단계·사건 구분 규칙, description 작성 규칙, 예시 형식.

## 파일럿 결과 (v1, 714664eea0a8, 120장)

기록: `../reads/pilot_s3_frame_v1/`, 실행 기록 `../runs/pilot_20261023/protocol_진미리.json`. 이 판독은 의도한 실행이 아니라 점검 명령에서 시작됐다(경위는 실행 기록의 `note`).

| 항목 | 값 | 합격 기준(A2) |
|---|---|---|
| 호출 실패 | 0 / 120 | 1% 미만 · 통과 |
| `label`·`description`·`flags` | 120장 모두 있음 | 통과 |
| 실제 모델 | gemini-3.8-flash | |
| 토큰 | 277,910 (장당 입력 평균 1,880, 출력 평균 436, thinking 포함) | |
| 라벨 변화 | 120장에서 60번 (정답 경계 4개) | 같은 정답 구간 안에서 대부분 하나로 모임 · **미달** |

- 가장 큰 흔들림은 같은 내용물의 이름이다. 정답 "Stir-fry the chicken" 구간(8.6~108.3초)에서 `cooking chicken`과 `cooking meat`가 번갈아 나왔다(전체 56장·38장).
- 내용물에 양념·고명을 붙였다 뗐다 한다: `cooking chicken and peppercorns`, `... and black beans`, `... and green onions`, `... and scallions`(같은 재료 두 이름).
- 사건 라벨은 짧게 잡혔다: `adding green onions` 4장, `adding peppercorns` 2장. 정답의 두 투입 구간과 겹치는지는 채점에서 확인한다.
- `flags`는 `motion not visible in a still frame` 34장, `motion blur` 27장, `ingredient not identifiable` 21장.

재현님 시험 실행(S15P31E109-186, dccab305e722, v1 초안)도 같은 문제를 보였다: `cooking egg`/`cooking eggs` 단수·복수 흔들림으로 가짜 경계 7개, ±5초 F1 0.844.

## v2 (`s3_frame_v2.txt`) 파일럿 결과 (714664eea0a8, 120장)

v2는 label을 재료 분류 단어(단수: egg, meat, seafood, vegetable, … seasoning)와 고정 동사로만 쓰게 하고, 조리 단계에는 주재료 분류만 알파벳순으로 적게 했다. 자세한 재료 이름은 description에 남긴다. 기록: `../reads/pilot_s3_frame_v2/`, 실행 기록 `../runs/pilot_20261023/protocol_진미리.json`.

| 항목 | v1 | v2 |
|---|---:|---:|
| 호출 실패 | 0 / 120 | 1 / 120 (101초, 응답에 `flags` 키 없음) |
| 라벨 종류 | 13 | 6 |
| 찍은 경계 (정답 4개) | 60 | 10 |
| 경계 F1 ±5초 · 정밀도 · 재현율 | 0.125 · 0.07 · 1.00 | 0.571 · 0.40 · 1.00 |
| 장당 토큰 (입력 · thinking · 출력) | 2,316 | 2,432 (2,007 · 351 · 74, 입력 중 이미지 1,100) |

- 남은 가짜 경계는 이름 흔들림이 아니라 한 장짜리 오판독이다: 56초 `adding liquid`, 71초 `cooking seafood`, 112초 `adding vegetable`.
- 경계 F1은 `common.py`의 `boundaries`·`match`(±5초)로 셌다. 같은 스크립트로 재현님 시험 실행 값(0.844)을 다시 얻어 채점 방법을 확인했다.

## v3 (`s3_frame_v3.txt`, 확정) 파일럿 결과 (714664eea0a8, 120장)

v2의 라벨 규칙을 그대로 두고 문장을 줄였으며, "세 키를 항상 넣고 flags가 비면 빈 문자열"을 맨 앞에 적었다. 장당 2,432토큰이면 맡은 2,199장 + 재현성 50장 + 이미 쓴 파일럿이 1인 상한 550만(A2)을 넘기 때문이다. 이미지(1,100토큰)는 설계의 1280×720 고정이라 건드리지 않았다.

| 항목 | v2 | v3 |
|---|---:|---:|
| 호출 실패 | 1 / 120 | 0 / 120 |
| 라벨 종류 · 가장 많은 라벨 | 6 · `cooking meat` 104장 | 6 · `cooking meat` 104장 |
| 찍은 경계 (정답 4개) | 10 | 12 |
| 경계 F1 ±5초 · 정밀도 · 재현율 | 0.571 · 0.40 · 1.00 | 0.500 · 0.33 · 1.00 |
| 장당 토큰 (입력 · thinking · 출력) | 2,432 | 2,018 (1,620 · 345 · 53) |

- 두 판의 차이는 한 장짜리 오판독 두 개(`cooking seafood`) 정도로, 같은 사진도 10% 안팎 답이 바뀌는 판독 흔들림(재현님 시험 실행 27/30) 안이다. 형식 실패가 없고 장당 17% 싸서 v3로 확정했다.
- 파일럿 합격 기준(A2): 실패 1% 미만 · 세 칸 모두 있음 · 같은 정답 구간에서 라벨이 대부분 하나로 모임 — 모두 통과.
- 예승님 파일럿 영상(dccab305e722)은 예승님 키로 v3 판독이 필요하다. v1로 본 재현님 시험 실행의 문제(`egg`/`eggs`)는 v3의 단수 분류 단어 규칙이 겨냥한 것이다.
- 예산(진미리): 파일럿 v1·v2·v3 81.2만 + 본 판독 남은 2,079장 약 420만 + 재현성 50장 약 10만 ≈ 511만 (상한 550만).

프롬프트를 고치면 새 파일로 두고, 판독기는 같은 파일에 다른 버전을 섞지 않는다.
