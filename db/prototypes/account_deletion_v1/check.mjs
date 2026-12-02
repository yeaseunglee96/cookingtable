// 계정 삭제 설계안 시나리오 검사 (S15P31E109-522). 기본은 메모리 DB(PGlite).
// CHECK_PG_URL을 주면 실제 PostgreSQL 빈 DB에서 같은 시나리오와 두 연결 동시 경쟁 시험을 더 돌린다.
// pg 패키지는 저장소에 넣지 않는다. 설치한 폴더를 CHECK_PG_REQUIRE_FROM으로 알려 준다.
//
// 세 서비스 DB(로그인·앱·분석 요청)를 스키마 셋으로 한 DB에 올리고, 서비스 사이 호출과 파일 삭제는 이 파일이 흉내 낸다.
// 실제로는 조정자(로그인 서비스)가 각 서비스의 내부 API를 부르고, 그 API가 아래 SQL 함수와 같은 일을 한다.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash, randomUUID, randomBytes } from 'node:crypto';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const SVC = join(here, '..', '..', '..', 'services');
const mig = (svc) => join(SVC, svc, 'src', 'main', 'resources', 'db', 'migration');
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
const files = (dir) => readdirSync(dir).filter((n) => /^V\d+__.*\.sql$/.test(n)).sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)));

const db = await connect();
if (PG) await db.exec('DROP SCHEMA IF EXISTS auth_service CASCADE; DROP SCHEMA IF EXISTS app_service CASCADE; DROP SCHEMA IF EXISTS robotable_service CASCADE;');
// 로그인 서비스 마이그레이션은 스키마 이름 없이 쓰여 있다(Flyway default-schema=auth_service)
await db.exec('CREATE SCHEMA auth_service; SET search_path TO auth_service;');
for (const f of files(mig('auth-service'))) await db.exec(readFileSync(join(mig('auth-service'), f), 'utf8'));
await db.exec('SET search_path TO public; CREATE SCHEMA app_service;');
for (const f of files(mig('app-service'))) await db.exec(readFileSync(join(mig('app-service'), f), 'utf8'));
for (const f of files(mig('request-service'))) await db.exec(readFileSync(join(mig('request-service'), f), 'utf8'));
await db.exec(readFileSync(join(here, 'schema.sql'), 'utf8'));
console.log(`DB: ${PG ? 'PostgreSQL ' + (await db.q('SHOW server_version')).rows[0].server_version : 'PGlite'}`);

const one = async (s, p) => (await db.q(s, p)).rows[0];
const val = async (s, p) => Object.values((await db.q(s, p)).rows[0])[0];
const T0 = Date.parse('2026-11-10T10:00:00+09:00');
const at = (sec) => new Date(T0 + sec * 1000).toISOString();

// ── 파일 저장소 흉내: 지금 디스크에 있는 파일 ──
const disk = new Set();

// ── 한 사람의 데이터를 세 서비스 모든 표에 만든다 ──
const RESEARCHER = 'researcher-1';
const camp = randomUUID(), rdraft = randomUUID();
await db.q(`INSERT INTO robotable_service.research_campaign(id, owner_id, campaign_key, question, why_text, stage, status, latest_result, next_attempt, current_task_key)
            VALUES ($1,$2,'c1','q','w','S3','open','-','-','T1')`, [camp, RESEARCHER]);
await db.q(`INSERT INTO robotable_service.research_draft(id, campaign_id, owner_id, idempotency_key, payload_sha256, source_sha256, revision, payload_json)
            VALUES ($1,$2,$3,'d1',$4,$5,1,'{}')`, [rdraft, camp, RESEARCHER, sha('p'), sha('s')]);

