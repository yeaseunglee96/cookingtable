import {PGlite} from '../node_modules/@electric-sql/pglite/dist/index.js';
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const folder = path.dirname(fileURLToPath(import.meta.url));
const project = path.dirname(folder);
const db = new PGlite();
const schema = await fs.readFile(path.join(project,'schema.sql'),'utf8');
const fixture = await fs.readFile(path.join(folder,'fixtures.sql'),'utf8');
const seed = await fs.readFile(path.join(project,'seed_example.sql'),'utf8');
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
const result = {started_at_utc:new Date().toISOString(),engine:'PGlite in-memory',
  schema_sha256:hash(schema),seed_sha256:hash(seed),fixture_sha256:hash(fixture),
  environment:(await db.query('SELECT version()')).rows[0],
  checks:[],limitations:['Not a server PostgreSQL deployment, concurrency, privilege, backup or migration test']};
const video = `INSERT INTO recipe_pilot.video(id,uri,sha256,duration_s,width_px,height_px,dataset_split,is_fixture)
 VALUES('test-video','synthetic://video','${'a'.repeat(64)}',60,1280,720,'development',true)`;

async function probe({id,setup='',sql,expected='accept',messagePattern,expectedCode}) {
  let caught = null;
  let setupComplete=false;
  try {
    await db.exec('BEGIN');
    if (setup) await db.exec(setup);
    setupComplete=true;
    await db.exec(sql);
  } catch (error) {caught={message:error.message,code:error.code,constraint:error.constraint ?? null};}
  finally {await db.exec('ROLLBACK');}
  const passed = expected === 'accept' ? caught === null : caught !== null &&
    setupComplete && (!messagePattern || new RegExp(messagePattern,'i').test(caught.message)) &&
    (!expectedCode || caught.code === expectedCode);
  result.checks.push({id,expected,passed,setupComplete,error:caught});
  console.log(`${passed?'PASS':'FAIL'} ${id}${caught?`: ${caught.message}`:''}`);
}

