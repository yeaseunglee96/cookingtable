// request-service V1~V7(저장소 원본) 위에 schema.sql(V8 제안 v1.3)을 적용하고,
// S15P31E109-402 「아래에서 위로」 흐름(임베딩 -> 작은 구간 -> 라벨 -> 단계 묶기 -> 맥락 분석 2회 -> 점진 재분할 -> 사람 확인)을
// 한 바퀴 따라가며 DB 규칙을 확인한다. 실제 402 실행 기록으로 확인하는 것은 replay_402.mjs다.
// 사용(저장소 루트): npm ci --prefix db && node db/prototypes/analysis_pipeline_v1/check.mjs
// 서버·Docker·모델 호출이 필요 없고 기존 DB를 건드리지 않는다. CHECK_PG_URL을 주면 실제 PostgreSQL에서 돈다(README).
import { S, sha, randomUUID, openDb, applySchema, ins as insQ, newRequest as newReq, claim as claimQ, fenceOk, pgModule, runRowCounts, allAnalysisRows } from './lib.mjs';
// v1.5 판정 행. 판정 대상 스냅숏(입력·설정 해시, 실행 상태)은 트리거가 실행에서 채운다.
const verdictRow = (runId, R, verdict, extra = {}) => ({ id: randomUUID(), request_id: R.req, pipeline_run_id: runId, verdict,
  judge_version: 'judge-v0', reason_code: verdict === 'keep' ? 'passed' : 'below_threshold', decided_by: 'judge:v0', ...extra });

const db = await openDb();
let pass = 0, fail = 0;
const ok = (label) => { pass++; console.log('PASS', label); };
const bad = (label, why) => { fail++; console.log('FAIL', label, '-', why); };
const check = (cond, label, why) => (cond ? ok(label) : bad(label, why));
async function rejects(label, fn, pattern) {
  try { await fn(); bad(label, 'no error'); }
  catch (e) { check(pattern.test(e.message), label + ' -> ' + e.message.split('\n')[0], e.message); }
}
const ins = (table, row, q = db) => insQ(q, table, row);
const one = async (sql, p = []) => (await db.query(sql, p)).rows[0];
const newRequest = (key) => newReq(db, key);
const claim = (req, worker) => claimQ(db, req, worker);

await applySchema(db);
ok('V1~V7 + V8(v1.3) 적용');

// ---------------------------------------------------------------- 1. 실행 만들기
const R1 = await newRequest('k1');
const attempt1 = await claim(R1.req, 'gpu-1');
const run = randomUUID();
const runRow = (id, R, mode, extra = {}) => ({ id, request_id: R.req, input_id: R.input, input_sha256: R.inputSha, duration_ms: 200000,
  pipeline_version: 'bu-v1', record_mode: mode, config_json: { embed: 'google/embeddinggemma-2@f9972ac2', fine_per_min: 8, coarse: 'group' },
  config_sha256: sha('cfg-bu-v1'), ...extra });
await rejects('기록 범위(record_mode) 없이 실행 생성', () => ins('pipeline_run', (({ record_mode, ...x }) => x)(runRow(randomUUID(), R1, 'test'))), /null value|not-null/);
await ins('pipeline_run', runRow(run, R1, 'test'));
for (const st of ['embed', 'segment', 'label', 'group', 'context']) await ins('stage_run', { pipeline_run_id: run, stage: st });
const setStage = (st, state, attempt, q = db) => q.query(`UPDATE ${S}.stage_run SET state=$3,attempt_id=coalesce($4,attempt_id),
  started_at=coalesce(started_at,clock_timestamp()),finished_at=CASE WHEN $3 IN ('succeeded','failed') THEN clock_timestamp() END
  WHERE pipeline_run_id=$1 AND stage=$2`, [run, st, state, attempt ?? null]);
const fileRow = (runId, kind, key, attempt, extra = {}) => ({ id: randomUUID(), pipeline_run_id: runId, kind, storage_key: key, sha256: sha(key), size_bytes: 1000, attempt_id: attempt, ...extra });
ok('시험(test) 실행 생성, 단계 5개(embed·segment·label·group·context) pending');

// ---------------------------------------------------------------- 2. 임베딩: 파일 하나 + 해시. 청크 이어 하기는 worker가 파일로 한다.
await setStage('embed', 'running', attempt1);
await rejects('임베딩 파일 없이 embed 단계 완료', () => setStage('embed', 'succeeded'), /needs an embedding file/);
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [attempt1]);
const attempt2 = await claim(R1.req, 'gpu-2');
const stale = await db.transaction((tx) => fenceOk(tx, attempt1, 1, 'gpu-1'));
check(stale === false, '끊김 후 재claim(epoch 2): 늦게 깨어난 attempt1은 fence에서 거절 -> 임베딩 결과를 쓸 수 없음', stale);
await db.transaction(async (tx) => {
  if (!(await fenceOk(tx, attempt2, 2, 'gpu-2'))) throw new Error('409 stale_attempt');
  await ins('run_file', fileRow(run, 'embedding', 'emb/egemma2/r1.npy', attempt2, { row_count: 200, spec_sha256: sha('egemma2-1fps') }), tx);
  await setStage('embed', 'succeeded', attempt2, tx);
});
ok('attempt2가 임베딩 파일(200행 = 200초 1fps) 등록 + embed 완료를 fence와 한 트랜잭션으로');
await rejects('같은 실행에 임베딩 파일 두 번', () => ins('run_file', fileRow(run, 'embedding', 'emb/egemma2/r1-b.npy', attempt2, { row_count: 200, spec_sha256: sha('x') })), /duplicate key/);
await rejects('임베딩인데 행 수 없음', () => ins('run_file', fileRow(run, 'embedding', 'emb/x.npy', attempt2, { spec_sha256: sha('x') })), /check constraint/);

