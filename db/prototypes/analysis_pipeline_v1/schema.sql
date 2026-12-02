-- 제안(팀 합의 전) v1.5: 분석 파이프라인을 S15P31E109-402 「아래에서 위로」 구조에 맞춰 기록한다.
-- v1.5는 운영 조건(잦은 폐기, 실패 뒤 재개·재시도 상한, 커뮤니티 공개 읽기)을 더한 판이다. 파일 끝 「v1.5 운영」 절과
-- pipeline_run의 retention·error_code·max_attempts·max_call_tries, 읽기 뷰의 label_draft/label_export 분리가 바뀐 곳이다.
-- v1.3은 402 dev10_v2_bu 실제 실행 기록 10클립을 그대로 넣어 보며(replay_402.mjs) 어긋난 곳을 고친 판이다.
-- v1.4는 쓰기 순서 계약(WRITE_CONTRACT.md·writes.mjs)에 맞춘 읽기 뷰 4개를 더하고, kts_snap 단계는 이름 호출 없이도 허용한 판이다.
-- request-service의 다음 Flyway 마이그레이션(현재 기준 V8) 후보다. 아직 마이그레이션 폴더에 넣지 않았다.
-- 추가만 한다. V1~V7 테이블과 기존 행은 바꾸지 않는다.
--
-- 흐름(402 실험 README 「서비스 구조 제안」):
--   embed    Gemma 임베딩(1초 1장). 파일만 만들고 DB에는 해시만 적는다.
--   segment  KTS 분당 8개 -> 작은 구간(자세히 층)
--   label    작은 구간마다 Luna 라벨(동사·대상·설명·mixed)
--   group    작은 구간을 레시피 단계로 묶고 이름 붙이기(듬성 층)
--   context  맥락 분석 2회 -> 두 번 다 짚은 문제만 루프로 고친다(점진 재분할, 맴돌기 금지, 시간 상한) -> 못 고치면 사람 확인
--
-- 계산 결과 본문(임베딩, KTS 원 결과, 프롬프트·답)은 파일로 두고 run_file에 경로·해시만 남긴다.
-- 시간은 모두 정수 밀리초(_ms)다.
-- 모든 쓰기는 기존 Requests.fence()와 같은 트랜잭션 안에서 한다(request 행 FOR UPDATE + attempt/epoch/lease 확인).

-- 1. 분석 실행: 요청 하나에 하나. attempt가 바뀌어도(끊김 후 재개) 같은 행을 계속 쓴다.
CREATE TABLE robotable_service.pipeline_run (
 id uuid PRIMARY KEY,
 request_id uuid NOT NULL UNIQUE REFERENCES robotable_service.request(id),
 input_id uuid NOT NULL REFERENCES robotable_service.media_input(id),
 input_sha256 char(64) NOT NULL CHECK(input_sha256 ~ '^[0-9a-f]{64}$'),
 duration_ms integer NOT NULL CHECK(duration_ms > 0),
 pipeline_version text NOT NULL,
 -- test(시험): 타임스탬프·라벨·자유 서술(설명·근거)을 모두 남긴다.
 -- ops(운용): 속도 우선. 타임스탬프·라벨만 필수이고 자유 서술 칸은 비워 둘 수 있다.
 -- 기본값을 두지 않는다. 실행을 만들 때 어느 쪽인지 반드시 정한다.
 record_mode text NOT NULL CHECK(record_mode IN ('test','ops')),
 -- 임베딩 모델·판, KTS 밀도(분당 8개/2개), Luna 모델, 프롬프트 해시 등. 이 값이 다르면 결과를 이어 붙이지 않는다.
 config_json jsonb NOT NULL,
 config_sha256 char(64) NOT NULL CHECK(config_sha256 ~ '^[0-9a-f]{64}$'),
 -- 루프 한계(402 loop2.py CFG2와 같은 기본값). 시간 상한은 1회차 이후 호출 시간 합(NULL이면 없음).
 min_len_ms integer NOT NULL DEFAULT 2000 CHECK(min_len_ms > 0),
 max_resplit_steps integer NOT NULL DEFAULT 3 CHECK(max_resplit_steps BETWEEN 1 AND 10),
 max_rounds integer NOT NULL DEFAULT 3 CHECK(max_rounds BETWEEN 0 AND 10),
 time_budget_ms integer CHECK(time_budget_ms > 0),
 -- v1.5 재시도 상한. 이 요청의 attempt(epoch)는 max_attempts번까지만 이 실행에 쓸 수 있고,
 -- 같은 call_key는 실패·버림이 max_call_tries번 쌓이면 더 부를 수 없다. 넘으면 실행을 failed(retry_exhausted)로 끝낸다.
 max_attempts integer NOT NULL DEFAULT 3 CHECK(max_attempts BETWEEN 1 AND 10),
 max_call_tries integer NOT NULL DEFAULT 3 CHECK(max_call_tries BETWEEN 1 AND 10),
 -- succeeded: 마지막 맥락 분석 통과 · needs_review: 사람 확인 목록이 남음
 state text NOT NULL DEFAULT 'running' CHECK(state IN ('running','succeeded','needs_review','failed','cancelled')),
 -- v1.5 실패 사유(failed일 때만). retry_exhausted · rule_violation · input_error 등
 error_code text CHECK(error_code ~ '^[a-z_]{1,40}$'),
 -- v1.5 보존 상태. pending: 리워드 판정 전 · kept: 통과(공개·내보내기) · discarded: 폐기(정리 대기).
 -- run_verdict 트리거만 바꾼다. 정리(purge_run)가 끝나면 이 행 자체가 없어지고 판정 행만 남는다.
 retention text NOT NULL DEFAULT 'pending' CHECK(retention IN ('pending','kept','discarded')),
 -- 끝난 실행의 최종 구간 세트(마지막으로 봉인한 세트). succeeded·needs_review로 끝낼 때 트리거가 확인한다.
 final_set_id uuid,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
 CHECK((state = 'running') = (finished_at IS NULL)),
 CHECK((state = 'failed') = (error_code IS NOT NULL))
);

-- 2. 단계 상태: 다섯 단계를 순서대로만 진행한다(트리거로 강제).
CREATE TABLE robotable_service.stage_run (
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 stage text NOT NULL CHECK(stage IN ('embed','segment','label','group','context')),
 state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','succeeded','failed')),
 attempt_id uuid REFERENCES robotable_service.attempt(id),
 started_at timestamptz, finished_at timestamptz,
 error_code text,
 PRIMARY KEY(pipeline_run_id, stage),
 CHECK(state = 'pending' OR (attempt_id IS NOT NULL AND started_at IS NOT NULL)),
 CHECK(state <> 'succeeded' OR finished_at IS NOT NULL),
 CHECK(state <> 'failed' OR (finished_at IS NOT NULL AND error_code IS NOT NULL))
);

-- 3. 파일 참조: 본문은 저장소(해시 주소)에 두고 여기에는 경로·해시만 둔다.
--    임베딩을 60초 청크로 나눠 이어 가는 것은 worker가 파일로 한다(청크 파일이 있으면 건너뜀). DB에는 다 합친 결과 하나만 적는다.
CREATE TABLE robotable_service.run_file (
 id uuid PRIMARY KEY,
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 kind text NOT NULL CHECK(kind IN ('embedding','kts','prompt','answer','recipe')),
 storage_key text NOT NULL,
 sha256 char(64) NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
 size_bytes bigint NOT NULL CHECK(size_bytes > 0),
 -- 임베딩: 행 수(1fps면 영상 초 수)와 만든 설정의 해시
 row_count integer CHECK(row_count > 0),
 spec_sha256 char(64) CHECK(spec_sha256 ~ '^[0-9a-f]{64}$'),
 attempt_id uuid NOT NULL REFERENCES robotable_service.attempt(id),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(pipeline_run_id, storage_key),
 UNIQUE(id, pipeline_run_id),
 CHECK((kind = 'embedding') = (row_count IS NOT NULL)),
 CHECK(kind NOT IN ('embedding','kts') OR spec_sha256 IS NOT NULL)
);
CREATE UNIQUE INDEX run_file_one_embedding ON robotable_service.run_file(pipeline_run_id) WHERE kind = 'embedding';

-- 4. Luna 호출 장부: 호출 전에 'started'를 먼저 커밋한다. 같은 call_key의 성공은 한 번만 있다.
--    재개 때는 같은 call_key의 성공을 찾아 그 답을 쓰고 다시 부르지 않는다.
--    한 호출이 구간 여러 개를 함께 다룬다(라벨 40개씩, 묶기 150개씩, 확인은 여러 사례). 그래서 구간을 이 행에 걸지 않고,
--    결과 행(segment_label, step, resplit)이 호출을 가리킨다.
CREATE TABLE robotable_service.model_call (
 id uuid PRIMARY KEY,
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 -- label: 작은 구간 라벨 · group: 단계 묶기·이름 · verify: 재분할이 문제를 고쳤는지 확인 · context: 맥락 분석(영상 단위)
 purpose text NOT NULL CHECK(purpose IN ('label','group','verify','context')),
 -- 0회차 = 처음 한 바퀴, 1회차부터 루프. 맥락 분석은 같은 회차에 a·b 두 번 부른다.
 round_no integer NOT NULL CHECK(round_no BETWEEN 0 AND 10),
 pass char(1) CHECK(pass IN ('a','b')),
 tag text NOT NULL CHECK(length(tag) BETWEEN 1 AND 64),
 -- 호출 입력(모델·설정·프롬프트·이미지)의 SHA-256. 맥락 분석 a·b는 같은 입력을 일부러 두 번 부르므로 a/b 구분을 함께 넣는다.
 call_key char(64) NOT NULL CHECK(call_key ~ '^[0-9a-f]{64}$'),
 -- api(유료 API) · headless(Luna 헤드리스, Codex `codex exec`). 장부 규칙은 두 방식이 같다.
 call_method text NOT NULL CHECK(call_method IN ('api','headless')),
 requested_model text NOT NULL, requested_settings jsonb NOT NULL,
 -- 선택 항목. 헤드리스는 기본적으로 세션 하나가 영상 한 편을 통째로 처리하므로 보통 NULL이다.
 -- 구간마다 따로 부르면서 앞 호출의 요약을 넘길 때만 그 호출을 적는다(요약 내용은 call_key 입력에 들어간다).
 context_from_call_id uuid REFERENCES robotable_service.model_call(id),
 -- 실제 모델: codex exec 이벤트에는 실제 모델 식별이 없다. 모르면 이유를 적는다.
 actual_model text, actual_model_missing_reason text,
 state text NOT NULL DEFAULT 'started' CHECK(state IN ('started','succeeded','failed','abandoned')),
 -- 실패 사유. 예: no_answer(답을 못 받음) · incomplete_answer(라벨 답이 구간을 빠뜨려 같은 입력으로 다시 부름, 402 loop.py label)
 error_code text CHECK(error_code ~ '^[a-z_]{1,40}$'),
 -- HTTP 상태는 API 호출에만 있다. 헤드리스 호출은 프로세스 종료 코드를 남긴다.
 http_status integer CHECK(http_status IS NULL OR call_method = 'api'),
 exit_code integer CHECK(exit_code IS NULL OR call_method = 'headless'),
 -- 사용량 출처: provider(API 응답) · cli(헤드리스 도구가 알려 준 값, 402 receipt.json) · unavailable(모름).
 -- 모르면 토큰·비용을 NULL로 둔다. 0으로 채우지 않는다.
 usage_source text NOT NULL DEFAULT 'unavailable' CHECK(usage_source IN ('provider','cli','unavailable')),
 input_tokens bigint CHECK(input_tokens >= 0), cached_input_tokens bigint CHECK(cached_input_tokens >= 0),
 output_tokens bigint CHECK(output_tokens >= 0), reasoning_output_tokens bigint CHECK(reasoning_output_tokens >= 0),
 cost_usd numeric(12,6) CHECK(cost_usd >= 0),
 elapsed_ms integer CHECK(elapsed_ms >= 0),
 prompt_file_id uuid, answer_file_id uuid,
 attempt_id uuid NOT NULL REFERENCES robotable_service.attempt(id), epoch bigint NOT NULL,
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
 UNIQUE(id, purpose),
 FOREIGN KEY(prompt_file_id, pipeline_run_id) REFERENCES robotable_service.run_file(id, pipeline_run_id),
 FOREIGN KEY(answer_file_id, pipeline_run_id) REFERENCES robotable_service.run_file(id, pipeline_run_id),
 CHECK((purpose = 'context') = (pass IS NOT NULL)),
 CHECK(state <> 'succeeded' OR (answer_file_id IS NOT NULL AND finished_at IS NOT NULL AND elapsed_ms IS NOT NULL)),
 CHECK(state <> 'succeeded' OR actual_model IS NOT NULL OR actual_model_missing_reason IS NOT NULL),
 CHECK((state = 'failed') = (error_code IS NOT NULL)),
 CHECK((usage_source = 'provider') <= (input_tokens IS NOT NULL AND output_tokens IS NOT NULL)),
 CHECK((usage_source = 'unavailable') <= (input_tokens IS NULL AND cached_input_tokens IS NULL AND output_tokens IS NULL
   AND reasoning_output_tokens IS NULL AND cost_usd IS NULL)),
 CHECK(usage_source <> 'provider' OR call_method = 'api'),
 CHECK(cached_input_tokens IS NULL OR cached_input_tokens <= input_tokens),
 CHECK(reasoning_output_tokens IS NULL OR reasoning_output_tokens <= output_tokens),
 CHECK(context_from_call_id IS DISTINCT FROM id)
);
CREATE UNIQUE INDEX model_call_success_once ON robotable_service.model_call(pipeline_run_id, call_key) WHERE state = 'succeeded';
-- 맥락 분석은 회차마다 a·b 각각 성공 하나.
CREATE UNIQUE INDEX model_call_context_pass_once ON robotable_service.model_call(pipeline_run_id, round_no, pass)
 WHERE purpose = 'context' AND state = 'succeeded';

