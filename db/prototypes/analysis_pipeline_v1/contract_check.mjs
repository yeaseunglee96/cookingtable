// 쓰기 순서 계약(WRITE_CONTRACT.md)이 끊김·재개·늦게 깨어난 worker에서 지켜지는지 writes.mjs로 확인한다.
// 사용(저장소 루트): node db/prototypes/analysis_pipeline_v1/contract_check.mjs   (CHECK_PG_URL을 주면 실제 PostgreSQL)
import { S, sha, randomUUID, openDb, applySchema, newRequest, claim } from './lib.mjs';
import { pipelineWrites, StaleAttempt } from './writes.mjs';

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
const S1 = 1000;

// ---------------------------------------------------------------- 준비: worker A가 claim하고 실행을 시작
const R = await newRequest(db, 'contract');
const attA = await claim(db, R.req, 'worker-A');
const A = pipelineWrites(db, { attemptId: attA, epoch: 1, workerId: 'worker-A' });
const run = randomUUID();
await A.startRun({ id: run, request_id: R.req, input_id: R.input, input_sha256: R.inputSha, duration_ms: 60 * S1, pipeline_version: 'contract',
  record_mode: 'test', config_json: {}, config_sha256: sha('cfg') });
const lease0 = (await one(`SELECT lease_until FROM ${S}.attempt WHERE id=$1`, [attA])).lease_until;
await new Promise((r) => setTimeout(r, 20));
await A.startStage(run, 'embed');
const lease1 = (await one(`SELECT lease_until FROM ${S}.attempt WHERE id=$1`, [attA])).lease_until;
check(new Date(lease1) > new Date(lease0), '쓸 때마다 lease 연장(쓰기 = 생존 신호)', `${lease0} -> ${lease1}`);
await A.completeEmbedding(run, { key: 'emb/c.npy', rows: 60, spec: sha('spec') });
await A.startStage(run, 'segment');
const v1 = await A.commitSegments(run, { key: 'kts/c.json', spec: sha('kts') }, [0, 20 * S1, 40 * S1, 60 * S1]);
check(v1.segs.length === 3, 'W4 작은 구간 3개 + 세트 v1 + segment 완료를 한 트랜잭션으로', v1.segs.length);
await A.startStage(run, 'label');
const callIn = (tag, key, extra = {}) => ({ purpose: 'label', round_no: 0, tag, call_key: key, requested_model: 'gpt-6-luna', prompt: { key: `p/${tag}`, bytes: Buffer.from(tag) }, ...extra });
const ok = (extra = {}) => ({ state: 'succeeded', answer: { key: `a/${randomUUID()}`, bytes: Buffer.from('{}') }, exit_code: 0, elapsed_ms: 1000,
  actual_model_missing_reason: 'codex exec 이벤트에 실제 모델 식별이 없음', ...extra });

// ---------------------------------------------------------------- 1. 호출 도중 끊김 -> 다른 worker가 이어서
const keyL = sha('label|0-60');
const lost = await A.beginCall(run, callIn('base', keyL));
check(!lost.reused, 'W5 호출 시작: started 행을 먼저 커밋', JSON.stringify(lost));
// worker A가 멈춤 -> lease 만료 -> worker B가 claim(epoch 2)
await db.query(`UPDATE ${S}.attempt SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1`, [attA]);
const attB = await claim(db, R.req, 'worker-B');
const B = pipelineWrites(db, { attemptId: attB, epoch: 2, workerId: 'worker-B' });
const before = await count(`SELECT count(*) n FROM ${S}.model_call WHERE pipeline_run_id=$1`, [run]);
await rejects('늦게 깨어난 worker A의 호출 끝 쓰기', () => A.endCall(run, lost.id, ok()), /stale_attempt/);
await rejects('늦게 깨어난 worker A의 새 호출 시작', () => A.beginCall(run, callIn('base', sha('other'))), /stale_attempt/);
check(await count(`SELECT count(*) n FROM ${S}.model_call WHERE pipeline_run_id=$1`, [run]) === before
  && (await one(`SELECT state FROM ${S}.model_call WHERE id=$1`, [lost.id])).state === 'started', 'worker A의 거절된 쓰기는 아무것도 남기지 않음', 'changed');
const abandoned = await B.abandonStale(run);
check(abandoned.length === 1 && abandoned[0] === lost.id, 'W7 재개: worker A가 시작만 한 호출을 abandoned로 닫음(사용량 NULL 그대로)', JSON.stringify(abandoned));
const again = await B.beginCall(run, callIn('base', keyL));
check(!again.reused && again.id !== lost.id, '같은 call_key로 다시 시작(성공한 적 없으므로 새로 부름)', JSON.stringify(again));

// ---------------------------------------------------------------- 2. 답 반영이 실패하면 호출 끝도 되돌아감
const labelRows = (verb) => v1.segs.map((x) => ({ segId: x.segId, verb, object: 'onion', description: 'visible', mixed: false }));
await rejects('W6 답 반영 중 잘못된 라벨(동사 형식 위반)', () => B.endCall(run, again.id, ok(), async (t, id) => {
  const ids = await B.writeLabels(t, id, labelRows('Bad Verb'));
  for (const [i, x] of v1.segs.entries()) await B.bindSet(t, v1.setId, x.segId, ids[i]);
}), /check constraint/);
check((await one(`SELECT state FROM ${S}.model_call WHERE id=$1`, [again.id])).state === 'started'
  && await count(`SELECT count(*) n FROM ${S}.segment_label l JOIN ${S}.segment s ON s.id=l.segment_id WHERE s.pipeline_run_id=$1`, [run]) === 0,
'호출 끝과 라벨이 한 트랜잭션: 실패하면 호출은 started 그대로, 라벨 0행(성공했는데 결과 없는 상태가 안 생김)', 'partial write');
await B.endCall(run, again.id, ok(), async (t, id) => {
  const ids = await B.writeLabels(t, id, labelRows('cut'));
  for (const [i, x] of v1.segs.entries()) await B.bindSet(t, v1.setId, x.segId, ids[i]);
});
const reuse = await B.beginCall(run, callIn('base', keyL));
check(reuse.reused && reuse.id === again.id && /^a\//.test(reuse.answerFile?.key ?? '') && /^[0-9a-f]{64}$/.test(reuse.answerFile?.sha256 ?? ''),
  'W5 재개: 같은 call_key의 성공이 있으면 다시 부르지 않고, 답은 DB가 아니라 답 파일(경로·해시)에서 읽음', JSON.stringify(reuse));
