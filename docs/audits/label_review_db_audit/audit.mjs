// Inspect the current schema without changing it or any persistent database.
// All inserted labels, actors and observations below are synthetic fixtures.
import { PGlite } from '../../../db/prototypes/recipe_schema_v1/node_modules/@electric-sql/pglite/dist/index.js';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';

const folder = path.dirname(fileURLToPath(import.meta.url));
const project = path.join(folder, '../../../db/prototypes/recipe_schema_v1');
const schema = await fs.readFile(path.join(project, 'schema.sql'), 'utf8');
const seed = await fs.readFile(path.join(project, 'seed_example.sql'), 'utf8');
const db = new PGlite();
const result = {
  audited_at_utc: new Date().toISOString(),
  scope: 'LLM issue detection, reobservation, correction lineage and training adoption',
  environment: 'Fresh in-memory PGlite; synthetic data only',
  schema_sha256: createHash('sha256').update(schema).digest('hex'),
  seed_sha256: createHash('sha256').update(seed).digest('hex'),
  schema_changed: false,
  new_model_calls: 0,
  probes: [],
  limitations: ['Not a production PostgreSQL, privilege, concurrency or video-quality test.'],
};

async function probe(id, sql, expectedAcceptance, interpretation, inspectSql) {
  await db.exec('BEGIN');
  let accepted = false;
  let error = null;
  let details = null;
  try {
    await db.exec(sql);
    accepted = true;
    if (inspectSql) details = (await db.query(inspectSql)).rows;
  } catch (e) {
    error = { code: e.code, message: e.message };
  } finally {
    await db.exec('ROLLBACK');
  }
  const reproduced = accepted === expectedAcceptance;
  result.probes.push({ id, accepted, expectedAcceptance, reproduced, interpretation, error, details });
  if (!reproduced) process.exitCode = 1;
  console.log(JSON.stringify({ id, accepted, reproduced, error, details }));
}

