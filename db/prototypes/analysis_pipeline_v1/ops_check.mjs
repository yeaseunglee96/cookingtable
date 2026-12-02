// v1.5 운영 시나리오: 잦은 폐기, 실패 뒤 재개·재시도 상한, 공개 읽기와 정리의 분리.
// 장효준 님 요청(2026-11-05) 8가지를 DB가 맡는 범위에서 확인한다. 서버 몫(정리 일정·연결 풀·복제본·캐시·큐)은 README 「DB와 서버의 역할」.
// 사용(저장소 루트): node db/prototypes/analysis_pipeline_v1/ops_check.mjs   (CHECK_PG_URL을 주면 실제 PostgreSQL, 두 연결 시험 포함)
// 선택: OPS_BG_RUNS(기본 30) = 정리 시간 측정 때 함께 둘 다른 실행 수
import { S, sha, randomUUID, openDb, applySchema, newRequest, claim, pgModule, runRowCounts, allAnalysisRows } from './lib.mjs';
import { pipelineWrites, retentionWrites, isRetryExhausted } from './writes.mjs';

const db = await openDb();
await applySchema(db);
let pass = 0, fail = 0;
const check = (cond, label, why) => { if (cond) { pass++; console.log('PASS', label); } else { fail++; console.log('FAIL', label, '-', why); } };
async function rejects(label, fn, pattern) {
  try { await fn(); fail++; console.log('FAIL', label, '- no error'); }
  catch (e) { check(pattern.test(e.message) || pattern.test(e.code ?? ''), label + ' -> ' + e.message.split('\n')[0], e.message); }
}
const one = async (sql, p = []) => (await db.query(sql, p)).rows[0];
const count = async (sql, p = []) => Number((await one(sql, p)).n);
const RW = retentionWrites(db);
const S1 = 1000;
const ok = (extra = {}) => ({ state: 'succeeded', answer: { key: `a/${randomUUID()}`, bytes: Buffer.from(randomUUID()) }, exit_code: 0, elapsed_ms: 1000,
  actual_model_missing_reason: 'codex exec 이벤트에 실제 모델 식별이 없음', ...extra });
const verdict = (v, extra = {}) => ({ verdict: v, judge_version: 'judge-v0', reason_code: v === 'keep' ? 'passed' : 'below_threshold', decided_by: 'judge:v0', ...extra });
// request-service가 실행을 끝내면 attempt를 닫는다(Requests.complete). 시험에서는 그 상태만 만든다.
const closeAttempt = (att) => db.query(`UPDATE ${S}.attempt SET state='succeeded', ended_at=clock_timestamp() WHERE id=$1`, [att]);

