# 지원 확대의 회복 사례와 미매칭 사례에서 무엇이 보이는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · 학습 사례12개 에이전트 관찰 완료·사람 검수 아님 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 후속 |
| 질문 | 학습 사례12개의 실제 화면에서 어떤 변화와 반례가 보이는가 |
| 대상 | 학습 사례12개·7클립·108장/고유102프레임; 과거4 제외 |
| 정답 성격 | 사용승인AI100기준·AI생성/reviewed:false보존·출처/상태는품질등급·자동가중아님 |
| 평가 층 | 경계 후보 위치·AI 참조 일치도 |
| 판독 주체 | 고정 Mobile 예측 + 이미 학습된18D3모델 score; 이번 optimizer/encoder 실행0 |
| 매칭 · 허용 오차 | 최대개수 일대일 ±1·3·5초; 선택 ±3초 |
| 예산 | 후보±4초·1Hz9장×12사례=108장; 새 선택정책0 |
| 기준선 · 상한 | frozen Mobile·동일common지원; 초기125 완화3초관측상한50.84% |
| 비교 기준 | 초기125 고정 Mobile·같은 refs5008·같은 마스크·같은3초 매칭 |
| 개발 · 평가 분할 | 검증19만선택·동일19반복노출; 독립평가 아님; 과거4 최적화/평가 제외 |
| 코드 · 자료 | 추출 전068e57a20001f9d387af261ba3dd604392d71f79 · native_extension_visual_cases_freeze.json |
| 모델 · 비용 | 새학습/API/paid/서버변경0·실제 RGB108장 decode |

![지원확대 흐름](figures/native_extension_flow.svg)

**그림 1.** 지원확대의 수치 회계 뒤 학습 사례만 실제 관찰했습니다. 새 선택이나 사람 검수가 아닙니다.

## 요약

**쉽게 말하면:** 기존 긴 문맥으로 볼 수 없던 시간대에도 그릇·냄비 이동 같은 국소 변화가 보였습니다. 반면 AI참조 시각과 정확히 같은 후보가 주변 후보와 경쟁해 미매칭되는 경우도 있어, 매칭 범주를 의미 정답으로 해석할 수 없습니다.

## 1. 질문과 범위

기존결정적train-only목록12사례·7클립,범주별6개·원본당최대1개/범주입니다. 사례창이겹쳐108출력장중고유clip/PTS프레임102장,중복6장입니다. 전체1818추가후보의비율이나인과증거가아닙니다.

## 2. 정답 자료

사용자가명시승인한AI100의사라벨탐색·reviewed:false불변입니다. agent_visual_reviewed:true는사람검수와별개입니다. AI출처/개별체크박스는바꾸지않았습니다. 범주를알고본비맹검관찰·1Hz9장·소리/연속영상미관찰입니다. 사용자가기존신뢰도검증을알린것이지이관찰에서새신뢰도를측정하지않았습니다.

## 3. 방법과 비교 대상

후보±4초9실제RGB프레임,첫nativePTS/timebase보정·manifest원본offset·crop/keep를기록했습니다. 원본좌표는mapped이며full원본독립재decode가아닙니다. 관찰창±4초와분류기native수용문맥i-4..i+3을구분하고관찰프레임을추가학습에쓰지않았습니다. 시각주석은처음부터Pretendard2줄로표시합니다.

## 4. 측정 방법

108PNG/RGB해시·PTS·원본offset·요청범위와12contact/6board해시검산PASS입니다. 원래추출receipt의agent_visual_reviewed:false는그대로두고실제관찰만새addendum으로기록했습니다. 최대개수일대일매칭은최소시각오차를보장하지않으므로주변참조를차지한예측도함께기록했습니다.

## 5. 결과

새fit/정책평가0,누적다섯가족75설정평가그대로입니다. 사례07/08은각각후보40초/280초가참조와같아도주변37초/277초후보가해당참조를차지해미매칭이었습니다. 매칭TP개수는독립Hungarian검산과같으며,개별쌍이최소거리라는주장은하지않습니다. 따라서이두사례를시각적의미오탐으로해석하지않습니다.

## 6. 무엇을 놓쳤나 (사례)

### case01 · AI 일대일 매칭

clip37.000초 → 원본(mapped)54.000초. 33~38초 흰 용기에서 숟가락으로 흰 재료를 그릇에 옮기고 37초 무렵 그릇 안을 다룬다. 39~41초 그릇을 도마 위에 놓고 손이 잠시 사라진다. 같은 준비 작업의 국소 변화이며 정확한 의미 경계는 확정하지 않는다.

