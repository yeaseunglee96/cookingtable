// 리워드 적립·지급 설계안 시나리오 검사. 기본은 메모리 DB(PGlite).
// CHECK_PG_URL을 주면 실제 PostgreSQL 빈 DB에서 같은 시나리오와 두 연결 동시 경쟁 시험을 더 돌린다.
// pg 패키지는 저장소에 넣지 않는다. 설치한 폴더를 CHECK_PG_REQUIRE_FROM으로 알려 준다.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash, randomUUID } from 'node:crypto';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const MIG = process.env.APP_MIGRATIONS ?? join(here, '..', '..', '..', 'services', 'app-service', 'src', 'main', 'resources', 'db', 'migration');
const sha = (s) => createHash('sha256').update(String(s)).digest('hex');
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
if (PG) await db.exec('DROP SCHEMA IF EXISTS reward CASCADE; DROP SCHEMA IF EXISTS app_service CASCADE;');
await db.exec('CREATE SCHEMA app_service;');   // 운영에서는 Flyway가 만든다
for (const f of readdirSync(MIG).filter((n) => /^V\d+__.*\.sql$/.test(n)).sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)))) await db.exec(readFileSync(join(MIG, f), 'utf8'));
await db.exec(readFileSync(join(here, 'schema.sql'), 'utf8'));
console.log(`DB: ${PG ? 'PostgreSQL ' + (await db.q('SHOW server_version')).rows[0].server_version : 'PGlite'}`);

const T0 = '2026-11-10T10:00:00+09:00';
const at = (days, h = 0) => new Date(Date.parse(T0) + days * 864e5 + h * 36e5).toISOString();
const one = async (s, p) => (await db.q(s, p)).rows[0];
const val = async (s, p) => Object.values((await db.q(s, p)).rows[0])[0];

await db.q(`INSERT INTO reward.campaign(id, rules_version, base_points, step_bonus, budget, starts_at, ends_at)
            VALUES ('c1','2026-11-r1',3000,1000,20000,$1,$2)`, [at(-1), at(60)]);

let nick = 0;
async function user() { const id = randomUUID(); nick++; await db.q('INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES ($1,$2,$3)', [id, 'o' + nick, 'user' + nick]); return id; }
// 기록 하나: 단계 n개, 확인 방식, 학습 동의
async function record(u, { steps = 3, mode = 'step', train = true, dur = 240 } = {}) {
  const id = randomUUID();
  await db.q(`INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s) VALUES ($1,$2,$3,'김치볶음밥','2026-11-10',$4)`, [id, u, 'r' + id.slice(0, 8), dur]);
  const st = Array.from({ length: steps }, (_, i) => ({ label: '단계' + i, start_s: i * 10, end_s: i * 10 + 10, wrong: false, edited: false, confirmed: true }));
  await db.q(`INSERT INTO app_service.step_revision(record_id, revision, analyzer, steps, fixed_count, confirm_mode) VALUES ($1,1,'app-placeholder',$2::jsonb,0,$3)`, [id, JSON.stringify(st), mode]);
  await db.q('INSERT INTO app_service.consent_event(record_id, seq, train) VALUES ($1,1,$2)', [id, train]);
  return id;
}
const submit = async (rec, video, { dur = 240, now = at(0) } = {}) => { const id = randomUUID(); const st = await val('SELECT reward.submit($1,$2,$3,NULL,$4,$5,$6)', [id, 'c1', rec, sha(video), dur, now]); return { id, st }; };
const acct = (u) => one('SELECT pending::int, available::int FROM reward.account WHERE user_id = $1', [u]);

await rejects(() => db.q(`INSERT INTO reward.campaign(id, rules_version, base_points, step_bonus, budget, starts_at, ends_at) VALUES ('big','r',45000,6000,100000,$1,$2)`, [at(-1), at(60)]), /campaign_check|check constraint/, '건당 리워드가 5만원(과세최저한)을 넘는 캠페인은 만들 수 없음');