const users = {};
async function seed(nick, friendOf) {
  const owner = randomUUID(), o = owner;   // 로그인 서비스는 uuid, 다른 서비스는 같은 값을 문자열로 쓴다
  await db.q(`INSERT INTO auth_service.owner_link(provider, provider_subject, owner_id) VALUES ('kakao',$1,$2)`, ['k-' + nick, owner]);
  await db.q(`INSERT INTO auth_service.refresh_token(token_hash, family_id, owner_id, issued_at, expires_at) VALUES ($1,$2,$3,now(),now()+interval '14 days')`, [randomBytes(32), randomUUID(), owner]);
  await db.q(`INSERT INTO auth_service.app_login_code(code_hash, owner_id, app_challenge, expires_at) VALUES ($1,$2,$3,now()+interval '60 seconds')`, [randomBytes(32), owner, 'x'.repeat(43)]);
  const u = randomUUID();
  await db.q('INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES ($1,$2,$3)', [u, o, nick]);
  const recs = [];
  for (let i = 0; i < 2; i++) {
    const r = randomUUID(); recs.push(r);
    await db.q(`INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s) VALUES ($1,$2,$3,'김치볶음밥','2026-11-10',240)`, [r, u, 'r' + i]);
    await db.q('INSERT INTO app_service.consent_event(record_id, seq, train) VALUES ($1,1,true)', [r]);
    await db.q(`INSERT INTO app_service.step_revision(record_id, revision, analyzer, steps, fixed_count, confirm_mode) VALUES ($1,1,'app-placeholder','[]',0,'step')`, [r]);
    await db.q(`INSERT INTO app_service.score_event(user_id, kind, points, record_id, dedupe_key, occurred_on) VALUES ($1,'record',10,$2,$3,'2026-11-10')`, [u, r, 'record:' + r]);
  }
  await db.q(`INSERT INTO app_service.follow(user_id, card_key) VALUES ($1,'card1')`, [u]);
  await db.q('INSERT INTO app_service.friend_code(user_id, code) VALUES ($1,$2)', [u, { keep: 'KEEP22', gone: 'GONE22', stuck: 'STUCK2', race: 'RACE22' }[nick]]);
  if (friendOf) { await db.q('INSERT INTO app_service.friendship(user_id, friend_id) VALUES ($1,$2),($2,$1)', [u, friendOf]); }
  await db.q(`INSERT INTO app_service.publish_link(user_id, provider, access_enc, refresh_enc, expires_at) VALUES ($1,'naver','a','r',now())`, [u]);
  await db.q(`INSERT INTO app_service.publish_post(user_id, record_client_id, provider, target_url) VALUES ($1,'r0','naver','https://cafe.naver.com/x/1')`, [u]);
  await db.q(`INSERT INTO app_service.publish_media(id, user_id, content_type, bytes) VALUES ($1,$2,'image/jpeg','\\x00')`, [randomUUID(), u]);
  await db.q(`INSERT INTO app_service.read_usage(user_id, record_id, stage, model, effort, ok) VALUES ($1,'r0','read','m','low',true)`, [u]);
  // 분석 요청: 한 파일 입력 하나, 조각 업로드 하나(확정 전), 요청·시도·결과·진행·재시도·공개 초안
  const input = randomUUID(), up = randomUUID(), req = randomUUID(), att = randomUUID(), art = randomUUID();
  await db.q(`INSERT INTO robotable_service.media_input(id, owner_id, sha256, size_bytes, state, expires_at) VALUES ($1,$2,$3,1000,'uploaded',now()+interval '1 day')`, [input, o, sha(input)]);
  await db.q(`INSERT INTO robotable_service.upload_session(id, owner_id, sha256, size_bytes, chunk_bytes, part_count, state, expires_at) VALUES ($1,$2,$3,2000,1000,2,'receiving',now()+interval '1 day')`, [up, o, sha(up)]);
  await db.q(`INSERT INTO robotable_service.upload_part(upload_id, part_index, offset_bytes, size_bytes, sha256) VALUES ($1,0,0,1000,$2)`, [up, sha(up + 0)]);
  await db.q(`INSERT INTO robotable_service.request(id, owner_id, idempotency_key, input_ref, state, input_id) VALUES ($1,$2,'k1',$4,'running',$3)`, [req, o, input, 'input:' + input]);
  await db.q(`INSERT INTO robotable_service.attempt(id, request_id, epoch, worker_id, state, lease_until) VALUES ($1,$2,1,'w1','running',now()+interval '60 seconds')`, [att, req]);
  await db.q('UPDATE robotable_service.request SET current_attempt = $1 WHERE id = $2', [att, req]);
  await db.q(`INSERT INTO robotable_service.artifact(id, attempt_id, sha256, size_bytes, state) VALUES ($1,$2,$3,10,'staged')`, [art, att, sha(art)]);
  await db.q(`INSERT INTO robotable_service.progress_observation(request_id, attempt_id, stage_code) VALUES ($1,$2,'S1')`, [req, att]);
  await db.q(`INSERT INTO robotable_service.operation(owner_id, request_id, kind, idempotency_key) VALUES ($1,$2,'retry','op1')`, [o, req]);
  const auth = randomUUID(), pub = randomUUID(), payload = '{"steps":[]}';
  await db.q(`INSERT INTO robotable_service.draft_authorization(id, request_id, input_id, owner_id, publisher_id, source_sha256, idempotency_key, payload_sha256, expires_at)
              VALUES ($1,$2,$3,$4,$5,$6,'a1',$7,now()+interval '1 day')`, [auth, req, input, o, RESEARCHER, sha('s'), sha('pa')]);
  await db.q(`INSERT INTO robotable_service.draft_publication(id, request_id, authorization_id, owner_id, input_id, source_sha256, research_draft_id, source_revision,
                source_artifact_sha256, publisher_id, idempotency_key, operation_sha256, revision, published_at, payload_json, projection_sha256, projection_bytes)
              VALUES ($1,$2,$3,$4,$5,$6,$7,1,$8,$9,$10,$11,1,now(),$12,$13,$14)`,
    [pub, req, auth, o, input, sha('s'), rdraft, sha(art), RESEARCHER, 'pub-' + nick, sha('op'), payload, sha(payload), Buffer.byteLength(payload)]);
  await db.q('INSERT INTO robotable_service.draft_publication_head(request_id, publication_id, revision) VALUES ($1,$2,1)', [req, pub]);
  await db.q(`INSERT INTO robotable_service.draft_authorization_revocation(id, request_id, owner_id, idempotency_key, revoked_at, revoked_authorization_count) VALUES ($1,$2,$3,'rv1',now(),0)`, [randomUUID(), req, o]);
  for (const f of ['input/' + input, 'upload/' + up, 'artifact/' + art]) disk.add(f);
  users[nick] = { owner, o, u, recs, files: ['input/' + input, 'upload/' + up, 'artifact/' + art] };
  return users[nick];
}

