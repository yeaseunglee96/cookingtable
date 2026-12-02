# 마디 4-0 결과: 분석 결과에 판 정보와 중간 결과가 남는가

**결론:** 다섯 항목 가운데 처음부터 다 있던 것은 학습 동의 하나였다. 판 정보와 피드백 연결은 일부만 있었고, 구간별 판독과 영상별 재료 목록은 없었다. 이번 변경으로 판 정보, 구간별 판독, 피드백 연결을 채웠다. 재료 목록은 저장할 칸만 만들었고 값은 비어 있다. 서버 배포 전에는 어느 것도 운영에서 동작하지 않는다.

**왜 확인했나:** 금요일(11/13)에 SSAFY 내부 메신저로 사용자 테스트를 부탁해 피드백을 받는다. 그 피드백으로 나중에 모델을 고치려면 "어떤 조건으로 만든 결과에, 몇 번째 단계·몇 초 구간에 대한 불만인가"를 찾을 수 있어야 한다.

용어: **판독**은 서버가 영상 사진을 모델에 보여 초별로 동작과 대상을 읽게 하는 한 번의 호출 묶음이다(`StepReader`). **판**은 그 판독을 만든 조건의 묶음이다(모델, 덧붙임 학습 파일, 지시문, 사진 크기).

## 다섯 항목

아래 "전"은 master `653d0da44c` 기준이다. 경로는 `services/app-service/src/main/`을 줄인 `…/`로 쓴다. 표의 줄 번호는 이 변경을 반영한 파일 기준이다.

| 항목 | 전 | 근거(전) | 이번 변경 | 위치(후) |
|---|---|---|---|---|
| 1. 판 번호 | **일부 있음.** 요청 모델, 실제 답한 모델, effort, 지시문 판·해시, 프레임 수·간격은 있었다. 덧붙임 파일과 사진 크기가 없고, 조건을 가리키는 값 하나도 없었다 | `…/resources/db/migration/V13__read_trail.sql` 9~26행 `step_read`. 사진 크기는 `StepReader.java`의 상수 `TILE_W = 448`로 코드에만 있었다 | `step_read`에 `adapter`, `frame_width_px`, `build_id` 추가. `build_id`는 다섯 조건의 해시 앞 16자다 | `V25__read_log_and_build.sql` 11~14행, `StepReader.java` 85·129·262행 |
| 2. 구간별 (동작, 재료) 판독 | **없음.** 모델의 초별 답을 앱에 돌려주고 저장하지 않았다. 저장된 것은 후처리한 단계 초안뿐이다 | `StepReader.java` 337행 `out.put("readings", rows)`, `V13` 29~36행 `step_read_draft` | 새 표 `step_read_log`에 초별 `{t, verb, object, desc}`와 단계 답을 저장. `object`가 재료 또는 도구 이름이다. 회원 판독만 저장한다 | `V25` 16~29행, `StepReader.java` 319행 `keepLog` |
| 3. 영상별 재료 목록 | **없음.** 지금 판독 지시문은 재료 목록을 만들지 않는다. 사람이 앱에 적는 재료(`Info.ingr`)는 휴대폰에만 있고 서버로 가지 않는다 | `…/resources/read/prompt_v4f_e3.txt`, `apps/cooking_app/src/lib/types.ts` 8행 | **칸만 추가.** `step_read_log.ingredients`, `ingredients_source`. 값은 NULL이다 | `V25` 21~22행 |
| 4. 피드백이 가리키는 단계·초 | **일부 있음.** 사람이 단계를 고치면 `step_revision.steps`에 초와 틀림 표시가 남는다. 평가 모달은 이유 코드뿐이어서 단계를 가리키지 못했다. 결과물 피드백(S15P31E109-539)은 Draft MR !437에 묶여 master에 없었다 | `V1__app_service.sql` 41행, `V12__result_rating.sql` 11~43행 | 평가에 `problem_steps [{index, start_s, end_s}]` 추가, 평가 화면에 단계 선택 추가. 539를 V24로 번호를 바꿔 합침. 뷰 `content_feedback_export`가 단계 번호를 초 구간으로 푼다 | `V24__content_feedback.sql` 24·29행, `V25` 32·73행, `RatingApi.java` 78·120행, `apps/cooking_app/src/components/RateSheet.tsx` |
| 5. 학습 사용 동의 | **있음.** 기록별 동의 이력이 쌓이고, 내보낼 때 최신 동의를 다시 본다 | `V1` 27~33행 `consent_event`, `AppApi.java` 299행, `V14__export_ledger.sql` 238~242행 `trainable_record` | 변경 없음. 새 뷰 둘도 같은 조건으로 거른다 | `V25` 35·73행 |