// ---------------------------------------------------------------- 3. 작은 구간(KTS 분당 8개 대신 20초 간격 10개로 단순화)
await rejects('segment 전에 label 단계 시작', () => setStage('label', 'running', attempt2), /previous stage/);
await setStage('segment', 'running', attempt2);
await ins('run_file', fileRow(run, 'kts', 'kts/r1-fine.json', attempt2, { spec_sha256: sha('kts-d8') }));
const segRow = (runId, s, e, extra = {}) => ({ id: randomUUID(), pipeline_run_id: runId, start_ms: s, end_ms: e, origin: 'kts', ...extra });
await rejects('영상 끝을 넘는 구간', () => ins('segment', segRow(run, 190000, 210000)), /ends after the video/);
await rejects('최소 길이(2초)보다 짧은 구간', () => ins('segment', segRow(run, 0, 1500)), /shorter than min_len_ms/);
const seg = [];
for (let i = 0; i < 10; i++) seg.push(await ins('segment', segRow(run, i * 20000, (i + 1) * 20000)));
const v1 = await ins('segment_set', { id: randomUUID(), pipeline_run_id: run, version: 1 });
for (let i = 0; i < 10; i++) await ins('set_segment', { set_id: v1, idx: i, segment_id: seg[i] });
await setStage('segment', 'succeeded');
await rejects('만든 구간 고치기', () => db.query(`UPDATE ${S}.segment SET end_ms=21000 WHERE id=$1`, [seg[0]]), /immutable/);
ok('구간 세트 v1: 작은 구간 10개(0~200초) + segment 완료');
const prog0 = await one(`SELECT current_stage, stages_done, current_set_id, segments FROM ${S}.run_progress WHERE pipeline_run_id=$1`, [run]);
check(prog0.current_stage === 'label' && prog0.stages_done === 2 && prog0.current_set_id === null,
  '진행률(run_progress) 진행 중: 지금 단계 label, 끝난 단계 2, 봉인한 세트는 아직 없음', JSON.stringify(prog0));

// ---------------------------------------------------------------- 4. 구간 라벨: 호출 장부(헤드리스, receipt.json 사용량)
const callRow = (runId, purpose, round, tag, key, extra = {}) => ({ id: randomUUID(), pipeline_run_id: runId, purpose, round_no: round, tag, call_key: key,
  call_method: 'headless', requested_model: 'gpt-6-luna', requested_settings: { runner: 'codex exec' }, attempt_id: attempt2, epoch: 2, ...extra });
async function succeed(callId, runId, parsed, usage = [10901, 8832, 542, 333], elapsed = 12170, q = db) {
  const ans = await ins('run_file', fileRow(runId, 'answer', `calls/${callId}/answer.json`, attempt2), q);
  await q.query(`UPDATE ${S}.model_call SET state='succeeded',exit_code=0,usage_source=$3,input_tokens=$4,cached_input_tokens=$5,output_tokens=$6,
    reasoning_output_tokens=$7,actual_model_missing_reason='codex exec 이벤트에 실제 모델 식별이 없음',elapsed_ms=$8,answer_file_id=$2,
    finished_at=clock_timestamp() WHERE id=$1`, [callId, ans, usage ? 'cli' : 'unavailable', ...(usage ?? [null, null, null, null]), elapsed]);   // 답 본문(parsed)은 답 파일에만 둔다
  return callId;
}
// 라벨 호출 하나의 답을 구간마다 한 행으로. verbs를 주면 구간마다 동사를 바꾼다. 돌려주는 값은 라벨 id 목록.
async function label(callId, segIds, describe = () => 'visible action', verbs = null) {
  const ids = [];
  for (const [i, s] of segIds.entries()) {
    ids.push(await ins('segment_label', { id: randomUUID(), segment_id: s, source: 'ai', call_id: callId, verb: verbs?.[i] ?? 'cut', object: 'onion', description: describe(i), mixed: false }));
  }
  return ids;
}
// 세트가 그 구간에 쓰는 라벨을 고른다.
const bind = async (setId, segIds, labelIds) => {
  for (const [i, s] of segIds.entries()) await db.query(`UPDATE ${S}.set_segment SET label_id=$3 WHERE set_id=$1 AND segment_id=$2`, [setId, s, labelIds[i]]);
};
await setStage('label', 'running', attempt2);
const keyL1 = sha('label|base|0-4');
const lost = await ins('model_call', callRow(run, 'label', 0, 'base-1', keyL1));
const um = await one(`SELECT state,usage_source,input_tokens FROM ${S}.model_call WHERE id=$1`, [lost]);
check(um.state === 'started' && um.usage_source === 'unavailable' && um.input_tokens === null, '응답 전에 끊긴 호출: started · 사용량 NULL(0 아님)', JSON.stringify(um));
await db.query(`UPDATE ${S}.model_call SET state='abandoned',finished_at=clock_timestamp() WHERE id=$1`, [lost]);
const todo = (await db.query(`SELECT m.idx FROM ${S}.set_segment m WHERE m.set_id=$1 AND m.label_id IS NULL ORDER BY m.idx`, [v1])).rows.map((r) => r.idx);
check(todo.length === 10, '재개 지점 조회: 라벨 없는 구간 10개 -> 이 구간만 다시 부른다', todo.join(','));
const cL1 = await succeed(await ins('model_call', callRow(run, 'label', 0, 'base-1', keyL1)), run, { segments: 5 });
const lab1 = await label(cL1, seg.slice(0, 5));
await bind(v1, seg.slice(0, 5), lab1);
await rejects('라벨이 다 안 붙었는데 label 단계 완료', () => setStage('label', 'succeeded'), /unlabeled segments/);
const r4 = await one(`SELECT input_tokens,cached_input_tokens,output_tokens,reasoning_output_tokens,actual_model,actual_model_missing_reason FROM ${S}.model_call WHERE id=$1`, [cL1]);
check(Number(r4.cached_input_tokens) === 8832 && Number(r4.reasoning_output_tokens) === 333 && r4.actual_model === null && r4.actual_model_missing_reason,
  '헤드리스 사용량(입력·캐시 입력·출력·추론 출력, cli)과 "실제 모델 모름 + 이유"를 그대로 기록', JSON.stringify(r4));
const bare = (extra) => ins('model_call', callRow(run, 'label', 0, 'bad', sha(randomUUID()), extra));
// 거절 시험이 남긴 행이 집계에 섞이지 않게 트랜잭션 안에서 시도하고 되돌린다.
const inTx = (fn) => () => db.transaction(fn);
await rejects('같은 call_key로 두 번째 성공(할당량 이중 사용)', inTx(async (tx) => succeed(await ins('model_call', callRow(run, 'label', 0, 'dup', keyL1), tx), run, {}, undefined, undefined, tx)),
  /model_call_success_once/);
