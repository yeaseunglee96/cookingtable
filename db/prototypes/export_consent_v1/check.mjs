// 학습용 내보내기 기록 설계안 시나리오 검사 (S15P31E109-523). 기본은 메모리 DB(PGlite).
// CHECK_PG_URL을 주면 실제 PostgreSQL 빈 DB에서 같은 시나리오와 두 연결 동시 경쟁(동의 철회 ↔ 내보내기) 시험을 더 돌린다.
// pg 패키지는 저장소에 넣지 않는다. 설치한 폴더를 CHECK_PG_REQUIRE_FROM으로 알려 준다.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash, randomUUID } from 'node:crypto';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const MIG = join(here, '..', '..', '..', 'services', 'app-service', 'src', 'main', 'resources', 'db', 'migration');
const PG = !!process.env.CHECK_PG_URL;
const pgMod = () => createRequire(join(process.env.CHECK_PG_REQUIRE_FROM ?? here, 'x.js'))('pg');
async function connect() {
  if (!PG) { const { PGlite } = await import('@electric-sql/pglite'); const d = new PGlite(); return { q: (s, p) => d.query(s, p), exec: (s) => d.exec(s), end: () => d.close() }; }
  const c = new (pgMod().Client)({ connectionString: process.env.CHECK_PG_URL }); await c.connect();
  return { q: (s, p) => c.query(s, p), exec: (s) => c.query(s), end: () => c.end() };
}
let pass = 0, fail = 0;
const ok = (cond, name) => { if (cond) { pass++; console.log('  ✓ ' + name); } else { fail++; console.log('  ✗ ' + name); } };
async function rejects(fn, re, name) { try { await fn(); ok(false, name + ' (거절되지 않음)'); } catch (e) { ok(re.test(e.message), name + (re.test(e.message) ? '' : ` (다른 오류: ${e.message})`)); } }

const db = await connect();
if (PG) await db.exec('DROP SCHEMA IF EXISTS app_service CASCADE;');
await db.exec('CREATE SCHEMA app_service;');
for (const f of readdirSync(MIG).filter((n) => /^V\d+__.*\.sql$/.test(n)).sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)))) await db.exec(readFileSync(join(MIG, f), 'utf8'));
await db.exec(readFileSync(join(here, 'schema.sql'), 'utf8'));
console.log(`DB: ${PG ? 'PostgreSQL ' + (await db.q('SHOW server_version')).rows[0].server_version : 'PGlite'}`);
const one = async (s, p, c = db) => (await c.q(s, p)).rows[0];
const val = async (s, p, c = db) => Object.values((await c.q(s, p)).rows[0] ?? { v: undefined })[0];
const rows = async (s, p, c = db) => (await c.q(s, p)).rows;

let n = 0;
async function user() { const id = randomUUID(); n++; await db.q('INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES ($1,$2,$3)', [id, 'o' + n, 'user' + n]); return id; }
async function record(u, train) {
  const id = randomUUID();
  await db.q(`INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s) VALUES ($1,$2,$3,'김치볶음밥','2026-11-10',240)`, [id, u, 'r' + id.slice(0, 8)]);
  await db.q(`INSERT INTO app_service.step_revision(record_id, revision, analyzer, steps, fixed_count, confirm_mode) VALUES ($1,1,'app-placeholder','[]',0,'step')`, [id]);
  await db.q('INSERT INTO app_service.consent_event(record_id, seq, train) VALUES ($1,1,$2)', [id, train]);
  return id;
}
// AppApi.consent와 같은 순서: 기록 행을 FOR UPDATE로 잡고 다음 seq를 넣는다
async function consent(rec, train, c = db) {
  await c.q('SELECT id FROM app_service.record WHERE id = $1 FOR UPDATE', [rec]);
  const seq = await val('SELECT coalesce(max(seq), 0) + 1 FROM app_service.consent_event WHERE record_id = $1', [rec], c);
  await c.q('INSERT INTO app_service.consent_event(record_id, seq, train) VALUES ($1,$2,$3)', [rec, seq, train]);
  return seq;
}
async function exportBatch(purpose = 'review_candidates', c = db) {
  const id = randomUUID();
  const items = await rows('SELECT * FROM app_service.begin_candidate_export($1,$2,$3,$4)', [id, purpose, 's3://robotable-train/' + id, 'admin-1'], c);
  return { id, items };
}
const finish = (b, okk = true) => val('SELECT app_service.finish_export($1,$2,$3)', [b, okk, createHash('sha256').update(b).digest('hex')]);
const check = (b) => rows('SELECT * FROM app_service.training_check($1,$2,$3)', [b, 'training_start', 'pipeline-1']);
const needed = () => rows('SELECT * FROM app_service.export_action_needed ORDER BY item_ref');