console.log('\n① 자동 관문');
const A = await user(), B = await user();
let r = await submit(await record(A), 'videoA1');
ok(r.st === 'in_review', '조건을 모두 갖춘 영상은 검수 대기');
const subA1 = r.id;
r = await submit(await record(A, { train: false }), 'videoA2');
ok(r.st === 'screened_out' && (await one('SELECT reason FROM reward.submission WHERE id=$1', [r.id])).reason === 'G1_consent', '학습 동의가 없으면 G1로 떨어짐');
r = await submit(await record(A), 'videoA3', { dur: 45 });
ok(r.st === 'screened_out' && (await one('SELECT reason FROM reward.submission WHERE id=$1', [r.id])).reason === 'G2_min_duration', '60초 미만이면 G2로 떨어짐');
r = await submit(await record(B), 'videoA1');
ok(r.st === 'screened_out' && /G3_first_video/.test((await one('SELECT reason FROM reward.submission WHERE id=$1', [r.id])).reason), '다른 사람이 같은 영상 파일을 내면 G3로 떨어짐');
r = await submit(await record(B, { mode: 'all' }), 'videoB2');
ok(r.st === 'screened_out' && /G4_steps/.test((await one('SELECT reason FROM reward.submission WHERE id=$1', [r.id])).reason), '"모두 맞아요" 한 번 확인은 G4로 떨어짐');
r = await submit(await record(B, { steps: 2 }), 'videoB3');
ok(r.st === 'screened_out', '단계 2개면 G4로 떨어짐');
ok(Number(await val('SELECT count(*) FROM reward.check_result WHERE submission_id = $1', [r.id])) === 6, '떨어진 제출도 관문 6개 결과가 모두 남음');
const recA4 = await record(A);
r = await submit(recA4, 'videoA4');
ok(r.st === 'in_review', '같은 날 두 번째 영상까지 통과');
r = await submit(await record(A), 'videoA5');
ok(r.st === 'screened_out' && /G5_caps/.test((await one('SELECT reason FROM reward.submission WHERE id=$1', [r.id])).reason), '같은 날 세 번째 영상은 하루 상한 G5로 떨어짐');
r = await submit(await record(A), 'videoA6', { now: at(1) });
ok(r.st === 'in_review', '다음 날에는 다시 통과');
const subA6 = r.id;
r = await submit(await record(A), 'videoA7', { now: at(70) });
ok(r.st === 'screened_out' && /G0_campaign_open/.test((await one('SELECT reason FROM reward.submission WHERE id=$1', [r.id])).reason), '캠페인 기간 밖이면 G0로 떨어짐');
await rejects(() => db.q(`INSERT INTO reward.submission(id,campaign_id,user_id,record_id,video_sha256,duration_s,state) VALUES ($1,'c1',$2,$3,$4,100,'in_review')`, [randomUUID(), B, recA4, sha('x')]), /submission_record_once|duplicate key/, '함수를 거치지 않아도 같은 기록 두 번 제출은 유니크 인덱스가 막음');
await rejects(() => db.q('UPDATE reward.check_result SET passed = true WHERE submission_id = $1', [r.id]), /append-only/, '관문 결과는 고칠 수 없음');

console.log('\n② 승인·적립과 예산');
const subA4 = (await one('SELECT id FROM reward.submission WHERE record_id = $1', [recA4])).id;
ok(Number(await val("SELECT reward.approve($1,'admin:kim',$2)", [subA1, at(0, 2)])) === 4000, '단계별 확인 영상은 기본 3000 + 보너스 1000 = 4000P');
ok(Number(await val("SELECT reward.approve($1,'admin:kim',$2)", [subA1, at(0, 3)])) === 4000, '승인을 두 번 눌러도 같은 결과');
let a = await acct(A);
ok(a.pending === 4000 && a.available === 0, '승인 직후에는 보류(pending)에만 4000P');
ok(Number(await val("SELECT count(*) FROM reward.ledger WHERE dedupe_key = 'accrue:' || $1", [subA1])) === 1, '두 번 승인해도 원장 적립 행은 하나');
ok(Number(await val("SELECT spent FROM reward.campaign WHERE id='c1'")) === 4000, '캠페인 사용액 4000');
await db.q("SELECT reward.approve($1,'admin:kim',$2)", [subA4, at(0, 2)]);
await db.q("SELECT reward.reject($1,'admin:kim','직접 촬영이 아님',$2)", [subA6, at(1, 2)]);
ok((await one('SELECT state FROM reward.submission WHERE id=$1', [subA6])).state === 'rejected', '거절은 포인트 없이 끝남');
await rejects(() => db.q("SELECT reward.approve($1,'admin:kim')", [subA6]), /cannot approve rejected/, '거절된 제출은 승인할 수 없음');
// 예산 20000: 지금 8000 사용. C에게 3건(12000)까지는 되고 4번째는 예산 초과
const C = await user(); const cs = [];
for (let i = 0; i < 4; i++) cs.push((await submit(await record(C), 'videoC' + i, { now: at(2 + i) })).id);
for (let i = 0; i < 3; i++) await db.q("SELECT reward.approve($1,'admin:kim',$2)", [cs[i], at(2 + i, 1)]);
await rejects(() => db.q("SELECT reward.approve($1,'admin:kim',$2)", [cs[3], at(6, 1)]), /budget exhausted/, '예산(20000)을 넘는 승인은 거절');
ok((await one('SELECT state FROM reward.submission WHERE id=$1', [cs[3]])).state === 'in_review' && Number(await val("SELECT spent FROM reward.campaign WHERE id='c1'")) === 20000, '거절된 승인은 아무것도 남기지 않음(사용액 20000 그대로)');