// 쓰기 계약(W1~W14)만으로 실행 하나를 끝까지: 작은 구간 nSeg개 -> 라벨 1번 -> 단계 묶기 1번 -> 맥락 분석 a·b(문제 없음) -> succeeded
async function fullRun(key, { nSeg = 6, sharedPrompt = null, finish = true } = {}) {
  const R = await newRequest(db, key);
  const att = await claim(db, R.req, 'worker-' + key);
  const W = pipelineWrites(db, { attemptId: att, epoch: 1, workerId: 'worker-' + key });
  const run = randomUUID(), dur = nSeg * 7500;
  await W.startRun({ id: run, request_id: R.req, input_id: R.input, input_sha256: R.inputSha, duration_ms: dur, pipeline_version: 'ops',
    record_mode: 'ops', config_json: {}, config_sha256: sha('cfg') });
  await W.startStage(run, 'embed');
  await W.completeEmbedding(run, { key: `emb/${key}.npy`, rows: Math.ceil(dur / S1), spec: sha('spec') });
  await W.startStage(run, 'segment');
  const v1 = await W.commitSegments(run, { key: `kts/${key}.json`, spec: sha('kts') }, Array.from({ length: nSeg + 1 }, (_, i) => i * 7500));
  await W.startStage(run, 'label');
  const prompt = sharedPrompt ?? { key: `p/${key}/label`, bytes: Buffer.from(key) };
  const cl = await W.beginCall(run, { purpose: 'label', round_no: 0, tag: 'base', call_key: sha(key + 'label'), requested_model: 'gpt-6-luna', prompt });
  await W.endCall(run, cl.id, ok(), async (t, id) => {
    const ids = await W.writeLabels(t, id, v1.segs.map(() => ({ verb: 'stir', object: 'soup', mixed: false })).map((x, i) => ({ ...x, segId: v1.segs[i].segId })));
    for (const [i, x] of v1.segs.entries()) await W.bindSet(t, v1.setId, x.segId, ids[i]);
  });
  await W.finishStage(run, 'label');
  await W.startStage(run, 'group');
  const g = await W.beginCall(run, { purpose: 'group', round_no: 0, tag: 'base', call_key: sha(key + 'group'), requested_model: 'gpt-6-luna' });
  await W.endCall(run, g.id, ok());
  const half = Math.floor(nSeg / 2);
  await W.sealSet(run, v1.setId, [{ first: 0, last: half - 1, name: 'chop', callId: g.id }, { first: half, last: nSeg - 1, name: 'stir the soup', callId: g.id }], { finishGroupStage: true });
  await W.startStage(run, 'context');
  const round = await W.openRound(run, 0, v1.setId);
  const ctx = async (pass) => {
    const c = await W.beginCall(run, { purpose: 'context', round_no: 0, pass, tag: 'r0' + pass, call_key: sha(key + 'ctx' + pass), requested_model: 'gpt-6-luna' });
    await W.endCall(run, c.id, ok());
    return c.id;
  };
  const a = await ctx('a'), b = await ctx('b');
  await W.tx((t) => W.attachRoundCalls(t, round, a, b));
  await W.commitRound(run, round, { state: 'passed' });
  if (finish) { await W.finishRun(run, 'succeeded', v1.setId); await closeAttempt(att); }
  return { run, R, att, W, setId: v1.setId };
}

// ================================================================ A. 폐기(요청 1~5)
console.log('-- A. 폐기');
const keep = await fullRun('keep');
const drop = await fullRun('drop');
// 같은 해시 주소 프롬프트를 두 실행이 함께 씀(해시 주소 파일은 실행 사이에서 겹칠 수 있음)
const shared = { key: 'p/shared/label-prompt', bytes: Buffer.from('same prompt bytes') };
const sh1 = await fullRun('sh1', { sharedPrompt: shared });
const sh2 = await fullRun('sh2', { sharedPrompt: shared });

// 3. 판정 전 데이터는 내보내기·공개에 나오지 않음
check(await count(`SELECT count(*) n FROM ${S}.label_export WHERE pipeline_run_id=$1`, [keep.run]) === 0
  && await count(`SELECT count(*) n FROM ${S}.label_draft WHERE pipeline_run_id=$1`, [keep.run]) === 8,
'(3) 판정 전(pending): label_export 0행, 내부용 label_draft에는 8행(작은 구간 6 + 단계 2)', 'export leaked');
const running = await fullRun('running', { finish: false });
await rejects('(3) 끝나지 않은 실행을 판정', () => RW.recordVerdict(running.run, verdict('keep')), /needs a finished run/);

// keep -> 내보내기·공개 읽기 모델
const vKeep = await RW.recordVerdict(keep.run, verdict('keep', { score: 0.92 }));
const pub = await one(`SELECT step_count, (SELECT string_agg(name||' '||start_ms||'-'||end_ms, ', ' ORDER BY idx) FROM ${S}.public_recipe_step s WHERE s.request_id=p.request_id) steps
  FROM ${S}.public_recipe p WHERE request_id=$1`, [keep.R.req]);
