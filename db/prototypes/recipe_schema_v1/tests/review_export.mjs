import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import Ajv2020 from './runtime/node_modules/ajv/dist/2020.js';
import {exportErrors} from './export_semantics.mjs';

const folder=path.dirname(fileURLToPath(import.meta.url));
const project=path.dirname(folder);
const schemaText=await fs.readFile(path.join(project,'export.schema.json'),'utf8');
const exampleText=await fs.readFile(path.join(project,'export.example.json'),'utf8');
const schema=JSON.parse(schemaText), example=JSON.parse(exampleText);
const ajv=new Ajv2020({strict:false,allErrors:true});
const validate=ajv.compile(schema);
const result={generated_at_utc:new Date().toISOString(),validator:'Ajv2020 8.17.1',draft:'2020-12',
  schema_sha256:crypto.createHash('sha256').update(schemaText).digest('hex'),
  example_sha256:crypto.createHash('sha256').update(exampleText).digest('hex'),checks:[],
  unverified_external_contracts:['Recipe definitions, vocabulary definitions, ROI and coverage intervals are not in this partial packet',
    'Run snapshots are not in this packet; JSON validation alone does not prove reproducibility or evidence truth']};
function check(id, mutate, expected) {
  const packet=structuredClone(example);
  mutate(packet);
  const shapeAccepted=validate(packet);
  const shapeErrors=shapeAccepted?[]:structuredClone(validate.errors);
  const semanticErrors=shapeAccepted?exportErrors(packet):[];
  const accepted=shapeAccepted&&semanticErrors.length===0;
  const passed=accepted===expected;
  result.checks.push({id,expected:expected?'accept':'reject',shapeAccepted,semanticErrors,shapeErrors,passed});
  console.log(`${passed?'PASS':'FAIL'} ${id} [shape=${shapeAccepted}, semantic_errors=${semanticErrors.length}]`);
}
check('actual_example',()=>{},true);
check('exact_native_pts_decimal_text',p=>{p.samples[0].native_pts='9007199254740993';p.samples[0].time_base_num=1;p.samples[0].time_base_den=1000000000;},true);
check('fractional_native_pts_rejected',p=>{p.samples[0].native_pts='690.5';p.samples[0].time_base_num=1;p.samples[0].time_base_den=30;},false);
check('unaccepted_training_target',p=>p.review_decisions=[],false);
check('rejected_training_target',p=>p.review_decisions[0].decision='reject',false);
check('human_revision_action_not_supported',p=>p.review_decisions[0].decision='revise',false);
check('review_targets_another_annotation_set',p=>p.review_decisions[0].set_id='proposal-fixture',false);
check('review_timestamp_invalid',p=>p.review_decisions[0].created_at='invalid',false);
check('later_rejection_blocks_training_target',p=>p.review_decisions.push({...p.review_decisions[0],id:'later-reject',decision:'reject',created_at:'2026-10-12T00:00:00Z'}),false);
check('partial_native_pts',p=>p.samples[0].native_pts=900000,false);
check('observed_without_evidence',p=>p.annotations[0].evidence_observation_ids=[],false);
check('unknown_with_populated_action',p=>p.annotations[0].observation_status='unknown',false);
check('dangling_observation',p=>p.annotations[0].evidence_observation_ids=['missing'],false);
check('backwards_uncertainty',p=>p.annotations[0].start.lo_s=30,false);
check('sample_outside_video',p=>p.samples[0].clip_time_s=250,false);
check('model_as_independent_gt',p=>p.annotation_sets.find(s=>s.id==='proposal-fixture').kind='independent_human',false);
check('correction_as_independent_gt',p=>p.annotation_sets.find(s=>s.id==='correction-fixture').kind='independent_human',false);
check('duplicate_fact_new_id',p=>{const a=structuredClone(p.annotations[0]);a.id='duplicate';a.fact_id='duplicate';p.annotations.push(a);},false);
check('same_fact_double_occurrence',p=>{const a=structuredClone(p.alignments[0]);a.id='duplicate-alignment';a.occurrence_no=2;p.alignments.push(a);},false);
check('future_input_sample',p=>p.training_examples[0].input_sample_ids=['f23'],false);
check('cutoff_equals_action_start',p=>p.training_examples[0].input_cutoff_s=22,false);
check('unknown_target_is_not_next_action',p=>{const a=p.annotations.find(a=>a.id==='h-add');a.observation_status='unknown';a.term_code=null;a.unknown_reason='not_sampled';a.evidence_observation_ids=[];},false);
check('state_is_not_next_action',p=>{const a=p.annotations.find(a=>a.id==='h-add');a.track='state';a.term_code='visible_bubbling';},false);
check('internal_truncation',p=>p.annotations[0].start.truncated=true,false);
await fs.writeFile(path.join(folder,'export_review_results.json'),JSON.stringify(result,null,2));
if(result.checks.some(check=>!check.passed))process.exitCode=1;