try {
  await db.exec(schema);
  await db.exec(seed);
  await db.exec('SET search_path=recipe_pilot,public');
  result.tables = (await db.query("SELECT table_name FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE' ORDER BY table_name")).rows.map(x => x.table_name);

  await probe('reobservation_run_and_evidence_supported', `
    INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,parent_run_id,producer,model_id,config_snapshot,started_at,completed_at,elapsed_ms,selected_frame_count,vlm_calls,input_tokens,output_tokens)
    VALUES('reobserve','fixture-video','draft-v1','S3','fixture-run','synthetic_vlm','fixture-model','{"question":"Verify transfer between 20 and 24 seconds"}','2026-10-12T00:00:00Z','2026-10-12T00:00:01Z',1000,1,1,100,20);
    INSERT INTO selected_sample VALUES('reobserve','f23','fixture-video','review_request');
    INSERT INTO model_response VALUES('reobserve-response','reobserve','fixture-video','{"fixture":true}');
    INSERT INTO observation(id,video_id,vocabulary_id,source_kind,run_id,description_ko,evidence_kind,from_s,to_s)
    VALUES('reobserved-add','fixture-video','draft-v1','model','reobserve','Synthetic reobservation','direct_visible',22,24);
    INSERT INTO observation_sample VALUES('reobserved-add','f23','fixture-video',NULL);
    INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,parent_set_id,creator_id)
    VALUES('reobserve-proposal','fixture-video','draft-v1','proposal','proposal-fixture','synthetic_vlm');
    INSERT INTO annotation_fact VALUES('reobserve-proposal','add-fact','fixture-video');
    INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id,supersedes_annotation_id)
    VALUES('reobserve-add','reobserve-proposal','add-fact','fixture-video','draft-v1','ingredient_addition','event','pan-1','observed',22,22,23,23,24,24,'unassessed','Synthetic revised proposal','reobserve','p-add');
    INSERT INTO annotation_evidence VALUES('reobserve-add','reobserved-add','fixture-video','draft-v1');
    UPDATE pipeline_run SET sealed=true WHERE id='reobserve';
    UPDATE annotation_set SET sealed=true WHERE id='reobserve-proposal';
  `, true, 'Parent runs, review_request samples, model outputs and versioned revised proposals can already be recorded.');

  await probe('dedicated_llm_audit_stage_rejected', `
    INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,parent_run_id,producer,config_snapshot,started_at,completed_at,elapsed_ms)
    VALUES('audit-run','fixture-video','draft-v1','llm_audit','fixture-run','synthetic_llm','{}','2026-10-12T00:00:00Z','2026-10-12T00:00:01Z',1000);
  `, false, 'There is no dedicated audit stage; S4 or recipe_compare could hold a generic run but do not define finding/request lineage.');

  await probe('review_decision_requires_existing_annotation', `
    INSERT INTO review_decision VALUES('missing-issue','missing-annotation','proposal-fixture','fixture-video','synthetic_llm','reject','Expected transfer is missing',0,'2026-10-12T00:00:00Z');
  `, false, 'A missing event without an annotation cannot be represented by review_decision. Recipe assessments cover only recipe-linked steps.');

  await probe('machine_only_correction_export_blocked_without_acceptance', `
    INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,parent_run_id,producer,config_snapshot,started_at,completed_at,elapsed_ms)
    VALUES('machine-correction-run','fixture-video','draft-v1','S4','fixture-run','synthetic_llm','{}','2026-10-12T00:00:00Z','2026-10-12T00:00:01Z',1000);
    INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,parent_set_id,creator_id)
    VALUES('machine-correction','fixture-video','draft-v1','review_correction','proposal-fixture','synthetic_llm');
    INSERT INTO annotation_fact VALUES('machine-correction','add-fact','fixture-video');
    INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id,supersedes_annotation_id)
    VALUES('machine-add','machine-correction','add-fact','fixture-video','draft-v1','ingredient_addition','event','pan-1','observed',22,22,23,23,24,24,'unassessed','Synthetic model correction only','machine-correction-run','p-add');
    INSERT INTO annotation_evidence VALUES('machine-add','model-add','fixture-video','draft-v1');
    UPDATE pipeline_run SET sealed=true WHERE id='machine-correction-run';
    UPDATE annotation_set SET sealed=true WHERE id='machine-correction';
    INSERT INTO training_export VALUES('machine-export','machine-correction','fixture-video','draft-v1','machine-add',20,'next_action','fixture://unreviewed-machine-export',repeat('9',64),'2026-10-12T00:00:01Z');
  `, false, 'An unaccepted model correction is blocked by the exact-version binary review gate. Authenticated human identity remains an application responsibility.', `
    SELECT s.creator_id,s.reviewed_full_video,
      (SELECT count(*)::int FROM review_decision d WHERE d.set_id=s.id) AS review_decisions,
      (SELECT count(*)::int FROM coverage_interval c WHERE c.set_id=s.id) AS coverage_intervals,
      (SELECT count(*)::int FROM annotation_evidence e JOIN observation o ON o.id=e.observation_id WHERE e.annotation_id='machine-add' AND o.source_kind='human') AS human_evidence,
      (SELECT count(*)::int FROM training_export t WHERE t.set_id=s.id) AS exports
    FROM annotation_set s WHERE s.id='machine-correction';
  `);

  await probe('raw_proposal_training_export_rejected', `
    INSERT INTO training_export VALUES('raw-export','proposal-fixture','fixture-video','draft-v1','p-add',20,'next_action','fixture://raw-export',repeat('8',64),'2026-10-12T00:00:01Z');
  `, false, 'The export gate blocks raw proposals; the problem is specifically the unverified correction ownership.');

  await probe('llm_review_accept_has_no_typed_actor_gate', `
    INSERT INTO review_decision VALUES('llm-accept','p-add','proposal-fixture','fixture-video','synthetic_llm','accept','Synthetic automated acceptance',0,'2026-10-12T00:00:00Z');
  `, true, 'reviewer_id is free text; a model review and authorized human adoption are not structurally distinguished.');

  await probe('contradictory_recipe_assessments_have_no_revision_lineage', `
    INSERT INTO recipe_step_assessment VALUES('conflicting-mix','recipe-fixture-v1','mix','draft-v1','proposal-fixture','fixture-video',25,85,'expected','performed','meets','aligned',false,NULL,'Synthetic conflicting judgement of the same window');
  `, true, 'Both meets and violates can be recorded for the same set/step/window without run, supersedes or active-result lineage.', `
    SELECT id,compliance_status,reason_code FROM recipe_step_assessment
    WHERE set_id='proposal-fixture' AND step_id='mix' ORDER BY id;
  `);

  result.gaps = [
    'No normalized audit finding with suspected/confirmed/refuted/unresolved lifecycle or targets for missing annotations.',
    'No reobservation request linking a finding, interval, question, evidence inputs and the resulting run.',
    'Object preconditions/effects and observation state-transition links are not structured; recipe relations express order/parallel allowance only.',
    'No explicit loop root, total budget, reserve, stop reason or membership for all LLM/VLM runs; per-run costs exist.',
    'Export requires explicit acceptance, but human identity authentication remains an application responsibility; recipe assessment revisions lack producing-run lineage.',
  ];
  result.verdict = 'Foundation available; complete trustworthy LLM review loop not yet supported.';
  result.all_probes_reproduced = result.probes.every(p => p.reproduced);
} finally {
  await db.close();
  await fs.writeFile(path.join(folder, 'result.json'), JSON.stringify(result, null, 2) + '\n');
}