![case01 실제9프레임](runs/native_extension_visual_cases_v1/case01/contact.png)

### case02 · AI 일대일 매칭

clip7.000초 → 원본(mapped)67.000초. 3초 초록색 재료를 접시 쪽에서 도마로 옮긴 뒤 6~8초 도마와 접시 주변을 천으로 닦고 9초 이후 도마 쪽 재료·도구를 다시 다룬다. 닦기와 준비 동작은 보이나 7초의 의미 단계는 단정하지 않는다.

![case02 실제9프레임](runs/native_extension_visual_cases_v1/case02/contact.png)

### case03 · AI 일대일 매칭

clip52.000초 → 원본(mapped)69.000초. 48~50초 비교적 정적인 작업대에서 51초 무렵 냄비를 가져와 52초 가열대에 올리고 53~56초 같은 위치에 둔다. 물체 위치와 조리 준비 상태의 변화가 보이며 장면 전환은 아니다.

![case03 실제9프레임](runs/native_extension_visual_cases_v1/case03/contact.png)

### case04 · AI 일대일 매칭

clip102.000초 → 원본(mapped)119.000초. 98~106초 같은 작업대에서 작은 그릇과 접시 주변으로 손을 뻗고 물체를 재배치한다. 102초 근처 그릇을 다루는 움직임은 있으나 정확한 조리 단계명이나 경계는 불명확하다.

![case04 실제9프레임](runs/native_extension_visual_cases_v1/case04/contact.png)

### case05 · AI 일대일 매칭

clip38.000초 → 원본(mapped)55.000초. 34~37초 작은 그릇을 다루다가 38초 손과 그릇이 도마 부근에서 사라지고 42초 다시 그릇을 들고 들어온다. 후보38초는 국소 물체 이동 뒤의 비교적 정적인 순간이다.

![case05 실제9프레임](runs/native_extension_visual_cases_v1/case05/contact.png)

### case06 · AI 일대일 매칭

clip158.000초 → 원본(mapped)158.000초. 154~162초 재료 그릇과 작업대가 유지되고 158초 무렵 손이 조미료 용기 쪽으로 뻗는다. 화면 가장자리의 물체 취급은 보이지만 후보 시각에서 새 의미 단계인지 확정할 수 없다.

![case06 실제9프레임](runs/native_extension_visual_cases_v1/case06/contact.png)

### case07 · AI 일대일 미매칭

clip40.000초 → 원본(mapped)57.000초. case01과 같은 영상의 겹치는 창이다. 36~38초 숟가락·그릇 취급 뒤 39~40초 그릇을 도마 위에 놓고 손이 사라진다. AI참조40초와 정확히 같은 후보지만 37초 후보가 그 참조를 차지해 일대일 미매칭이다. 이를 의미적 오탐으로 부르지 않는다.

![case07 실제9프레임](runs/native_extension_visual_cases_v1/case07/contact.png)

### case08 · AI 일대일 미매칭

clip280.000초 → 원본(mapped)297.000초. 276~279초 접시 위 재료를 손으로 옮기거나 나누고 280초 이후 손이 물러나 작업대가 비교적 정적이다. AI참조280초와 후보가 같지만 277초 예측이 그 참조를 차지했다. 미매칭은 주변 후보와의 경쟁을 포함한다.

![case08 실제9프레임](runs/native_extension_visual_cases_v1/case08/contact.png)

### case09 · AI 일대일 미매칭

clip277.000초 → 원본(mapped)294.000초. 273~275초 도마 위 길고 밝은 조각을 손으로 다룬 뒤 276~281초 작업대가 거의 정적이다. 동작 종료 주변 변화는 있으나 후보277초 근처3초 이내 AI참조가 없다. 사람 의미 경계 판정은 하지 않는다.

![case09 실제9프레임](runs/native_extension_visual_cases_v1/case09/contact.png)

### case10 · AI 일대일 미매칭

clip82.000초 → 원본(mapped)99.000초. 78~80초 정적인 작업대에서 81~84초 손이 그릇 두 개를 옮기고 85~86초 도마 앞이 다시 정적이다. AI미매칭에도 분명한 국소 물체 이동이 있는 반례다. 정확한 단계명은 미확인이다.

![case10 실제9프레임](runs/native_extension_visual_cases_v1/case10/contact.png)

### case11 · AI 일대일 미매칭