-- 5. 작은 구간(자세히 층). 구간 자체는 실행 안에서 범위로 하나뿐이고, 버전(segment_set)은 어떤 구간을 쓰는지만 바꾼다.
--    그래서 범위가 그대로인 구간은 라벨을 그대로 이어 쓴다(다시 부르지 않음).
CREATE TABLE robotable_service.segment (
 id uuid PRIMARY KEY,
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 start_ms integer NOT NULL CHECK(start_ms >= 0),
 end_ms integer NOT NULL,
 -- kts: 처음 KTS 분당 8개에서 나온 구간 · resplit: 문제 구간을 점진 재분할해서 나온 구간
 origin text NOT NULL CHECK(origin IN ('kts','resplit')),
 split_from_id uuid REFERENCES robotable_service.segment(id),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(pipeline_run_id, start_ms, end_ms),
 CHECK(end_ms > start_ms),
 CHECK((origin = 'resplit') = (split_from_id IS NOT NULL))
);

-- 6. 구간 세트(버전): 한 번 봉인하면 고치지 않는다. 루프가 바꾸면 새 버전을 만든다(부모 연결).
CREATE TABLE robotable_service.segment_set (
 id uuid PRIMARY KEY,
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 version integer NOT NULL CHECK(version >= 1),
 parent_id uuid REFERENCES robotable_service.segment_set(id),
 sealed_at timestamptz,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(pipeline_run_id, version),
 UNIQUE(id, parent_id),
 CHECK((version = 1) = (parent_id IS NULL))
);
ALTER TABLE robotable_service.pipeline_run ADD FOREIGN KEY (final_set_id) REFERENCES robotable_service.segment_set(id);
-- 세트에 든 구간과, 이 세트가 그 구간에 쓰는 라벨. 같은 범위를 여러 번 라벨할 수 있어서(재분할 k마다 새로 라벨)
-- 라벨을 구간이 아니라 세트 쪽에서 고른다. 범위가 그대로인 구간은 부모 세트와 같은 라벨을 가리킨다(다시 부르지 않음).
CREATE TABLE robotable_service.set_segment (
 set_id uuid NOT NULL REFERENCES robotable_service.segment_set(id),
 idx integer NOT NULL CHECK(idx >= 0),
 segment_id uuid NOT NULL REFERENCES robotable_service.segment(id),
 label_id uuid,
 PRIMARY KEY(set_id, idx),
 UNIQUE(set_id, segment_id)
);

-- 7. 레시피 단계(듬성 층): 연속된 작은 구간의 묶음 + 이름. 경계를 따로 저장하지 않으므로
--    듬성 경계는 늘 자세히 경계 위에 있다.
CREATE TABLE robotable_service.step (
 set_id uuid NOT NULL REFERENCES robotable_service.segment_set(id),
 idx integer NOT NULL CHECK(idx >= 0),
 first_idx integer NOT NULL CHECK(first_idx >= 0),
 last_idx integer NOT NULL,
 -- 묶기 답에 이름이 빠지면 402 group()은 빈 이름('')으로 둔다. 빈 이름도 그대로 적는다.
 name text NOT NULL CHECK(length(name) <= 200),
 -- group: Luna가 묶고 이름 붙임 · kts_snap: KTS 분당 2개를 작은 경계에 맞춰 붙임(402 3판 제안)
 source text NOT NULL CHECK(source IN ('group','kts_snap')),
 -- 이름을 낸 묶기·이름 호출. group은 필수. kts_snap은 Luna로 이름을 붙였을 때만 적고,
 -- 이름을 안에 든 작은 구간 라벨로 지었으면 비운다(402 coarse.py to_units: 앞 라벨 4개를 '; '로 이음).
 name_call_id uuid,
 name_call_purpose text NOT NULL GENERATED ALWAYS AS ('group') STORED,
 PRIMARY KEY(set_id, idx),
 FOREIGN KEY(name_call_id, name_call_purpose) REFERENCES robotable_service.model_call(id, purpose),
 CHECK(last_idx >= first_idx),
 CHECK((source = 'group') <= (name_call_id IS NOT NULL))
);

-- 8. 구간 라벨: 라벨 호출 한 번이 구간 하나에 낸 답. 같은 범위가 재분할 k마다 다시 라벨될 수 있으므로 구간당 여러 행이 있을 수 있고,
--    어느 라벨을 쓰는지는 set_segment.label_id / resplit_part.label_id가 고른다.
--    사람이 고치면 새 행(human)을 더하고 AI 행을 승격하지 않는다.
CREATE TABLE robotable_service.segment_label (
 id uuid PRIMARY KEY,
 segment_id uuid NOT NULL REFERENCES robotable_service.segment(id),
 source text NOT NULL CHECK(source IN ('ai','human')),
 call_id uuid,
 call_purpose text GENERATED ALWAYS AS (CASE WHEN call_id IS NOT NULL THEN 'label' END) STORED,
 -- 답에 이 구간이 빠짐(402 loop.py는 labeled=False로 두고 계속 진행). 이때 동사·대상·설명·mixed는 비운다.
 missing boolean NOT NULL DEFAULT false,
 -- 동사는 지시문의 고정 낱말(402 prompt_segments.txt VERBS). 낱말 목록은 config_json의 지시문 해시로 고정한다.
 verb text CHECK(verb ~ '^[a-z_]{1,32}$'),
 object text CHECK(length(object) <= 100),
 -- 자유 서술. 시험에서는 남기고, 운용에서는 비워 둘 수 있다(test_record_gap 뷰로 점검).
 description text,
 -- 라벨 모델이 '한 구간에 동작이 둘 이상'이라고 본 표시. 맥락 분석의 섞인 구간 판단에 쓰인다.
 mixed boolean,
 reviewed_by text,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(id, segment_id),
 FOREIGN KEY(call_id, call_purpose) REFERENCES robotable_service.model_call(id, purpose),
 CHECK((source = 'ai') = (call_id IS NOT NULL)),
 CHECK((source = 'human') = (reviewed_by IS NOT NULL)),
 CHECK(missing = (verb IS NULL)),
 CHECK(missing <= (source = 'ai' AND object IS NULL AND description IS NULL AND mixed IS NULL)),
 CHECK(missing OR (object IS NOT NULL AND (source = 'human' OR mixed IS NOT NULL)))
);
-- 한 호출은 한 구간에 답을 하나만 낸다.
CREATE UNIQUE INDEX segment_label_once_per_call ON robotable_service.segment_label(segment_id, call_id) WHERE call_id IS NOT NULL;
-- 세트가 쓰는 라벨은 그 구간의 라벨이어야 한다.
ALTER TABLE robotable_service.set_segment ADD FOREIGN KEY (label_id, segment_id) REFERENCES robotable_service.segment_label(id, segment_id);

-- 9. 맥락 분석 회차: 같은 입력으로 a·b 두 번 부르고, 두 번 다 짚은 문제만 고친다.
CREATE TABLE robotable_service.context_round (
 id uuid PRIMARY KEY,
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 round_no integer NOT NULL CHECK(round_no BETWEEN 0 AND 10),
 input_set_id uuid NOT NULL REFERENCES robotable_service.segment_set(id),
 call_a_id uuid, call_b_id uuid,
 call_purpose text NOT NULL GENERATED ALWAYS AS ('context') STORED,
 recipe_file_id uuid REFERENCES robotable_service.run_file(id),
 -- passed: 두 번 다 짚은 문제 없음 · revised: 고쳐서 새 세트를 냄 · stopped: 더 고칠 수 없어 멈춤(사람 확인으로)
 state text NOT NULL DEFAULT 'running' CHECK(state IN ('running','passed','revised','stopped','failed')),
 stop_reason text CHECK(stop_reason IN ('no_change','max_rounds','time_budget')),
 output_set_id uuid REFERENCES robotable_service.segment_set(id),
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
 UNIQUE(pipeline_run_id, round_no),
 UNIQUE(id, input_set_id),
 FOREIGN KEY(call_a_id, call_purpose) REFERENCES robotable_service.model_call(id, purpose),
 FOREIGN KEY(call_b_id, call_purpose) REFERENCES robotable_service.model_call(id, purpose),
 -- 회차가 만든 새 세트의 부모는 반드시 이 회차의 입력 세트다.
 FOREIGN KEY(output_set_id, input_set_id) REFERENCES robotable_service.segment_set(id, parent_id),
 CHECK((state = 'revised') = (output_set_id IS NOT NULL)),
 CHECK((state = 'stopped') = (stop_reason IS NOT NULL)),
 CHECK((state = 'running') = (finished_at IS NULL)),
 CHECK(state IN ('running','failed') OR (call_a_id IS NOT NULL AND call_b_id IS NOT NULL))
);
CREATE UNIQUE INDEX context_round_one_running ON robotable_service.context_round(pipeline_run_id) WHERE state = 'running';

-- 10. 맥락 분석이 짚은 문제: a·b 답을 모두 그대로 적는다. 대상은 입력 세트의 단계 번호(step.idx)다.
--     시간 범위(start_ms, end_ms)는 트리거가 단계에서 계산해 채운다(맴돌기 판정에 쓴다).
CREATE TABLE robotable_service.problem (
 id uuid PRIMARY KEY,
 round_id uuid NOT NULL REFERENCES robotable_service.context_round(id),
 pass char(1) NOT NULL CHECK(pass IN ('a','b')),
 ord integer NOT NULL CHECK(ord >= 0),
 -- missing: 빠진 단계 · mixed: 한 단계에 둘 이상 · redundant: 같은 단계가 나뉨 · order: 순서 모순
 type text NOT NULL CHECK(type IN ('missing','mixed','redundant','order')),
 step_idx integer[] NOT NULL CHECK(cardinality(step_idx) >= 1),
 -- 자유 서술(판단 근거). 시험에서는 남기고, 운용에서는 비워 둘 수 있다.
 why text,
 start_ms integer, end_ms integer,
 UNIQUE(round_id, pass, ord)
);