console.log('\n① 내보낼 때 무엇을 어느 동의로 어디에 보냈는지 남김');
const U = await user(), V = await user();
const r1 = await record(U, true), r2 = await record(U, false), r3 = await record(V, true);
const b1 = await exportBatch();
ok(b1.items.length === 2 && !b1.items.some((i) => i.record_id === r2), '동의가 켜진 기록 2개만 항목이 됨(꺼진 기록은 빠짐)');
ok(b1.items.every((i) => i.consent_seq === 1 && i.item_ref === i.record_id + '.csv'), '항목마다 내보낼 때의 동의 버전(seq)과 사본 안의 이름');
const bt = await one('SELECT state, destination, item_count FROM app_service.export_batch WHERE id = $1', [b1.id]);
ok(bt.state === 'writing' && bt.destination.startsWith('s3://') && bt.item_count === 2, '묶음은 사본 위치·항목 수와 함께 "쓰는 중"으로 시작');
await rejects(() => check(b1.id), /batch_not_complete/, '파일을 다 쓰기 전에는 학습 확인을 하지 않음');
ok(await finish(b1.id) === 'complete', '파일을 다 쓰면 목록 해시와 함께 완료');
ok((await needed()).length === 0, '처리할 사본 없음');

console.log('\n② 내보낸 뒤 동의 철회');
const s2 = await consent(r1, false);
const st = await one('SELECT now_state, consent_seq, latest_consent_seq FROM app_service.export_item_status WHERE record_id = $1', [r1]);
ok(st.now_state === 'consent_off' && st.consent_seq === 1 && st.latest_consent_seq === s2, '항목 상태가 consent_off(내보낼 때 seq 1, 지금 seq 2)');
let nd = await needed();
ok(nd.length === 1 && nd[0].record_id === r1 && nd[0].destination === bt.destination, '처리할 사본 목록에 사본 위치와 함께 뜸');
ok(nd[0].required === 'delete', '정책을 정하기 전에는 가장 엄격하게 삭제까지 요구');

console.log('\n③ 학습 직전 다시 확인');
let tc = await check(b1.id);
ok(tc.find((t) => t.record_id === r1)?.decision === 'skip' && tc.find((t) => t.record_id === r1)?.reason === 'consent_off', '철회한 기록은 skip(consent_off)');
ok(tc.find((t) => t.record_id === r3)?.decision === 'use', '동의가 그대로인 기록은 use');
const ec = await one('SELECT purpose, checked_by, allowed_count, excluded_count FROM app_service.export_check WHERE batch_id = $1 ORDER BY id DESC LIMIT 1', [b1.id]);
ok(ec.allowed_count === 1 && ec.excluded_count === 1 && ec.purpose === 'training_start', '확인 기록(허용 1·제외 1, 목적, 확인한 쪽)이 남음');

console.log('\n④ 정책: 학습 제외만 할지, 삭제까지 할지');
await db.q(`INSERT INTO app_service.export_policy(on_withdrawal, decided_by) VALUES ('exclude','시험용 값')`);
ok(await val('SELECT app_service.mark_copy($1,$2,$3,$4)', [b1.id, r1 + '.csv', 'excluded', 'pipeline-1']) === 'excluded', '파이프라인이 사본을 학습에서 뺐다고 알림');
ok((await needed()).length === 0, '"제외" 정책이면 처리 끝');
await db.q(`UPDATE app_service.export_policy SET on_withdrawal = 'delete', decided_by = '시험용 값 2'`);
nd = await needed();
ok(nd.length === 1 && nd[0].copy_state === 'excluded' && nd[0].required === 'delete', '"삭제" 정책으로 바꾸면 제외만 한 사본이 다시 처리 목록에 뜸');
await rejects(() => db.q('SELECT app_service.mark_copy($1,$2,$3,$4)', [b1.id, r1 + '.csv', 'present', 'x']), /cannot go back/, '사본 상태는 되돌릴 수 없음(excluded → present 거절)');
ok(await val('SELECT app_service.mark_copy($1,$2,$3,$4)', [b1.id, r1 + '.csv', 'deleted', 'pipeline-1']) === 'deleted' && (await needed()).length === 0, '삭제 확인을 받으면 처리 끝');
await rejects(() => db.q('SELECT app_service.mark_copy($1,$2,$3,$4)', [b1.id, r1 + '.csv', 'excluded', 'x']), /cannot go back/, 'deleted → excluded도 거절');
await rejects(() => db.q('UPDATE app_service.export_item SET consent_seq = 9 WHERE batch_id = $1', [b1.id]), /identity is fixed/, '항목의 기록 id·동의 버전은 고칠 수 없음');

