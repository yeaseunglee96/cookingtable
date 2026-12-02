# 현재 Teacher → Student 작업 파이프라인

[**최신 고해상도 PNG 바로 열기 — 3600 × 3200**](snapshots/20261020_173322/pipeline.png)

![720p Teacher와 두 Student 학습 경로](snapshots/20261020_173322/pipeline.png)

2026-10-20 **17:33:22 KST**에 읽은 실행 상태를 그린 새 스냅샷이다. 학습은 별도 세션에서 계속되므로 그림의 검증 작업 수와 선택 모델은 이후 바뀔 수 있다. 이 그림은 학습·평가·Git 공유가 모두 완료됐다는 보고가 아니다. 관련 작업은 [S15P31E109-108](https://ssafy.atlassian.net/browse/S15P31E109-108)이다. [기존 17:14:18 이미지](snapshots/20261020_171418/pipeline.png)와 그 입력·영수증은 변경하지 않았다.

## 두 학습 흐름과 최신 상태

| 경로 | 무엇을 비교·계승하는가 | 17:33:22 스냅샷 |
| --- | --- | --- |
| A: controlled160 | 각 보조 데이터 버전에서 같은 초기화로 160step. 사람 baseline과 같은 조건에서 비교한다. | 선택 `teacher_aux_v2`, best step160, Teacher6개 창, validation F1±1초0.4281. |
| B: stream continuation | 새 Teacher 배치마다 모델·optimizer·scheduler·RNG·순서/cursor를 계승하고 40step 추가한다. 각 새 run은 부모 계보와 데이터 SHA를 보존한다. | latest `stream_aux_v5`, 누적360step, Teacher33개 창. best는 부모에서 이어받은 step160이다. |

**실제 학습이 진행된 latest와 평가에 선택된 best는 다르다.** 최신 모델이 360step까지 학습했어도 validation 기준 최선이 부모의160step일 수 있다. 누적 학습량이 다른 stream 결과를 controlled160의 동일 조건 비교에 섞지 않는다. 원본 체크포인트는 덮어쓰지 않는다. test 평가 횟수는 당시0이었고, 최종 test는17:40 이후다. 고정 Teacher 모델의 성능을 입증하는 실험이나 실제 Luna 모델 신원을 확인한 기록은 아니다.

Teacher는 당시 **검증33 / 준비12 / 대기46 = 총91개 창**이었다. 새 그림의 입력은 [sources](snapshots/20261020_173322/sources/), 생성시각·SHA와 상태는 [새 영수증](snapshots/20261020_173322/receipt.json)에 보존했다. 3600×3200 PNG를 `view_image`로 직접 검사했고 한글, 카드, 두 학습 경로, 화살표와 하단 상태에서 잘림·겹침을 확인하지 않았다.

집에서 새 Teacher 응답을 추가하는 데이터 준비도 [prepare_from_cache.py](../student/prepare_from_cache.py)로 가능하다. 준비된 사람 데이터의 특징·정답·마스크·정규화와 archive64의 검수 JSON/CSV를 검증해서 재사용하므로 Task91 원본 NPZ가 필요하지 않다. [실행 안내](../student/README.md), [현재 이어학습 상태](../student/continuous_status.json), [모델 선택 원장](../student/model_selection.json)을 따른다. 과거 동결 portable_initial_v2가 이 신규 helper까지 포함한다는 뜻은 아니며 최종 공유 묶음의 실제 파일을 확인한다.

## 각 단계의 실제 파일

| 그림의 단계 | 자세한 설명·입력·검증 자료 |
| --- | --- |
| 고정 데이터와 분할 | [cohort.json](../cohort.json): 32편, 개별 사람 검수 451구간, train22/validation4/test6. 출처 그룹을 분리하고 기존 `reviewed:true`를 보존한다. |
| 720p 프레임 준비 | [config.yaml](../config.yaml), [실행 안내](../README.md), [run.py](../run.py), [pipeline.py](../pipeline.py). 30초 창에 앞뒤 2초 문맥을 더하고 1fps로 시간순 이미지를 만든다. 학습 분할의 가로 영상 9편에 대한 큐 91개 창이다. |
| Teacher 판독 기준 | [Teacher 프롬프트](../teacher/prompt.txt), [Teacher 진행 상태](../teacher/progress.json), [Teacher 응답](../teacher/responses/). Luna 요청과 실제 보고 모델 신원을 따로 기록한다. 공급자 신원이 노출되지 않은 현재 응답은 `actual_model:null`이다. |
| 검증과 데이터 축적 | [현재 state](../state.json), [불변 queue](../queue.jsonl), [누적 events](../events.jsonl). 이미지 SHA·해상도·응답 스키마·시간 구간을 검증한 응답만 ingest한다. `reviewed:false` AI 보조 신호를 사람 정답으로 올리지 않는다. |
| Student 학습과 재개 | [Student 실행 안내](../student/README.md), [모델 선택 원장](../student/model_selection.json). 기존 MobileNet 224×224 특징 캐시의 1fps 입력으로 causal TCN을 학습한다. Teacher 판독 해상도 720p와 별개다. |
| 선택과 최종 평가 | [모델 선택 원장](../student/model_selection.json), [정책 비교 도구](../student/policy_benchmark.py). 사람 validation weighted BCE로 모델을 고르고, 17:40 이후 고정 test를 평가한다. test를 모델 선택에 쓰지 않는다. |
| 집에서 이어가기 | [Student 실행 안내](../student/README.md), [동결된 초기 portable 묶음](../student/exports/portable_initial_v2/). 기존 데이터 준비에 쓴 전체 특징 캐시 없이 준비된 데이터·체크포인트로 재개할 수 있다. 원본 영상 복원·새 데이터 준비는 별도의 의존 자료가 필요하다. |

Teacher는 `cooking_event`와 `both` 경계를 양성 보조 신호로 사용한다. 화면 전환만 있는 경계와 불확실 경계의 주변 ±1초는 보조 손실에서 제외한다. 보조 데이터도 기존 사람 검수 완료 **학습 범위와의 교집합**에서만 사용한다. 설명은 감사용이며 Student의 출력은 전이 확률과 관측 프레임이다.

controlled160 데이터 버전은 동일 초기화·160step으로 비교하고, stream은 학습 상태를 계승한다. 현재 선택 모델과 마지막으로 학습한 모델은 다를 수 있으며, 재개용 latest와 validation 기준 best도 구분한다. 이 분할 영상은 이전 개발에서 노출된 자료이므로 새 독립 일반화 평가로 해석하지 않는다. 전체 원본 영상 처리 지연이나 새 720p 인코더 추론을 측정한 실험도 아니다.

S1은 0.5 임계값과 2초 재검출 간격을 사용한다. S2는 10초 기본 간격에 경계 검출 후 2초 동안 1fps 관측을 추가한다. A 포착은 실제 사람 경계가 **연속 두 선택 프레임 사이에 있고 그 간격이 1초 이하인 경우**의 수다. 전체 영상 top-k를 사용하지 않는다. 경계 F1±1/3/5초, A 포착 수, 실제 선택 프레임 수를 함께 비교한다.

## 이전 17:14:18 스냅샷의 상태와 검증

- Teacher 검증 16개, 준비 11개, 대기 64개로 총 91개 창이었다. 선택 모델은 `teacher_aux_v2`였으며 그 모델은 Teacher 6개 창의 보조 데이터로 학습했다. 축적된 창 수와 선택 모델이 사용한 창 수는 다르다.
- 선택 모델의 당시 validation F1±1초는 0.4281이다. 이는 test 점수도, 이전 Task105의 전영상 top-k 벤치마크와 동일 조건의 수치도 아니다.
- Pretendard로 렌더링한 PNG를 `view_image`로 직접 확인했다. 카드·문구·화살표 잘림이나 겹침이 없고 한국어 글리프를 확인했다. 텍스트 폭 49개 검사는 모두 통과했다.
- 입력 메타데이터의 실제 읽은 바이트를 [sources](snapshots/20261020_171418/sources/)에 보존했다. 생성시각·입력 SHA·PNG SHA·렌더링 크기는 [영수증](snapshots/20261020_171418/receipt.json)에 있다. 실행 중 파일을 읽으므로 입력 4개가 하나의 트랜잭션이라는 의미는 아니다.
- 프레임 재개 실증은 [frame_resume_receipt.json](../validation/frame_resume_receipt.json), Student 재개 실증은 [resume_v1_resume_validation.json](../student/runs/resume_v1_resume_validation.json)을 따른다. Student의 연속 24step과 12step 후 **총 24step까지** 재개한 결과가 bitwise 동일했다.

## 다시 생성하기

저장소 루트에서 실행한다. Python과 Pillow가 필요하며 추가 모델 호출은 하지 않는다. 기존 그림을 덮어쓰지 않고 새 시각 폴더에 PNG와 입력 스냅샷을 보존한다.

```powershell
python experiments/boundary_detection/20261020_S15P31E109-108_luna_teacher_student/visualization/render_pipeline.py
```

[재생성 코드](render_pipeline.py). 글꼴은 저장소에 있는 [PretendardVariable.ttf](../../20261020_S15P31E109-105_s1_cross_benchmark/validation/PretendardVariable.ttf)를 사용한다. 배포 조건은 [Pretendard 라이선스](../../20261020_S15P31E109-105_s1_cross_benchmark/validation/Pretendard-LICENSE.txt)를 따른다. PNG에는 글자가 픽셀로 포함되므로 열람 시 글꼴 설치가 필요 없다. 새 생성분의 실제 시각적 검사는 별도로 수행한다.