console.log('\n③ 보류·철회·해제');
await db.q('INSERT INTO app_service.consent_event(record_id, seq, train) VALUES ($1,2,false)', [recA4]);
let rel = await one('SELECT * FROM reward.release_due($1)', [at(1)]);
ok(rel.released === 0 && rel.revoked === 0, '보류 7일이 지나기 전에는 해제되지 않음');
rel = await one('SELECT * FROM reward.release_due($1)', [at(12)]);
ok(rel.released === 4 && rel.revoked === 1, '보류 기간이 지난 뒤: 4건 해제, 동의를 철회한 1건은 회수');
a = await acct(A);
ok(a.pending === 0 && a.available === 4000, 'A: 철회분 4000P는 회수되고 남은 4000P만 출금 가능');
ok(Number(await val("SELECT spent FROM reward.campaign WHERE id='c1'")) === 16000, '회수한 만큼 예산이 돌아옴(16000)');
rel = await one('SELECT * FROM reward.release_due($1)', [at(13)]);
ok(rel.released === 0 && rel.revoked === 0, '해제 작업을 다시 돌려도 아무 일 없음');
await rejects(() => db.q("SELECT reward.revoke($1,'admin:kim','늦은 신고')", [subA1]), /cannot revoke released/, '해제된 포인트는 회수 함수로 되돌릴 수 없음(조정으로만)');
ok(Number(await val("SELECT reward.approve($1,'admin:kim',$2)", [cs[3], at(13, 1)])) === 4000, '돌아온 예산으로 대기 중이던 건 승인 가능');

