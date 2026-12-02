import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
import crypto from 'node:crypto';
import {PGlite} from '../node_modules/@electric-sql/pglite/dist/index.js';

const require=createRequire(import.meta.url);
const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const folder=path.dirname(fileURLToPath(import.meta.url));
const project=path.dirname(folder);
const learningPath=path.join(project,'requirements','postgresql_learning.html');
const html=await fs.readFile(learningPath,'utf8');
const result={generated_at_utc:new Date().toISOString(),environment:'Fresh PGlite 0.5.8 PostgreSQL engine; browser DOM used to extract the exact displayed code',
  document_sha256:crypto.createHash('sha256').update(html).digest('hex'),checks:[],not_executed:['psql client and its backslash commands','Role and database creation / grants / server authentication','pg_dump and recovery','PowerShell server connection examples']};
const browser=await chromium.launch({headless:true});
const page=await browser.newPage();
await page.goto(pathToFileURL(learningPath).href);
const blocks=await page.locator('pre').allTextContents();
await browser.close();
const db=new PGlite();
await db.exec(await fs.readFile(path.join(project,'schema.sql'),'utf8'));
await db.exec(await fs.readFile(path.join(project,'seed_example.sql'),'utf8'));
for(let index=0;index<blocks.length;index++) {
  const sql=blocks[index].trim();
  const withoutComments=sql.replace(/^--.*$/gm,'').trim();
  if(!/^(SELECT\b|SET TIME ZONE\b|EXPLAIN\b)/i.test(withoutComments))continue;
  try {
    const output=await db.exec(sql);
    result.checks.push({id:`displayed_sql_block_${index+1}`,passed:true,sql,row_counts:output.map(r=>r.rows.length)});
  }catch(error){result.checks.push({id:`displayed_sql_block_${index+1}`,passed:false,sql,error:error.message});}
}
try {
  const output=await db.exec(await fs.readFile(path.join(project,'queries.sql'),'utf8'));
  result.checks.push({id:'exact_queries_sql_file',passed:true,result_set_count:output.length});
}catch(error){result.checks.push({id:'exact_queries_sql_file',passed:false,error:error.message});}
try {
  await db.exec('BEGIN');
  try {await db.exec('SELECT 1/0');result.checks.push({id:'division_by_zero',passed:false});}
  catch(error){result.checks.push({id:'division_by_zero',passed:error.code==='22012',code:error.code});}
  try {await db.exec('SELECT 1');result.checks.push({id:'aborted_transaction_blocks_next_query',passed:false});}
  catch(error){result.checks.push({id:'aborted_transaction_blocks_next_query',passed:error.code==='25P02',code:error.code});}
}finally{await db.exec('ROLLBACK');}
result.checks.push({id:'same_session_rollback_recovers',passed:(await db.query('SELECT 1 AS n')).rows[0].n===1});
const exercise=blocks.find(block=>block.includes('exercise-out-of-bounds'));
try {
  if(!exercise)throw new Error('Displayed exercise block missing');
  await db.exec(exercise);
  result.checks.push({id:'displayed_invalid_frame_exercise',passed:false});
}catch(error){result.checks.push({id:'displayed_invalid_frame_exercise',passed:/PTS exceeds clip/.test(error.message),error:error.message});}
finally{await db.exec('ROLLBACK');}
result.checks.push({id:'exercise_rollback_leaves_zero_rows',passed:(await db.query("SELECT count(*)::int AS n FROM recipe_pilot.frame_sample WHERE id='exercise-out-of-bounds'")).rows[0].n===0});
await db.close();
await fs.writeFile(path.join(folder,'learning_review_results.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify({checks:result.checks.length,passed:result.checks.filter(check=>check.passed).length,failed:result.checks.filter(check=>!check.passed)},null,2));
if(result.checks.some(check=>!check.passed))process.exitCode=1;
