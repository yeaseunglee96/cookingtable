import { readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PGlite } from '@electric-sql/pglite';
import { createHash } from 'node:crypto';

const root = dirname(fileURLToPath(import.meta.url));
const db = new PGlite();
try {
  const schema = await readFile(join(root, 'schema.sql'), 'utf8');
  const seed = await readFile(join(root, 'seed_example.sql'), 'utf8');
  const queries = await readFile(join(root, 'queries.sql'), 'utf8');
  const sha256 = text => createHash('sha256').update(text).digest('hex');
  await db.exec(schema);
  await db.exec(seed);
  const version = (await db.query('SELECT version()')).rows[0].version;
  const tables = (await db.query("SELECT count(*)::int AS count FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE'")).rows[0].count;
  const metrics = (await db.query('SELECT * FROM recipe_pilot.final_boundary_metrics')).rows;
  const occurrences = (await db.query('SELECT * FROM recipe_pilot.recipe_observed_occurrences ORDER BY step_id,occurrence_no')).rows;
  if (occurrences.find(x => x.step_id === 'add').distinct_facts !== 1) throw new Error('Same fact counted twice');
  const queryResults = await db.exec(queries);
  const result = { status: 'passed', checked_at_utc: new Date().toISOString(), environment: 'isolated in-memory PGlite 0.5.8', postgres_version: version, schema_sha256:sha256(schema), seed_sha256:sha256(seed), queries_sha256:sha256(queries), base_table_count: tables, read_query_count:queryResults.length, fixture_only: true, metrics, occurrences };
  await writeFile(join(root, 'validation_result.json'), JSON.stringify(result, null, 2) + '\n');
  process.stdout.write(JSON.stringify(result, null, 2) + '\n');
} catch (error) {
  process.stderr.write(JSON.stringify({ message: error.message, code: error.code, detail: error.detail, where: error.where }, null, 2) + '\n');
  process.exitCode = 1;
} finally {
  await db.close();
}