check(pub?.step_count === 2 && pub.steps === 'chop 0-22500, stir the soup 22500-45000', '(7) keep 판정: 같은 트랜잭션에서 공개 읽기 모델(public_recipe 단계 2개)로 복사', JSON.stringify(pub));
check(await count(`SELECT count(*) n FROM ${S}.label_export WHERE pipeline_run_id=$1`, [keep.run]) === 8, '(3) keep 뒤에는 label_export에 8행', 'no export');
await rejects('(1) 통과(kept) 실행은 정리하지 않음', () => RW.purgeRun(keep.run), /only discarded runs are purged/);

// discard -> 내보내기·검수 목록에서 바로 빠지고 정리 대기열로
await RW.recordVerdict(drop.run, verdict('discard', { score: 0.18, reason: '손이 화면 밖' }));
check(await count(`SELECT count(*) n FROM ${S}.label_draft WHERE pipeline_run_id=$1`, [drop.run]) === 0
  && await count(`SELECT count(*) n FROM ${S}.run_progress WHERE pipeline_run_id=$1`, [drop.run]) === 0,
'(1) discard 판정 즉시 읽기 뷰(label_draft·run_progress)에서 빠짐(행은 정리 전까지 남음)', 'still visible');
await rejects('(1) 폐기를 되돌려 keep', () => RW.recordVerdict(drop.run, verdict('keep')), /already discarded/);
await rejects('(4) 판정 행 고치기(점수 바꾸기)', () => db.query(`UPDATE ${S}.run_verdict SET score=0.99 WHERE pipeline_run_id=$1`, [drop.run]), /verdicts are immutable/);
await rejects('(4) 판정 행 지우기', () => db.query(`DELETE FROM ${S}.run_verdict WHERE pipeline_run_id=$1`, [drop.run]), /kept forever/);

// 5. 재개 중일 수 있는 실행은 정리하지 않음: 같은 요청을 다른 worker가 claim해 lease가 살아 있음
const lateAtt = await claim(db, drop.R.req, 'worker-late');
const queued = await one(`SELECT count(*)::int n FROM ${S}.run_verdict WHERE verdict='discard' AND purged_at IS NULL`);
await rejects('(5) lease가 살아 있는 attempt가 있는 폐기 실행 정리', () => RW.purgeNext(), /live attempt/);
check((await one(`SELECT count(*)::int n FROM ${S}.run_verdict WHERE verdict='discard' AND purged_at IS NULL`)).n === queued.n
  && (await runRowCounts(db, drop.run)).segment === 6, '(5) 거절된 정리는 아무것도 지우지 않고 대기열에 그대로', 'partial purge');
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [lateAtt]);

// 1·2. 정리: 실행 하나 = 트랜잭션 하나, 파일 경로는 같은 트랜잭션에서 file_gc로
const filesBefore = await count(`SELECT count(*) n FROM ${S}.run_file WHERE pipeline_run_id=$1`, [drop.run]);
const others = (await allAnalysisRows(db)) - Object.values(await runRowCounts(db, drop.run)).reduce((a, b) => a + b, 0);
const got = await RW.purgeNext();
const leftRows = Object.entries(await runRowCounts(db, drop.run)).filter(([, n]) => n > 0);
check(got?.runId === drop.run && leftRows.length === 0, '(1) 정리 작업이 대기열에서 집어 분석 테이블 15개의 행을 모두 지움', JSON.stringify({ got, leftRows }));
check(await allAnalysisRows(db) === others, `(1) 다른 실행의 행 ${others}개는 그대로`, 'collateral delete');
const gc = (await db.query(`SELECT storage_key, is_prefix FROM ${S}.file_gc WHERE pipeline_run_id=$1 ORDER BY storage_key`, [drop.run])).rows;
check(got.filesQueued === filesBefore + 1 && gc.length === filesBefore + 1 && gc.some((x) => x.is_prefix && x.storage_key === `chunks/${drop.run}/`),
  `(2) 지운 run_file 경로 ${filesBefore}개 + 임베딩 청크 폴더 1개가 file_gc로(고아 파일 없음)`, JSON.stringify(gc));