// 세 스키마의 모든 표를 행 수와 내용 해시로 찍는다(삭제 장치의 표는 뺀다)
const MACHINERY = new Set(['deletion_request', 'deletion_step', 'owner_tombstone', 'file_delete']);
async function snapshot() {
  const t = (await db.q(`SELECT table_schema s, table_name n FROM information_schema.tables
                          WHERE table_schema IN ('auth_service','app_service','robotable_service') AND table_type = 'BASE TABLE' ORDER BY 1,2`)).rows;
  const out = {};
  for (const { s, n } of t) {
    if (MACHINERY.has(n)) continue;
    const r = await one(`SELECT count(*)::int c, md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) h FROM ${s}.${n} x`);
    out[`${s}.${n}`] = r.c + ':' + r.h;
  }
  return out;
}

console.log('\n① 준비: 남길 사람(keep)과 지울 사람(gone)');
const keep = await seed('keep');
const before = await snapshot();
ok(Object.keys(before).length >= 40, `세 서비스 표 ${Object.keys(before).length}개를 비교 대상으로 삼음`);
const gone = await seed('gone', keep.u);
ok(JSON.stringify(await snapshot()) !== JSON.stringify(before), '지울 사람의 데이터가 여러 표에 생김(친구 관계 포함)');

console.log('\n② 삭제 요청: 서버에 먼저 기록');
const D = randomUUID();
const id1 = await val('SELECT auth_service.request_deletion($1,$2,$3)', [gone.owner, D, at(0)]);
const id2 = await val('SELECT auth_service.request_deletion($1,$2,$3)', [gone.owner, randomUUID(), at(1)]);
ok(id1 === D && id2 === D, '같은 사람이 두 번 요청해도 진행 중인 요청 하나로 모임');
ok(await val('SELECT count(*)::int FROM auth_service.deletion_request WHERE owner_id = $1', [gone.owner]) === 1, '삭제 요청 행은 하나');
ok(await val('SELECT count(*)::int FROM auth_service.deletion_step WHERE request_id = $1', [D]) === 5, '단계 다섯 개(차단 2, 지우기 3)가 생김');
ok(await val('SELECT count(*)::int FROM auth_service.refresh_token WHERE owner_id = $1 AND revoked_at IS NULL', [gone.owner]) === 0, '요청과 함께 갱신 토큰이 모두 끊김(새 접근 토큰 발급 불가)');
ok(await val('SELECT auth_service.login_blocked($1)', [gone.owner]) === true, '지우는 동안 같은 소셜 계정의 재로그인은 거절');
ok(await val('SELECT auth_service.login_blocked($1)', [keep.owner]) === false, '다른 사람의 로그인은 그대로');