await rejects('성공인데 실제 모델도 이유도 없음', async () => {
  const f = await ins('run_file', fileRow(run, 'answer', 'calls/bad/answer.json', attempt2));
  await bare({ state: 'succeeded', answer_file_id: f, elapsed_ms: 1, finished_at: new Date().toISOString() });
}, /check constraint/);
await rejects('캐시 입력 토큰이 입력 토큰보다 큼', () => bare({ usage_source: 'cli', input_tokens: 10, cached_input_tokens: 11, output_tokens: 1 }), /check constraint/);
await rejects('사용량 모름인데 비용 0으로 채우기', () => bare({ cost_usd: 0 }), /check constraint/);
await rejects('헤드리스 호출에 HTTP 상태', () => bare({ http_status: 200 }), /check constraint/);
await rejects('헤드리스 호출을 provider 사용량으로 표기', () => bare({ usage_source: 'provider', input_tokens: 1, output_tokens: 1 }), /check constraint/);
await rejects('맥락 분석이 아닌 호출에 a/b 표시', () => bare({ pass: 'a' }), /check constraint/);
// 402 loop.py label: 답이 구간을 빠뜨리면 같은 입력으로 한 번 더 부르고 앞 답은 버린다 -> 앞 호출은 실패(incomplete_answer)
const keyL2 = sha('label|base|5-9');
const cL2bad = await ins('model_call', callRow(run, 'label', 0, 'base-2', keyL2, { context_from_call_id: cL1 }));
await rejects('실패인데 사유 없음', () => db.query(`UPDATE ${S}.model_call SET state='failed',finished_at=clock_timestamp() WHERE id=$1`, [cL2bad]), /check constraint/);
await db.query(`UPDATE ${S}.model_call SET state='failed',error_code='incomplete_answer',finished_at=clock_timestamp() WHERE id=$1`, [cL2bad]);
const cL2 = await succeed(await ins('model_call', callRow(run, 'label', 0, 'base-2', keyL2, { context_from_call_id: cL1 })), run, { segments: 4 });
// 다시 불러도 구간 8은 답에 없음 -> missing 라벨로 남기고 넘어간다. 구간 9는 설명을 빠뜨림(시험 실행 점검 뷰가 찾아야 함)
const lab2 = await label(cL2, [seg[5], seg[6], seg[7], seg[9]], (i) => (i === 3 ? null : 'visible action'));
await rejects('답에 없는 구간인데 동사를 채움', () => ins('segment_label', { id: randomUUID(), segment_id: seg[8], source: 'ai', call_id: cL2, missing: true, verb: 'cut' }), /check constraint/);
const lab8 = await ins('segment_label', { id: randomUUID(), segment_id: seg[8], source: 'ai', call_id: cL2, missing: true });
await rejects('같은 호출이 한 구간에 라벨 두 개', () => label(cL2, [seg[5]]), /segment_label_once_per_call/);
await rejects('세트가 다른 구간의 라벨을 가리킴', () => db.query(`UPDATE ${S}.set_segment SET label_id=$2 WHERE set_id=$1 AND idx=0`, [v1, lab2[0]]), /foreign key/);
await bind(v1, [seg[5], seg[6], seg[7], seg[9], seg[8]], [...lab2, lab8]);
await setStage('label', 'succeeded');
ok('라벨: 첫 묶음 5개 + 둘째 묶음(앞 답 불완전 -> 실패 기록 후 다시 부름, 구간 8은 missing) -> label 완료');

// ---------------------------------------------------------------- 5. 단계 묶기(듬성 층)
await setStage('group', 'running', attempt2);
const cG0 = await succeed(await ins('model_call', callRow(run, 'group', 0, 'base', sha('group|base'))), run, { steps: 4 });
const stepRow = (setId, idx, a, b, name, callId) => ({ set_id: setId, idx, first_idx: a, last_idx: b, name, source: 'group', name_call_id: callId });
await rejects('라벨 호출로 단계 이름을 붙였다고 기록', () => ins('step', stepRow(v1, 0, 0, 1, 'cut the onion', cL1)), /foreign key/);
await rejects('Luna 묶기(group) 단계인데 이름 낸 호출 없음(kts_snap만 비울 수 있음)', () => ins('step', stepRow(v1, 0, 0, 1, 'cut the onion', null)), /check constraint/);
const spare = await ins('segment', segRow(run, 0, 30000));   // 세트에 넣지 않는 구간(라벨 근거 시험용)
await rejects('묶기 호출을 구간 라벨 근거로 기록', () => ins('segment_label', { id: randomUUID(), segment_id: spare, source: 'ai', call_id: cG0, verb: 'cut', object: '', mixed: false }), /foreign key/);
for (const [i, [a, b, n]] of [[0, 1, 'cut the onion'], [2, 4, 'fry the onion'], [5, 7, 'boil the soup']].entries()) await ins('step', stepRow(v1, i, a, b, n, cG0));
await rejects('단계가 구간 끝까지 덮지 않았는데 봉인', () => db.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [v1]), /steps of set/);
await rejects('봉인 전에 group 단계 완료', () => setStage('group', 'succeeded'), /sealed with steps/);
await ins('step', stepRow(v1, 3, 8, 9, 'plate the dish', cG0));
await db.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [v1]);
await rejects('봉인한 세트에 단계 더하기', () => ins('step', stepRow(v1, 4, 9, 9, 'x', cG0)), /sealed/);
await rejects('봉인한 세트에서 구간 빼기', () => db.query(`DELETE FROM ${S}.set_segment WHERE set_id=$1 AND idx=9`, [v1]), /sealed/);
await setStage('group', 'succeeded');
ok('단계 4개(구간 0-1·2-4·5-7·8-9)로 v1 봉인 + group 완료');