check(await count(`SELECT count(*) n FROM ${S}.file_gc_ready WHERE pipeline_run_id=$1`, [drop.run]) === filesBefore + 1, '(2) 다른 실행이 안 쓰는 경로라 모두 바로 지울 수 있음(file_gc_ready)', 'not ready');
const vd = await one(`SELECT score::text, reason, run_state, purged_at IS NOT NULL p FROM ${S}.run_verdict WHERE pipeline_run_id=$1`, [drop.run]);
check(vd.score === '0.1800' && vd.reason === '손이 화면 밖' && vd.run_state === 'succeeded' && vd.p, '(4) 판정 근거(점수·사유·판정 당시 상태)는 정리 뒤에도 남음', JSON.stringify(vd));
await rejects('(5) 정리 뒤 늦게 깨어난 worker가 W1로 실행을 다시 만들기', () => pipelineWrites(db, { attemptId: lateAtt, epoch: 2, workerId: 'worker-late' })
  .startRun({ id: randomUUID(), request_id: drop.R.req, input_id: drop.R.input, input_sha256: drop.R.inputSha, duration_ms: 45000, pipeline_version: 'ops',
    record_mode: 'ops', config_json: {}, config_sha256: sha('cfg') }), /stale_attempt/);
const lateAtt2 = await claim(db, drop.R.req, 'worker-late2');
await rejects('(5) 정리 뒤 새로 claim한 worker가 W1로 실행을 다시 만들기', () => pipelineWrites(db, { attemptId: lateAtt2, epoch: 3, workerId: 'worker-late2' })
  .startRun({ id: randomUUID(), request_id: drop.R.req, input_id: drop.R.input, input_sha256: drop.R.inputSha, duration_ms: 45000, pipeline_version: 'ops',
    record_mode: 'ops', config_json: {}, config_sha256: sha('cfg') }), /was discarded; no new run/);
await rejects('(1) 이미 정리한 실행을 다시 판정', () => RW.recordVerdict(drop.run, verdict('discard')), /does not exist/);
check(await RW.purgeNext() === null, '(1) 대기열이 비면 정리 작업은 아무것도 하지 않음', 'not empty');

// 2. 해시 주소 파일을 두 실행이 함께 쓰면, 한쪽만 정리했을 때 그 경로는 아직 지우지 않음
await RW.recordVerdict(sh1.run, verdict('discard'));
await RW.purgeRun(sh1.run);
const sharedReady = await count(`SELECT count(*) n FROM ${S}.file_gc_ready WHERE storage_key=$1`, [shared.key]);
const sharedQueued = await count(`SELECT count(*) n FROM ${S}.file_gc WHERE storage_key=$1`, [shared.key]);
check(sharedQueued === 1 && sharedReady === 0, '(2) 함께 쓰는 프롬프트 경로는 대기열에 있지만 다른 실행(sh2)이 가리키는 동안 file_gc_ready에 안 나옴', `${sharedQueued} ${sharedReady}`);
await RW.recordVerdict(sh2.run, verdict('discard'));
await RW.purgeRun(sh2.run);
check(await count(`SELECT count(*) n FROM ${S}.file_gc_ready WHERE storage_key=$1`, [shared.key]) === 2, '(2) 두 실행을 모두 정리하면 그 경로를 지울 수 있음', 'still blocked');

// 공개 철회: keep 뒤에 discard(takedown)
await RW.recordVerdict(keep.run, verdict('discard', { reason_code: 'takedown' }));
check(await count(`SELECT count(*) n FROM ${S}.public_recipe WHERE request_id=$1`, [keep.R.req]) === 0
  && await count(`SELECT count(*) n FROM ${S}.public_recipe_step WHERE request_id=$1`, [keep.R.req]) === 0
  && await count(`SELECT count(*) n FROM ${S}.label_export WHERE pipeline_run_id=$1`, [keep.run]) === 0,
'(7) 공개 철회(keep 뒤 discard): 공개 읽기 모델·내보내기에서 같은 트랜잭션에 빠짐', 'still public');
check(await count(`SELECT count(*) n FROM ${S}.run_verdict WHERE pipeline_run_id=$1`, [keep.run]) === 2, '(4) 판정은 쌓임(keep 0.92 -> discard takedown), 앞 판정을 덮지 않음', vKeep);
await RW.purgeRun(keep.run);

