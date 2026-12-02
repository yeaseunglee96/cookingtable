import recordedPaths from '../../tools/dataset/path_support.cjs';
const {rebase} = recordedPaths;
import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import { fileURLToPath,pathToFileURL } from 'node:url';
import { PGlite } from '../../db/prototypes/recipe_schema_v1/node_modules/@electric-sql/pglite/dist/index.js';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const out=path.resolve(process.argv[2]??path.join(root,'experiments/review_loop/single_video_review_loop_fc06'));
const relativeOut=path.relative(root,out);
if(relativeOut.startsWith('..')||path.isAbsolute(relativeOut))throw new Error('Experiment output must stay inside the workspace.');
const read=async name=>rebase(JSON.parse(await fs.readFile(path.join(out,name),'utf8')));
const sha=async filename=>createHash('sha256').update(await fs.readFile(filename)).digest('hex');
const m=await read('manifest.json'),s=await read('summary.json'),scan=await read('s1/FC06/scan.json');
const checks=[];
const check=(id,ok)=>{checks.push({id,passed:!!ok});if(!ok)throw new Error(id);};
check('source_video_hash',await sha(m.source.clip_path)===m.source_sha256);
check('complete_2fps_scan',scan.sample_times_s.length===432&&scan.signals.length===431);
check('exact_114_frame_budget',m.frames.length===114&&new Set(m.frames.map(f=>f.target_s)).size===114);
check('all_regular_guard_samples_preserved',Array.from({length:22},(_,i)=>i*10).every(t=>m.frames.some(f=>f.target_s===t)));
for(const f of m.frames){
  if(await sha(path.join(out,f.uri))!==f.sha256)throw new Error('Frame file changed '+f.id);
  if(f.actual_s!==Math.ceil(f.target_s*m.source.fps-1e-7)/m.source.fps)throw new Error('Incorrect source frame '+f.id);
}
check('all_114_decoded_frame_hashes_and_times',true);
let count=0;
for(const b of m.batches){
  check(`batch_${b.index}_size`,b.frames.length>0&&b.frames.length<=54);
  for(const image of b.images){await fs.access(path.join(out,image));count++;}
}
check('all_13_model_input_sheets_exist',count===13);
check('no_reference_labels_claimed_in_model_input',m.reference_labels_in_model_input===false);
const complete=s.status==='model_loop_and_database_complete_without_human_adoption';
if(complete){
  const all=await read('all_frames.json'),raw=await read('final_raw.json');
  const folders=await fs.readdir(path.join(out,'calls'));
  const receipts=[];
  for(const folder of folders){
    const r=await read(`calls/${folder}/receipt.json`);
    const responseText=await fs.readFile(path.join(out,`calls/${folder}/result.json`),'utf8');
    JSON.parse(responseText);
    if(r.result_sha256&&await sha(path.join(out,`calls/${folder}/result.json`))!==r.result_sha256)throw new Error('Response hash changed');
    const prompt=(await fs.readFile(path.join(out,`calls/${folder}/prompt.txt`),'utf8')).replace(/\r\n/g,'\n');
    if(createHash('sha256').update(prompt,'utf8').digest('hex')!==r.prompt_sha256)throw new Error('Prompt hash changed');
    if(r.backend==='conversation_luna_worker'){
      const request=await read(`calls/${folder}/request.json`);
      for(let i=0;i<request.images.length;i++)if(await sha(request.images[i])!==r.image_sha256[i])throw new Error('Input sheet hash changed');
      if(r.worker_raw_result_sha256&&await sha(path.join(out,`calls/${folder}/worker_raw_result.json`))!==r.worker_raw_result_sha256)throw new Error('Original worker response changed');
    }
    receipts.push(r);
  }
  check('all_live_responses_and_prompt_hashes',receipts.every(r=>r.exit_code===0&&r.model==='gpt-6-luna'));
  check('separate_vision_and_text_audit_executed',receipts.filter(r=>r.modality==='vision').length>=3&&receipts.filter(r=>r.modality==='text_only').length>=1);
  check('six_call_budget',receipts.length<=m.limits.max_total_calls);
  check('every_input_has_one_visual_state',raw.states.length===all.length&&new Set(raw.states.map(x=>x.frame_id)).size===all.length);
  for(const f of all)if(await sha(path.join(out,f.uri))!==f.sha256)throw new Error('Reobservation frame changed');
  check('all_initial_and_reobserved_evidence_hashes',true);
  const frameIds=new Set(all.map(f=>f.id));
  check('events_reference_real_input_frames',raw.events.every(e=>e.evidence_frame_ids.length>0&&e.evidence_frame_ids.every(id=>frameIds.has(id))));
  const normalized=await read('normalized_events.json');
  check('ambiguous_events_are_not_known_labels',normalized.every(e=>(e.term_code!==null)===(e.mapping_status==='matched')));
  const activeIssueIds=new Set(s.final_issues.map(i=>i.id));
  check('unresolved_prior_findings_remain_open',s.resolutions.filter(r=>r.status==='unresolved').every(r=>activeIssueIds.has(r.issue_id)));
  const requests=await read('reobservation_requests.json');
  check('bounded_reobservation',requests.new_frame_count<=36&&requests.requests.length<=2&&requests.rounds<=1);
  check('session_usage_not_fabricated',s.inference_backend!=='conversation Luna workers'||s.usage===null);
}
const db=new PGlite(path.join(out,'database'));
try{
  check('database_durably_reopens',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.video')).rows[0].n===1);
  check('all_862_actual_signal_records_persisted',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.scan_signal')).rows[0].n===862);
  check('all_114_selected_frames_persisted',(await db.query("SELECT count(*)::int AS n FROM recipe_pilot.selected_sample WHERE run_id='loop-s2'")).rows[0].n===114);
  check('no_fabricated_human_review',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.review_decision')).rows[0].n===0);
  check('no_unaccepted_training_export',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.training_export')).rows[0].n===0);
  if(complete){
    check('model_responses_persisted',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.model_response')).rows[0].n===s.vlm_calls+s.llm_calls);
    check('proposal_labels_persisted',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.annotation')).rows[0].n>0);
    check('session_provenance_preserved',(await db.query("SELECT count(*)::int AS n FROM recipe_pilot.pipeline_run WHERE model_id='gpt-6-luna' AND producer='conversation_luna_worker'")).rows[0].n===s.vlm_calls+s.llm_calls);
  }
  if(s.status==='blocked_at_model_backend'){
    check('backend_failure_does_not_create_model_labels',(await db.query('SELECT count(*)::int AS n FROM recipe_pilot.annotation')).rows[0].n===0);
    check('failed_attempt_recorded_as_failed',(await db.query("SELECT config_snapshot->>'status' AS status FROM recipe_pilot.pipeline_run WHERE id='call-initial_00'")).rows[0].status==='backend_initialization_failed');
  }
}finally{await db.close();}
const require=createRequire(import.meta.url);
const {chromium}=require('C:/Users/rlead/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const browser=await chromium.launch({headless:true});
const browsers=[];
try{
  for(const width of [1280,390]){
    const page=await browser.newPage({viewport:{width,height:900}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.goto(pathToFileURL(path.join(out,'report.html')).href);
    await page.locator('img').evaluateAll(imgs=>Promise.all(imgs.map(img=>img.complete?Promise.resolve():new Promise(resolve=>img.addEventListener('load',resolve,{once:true})))));
    const state=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,
      images:[...document.images].every(i=>i.complete&&i.naturalWidth>0),title:document.title,
      links:[...document.querySelectorAll('a')].map(a=>a.href)}));
    check(`browser_${width}_layout`,!state.overflow&&state.images&&!errors.length);
    for(const link of state.links)if(link.startsWith('file:'))await fs.access(fileURLToPath(link));
    await page.screenshot({path:path.join(out,`qa_${width}.png`),fullPage:true});
    browsers.push({width,...state,errors});await page.close();
  }
}finally{await browser.close();}
await fs.writeFile(path.join(out,'check_result.json'),JSON.stringify({status:'passed',checks,browsers,
  checked_at_utc:new Date().toISOString(),model_inference_verified:s.status!=='blocked_at_model_backend',
  scope:complete?'Input integrity, live Luna responses, proposal persistence and review/export separation; not accuracy against independent human truth':'Video scan, sampling, evidence files, database durability and honest failure propagation; not semantic model quality'},null,2)+'\n');
console.log(JSON.stringify({status:'passed',checks:checks.length,model_inference_verified:s.status!=='blocked_at_model_backend'}));