-- 두 번 다 짚은 문제: a의 문제 중 b에 같은 유형이고 단계가 하나라도 겹치는 문제가 있는 것(402 loop2.py stable_ctx와 같은 기준).
CREATE VIEW robotable_service.problem_agreed AS
SELECT a.* FROM robotable_service.problem a
 WHERE a.pass = 'a' AND EXISTS (SELECT 1 FROM robotable_service.problem b
   WHERE b.round_id = a.round_id AND b.pass = 'b' AND b.type = a.type AND b.step_idx && a.step_idx);

-- 11. 점진 재분할: 빠진 단계·섞인 단계에서 고른 작은 구간을 KTS 경계 1개 -> 2개 -> 3개로 한 단계씩 나눈다.
--     단계마다 새 작은 구간을 라벨하고 확인 호출(verify)이 '고쳤다'고 하면 채택하고 멈춘다.
--     문제 하나가 단계 여러 개를 짚으면 단계마다 구간 하나씩 따로 나눈다(402 bfb2 클립: 단계 22·23·27).
--     조각 라벨이 모두 같으면(동사·대상이 같음, 402 loop.py same) 확인 호출 없이 '못 고침'으로 보고 다음 k로 간다.
CREATE TABLE robotable_service.resplit (
 id uuid PRIMARY KEY,
 problem_id uuid NOT NULL REFERENCES robotable_service.problem(id),
 segment_id uuid NOT NULL REFERENCES robotable_service.segment(id),
 k integer NOT NULL CHECK(k >= 1),
 verify_call_id uuid,
 verify_purpose text NOT NULL GENERATED ALWAYS AS ('verify') STORED,
 -- 확인 호출 안에서 이 시도의 사례 번호(402 verify 프롬프트의 case n)
 verify_case integer CHECK(verify_case >= 1),
 -- same_labels: 조각 라벨이 모두 같아 확인 호출 없이 '못 고침'
 unverified_reason text CHECK(unverified_reason = 'same_labels'),
 fixed boolean,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(problem_id, segment_id, k),
 FOREIGN KEY(verify_call_id, verify_purpose) REFERENCES robotable_service.model_call(id, purpose),
 CHECK((verify_call_id IS NULL) = (verify_case IS NULL)),
 CHECK(verify_call_id IS NULL OR unverified_reason IS NULL),
 CHECK((fixed IS NULL) = (verify_call_id IS NULL AND unverified_reason IS NULL)),
 CHECK(unverified_reason IS NULL OR fixed = false)
);
-- 재분할 조각과, 이번 시도의 라벨 호출이 그 조각에 낸 라벨.
CREATE TABLE robotable_service.resplit_part (
 resplit_id uuid NOT NULL REFERENCES robotable_service.resplit(id),
 idx integer NOT NULL CHECK(idx >= 0),
 segment_id uuid NOT NULL REFERENCES robotable_service.segment(id),
 label_id uuid,
 PRIMARY KEY(resplit_id, idx),
 FOREIGN KEY(label_id, segment_id) REFERENCES robotable_service.segment_label(id, segment_id)
);

-- 11-2. 문제 처리 기록: 두 번 다 짚은 문제의 단계마다 루프가 무엇을 했고 결과가 어땠는지.
--   resplit(점진 재분할) · regroup(그 단계를 다시 묶기, 섞인 단계) · merge(이웃 단계 합치기, 같은 단계가 나뉨)
--   review(사람 확인으로 보냄) · skip(손대지 않음: 나눌 구간이 너무 짧음, 합칠 이웃이 없음, 같은 단계를 다른 문제가 이미 다룸 등)
CREATE TABLE robotable_service.problem_action (
 problem_id uuid NOT NULL REFERENCES robotable_service.problem(id),
 step_idx integer NOT NULL CHECK(step_idx >= 0),
 action text NOT NULL CHECK(action IN ('resplit','regroup','merge','review','skip')),
 -- changed: 다음 세트에 반영 · unchanged: 시도했지만 그대로 · sent_to_review: 사람 확인 목록으로
 outcome text NOT NULL CHECK(outcome IN ('changed','unchanged','sent_to_review')),
 call_id uuid,
 call_purpose text GENERATED ALWAYS AS (CASE WHEN call_id IS NOT NULL THEN 'group' END) STORED,
 note text,
 PRIMARY KEY(problem_id, step_idx),
 -- 다시 묶기에 쓴 묶기 호출
 FOREIGN KEY(call_id, call_purpose) REFERENCES robotable_service.model_call(id, purpose),
 CHECK((action = 'regroup') <= (call_id IS NOT NULL)),
 CHECK(action <> 'skip' OR outcome = 'unchanged'),
 CHECK(action <> 'review' OR outcome = 'sent_to_review')
);

-- 12. 사람 확인 목록: 루프가 고치지 못한 곳.
CREATE TABLE robotable_service.review_item (
 id uuid PRIMARY KEY,
 pipeline_run_id uuid NOT NULL REFERENCES robotable_service.pipeline_run(id),
 round_id uuid REFERENCES robotable_service.context_round(id),
 problem_id uuid REFERENCES robotable_service.problem(id),
 start_ms integer NOT NULL CHECK(start_ms >= 0), end_ms integer NOT NULL,
 -- no_signal: 3단계까지 나눠도 확인 통과 없음 · too_short: 더 나눌 수 없음 · repeat: 같은 문제를 다시 짚음(맴돌기 금지)
 -- order: 순서 모순(나누지 않고 사람에게) · time_budget·max_rounds: 루프 한계에 걸림
 reason text NOT NULL CHECK(reason IN ('no_signal','too_short','repeat','order','time_budget','max_rounds')),
 why text,
 state text NOT NULL DEFAULT 'open' CHECK(state IN ('open','resolved')),
 resolved_by text, resolved_at timestamptz,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK(end_ms > start_ms),
 CHECK(reason NOT IN ('no_signal','too_short','repeat','order') OR problem_id IS NOT NULL),
 CHECK((state = 'resolved') = (resolved_by IS NOT NULL AND resolved_at IS NOT NULL))
);

-- 시험 실행에서 자유 서술이 빠진 곳. 운용 쓰기 경로에 검사를 넣지 않으려고, 필수 여부는 쓰기 때가 아니라 이 뷰로 점검한다.
CREATE VIEW robotable_service.test_record_gap AS
SELECT r.id AS pipeline_run_id, 'segment_label.description'::text AS field, s.start_ms::text AS item
  FROM robotable_service.pipeline_run r
  JOIN robotable_service.segment s ON s.pipeline_run_id = r.id
  JOIN robotable_service.segment_label l ON l.segment_id = s.id AND l.source = 'ai' AND NOT l.missing
 WHERE r.record_mode = 'test' AND (l.description IS NULL OR btrim(l.description) = '')
   -- 세트나 재분할 조각이 실제로 쓰는 라벨만 본다(한 구간에 라벨이 여러 개일 수 있음).
   AND (EXISTS (SELECT 1 FROM robotable_service.set_segment m WHERE m.label_id = l.id)
        OR EXISTS (SELECT 1 FROM robotable_service.resplit_part rp WHERE rp.label_id = l.id))
UNION ALL
SELECT r.id, 'problem.why', cr.round_no || p.pass || p.ord
  FROM robotable_service.pipeline_run r
  JOIN robotable_service.context_round cr ON cr.pipeline_run_id = r.id
  JOIN robotable_service.problem p ON p.round_id = cr.id
 WHERE r.record_mode = 'test' AND (p.why IS NULL OR btrim(p.why) = '')
UNION ALL
SELECT r.id, 'review_item.why', ri.start_ms::text
  FROM robotable_service.pipeline_run r
  JOIN robotable_service.review_item ri ON ri.pipeline_run_id = r.id
 WHERE r.record_mode = 'test' AND (ri.why IS NULL OR btrim(ri.why) = '');

-- ---------------------------------------------------------------- 트리거: DB가 스스로 지키는 규칙
CREATE FUNCTION robotable_service.stage_rank(s text) RETURNS integer IMMUTABLE LANGUAGE sql AS
$$ SELECT array_position(ARRAY['embed','segment','label','group','context'], s) $$;

-- v1.5: 판정 트리거(verdict)·정리 함수(purge)가 트랜잭션 안에서만 켜는 표시. 이 표시가 있을 때만
-- 보존 상태 변경·봉인된 행 삭제를 허용한다. set_config(..., true)라서 트랜잭션이 끝나면 꺼진다.
CREATE FUNCTION robotable_service.in_mode(m text, run uuid) RETURNS boolean STABLE LANGUAGE sql AS
$$ SELECT coalesce(current_setting('robotable.' || m, true) = run::text, false) $$;

-- 단계 순서와, 단계를 끝낼 때 갖춰야 할 결과.
CREATE FUNCTION robotable_service.stage_run_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v1 uuid; r robotable_service.pipeline_run%ROWTYPE; ep bigint;
BEGIN
 -- v1.5: 끝난 실행의 단계는 움직이지 않고, 상한을 넘은 attempt는 단계를 진행할 수 없다.
 IF TG_OP = 'UPDATE' AND NEW.state IN ('running','succeeded') AND NEW.state IS DISTINCT FROM OLD.state THEN
  SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = NEW.pipeline_run_id;
  IF r.state <> 'running' THEN
   RAISE EXCEPTION 'run is finished (%); stages cannot move', r.state USING ERRCODE = 'check_violation';
  END IF;
  SELECT epoch INTO ep FROM robotable_service.attempt WHERE id = NEW.attempt_id;
  IF ep > r.max_attempts THEN
   RAISE EXCEPTION 'retry_exhausted: attempt epoch % exceeds max_attempts %', ep, r.max_attempts USING ERRCODE = 'check_violation';
  END IF;
 END IF;
 IF TG_OP = 'UPDATE' AND OLD.state = 'succeeded' AND NEW.state <> 'succeeded' THEN
  RAISE EXCEPTION 'stage % already succeeded', NEW.stage USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.state IN ('running','succeeded') AND robotable_service.stage_rank(NEW.stage) > 1 AND NOT EXISTS (
   SELECT 1 FROM robotable_service.stage_run p
    WHERE p.pipeline_run_id = NEW.pipeline_run_id AND p.state = 'succeeded'
      AND robotable_service.stage_rank(p.stage) = robotable_service.stage_rank(NEW.stage) - 1) THEN
  RAISE EXCEPTION 'stage % needs the previous stage to succeed first', NEW.stage USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.state = 'succeeded' AND (TG_OP = 'INSERT' OR OLD.state <> 'succeeded') THEN
  SELECT id INTO v1 FROM robotable_service.segment_set WHERE pipeline_run_id = NEW.pipeline_run_id AND version = 1;
  IF NEW.stage = 'embed' AND NOT EXISTS (SELECT 1 FROM robotable_service.run_file
      WHERE pipeline_run_id = NEW.pipeline_run_id AND kind = 'embedding') THEN
   RAISE EXCEPTION 'embed stage needs an embedding file' USING ERRCODE = 'check_violation';
  ELSIF NEW.stage = 'segment' AND NOT EXISTS (SELECT 1 FROM robotable_service.set_segment WHERE set_id = v1) THEN
   RAISE EXCEPTION 'segment stage needs segment set version 1' USING ERRCODE = 'check_violation';
  -- 라벨 호출을 안 한 구간이 남으면 끝낼 수 없다. 호출했지만 답에 빠진 구간은 missing 라벨로 남기고 넘어갈 수 있다.
  ELSIF NEW.stage = 'label' AND EXISTS (SELECT 1 FROM robotable_service.set_segment ss WHERE ss.set_id = v1 AND ss.label_id IS NULL) THEN
   RAISE EXCEPTION 'label stage has unlabeled segments' USING ERRCODE = 'check_violation';
  ELSIF NEW.stage = 'group' AND NOT EXISTS (SELECT 1 FROM robotable_service.segment_set WHERE id = v1 AND sealed_at IS NOT NULL) THEN
   RAISE EXCEPTION 'group stage needs segment set version 1 sealed with steps' USING ERRCODE = 'check_violation';
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER stage_run_guard BEFORE INSERT OR UPDATE ON robotable_service.stage_run
 FOR EACH ROW EXECUTE FUNCTION robotable_service.stage_run_guard();