await B.finishStage(run, 'label');

// ---------------------------------------------------------------- 3. 회차 마무리가 중간에 실패하면 아무것도 남지 않음
await B.startStage(run, 'group');
const g = await B.beginCall(run, { ...callIn('base', sha('group')), purpose: 'group' });
await B.endCall(run, g.id, ok());
await B.sealSet(run, v1.setId, [{ first: 0, last: 2, name: 'cut the onion', callId: g.id }], { finishGroupStage: true });
await B.startStage(run, 'context');
const round = await B.openRound(run, 0, v1.setId);
const ctxCall = async (pass) => {
  const c = await B.beginCall(run, { ...callIn(`r0${pass}`, sha(`ctx|${pass}`)), purpose: 'context', pass });
  await B.endCall(run, c.id, ok(), (t) => B.writeProblems(t, round, pass, [{ type: 'mixed', stepIdx: [0], why: 'two actions' }]));
  return c.id;
};
const ca = await ctxCall('a'), cb = await ctxCall('b');
await B.tx((t) => B.attachRoundCalls(t, round, ca, cb));
const p = await one(`SELECT id FROM ${S}.problem_agreed WHERE round_id=$1`, [round]);
const rg = await B.beginCall(run, { ...callIn('r1mix1', sha('regroup')), purpose: 'group', round_no: 1 });
await B.endCall(run, rg.id, ok());
const segs2 = v1.segs.map((x) => ({ segId: x.segId, labelId: null }));
for (const x of segs2) x.labelId = (await one(`SELECT label_id FROM ${S}.set_segment WHERE set_id=$1 AND segment_id=$2`, [v1.setId, x.segId])).label_id;
const commit = (steps) => B.commitRound(run, round, { actions: [{ problem_id: p.id, step_idx: 0, action: 'regroup', outcome: 'changed', call_id: rg.id }],
  newSet: { version: 2, parentId: v1.setId, segs: segs2, steps }, state: 'revised' });
await rejects('W13 회차 마무리 중 단계가 구간을 다 덮지 않음', () => commit([{ first: 0, last: 0, name: 'cut', callId: rg.id }]), /steps of set/);
check(await count(`SELECT count(*) n FROM ${S}.problem_action WHERE problem_id=$1`, [p.id]) === 0
  && await count(`SELECT count(*) n FROM ${S}.segment_set WHERE pipeline_run_id=$1`, [run]) === 1
  && (await one(`SELECT state FROM ${S}.context_round WHERE id=$1`, [round])).state === 'running',
'실패한 회차 마무리는 처리 기록·새 세트를 남기지 않고 회차는 running 그대로', 'partial round');
const set2 = await commit([{ first: 0, last: 0, name: 'cut', callId: rg.id }, { first: 1, last: 2, name: 'fry', callId: rg.id }]);
check(!!set2 && (await one(`SELECT state FROM ${S}.context_round WHERE id=$1`, [round])).state === 'revised', '같은 회차 마무리를 다시 하면 처리 기록 + 새 세트 v2 + revised가 한 번에', set2);

// ---------------------------------------------------------------- 4. 끝내기
const r1 = await B.openRound(run, 1, set2);
const ctx1 = async (pass) => {
  const c = await B.beginCall(run, { ...callIn(`r1${pass}`, sha(`ctx1|${pass}`)), purpose: 'context', round_no: 1, pass });
  await B.endCall(run, c.id, ok());
  return c.id;
};
const a1 = await ctx1('a'), b1 = await ctx1('b');
await B.tx((t) => B.attachRoundCalls(t, r1, a1, b1));
await B.commitRound(run, r1, { state: 'passed' });
await rejects('W14 마지막이 아닌 세트(v1)로 끝내기', () => B.finishRun(run, 'succeeded', v1.setId), /final_set_id must be the last/);
await B.finishRun(run, 'succeeded', set2);
const fin = await one(`SELECT state, final_set_id FROM ${S}.pipeline_run WHERE id=$1`, [run]);
check(fin.state === 'succeeded' && fin.final_set_id === set2, 'W14 1회차 통과 -> 실행 succeeded, 최종 세트 v2', JSON.stringify(fin));
const calls = (await db.query(`SELECT state, count(*)::int n FROM ${S}.model_call WHERE pipeline_run_id=$1 GROUP BY state ORDER BY state`, [run])).rows.map((x) => `${x.state} ${x.n}`).join(', ');
check(calls === 'abandoned 1, succeeded 7', '호출 장부: abandoned 1(끊긴 호출), succeeded 7, 다시 부른 것은 성공 한 번뿐 (' + calls + ')', calls);

console.log(`\n${pass} PASS / ${fail} FAIL · 쓰기 계약 · PostgreSQL ${(await one('SHOW server_version')).server_version}`);
process.exit(fail ? 1 : 0);
