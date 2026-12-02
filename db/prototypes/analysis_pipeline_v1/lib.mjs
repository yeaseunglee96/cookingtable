// check.mjs와 replay_402.mjs가 함께 쓰는 부분: DB 열기, V1~V7 + schema.sql 적용, 행 넣기, 요청·claim·fence.
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash, randomUUID } from 'node:crypto';
import { createRequire } from 'node:module';
import { PGlite } from '@electric-sql/pglite';

export const here = dirname(fileURLToPath(import.meta.url));
export const S = 'robotable_service';
export const sha = (s) => createHash('sha256').update(typeof s === 'string' ? Buffer.from(s, 'utf8') : s).digest('hex');
export { randomUUID };

// 기본은 메모리 DB(PGlite). CHECK_PG_URL을 주면 실제 PostgreSQL(예: 서버와 같은 16)의 빈 DB에 같은 시나리오를 돌린다.
// 접속 라이브러리 pg는 db/package.json에 넣지 않았다. 저장소 밖 폴더에 설치하고 CHECK_PG_REQUIRE_FROM으로 그 폴더를 알려 준다.
export function pgModule() {
  return createRequire(join(process.env.CHECK_PG_REQUIRE_FROM ?? here, 'x.js'))('pg');
}
export async function openDb() {
  if (!process.env.CHECK_PG_URL) return new PGlite();
  const c = new (pgModule().Client)({ connectionString: process.env.CHECK_PG_URL });
  await c.connect();
  const query = (sql, params) => c.query(sql, params);
  return {
    query, exec: (sql) => c.query(sql), end: () => c.end(),
    async transaction(fn) {
      await c.query('BEGIN');
      try { const r = await fn({ query }); await c.query('COMMIT'); return r; } catch (e) { await c.query('ROLLBACK'); throw e; }
    },
  };
}

export async function applySchema(db) {
  const migDir = join(here, '..', '..', '..', 'services', 'request-service', 'src', 'main', 'resources', 'db', 'migration');
  for (const f of readdirSync(migDir).filter((n) => /^V\d+__.*\.sql$/.test(n)).sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)))) {
    await db.exec(readFileSync(join(migDir, f), 'utf8'));
  }
  await db.exec(readFileSync(join(here, 'schema.sql'), 'utf8'));
}

// 행 하나 넣기. 배열은 PostgreSQL 배열 문자열로, 객체는 JSON으로 바꾼다.
export async function ins(q, table, row) {
  const k = Object.keys(row);
  const v = k.map((x) => (Array.isArray(row[x]) ? `{${row[x].join(',')}}` : row[x] !== null && typeof row[x] === 'object' ? JSON.stringify(row[x]) : row[x]));
  await q.query(`INSERT INTO ${S}.${table}(${k.join(',')}) VALUES (${k.map((_, i) => '$' + (i + 1)).join(',')})`, v);
  return row.id;
}

export async function newRequest(db, key) {
  const input = randomUUID(), req = randomUUID(), inputSha = sha('video-' + key);
  await db.query(`INSERT INTO ${S}.media_input(id,owner_id,sha256,size_bytes,state,expires_at,finalized_at,media_json)
    VALUES ($1,'owner-1',$2,1000,'finalized',clock_timestamp()+interval '1 day',clock_timestamp(),'{}')`, [input, inputSha]);
  await db.query(`INSERT INTO ${S}.request(id,owner_id,idempotency_key,input_ref,state,input_id) VALUES ($1,'owner-1',$2,$3,'queued',$4)`, [req, key, 'media:' + input, input]);
  return { input, req, inputSha };
}

// Requests.java의 claim과 같은 조건: 이전 attempt가 lease를 넘겼으면 expired로 닫고 epoch를 1 올린다.
export async function claim(db, req, worker) {
  const id = randomUUID();
  await db.transaction(async (tx) => {
    const r = (await tx.query(`SELECT epoch,current_attempt FROM ${S}.request WHERE id=$1 FOR UPDATE`, [req])).rows[0];
    if (r.current_attempt) await tx.query(`UPDATE ${S}.attempt SET state='expired',ended_at=clock_timestamp() WHERE id=$1 AND lease_until<=clock_timestamp()`, [r.current_attempt]);
    const epoch = Number(r.epoch) + 1;
    await tx.query(`INSERT INTO ${S}.attempt(id,request_id,epoch,worker_id,state,lease_until) VALUES ($1,$2,$3,$4,'running',clock_timestamp()+interval '60 seconds')`, [id, req, epoch, worker]);
    await tx.query(`UPDATE ${S}.request SET state='running',revision=revision+1,epoch=$1,current_attempt=$2 WHERE id=$3`, [epoch, id, req]);
  });
  return id;
}