-- 기록 범위(시험·운용)는 실행을 만들 때 정하고 바꾸지 않는다. pipeline_run 갱신 때만 걸리므로 다른 쓰기 경로에는 영향이 없다.
-- 실행을 끝낼 때: succeeded는 마지막 회차 통과 + 열린 사람 확인 없음, needs_review는 열린 사람 확인이 있어야 한다.
-- 둘 다 최종 세트(final_set_id)는 이 실행에서 마지막으로 봉인한 세트여야 한다.
CREATE FUNCTION robotable_service.pipeline_run_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE last_state text; open_n integer; last_set uuid;
BEGIN
 IF NEW.record_mode <> OLD.record_mode THEN
  RAISE EXCEPTION 'record_mode is fixed when the run is created' USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.min_len_ms <> OLD.min_len_ms OR NEW.max_resplit_steps <> OLD.max_resplit_steps OR NEW.max_rounds <> OLD.max_rounds
    OR NEW.time_budget_ms IS DISTINCT FROM OLD.time_budget_ms OR NEW.config_sha256 <> OLD.config_sha256 OR NEW.duration_ms <> OLD.duration_ms
    OR NEW.max_attempts <> OLD.max_attempts OR NEW.max_call_tries <> OLD.max_call_tries THEN
  RAISE EXCEPTION 'run settings are fixed when the run is created' USING ERRCODE = 'check_violation';
 END IF;
 -- v1.5 보존 상태는 판정(run_verdict) 트리거만 바꾼다.
 IF NEW.retention <> OLD.retention AND NOT robotable_service.in_mode('verdict', NEW.id) THEN
  RAISE EXCEPTION 'retention changes only through run_verdict' USING ERRCODE = 'check_violation';
 END IF;
 -- v1.5 정리(purge_run) 중에는 최종 세트 연결만 끊을 수 있다(세트를 지우기 위해).
 IF robotable_service.in_mode('purging', NEW.id) THEN
  IF NEW.final_set_id IS NOT NULL OR NEW.state <> OLD.state OR NEW.retention <> 'discarded' THEN
   RAISE EXCEPTION 'purge may only detach final_set_id of a discarded run' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
 END IF;
 -- v1.5 끝난 실행은 다시 열거나 다른 결과로 바꿀 수 없다.
 IF OLD.state <> 'running' AND (NEW.state <> OLD.state OR NEW.error_code IS DISTINCT FROM OLD.error_code) THEN
  RAISE EXCEPTION 'run is finished (%)', OLD.state USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.state IN ('succeeded','needs_review') AND OLD.state = 'running' THEN
  SELECT state INTO last_state FROM robotable_service.context_round WHERE pipeline_run_id = NEW.id ORDER BY round_no DESC LIMIT 1;
  SELECT count(*) INTO open_n FROM robotable_service.review_item WHERE pipeline_run_id = NEW.id AND state = 'open';
  IF NEW.state = 'succeeded' AND (last_state IS DISTINCT FROM 'passed' OR open_n > 0) THEN
   RAISE EXCEPTION 'run can succeed only after a passed context round with no open review items' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.state = 'needs_review' AND (last_state IS NULL OR last_state IN ('running','failed') OR open_n = 0) THEN
   RAISE EXCEPTION 'needs_review needs a finished context round and open review items' USING ERRCODE = 'check_violation';
  END IF;
  SELECT id INTO last_set FROM robotable_service.segment_set WHERE pipeline_run_id = NEW.id AND sealed_at IS NOT NULL ORDER BY version DESC LIMIT 1;
  IF NEW.final_set_id IS DISTINCT FROM last_set THEN
   RAISE EXCEPTION 'final_set_id must be the last sealed segment set of the run' USING ERRCODE = 'check_violation';
  END IF;
 ELSIF NEW.final_set_id IS DISTINCT FROM OLD.final_set_id THEN
  RAISE EXCEPTION 'final_set_id is set only when the run finishes' USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER pipeline_run_guard BEFORE UPDATE ON robotable_service.pipeline_run
 FOR EACH ROW EXECUTE FUNCTION robotable_service.pipeline_run_guard();

-- 구간: 영상 안, 최소 길이 이상. 재분할 구간은 나뉘기 전 구간 안에 있어야 한다. 만든 뒤에는 고칠 수 없다.
CREATE FUNCTION robotable_service.segment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r robotable_service.pipeline_run%ROWTYPE; p robotable_service.segment%ROWTYPE;
BEGIN
 IF TG_OP = 'UPDATE' THEN
  RAISE EXCEPTION 'segments are immutable' USING ERRCODE = 'check_violation';
 END IF;
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = NEW.pipeline_run_id;
 IF NEW.end_ms > r.duration_ms THEN
  RAISE EXCEPTION 'segment ends after the video (% > %)', NEW.end_ms, r.duration_ms USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.end_ms - NEW.start_ms < r.min_len_ms THEN
  RAISE EXCEPTION 'segment shorter than min_len_ms %', r.min_len_ms USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.split_from_id IS NOT NULL THEN
  SELECT * INTO p FROM robotable_service.segment WHERE id = NEW.split_from_id;
  IF p.pipeline_run_id <> NEW.pipeline_run_id OR NEW.start_ms < p.start_ms OR NEW.end_ms > p.end_ms
     OR (NEW.start_ms = p.start_ms AND NEW.end_ms = p.end_ms) THEN
   RAISE EXCEPTION 'resplit segment must lie strictly inside the segment it was split from' USING ERRCODE = 'check_violation';
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER segment_guard BEFORE INSERT OR UPDATE ON robotable_service.segment
 FOR EACH ROW EXECUTE FUNCTION robotable_service.segment_guard();

-- 봉인된 세트에는 구간·단계를 더하거나 고칠 수 없다.
CREATE FUNCTION robotable_service.set_member_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid uuid := CASE WHEN TG_OP = 'DELETE' THEN OLD.set_id ELSE NEW.set_id END;
BEGIN
 -- v1.5: 폐기 정리(purge_run) 중에만 봉인된 세트의 행을 지울 수 있다.
 IF TG_OP = 'DELETE' AND robotable_service.in_mode('purging', (SELECT pipeline_run_id FROM robotable_service.segment_set WHERE id = sid)) THEN
  RETURN OLD;
 END IF;
 IF EXISTS (SELECT 1 FROM robotable_service.segment_set WHERE id = sid AND sealed_at IS NOT NULL)
    OR (TG_OP <> 'INSERT' AND EXISTS (SELECT 1 FROM robotable_service.segment_set WHERE id = OLD.set_id AND sealed_at IS NOT NULL)) THEN
  RAISE EXCEPTION 'segment set % is sealed', sid USING ERRCODE = 'check_violation';
 END IF;
 -- PL/pgSQL은 AND를 앞에서 끊지 않으므로 step 행에서 NEW.segment_id를 읽지 않게 IF를 나눈다.
 IF TG_TABLE_NAME = 'set_segment' AND TG_OP <> 'DELETE' THEN
  IF NOT EXISTS (SELECT 1 FROM robotable_service.segment s JOIN robotable_service.segment_set ss ON ss.id = NEW.set_id
                  WHERE s.id = NEW.segment_id AND s.pipeline_run_id = ss.pipeline_run_id) THEN
   RAISE EXCEPTION 'segment belongs to another run' USING ERRCODE = 'check_violation';
  END IF;
 END IF;
 RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;
CREATE TRIGGER set_segment_guard BEFORE INSERT OR UPDATE OR DELETE ON robotable_service.set_segment
 FOR EACH ROW EXECUTE FUNCTION robotable_service.set_member_guard();
CREATE TRIGGER step_guard BEFORE INSERT OR UPDATE OR DELETE ON robotable_service.step
 FOR EACH ROW EXECUTE FUNCTION robotable_service.set_member_guard();

-- 봉인: 구간이 영상 처음부터 끝까지 빈틈·겹침 없이 이어지고, 단계가 구간을 빈틈 없이 덮어야 한다.
-- 맴돌기 금지(합치기 금지): 새 버전의 구간은 부모 세트에 있던 구간이거나, 부모 세트 구간을 나눈 구간이어야 한다.
-- 그래서 한 번 나눈 경계를 다시 합친 구간은 들어올 수 없다(단계를 합치는 것은 된다).
CREATE FUNCTION robotable_service.segment_set_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE dur integer; bad text; n integer;
BEGIN
 IF OLD.sealed_at IS NOT NULL THEN
  RAISE EXCEPTION 'segment set % is sealed', OLD.id USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.sealed_at IS NULL THEN RETURN NEW; END IF;
 SELECT duration_ms INTO dur FROM robotable_service.pipeline_run WHERE id = NEW.pipeline_run_id;
 SELECT count(*) INTO n FROM robotable_service.set_segment WHERE set_id = NEW.id;
 SELECT string_agg(format('idx %s', idx), ', ') INTO bad FROM (
   SELECT m.idx, s.start_ms, s.end_ms,
          lag(s.end_ms) OVER (ORDER BY m.idx) AS prev_end, row_number() OVER (ORDER BY m.idx) - 1 AS rn
     FROM robotable_service.set_segment m JOIN robotable_service.segment s ON s.id = m.segment_id WHERE m.set_id = NEW.id) x
  WHERE x.idx <> x.rn OR (x.prev_end IS NULL AND x.start_ms <> 0) OR (x.prev_end IS NOT NULL AND x.start_ms <> x.prev_end);
 IF n = 0 OR bad IS NOT NULL OR (SELECT s.end_ms FROM robotable_service.set_segment m JOIN robotable_service.segment s ON s.id = m.segment_id
     WHERE m.set_id = NEW.id ORDER BY m.idx DESC LIMIT 1) <> dur THEN
  RAISE EXCEPTION 'segments of set % must cover 0..% without gaps or overlaps (%)', NEW.id, dur, coalesce(bad, 'end') USING ERRCODE = 'check_violation';
 END IF;
 IF EXISTS (SELECT 1 FROM robotable_service.set_segment WHERE set_id = NEW.id AND label_id IS NULL) THEN
  RAISE EXCEPTION 'every segment of set % must point to the label it uses', NEW.id USING ERRCODE = 'check_violation';
 END IF;
 SELECT string_agg(format('step %s', idx), ', ') INTO bad FROM (
   SELECT idx, first_idx, last_idx, lag(last_idx) OVER (ORDER BY idx) AS prev_last, row_number() OVER (ORDER BY idx) - 1 AS rn
     FROM robotable_service.step WHERE set_id = NEW.id) x
  WHERE x.idx <> x.rn OR (x.prev_last IS NULL AND x.first_idx <> 0) OR (x.prev_last IS NOT NULL AND x.first_idx <> x.prev_last + 1);
 IF bad IS NOT NULL OR coalesce((SELECT max(last_idx) FROM robotable_service.step WHERE set_id = NEW.id), -1) <> n - 1 THEN
  RAISE EXCEPTION 'steps of set % must cover segments 0..% in order (%)', NEW.id, n - 1, coalesce(bad, 'missing steps') USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.parent_id IS NOT NULL AND EXISTS (
   SELECT 1 FROM robotable_service.set_segment m JOIN robotable_service.segment s ON s.id = m.segment_id
    WHERE m.set_id = NEW.id
      AND NOT EXISTS (SELECT 1 FROM robotable_service.set_segment p WHERE p.set_id = NEW.parent_id AND p.segment_id = s.id)
      AND NOT EXISTS (SELECT 1 FROM robotable_service.set_segment p WHERE p.set_id = NEW.parent_id AND p.segment_id = s.split_from_id)) THEN
  RAISE EXCEPTION 'set % has a segment that is neither kept nor split from the parent set (merging split boundaries is not allowed)', NEW.id
   USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER segment_set_guard BEFORE UPDATE ON robotable_service.segment_set
 FOR EACH ROW EXECUTE FUNCTION robotable_service.segment_set_guard();