try {
  await db.exec(schema);
  result.checks.push({id:'exact_ddl_application',expected:'accept',passed:true});
  result.table_count=(await db.query("SELECT count(*)::int AS n FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE'")).rows[0].n;
  await probe({id:'qualified_insert_without_session_search_path',setup:video,
    sql:`INSERT INTO recipe_pilot.frame_sample(id,video_id,pts_s,uri,output_width_px,output_height_px,resize_method,color_space)
      VALUES('test-frame','test-video',10,'synthetic://frame',320,180,'bilinear','BGR')`});
  await db.exec('SET search_path=recipe_pilot,public');
  await probe({id:'same_valid_insert_with_session_search_path',setup:video,
    sql:`INSERT INTO recipe_pilot.frame_sample(id,video_id,pts_s,uri,output_width_px,output_height_px,resize_method,color_space)
      VALUES('test-frame','test-video',10,'synthetic://frame',320,180,'bilinear','BGR')`});
  const cases = [
    {id:'cross_video_evidence',sql:`INSERT INTO annotation_evidence VALUES('test-annotation','other-observation','test-video','test-vocab')`,expectedCode:'23503'},
    {id:'roi_of_wrong_frame_same_video',sql:`INSERT INTO observation(id,video_id,vocabulary_id,source_kind,observer_id,description_ko,evidence_kind,from_s,to_s)
       VALUES('roi-observation','test-video','test-vocab','human','review-fixture','ROI test','direct_visible',20,20);
       INSERT INTO observation_sample VALUES('roi-observation','frame-20','test-video','roi-10')`,messagePattern:'roi|frame|foreign key'},
    {id:'unknown_temperature_populated',sql:`INSERT INTO observation(id,video_id,vocabulary_id,source_kind,observer_id,description_ko,evidence_kind,from_s,to_s,temperature_c,attribute_basis)
       VALUES('unknown-temp','test-video','test-vocab','human','review-fixture','Unknown temperature','direct_visible',10,10,180,'unknown')`,expectedCode:'23514'},
    {id:'impossible_roi_bounds',sql:`INSERT INTO sample_roi VALUES('bad-roi','frame-10','test-video',1200,0,200,100,'synthetic://bad')`,messagePattern:'ROI exceeds'},
    {id:'negative_roi_origin',sql:`INSERT INTO sample_roi VALUES('negative-roi','frame-10','test-video',-1,0,200,100,'synthetic://negative')`,expectedCode:'23514'},
    {id:'sample_outside_clip',sql:`INSERT INTO frame_sample VALUES('bad-frame','test-video',61,null,'synthetic://bad',null,320,180,'bilinear','BGR')`,messagePattern:'PTS exceeds'},
    {id:'partial_native_pts_metadata',sql:`INSERT INTO frame_sample(id,video_id,pts_s,uri,output_width_px,output_height_px,resize_method,color_space,native_pts,time_base_num,time_base_den)
       VALUES('partial-pts','test-video',10,'synthetic://pts',320,180,'bilinear','BGR',900000,NULL,NULL)`,expectedCode:'23514'},
    {id:'partial_native_pts_denominator',sql:`INSERT INTO frame_sample(id,video_id,pts_s,uri,output_width_px,output_height_px,resize_method,color_space,native_pts,time_base_num,time_base_den)
       VALUES('partial-pts','test-video',10,'synthetic://pts',320,180,'bilinear','BGR',900000,1,NULL)`,expectedCode:'23514'},
    {id:'nonfinite_video_duration',sql:`INSERT INTO video(id,uri,sha256,duration_s,width_px,height_px,dataset_split,is_fixture)
       VALUES('nan-video','synthetic://nan',repeat('e',64),'NaN',1280,720,'development',true)`,messagePattern:'check|finite|NaN'},
    {id:'backwards_observation_time',sql:`INSERT INTO observation(id,video_id,vocabulary_id,source_kind,observer_id,description_ko,evidence_kind,from_s,to_s)
       VALUES('bad-time','test-video','test-vocab','human','review-fixture','Backwards','direct_visible',20,10)`,expectedCode:'23514'},
    {id:'run_overwrite',sql:`UPDATE pipeline_run SET model_version='new' WHERE id='test-run'`,messagePattern:'append-only|sealing|sealed'},
    {id:'sealed_run_late_input_sample',sql:`UPDATE pipeline_run SET sealed=true WHERE id='test-run';
       INSERT INTO selected_sample VALUES('test-run','frame-10','test-video','sparse_grid')`,messagePattern:'sealed'},
    {id:'parent_video_duration_mutation',sql:`UPDATE video SET duration_s=5 WHERE id='test-video'`,messagePattern:'append-only'},
    {id:'same_fact_second_track_annotation',sql:`INSERT INTO annotation SELECT 'duplicate',set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
       unknown_reason,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,start_truncated,end_truncated,confidence,reason_summary,run_id,supersedes_annotation_id
       FROM annotation WHERE id='test-annotation'`,expectedCode:'23505'},
    {id:'duplicate_semantic_fact_new_identity',sql:`INSERT INTO annotation_fact VALUES('test-set','duplicate-fact','test-video');
       INSERT INTO annotation SELECT 'duplicate','test-set','duplicate-fact',video_id,vocabulary_id,term_code,track,subject_id,observation_status,
       unknown_reason,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,start_truncated,end_truncated,confidence,reason_summary,run_id,supersedes_annotation_id
       FROM annotation WHERE id='test-annotation'`,messagePattern:'duplicate|fact|unique'},
    {id:'wrong_vocabulary_term',sql:`INSERT INTO annotation_fact VALUES('test-set','bad-vocab-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
       VALUES('bad-vocab','test-set','bad-vocab-fact','test-video','test-vocab','undefined_tag','segment','pan','observed',
         30,30,30,40,40,40,'unassessed','Wrong tag','test-run')`,expectedCode:'23503'},
    {id:'wrong_vocabulary_version',sql:`INSERT INTO vocabulary_version VALUES('other-vocab','2','draft',NULL,false);
       INSERT INTO vocabulary_term(vocabulary_id,code,kind,label_ko,label_en,definition,include_rule,exclude_rule,boundary_rule)
       VALUES('other-vocab','stir_mix','action','mix','mix','visible','visible','none','first contact');
       INSERT INTO vocabulary_track VALUES('other-vocab','stir_mix','segment');
       UPDATE vocabulary_version SET sealed=true WHERE id='other-vocab';
       INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,producer,config_snapshot,started_at,completed_at,elapsed_ms)
       VALUES('other-run','test-video','other-vocab','S4','review-fixture','{}','2026-10-11T03:00:00Z','2026-10-11T03:00:01Z',1000);
       INSERT INTO annotation_fact VALUES('test-set','bad-version-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
       VALUES('bad-version','test-set','bad-version-fact','test-video','other-vocab','stir_mix','segment','pan','observed',
         30,30,30,40,40,40,'unassessed','Wrong version','other-run')`,expectedCode:'23503',messagePattern:'annotation_set_id_video_id_vocabulary_id_fkey'},
    {id:'boundary_estimate_outside_uncertainty',sql:`INSERT INTO annotation_fact VALUES('test-set','bad-boundary-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
       VALUES('bad-boundary','test-set','bad-boundary-fact','test-video','test-vocab','stir_mix','segment','pan','observed',
         30,35,31,40,40,40,'unassessed','Estimate outside bracket','test-run')`,expectedCode:'23514'},
    {id:'annotation_end_before_start',sql:`INSERT INTO annotation_fact VALUES('test-set','reversed-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
       VALUES('reversed','test-set','reversed-fact','test-video','test-vocab','stir_mix','segment','pan','observed',
         30,30,30,20,20,20,'unassessed','Reversed action interval','test-run')`,expectedCode:'23514'},
    {id:'internal_boundary_marked_as_truncated',sql:`INSERT INTO annotation_fact VALUES('test-set','fake-truncated-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,start_truncated,confidence,reason_summary,run_id)
       VALUES('fake-truncated','test-set','fake-truncated-fact','test-video','test-vocab','stir_mix','segment','pan','observed',
         30,30,30,40,40,40,true,'unassessed','Internal boundary is not a clip edge','test-run')`,messagePattern:'truncat|clip edge|check'},
    {id:'observed_set_sealed_without_evidence',sql:`INSERT INTO annotation_fact VALUES('test-set','unsupported-fact','test-video');
       INSERT INTO annotation SELECT 'unsupported','test-set','unsupported-fact',video_id,vocabulary_id,term_code,track,subject_id,observation_status,
       unknown_reason,30,30,30,40,40,40,start_truncated,end_truncated,confidence,reason_summary,run_id,supersedes_annotation_id
       FROM annotation WHERE id='test-annotation'; UPDATE pipeline_run SET sealed=true WHERE id='test-run';
       UPDATE annotation_set SET sealed=true WHERE id='test-set'`,messagePattern:'require frame evidence'},
    {id:'frozen_set_child_append',sql:`UPDATE pipeline_run SET sealed=true WHERE id='test-run';
       UPDATE annotation_set SET sealed=true WHERE id='test-set';
       INSERT INTO annotation_fact VALUES('test-set','late-fact','test-video')`,messagePattern:'sealed'},
    {id:'independent_gt_with_parent_correction',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,parent_set_id,creator_id,reviewed_full_video)
       VALUES('fake-gt','test-video','test-vocab','independent_human','test-set','review-fixture',true)`,expectedCode:'23514'},
    {id:'human_reference_model_annotation',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
       VALUES('fake-gt','test-video','test-vocab','independent_human','review-fixture',true);
       INSERT INTO annotation_fact VALUES('fake-gt','gt-fact','test-video');
       INSERT INTO annotation SELECT 'fake-gt-annotation','fake-gt','gt-fact',video_id,vocabulary_id,term_code,track,subject_id,observation_status,
       unknown_reason,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,start_truncated,end_truncated,confidence,reason_summary,run_id,supersedes_annotation_id
       FROM annotation WHERE id='test-annotation';
       INSERT INTO annotation_evidence VALUES('fake-gt-annotation','test-observation','test-video','test-vocab');
       UPDATE pipeline_run SET sealed=true WHERE id='test-run';
       UPDATE annotation_set SET sealed=true WHERE id='fake-gt'`,messagePattern:'Independent references cannot use machine'},
    {id:'independent_gt_hidden_supersedes_lineage',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
       VALUES('fake-gt','test-video','test-vocab','independent_human','review-fixture',true);
       INSERT INTO annotation_fact VALUES('fake-gt','gt-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,supersedes_annotation_id)
       VALUES('fake-gt-annotation','fake-gt','gt-fact','test-video','test-vocab','stir_mix','segment','pan','observed',
         10,10,10,20,20,20,'unassessed','Human correction disguised as reference','test-annotation');
       INSERT INTO annotation_evidence VALUES('fake-gt-annotation','test-observation','test-video','test-vocab');
       UPDATE annotation_set SET sealed=true WHERE id='fake-gt'`,messagePattern:'independent|supersed|lineage|reference'},
    {id:'independent_gt_reuses_another_observer',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
       VALUES('copied-gt','test-video','test-vocab','independent_human','different-human-B',true);
       INSERT INTO annotation_fact VALUES('copied-gt','copied-fact','test-video');
       INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
         start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary)
       VALUES('copied-annotation','copied-gt','copied-fact','test-video','test-vocab','stir_mix','segment','pan','observed',
         10,10,10,20,20,20,'unassessed','Observer A copied into B reference');
       INSERT INTO annotation_evidence VALUES('copied-annotation','test-observation','test-video','test-vocab');
       UPDATE annotation_set SET sealed=true WHERE id='copied-gt'`,messagePattern:'observer|creator|independent|own'},
  ];
  for (const item of cases) await probe({setup:fixture,expected:'reject',...item});
  await probe({id:'valid_original_pixel_roi_touching_bounds',setup:fixture,expected:'accept',
    sql:`INSERT INTO sample_roi VALUES('valid-roi','frame-10','test-video',0,0,1280,720,'synthetic://full-roi')`});
  await probe({id:'valid_overlapping_boundary_uncertainty',setup:fixture,expected:'accept',
    sql:`INSERT INTO annotation_fact VALUES('test-set','overlap-uncertainty','test-video');
      INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
        start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
      VALUES('overlap-uncertainty','test-set','overlap-uncertainty','test-video','test-vocab','stir_mix','segment','pan','observed',
        30,32,35,33,36,40,'unassessed','Correlated uncertain boundaries','test-run')`});
  await db.exec(seed);
  result.checks.push({id:'exact_seed_application',expected:'accept',passed:true});
  const seedCases = [
    {id:'sparse_coverage_cannot_prove_recipe_absence',sql:`INSERT INTO recipe_step_assessment VALUES
      ('bad-absence','recipe-fixture-v1','remove','draft-v1','proposal-fixture','fixture-video',0,240,
       'expected','not_performed','violates','confirmed_absence',true,'review-fixture','Synthetic sparse absence')`,messagePattern:'continuous visible coverage'},
    {id:'conditional_unknown_cannot_prove_recipe_absence',sql:`INSERT INTO recipe_step_assessment VALUES
      ('bad-condition','recipe-fixture-v1','extra_add','draft-v1','human-fixture','fixture-video',0,240,
       'unknown','not_performed','violates','confirmed_absence',true,'review-fixture','Unknown condition')`,expectedCode:'23514'},
    {id:'observed_alignment_contradicts_recipe_absence',sql:`INSERT INTO recipe_step_alignment VALUES
      ('human-align','recipe-fixture-v1','add','draft-v1','human-fixture','fixture-video','h-add',1,'confirmed','Synthetic confirmed');
      INSERT INTO recipe_step_assessment VALUES
      ('bad-contradiction','recipe-fixture-v1','add','draft-v1','human-fixture','fixture-video',0,240,
       'expected','not_performed','violates','confirmed_absence',true,'review-fixture','Contradicts aligned observation')`,messagePattern:'conflicts with aligned'},
    {id:'same_fact_assigned_to_two_occurrences',sql:`INSERT INTO recipe_step_alignment VALUES
      ('bad-repeat','recipe-fixture-v1','add','draft-v1','proposal-fixture','fixture-video','p-add',2,'confirmed','Same fact, second occurrence')`,messagePattern:'occurrence|fact|repeat'},
    {id:'same_fact_second_track_assigned_to_two_occurrences',sql:`INSERT INTO recipe_step_alignment VALUES
      ('bad-repeat-track','recipe-fixture-v1','add','draft-v1','proposal-fixture','fixture-video','p-add-segment',2,'confirmed','Same fact, other track')`,messagePattern:'occurrence|fact|repeat'},
    {id:'wrong_action_tag_recipe_alignment',sql:`INSERT INTO recipe_step_alignment VALUES
      ('wrong-tag-align','recipe-fixture-v1','remove','draft-v1','proposal-fixture','fixture-video','p-add',1,'confirmed','Addition is not removal')`,messagePattern:'term|action|match'},
    {id:'known_performance_without_observed_alignment',sql:`INSERT INTO recipe_step_assessment VALUES
      ('bad-performed','recipe-fixture-v1','remove','draft-v1','proposal-fixture','fixture-video',0,240,
       'expected','performed','meets','aligned',false,NULL,'No alignment exists')`,messagePattern:'needs observed alignment'},
    {id:'corrected_set_cannot_be_evaluation_reference',sql:`INSERT INTO evaluation_result VALUES
      ('bad-eval','proposal-fixture','correction-fixture','fixture-video','draft-v1','final_boundary','fixture-protocol-1',5,
       'one-to-one',1,1,1,0,3,'2026-10-11T00:01:00Z')`,messagePattern:'independent full-video reference'},
    {id:'zero_matches_with_invented_mae',sql:`INSERT INTO evaluation_result VALUES
      ('bad-mae','proposal-fixture','human-fixture','fixture-video','draft-v1','final_boundary','fixture-protocol-1',5,
       'one-to-one',0,1,1,0,3,'2026-10-11T00:01:00Z')`,expectedCode:'23514'},
    {id:'matched_error_exceeds_tolerance',sql:`INSERT INTO evaluation_result VALUES
      ('bad-large-mae','proposal-fixture','human-fixture','fixture-video','draft-v1','final_boundary','fixture-protocol-1',5,
       'one-to-one',1,1,1,100,3,'2026-10-11T00:01:00Z')`,expectedCode:'23514'},
    {id:'future_frame_training_leak',sql:`INSERT INTO training_input_sample VALUES('export-fixture','f23','fixture-video')`,messagePattern:'future information leakage'},
    {id:'cutoff_after_earliest_target_start',sql:`INSERT INTO training_export VALUES
      ('bad-cutoff','human-fixture','fixture-video','draft-v1','h-add',23,'next_action','synthetic://bad',repeat('e',64),'2026-10-11T00:02:00Z')`,messagePattern:'earliest possible action start|cutoff must precede'},
    {id:'cutoff_at_action_start_is_not_before_action',sql:`INSERT INTO training_export VALUES
      ('same-cutoff','human-fixture','fixture-video','draft-v1','h-add',22,'next_action','synthetic://same',repeat('e',64),'2026-10-11T00:02:00Z')`,messagePattern:'cutoff must precede'},
    {id:'unknown_label_is_not_next_action_target',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
      VALUES('unknown-gt','fixture-video','draft-v1','independent_human','fixture-human-A',true);
      INSERT INTO annotation_fact VALUES('unknown-gt','unknown-fact','fixture-video');
      INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,track,subject_id,observation_status,unknown_reason,
        start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary)
      VALUES('unknown-target','unknown-gt','unknown-fact','fixture-video','draft-v1','event','pan','unknown','not_sampled',
        100,100,100,110,110,110,'unassessed','Synthetic unknown interval');
      UPDATE annotation_set SET sealed=true WHERE id='unknown-gt';
      INSERT INTO review_decision(id,annotation_id,set_id,video_id,reviewer_id,decision)
      VALUES('accept-unknown','unknown-target','unknown-gt','fixture-video','fixture-human-A','accept');
      INSERT INTO training_export VALUES('unknown-export','unknown-gt','fixture-video','draft-v1','unknown-target',90,
        'next_action','synthetic://unknown',repeat('e',64),'2026-10-11T00:02:00Z')`,messagePattern:'observed action|known action|next.action.*target|unknown'},
    {id:'sealed_reference_late_evidence_sample',sql:`INSERT INTO observation_sample VALUES('human-add','f20','fixture-video',NULL)`,messagePattern:'sealed|reference|evidence'},
    {id:'frozen_reference_overwrite',sql:`UPDATE annotation SET start_estimate_s=21 WHERE id='h-add'`,messagePattern:'append-only'},
    {id:'correction_supersedes_unrelated_set',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,parent_set_id,creator_id,reviewed_full_video)
      VALUES('wrong-lineage','fixture-video','draft-v1','review_correction','proposal-fixture','review-fixture',true);
      INSERT INTO annotation_fact VALUES('wrong-lineage','correction-fact','fixture-video');
      INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
        start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,supersedes_annotation_id)
      VALUES('wrong-lineage-annotation','wrong-lineage','correction-fact','fixture-video','draft-v1','ingredient_addition','event','pan-1','observed',
        22,22,22,24,24,24,'unassessed','Wrong reference lineage','h-add')`,messagePattern:'parent|supersed|lineage'},
    {id:'same_person_is_not_interannotator_agreement',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
      VALUES('same-human-again','fixture-video','draft-v1','independent_human','fixture-human-A',true);
      UPDATE annotation_set SET sealed=true WHERE id='same-human-again';
      INSERT INTO evaluation_result VALUES('same-human-eval','same-human-again','human-fixture','fixture-video','draft-v1',
       'human_boundary_agreement','fixture-protocol-1',5,'one-to-one',0,0,4,NULL,3,'2026-10-11T00:01:00Z')`,messagePattern:'different|distinct|two.*human|creator'},
    {id:'adjudication_sources_same_person',sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
      VALUES('same-human-again','fixture-video','draft-v1','independent_human','fixture-human-A',true),
        ('bad-adjudication','fixture-video','draft-v1','adjudicated_reference','review-fixture',true);
      UPDATE annotation_set SET sealed=true WHERE id='same-human-again';
      INSERT INTO adjudication_source VALUES('bad-adjudication','human-fixture','fixture-video','draft-v1'),
        ('bad-adjudication','same-human-again','fixture-video','draft-v1');
      UPDATE annotation_set SET sealed=true WHERE id='bad-adjudication'`,messagePattern:'two.*human|distinct|different|independent source'},
    {id:'cv_signal_alone_cannot_seal_semantic_label',sql:`INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,producer,config_snapshot,started_at,completed_at,elapsed_ms)
      VALUES('cv-run','fixture-video','draft-v1','S1','review-fixture','{}','2026-10-11T03:00:00Z','2026-10-11T03:00:01Z',1000);
      INSERT INTO observation(id,video_id,vocabulary_id,source_kind,run_id,description_ko,evidence_kind,from_s,to_s)
      VALUES('cv-observation','fixture-video','draft-v1','cv','cv-run','Synthetic change score','cv_signal',70,90);
      INSERT INTO observation_sample VALUES('cv-observation','f80','fixture-video',NULL);
      INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id) VALUES('cv-set','fixture-video','draft-v1','proposal','review-fixture');
      INSERT INTO annotation_fact VALUES('cv-set','cv-fact','fixture-video');
      INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
        start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
      VALUES('cv-annotation','cv-set','cv-fact','fixture-video','draft-v1','stir_mix','segment','pan','observed',
        70,70,70,90,90,90,'unassessed','Only CV score','cv-run');
      INSERT INTO annotation_evidence VALUES('cv-annotation','cv-observation','fixture-video','draft-v1');
      UPDATE pipeline_run SET sealed=true WHERE id='cv-run';
      UPDATE annotation_set SET sealed=true WHERE id='cv-set'`,messagePattern:'CV motion alone'},
  ];
  for (const item of seedCases) await probe({expected:'reject',...item});
  await probe({id:'valid_recipe_absence_with_full_visible_review',expected:'accept',sql:`INSERT INTO recipe_step_assessment VALUES
      ('valid-absence','recipe-fixture-v1','remove','draft-v1','human-fixture','fixture-video',0,240,
       'expected','not_performed','violates','confirmed_absence',true,'review-fixture','Synthetic complete visible review')`});
  const secondHuman=`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
      VALUES('human-B','fixture-video','draft-v1','independent_human','different-human-B',true);
      UPDATE annotation_set SET sealed=true WHERE id='human-B';`;
  await probe({id:'valid_two_person_boundary_agreement',expected:'accept',setup:secondHuman,
    sql:`INSERT INTO evaluation_result VALUES('valid-human-eval','human-B','human-fixture','fixture-video','draft-v1',
      'human_boundary_agreement','fixture-protocol-1',5,'one-to-one',0,0,4,NULL,3,'2026-10-11T00:01:00Z')`});
  await probe({id:'valid_adjudication_of_two_person_sources',expected:'accept',setup:secondHuman,
    sql:`INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
      VALUES('valid-adjudication','fixture-video','draft-v1','adjudicated_reference','review-fixture',true);
      INSERT INTO adjudication_source VALUES('valid-adjudication','human-fixture','fixture-video','draft-v1'),
        ('valid-adjudication','human-B','fixture-video','draft-v1');
      UPDATE annotation_set SET sealed=true WHERE id='valid-adjudication'`});
  result.same_fact_occurrence_view=(await db.query("SELECT occurrence_no,distinct_facts FROM recipe_observed_occurrences WHERE set_id='proposal-fixture' AND step_id='add'")).rows;
  result.rollback_check=(await db.query("SELECT count(*)::int AS n FROM annotation WHERE id IN ('duplicate','unsupported','fake-gt-annotation')")).rows[0];
  const exactNative=(await db.query('SELECT 9007199254740993::bigint::text AS native_pts')).rows[0].native_pts;
  result.checks.push({id:'exact_bigint_native_pts_as_decimal_text',expected:'accept',passed:exactNative==='9007199254740993'});
  result.finished_at_utc=new Date().toISOString();
} catch(error) {
  result.fatal={message:error.message,code:error.code};
  process.exitCode=1;
} finally {
  await db.close();
  await fs.writeFile(path.join(folder,'database_review_results.json'),JSON.stringify(result,null,2));
  await fs.mkdir(path.join(folder,'runs'),{recursive:true});
  await fs.writeFile(path.join(folder,'runs',`database-${result.started_at_utc.replace(/[:.]/g,'-')}.json`),JSON.stringify(result,null,2));
}
if (result.checks.some(check=>!check.passed)) process.exitCode=1;
