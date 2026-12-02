INSERT INTO vocabulary_version(id,version,approval_state) VALUES ('test-vocab','1','draft');
INSERT INTO vocabulary_term(vocabulary_id,code,kind,label_ko,label_en,definition,include_rule,exclude_rule,boundary_rule)
VALUES('test-vocab','stir_mix','action','mix','mix','visible mixing','visible','no motion','first contact');
INSERT INTO vocabulary_track VALUES('test-vocab','stir_mix','segment');
UPDATE vocabulary_version SET sealed=true WHERE id='test-vocab';

INSERT INTO video(id,uri,sha256,duration_s,width_px,height_px,dataset_split,is_fixture)
VALUES('test-video','synthetic://video',repeat('a',64),60,1280,720,'development',true),
 ('other-video','synthetic://other-video',repeat('b',64),60,1280,720,'development',true);
INSERT INTO pipeline_run(id,video_id,vocabulary_id,stage,producer,config_snapshot,started_at,completed_at,elapsed_ms)
VALUES('test-run','test-video','test-vocab','S4','review-fixture','{}','2026-10-11T03:00:00Z','2026-10-11T03:00:01Z',1000);
INSERT INTO frame_sample(id,video_id,pts_s,uri,output_width_px,output_height_px,resize_method,color_space)
VALUES('frame-10','test-video',10,'synthetic://frame10',320,180,'bilinear','BGR'),
 ('frame-20','test-video',20,'synthetic://frame20',320,180,'bilinear','BGR'),
 ('frame-other','other-video',10,'synthetic://other-frame',320,180,'bilinear','BGR');
INSERT INTO sample_roi(id,sample_id,video_id,x_px,y_px,width_px,height_px,uri)
VALUES('roi-10','frame-10','test-video',200,100,400,400,'synthetic://roi10');
INSERT INTO observation(id,video_id,vocabulary_id,source_kind,observer_id,description_ko,evidence_kind,from_s,to_s)
VALUES('test-observation','test-video','test-vocab','human','review-fixture','Synthetic visible mixing','before_after',10,20),
 ('other-observation','other-video','test-vocab','human','review-fixture','Synthetic other video','direct_visible',10,10);
INSERT INTO observation_sample(observation_id,sample_id,video_id)
VALUES('test-observation','frame-10','test-video'),('test-observation','frame-20','test-video'),
 ('other-observation','frame-other','other-video');
INSERT INTO annotation_set(id,video_id,vocabulary_id,kind,creator_id,reviewed_full_video)
VALUES('test-set','test-video','test-vocab','proposal','review-fixture',false);
INSERT INTO annotation_fact(set_id,id,video_id) VALUES('test-set','test-fact','test-video');
INSERT INTO annotation(id,set_id,fact_id,video_id,vocabulary_id,term_code,track,subject_id,observation_status,
 start_lo_s,start_estimate_s,start_hi_s,end_lo_s,end_estimate_s,end_hi_s,confidence,reason_summary,run_id)
VALUES('test-annotation','test-set','test-fact','test-video','test-vocab','stir_mix','segment','pan','observed',
 10,10,10,20,20,20,'unassessed','Synthetic evidence example','test-run');
INSERT INTO annotation_evidence VALUES('test-annotation','test-observation','test-video','test-vocab');