// ---------------------------------------------------------------- 6. 맥락 분석 0회차: a·b 두 번, 두 번 다 짚은 문제만
await setStage('context', 'running', attempt2);
const rd0 = await ins('context_round', { id: randomUUID(), pipeline_run_id: run, round_no: 0, input_set_id: v1 });
await rejects('0회차가 끝나기 전에 1회차 열기', () => ins('context_round', { id: randomUUID(), pipeline_run_id: run, round_no: 1, input_set_id: v1 }), /revised first|duplicate/);
const cA0 = await succeed(await ins('model_call', callRow(run, 'context', 0, 'r0a', sha('ctx|r0|a'), { pass: 'a' })), run, { problems: 2 }, [9000, 0, 500, 300], 15000);
const cB0 = await succeed(await ins('model_call', callRow(run, 'context', 0, 'r0b', sha('ctx|r0|b'), { pass: 'b' })), run, { problems: 2 }, [9000, 0, 480, 290], 14000);
await rejects('같은 회차 a 호출이 두 번 성공', inTx(async (tx) => succeed(await ins('model_call', callRow(run, 'context', 0, 'r0a2', sha('ctx|r0|a|2'), { pass: 'a' }), tx), run, {}, undefined, undefined, tx)), /model_call_context_pass_once/);
await rejects('맥락 분석 호출에 a/b 표시가 없음', () => ins('model_call', callRow(run, 'context', 0, 'r0x', sha('ctx|r0|x'))), /check constraint/);
await rejects('a 자리에 b 호출을 연결', () => db.query(`UPDATE ${S}.context_round SET call_a_id=$2 WHERE id=$1`, [rd0, cB0]), /pass-a/);
await db.query(`UPDATE ${S}.context_round SET call_a_id=$2, call_b_id=$3 WHERE id=$1`, [rd0, cA0, cB0]);
const prob = (round, ps, ord, type, steps, why = 'reason in one line') => ({ id: randomUUID(), round_id: round, pass: ps, ord, type, step_idx: steps, why });
const pMiss = await ins('problem', prob(rd0, 'a', 0, 'missing', [1], 'noodles appear but are never cooked'));
await ins('problem', prob(rd0, 'a', 1, 'order', [3]));
await ins('problem', prob(rd0, 'b', 0, 'missing', [1, 2]));
await ins('problem', prob(rd0, 'b', 1, 'mixed', [0]));
await rejects('입력 세트에 없는 단계 번호로 문제 기록', () => ins('problem', prob(rd0, 'b', 2, 'order', [7])), /not in the input set/);
const agreed = (await db.query(`SELECT type, step_idx::text s, start_ms, end_ms FROM ${S}.problem_agreed WHERE round_id=$1`, [rd0])).rows;
check(agreed.length === 1 && agreed[0].type === 'missing' && agreed[0].start_ms === 40000 && agreed[0].end_ms === 100000,
  '두 번 다 짚은 문제 = missing(단계 1, 40~100초) 하나. a만 짚은 order·b만 짚은 mixed는 제외', JSON.stringify(agreed));
await rejects('두 번 다 짚은 문제가 있는데 통과 처리', () => db.query(`UPDATE ${S}.context_round SET state='passed',finished_at=clock_timestamp() WHERE id=$1`, [rd0]), /cannot pass/);

// ---------------------------------------------------------------- 7. 1회차 루프: 점진 재분할(k=1 -> 2), 확인 호출
const pOrderA = (await one(`SELECT id FROM ${S}.problem WHERE round_id=$1 AND pass='a' AND type='order'`, [rd0])).id;
const rs = (pid, segId, k) => ({ id: randomUUID(), problem_id: pid, segment_id: segId, k });
await rejects('한 번만 짚은 문제(order)를 재분할', () => ins('resplit', rs(pOrderA, seg[9], 1)), /only agreed/);
await rejects('문제 단계 밖의 구간을 재분할', () => ins('resplit', rs(pMiss, seg[0], 1)), /problem steps/);
await rejects('k=1 없이 k=2부터', () => ins('resplit', rs(pMiss, seg[2], 2)), /k=1 verified/);
const k1 = await ins('resplit', rs(pMiss, seg[2], 1));
// 문제 하나가 단계를 여럿 짚으면 단계마다(구간마다) 따로 나눈다(402 bfb2 클립). 같은 구간·같은 k는 한 번만.
const other = await ins('resplit', rs(pMiss, seg[4], 1));
await rejects('같은 문제·같은 구간·같은 k를 두 번', () => ins('resplit', rs(pMiss, seg[4], 1)), /duplicate key/);
await db.query(`DELETE FROM ${S}.resplit WHERE id=$1`, [other]);   // 시나리오를 짧게 하려고 둘째 구간은 여기서 거둔다
const part = (s, e) => segRow(run, s, e, { origin: 'resplit', split_from_id: seg[2] });
await rejects('최소 길이보다 짧은 조각', () => ins('segment', part(40000, 41000)), /shorter than min_len_ms/);
await rejects('나뉜 구간 밖으로 나간 조각', () => ins('segment', part(35000, 45000)), /strictly inside/);
const k1parts = [await ins('segment', part(40000, 50000)), await ins('segment', part(50000, 60000))];
for (const [i, s] of k1parts.entries()) await ins('resplit_part', { resplit_id: k1, idx: i, segment_id: s });
await rejects('조각 라벨 없이 결과 기록', () => db.query(`UPDATE ${S}.resplit SET unverified_reason='same_labels', fixed=false WHERE id=$1`, [k1]), /labeled before/);
await rejects('0회차 라벨을 재분할 조각 라벨로 연결', async () => {
  const old = await ins('segment_label', { id: randomUUID(), segment_id: k1parts[0], source: 'ai', call_id: cL1, verb: 'cut', object: 'onion', mixed: false });
  await db.query(`UPDATE ${S}.resplit_part SET label_id=$2 WHERE resplit_id=$1 AND idx=0`, [k1, old]);
}, /label call of the loop round/);
const cLk1 = await succeed(await ins('model_call', callRow(run, 'label', 1, 'r1k1', sha('label|r1k1'))), run, {});
const k1lab = await label(cLk1, k1parts);   // 두 조각 모두 cut onion -> 라벨이 같음
for (const [i, l] of k1lab.entries()) await db.query(`UPDATE ${S}.resplit_part SET label_id=$3 WHERE resplit_id=$1 AND idx=$2`, [k1, i, l]);
await db.query(`UPDATE ${S}.resplit SET unverified_reason='same_labels', fixed=false WHERE id=$1`, [k1]);
ok('k=1: 조각 라벨이 모두 같아 확인 호출 없이 "못 고침"(same_labels, 402 step_down과 같음)');
await rejects('결과를 적은 재분할 고치기', () => db.query(`UPDATE ${S}.resplit SET fixed=true WHERE id=$1`, [k1]), /final/);
const k2 = await ins('resplit', rs(pMiss, seg[2], 2));
const k2parts = [];
for (const [s, e] of [[40000, 47000], [47000, 53000], [53000, 60000]]) k2parts.push(await ins('segment', part(s, e)));
const k2lab = await label(await succeed(await ins('model_call', callRow(run, 'label', 1, 'r1k2', sha('label|r1k2'))), run, {}), k2parts, undefined, ['cut', 'add', 'stir']);
for (const [i, s] of k2parts.slice(0, 2).entries()) await ins('resplit_part', { resplit_id: k2, idx: i, segment_id: s, label_id: k2lab[i] });
const cV2 = await succeed(await ins('model_call', callRow(run, 'verify', 1, 'r1k2', sha('verify|r1k2'))), run, { results: [{ case: 1, fixed: true }] });
await rejects('k=2인데 조각 2개만 기록하고 확인', () => db.query(`UPDATE ${S}.resplit SET verify_call_id=$2, verify_case=1, fixed=true WHERE id=$1`, [k2, cV2]), /needs 3 parts/);
await ins('resplit_part', { resplit_id: k2, idx: 2, segment_id: k2parts[2], label_id: k2lab[2] });
await rejects('조각 라벨이 다른데 확인 없이 "못 고침"', () => db.query(`UPDATE ${S}.resplit SET unverified_reason='same_labels', fixed=false WHERE id=$1`, [k2]), /verify call is required/);
await db.query(`UPDATE ${S}.resplit SET verify_call_id=$2, verify_case=1, fixed=true WHERE id=$1`, [k2, cV2]);
await rejects('고쳤다고 확인된 뒤 k=3', () => ins('resplit', rs(pMiss, seg[2], 3)), /k=2 verified as not fixed/);
ok('k=2(3조각, 라벨이 다름) -> 확인 호출 case 1 "고침": 한 단계씩, 조각 라벨 -> 확인 순서');