// ================================================================ B. 실패 재개와 재시도 상한(요청 5·6)
console.log('-- B. 실패 재개·재시도 상한');
// 6-1. 같은 입력(call_key)이 3번 실패하면 4번째는 부를 수 없음 -> W15 failRun(retry_exhausted)
const rt = await fullRun('retry', { finish: false });
// fullRun이 회차 0을 passed로 마쳤으므로, 실패 시험은 새 실행에서
const R2 = await newRequest(db, 'retry2');
let att = await claim(db, R2.req, 'w1');
let W = pipelineWrites(db, { attemptId: att, epoch: 1, workerId: 'w1' });
const run2 = randomUUID();
await W.startRun({ id: run2, request_id: R2.req, input_id: R2.input, input_sha256: R2.inputSha, duration_ms: 30000, pipeline_version: 'ops',
  record_mode: 'ops', config_json: {}, config_sha256: sha('cfg'), max_attempts: 3, max_call_tries: 3 });
await W.startStage(run2, 'embed');
await W.completeEmbedding(run2, { key: 'emb/r2.npy', rows: 30, spec: sha('spec') });
await W.startStage(run2, 'segment');
await W.commitSegments(run2, { key: 'kts/r2.json', spec: sha('kts') }, [0, 15000, 30000]);
await W.startStage(run2, 'label');
const key2 = sha('r2|label');
const callIn = { purpose: 'label', round_no: 0, tag: 'base', call_key: key2, requested_model: 'gpt-6-luna', prompt: { key: 'p/r2', bytes: Buffer.from('r2') } };
for (let i = 0; i < 3; i++) {
  const c = await W.beginCall(run2, callIn);
  await W.endCall(run2, c.id, { state: 'failed', error_code: 'no_answer', exit_code: 1, elapsed_ms: 500 });
}
let exhausted = null;
try { await W.beginCall(run2, callIn); } catch (e) { exhausted = e; }
check(isRetryExhausted(exhausted), '(6) 같은 call_key가 3번 실패하면 4번째 호출 시작을 DB가 거절(retry_exhausted) -> ' + (exhausted?.message ?? '').split('\n')[0], exhausted?.message);
const prog = await one(`SELECT calls_retried, attempts_used, max_attempts FROM ${S}.run_progress WHERE pipeline_run_id=$1`, [run2]);
check(prog.calls_retried === 3 && prog.attempts_used === 1 && prog.max_attempts === 3, '(6) 진행률에 다시 부른 횟수 3·attempt 1/3이 보임', JSON.stringify(prog));

// 5. 상한 안의 재개는 v1.4 그대로: 끊긴 worker의 started 호출을 abandoned로 닫고 다른 call_key는 이어서 부름(contract_check.mjs 17개도 그대로 통과)
const other = await W.beginCall(run2, { ...callIn, call_key: sha('r2|label|other') });
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [att]);
att = await claim(db, R2.req, 'w2');
W = pipelineWrites(db, { attemptId: att, epoch: 2, workerId: 'w2' });
const ab = await W.abandonStale(run2);
const again = await W.beginCall(run2, { ...callIn, call_key: sha('r2|label|other') });
check(ab.length === 1 && ab[0] === other.id && !again.reused, '(5) 상한 안에서는 재개 규칙 그대로: 끊긴 호출 abandoned, 같은 입력을 2번째로 부름', JSON.stringify(ab));