console.log('\n④ 출금');
const C_ = await acct(C);
ok(C_.available === 12000, 'C: 출금 가능 12000P');
await rejects(() => db.q("SELECT reward.request_payout($1,$2,'k1',6000)", [randomUUID(), C]), /no verified payout method/, '본인 확인한 계좌가 없으면 출금 불가');
await db.q("INSERT INTO reward.payout_method(user_id, bank_code, account_enc, holder_enc, verified_at) VALUES ($1,'088','enc:...','enc:...',$2)", [C, at(8)]);
await rejects(() => db.q("SELECT reward.request_payout($1,$2,'k1',6000)", [randomUUID(), C]), /adult verification required/, '성인 확인을 안 했으면 출금 불가');
await db.q('UPDATE reward.payout_method SET adult_verified_at = $2 WHERE user_id = $1', [C, at(8)]);
await rejects(() => db.q("SELECT reward.request_payout($1,$2,'k0',3000)", [randomUUID(), C]), /below minimum/, '최소 출금액(5000P) 미만은 거절');
await rejects(() => db.q("SELECT reward.request_payout($1,$2,'k9',13000)", [randomUUID(), C]), /insufficient/, '잔액보다 많이 출금할 수 없음');
const p1 = randomUUID();
const p1b = await val("SELECT reward.request_payout($1,$2,'k1',6000)", [p1, C]);
const p1c = await val("SELECT reward.request_payout($1,$2,'k1',6000)", [randomUUID(), C]);
ok(p1b === p1 && p1c === p1, '같은 멱등키로 다시 요청하면 같은 출금 하나');
ok((await acct(C)).available === 6000, '출금 요청 즉시 6000P 차감(한 번만)');
await rejects(() => db.q("SELECT reward.set_payout_state($1,'paid','mockbank','tx1')", [p1]), /illegal payout transition requested -> paid/, '승인·송금 단계를 건너뛰고 paid로 갈 수 없음');
await db.q("SELECT reward.set_payout_state($1,'approved')", [p1]);
await db.q("SELECT reward.set_payout_state($1,'sending','mockbank')", [p1]);
await db.q("SELECT reward.set_payout_state($1,'paid','mockbank','tx1')", [p1]);
await db.q("SELECT reward.set_payout_state($1,'paid','mockbank','tx1')", [p1]);
ok((await one('SELECT state, net_paid::int FROM reward.payout WHERE id=$1', [p1])).state === 'paid', '지급 완료 통보가 두 번 와도 paid 한 번');
await rejects(() => db.q("SELECT reward.set_payout_state($1,'failed')", [p1]), /illegal payout transition paid -> failed/, '지급 완료 뒤 실패로 바꿀 수 없음');
const p2 = await val("SELECT reward.request_payout($1,$2,'k2',6000)", [randomUUID(), C]);
ok((await acct(C)).available === 0, '두 번째 출금으로 잔액 0');
await db.q("SELECT reward.set_payout_state($1,'approved')", [p2]);
await db.q("SELECT reward.set_payout_state($1,'sending','mockbank')", [p2]);
await db.q("SELECT reward.set_payout_state($1,'failed',NULL,NULL,'account_closed')", [p2]);
await db.q("SELECT reward.set_payout_state($1,'failed')", [p2]);
ok((await acct(C)).available === 6000, '송금 실패면 6000P를 한 번만 돌려줌');
await rejects(() => db.q("INSERT INTO reward.payout(id,user_id,idempotency_key,amount,state,provider,provider_ref,settled_at) VALUES ($1,$2,'k3',5000,'paid','mockbank','tx1',now())", [randomUUID(), C]), /duplicate key|payout_provider_provider_ref/, '같은 지급사 거래번호는 두 출금에 쓸 수 없음');
await db.q("INSERT INTO reward.provider_event(provider,event_id,payload) VALUES ('mockbank','e1','{}') ON CONFLICT DO NOTHING");
await db.q("INSERT INTO reward.provider_event(provider,event_id,payload) VALUES ('mockbank','e1','{}') ON CONFLICT DO NOTHING");
ok(Number(await val("SELECT count(*) FROM reward.provider_event")) === 1, '같은 웹훅 이벤트는 한 번만 보관');

console.log('\n⑤ 원장·조정·대사·계정 삭제');
await rejects(() => db.q('UPDATE reward.ledger SET delta = 999999 WHERE id = 1'), /append-only/, '원장 행은 고칠 수 없음');
await rejects(() => db.q('DELETE FROM reward.ledger WHERE id = 1'), /append-only/, '원장 행은 지울 수 없음');
await rejects(() => db.q("INSERT INTO reward.ledger(user_id,bucket,delta,kind,dedupe_key,created_by) VALUES ($1,'available',500,'adjust','x','system')", [C]), /ledger_check|check constraint/, '운영자가 아닌 조정 행은 넣을 수 없음');
await rejects(() => db.q("SELECT reward.adjust($1,'admin:kim',-7000,'fix1','오적립 정정')", [C]), /account_available_check|check constraint/, '조정으로도 잔액을 음수로 만들 수 없음');
await db.q("SELECT reward.adjust($1,'admin:kim',-1000,'fix2','오적립 정정')", [C]);
ok((await acct(C)).available === 5000 && Number(await val("SELECT count(*) FROM reward.admin_action WHERE action='adjust'")) === 1, '정상 조정은 사유와 함께 기록(실패한 조정의 기록은 남지 않음)');
ok((await db.q('SELECT * FROM reward.reconcile')).rows.length === 0, '대사: 잔액 캐시 = 원장 합계, 캠페인 사용액 = 적립 합계');
await db.q('UPDATE reward.account SET available = available + 1 WHERE user_id = $1', [C]);
ok((await db.q('SELECT * FROM reward.reconcile')).rows.length === 1, '누가 잔액만 몰래 바꾸면 대사에 나옴');
await db.q('UPDATE reward.account SET available = available - 1 WHERE user_id = $1', [C]);
await db.q('DELETE FROM app_service.consent_event WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = $1)', [C]);
await db.q('DELETE FROM app_service.step_revision WHERE record_id IN (SELECT id FROM app_service.record WHERE user_id = $1)', [C]);
await rejects(() => db.q('DELETE FROM app_service.record WHERE user_id = $1', [C]), /foreign key|violates/, '지금의 계정 삭제 순서(AppApi.java:217~220)로는 리워드 기록이 있는 사용자의 기록이 지워지지 않음 → 가명 처리로 바꿔야 함');

