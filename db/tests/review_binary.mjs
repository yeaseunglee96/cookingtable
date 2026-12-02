import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { PGlite } from '../node_modules/@electric-sql/pglite/dist/index.js';

const folder=path.dirname(fileURLToPath(import.meta.url));
const project=path.dirname(folder);
const schema=await fs.readFile(path.join(project,'schema.sql'),'utf8');
const db=new PGlite();
const result={schema_sha256:createHash('sha256').update(schema).digest('hex'),
  scope:'Binary review decisions and exact-version training adoption; synthetic in-memory fixtures',
  checked_at_utc:new Date().toISOString(),checks:[],
  limitations:['Reviewer identity must be supplied by an authenticated human-review endpoint; a free-text ID alone does not prove human identity.',
    'Previously exported files are immutable historical artifacts; downstream withdrawal after a later rejection is not implemented.']};
const decision=(id,value,at='2026-10-12T00:00:00Z',annotation='p-add',set='proposal-fixture')=>
  `INSERT INTO review_decision(id,annotation_id,set_id,video_id,reviewer_id,decision,created_at)
   VALUES('${id}','${annotation}','${set}','fixture-video','fixture-reviewer','${value}','${at}');`;
const exportSql=`INSERT INTO training_export VALUES('binary-export','proposal-fixture','fixture-video','draft-v1','p-add',20,'next_action','fixture://binary-export',repeat('7',64),'2026-10-12T00:01:00Z');`;
async function check(id,setup,sql,expected,errorPattern) {
  await db.exec('BEGIN');
  let error=null,setupComplete=false,rows=null;
  try {if(setup)await db.exec(setup);setupComplete=true;rows=(await db.exec(sql)).flatMap(r=>r.rows);}
  catch(e){error={message:e.message,code:e.code};}
  finally{await db.exec('ROLLBACK');}
  const passed=setupComplete&&(expected==='accept'?error===null:!!error&&new RegExp(errorPattern??'.').test(error.message));
  result.checks.push({id,expected,passed,error,rows});
  console.log(`${passed?'PASS':'FAIL'} ${id}`);
}
try {
  await db.exec(schema);
  await db.exec(await fs.readFile(path.join(project,'seed_example.sql'),'utf8'));
  await db.exec('SET search_path=recipe_pilot,public');
  await check('accept_without_manual_reason_or_timing','',decision('minimal-accept','accept')+
    "SELECT reason,active_seconds FROM review_decision WHERE id='minimal-accept';",'accept');
  await check('reject_without_manual_reason','',decision('minimal-reject','reject'),'accept');
  await check('revise_not_a_human_action','',decision('forbidden-revise','revise'),'reject','check constraint');
  await check('unreviewed_proposal_export_blocked','',exportSql,'reject','explicit accept');
  await check('rejected_proposal_export_blocked',decision('reject','reject'),exportSql,'reject','explicit accept');
  await check('accepted_proposal_exports_without_manual_label_copy',decision('accept','accept'),exportSql,'accept');
  await check('acceptance_of_another_version_does_not_transfer',decision('accept-other','accept',undefined,'c-add','correction-fixture'),exportSql,'reject','explicit accept');
  await check('latest_rejection_blocks_new_export',decision('accept','accept')+decision('reject','reject','2026-10-12T00:00:01Z'),exportSql,'reject','explicit accept');
  await check('latest_acceptance_permits_export',decision('reject','reject')+decision('accept','accept','2026-10-12T00:00:01Z'),exportSql,'accept');
  await check('sealed_label_cannot_be_manually_edited','',"UPDATE annotation SET start_estimate_s=22 WHERE id='p-add';",'reject','append-only');
  await check('unsealed_proposal_cannot_be_reviewed',`
    INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,parent_set_id,creator_id)
    VALUES('pending','fixture-video','draft-v1','review_correction','proposal-fixture','fixture-system');
    INSERT INTO annotation_fact VALUES('pending','pending-fact','fixture-video');
    INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,track,subject_id,observation_status,unknown_reason,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary)
    VALUES('pending-label','pending','pending-fact','fixture-video','draft-v1','event','pan','unknown','not_sampled',20,20,20,24,24,24,'unassessed','Synthetic pending proposal');
  `,decision('accept-pending','accept',undefined,'pending-label','pending'),'reject','sealed proposal');
  result.passed=result.checks.filter(c=>c.passed).length;
  result.failed=result.checks.length-result.passed;
  if(result.failed)process.exitCode=1;
} finally {
  await db.close();
  await fs.writeFile(path.join(folder,'binary_review_results.json'),JSON.stringify(result,null,2)+'\n');
}