// 6-2. attempt 상한: 3번째 attempt까지만, 4번째 claim은 단계·호출을 쓸 수 없음
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [att]);
att = await claim(db, R2.req, 'w3');
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [att]);
att = await claim(db, R2.req, 'w4');
W = pipelineWrites(db, { attemptId: att, epoch: 4, workerId: 'w4' });
await rejects('(6) 4번째 attempt(max_attempts 3)가 새 호출 시작', () => W.beginCall(run2, { ...callIn, call_key: sha('r2|new') }), /retry_exhausted: attempt epoch 4/);
await rejects('(6) 4번째 attempt가 단계 진행', () => W.finishStage(run2, 'label'), /retry_exhausted: attempt epoch 4/);
await rejects('(6) 실패 사유 없이 failed', () => db.query(`UPDATE ${S}.pipeline_run SET state='failed', finished_at=clock_timestamp() WHERE id=$1`, [run2]), /check constraint/);
await W.failRun(run2, 'retry_exhausted');
check((await one(`SELECT state, error_code FROM ${S}.pipeline_run WHERE id=$1`, [run2])).error_code === 'retry_exhausted', '(6) 상한을 넘은 worker는 W15 failRun(retry_exhausted)으로 끝냄(이 쓰기는 허용)', 'not failed');
await rejects('(6) 끝난(failed) 실행을 다시 running으로', () => db.query(`UPDATE ${S}.pipeline_run SET state='running', error_code=NULL, finished_at=NULL WHERE id=$1`, [run2]), /run is finished/);
await rejects('(6) 끝난 실행에 호출 추가', () => db.query(`INSERT INTO ${S}.model_call(id,pipeline_run_id,purpose,round_no,tag,call_key,call_method,requested_model,requested_settings,attempt_id,epoch)
  VALUES ($1,$2,'label',0,'x',$3,'headless','m','{}',$4,1)`, [randomUUID(), run2, sha('x'), att]), /run is finished/);

// 6-3. worker가 다시 오지 않는 실행: 스케줄러가 끝냄(lease가 살아 있으면 거절)
await rejects('(6) lease가 살아 있는 실행을 스케줄러가 끝내기', () => RW.failWithoutWorker(rt.run, 'abandoned_worker'), /live attempt/);
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [rt.att]);
await RW.failWithoutWorker(rt.run, 'abandoned_worker');
check((await one(`SELECT state, error_code FROM ${S}.pipeline_run WHERE id=$1`, [rt.run])).state === 'failed', '(6) lease가 끝난 뒤 스케줄러가 failed(abandoned_worker)로 끝냄', 'not failed');
// 실패한 실행은 판정기가 폐기 -> 정리
await rejects('(6) 실패한 실행을 keep', () => RW.recordVerdict(run2, verdict('keep')), /keep needs a succeeded run/);
await RW.recordVerdict(run2, verdict('discard', { reason_code: 'analysis_failed' }));
await RW.recordVerdict(rt.run, verdict('discard', { reason_code: 'analysis_failed' }));
await rejects('(5) 실패로 끝났어도 그 worker의 lease가 남아 있으면 정리하지 않음', () => RW.purgeNext(), /live attempt/);
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [att]);
const p1 = await RW.purgeNext(), p2 = await RW.purgeNext();
check([p1?.runId, p2?.runId].sort().join() === [run2, rt.run].sort().join(), '(6) 실패 -> 폐기 판정(analysis_failed) -> 정리 작업이 오래된 것부터 집어 정리', JSON.stringify([p1, p2]));

// ================================================================ C. 읽기 부하·인덱스·vacuum(요청 7·8)
console.log('-- C. 읽기 부하·인덱스·vacuum');
const ANALYSIS = ['pipeline_run', 'stage_run', 'run_file', 'model_call', 'segment', 'segment_set', 'set_segment', 'step', 'segment_label', 'context_round',
  'problem', 'resplit', 'resplit_part', 'problem_action', 'review_item'];