console.log('\n⑦ 추가 리워드 (운영자 확인 후, 2026-11-09 지시)');
await db.q(`INSERT INTO reward.campaign(id, rules_version, base_points, budget, hold_days, starts_at, ends_at) VALUES ('c3','2026-11-r2',1000,10000,7,$1,$2)`, [at(-1), at(60)]);
const pendingOf = async (u) => Number((await acct(u)).pending), availOf = async (u) => Number((await acct(u)).available);
const grant = (id, user, kind, key, rec, url, metric, pts, admin = 'admin:kim', now = at(14)) =>
  db.q('SELECT reward.grant_bonus($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)', [id, 'c3', user, kind, key, rec, url, metric, '근거 확인', pts, admin, now]);
const b1 = randomUUID(), p0 = await pendingOf(C);
await grant(b1, C, 'streak_7d', 'week:2026-11-09', null, null, 7, 3000);
ok(await pendingOf(C) === p0 + 3000, '7일 달성 추가 리워드 3000P가 보류로 들어감');
await grant(b1, C, 'streak_7d', 'week:2026-11-09', null, null, 7, 3000);
ok(Number(await val("SELECT count(*) FROM reward.ledger WHERE bonus_id = $1", [b1])) === 1 && await pendingOf(C) === p0 + 3000, '같은 id로 다시 불러도 한 번만');
await rejects(() => grant(randomUUID(), C, 'streak_7d', 'week:2026-11-09', null, null, 7, 3000), /bonus already granted/, '같은 달성(종류·키)에 두 번 줄 수 없음');
await rejects(() => grant(randomUUID(), C, 'community_popular', 'card:x', null, null, null, 60000), /bonus points out of range/, '한 건 5만원(과세최저한)을 넘는 추가 리워드는 거절');
ok(Number(await val("SELECT spent FROM reward.campaign WHERE id='c3'")) === 3000, '거절된 지급은 예산을 쓰지 않음');
await rejects(() => grant(randomUUID(), C, 'external_views', 'https://instagram.com/p/1', recA4, 'https://instagram.com/p/1', 12000, 2000), /record not owned/, '남의 기록을 근거로 쓸 수 없음');
await rejects(() => grant(randomUUID(), C, 'external_views', 'post-1', null, 'http://insecure.example/p', 12000, 2000), /bonus_evidence_url_check|check constraint/, '근거 주소는 https만');
await rejects(() => grant(randomUUID(), C, 'community_popular', 'k1', null, null, null, 1000, 'system'), /operator only/, '운영자가 아니면 줄 수 없음');
await rejects(() => grant(randomUUID(), C, 'community_popular', 'k2', null, null, null, 8000), /budget exhausted/, '캠페인 예산(10000)을 넘으면 거절');
const b2 = randomUUID();
await grant(b2, C, 'external_views', 'https://www.instagram.com/reel/abc', null, 'https://www.instagram.com/reel/abc', 15000, 2000);
await db.q("SELECT reward.revoke_bonus($1,'admin:kim','워터마크 없음 확인')", [b2]);
ok((await one('SELECT state FROM reward.bonus WHERE id=$1', [b2])).state === 'revoked' && Number(await val("SELECT spent FROM reward.campaign WHERE id='c3'")) === 3000, '보류 중 회수하면 예산이 돌아옴');
await rejects(() => db.q('DELETE FROM reward.bonus WHERE id = $1', [b2]), /append-only/, '추가 리워드 행은 지울 수 없음');
const a0 = await availOf(C);
let rb = await one('SELECT * FROM reward.release_due($1)', [at(22)]);
ok(rb.released === 1 && await availOf(C) === a0 + 3000 && (await one('SELECT state FROM reward.bonus WHERE id=$1', [b1])).state === 'released', '보류 기간이 지나면 추가 리워드도 출금 가능으로');
await rejects(() => db.q("SELECT reward.revoke_bonus($1,'admin:kim','늦은 신고')", [b1]), /cannot revoke released/, '해제된 추가 리워드는 회수 함수로 되돌릴 수 없음');
ok((await db.q('SELECT * FROM reward.reconcile')).rows.length === 0, '대사: 예산 사용액 = 기본 + 추가 리워드 합계');