// ── 조정자 흉내: 단계 하나를 맡아 해당 서비스를 부르고 결과를 기록한다 ──
const CALL = {
  block_app: (o) => val('SELECT app_service.block_owner($1)', [o]),
  block_request: (o) => val('SELECT robotable_service.block_owner($1)', [o]),
  purge_app: (o) => val('SELECT app_service.purge_owner($1)', [o]),
  purge_request: (o) => val('SELECT robotable_service.purge_owner($1)', [o]),
  purge_auth: (o) => val('SELECT auth_service.purge_owner($1::uuid)', [o]),
};
const outage = new Map();   // 단계 이름 → 남은 실패 횟수(네트워크 장애 흉내)
async function claim(worker, now) { return one('SELECT * FROM auth_service.claim_deletion_step($1,$2,60)', [worker, now]); }
async function run(worker, now) {
  const c = await claim(worker, now);
  if (!c) return null;
  let okr = false, err = null;
  try {
    if ((outage.get(c.step) ?? 0) > 0) { outage.set(c.step, outage.get(c.step) - 1); throw new Error('service_unavailable'); }
    const r = await CALL[c.step](c.owner_id);
    okr = r === 'done'; if (!okr) err = r;
  } catch (e) { err = e.message.slice(0, 60); }
  const res = await val('SELECT auth_service.finish_deletion_step($1,$2,$3,$4,$5,$6)', [c.request_id, c.step, c.lease_epoch, okr, err, now]);
  return { step: c.step, res, err };
}
// 파일 처리기 흉내: 대기열의 파일을 지우고, 정말 없는지 확인한 뒤에만 deleted_at을 채운다
const stuckFile = new Map();
async function fileWorker(now) {
  const rows = (await db.q('SELECT file_ref FROM robotable_service.file_delete WHERE deleted_at IS NULL ORDER BY file_ref')).rows;
  let done = 0;
  for (const { file_ref } of rows) {
    if ((stuckFile.get(file_ref) ?? 0) > 0) {
      stuckFile.set(file_ref, stuckFile.get(file_ref) - 1);
      await db.q(`UPDATE robotable_service.file_delete SET attempts = attempts + 1, last_error = 'io_error' WHERE file_ref = $1`, [file_ref]);
      continue;
    }
    disk.delete(file_ref);
    if (!disk.has(file_ref)) { await db.q('UPDATE robotable_service.file_delete SET attempts = attempts + 1, deleted_at = $2, last_error = NULL WHERE file_ref = $1', [file_ref, now]); done++; }
  }
  return done;
}
const stepState = async (s) => one('SELECT state, attempts, last_error, next_attempt_at FROM auth_service.deletion_step WHERE request_id = $1 AND step = $2', [D, s]);

console.log('\n③ 삭제 중 접근');
// 요청 직후, 차단 전에 남은 접근 토큰으로 기록 하나가 더 들어왔다(이것도 지워져야 한다)
await db.q(`INSERT INTO app_service.record(id, user_id, client_id, dish, recorded_on, duration_s) VALUES ($1,$2,'late','라면','2026-11-10',60)`, [randomUUID(), gone.u]);
ok((await run('w1', at(2)))?.res === 'step_done' && (await run('w1', at(2)))?.res === 'step_done', '첫 순번: 두 서비스에서 차단 완료');
ok(await val('SELECT app_service.owner_blocked($1)', [gone.o]) && await val('SELECT robotable_service.owner_blocked($1)', [gone.o]), '앱·분석 요청 서비스 모두 이 사람을 차단(API는 410)');
await rejects(() => db.q(`INSERT INTO robotable_service.upload_session(id, owner_id, sha256, size_bytes, chunk_bytes, part_count, state, expires_at)
                           VALUES ($1,$2,$3,10,10,1,'receiving',now()+interval '1 day')`, [randomUUID(), gone.o, sha('x')]), /account_deleted/, '차단 뒤 새 업로드는 DB가 거절');
