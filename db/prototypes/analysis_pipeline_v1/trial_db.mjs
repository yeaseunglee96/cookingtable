// S15P31E109-508: 분석 결과 DB 저장 시범을 위한 "별도 데이터베이스"를 만든다.
// 운영 request-service DB에 설계안 표를 직접 만들면 나중의 정식 마이그레이션(V8)이 "이미 있음"으로 깨지므로,
// 시범은 이름이 robotable_analysis_trial로 시작하는 새 DB에서만 한다. 그 DB에 request-service V1~V7(저장소 원본)과
// 이 폴더의 schema.sql(v1.5)을 그대로 적용한다. 424에서 검증한 환경(빈 DB + V1~V7 + 설계안)과 같다.
//
// 사용(저장소 루트, pg 패키지는 저장소 밖에 설치하고 CHECK_PG_REQUIRE_FROM으로 알려 준다. 비밀번호는 PGPASSWORD로만):
//   node db/prototypes/analysis_pipeline_v1/trial_db.mjs --admin-url postgres://USER@HOST:PORT/postgres [--db robotable_analysis_trial] [--grant ROLE]
//   node db/prototypes/analysis_pipeline_v1/trial_db.mjs --verify --admin-url ... [--db ...]     (만들지 않고 확인만)
// 하는 일: 이름 검사 → 같은 이름 DB가 있으면 멈춤(지우지 않음) → CREATE DATABASE → V1~V7 + schema.sql → 표시 주석 → 확인.
// 하지 않는 일: DROP, 기존 DB 접속·수정, 모델 호출, 데이터 넣기.
import { openDb, applySchema, pgModule, S } from './lib.mjs';

const args = process.argv.slice(2);
const opt = (name, dflt = null) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; };
const adminUrl = opt('--admin-url');
const name = opt('--db', 'robotable_analysis_trial');
const grant = opt('--grant');
const verifyOnly = args.includes('--verify');

function stop(msg, code = 2) { console.error('중단: ' + msg); process.exit(code); }
if (!adminUrl) stop('--admin-url이 필요합니다(예: postgres://postgres@127.0.0.1:5432/postgres). 비밀번호는 PGPASSWORD로 주세요.');
if (/:[^@/]*@/.test(adminUrl.replace(/^[a-z]+:\/\//, ''))) stop('주소에 비밀번호를 넣지 마세요. PGPASSWORD 환경 변수로 주세요.');
// 운영 DB 이름(robotable_service_prod, robotable_request, robotable_app_prod 등)은 이 검사에서 모두 걸린다
if (!/^robotable_analysis_trial[a-z0-9_]{0,30}$/.test(name)) stop(`DB 이름은 robotable_analysis_trial로 시작해야 합니다: ${name}`);
if (grant && !/^[a-z_][a-z0-9_]{0,62}$/.test(grant)) stop(`역할 이름이 올바르지 않습니다: ${grant}`);

const { Client } = pgModule();
const urlFor = (db) => { const u = new URL(adminUrl); u.pathname = '/' + db; return u.toString(); };

const admin = new Client({ connectionString: adminUrl });
await admin.connect();
const exists = (await admin.query('SELECT 1 FROM pg_database WHERE datname = $1', [name])).rowCount > 0;
const server = (await admin.query('SHOW server_version')).rows[0].server_version;

if (verifyOnly) {
  if (!exists) { await admin.end(); stop(`${name}이(가) 없습니다.`); }
} else {
  if (exists) { await admin.end(); stop(`${name}이(가) 이미 있습니다. 지우지 않습니다. 확인만 하려면 --verify를 붙이세요.`); }
  await admin.query(`CREATE DATABASE "${name}" ENCODING 'UTF8' TEMPLATE template0`);
  await admin.query(`COMMENT ON DATABASE "${name}" IS 'S15P31E109-508 분석 DB 저장 시범 전용. 운영 아님. request-service V1~V7 + analysis_pipeline_v1 schema.sql v1.5'`);
  console.log(`만듦: ${name} (PostgreSQL ${server})`);
}
await admin.end();

process.env.CHECK_PG_URL = urlFor(name);
const db = await openDb();
if (!verifyOnly) {
  await applySchema(db);
  await db.query(`COMMENT ON SCHEMA ${S} IS 'S15P31E109-508 시범 DB: 운영 request-service가 아님'`);
  if (grant) {
    await db.query(`GRANT CONNECT ON DATABASE "${name}" TO ${grant}`);
    await db.query(`GRANT USAGE ON SCHEMA ${S} TO ${grant}`);
    await db.query(`GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ${S} TO ${grant}`);
    await db.query(`GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ${S} TO ${grant}`);
    await db.query(`GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA ${S} TO ${grant}`);
    console.log(`권한: ${grant}에게 ${S}의 읽기·쓰기·함수 실행(DDL·DROP 권한은 주지 않음)`);
  }
}

// 확인: 시범 표시, 표·뷰 수, 설계안의 핵심 표와 정리 함수가 있는지, 아직 비어 있는지
const one = async (sql, p = []) => (await db.query(sql, p)).rows[0];
const marker = (await one('SELECT shobj_description(oid, $2) AS c FROM pg_database WHERE datname = $1', [name, 'pg_database'])).c || '';
const tables = Number((await one(`SELECT count(*) n FROM information_schema.tables WHERE table_schema = $1 AND table_type = 'BASE TABLE'`, [S])).n);
const views = Number((await one(`SELECT count(*) n FROM information_schema.views WHERE table_schema = $1`, [S])).n);
const need = ['pipeline_run', 'stage_run', 'run_file', 'model_call', 'segment', 'run_verdict', 'file_gc', 'request', 'media_input'];
const missing = [];
for (const t of need) if (!(await one(`SELECT to_regclass($1) IS NOT NULL AS ok`, [`${S}.${t}`])).ok) missing.push(t);
const purge = (await one(`SELECT count(*) n FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = $1 AND p.proname = 'purge_run'`, [S])).n > 0;
const runs = Number((await one(`SELECT count(*) n FROM ${S}.pipeline_run`)).n);
await db.end();

const result = { database: name, server, marker_ok: marker.startsWith('S15P31E109-508'), tables, views, missing, purge_run: purge, pipeline_runs: runs };
console.log(JSON.stringify(result, null, 1));
if (!result.marker_ok || missing.length || !purge) stop('확인 실패: 위 결과를 보세요.', 1);
console.log('확인 완료: 시범 DB로 쓸 수 있습니다.');