// 8. 외래 키마다 그 열로 시작하는 인덱스가 있는지(없으면 부모 행을 지울 때마다 자식 테이블 전체를 훑음)
const noIndex = (await db.query(`
  SELECT c.conrelid::regclass::text AS t, c.conname
    FROM pg_constraint c JOIN pg_class r ON r.oid = c.conrelid JOIN pg_namespace n ON n.oid = r.relnamespace
   WHERE c.contype = 'f' AND n.nspname = $1 AND r.relname = ANY($2)
     AND NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid
       AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] @> c.conkey AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] <@ c.conkey
       -- 부분 인덱스는 조건이 '그 외래 키 열 IS NOT NULL'일 때만 외래 키 조회에 쓰인다(다른 열 조건이면 일부 행이 빠짐).
       AND (i.indpred IS NULL OR pg_get_expr(i.indpred, i.indrelid) ~ ('^\\(?' || (SELECT a.attname FROM pg_attribute a
             WHERE a.attrelid = c.conrelid AND a.attnum = c.conkey[1]) || ' IS NOT NULL\\)?$')))`,
[S, [...ANALYSIS, 'run_verdict', 'public_recipe', 'public_recipe_step', 'file_gc']])).rows;
check(noIndex.length === 0, '(8) 분석·판정·공개 테이블의 모든 외래 키에 그 열로 시작하는 인덱스가 있음', JSON.stringify(noIndex));
// 7. 공개 읽기 테이블은 분석 테이블을 가리키지 않음(정리·쓰기가 공개 읽기를 잠그지 않음)
const pubFk = (await db.query(`SELECT c.conrelid::regclass::text AS f, c.confrelid::regclass::text AS t FROM pg_constraint c
  WHERE c.contype='f' AND c.conrelid::regclass::text IN ($1,$2)`, [`${S}.public_recipe`, `${S}.public_recipe_step`])).rows;
check(pubFk.every((x) => !ANALYSIS.some((a) => x.t === `${S}.${a}`)), '(7) 공개 읽기 테이블의 외래 키는 request·run_verdict·public_recipe만(분석 테이블 없음): '
  + pubFk.map((x) => x.t.replace(S + '.', '')).join(', '), JSON.stringify(pubFk));
const av = (await db.query(`SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname=$1 AND reloptions @> ARRAY['autovacuum_vacuum_scale_factor=0.02']`, [S])).rows.map((x) => x.relname).sort();
check(av.join() === 'file_gc,model_call,run_file,segment,segment_label,set_segment', '(8) 쓰기·삭제가 잦은 테이블 6개는 autovacuum을 일찍(죽은 행 2%) 돌리게 설정: ' + av.join(', '), av.join());

// 정리 시간 측정: 10분 영상 크기(작은 구간 80개)의 실행을 다른 실행 사이에서 정리
const nBg = Number(process.env.OPS_BG_RUNS ?? 30);
const bg = [];
for (let i = 0; i < nBg; i++) bg.push(await fullRun('bg' + i, { nSeg: 80 }));
const target = bg[Math.floor(nBg / 2)];
const tRows = Object.values(await runRowCounts(db, target.run)).reduce((a, b) => a + b, 0);
await RW.recordVerdict(target.run, verdict('discard'));
const all0 = await allAnalysisRows(db);
const t0 = performance.now();
await RW.purgeRun(target.run, `chunks/${target.run}/`);
const ms = performance.now() - t0;
check(await allAnalysisRows(db) === all0 - tRows, `(1·8) 정리 시간 측정: 작은 구간 80개 실행(행 ${tRows}개)을 전체 ${all0}행 중에서 정리 ${ms.toFixed(1)} ms`, 'row mismatch');