-- 맥락 분석 회차: 입력 세트는 봉인돼 있어야 하고, 회차는 1씩 차례로, 회차 상한·시간 상한 안에서만 연다.
-- a·b 호출은 같은 실행·같은 회차의 맥락 분석 성공 호출이어야 한다.
CREATE FUNCTION robotable_service.context_round_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r robotable_service.pipeline_run%ROWTYPE; prev text; used bigint; c robotable_service.model_call%ROWTYPE; cid uuid; want char(1);
BEGIN
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = NEW.pipeline_run_id;
 IF TG_OP = 'INSERT' THEN
  IF NOT EXISTS (SELECT 1 FROM robotable_service.segment_set WHERE id = NEW.input_set_id AND pipeline_run_id = NEW.pipeline_run_id AND sealed_at IS NOT NULL) THEN
   RAISE EXCEPTION 'context round input set must be a sealed set of the same run' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.round_no > 0 THEN
   SELECT state INTO prev FROM robotable_service.context_round WHERE pipeline_run_id = NEW.pipeline_run_id AND round_no = NEW.round_no - 1;
   IF prev IS DISTINCT FROM 'revised' THEN
    RAISE EXCEPTION 'round % needs round % revised first', NEW.round_no, NEW.round_no - 1 USING ERRCODE = 'check_violation';
   END IF;
  END IF;
  IF NEW.round_no > r.max_rounds THEN
   RAISE EXCEPTION 'round % exceeds max_rounds %', NEW.round_no, r.max_rounds USING ERRCODE = 'check_violation';
  END IF;
  SELECT coalesce(sum(elapsed_ms), 0) INTO used FROM robotable_service.model_call WHERE pipeline_run_id = NEW.pipeline_run_id AND round_no >= 1;
  IF r.time_budget_ms IS NOT NULL AND used >= r.time_budget_ms THEN
   RAISE EXCEPTION 'time budget exceeded (% of % ms used by loop calls)', used, r.time_budget_ms USING ERRCODE = 'check_violation';
  END IF;
 ELSIF OLD.state <> 'running' THEN
  RAISE EXCEPTION 'context round % is finished', OLD.round_no USING ERRCODE = 'check_violation';
 END IF;
 FOREACH cid IN ARRAY ARRAY[NEW.call_a_id, NEW.call_b_id] LOOP
  CONTINUE WHEN cid IS NULL;
  want := CASE WHEN cid = NEW.call_a_id THEN 'a' ELSE 'b' END;
  SELECT * INTO c FROM robotable_service.model_call WHERE id = cid;
  IF c.pipeline_run_id <> NEW.pipeline_run_id OR c.round_no <> NEW.round_no OR c.pass <> want OR c.state <> 'succeeded' THEN
   RAISE EXCEPTION 'context call % must be a succeeded pass-% call of round %', cid, want, NEW.round_no USING ERRCODE = 'check_violation';
  END IF;
 END LOOP;
 IF NEW.state = 'passed' AND EXISTS (SELECT 1 FROM robotable_service.problem_agreed WHERE round_id = NEW.id) THEN
  RAISE EXCEPTION 'round has agreed problems; it cannot pass' USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER context_round_guard BEFORE INSERT OR UPDATE ON robotable_service.context_round
 FOR EACH ROW EXECUTE FUNCTION robotable_service.context_round_guard();

-- 문제: 단계 번호가 입력 세트에 있어야 하고, 시간 범위는 그 단계들에서 계산해 채운다. 적은 뒤에는 고칠 수 없다.
CREATE FUNCTION robotable_service.problem_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_set uuid; n integer; s integer; e integer;
BEGIN
 IF TG_OP = 'UPDATE' THEN
  RAISE EXCEPTION 'problems are immutable' USING ERRCODE = 'check_violation';
 END IF;
 SELECT input_set_id INTO v_set FROM robotable_service.context_round WHERE id = NEW.round_id;
 SELECT count(*), min(sg.start_ms), max(sg.end_ms) INTO n, s, e
   FROM robotable_service.step st
   JOIN robotable_service.set_segment m ON m.set_id = st.set_id AND m.idx BETWEEN st.first_idx AND st.last_idx
   JOIN robotable_service.segment sg ON sg.id = m.segment_id
  WHERE st.set_id = v_set AND st.idx = ANY(NEW.step_idx);
 IF n = 0 OR (SELECT count(*) FROM robotable_service.step st WHERE st.set_id = v_set AND st.idx = ANY(NEW.step_idx))
           <> (SELECT count(DISTINCT x) FROM unnest(NEW.step_idx) x) THEN
  RAISE EXCEPTION 'problem refers to steps not in the input set' USING ERRCODE = 'check_violation';
 END IF;
 NEW.start_ms := s; NEW.end_ms := e;
 RETURN NEW;
END $$;
CREATE TRIGGER problem_guard BEFORE INSERT OR UPDATE ON robotable_service.problem
 FOR EACH ROW EXECUTE FUNCTION robotable_service.problem_guard();

-- 점진 재분할 규칙.
--  * 두 번 다 짚은(problem_agreed) 빠진 단계·섞인 단계만 나눈다. 순서 모순은 나누지 않고 사람 확인으로 보낸다.
--  * 나눌 구간은 입력 세트에 있고 문제 단계 안에 있으며, 최소 길이의 두 배 이상이다.
--  * k는 1부터 한 단계씩. 앞 단계가 확인을 마쳤고 '못 고침'일 때만 다음 단계로 간다. 상한은 max_resplit_steps.
--  * 맴돌기 금지: 앞 회차에서 같은 유형·겹치는 시간 범위의 문제를 이미 나눠 봤으면, 다시 나누지 않고 사람 확인(repeat)으로 보낸다.
CREATE FUNCTION robotable_service.resplit_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p robotable_service.problem%ROWTYPE; cr robotable_service.context_round%ROWTYPE; r robotable_service.pipeline_run%ROWTYPE;
        sg robotable_service.segment%ROWTYPE; prev_fixed boolean; prev_seen boolean;
        n integer; ps integer; pe integer; gaps integer; unlabeled integer; differ integer;
BEGIN
 IF TG_OP = 'UPDATE' THEN
  IF OLD.fixed IS NOT NULL OR NEW.problem_id <> OLD.problem_id OR NEW.segment_id <> OLD.segment_id OR NEW.k <> OLD.k THEN
   RAISE EXCEPTION 'resplit result is final' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.fixed IS NULL THEN RETURN NEW; END IF;
  IF NEW.verify_call_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM robotable_service.model_call
      WHERE id = NEW.verify_call_id AND state = 'succeeded' AND round_no = (SELECT round_no + 1 FROM robotable_service.context_round c
        JOIN robotable_service.problem pp ON pp.round_id = c.id WHERE pp.id = NEW.problem_id)) THEN
   RAISE EXCEPTION 'verify call must be a succeeded call of the loop round' USING ERRCODE = 'check_violation';
  END IF;
  -- 결과를 적기 전에: 조각 k+1개가 나뉜 구간을 빈틈 없이 차례로 덮고, 모든 조각에 이번 시도의 라벨이 있어야 한다.
  SELECT * INTO sg FROM robotable_service.segment WHERE id = NEW.segment_id;
  SELECT count(*), min(x.start_ms), max(x.end_ms), count(*) FILTER (WHERE x.prev_end IS NOT NULL AND x.start_ms <> x.prev_end),
         count(*) FILTER (WHERE x.label_id IS NULL),
         count(*) FILTER (WHERE x.prev_end IS NOT NULL AND (x.verb IS DISTINCT FROM x.prev_verb OR x.object IS DISTINCT FROM x.prev_object))
    INTO n, ps, pe, gaps, unlabeled, differ
    FROM (SELECT s.start_ms, s.end_ms, rp.label_id, l.verb, l.object,
                 lag(s.end_ms) OVER (ORDER BY rp.idx) AS prev_end, lag(l.verb) OVER (ORDER BY rp.idx) AS prev_verb,
                 lag(l.object) OVER (ORDER BY rp.idx) AS prev_object
            FROM robotable_service.resplit_part rp JOIN robotable_service.segment s ON s.id = rp.segment_id
            LEFT JOIN robotable_service.segment_label l ON l.id = rp.label_id
           WHERE rp.resplit_id = NEW.id) x;
  IF n <> NEW.k + 1 OR ps <> sg.start_ms OR pe <> sg.end_ms OR gaps > 0 THEN
   RAISE EXCEPTION 'resplit k=% needs % parts covering %..% in order before verification', NEW.k, NEW.k + 1, sg.start_ms, sg.end_ms
    USING ERRCODE = 'check_violation';
  END IF;
  IF unlabeled > 0 THEN
   RAISE EXCEPTION 'resplit parts must be labeled before verification' USING ERRCODE = 'check_violation';
  END IF;
  -- 확인 없이 '못 고침'은 조각 라벨이 정말 모두 같을 때만(동사·대상, 402 loop.py same). 다르면 확인 호출을 해야 한다.
  IF NEW.unverified_reason = 'same_labels' AND differ > 0 THEN
   RAISE EXCEPTION 'parts have different labels; a verify call is required' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
 END IF;
 SELECT * INTO p FROM robotable_service.problem WHERE id = NEW.problem_id;
 SELECT * INTO cr FROM robotable_service.context_round WHERE id = p.round_id;
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = cr.pipeline_run_id;
 SELECT * INTO sg FROM robotable_service.segment WHERE id = NEW.segment_id;
 IF NOT EXISTS (SELECT 1 FROM robotable_service.problem_agreed WHERE id = p.id) OR p.type NOT IN ('missing','mixed') THEN
  RAISE EXCEPTION 'only agreed missing/mixed problems are re-split' USING ERRCODE = 'check_violation';
 END IF;
 IF NOT EXISTS (SELECT 1 FROM robotable_service.set_segment WHERE set_id = cr.input_set_id AND segment_id = sg.id)
    OR sg.start_ms < p.start_ms OR sg.end_ms > p.end_ms THEN
  RAISE EXCEPTION 'resplit target must be a segment of the problem steps in the input set' USING ERRCODE = 'check_violation';
 END IF;
 IF sg.end_ms - sg.start_ms < 2 * r.min_len_ms THEN
  RAISE EXCEPTION 'segment too short to split (needs % ms)', 2 * r.min_len_ms USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.k > r.max_resplit_steps THEN
  RAISE EXCEPTION 'k % exceeds max_resplit_steps %', NEW.k, r.max_resplit_steps USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.k > 1 THEN
  SELECT fixed INTO prev_fixed FROM robotable_service.resplit WHERE problem_id = NEW.problem_id AND k = NEW.k - 1 AND segment_id = NEW.segment_id;
  IF prev_fixed IS DISTINCT FROM false THEN
   RAISE EXCEPTION 'step k=% needs k=% verified as not fixed first', NEW.k, NEW.k - 1 USING ERRCODE = 'check_violation';
  END IF;
 ELSE
  SELECT EXISTS (SELECT 1 FROM robotable_service.resplit x
     JOIN robotable_service.problem q ON q.id = x.problem_id
     JOIN robotable_service.context_round qr ON qr.id = q.round_id
    WHERE qr.pipeline_run_id = cr.pipeline_run_id AND qr.round_no < cr.round_no
      AND q.type = p.type AND q.start_ms < p.end_ms AND p.start_ms < q.end_ms) INTO prev_seen;
  IF prev_seen THEN
   RAISE EXCEPTION 'repeat: the same problem was already re-split in an earlier round; send it to review' USING ERRCODE = 'check_violation';
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER resplit_guard BEFORE INSERT OR UPDATE ON robotable_service.resplit
 FOR EACH ROW EXECUTE FUNCTION robotable_service.resplit_guard();

CREATE UNIQUE INDEX resplit_verify_case_once ON robotable_service.resplit(verify_call_id, verify_case) WHERE verify_call_id IS NOT NULL;

