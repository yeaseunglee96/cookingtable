-- Synthetic fixture: not company recipes, measured predictions, or human ground truth.
BEGIN;
SET LOCAL search_path = recipe_pilot, public;
INSERT INTO vocabulary_version VALUES ('draft-v1','0.1.0','draft',NULL,false);
INSERT INTO vocabulary_term VALUES
 ('draft-v1','ingredient_addition','action','재료 투입','Ingredient addition','Visible material enters the pan','Material crosses into pan','Bowl approach alone','First material arrival to last arrival'),
 ('draft-v1','stir_mix','action','젓기·혼합','Stir or mix','Utensil moves contents','Visible contents displaced','Pan movement alone','First manipulation to last manipulation'),
 ('draft-v1','transfer_out','action','배출','Transfer out','Material leaves pan','Outward material transfer','Movement within pan','First outward transfer to last'),
 ('draft-v1','idle_observe','action','조작 없음','No visible manipulation','No manipulation in observable area','Visible area reviewed','Occluded or offscreen is unknown','Reviewed observable interval'),
 ('draft-v1','visible_bubbling','state','기포 관찰','Visible bubbling','Bubbles visible','Visible surface evidence','Does not prove temperature or doneness','Supported observation interval');
INSERT INTO vocabulary_alias VALUES ('draft-v1','ingredient_addition','ko','넣기'),('draft-v1','ingredient_addition','ko','붓기'),('draft-v1','stir_mix','ko','젓기');
INSERT INTO vocabulary_track VALUES ('draft-v1','ingredient_addition','event'),('draft-v1','ingredient_addition','segment'),('draft-v1','stir_mix','segment'),('draft-v1','transfer_out','event'),('draft-v1','transfer_out','segment'),('draft-v1','idle_observe','segment'),('draft-v1','visible_bubbling','state');
UPDATE vocabulary_version SET sealed=true WHERE id='draft-v1';
INSERT INTO recipe_version VALUES ('recipe-fixture-v1','설계 검증용 레시피','fixture-1','draft-v1','draft','fixture://recipe',false);
INSERT INTO recipe_step(recipe_version_id,id,vocabulary_id,expected_term_code,title_ko,requirement,max_occurrences,min_duration_s) VALUES
 ('recipe-fixture-v1','add','draft-v1','ingredient_addition','재료 투입','required',3,NULL),
 ('recipe-fixture-v1','mix','draft-v1','stir_mix','3분 혼합','required',1,180),
 ('recipe-fixture-v1','remove','draft-v1','transfer_out','배출','optional',1,NULL);
INSERT INTO recipe_step(recipe_version_id,id,vocabulary_id,expected_term_code,title_ko,requirement,condition_note,max_occurrences) VALUES
 ('recipe-fixture-v1','extra_add','draft-v1','ingredient_addition','필요할 때 추가 투입','conditional','회사가 정의한 조건 충족을 별도 확인',1);
INSERT INTO recipe_step_relation VALUES ('recipe-fixture-v1','add','mix','precedes'),('recipe-fixture-v1','mix','remove','precedes'),('recipe-fixture-v1','mix','extra_add','parallel_allowed');
UPDATE recipe_version SET sealed=true WHERE id='recipe-fixture-v1';
INSERT INTO video VALUES ('fixture-video','fixture://video',repeat('0',64),240,1280,720,30,0,'recipe-fixture-v1','development',true,true);
INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,producer,config_snapshot,started_at,completed_at,elapsed_ms,selected_frame_count,vlm_calls) VALUES
 ('fixture-run','fixture-video','draft-v1','S4','synthetic_fixture','{"fixture":true,"sample_step_s":10}','2026-10-11T00:00:00Z','2026-10-11T00:00:01Z',1000,3,0);
INSERT INTO frame_sample(id,video_id,pts_s,decode_index,uri,sha256,output_width_px,output_height_px,resize_method,color_space) VALUES
 ('f20','fixture-video',20,600,'fixture://f20',NULL,1280,720,'none','BGR'),
 ('f23','fixture-video',23,690,'fixture://f23',NULL,1280,720,'none','BGR'),
 ('f80','fixture-video',80,2400,'fixture://f80',NULL,1280,720,'none','BGR');
INSERT INTO sample_roi VALUES ('roi-pan','f23','fixture-video',200,120,700,500,'fixture://roi-pan');
INSERT INTO observation(id,video_id,vocabulary_id,source_kind,run_id,description_ko,evidence_kind,from_s,to_s) VALUES
 ('model-add','fixture-video','draft-v1','model','fixture-run','시뮬레이션 관찰: 밝은 조각이 팬에 들어옴','direct_visible',22,24),
 ('model-mix','fixture-video','draft-v1','model','fixture-run','시뮬레이션 관찰: 도구가 팬 내용물을 혼합','direct_visible',25,85);
INSERT INTO observation(id,video_id,vocabulary_id,source_kind,observer_id,description_ko,evidence_kind,from_s,to_s) VALUES
 ('human-add','fixture-video','draft-v1','human','fixture-human-A','합성 정답: 팬 안으로 재료 이동','direct_visible',22,24),
 ('human-mix','fixture-video','draft-v1','human','fixture-human-A','합성 정답: 내용물 혼합','direct_visible',25,85);