await rejects(() => db.q(`INSERT INTO robotable_service.request(id, owner_id, idempotency_key, input_ref, state) VALUES ($1,$2,'k9','x','queued')`, [randomUUID(), gone.o]), /account_deleted/, '차단 뒤 새 분석 요청은 DB가 거절');
ok(!(await val('SELECT app_service.owner_blocked($1)', [keep.o])), '다른 사람은 차단되지 않음');

console.log('\n④ 단계 실패 뒤 재시도');
outage.set('purge_request', 1);                // 분석 요청 서비스가 한 번 응답하지 않는다
stuckFile.set(gone.files[2], 1);                // 결과 파일 하나는 처음 지울 때 실패한다
const r1 = await run('w1', at(3)), r2 = await run('w1', at(3));
const byStep = Object.fromEntries([r1, r2].map((x) => [x.step, x]));
ok(byStep.purge_app?.res === 'step_done', '앱 DB 지우기 완료');
ok(byStep.purge_request?.res === 'retry_later' && byStep.purge_request.err === 'service_unavailable', '분석 요청 서비스 장애: 실패로 남고 나중에 다시');
let s = await stepState('purge_request');
ok(s.attempts === 1 && Date.parse(s.next_attempt_at) === Date.parse(at(13)), '첫 재시도는 10초 뒤');
ok((await run('w1', at(5))) === null, '재시도 시각 전에는 아무 단계도 맡지 않음(로그인 지우기도 아직 시작 안 함)');
const r3 = await run('w1', at(13));
ok(r3.step === 'purge_request' && r3.err === 'files_pending', '두 번째 시도: DB 행은 지웠지만 파일 확인 전이라 끝내지 않음');
ok(await val('SELECT count(*)::int FROM robotable_service.request WHERE owner_id = $1', [gone.o]) === 0, '분석 요청 행은 지워짐');
ok(await val('SELECT count(*)::int FROM robotable_service.file_delete WHERE owner_id = $1', [gone.o]) === 3, '지울 파일 3개(입력·조각 폴더·결과)가 대기열에 들어감');
s = await stepState('purge_request');
ok(s.attempts === 2 && Date.parse(s.next_attempt_at) === Date.parse(at(33)), '두 번째 재시도는 20초 뒤(점점 늘어남)');
ok(await fileWorker(at(20)) === 2, '파일 처리기: 둘은 지우고 하나는 입출력 오류로 남음');
const r4 = await run('w1', at(33));
ok(r4.err === 'files_pending', '파일이 하나라도 남아 있으면 단계를 끝내지 않음');
ok(await fileWorker(at(40)) === 1 && gone.files.every((f) => !disk.has(f)), '파일 처리기 재시도: 남은 파일까지 지우고 없어진 것을 확인');
ok(keep.files.every((f) => disk.has(f)), '다른 사람의 파일은 그대로');

console.log('\n⑤ 처리기 경쟁과 늦게 온 결과');
s = await stepState('purge_request');
const tR = Date.parse(s.next_attempt_at) / 1000 - T0 / 1000;
const cA = await claim('wA', at(tR));
ok(cA?.step === 'purge_request', '처리기 A가 맡음');
ok((await claim('wB', at(tR + 1))) === undefined, '맡은 시간(60초) 안에는 처리기 B가 같은 단계를 맡지 못함');
const cB = await claim('wB', at(tR + 61));
ok(cB?.step === 'purge_request' && cB.lease_epoch === cA.lease_epoch + 1, 'A가 멈춘 채 60초가 지나면 B가 이어 맡음(번호 +1)');
await rejects(() => db.q('SELECT auth_service.finish_deletion_step($1,$2,$3,true,NULL,$4)', [D, 'purge_request', cA.lease_epoch, at(tR + 62)]), /stale_lease/, '늦게 돌아온 A의 결과는 거절');
ok(await val('SELECT robotable_service.purge_owner($1)', [gone.o]) === 'done', 'B가 다시 지우기: 이미 지운 것은 그대로, 파일까지 확인돼 끝');
ok(await val('SELECT auth_service.finish_deletion_step($1,$2,$3,true,NULL,$4)', [D, 'purge_request', cB.lease_epoch, at(tR + 62)]) === 'step_done', 'B의 결과는 기록됨');

