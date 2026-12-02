# 쓰기 순서 계약 (분석 파이프라인 쓰기 클래스용)

**상태:** 제안(팀 합의 전) · 대상: request-service에 둘 분석 파이프라인 쓰기 클래스(`Requests`/`Api`와 분리, 장효준 님 동의 2026-11-04) · Jira: [S15P31E109-403](https://ssafy.atlassian.net/browse/S15P31E109-403)

이 문서는 [schema.sql](schema.sql)에 **무엇을, 어떤 순서로, 어느 트랜잭션에서** 쓰는지 정합니다. 참조 구현은 [writes.mjs](writes.mjs)이고, Spring 클래스는 메서드마다 같은 트랜잭션 경계로 쓰면 됩니다.

확인한 것:

- [replay_402.mjs](replay_402.mjs)가 402 실제 기록 10클립을 **이 계약의 메서드로만** 써서 10/10 클립이 402 결과와 일치합니다.
- [contract_check.mjs](contract_check.mjs)가 끊김·재개·늦게 깨어난 worker 상황 17가지를 확인합니다.

## 공통 규칙

1. **메서드 하나 = 트랜잭션 하나.**
2. **모든 트랜잭션은 `fence()`로 시작합니다.** request 행을 `FOR UPDATE`로 잠그고, 이 attempt가 현재 attempt이며 epoch·worker·lease가 맞는지 확인합니다(기존 `Requests.fence()`와 같은 조건). 아니면 아무것도 쓰지 않고 **409 `stale_attempt`**로 끝냅니다.
3. **모든 트랜잭션은 끝에 lease를 연장합니다**(`heartbeat_at`, `lease_until`). 쓰기가 곧 생존 신호입니다. 오래 걸리는 모델 호출 중에는 따로 heartbeat를 보냅니다.
4. **모델 호출은 트랜잭션 밖에서 합니다.** 호출 전에 W5로 `started`를 커밋하고, 호출이 끝나면 W6로 결과와 결과 행을 한 번에 씁니다. 트랜잭션을 연 채로 모델을 기다리지 않습니다.
5. **결과 행은 그 결과를 낸 호출의 끝(W6)과 같은 트랜잭션에 씁니다.** 라벨, 문제, 확인 결과가 여기에 해당합니다. 그래서 '호출은 성공했는데 결과 행이 없는' 상태가 생기지 않습니다.
6. **같은 일을 두 번 해도 결과가 같게** 만드는 열쇠가 DB에 있습니다. 재시도는 이 열쇠로 판단합니다.

| 무엇 | 열쇠 | 다시 하면 |
|---|---|---|
| 실행 | `pipeline_run.request_id` UNIQUE | 같은 요청으로 두 번 못 만듦 |
| 파일 | `run_file(pipeline_run_id, storage_key)` UNIQUE + 해시 | 같은 경로·같은 해시면 기존 행을 씀, 해시가 다르면 409 `file_conflict` |
| 구간 | `segment(pipeline_run_id, start_ms, end_ms)` UNIQUE | 같은 범위면 기존 행을 씀(재분할 k마다 같은 조각이 나와도 한 행) |
| 호출 | `model_call(pipeline_run_id, call_key)` 성공 한 번(부분 UNIQUE) | 성공이 있으면 다시 부르지 않고 그 답을 씀 |
| 맥락 분석 | `(pipeline_run_id, round_no, pass)` 성공 한 번 | a·b 각각 한 번 |
| 세트·회차 | `(pipeline_run_id, version)`, `(pipeline_run_id, round_no)` UNIQUE | 같은 번호 두 번 못 만듦 |
| 재분할 | `resplit(problem_id, segment_id, k)` UNIQUE | 같은 시도 두 번 못 만듦 |
| 처리 기록 | `problem_action(problem_id, step_idx)` PK | 한 번만 |

## 메서드

| # | 메서드 | 언제 | 한 트랜잭션에 쓰는 것 | DB가 막는 것 |
|---|---|---|---|---|
| W1 | `startRun` | 요청 claim 직후 | `pipeline_run` + `stage_run` 5개(pending) | 기록 범위 누락, 같은 요청 두 번 |
| W2 | `startStage` | 단계 시작 | `stage_run` running | 앞 단계가 안 끝남 |
| W2b | `finishStage` | label 단계 끝 등 | `stage_run` succeeded | 라벨을 고르지 않은 구간이 남음 등 단계별 조건 |
| W3 | `completeEmbedding` | 임베딩 파일을 다 만든 뒤 | `run_file(embedding)` + embed succeeded | 임베딩 두 번, 행 수 없음 |
| W4 | `commitSegments` | KTS 분당 8개 계산 뒤 | `run_file(kts)` + `segment` + `segment_set` v1 + `set_segment` + segment succeeded | 영상 밖·2초 미만 구간 |
| W5 | `beginCall` | 모델을 부르기 **직전** | (성공이 있으면 아무것도 안 쓰고 그 호출과 답 파일 위치를 돌려줌) 프롬프트 `run_file` + `model_call` started | — |
| W6 | `endCall` | 모델 답을 받은 뒤 | `model_call` succeeded/failed + 답 `run_file` + **결과 행**(아래) | 실제 모델·이유 없는 성공, 사유 없는 실패, 잘못된 사용량 표기 |
| W7 | `abandonStale` | 재개(새 attempt가 claim한 직후) | 이전 attempt의 `started` 호출 → abandoned | — |
| W8 | `sealSet` | v1 묶기 호출이 모두 끝난 뒤 | `step` + 세트 봉인 (+ group succeeded) | 빈틈·겹침, 라벨 안 고른 구간, 단계가 다 덮지 않음 |
| W9 | `openRound` | 맥락 분석 회차 시작 | `context_round` running | 앞 회차가 revised가 아님, 회차 상한, 시간 상한, 봉인 안 된 입력 |
| W10 | `startResplit` | 재분할 한 단계(k) 시작 | 조각 `segment` + `resplit` + `resplit_part` | 한 번만 짚은 문제, 문제 단계 밖, 짧은 구간, k 건너뛰기, 앞 회차에 나눠 본 문제(맴돌기) |
| W11 | `sameLabels` | 조각 라벨이 모두 같아 확인 없이 '못 고침' | `resplit` 결과 | 라벨이 다른데 same_labels |
| W12 | `addReview` | 재분할이 못 고침(too_short·no_signal) | `review_item` | 문제 연결 없는 사유 |
| W13 | `commitRound` | 회차 처리를 모두 마친 뒤 | `review_item`(순서 모순 등) → `problem_action` → (고쳤으면) 새 `segment_set`·`set_segment`·`step`·봉인 → 회차 상태 | 합친 구간(맴돌기), 사람 확인 없는 review, 두 번 다 짚은 문제가 있는데 passed |
| W14 | `finishRun` | 마지막 회차가 끝난 뒤 | context succeeded + 실행 상태 + `final_set_id` | 마지막 봉인 세트가 아님, 사람 확인이 남았는데 succeeded |
| W15 (v1.5) | `failRun` | 더 진행할 수 없을 때(재시도 상한 `retry_exhausted`, 규칙 위반 `rule_violation`) | 실행 failed + `error_code` | 사유 없는 failed, 끝난 실행 다시 열기 |

v1.5에서 fence 없이 쓰는 메서드가 둘 있습니다. worker(attempt)가 아니라 리워드 판정기(410)와 정리 작업이 쓰기 때문입니다. 대신 DB 함수가 request 행을 `fence()`와 같은 방식(`FOR UPDATE`)으로 잠그고, lease가 살아 있는 attempt가 있으면 거절합니다. 참조 구현은 [writes.mjs](writes.mjs)의 `retentionWrites`입니다.

| # | 메서드 | 누가·언제 | 한 트랜잭션에 쓰는 것 | DB가 막는 것 |
|---|---|---|---|---|
| W16 | `recordVerdict` | 판정기, 실행이 끝난 뒤 | `run_verdict` + (트리거) `pipeline_run.retention` + 공개 읽기 모델(keep이면 복사, discard면 지움) | 끝나지 않은 실행, 사람 확인이 남은 실행의 keep, 폐기 뒤 다시 판정, 판정 행 수정·삭제 |
| W17 | `purgeNext` / `purgeRun` | 정리 작업(서버 일정) | `file_gc`(파일 경로) + 분석 테이블 15개 삭제 + `run_verdict.purged_at` | keep·판정 전 실행, lease가 살아 있는 실행, 정리 함수 밖에서 봉인된 행 삭제 |
| — | `failWithoutWorker` | 스케줄러, worker가 다시 오지 않을 때 | 실행 failed + `error_code` | lease가 살아 있는 실행 |

재시도 상한은 DB가 막습니다(`pipeline_run.max_attempts`, `max_call_tries`, 기본 3). 상한을 넘은 쓰기는 `retry_exhausted:`로 시작하는 오류가 나고, worker는 이것을 보면(`isRetryExhausted`) W15로 실행을 끝냅니다. W15는 상한을 넘은 attempt도 쓸 수 있습니다.

W6에서 결과 행을 같이 쓰는 경우:

| 호출 종류 | W6에서 같이 쓰는 것 |
|---|---|
| `label` (0회차) | `segment_label`(답에 빠진 구간은 missing) + 세트 v1의 `set_segment.label_id` |
| `label` (재분할 조각) | `segment_label` + 그 시도의 `resplit_part.label_id` |
| `group` | 없음. 단계는 W8·W13에서 씀(여러 묶음 호출이 끝난 뒤 한 번에) |
| `context` | 그 pass(a 또는 b)의 `problem` 행. b에서는 회차에 a·b 호출 연결 |
| `verify` | 확인한 사례마다 `resplit`의 `verify_call_id`·`verify_case`·`fixed` |

라벨 답이 구간을 빠뜨려 같은 입력으로 다시 부를 때는 앞 호출을 W6에서 `failed`·`incomplete_answer`로 끝내고, 다시 W5부터 합니다. call_key가 같아도 앞 호출이 성공이 아니라서 새로 부를 수 있습니다.

## 한 실행의 순서

```
claim → W1 → W2(embed) → W3 → W2(segment) → W4
      → W2(label) → [W5 → 모델 → W6(라벨 + v1 라벨 고르기)] × 묶음 → W2b(label)
      → W2(group) → [W5 → 모델 → W6] × 묶음 → W8(v1 단계 + 봉인 + group 끝)
      → W2(context)
      → 회차 r: W9 → [W5 → 모델 → W6(문제 a)] → [W5 → 모델 → W6(문제 b + 호출 연결)]
                두 번 다 짚은 문제 없음 → W13(passed) → W14
                있음 → 재분할: [W10 → 조각 라벨 W5/W6 → 확인 W5/W6 또는 W11] × k, 못 고친 곳 W12
                     → 다시 묶기 W5/W6 → W13(revised + 새 세트) → 회차 r+1
                     → 더 못 고침 → W13(stopped) → W14(needs_review)
```

## 끊긴 지점별 다시 시작

새 attempt가 claim하면(epoch +1) 먼저 W7로 이전 attempt의 `started` 호출을 닫고, DB 행을 보고 어디서부터 할지 정합니다. 따로 저장한 재개 지점은 없습니다.

| 끊긴 곳 | DB에 남은 것 | 다시 시작하면 |
|---|---|---|
| 임베딩 계산 중 | embed running, 청크 파일 일부 | 파일이 있는 청크는 건너뛰고 계속 → W3 |
| W5 뒤 모델 호출 중 | `model_call` started | W7로 abandoned → 같은 call_key로 W5부터 다시 |
| 모델 답을 받고 W6 전 | started(답은 아직 DB에 없음) | 위와 같음. 답 파일이 저장소에 있으면 다시 부르지 않고 그 답으로 W6를 해도 됨 |
| W6가 실패(예: 답에 잘못된 값) | started 그대로, 결과 행 0 | 원인을 고쳐 W6 다시, 또는 failed로 끝내고 다시 부름 |
| W6 뒤 | succeeded + 결과 행 | W5가 성공을 찾아 다시 부르지 않음. 답이 필요하면 답 파일에서 읽음(답 본문은 DB에 없음) |
| 라벨 일부 묶음만 끝남 | v1의 일부 구간만 `label_id` 있음 | `label_id IS NULL`인 구간만 다시 부름 |
| 재분할 시도 중 | `resplit` 결과 없음(fixed NULL) | 조각 라벨이 없으면 라벨부터, 있으면 확인부터 |
| W13 중간 실패 | 아무것도 안 남음(한 트랜잭션), 회차 running | 같은 회차 마무리를 처음부터 다시 |
| 늦게 깨어난 이전 worker | 이전 epoch | 모든 쓰기가 fence에서 409 `stale_attempt`, 아무것도 안 씀 |
| (v1.5) 같은 입력이 3번 실패 | `model_call` failed·abandoned 3행 | 4번째 W5가 `retry_exhausted`로 거절 → W15 failRun |
| (v1.5) 4번째 attempt가 claim | epoch 4 > `max_attempts` 3 | 호출 시작·단계 진행이 `retry_exhausted`로 거절 → W15 failRun |
| (v1.5) 폐기 판정 뒤 정리 전에 다시 claim | 실행 행 그대로, 판정 discard | 정리는 lease가 끝날 때까지 기다림(체크포인트 보존). 정리 뒤에는 실행이 없어 W1이 거절(폐기한 요청) |

## 오류를 API 응답으로 옮길 때

| DB 오류 | 뜻 | 권장 응답 |
|---|---|---|
| fence 실패 | 이 worker는 더 이상 이 요청을 맡지 않음 | 409 `stale_attempt`. worker는 작업을 멈춤 |
| `23505` unique_violation, 성공 한 번 인덱스 | 같은 입력이 이미 성공 | 성공 행을 찾아 그 결과를 돌려줌(재시도로 봄) |
| `23505` 그 밖의 UNIQUE | 같은 행을 다시 만들려 함 | 기존 행을 조회해 같으면 성공, 다르면 409 `conflict` |
| `23514` check_violation(트리거의 RAISE 포함) | 계약 위반(순서·범위·맴돌기 등) | 409 `rule_violation` + DB 메시지. 코드 버그로 보고 재시도하지 않음 |
| `23503` foreign_key_violation | 다른 실행·다른 종류의 행을 가리킴 | 400 `bad_reference` |
| 409 `file_conflict`(쓰기 클래스) | 같은 경로에 다른 내용 | 경로는 해시 주소로 만들어야 함. 코드 버그 |

## 계약 밖(이번 범위 아님)

- 청크 파일과 해시 주소 파일의 실제 삭제는 저장소 쪽 일입니다. v1.5부터 DB는 지울 경로를 `file_gc`에 남기고, 아직 다른 실행이 가리키는 경로는 `file_gc_ready`에서 뺍니다.
- 사람 검수 화면이 쓰는 쓰기(사람 라벨 `source='human'`, 사람 확인 `resolved`)는 app-service 쪽에서 정합니다. DB 규칙(검수자 필수, AI 행 승격 금지)은 이미 있습니다.
- 읽기 쪽(진행률, 내보내기, 사람 확인 목록)은 [README](README.md) 「읽기」에 있습니다.