// 새 세트 v2: 구간 2를 3조각으로 바꾸고 다시 묶는다. 합치기는 막힌다.
const segV2 = [seg[0], seg[1], ...k2parts, ...seg.slice(3)];
const v2 = await ins('segment_set', { id: randomUUID(), pipeline_run_id: run, version: 2, parent_id: v1 });
for (const [i, s] of segV2.entries()) await ins('set_segment', { set_id: v2, idx: i, segment_id: s });
const cG1 = await succeed(await ins('model_call', callRow(run, 'group', 1, 'r1miss1', sha('group|r1'))), run, { steps: 5 });
for (const [i, [a, b, n]] of [[0, 1, 'cut the onion'], [2, 3, 'fry the onion'], [4, 6, 'cook the noodles'], [7, 9, 'boil the soup'], [10, 11, 'plate the dish']].entries()) {
  await ins('step', stepRow(v2, i, a, b, n, cG1));
}
await rejects('세트 구간이 쓰는 라벨을 고르지 않고 봉인', () => db.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [v2]), /point to the label/);
// 범위가 그대로인 구간은 v1과 같은 라벨, 새 조각은 채택된 k=2 시도의 라벨
await db.query(`UPDATE ${S}.set_segment n SET label_id=o.label_id FROM ${S}.set_segment o WHERE n.set_id=$1 AND o.set_id=$2 AND o.segment_id=n.segment_id`, [v2, v1]);
await bind(v2, k2parts, k2lab);
await db.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [v2]);
const merged = await ins('segment', segRow(run, 0, 40000));
const v3 = await ins('segment_set', { id: randomUUID(), pipeline_run_id: run, version: 3, parent_id: v2 });
const mergedLab = await ins('segment_label', { id: randomUUID(), segment_id: merged, source: 'ai', call_id: cLk1, verb: 'cut', object: 'onion', mixed: false });
for (const [i, s] of [merged, ...segV2.slice(2)].entries()) await ins('set_segment', { set_id: v3, idx: i, segment_id: s });
await db.query(`UPDATE ${S}.set_segment n SET label_id=o.label_id FROM ${S}.set_segment o WHERE n.set_id=$1 AND o.set_id=$2 AND o.segment_id=n.segment_id`, [v3, v2]);
await bind(v3, [merged], [mergedLab]);
await ins('step', stepRow(v3, 0, 0, segV2.length - 2, 'all', cG1));
await rejects('맴돌기 금지: 나눈 경계를 다시 합친 구간(0~40초)이 든 세트 봉인', () => db.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [v3]), /merging split boundaries/);
await db.query(`DELETE FROM ${S}.step WHERE set_id=$1`, [v3]);
await db.query(`DELETE FROM ${S}.set_segment WHERE set_id=$1`, [v3]);
await db.query(`DELETE FROM ${S}.segment_set WHERE id=$1`, [v3]);
await rejects('회차 출력 세트의 부모가 입력 세트가 아님', () => db.query(`UPDATE ${S}.context_round SET state='revised',output_set_id=$2,finished_at=clock_timestamp() WHERE id=$1`, [rd0, v1]), /foreign key/);
await db.query(`UPDATE ${S}.context_round SET state='revised',output_set_id=$2,finished_at=clock_timestamp() WHERE id=$1`, [rd0, v2]);
const reuse = await one(`SELECT count(*) FILTER (WHERE l.call_id IN ($2,$3))::int old, count(*)::int n FROM ${S}.set_segment m
  JOIN ${S}.segment_label l ON l.id=m.label_id WHERE m.set_id=$1`, [v2, cL1, cL2]);
check(reuse.n === 12 && reuse.old === 9, 'v2 구간 12개 모두 쓰는 라벨이 있음: 범위가 그대로인 9개는 0회차 라벨을 그대로 씀(다시 안 부름), 새 조각 3개는 채택된 k=2 라벨', JSON.stringify(reuse));
// 문제 처리 기록: 0회차의 두 번 다 짚은 문제를 1회차가 어떻게 다뤘는지
const act = (pid, step, action, outcome, extra = {}) => ins('problem_action', { problem_id: pid, step_idx: step, action, outcome, ...extra });
await rejects('한 번만 짚은 문제에 처리 기록', () => act(pOrderA, 3, 'review', 'sent_to_review'), /agreed problems/);
await rejects('빠진 단계를 합치기로 처리했다고 기록', () => act(pMiss, 1, 'merge', 'changed'), /cannot be handled by merge/);
await rejects('사람 확인 항목 없이 review로 기록', () => act(pMiss, 1, 'review', 'sent_to_review'), /review item/);
await rejects('다시 묶기인데 묶기 호출 없음', () => act(pMiss, 1, 'regroup', 'changed'), /check constraint|cannot be handled/);
await act(pMiss, 1, 'resplit', 'changed', { call_id: cG1 });
ok('문제 처리 기록: missing(단계 1) -> resplit, changed, 다시 묶기 호출 연결');