console.log('\n⑤ 다시 동의해도 지운 사본은 쓰지 않음, 새 내보내기에는 새 동의 버전');
const s3 = await consent(r1, true);
tc = await check(b1.id);
ok(tc.find((t) => t.record_id === r1)?.reason === 'copy_deleted', '지운 사본은 다시 동의해도 skip(copy_deleted)');
const b2 = await exportBatch('model_improvement'); await finish(b2.id);
ok(b2.items.find((i) => i.record_id === r1)?.consent_seq === s3, '새 묶음에는 다시 동의한 버전(seq 3)으로 들어감');

console.log('\n⑥ 계정 삭제(S15P31E109-522)와 연결');
// purge_app과 같은 순서로 V의 기록을 지운다
await db.q('DELETE FROM app_service.consent_event WHERE record_id = $1', [r3]);
await db.q('DELETE FROM app_service.step_revision WHERE record_id = $1', [r3]);
await db.q('DELETE FROM app_service.record WHERE id = $1', [r3]);
nd = await needed();
ok(nd.filter((x) => x.record_id === r3).length === 2 && nd.every((x) => x.record_id !== r3 || x.now_state === 'record_deleted'), '기록이 없어져도 두 묶음의 사본이 record_deleted로 처리 목록에 뜸');
tc = await check(b2.id);
ok(tc.find((t) => t.record_id === r3)?.reason === 'record_deleted', '학습 확인에서도 skip(record_deleted)');

console.log('\n⑦ 실패한 내보내기');
const b3 = await exportBatch();
ok(await finish(b3.id, false) === 'failed', '파일 쓰기에 실패하면 failed');
ok(await val('SELECT count(*)::int FROM app_service.export_item WHERE batch_id = $1', [b3.id]) > 0, 'failed여도 일부 사본이 있을 수 있어 항목은 남김(철회 시 찾을 수 있게)');
await rejects(() => check(b3.id), /batch_not_complete/, 'failed 묶음으로는 학습하지 않음');

if (PG) {
  console.log('\n⑧ (PostgreSQL) 동의 철회와 내보내기가 동시에');
  const c2 = await connect();
  const W = await user(); const ra = await record(W, true), rb = await record(W, true);
  // (가) 내보내기가 먼저 잡고, 철회가 기다린다 → 철회 뒤 바로 처리 목록에 뜸
  await db.exec('BEGIN');
  const bA = await exportBatch('race_a');
  ok(bA.items.some((i) => i.record_id === ra), '(가) 내보내기 트랜잭션이 ra를 담음');
  await c2.q('BEGIN');
  let done = false;
  const p = consent(ra, false, c2).then(async () => { await c2.q('COMMIT'); done = true; });
  await new Promise((r) => setTimeout(r, 300));
  ok(!done, '(가) 내보내기가 끝날 때까지 동의 철회는 기다림');
  await db.exec('COMMIT'); await p;
  await finish(bA.id);
  ok((await needed()).some((x) => x.batch_id === bA.id && x.record_id === ra && x.now_state === 'consent_off'), '(가) 철회가 끝나자 그 사본이 처리 목록에 뜸');
  // (나) 철회가 먼저 잡고, 내보내기가 기다린다 → 철회된 기록은 내보내지 않음
  await c2.q('BEGIN');
  await consent(rb, false, c2);
  let bB = null;
  const p2 = (async () => { bB = await exportBatch('race_b'); })();
  await new Promise((r) => setTimeout(r, 300));
  ok(bB === null, '(나) 철회가 끝날 때까지 내보내기는 기다림');
  await c2.q('COMMIT'); await p2;
  ok(!bB.items.some((i) => i.record_id === rb), '(나) 철회된 기록은 내보내지 않음');
  await c2.end();
}

await db.end();
console.log(`\n결과: ${pass} 통과, ${fail} 실패`);
process.exit(fail ? 1 : 0);