INSERT INTO observation_sample VALUES ('model-add','f23','fixture-video','roi-pan'),('model-mix','f80','fixture-video',NULL),('human-add','f23','fixture-video','roi-pan'),('human-mix','f80','fixture-video',NULL);
INSERT INTO annotation_set VALUES
 ('proposal-fixture','fixture-video','draft-v1','proposal',NULL,'fixture-model',false,false,NULL),
 ('human-fixture','fixture-video','draft-v1','independent_human',NULL,'fixture-human-A',true,false,60),
 ('correction-fixture','fixture-video','draft-v1','review_correction','proposal-fixture','fixture-reviewer',true,false,25);
INSERT INTO annotation_fact VALUES ('proposal-fixture','add-fact','fixture-video'),('proposal-fixture','mix-fact','fixture-video'),('human-fixture','add-fact','fixture-video'),('human-fixture','mix-fact','fixture-video'),('correction-fixture','add-fact','fixture-video');
INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id) VALUES
 ('p-add','proposal-fixture','add-fact','fixture-video','draft-v1','ingredient_addition','event','pan-1','observed',22,22.5,23,23,23.5,24,'unassessed','Synthetic addition proposal','fixture-run'),
 ('p-add-segment','proposal-fixture','add-fact','fixture-video','draft-v1','ingredient_addition','segment','pan-1','observed',22,22.5,23,23,23.5,24,'unassessed','Same synthetic fact, another track','fixture-run'),
 ('p-mix','proposal-fixture','mix-fact','fixture-video','draft-v1','stir_mix','segment','pan-1','observed',25,25,26,84,85,85,'unassessed','Synthetic mixing proposal','fixture-run');
INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary) VALUES
 ('h-add','human-fixture','add-fact','fixture-video','draft-v1','ingredient_addition','event','pan-1','observed',22,22,22,24,24,24,'unassessed','Synthetic human reference'),
 ('h-mix','human-fixture','mix-fact','fixture-video','draft-v1','stir_mix','segment','pan-1','observed',25,25,25,85,85,85,'unassessed','Synthetic human reference');
INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,supersedes_annotation_id) VALUES
 ('c-add','correction-fixture','add-fact','fixture-video','draft-v1','ingredient_addition','event','pan-1','observed',22,22,22,24,24,24,'unassessed','Synthetic reviewer correction','p-add');
INSERT INTO annotation_evidence VALUES
 ('p-add','model-add','fixture-video','draft-v1'),('p-add-segment','model-add','fixture-video','draft-v1'),('p-mix','model-mix','fixture-video','draft-v1'),
 ('h-add','human-add','fixture-video','draft-v1'),('h-mix','human-mix','fixture-video','draft-v1'),('c-add','human-add','fixture-video','draft-v1');
INSERT INTO coverage_interval VALUES ('coverage-sparse','proposal-fixture','fixture-video',0,240,'sparse_samples','visible','fixture-model'),('coverage-human','human-fixture','fixture-video',0,240,'continuous_video','visible','fixture-human-A'),('coverage-corrected','correction-fixture','fixture-video',0,240,'continuous_video','visible','fixture-reviewer');
UPDATE pipeline_run SET sealed=true;
UPDATE annotation_set SET sealed=true;
INSERT INTO recipe_step_alignment VALUES
 ('align-add','recipe-fixture-v1','add','draft-v1','proposal-fixture','fixture-video','p-add',1,'proposed','Synthetic visible addition'),
 ('align-add-segment','recipe-fixture-v1','add','draft-v1','proposal-fixture','fixture-video','p-add-segment',1,'proposed','Same occurrence and fact, do not count twice'),
 ('align-mix','recipe-fixture-v1','mix','draft-v1','proposal-fixture','fixture-video','p-mix',1,'proposed','Observed mixing lasts about 60 seconds');
INSERT INTO recipe_step_assessment VALUES
 ('assess-mix','recipe-fixture-v1','mix','draft-v1','proposal-fixture','fixture-video',25,85,'expected','performed','violates','duration_mismatch',false,NULL,'Synthetic recipe requires 180 seconds; observed interval supports only about 60 seconds'),
 ('assess-extra','recipe-fixture-v1','extra_add','draft-v1','proposal-fixture','fixture-video',0,240,'unknown','indeterminate','uncertain','condition_unknown',false,NULL,'No evidence that the conditional step was required; do not invent a missing action'),
 ('assess-optional','recipe-fixture-v1','remove','draft-v1','proposal-fixture','fixture-video',0,240,'not_expected','not_applicable','not_assessed','optional_not_taken',false,NULL,'Synthetic optional branch not selected');
INSERT INTO evaluation_result VALUES ('eval-fixture','proposal-fixture','human-fixture','fixture-video','draft-v1','final_boundary','fixture-protocol-1',5,'one-to-one by semantic track; same fact deduplicated',4,4,4,0.25,3,'2026-10-11T00:01:00Z');
-- Synthetic binary review. Metadata is supplied by the application, not typed by a reviewer.
INSERT INTO review_decision(id,annotation_id,set_id,video_id,reviewer_id,decision,created_at)
VALUES('accept-h-add','h-add','human-fixture','fixture-video','fixture-reviewer','accept','2026-10-11T00:01:30Z');
INSERT INTO training_export VALUES ('export-fixture','human-fixture','fixture-video','draft-v1','h-add',20,'next_action','fixture://training-export',repeat('1',64),'2026-10-11T00:02:00Z');
INSERT INTO training_input_sample VALUES ('export-fixture','f20','fixture-video');
COMMIT;