// ---------------------------------------------------------------- 8. 1회차 맥락 분석: 같은 문제를 다시 짚음 -> 사람 확인
const rd1 = await ins('context_round', { id: randomUUID(), pipeline_run_id: run, round_no: 1, input_set_id: v2 });
const cA1 = await succeed(await ins('model_call', callRow(run, 'context', 1, 'r1a', sha('ctx|r1|a'), { pass: 'a' })), run, {});
const cB1 = await succeed(await ins('model_call', callRow(run, 'context', 1, 'r1b', sha('ctx|r1|b'), { pass: 'b' })), run, {});
await db.query(`UPDATE ${S}.context_round SET call_a_id=$2, call_b_id=$3 WHERE id=$1`, [rd1, cA1, cB1]);
const pAgain = await ins('problem', prob(rd1, 'a', 0, 'missing', [2]));
await ins('problem', prob(rd1, 'b', 0, 'missing', [2]));
const pOrd = await ins('problem', prob(rd1, 'a', 1, 'order', [4]));
await ins('problem', prob(rd1, 'b', 1, 'order', [4]));
await rejects('맴돌기 금지: 0회차에 이미 나눠 본 문제(같은 유형·겹치는 시간)를 다시 재분할', () => ins('resplit', rs(pAgain, seg[3], 1)), /repeat/);
const rv = (pid, s, e, reason) => ({ id: randomUUID(), pipeline_run_id: run, round_id: rd1, problem_id: pid, start_ms: s, end_ms: e, reason, why: 'sent to a person' });
await ins('review_item', rv(pAgain, 40000, 100000, 'repeat'));
await ins('review_item', rv(pOrd, 160000, 200000, 'order'));
await rejects('문제 연결 없는 no_signal 사람 확인', () => ins('review_item', { ...rv(null, 0, 1000, 'no_signal') }), /check constraint/);
await act(pAgain, 2, 'review', 'sent_to_review', { note: 'repeat' });
await act(pOrd, 4, 'review', 'sent_to_review');
await db.query(`UPDATE ${S}.context_round SET state='stopped',stop_reason='no_change',finished_at=clock_timestamp() WHERE id=$1`, [rd1]);
await rejects('끝난 회차 고치기', () => db.query(`UPDATE ${S}.context_round SET stop_reason='max_rounds' WHERE id=$1`, [rd1]), /finished/);
await setStage('context', 'succeeded');
await rejects('사람 확인이 남았는데 실행 성공 처리', () => db.query(`UPDATE ${S}.pipeline_run SET state='succeeded',finished_at=clock_timestamp(),final_set_id=$2 WHERE id=$1`, [run, v2]), /can succeed only/);
await rejects('실행 도중 최종 세트 지정', () => db.query(`UPDATE ${S}.pipeline_run SET final_set_id=$2 WHERE id=$1`, [run, v2]), /only when the run finishes/);
await rejects('최종 세트 없이 끝내기', () => db.query(`UPDATE ${S}.pipeline_run SET state='needs_review',finished_at=clock_timestamp() WHERE id=$1`, [run]), /final_set_id/);
await rejects('마지막 세트가 아닌 v1을 최종 세트로', () => db.query(`UPDATE ${S}.pipeline_run SET state='needs_review',finished_at=clock_timestamp(),final_set_id=$2 WHERE id=$1`, [run, v1]), /final_set_id/);
await db.query(`UPDATE ${S}.pipeline_run SET state='needs_review',finished_at=clock_timestamp(),final_set_id=$2 WHERE id=$1`, [run, v2]);
ok('1회차: 반복 문제·순서 모순 2건 사람 확인 목록 -> 회차 stopped(no_change) -> 실행 needs_review, 최종 세트 v2');
await rejects('사람 확인 해결자 없이 resolved', () => db.query(`UPDATE ${S}.review_item SET state='resolved' WHERE problem_id=$1`, [pOrd]), /check constraint/);
await ins('segment_label', { id: randomUUID(), segment_id: seg[9], source: 'human', verb: 'transfer', object: 'soup', description: '그릇에 담는다', reviewed_by: 'reviewer-1' });
await rejects('사람 라벨인데 검수자 없음', () => ins('segment_label', { id: randomUUID(), segment_id: seg[9], source: 'human', verb: 'transfer' }), /check constraint/);
ok('사람이 고친 라벨은 새 행(human)으로 추가, AI 초안은 그대로 둠');

// ---------------------------------------------------------------- 읽기 뷰: 내보내기·진행률·사람 확인 목록
const exp = (layer) => db.query(`SELECT idx, start_s::text s, end_s::text e, label, label_source, final FROM ${S}.label_draft WHERE pipeline_run_id=$1 AND layer=$2 ORDER BY idx`, [run, layer]);
const fineRows = (await exp('fine')).rows;
check(fineRows.length === 12 && fineRows.every((x) => x.final) && fineRows[0].s === '0.000' && fineRows[11].e === '200.000',
  'label_export fine: 최종 세트 v2의 작은 구간 12개, 0~200초, 초 단위(start_s,end_s)', JSON.stringify(fineRows.map((x) => [x.s, x.e])));
const f9 = fineRows.find((x) => x.s === '180.000'), f8 = fineRows.find((x) => x.s === '160.000'), f2 = fineRows.find((x) => x.s === '47.000');
check(f9.label === 'transfer soup' && f9.label_source === 'human', 'label_export: 사람이 고친 라벨이 있으면 그것을 냄(180초 구간: transfer soup, human)', JSON.stringify(f9));
check(f8.label === null && f8.label_source === 'missing', 'label_export: 답에 빠진 구간은 label NULL, missing(160초 구간)', JSON.stringify(f8));
check(f2.label === 'add onion' && f2.label_source === 'ai', 'label_export: 새 조각은 채택된 k=2 라벨(47초 구간: add onion)', JSON.stringify(f2));
const stepRows = (await exp('step')).rows.map((x) => `${x.s}-${x.e} ${x.label}`);
check(JSON.stringify(stepRows) === JSON.stringify(['0.000-40.000 cut the onion', '40.000-53.000 fry the onion', '53.000-100.000 cook the noodles', '100.000-160.000 boil the soup', '160.000-200.000 plate the dish']),
  'label_export step: 단계 5개(이름·범위)', JSON.stringify(stepRows));
