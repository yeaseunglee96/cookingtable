import { readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PGlite } from '@electric-sql/pglite';
const root = dirname(fileURLToPath(import.meta.url));
const db = new PGlite();
const rows = async sql => (await db.query(sql)).rows;
try {
  await db.exec(await readFile(join(root, 'schema.sql'), 'utf8'));
  await db.exec(await readFile(join(root, 'seed_example.sql'), 'utf8'));
  const result = {
    schema_version: '1.1.0-draft', export_kind: 'offline_annotation_exchange', fixture_only: true,
    vocabulary: (await rows("SELECT id,version,approval_state FROM recipe_pilot.vocabulary_version WHERE id='draft-v1'"))[0],
    video: (await rows("SELECT id,uri,sha256,duration_s::float8,source_offset_s::float8,width_px,height_px,recipe_version_id,dataset_split FROM recipe_pilot.video WHERE id='fixture-video'"))[0],
    annotation_sets: await rows('SELECT id,kind,parent_set_id,sealed,reviewed_full_video,active_seconds::float8 FROM recipe_pilot.annotation_set WHERE sealed ORDER BY id'),
    samples: await rows('SELECT id,uri,pts_s::float8 AS clip_time_s,native_pts::text,time_base_num,time_base_den FROM recipe_pilot.frame_sample ORDER BY pts_s'),
    observations: await rows(`SELECT o.id,o.source_kind,o.evidence_kind,o.from_s::float8,o.to_s::float8,o.description_ko AS description,
      COALESCE((SELECT json_agg(os.sample_id ORDER BY os.sample_id) FROM recipe_pilot.observation_sample os WHERE os.observation_id=o.id),'[]'::json) AS sample_ids
      FROM recipe_pilot.observation o ORDER BY o.id`),
    annotations: await rows(`SELECT a.id,a.set_id,a.fact_id,a.term_code,a.track,a.observation_status,a.unknown_reason,a.subject_id,
      json_build_object('lo_s',a.start_lo_s::float8,'estimate_s',a.start_estimate_s::float8,'hi_s',a.start_hi_s::float8,'truncated',a.start_truncated) AS start,
      json_build_object('lo_s',a.end_lo_s::float8,'estimate_s',a.end_estimate_s::float8,'hi_s',a.end_hi_s::float8,'truncated',a.end_truncated) AS end,
      a.confidence,a.reason_summary,COALESCE((SELECT json_agg(e.observation_id ORDER BY e.observation_id) FROM recipe_pilot.annotation_evidence e WHERE e.annotation_id=a.id),'[]'::json) AS evidence_observation_ids,
      a.run_id,a.supersedes_annotation_id FROM recipe_pilot.annotation a ORDER BY a.id`),
    alignments: await rows('SELECT id,set_id,recipe_version_id,step_id,annotation_id,occurrence_no,match_status FROM recipe_pilot.recipe_step_alignment ORDER BY id'),
    assessments: await rows('SELECT id,set_id,recipe_version_id,step_id,applicability,performance_status,compliance_status,reason_code,reason,reviewer_confirmed FROM recipe_pilot.recipe_step_assessment ORDER BY id'),
    review_decisions: await rows('SELECT id,annotation_id,set_id,reviewer_id,decision,created_at FROM recipe_pilot.review_decision ORDER BY created_at,id'),
    training_examples: await rows(`SELECT t.id,t.set_id,t.target_annotation_id,t.label_target,t.input_cutoff_s::float8,
      COALESCE((SELECT json_agg(i.sample_id ORDER BY i.sample_id) FROM recipe_pilot.training_input_sample i WHERE i.export_id=t.id),'[]'::json) AS input_sample_ids
      FROM recipe_pilot.training_export t ORDER BY t.id`),
  };
  await writeFile(join(root, 'export.example.json'), JSON.stringify(result, null, 2) + '\n');
  process.stdout.write('Exported synthetic normalized fixture; not measured company labels.\n');
} catch (error) {
  process.stderr.write(JSON.stringify({message:error.message,code:error.code})+'\n'); process.exitCode=1;
} finally { await db.close(); }