-- 재분할 조각: 나뉜 구간에서 나온 구간이어야 한다. 결과를 적기 전에는 라벨만 채울 수 있고, 적은 뒤에는 고칠 수 없다.
-- 조각 라벨은 이 회차(문제 회차 + 1)의 라벨 호출이 낸 것이어야 한다.
CREATE FUNCTION robotable_service.resplit_part_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 -- v1.5: 폐기 정리(purge_run) 중에만 지울 수 있다.
 IF TG_OP = 'DELETE' AND robotable_service.in_mode('purging', (SELECT cr.pipeline_run_id FROM robotable_service.resplit x
     JOIN robotable_service.problem p ON p.id = x.problem_id JOIN robotable_service.context_round cr ON cr.id = p.round_id
    WHERE x.id = OLD.resplit_id)) THEN
  RETURN OLD;
 END IF;
 IF TG_OP = 'DELETE' OR EXISTS (SELECT 1 FROM robotable_service.resplit WHERE id = NEW.resplit_id AND fixed IS NOT NULL) THEN
  RAISE EXCEPTION 'resplit parts are fixed once verified' USING ERRCODE = 'check_violation';
 END IF;
 IF TG_OP = 'UPDATE' AND (NEW.resplit_id <> OLD.resplit_id OR NEW.idx <> OLD.idx OR NEW.segment_id <> OLD.segment_id OR OLD.label_id IS NOT NULL) THEN
  RAISE EXCEPTION 'only a missing part label can be filled in' USING ERRCODE = 'check_violation';
 END IF;
 IF NOT EXISTS (SELECT 1 FROM robotable_service.segment s JOIN robotable_service.resplit x ON x.id = NEW.resplit_id
     WHERE s.id = NEW.segment_id AND s.split_from_id = x.segment_id) THEN
  RAISE EXCEPTION 'resplit part must be split from the target segment' USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.label_id IS NOT NULL AND NOT EXISTS (
   SELECT 1 FROM robotable_service.segment_label l
     JOIN robotable_service.model_call c ON c.id = l.call_id
     JOIN robotable_service.resplit x ON x.id = NEW.resplit_id
     JOIN robotable_service.problem p ON p.id = x.problem_id
     JOIN robotable_service.context_round cr ON cr.id = p.round_id
    WHERE l.id = NEW.label_id AND c.round_no = cr.round_no + 1) THEN
  RAISE EXCEPTION 'resplit part label must come from a label call of the loop round' USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER resplit_part_guard BEFORE INSERT OR UPDATE OR DELETE ON robotable_service.resplit_part
 FOR EACH ROW EXECUTE FUNCTION robotable_service.resplit_part_guard();

-- 문제 처리 기록 규칙: 두 번 다 짚은 문제의, 그 문제가 짚은 단계에만 적는다. 유형마다 할 수 있는 처리가 정해져 있다.
--  missing: resplit·review·skip · mixed: regroup·resplit·review·skip · redundant: merge·skip · order: review
--  resplit은 그 문제의 재분할 기록이, review는 그 문제에 연결된 사람 확인이 있어야 한다.
CREATE FUNCTION robotable_service.problem_action_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p robotable_service.problem%ROWTYPE;
BEGIN
 IF TG_OP = 'UPDATE' THEN
  RAISE EXCEPTION 'problem actions are immutable' USING ERRCODE = 'check_violation';
 END IF;
 SELECT * INTO p FROM robotable_service.problem WHERE id = NEW.problem_id;
 IF NOT EXISTS (SELECT 1 FROM robotable_service.problem_agreed WHERE id = p.id) OR NOT (NEW.step_idx = ANY(p.step_idx)) THEN
  RAISE EXCEPTION 'actions are recorded only for steps of agreed problems' USING ERRCODE = 'check_violation';
 END IF;
 IF NOT (NEW.action = ANY(CASE p.type WHEN 'missing' THEN ARRAY['resplit','review','skip'] WHEN 'mixed' THEN ARRAY['regroup','resplit','review','skip']
                                      WHEN 'redundant' THEN ARRAY['merge','skip'] ELSE ARRAY['review'] END)) THEN
  RAISE EXCEPTION '% problem cannot be handled by %', p.type, NEW.action USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.action = 'resplit' AND NOT EXISTS (SELECT 1 FROM robotable_service.resplit WHERE problem_id = p.id) THEN
  RAISE EXCEPTION 'resplit action needs resplit records' USING ERRCODE = 'check_violation';
 END IF;
 IF (NEW.action = 'review' OR NEW.outcome = 'sent_to_review') AND NOT EXISTS (SELECT 1 FROM robotable_service.review_item WHERE problem_id = p.id) THEN
  RAISE EXCEPTION 'review outcome needs a review item linked to the problem' USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER problem_action_guard BEFORE INSERT OR UPDATE ON robotable_service.problem_action
 FOR EACH ROW EXECUTE FUNCTION robotable_service.problem_action_guard();

-- ---------------------------------------------------------------- 읽기: 앱·검수 화면이 쓰는 뷰
-- 실행의 현재 세트: 끝난 실행은 최종 세트(final_set_id), 진행 중이면 마지막으로 봉인한 세트.
CREATE VIEW robotable_service.run_current_set AS
SELECT r.id AS pipeline_run_id,
       coalesce(r.final_set_id, (SELECT ss.id FROM robotable_service.segment_set ss
                                  WHERE ss.pipeline_run_id = r.id AND ss.sealed_at IS NOT NULL ORDER BY ss.version DESC LIMIT 1)) AS set_id,
       r.final_set_id IS NOT NULL AS final, r.retention
  FROM robotable_service.pipeline_run r
 -- v1.5: 폐기한 실행은 정리 전이라도 읽기 뷰에 나오지 않는다.
 WHERE r.retention <> 'discarded';

-- 라벨 초안(v1.5, 내부용): 팀 공유 형식(start_s, end_s, label). 두 층을 함께 낸다. 리워드 판정 전 실행도 나온다(검수 화면·재생 비교).
--   fine: 작은 구간. 사람이 고친 라벨(source='human', 가장 최근)이 있으면 그것을, 없으면 세트가 쓰는 AI 라벨을. 답에 빠진 구간은 label NULL.
--   step: 레시피 단계. label = 단계 이름, label_source = 단계 출처(group / kts_snap).
CREATE VIEW robotable_service.label_draft AS
SELECT c.pipeline_run_id, c.final, c.retention, 'fine'::text AS layer, m.idx,
       round(s.start_ms / 1000.0, 3) AS start_s, round(s.end_ms / 1000.0, 3) AS end_s,
       CASE WHEN h.id IS NOT NULL THEN h.verb || CASE WHEN h.object <> '' THEN ' ' || h.object ELSE '' END
            WHEN a.missing THEN NULL
            ELSE a.verb || CASE WHEN a.object <> '' THEN ' ' || a.object ELSE '' END END AS label,
       CASE WHEN h.id IS NOT NULL THEN 'human' WHEN a.missing THEN 'missing' ELSE 'ai' END AS label_source,
       coalesce(h.description, a.description) AS description
  FROM robotable_service.run_current_set c
  JOIN robotable_service.set_segment m ON m.set_id = c.set_id
  JOIN robotable_service.segment s ON s.id = m.segment_id
  LEFT JOIN robotable_service.segment_label a ON a.id = m.label_id
  LEFT JOIN LATERAL (SELECT x.* FROM robotable_service.segment_label x
                      WHERE x.segment_id = s.id AND x.source = 'human' ORDER BY x.created_at DESC, x.id LIMIT 1) h ON true
UNION ALL
SELECT c.pipeline_run_id, c.final, c.retention, 'step', st.idx,
       round(min(s.start_ms) / 1000.0, 3), round(max(s.end_ms) / 1000.0, 3), st.name, st.source, NULL
  FROM robotable_service.run_current_set c
  JOIN robotable_service.step st ON st.set_id = c.set_id
  JOIN robotable_service.set_segment m ON m.set_id = st.set_id AND m.idx BETWEEN st.first_idx AND st.last_idx
  JOIN robotable_service.segment s ON s.id = m.segment_id
 GROUP BY c.pipeline_run_id, c.final, c.retention, st.idx, st.name, st.source;

-- 라벨 내보내기(회사 제공용, v1.5): 리워드 판정을 통과한(kept) 실행의 최종 결과만 낸다. 판정 전·폐기 실행은 나오지 않는다.
CREATE VIEW robotable_service.label_export AS
SELECT pipeline_run_id, final, layer, idx, start_s, end_s, label, label_source, description
  FROM robotable_service.label_draft WHERE retention = 'kept' AND final;

-- 진행률: 지금 단계, 회차, 호출 수, 루프 시간과 상한, 열린 사람 확인, 현재 세트 크기.
CREATE VIEW robotable_service.run_progress AS
SELECT r.id AS pipeline_run_id, r.request_id, r.state, r.record_mode, r.retention, r.error_code,
       -- v1.5 재시도: 지금 attempt 번호(request.epoch)와 상한, 같은 입력을 다시 부른 횟수(실패·버림)
       (SELECT q.epoch::int FROM robotable_service.request q WHERE q.id = r.request_id) AS attempts_used, r.max_attempts,
       (SELECT count(*)::int FROM robotable_service.model_call mc WHERE mc.pipeline_run_id = r.id AND mc.state IN ('failed','abandoned')) AS calls_retried,
       coalesce((SELECT sr.stage FROM robotable_service.stage_run sr WHERE sr.pipeline_run_id = r.id AND sr.state <> 'succeeded'
                  ORDER BY robotable_service.stage_rank(sr.stage) LIMIT 1), 'done') AS current_stage,
       (SELECT count(*)::int FROM robotable_service.stage_run sr WHERE sr.pipeline_run_id = r.id AND sr.state = 'succeeded') AS stages_done,
       (SELECT count(*)::int FROM robotable_service.context_round cr WHERE cr.pipeline_run_id = r.id) AS rounds,
       (SELECT cr.state FROM robotable_service.context_round cr WHERE cr.pipeline_run_id = r.id ORDER BY cr.round_no DESC LIMIT 1) AS last_round_state,
       (SELECT count(*)::int FROM robotable_service.model_call mc WHERE mc.pipeline_run_id = r.id AND mc.state = 'succeeded') AS calls_succeeded,
       (SELECT count(*)::int FROM robotable_service.model_call mc WHERE mc.pipeline_run_id = r.id AND mc.state = 'failed') AS calls_failed,
       (SELECT count(*)::int FROM robotable_service.model_call mc WHERE mc.pipeline_run_id = r.id AND mc.state = 'started') AS calls_running,
       (SELECT coalesce(sum(mc.elapsed_ms), 0)::bigint FROM robotable_service.model_call mc WHERE mc.pipeline_run_id = r.id AND mc.round_no >= 1) AS loop_elapsed_ms,
       r.time_budget_ms,
       (SELECT count(*)::int FROM robotable_service.review_item ri WHERE ri.pipeline_run_id = r.id AND ri.state = 'open') AS open_reviews,
       c.set_id AS current_set_id,
       (SELECT ss.version FROM robotable_service.segment_set ss WHERE ss.id = c.set_id) AS current_set_version,
       (SELECT count(*)::int FROM robotable_service.set_segment m WHERE m.set_id = c.set_id) AS segments,
       (SELECT count(*)::int FROM robotable_service.step st WHERE st.set_id = c.set_id) AS steps
  FROM robotable_service.pipeline_run r
  JOIN robotable_service.run_current_set c ON c.pipeline_run_id = r.id;

-- 사람 확인 목록: 열린 항목마다 사유·시간 범위·문제 유형과 근거, 그리고 그 범위에 걸친 단계 이름(그 회차 입력 세트 기준).
CREATE VIEW robotable_service.review_queue AS
SELECT ri.id AS review_item_id, ri.pipeline_run_id, r.request_id, cr.round_no, ri.reason, p.type AS problem_type,
       round(ri.start_ms / 1000.0, 3) AS start_s, round(ri.end_ms / 1000.0, 3) AS end_s,
       coalesce(ri.why, p.why) AS why,
       (SELECT string_agg(x.name, ' / ' ORDER BY x.idx)
          FROM (SELECT st.idx, st.name, min(s.start_ms) AS a, max(s.end_ms) AS b
                  FROM robotable_service.step st
                  JOIN robotable_service.set_segment m ON m.set_id = st.set_id AND m.idx BETWEEN st.first_idx AND st.last_idx
                  JOIN robotable_service.segment s ON s.id = m.segment_id
                 WHERE st.set_id = cr.input_set_id GROUP BY st.idx, st.name) x
         WHERE x.a < ri.end_ms AND ri.start_ms < x.b) AS steps,
       ri.created_at
  FROM robotable_service.review_item ri
  JOIN robotable_service.pipeline_run r ON r.id = ri.pipeline_run_id
  LEFT JOIN robotable_service.context_round cr ON cr.id = ri.round_id
  LEFT JOIN robotable_service.problem p ON p.id = ri.problem_id
 WHERE ri.state = 'open' AND r.retention <> 'discarded';