const prog = await one(`SELECT state, current_stage, rounds, last_round_state, calls_succeeded, calls_failed, calls_running, open_reviews, current_set_version, segments, steps
  FROM ${S}.run_progress WHERE pipeline_run_id=$1`, [run]);
check(prog.state === 'needs_review' && prog.current_stage === 'done' && prog.rounds === 2 && prog.last_round_state === 'stopped' && prog.calls_succeeded === 11
  && prog.calls_failed === 1 && prog.calls_running === 0 && prog.open_reviews === 2 && prog.current_set_version === 2 && prog.segments === 12 && prog.steps === 5,
'run_progress 끝난 뒤: needs_review, 회차 2(마지막 stopped), 호출 성공 11·실패 1, 열린 사람 확인 2, 세트 v2(구간 12·단계 5)', JSON.stringify(prog));
const queue = (await db.query(`SELECT reason, problem_type, start_s::text s, end_s::text e, steps FROM ${S}.review_queue WHERE pipeline_run_id=$1 ORDER BY start_s`, [run])).rows;
check(queue.length === 2 && queue[0].reason === 'repeat' && queue[0].steps === 'fry the onion / cook the noodles'
  && queue[1].reason === 'order' && queue[1].steps === 'plate the dish',
'review_queue: 열린 항목 2개, 사유·범위와 걸친 단계 이름(repeat 40~100초: fry·cook, order 160~200초: plate the dish)', JSON.stringify(queue));
await db.query(`UPDATE ${S}.review_item SET state='resolved', resolved_by='reviewer-1', resolved_at=clock_timestamp() WHERE problem_id=$1`, [pOrd]);
const after = await one(`SELECT (SELECT count(*)::int FROM ${S}.review_queue WHERE pipeline_run_id=$1) q, (SELECT open_reviews FROM ${S}.run_progress WHERE pipeline_run_id=$1) o`, [run]);
check(after.q === 1 && after.o === 1, '사람이 하나 해결하면 review_queue·run_progress 모두 1개로', JSON.stringify(after));

const tally = (await db.query(`SELECT purpose||' r'||round_no||' '||state||' '||count(*) t FROM ${S}.model_call WHERE pipeline_run_id=$1
  GROUP BY purpose, round_no, state ORDER BY purpose, round_no, state`, [run])).rows.map((x) => x.t).join(', ');
check(tally === 'context r0 succeeded 2, context r1 succeeded 2, group r0 succeeded 1, group r1 succeeded 1, label r0 abandoned 1, label r0 failed 1, label r0 succeeded 2, label r1 succeeded 2, verify r1 succeeded 1',
  '호출 집계: ' + tally, tally);
const gaps = (await db.query(`SELECT field||'#'||item g FROM ${S}.test_record_gap WHERE pipeline_run_id=$1 ORDER BY 1`, [run])).rows.map((x) => x.g);
check(JSON.stringify(gaps) === '["segment_label.description#180000"]', '시험 실행 점검 뷰: 설명이 빠진 곳은 180초 구간 하나 (' + gaps.join(', ') + ')', JSON.stringify(gaps));

// ---------------------------------------------------------------- 9. 운용 실행: 서술 칸 비움, 회차 상한·시간 상한
async function quickRun(key, extra) {
  const R = await newRequest(key), id = randomUUID();
  await ins('pipeline_run', runRow(id, R, 'ops', { duration_ms: 60000, ...extra }));
  const sg = [];
  for (let i = 0; i < 3; i++) sg.push(await ins('segment', segRow(id, i * 20000, (i + 1) * 20000)));
  const cl = await succeed(await ins('model_call', callRow(id, 'label', 0, 'base', sha(key + 'l'))), id, {}, null);
  const labs = [];
  for (const s of sg) labs.push(await ins('segment_label', { id: randomUUID(), segment_id: s, source: 'ai', call_id: cl, verb: 'stir', object: '', mixed: false }));
  const cg = await succeed(await ins('model_call', callRow(id, 'group', 0, 'base', sha(key + 'g'))), id, {}, null);
  const sets = [];
  for (const v of [1, 2]) {
    const s = await ins('segment_set', { id: randomUUID(), pipeline_run_id: id, version: v, parent_id: sets.at(-1) ?? null });
    for (const [i, x] of sg.entries()) await ins('set_segment', { set_id: s, idx: i, segment_id: x, label_id: labs[i] });
    await ins('step', stepRow(s, 0, 0, 2, 'stir the soup', cg));
    await db.query(`UPDATE ${S}.segment_set SET sealed_at=clock_timestamp() WHERE id=$1`, [s]);
    sets.push(s);
  }
  const r0 = await ins('context_round', { id: randomUUID(), pipeline_run_id: id, round_no: 0, input_set_id: sets[0] });
  const a = await succeed(await ins('model_call', callRow(id, 'context', 0, 'r0a', sha(key + 'a'), { pass: 'a' })), id, {}, null, 20000);
  const b = await succeed(await ins('model_call', callRow(id, 'context', 0, 'r0b', sha(key + 'b'), { pass: 'b' })), id, {}, null, 20000);
  await ins('problem', { id: randomUUID(), round_id: r0, pass: 'a', ord: 0, type: 'mixed', step_idx: [0] });
  await db.query(`UPDATE ${S}.context_round SET call_a_id=$2,call_b_id=$3,state='revised',output_set_id=$4,finished_at=clock_timestamp() WHERE id=$1`, [r0, a, b, sets[1]]);
  return { id, sets };
}
const ops1 = await quickRun('k2', { max_rounds: 1, time_budget_ms: 30000 });
const opsGaps = (await one(`SELECT count(*)::int n FROM ${S}.test_record_gap WHERE pipeline_run_id=$1`, [ops1.id])).n;
check(opsGaps === 0, '운용 실행: 라벨 설명·문제 근거 없이(NULL) 저장, 점검 뷰 대상 아님(0건), 사용량 모름은 NULL', opsGaps);
await succeed(await ins('model_call', callRow(ops1.id, 'label', 1, 'r1k1', sha('k2-loop'))), ops1.id, {}, null, 31000);
await rejects('시간 상한: 루프 호출이 30초를 넘게 썼는데 다음 회차 열기', () => ins('context_round', { id: randomUUID(), pipeline_run_id: ops1.id, round_no: 1, input_set_id: ops1.sets[1] }), /time budget exceeded/);
const ops2 = await quickRun('k3', { max_rounds: 0 });
await rejects('회차 상한(max_rounds 0)을 넘는 회차 열기', () => ins('context_round', { id: randomUUID(), pipeline_run_id: ops2.id, round_no: 1, input_set_id: ops2.sets[1] }), /exceeds max_rounds/);
await rejects('실행 도중 기록 범위 바꾸기(운용 -> 시험)', () => db.query(`UPDATE ${S}.pipeline_run SET record_mode='test' WHERE id=$1`, [ops1.id]), /record_mode is fixed/);
await rejects('실행 도중 시간 상한 늘리기', () => db.query(`UPDATE ${S}.pipeline_run SET time_budget_ms=600000 WHERE id=$1`, [ops1.id]), /settings are fixed/);