console.log('\n⑥ 마지막 단계와 결과');
const r5 = await run('w1', at(tR + 63));
ok(r5.step === 'purge_auth' && r5.res === 'request_done', '앞 단계가 모두 끝난 뒤에야 로그인 연결을 지우고 요청 완료');
const req = await one('SELECT state, done_at FROM auth_service.deletion_request WHERE id = $1', [D]);
ok(req.state === 'done', '삭제 요청은 완료로 남음(백업 복원 때 다시 지우는 근거)');
ok(JSON.stringify(await snapshot()) === JSON.stringify(before), '세 서비스의 모든 표가 지울 사람이 생기기 전과 똑같음(남길 사람 데이터 변화 없음)');
ok(await val('SELECT auth_service.login_blocked($1)', [gone.owner]) === false && await val('SELECT count(*)::int FROM auth_service.owner_link WHERE owner_id = $1', [gone.owner]) === 0,
  '완료 뒤 같은 소셜 계정으로 로그인하면 새 계정(이전 owner_id와 연결 없음)');
ok(await val('SELECT app_service.purge_owner($1)', [gone.o]) === 'done' && await val('SELECT robotable_service.purge_owner($1)', [gone.o]) === 'done', '다 지운 뒤 다시 불러도 오류 없이 같은 결과');
ok(await val('SELECT count(*)::int FROM auth_service.deletion_stuck') === 0, '운영자 확인 목록(deletion_stuck)은 비어 있음');
await rejects(() => db.q('INSERT INTO app_service.app_user(id, owner_id, nickname) VALUES ($1,$2,$3)', [randomUUID(), gone.o, '되살림']), /account_deleted/, '지운 owner_id로 앱 사용자가 다시 생기지 않음');

console.log('\n⑦ 오래 막힌 삭제는 운영자에게 보임');
const stuck = await seed('stuck');
const D2 = randomUUID();
await val('SELECT auth_service.request_deletion($1,$2,$3)', [stuck.owner, D2, at(1000)]);
outage.set('block_request', 100);
for (let i = 0, t = 1000; i < 9; i++) { await run('w1', at(t)); t += 3700; }
const st = await one('SELECT step, attempts, last_error FROM auth_service.deletion_stuck WHERE request_id = $1', [D2]);
ok(st?.step === 'block_request' && st.attempts >= 8 && st.last_error === 'service_unavailable', '8번 넘게 실패한 단계는 deletion_stuck에 오류 코드와 함께 보임');
ok(await val('SELECT count(*)::int FROM auth_service.deletion_step WHERE request_id = $1 AND step LIKE $2 AND state = $3', [D2, 'purge%', 'done']) === 0, '차단이 안 끝나면 지우기는 시작하지 않음');
ok(await val(`SELECT next_attempt_at - $2::timestamptz <= interval '1 hour' FROM auth_service.deletion_step WHERE request_id = $1 AND step = 'block_request'`, [D2, at(1000 + 8 * 3700)]), '재시도 간격은 최대 1시간');

if (PG) {
  console.log('\n⑧ (PostgreSQL) 두 연결 동시 경쟁');
  const db2 = await connect();
  const p = await seed('race');
  const ids = await Promise.all([db.q('SELECT auth_service.request_deletion($1,$2)', [p.owner, randomUUID()]), db2.q('SELECT auth_service.request_deletion($1,$2)', [p.owner, randomUUID()])]);
  const got = ids.map((r) => Object.values(r.rows[0])[0]);
  ok(got[0] === got[1], '두 기기가 동시에 삭제를 눌러도 같은 요청 하나');
  ok(await val('SELECT count(*)::int FROM auth_service.deletion_request WHERE owner_id = $1', [p.owner]) === 1, '진행 중 요청 행은 하나');
  const now = new Date().toISOString();
  await db.exec('BEGIN'); await db2.q('BEGIN');
  const a = (await db.q('SELECT * FROM auth_service.claim_deletion_step($1,$2,60)', ['wA', now])).rows[0];
  const b = (await db2.q('SELECT * FROM auth_service.claim_deletion_step($1,$2,60)', ['wB', now])).rows[0];
  await db.exec('COMMIT'); await db2.q('COMMIT');
  ok(a && b && !(a.request_id === b.request_id && a.step === b.step), `두 처리기가 동시에 맡아도 서로 다른 단계(${a?.step}, ${b?.step})`);
  await db2.end();
}

await db.end();
console.log(`\n결과: ${pass} 통과, ${fail} 실패`);
process.exit(fail ? 1 : 0);