-- ================================================================ v1.5 운영: 폐기·실패 재개·공개 읽기
-- 장효준 님 요청(2026-11-05): 리워드 기준을 못 넘은 영상은 분석 기록을 폐기하고(쓰기·삭제가 잦음),
-- 실패해도 체크포인트부터 이어 하되 끝없이 재시도하지 않고, 공개된 쇼츠·레시피는 커뮤니티가 많이 읽는다.
-- DB가 맡는 것만 여기 둔다. 정리 일정·연결 풀·읽기 복제본·캐시·작업 큐는 서버 몫이다(README 「DB와 서버의 역할」).

-- 13. 재시도 상한(호출): 같은 call_key의 실패·버림이 max_call_tries번 쌓이면 더 부를 수 없다.
--     상한을 넘은 attempt(epoch > max_attempts)도 새 호출을 시작할 수 없다. 끝난 실행에는 호출을 더하지 않는다.
CREATE FUNCTION robotable_service.model_call_retry_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r robotable_service.pipeline_run%ROWTYPE; n integer;
BEGIN
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = NEW.pipeline_run_id;
 IF r.state <> 'running' THEN
  RAISE EXCEPTION 'run is finished (%); no new calls', r.state USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.epoch > r.max_attempts THEN
  RAISE EXCEPTION 'retry_exhausted: attempt epoch % exceeds max_attempts %', NEW.epoch, r.max_attempts USING ERRCODE = 'check_violation';
 END IF;
 SELECT count(*) INTO n FROM robotable_service.model_call
  WHERE pipeline_run_id = NEW.pipeline_run_id AND call_key = NEW.call_key AND state IN ('failed','abandoned');
 IF n >= r.max_call_tries THEN
  RAISE EXCEPTION 'retry_exhausted: call_key failed or was abandoned % times (max_call_tries %)', n, r.max_call_tries USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER model_call_retry_guard BEFORE INSERT ON robotable_service.model_call
 FOR EACH ROW EXECUTE FUNCTION robotable_service.model_call_retry_guard();

-- 14. 리워드 판정: 실행마다 판정을 쌓는다(고치지 않음). 폐기 정리 뒤에도 남는 유일한 기록이라
--     실행을 가리키는 외래 키를 두지 않고, 무엇을 판정했는지(입력·설정·판·실행 상태)를 트리거가 복사해 둔다.
--     판정기(410)를 다시 맞출 때 점수·사유를 다시 볼 수 있다.
CREATE TABLE robotable_service.run_verdict (
 id uuid PRIMARY KEY,
 request_id uuid NOT NULL REFERENCES robotable_service.request(id),
 pipeline_run_id uuid NOT NULL,
 -- keep: 리워드 기준 통과(공개·내보내기) · discard: 폐기(분석 기록 정리)
 verdict text NOT NULL CHECK(verdict IN ('keep','discard')),
 judge_version text NOT NULL CHECK(length(judge_version) BETWEEN 1 AND 64),
 score numeric(8,4),
 -- 예: below_threshold · analysis_failed · takedown · passed
 reason_code text NOT NULL CHECK(reason_code ~ '^[a-z_]{1,40}$'),
 reason text,
 -- 판정한 주체: judge:<판> 또는 사람 식별자
 decided_by text NOT NULL CHECK(length(decided_by) BETWEEN 1 AND 100),
 decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 -- 판정 대상 스냅숏(트리거가 실행에서 복사)
 input_sha256 char(64) NOT NULL, config_sha256 char(64) NOT NULL, pipeline_version text NOT NULL,
 run_state text NOT NULL, duration_ms integer NOT NULL,
 -- 정리 결과(purge_run이 한 번만 적음)
 purged_at timestamptz, files_queued integer CHECK(files_queued >= 0),
 CHECK(verdict = 'discard' OR purged_at IS NULL),
 CHECK((purged_at IS NULL) = (files_queued IS NULL))
);
CREATE INDEX run_verdict_run ON robotable_service.run_verdict(pipeline_run_id, decided_at);
CREATE INDEX run_verdict_request ON robotable_service.run_verdict(request_id);
-- 폐기는 실행당 한 번이고 되돌리지 않는다.
CREATE UNIQUE INDEX run_verdict_one_discard ON robotable_service.run_verdict(pipeline_run_id) WHERE verdict = 'discard';
-- 정리 대기열: 정리 작업은 이 인덱스로 오래된 폐기부터 FOR UPDATE SKIP LOCKED로 집는다.
CREATE INDEX run_verdict_purge_queue ON robotable_service.run_verdict(decided_at) WHERE verdict = 'discard' AND purged_at IS NULL;