## 피드백에서 원인까지 찾는 길

한 줄을 꺼내면 아래가 함께 나온다. 평가는 `POST /api/app/v1/admin/ratings/export`(운영자, 내보내기 기록이 남음), 결과물 피드백은 DB 뷰 `app_service.content_feedback_export`다.

```
피드백(평가 또는 결과물)
  → 몇 번째 단계·몇 초(problem_steps 또는 step_ranges)
  → 판독 번호(read_id)
  → 어떤 판(read_build_id, read_adapter, read_frame_width_px, 지시문 해시)
  → 초별 판독(read_log_seconds)
  → 지금도 학습에 써도 되는가(최신 consent_event가 켜진 행만 나옴)
```

## 검증

모델 호출은 없다(가짜 모델로 대체). DB는 테스트마다 띄우는 임시 PostgreSQL 16이다. 운영 DB에는 적용하지 않았다.

| 무엇을 | 결과 |
|---|---|
| 앱 타입 검사 `tsc --noEmit` | 오류 0 |
| 앱 단위 테스트 `npm test` | 168개 통과, 실패 0 |
| 서버 전체 `mvnw test` | 210개 실행, 실패 0, 건너뜀 12, 오류 1 |
| 위 오류 1개 | `phoneShortIsRenderedFromStepPhotosInTheAppDesign`. 이 PC의 PATH에 `ffmpeg`가 없어서 났다. ffmpeg를 PATH에 넣고 `AppApiIntegrationTest`를 다시 돌리면 37개 모두 통과 |
| 이번에 더한 서버 시험 `ReadFeedbackTrailIntegrationTest` | 4개 통과. 판 기록, 초별 판독 저장, 평가의 단계·초, 동의를 끄면 빠짐, 계정 삭제 |
| 결과물 피드백 `ContentFeedbackIntegrationTest` | 5개 통과 |

앱 화면을 기기나 브라우저에서 직접 눌러 보지는 않았다.

## 남은 것

1. **서버 배포와 앱 배포:** 하지 않았다. 금요일 테스트에서 쓰려면 그 전에 해야 한다. 절차는 `services/app-service/deploy/UPGRADE_20261111_V25.md`다. 앱에 단계 선택과 결과물 피드백 줄을 보이려면 앱도 새로 내보내야 한다.
2. **재료 목록 값 채우기:** 마디 `1-심`에서 채택된 재료 읽는 방식이 없어 넣지 않았다. 방식이 정해지면 `step_read_log.ingredients`에 쓰게 한다. 이때 지시문이나 모델이 바뀌면 `build_id`도 바뀐다.
3. **덧붙임 파일 이름:** 지금 서비스는 Claude API만 써서 `adapter`가 `none`이다. 2B와 학습 파일로 서비스를 바꾸면 `StepReader.ADAPTER`를 그 파일 이름으로 바꿔야 한다.
4. **관리자 화면:** `FeedbackExport`는 숏폼·카드·글을 여전히 `not_collected`로 표시한다. 저장은 되지만 대시보드 숫자에는 아직 안 나온다.
5. **판단이 필요한 것:** 회원의 초별 판독은 학습 동의 전에도 서버에 남는다. 동의는 기록을 저장한 뒤에야 켤 수 있어서 판독 시점에는 알 수 없기 때문이다. 꺼낼 때는 동의를 다시 보고, 계정을 지우면 함께 지운다. 동의를 안 켠 판독을 일정 기간 뒤에 지울지는 정하지 않았다.
6. **옛 행:** 이 변경 전의 판독은 새 칸이 비어 있고 초별 판독을 되살릴 수 없다.