// ---------------------------------------------------------------- 10. (실제 PostgreSQL에서만) 두 연결이 같은 호출을 동시에 성공으로 쓰기
// PGlite는 연결이 하나뿐이라 이 경쟁을 만들 수 없다. 두 번째 연결은 첫 연결이 커밋할 때까지 기다렸다가 고유 인덱스에서 거절돼야 한다.
// v1.5: 끝난 실행에는 호출을 더할 수 없으므로 아직 진행 중인 운용 실행(ops1)에서 경쟁시킨다.
if (process.env.CHECK_PG_URL) {
  const pg = pgModule();
  const [c1, c2] = [new pg.Client({ connectionString: process.env.CHECK_PG_URL }), new pg.Client({ connectionString: process.env.CHECK_PG_URL })];
  await c1.connect(); await c2.connect();
  const key = sha('race|label'), f1 = fileRow(ops1.id, 'answer', 'race/1.json', attempt2), f2 = fileRow(ops1.id, 'answer', 'race/2.json', attempt2);
  const won = (q, f) => ins('model_call', callRow(ops1.id, 'label', 2, 'race', key, { state: 'succeeded', answer_file_id: f.id, elapsed_ms: 1,
    finished_at: new Date().toISOString(), actual_model: 'gpt-6-luna' }), q);
  await c1.query('BEGIN'); await c2.query('BEGIN');
  await ins('run_file', f1, c1); await ins('run_file', f2, c2);
  await won(c1, f1);
  let waited = false;
  const second = won(c2, f2).then(() => 'committed', (e) => e.message);
  await new Promise((r) => setTimeout(r, 300));
  waited = (await Promise.race([second, Promise.resolve('pending')])) === 'pending';
  await c1.query('COMMIT');
  const res = await second;
  await c2.query('ROLLBACK');
  check(waited && /model_call_success_once/.test(res), '두 연결 동시 경쟁: 두 번째 연결은 첫 연결 커밋까지 기다린 뒤 같은 call_key 성공이 거절됨 -> ' + res.split('\n')[0], `${waited} ${res}`);
  await c1.end(); await c2.end();
}

const stages = (await one(`SELECT string_agg(stage||':'||state, ' ' ORDER BY robotable_service.stage_rank(stage)) s FROM ${S}.stage_run WHERE pipeline_run_id=$1`, [run])).s;
ok('최종 단계 상태 ' + stages);

// ---------------------------------------------------------------- 11. (v1.5) 루프·재분할·사람 확인까지 다 있는 실행을 폐기 정리
// 테이블 15개가 모두 행을 가진 실행이라 정리 순서(자식 -> 부모)를 빠짐없이 확인한다.
{
  const before = await runRowCounts(db, run);
  const empty = Object.entries(before).filter(([, n]) => n === 0).map(([t]) => t);
  check(empty.length === 0, '정리 전: 이 실행은 분석 테이블 15개 모두에 행이 있음', empty.join(','));
  const othersBefore = (await allAnalysisRows(db)) - Object.values(before).reduce((a, b) => a + b, 0);
  await rejects('정리 함수 밖에서 봉인된 세트의 행 지우기', () => db.query(`DELETE FROM ${S}.set_segment WHERE set_id=(SELECT final_set_id FROM ${S}.pipeline_run WHERE id=$1)`, [run]), /is sealed/);
  await rejects('판정 없이 보존 상태를 직접 바꾸기', () => db.query(`UPDATE ${S}.pipeline_run SET retention='kept' WHERE id=$1`, [run]), /only through run_verdict/);
  await rejects('사람 확인이 남은 needs_review 실행을 keep', () => ins('run_verdict', verdictRow(run, R1, 'keep')), /keep needs a succeeded run/);
  await ins('run_verdict', verdictRow(run, R1, 'discard', { score: 0.31, reason_code: 'below_threshold', reason: '단계 수 부족' }));
  await rejects('lease가 살아 있는 attempt가 있으면 정리 거절(재개 중일 수 있음)', () => db.query(`SELECT ${S}.purge_run($1)`, [run]), /live attempt/);
  await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE request_id=$1`, [R1.req]);
  const files = before.run_file;
  const n = Number((await one(`SELECT ${S}.purge_run($1, 'chunks/check/') AS n`, [run])).n);
  const afterRows = await runRowCounts(db, run);
  const left = Object.entries(afterRows).filter(([, k]) => k > 0).map(([t, k]) => `${t} ${k}`);
  check(left.length === 0 && n === files + 1, `정리 뒤: 15개 테이블에 남은 행 0, 파일 경로 ${files}개 + 청크 폴더 1개를 file_gc로`, `${left.join(',')} n=${n}`);
  const othersAfter = await allAnalysisRows(db);
  check(othersAfter === othersBefore, `다른 실행(운용 시험 실행 2개)의 행 ${othersBefore}개는 그대로`, `${othersBefore} -> ${othersAfter}`);
  const v = await one(`SELECT score::text, reason_code, run_state, purged_at IS NOT NULL p, files_queued FROM ${S}.run_verdict WHERE pipeline_run_id=$1`, [run]);
  check(v.score === '0.3100' && v.reason_code === 'below_threshold' && v.run_state === 'needs_review' && v.p && v.files_queued === n,
    '판정 근거(점수 0.31·사유·판정 당시 실행 상태)는 정리 뒤에도 남고, 정리 시각·파일 수가 적힘', JSON.stringify(v));
}
const tables = (await one(`SELECT count(*)::int n FROM information_schema.tables WHERE table_schema=$1 AND table_type='BASE TABLE'`, [S])).n;
console.log(`\n${pass} PASS / ${fail} FAIL · robotable_service 테이블 ${tables}개 · PostgreSQL ${(await one('SHOW server_version')).server_version}`);
process.exit(fail ? 1 : 0);