if (PG) {
  console.log('\n⑥ 두 연결 동시 경쟁 (PostgreSQL)');
  const d2 = await connect();
  // 같은 사람이 같은 순간 두 번 출금: 하나만 성공해야 한다
  const D = await user(); await db.q("INSERT INTO reward.account(user_id, available) VALUES ($1,0)", [D]);
  await db.q("SELECT reward.adjust($1,'admin:kim',8000,'seed','시험 적립')", [D]);
  await db.q("INSERT INTO reward.payout_method(user_id, bank_code, account_enc, holder_enc, verified_at, adult_verified_at) VALUES ($1,'088','e','e',now(),now())", [D]);
  const res = await Promise.allSettled([db.q("SELECT reward.request_payout($1,$2,'race-a',6000)", [randomUUID(), D]), d2.q("SELECT reward.request_payout($1,$2,'race-b',6000)", [randomUUID(), D])]);
  ok(res.filter((x) => x.status === 'fulfilled').length === 1 && (await acct(D)).available === 2000, '동시 출금 두 건 중 하나만 성공, 잔액 2000');
  // 예산이 한 건 분량만 남았을 때 두 운영자가 동시에 승인
  await db.q(`INSERT INTO reward.campaign(id, rules_version, base_points, budget, starts_at, ends_at) VALUES ('c2','r',3000,3000,$1,$2)`, [at(-1), at(60)]);
  const E = await user(), F = await user();
  const se = randomUUID(), sf = randomUUID();
  await db.q('SELECT reward.submit($1,$2,$3,NULL,$4,240,$5)', [se, 'c2', await record(E), sha('vE'), at(0)]);
  await db.q('SELECT reward.submit($1,$2,$3,NULL,$4,240,$5)', [sf, 'c2', await record(F), sha('vF'), at(0)]);
  const ap = await Promise.allSettled([db.q("SELECT reward.approve($1,'admin:a')", [se]), d2.q("SELECT reward.approve($1,'admin:b')", [sf])]);
  ok(ap.filter((x) => x.status === 'fulfilled').length === 1 && Number(await val("SELECT spent FROM reward.campaign WHERE id='c2'")) === 3000, '남은 예산 한 건에 동시 승인 두 건: 하나만 성공');
  // 다른 사람이 같은 영상을 동시에 제출
  const G = await user(), H = await user(); const recG = await record(G), recH = await record(H);
  const sg = await Promise.allSettled([db.q('SELECT reward.submit($1,$2,$3,NULL,$4,240,$5)', [randomUUID(), 'c2', recG, sha('same'), at(0)]), d2.q('SELECT reward.submit($1,$2,$3,NULL,$4,240,$5)', [randomUUID(), 'c2', recH, sha('same'), at(0)])]);
  ok(Number(await val("SELECT count(*) FROM reward.submission WHERE video_sha256 = $1 AND state <> 'screened_out'", [sha('same')])) === 1, `같은 영상 동시 제출: 통과는 하나뿐 (${sg.map((x) => x.status === 'fulfilled' ? x.value.rows[0].submit : 'error').join(', ')})`);
  // 같은 달성에 두 운영자가 동시에 추가 리워드를 주는 경우
  const K = await user();
  const gb = (conn, id) => conn.q('SELECT reward.grant_bonus($1,$2,$3,$4,$5,NULL,NULL,7,$6,1000,$7,$8)', [id, 'c3', K, 'streak_7d', 'week:race', '근거', 'admin:a', at(15)]);
  const gr = await Promise.allSettled([gb(db, randomUUID()), gb(d2, randomUUID())]);
  ok(gr.filter((x) => x.status === 'fulfilled').length === 1 && Number(await val("SELECT count(*) FROM reward.bonus WHERE user_id = $1", [K])) === 1, '같은 달성 동시 지급 두 건: 하나만 성공');
  ok((await db.q('SELECT * FROM reward.reconcile')).rows.length === 0, '경쟁 시험 뒤에도 대사 이상 없음');
  await d2.end();
}

console.log(`\n결과: ${pass}/${pass + fail} 통과`);
await db.end();
process.exit(fail ? 1 : 0);