// 7. (실제 PostgreSQL에서만) 정리 트랜잭션이 열려 있는 동안 다른 연결의 공개 읽기·다른 실행 쓰기가 기다리지 않음
if (process.env.CHECK_PG_URL) {
  const pg = pgModule();
  const [c1, c2] = [new pg.Client({ connectionString: process.env.CHECK_PG_URL }), new pg.Client({ connectionString: process.env.CHECK_PG_URL })];
  await c1.connect(); await c2.connect();
  const pubRun = bg[0], victim = bg[1], busy = bg[2];
  await RW.recordVerdict(pubRun.run, verdict('keep'));
  await RW.recordVerdict(victim.run, verdict('discard'));
  await c1.query('BEGIN');
  await c1.query(`SELECT ${S}.purge_run($1)`, [victim.run]);
  // c1이 커밋하지 않은 채로: c2가 공개 읽기·다른 실행의 내보내기·다른 실행의 새 호출을 함
  await c2.query(`SET lock_timeout = '500ms'`);
  const t1 = performance.now();
  const steps = (await c2.query(`SELECT count(*)::int n FROM ${S}.public_recipe_step WHERE request_id=$1`, [pubRun.R.req])).rows[0].n;
  const exp = (await c2.query(`SELECT count(*)::int n FROM ${S}.label_export WHERE pipeline_run_id=$1`, [pubRun.run])).rows[0].n;
  const readMs = performance.now() - t1;
  // 다른 실행(busy)은 아직 끝나지 않았다고 보고 호출 장부에 한 줄 쓰기 대신, 같은 테이블(segment_label)을 읽고 run_file 한 줄을 넣는다
  let writeErr = null;
  try {
    await c2.query('BEGIN');
    await c2.query(`INSERT INTO ${S}.file_gc(pipeline_run_id, storage_key, sha256) VALUES ($1, 'x/probe', $2)`, [busy.run, sha('probe')]);
    await c2.query(`SELECT count(*) FROM ${S}.segment_label l JOIN ${S}.segment s ON s.id=l.segment_id WHERE s.pipeline_run_id=$1`, [busy.run]);
    await c2.query('ROLLBACK');
  } catch (e) { writeErr = e.message; await c2.query('ROLLBACK'); }
  await c1.query('COMMIT');
  check(steps === 2 && exp === 82 && readMs < 400 && writeErr === null,
    `(7) 정리 트랜잭션이 열린 동안 다른 연결의 공개 읽기(단계 ${steps})·내보내기(${exp}행)·다른 실행 쓰기가 잠금에 걸리지 않음(${readMs.toFixed(1)} ms)`, `${steps} ${exp} ${readMs} ${writeErr}`);
  // 같은 실행을 동시에 정리하려는 두 번째 정리 작업은 SKIP LOCKED로 다른 실행을 집음
  await RW.recordVerdict(bg[3].run, verdict('discard'));
  await RW.recordVerdict(bg[4].run, verdict('discard'));
  await c1.query('BEGIN');
  const pick1 = (await c1.query(`SELECT pipeline_run_id FROM ${S}.run_verdict WHERE verdict='discard' AND purged_at IS NULL ORDER BY decided_at LIMIT 1 FOR UPDATE SKIP LOCKED`)).rows[0];
  const pick2 = (await c2.query(`SELECT pipeline_run_id FROM ${S}.run_verdict WHERE verdict='discard' AND purged_at IS NULL ORDER BY decided_at LIMIT 1 FOR UPDATE SKIP LOCKED`)).rows[0];
  await c1.query('ROLLBACK');
  check(pick1 && pick2 && pick1.pipeline_run_id !== pick2.pipeline_run_id, '(8) 정리 작업 둘이 동시에 대기열을 보면 서로 다른 실행을 집음(SKIP LOCKED)', JSON.stringify([pick1, pick2]));
  await c1.end(); await c2.end();
}

console.log(`\n${pass} PASS / ${fail} FAIL · 운영(v1.5) · 다른 실행 ${nBg}개 · PostgreSQL ${(await one('SHOW server_version')).server_version}`);
process.exit(fail ? 1 : 0);