clip40.000초 → 원본(mapped)40.000초. 36~40초 조미료 용기를 꺼내거나 내려놓고 41~44초 손이 사라진다. 같은 준비 작업의 반복 또는 끝맺음으로 보이나 의미 단계를 확정하지 않는다. 가까운 AI참조는13초 거리다.

![case11 실제9프레임](runs/native_extension_visual_cases_v1/case11/contact.png)

### case12 · AI 일대일 미매칭

clip7.000초 → 원본(mapped)219.500초. 3~8초 팬 안 노란 액체 같은 내용물을 숟가락으로 반복해서 펴거나 움직이고 9~11초 손이 화면에서 사라진다. 큰 물체 움직임이 같은 활동 안에서도 이어지는 반례이며 재료명·의미 경계는 단정하지 않는다.

![case12 실제9프레임](runs/native_extension_visual_cases_v1/case12/contact.png)

## 7. 다음 단계에 주는 것 (제안)

제안: 가까운추가후보끼리같은참조를경쟁하는현상을새규칙으로분리할수있습니다. 부모common예측을유지하며지원확대추가후보만중복억제하는유한가설이며아직실행/선택하지않았습니다. 짧은진짜경계도잃을수있다는반례를사전조건에포함해야합니다.

## 8. 한계

같은원본의겹치는창·학습표본·비맹검이므로12독립사례나108고유프레임으로부르지않습니다. AI미매칭은의미오탐아니고AI매칭은사람정답증명이아닙니다. 미검수AI출처를사람GT로바꾸지않으며운영교체없음입니다.

## 9. 재현과 산출물

visual_native_extension_cases.py, native_extension_visual_cases_freeze.json, runs/native_extension_visual_cases_v1의실제프레임/PTS/로그/명령과 native_extension_visual_review_v1의별도관찰/검산을보존합니다. 정확한video OID·원본OID·label/project경로는observations.json에있습니다. 과거4/검증19사례선택/유료0입니다.

## 10. 결론과 남은 일

관찰회차는완료했고지원확대정책과매칭규칙을고치지않았습니다. 새중복억제가설과독립운영검증은미완료이며Task200은진행중입니다.

## 정정 이력

2026-10-26최초관찰. 108은출력장수,고유프레임102장으로구분했습니다. 정확한참조시각의미매칭2건을최대개수일대일할당경쟁으로설명하고의미오탐으로단정하지않았습니다. rawexport와humanflags불변입니다.


### 라벨 출처·검수 상태와 품질 판단의 구분

사용자 정정에 따라 human_reviewed/ai_generated는 출처·상태이고 품질 등급이나 자동 학습 가중치가 아닙니다. 기존16개도 기준 일관성을 별도로 확인해야 하며 자동 상위·유일정답으로 두지 않습니다. AI100 사용승인과 flags·기존분할·사전가중치는 유지합니다. 현재 positive/sampleweight는 train target 불균형에서 계산한 값이며 사람/AI 검수여부 가중이 아닙니다. label_provenance_not_quality_addendum.json에 기록했고 기준·버전·일관성·실측으로 판단합니다.


### 감독 문맥 지원과 실제 영상 입력의 구분

common/native는 이 벤치마크가 요구한 보수적인 감독 문맥 유효 범위입니다. common밖native26820표본의 long-context실패 사유에는 coverage/closedunknown26012개가 포함되며 clip문맥부족808·invalid차분100과 겹칠 수 있습니다. 주로 라벨 seam 등 감독 문맥 규칙과 관련된 것이며 실제 영상/embedding 부재나 TCN의 수치 추론 불가능을 뜻하지 않습니다. 동일native의 frozenMobile비교가 불가하다는 설명도 같은엄격guard의 유효출력이라는 조건입니다. padding/guard완화는 다른정책이고 production전체영상 능력을 독립입증한 것이 아닙니다.

이미 저장된 frozen_compare_v2의 historical_point_sensitivity Mobile은 전체125 P59.35/R72.36/F65.22%,검증19 P53.05/R70.40/F60.50%입니다. point mask는 full-contextguard를 보장하지 않는 다른유효성조건이므로 primary strict/native와 섞어 우열을단정하지않습니다. 새선택/실험이 아닌 기존민감도입니다. native지원확대F55.67%를 모든조건에서 최고F라고 부르지않고,참조/지원조건별P/R교환과 함께 해석합니다. 원래 mask·raw예측·분할·학습가중치·라벨은 바꾸지 않았습니다.