// v1.5: 실행 하나에 딸린 행 수(분석 테이블 15개). 폐기 정리 뒤 모두 0이어야 한다.
const RUN_ROWS = {
  pipeline_run: `SELECT count(*) n FROM ${S}.pipeline_run WHERE id=$1`,
  stage_run: `SELECT count(*) n FROM ${S}.stage_run WHERE pipeline_run_id=$1`,
  run_file: `SELECT count(*) n FROM ${S}.run_file WHERE pipeline_run_id=$1`,
  model_call: `SELECT count(*) n FROM ${S}.model_call WHERE pipeline_run_id=$1`,
  segment: `SELECT count(*) n FROM ${S}.segment WHERE pipeline_run_id=$1`,
  segment_set: `SELECT count(*) n FROM ${S}.segment_set WHERE pipeline_run_id=$1`,
  set_segment: `SELECT count(*) n FROM ${S}.set_segment m JOIN ${S}.segment_set ss ON ss.id=m.set_id WHERE ss.pipeline_run_id=$1`,
  step: `SELECT count(*) n FROM ${S}.step st JOIN ${S}.segment_set ss ON ss.id=st.set_id WHERE ss.pipeline_run_id=$1`,
  segment_label: `SELECT count(*) n FROM ${S}.segment_label l JOIN ${S}.segment s ON s.id=l.segment_id WHERE s.pipeline_run_id=$1`,
  context_round: `SELECT count(*) n FROM ${S}.context_round WHERE pipeline_run_id=$1`,
  problem: `SELECT count(*) n FROM ${S}.problem p JOIN ${S}.context_round cr ON cr.id=p.round_id WHERE cr.pipeline_run_id=$1`,
  resplit: `SELECT count(*) n FROM ${S}.resplit x JOIN ${S}.problem p ON p.id=x.problem_id JOIN ${S}.context_round cr ON cr.id=p.round_id WHERE cr.pipeline_run_id=$1`,
  resplit_part: `SELECT count(*) n FROM ${S}.resplit_part rp JOIN ${S}.resplit x ON x.id=rp.resplit_id JOIN ${S}.problem p ON p.id=x.problem_id
    JOIN ${S}.context_round cr ON cr.id=p.round_id WHERE cr.pipeline_run_id=$1`,
  problem_action: `SELECT count(*) n FROM ${S}.problem_action pa JOIN ${S}.problem p ON p.id=pa.problem_id JOIN ${S}.context_round cr ON cr.id=p.round_id WHERE cr.pipeline_run_id=$1`,
  review_item: `SELECT count(*) n FROM ${S}.review_item WHERE pipeline_run_id=$1`,
};
export async function runRowCounts(db, runId) {
  const out = {};
  for (const [t, sql] of Object.entries(RUN_ROWS)) out[t] = Number((await db.query(sql, [runId])).rows[0].n);
  return out;
}
// 분석 테이블 15개의 전체 행 수(다른 실행이 정리에 휩쓸리지 않았는지 볼 때)
export async function allAnalysisRows(db) {
  let n = 0;
  for (const t of Object.keys(RUN_ROWS)) n += Number((await db.query(`SELECT count(*) n FROM ${S}.${t}`)).rows[0].n);
  return n;
}

// Requests.fence()와 같은 조건.
export async function fenceOk(tx, attempt, epoch, worker) {
  const r = (await tx.query(`SELECT r.current_attempt=a.id AND r.epoch=a.epoch AND a.epoch=$2 AND a.worker_id=$3 AND a.state='running'
      AND a.lease_until>clock_timestamp() AND r.state IN ('running','publishing') AS ok
    FROM ${S}.request r JOIN ${S}.attempt a ON a.request_id=r.id WHERE a.id=$1 FOR UPDATE OF r`, [attempt, epoch, worker])).rows[0];
  return r?.ok === true;
}