-- 15. 공개 읽기 모델: 커뮤니티가 읽는 레시피 단계. 분석 테이블과 외래 키로 엮지 않아서
--     분석 기록의 쓰기·정리가 이 테이블을 잠그지 않고, 공개 읽기가 분석 테이블을 훑지 않는다.
--     판정 트리거가 keep일 때 최종 세트에서 복사하고, 나중에 discard(공개 철회)되면 지운다.
CREATE TABLE robotable_service.public_recipe (
 request_id uuid PRIMARY KEY REFERENCES robotable_service.request(id),
 verdict_id uuid NOT NULL REFERENCES robotable_service.run_verdict(id),
 input_sha256 char(64) NOT NULL,
 duration_ms integer NOT NULL CHECK(duration_ms > 0),
 step_count integer NOT NULL CHECK(step_count >= 1),
 published_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX public_recipe_verdict ON robotable_service.public_recipe(verdict_id);
CREATE TABLE robotable_service.public_recipe_step (
 request_id uuid NOT NULL REFERENCES robotable_service.public_recipe(request_id) ON DELETE CASCADE,
 idx integer NOT NULL CHECK(idx >= 0),
 start_ms integer NOT NULL CHECK(start_ms >= 0), end_ms integer NOT NULL,
 name text NOT NULL,
 PRIMARY KEY(request_id, idx),
 CHECK(end_ms > start_ms)
);

-- 16. 파일 정리 대기열(outbox): 정리 트랜잭션이 지우는 run_file의 경로를 같은 트랜잭션에서 여기에 옮긴다.
--     DB 행이 지워졌는데 파일 경로를 잃는 일(고아 파일)이 없고, 파일 삭제가 실패해도 행이 남아 다시 시도한다.
--     해시 주소 파일은 여러 실행이 같은 경로를 쓸 수 있어서, 아직 다른 실행이 가리키는 경로는 지우지 않는다(file_gc_ready).
CREATE TABLE robotable_service.file_gc (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 pipeline_run_id uuid NOT NULL,
 storage_key text NOT NULL,
 sha256 char(64),
 -- 임베딩 60초 청크처럼 DB에 행이 없는 worker 파일은 실행별 폴더(접두어) 하나로 넣는다.
 is_prefix boolean NOT NULL DEFAULT false,
 queued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 tries integer NOT NULL DEFAULT 0 CHECK(tries >= 0),
 last_error text,
 deleted_at timestamptz,
 CHECK(is_prefix OR sha256 IS NOT NULL)
);
CREATE INDEX file_gc_todo ON robotable_service.file_gc(queued_at) WHERE deleted_at IS NULL;
CREATE INDEX run_file_storage_key ON robotable_service.run_file(storage_key);
CREATE VIEW robotable_service.file_gc_ready AS
SELECT g.* FROM robotable_service.file_gc g
 WHERE g.deleted_at IS NULL
   AND (g.is_prefix OR NOT EXISTS (SELECT 1 FROM robotable_service.run_file f WHERE f.storage_key = g.storage_key));

-- 판정 규칙: 끝난 실행만 판정한다. keep은 succeeded이거나, needs_review라도 사람 확인을 모두 마친 실행만.
-- 폐기한 실행은 다시 판정하지 않는다. 판정 행은 고치지 않고, 정리 결과(purged_at·files_queued)만 purge_run이 한 번 적는다.
CREATE FUNCTION robotable_service.run_verdict_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r robotable_service.pipeline_run%ROWTYPE;
BEGIN
 IF TG_OP = 'DELETE' THEN
  RAISE EXCEPTION 'verdicts are kept forever' USING ERRCODE = 'check_violation';
 END IF;
 IF TG_OP = 'UPDATE' THEN
  IF OLD.purged_at IS NOT NULL OR NEW.purged_at IS NULL OR NOT robotable_service.in_mode('purging', OLD.pipeline_run_id)
     OR ROW(NEW.id, NEW.request_id, NEW.pipeline_run_id, NEW.verdict, NEW.judge_version, NEW.score, NEW.reason_code, NEW.reason, NEW.decided_by,
            NEW.decided_at, NEW.input_sha256, NEW.config_sha256, NEW.pipeline_version, NEW.run_state, NEW.duration_ms)
        IS DISTINCT FROM ROW(OLD.id, OLD.request_id, OLD.pipeline_run_id, OLD.verdict, OLD.judge_version, OLD.score, OLD.reason_code, OLD.reason,
            OLD.decided_by, OLD.decided_at, OLD.input_sha256, OLD.config_sha256, OLD.pipeline_version, OLD.run_state, OLD.duration_ms) THEN
   RAISE EXCEPTION 'verdicts are immutable; only purge_run records purged_at once' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
 END IF;
 -- 같은 실행의 판정·정리·worker 쓰기가 겹치지 않게 실행 행을 잠근다.
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = NEW.pipeline_run_id FOR UPDATE;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'run % does not exist (already purged?)', NEW.pipeline_run_id USING ERRCODE = 'check_violation';
 END IF;
 IF r.state = 'running' THEN
  RAISE EXCEPTION 'verdict needs a finished run' USING ERRCODE = 'check_violation';
 END IF;
 IF r.retention = 'discarded' THEN
  RAISE EXCEPTION 'run is already discarded' USING ERRCODE = 'check_violation';
 END IF;
 IF NEW.verdict = 'keep' AND (r.state NOT IN ('succeeded','needs_review')
     OR EXISTS (SELECT 1 FROM robotable_service.review_item WHERE pipeline_run_id = r.id AND state = 'open')) THEN
  RAISE EXCEPTION 'keep needs a succeeded run, or a needs_review run whose review items are all resolved' USING ERRCODE = 'check_violation';
 END IF;
 NEW.request_id := r.request_id; NEW.input_sha256 := r.input_sha256; NEW.config_sha256 := r.config_sha256;
 NEW.pipeline_version := r.pipeline_version; NEW.run_state := r.state; NEW.duration_ms := r.duration_ms;
 RETURN NEW;
END $$;
CREATE TRIGGER run_verdict_guard BEFORE INSERT OR UPDATE OR DELETE ON robotable_service.run_verdict
 FOR EACH ROW EXECUTE FUNCTION robotable_service.run_verdict_guard();

-- 판정을 적으면 같은 트랜잭션에서 보존 상태를 바꾸고 공개 읽기 모델을 맞춘다(keep: 최종 단계를 복사, discard: 지움).
CREATE FUNCTION robotable_service.run_verdict_apply() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n integer;
BEGIN
 PERFORM set_config('robotable.verdict', NEW.pipeline_run_id::text, true);
 UPDATE robotable_service.pipeline_run SET retention = CASE NEW.verdict WHEN 'keep' THEN 'kept' ELSE 'discarded' END WHERE id = NEW.pipeline_run_id;
 PERFORM set_config('robotable.verdict', '', true);
 DELETE FROM robotable_service.public_recipe WHERE request_id = NEW.request_id;
 IF NEW.verdict = 'keep' THEN
  SELECT count(*) INTO n FROM robotable_service.label_draft WHERE pipeline_run_id = NEW.pipeline_run_id AND layer = 'step' AND final;
  INSERT INTO robotable_service.public_recipe(request_id, verdict_id, input_sha256, duration_ms, step_count)
   VALUES (NEW.request_id, NEW.id, NEW.input_sha256, NEW.duration_ms, n);
  INSERT INTO robotable_service.public_recipe_step(request_id, idx, start_ms, end_ms, name)
   SELECT NEW.request_id, idx, round(start_s * 1000)::int, round(end_s * 1000)::int, label
     FROM robotable_service.label_draft WHERE pipeline_run_id = NEW.pipeline_run_id AND layer = 'step' AND final;
 END IF;
 RETURN NULL;
END $$;
CREATE TRIGGER run_verdict_apply AFTER INSERT ON robotable_service.run_verdict
 FOR EACH ROW EXECUTE FUNCTION robotable_service.run_verdict_apply();

-- 폐기한 요청으로 실행을 새로 만들지 않는다(정리 뒤 늦게 claim한 worker가 W1을 다시 하는 경우).
CREATE FUNCTION robotable_service.pipeline_run_insert_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS (SELECT 1 FROM robotable_service.run_verdict WHERE request_id = NEW.request_id AND verdict = 'discard') THEN
  RAISE EXCEPTION 'request % was discarded; no new run', NEW.request_id USING ERRCODE = 'check_violation';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER pipeline_run_insert_guard BEFORE INSERT ON robotable_service.pipeline_run
 FOR EACH ROW EXECUTE FUNCTION robotable_service.pipeline_run_insert_guard();

-- 정리 작업 하나 = 실행 하나 = 트랜잭션 하나. 자식에서 부모 순서로 명시적으로 지운다(ON DELETE CASCADE를 쓰지 않음:
-- 무엇이 지워지는지 한눈에 보이고, 트리거 규칙을 정리 중에만 푼다).
--  * request 행을 FOR UPDATE로 잠근다(fence()·claim과 같은 잠금). 그래서 정리와 worker 쓰기가 동시에 일어나지 않는다.
--  * 아직 lease가 살아 있는 attempt가 있으면(재개 중일 수 있음) 거절한다. 체크포인트를 지우지 않는다.
--  * 지우는 run_file 경로는 같은 트랜잭션에서 file_gc로 옮긴다. 파일 삭제는 커밋 뒤 서버가 한다.
--  * 판정 행에 정리 시각과 옮긴 파일 수를 적는다. 판정 근거(점수·사유·스냅숏)는 남는다.
CREATE FUNCTION robotable_service.purge_run(p_run uuid, p_chunk_prefix text DEFAULT NULL) RETURNS integer LANGUAGE plpgsql AS $$
DECLARE r robotable_service.pipeline_run%ROWTYPE; n integer;
BEGIN
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = p_run;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'run % does not exist (already purged?)', p_run USING ERRCODE = 'check_violation';
 END IF;
 PERFORM 1 FROM robotable_service.request WHERE id = r.request_id FOR UPDATE;
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = p_run FOR UPDATE;
 IF r.retention <> 'discarded' THEN
  RAISE EXCEPTION 'only discarded runs are purged (retention %)', r.retention USING ERRCODE = 'check_violation';
 END IF;
 IF r.state = 'running' OR EXISTS (SELECT 1 FROM robotable_service.request q JOIN robotable_service.attempt a ON a.id = q.current_attempt
     WHERE q.id = r.request_id AND a.state = 'running' AND a.lease_until > clock_timestamp()) THEN
  RAISE EXCEPTION 'run % has a live attempt; not purged', p_run USING ERRCODE = 'check_violation';
 END IF;
 PERFORM set_config('robotable.purging', p_run::text, true);
 INSERT INTO robotable_service.file_gc(pipeline_run_id, storage_key, sha256)
  SELECT p_run, storage_key, sha256 FROM robotable_service.run_file WHERE pipeline_run_id = p_run;
 GET DIAGNOSTICS n = ROW_COUNT;
 IF p_chunk_prefix IS NOT NULL THEN
  INSERT INTO robotable_service.file_gc(pipeline_run_id, storage_key, is_prefix) VALUES (p_run, p_chunk_prefix, true);
  n := n + 1;
 END IF;
 UPDATE robotable_service.pipeline_run SET final_set_id = NULL WHERE id = p_run AND final_set_id IS NOT NULL;
 DELETE FROM robotable_service.problem_action pa USING robotable_service.problem p, robotable_service.context_round cr
  WHERE pa.problem_id = p.id AND p.round_id = cr.id AND cr.pipeline_run_id = p_run;
 DELETE FROM robotable_service.resplit_part rp USING robotable_service.resplit x, robotable_service.problem p, robotable_service.context_round cr
  WHERE rp.resplit_id = x.id AND x.problem_id = p.id AND p.round_id = cr.id AND cr.pipeline_run_id = p_run;
 DELETE FROM robotable_service.resplit x USING robotable_service.problem p, robotable_service.context_round cr
  WHERE x.problem_id = p.id AND p.round_id = cr.id AND cr.pipeline_run_id = p_run;
 DELETE FROM robotable_service.review_item WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.problem p USING robotable_service.context_round cr WHERE p.round_id = cr.id AND cr.pipeline_run_id = p_run;
 DELETE FROM robotable_service.context_round WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.step st USING robotable_service.segment_set ss WHERE st.set_id = ss.id AND ss.pipeline_run_id = p_run;
 DELETE FROM robotable_service.set_segment m USING robotable_service.segment_set ss WHERE m.set_id = ss.id AND ss.pipeline_run_id = p_run;
 DELETE FROM robotable_service.segment_label l USING robotable_service.segment s WHERE l.segment_id = s.id AND s.pipeline_run_id = p_run;
 DELETE FROM robotable_service.segment_set WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.segment WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.model_call WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.run_file WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.stage_run WHERE pipeline_run_id = p_run;
 DELETE FROM robotable_service.pipeline_run WHERE id = p_run;
 UPDATE robotable_service.run_verdict SET purged_at = clock_timestamp(), files_queued = n WHERE pipeline_run_id = p_run AND verdict = 'discard';
 PERFORM set_config('robotable.purging', '', true);
 RETURN n;
END $$;

-- worker가 다시 오지 않는 실행을 끝낸다(재시도 상한을 넘었거나 worker가 사라짐). 정리 작업·스케줄러가 부른다.
-- purge_run과 같은 잠금을 쓰고, lease가 살아 있는 attempt가 있으면 거절한다(그 worker가 끝내야 함).
CREATE FUNCTION robotable_service.fail_run_without_worker(p_run uuid, p_code text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE r robotable_service.pipeline_run%ROWTYPE;
BEGIN
 SELECT * INTO r FROM robotable_service.pipeline_run WHERE id = p_run;
 IF NOT FOUND THEN
  RAISE EXCEPTION 'run % does not exist', p_run USING ERRCODE = 'check_violation';
 END IF;
 PERFORM 1 FROM robotable_service.request WHERE id = r.request_id FOR UPDATE;
 IF EXISTS (SELECT 1 FROM robotable_service.request q JOIN robotable_service.attempt a ON a.id = q.current_attempt
     WHERE q.id = r.request_id AND a.state = 'running' AND a.lease_until > clock_timestamp()) THEN
  RAISE EXCEPTION 'run % has a live attempt; let it finish', p_run USING ERRCODE = 'check_violation';
 END IF;
 UPDATE robotable_service.pipeline_run SET state = 'failed', error_code = p_code, finished_at = clock_timestamp() WHERE id = p_run AND state = 'running';
 IF NOT FOUND THEN
  RAISE EXCEPTION 'run % is not running', p_run USING ERRCODE = 'check_violation';
 END IF;
END $$;

-- 외래 키를 따라가는 인덱스. PostgreSQL은 참조하는 쪽 열에 인덱스를 자동으로 만들지 않는다.
-- 없으면 부모 행 하나를 지울 때마다 자식 테이블 전체를 훑어서, 정리가 잦을수록 다른 실행의 쓰기·읽기와 부딪힌다.
-- ops_check.mjs가 모든 외래 키에 맞는 인덱스가 있는지 카탈로그로 확인한다.
CREATE INDEX stage_run_attempt ON robotable_service.stage_run(attempt_id);
CREATE INDEX run_file_attempt ON robotable_service.run_file(attempt_id);
CREATE INDEX model_call_run_key ON robotable_service.model_call(pipeline_run_id, call_key);
CREATE INDEX model_call_context_from ON robotable_service.model_call(context_from_call_id) WHERE context_from_call_id IS NOT NULL;
CREATE INDEX model_call_prompt_file ON robotable_service.model_call(prompt_file_id, pipeline_run_id) WHERE prompt_file_id IS NOT NULL;
CREATE INDEX model_call_answer_file ON robotable_service.model_call(answer_file_id, pipeline_run_id) WHERE answer_file_id IS NOT NULL;
CREATE INDEX model_call_attempt ON robotable_service.model_call(attempt_id);
CREATE INDEX segment_split_from ON robotable_service.segment(split_from_id) WHERE split_from_id IS NOT NULL;
CREATE INDEX segment_set_parent ON robotable_service.segment_set(parent_id) WHERE parent_id IS NOT NULL;
CREATE INDEX pipeline_run_final_set ON robotable_service.pipeline_run(final_set_id) WHERE final_set_id IS NOT NULL;
CREATE INDEX pipeline_run_input ON robotable_service.pipeline_run(input_id);
CREATE INDEX set_segment_segment ON robotable_service.set_segment(segment_id);
CREATE INDEX set_segment_label ON robotable_service.set_segment(label_id, segment_id) WHERE label_id IS NOT NULL;
CREATE INDEX step_name_call ON robotable_service.step(name_call_id, name_call_purpose) WHERE name_call_id IS NOT NULL;
CREATE INDEX segment_label_segment ON robotable_service.segment_label(segment_id);
CREATE INDEX segment_label_call ON robotable_service.segment_label(call_id, call_purpose) WHERE call_id IS NOT NULL;
CREATE INDEX context_round_input_set ON robotable_service.context_round(input_set_id);
CREATE INDEX context_round_output_set ON robotable_service.context_round(output_set_id, input_set_id) WHERE output_set_id IS NOT NULL;
CREATE INDEX context_round_call_a ON robotable_service.context_round(call_a_id, call_purpose) WHERE call_a_id IS NOT NULL;
CREATE INDEX context_round_call_b ON robotable_service.context_round(call_b_id, call_purpose) WHERE call_b_id IS NOT NULL;
CREATE INDEX context_round_recipe_file ON robotable_service.context_round(recipe_file_id) WHERE recipe_file_id IS NOT NULL;
CREATE INDEX resplit_segment ON robotable_service.resplit(segment_id);
CREATE INDEX resplit_verify_call ON robotable_service.resplit(verify_call_id, verify_purpose) WHERE verify_call_id IS NOT NULL;
CREATE INDEX resplit_part_segment ON robotable_service.resplit_part(segment_id);
CREATE INDEX resplit_part_label ON robotable_service.resplit_part(label_id, segment_id) WHERE label_id IS NOT NULL;
CREATE INDEX problem_action_call ON robotable_service.problem_action(call_id, call_purpose) WHERE call_id IS NOT NULL;
CREATE INDEX review_item_run ON robotable_service.review_item(pipeline_run_id, state);
CREATE INDEX review_item_round ON robotable_service.review_item(round_id) WHERE round_id IS NOT NULL;
CREATE INDEX review_item_problem ON robotable_service.review_item(problem_id) WHERE problem_id IS NOT NULL;

-- 쓰기·삭제가 잦은 테이블은 autovacuum을 더 일찍 돌린다(기본은 행의 20%가 죽어야 돎).
-- 정리가 실행 단위로 한꺼번에 지우므로 죽은 행이 몰려 생긴다. 값은 시작점이고, 실제 부하를 보고 서버에서 조정한다.
ALTER TABLE robotable_service.model_call SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.02);
ALTER TABLE robotable_service.segment SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.02);
ALTER TABLE robotable_service.segment_label SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.02);
ALTER TABLE robotable_service.set_segment SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.02);
ALTER TABLE robotable_service.run_file SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.02);
ALTER TABLE robotable_service.file_gc SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.02);
