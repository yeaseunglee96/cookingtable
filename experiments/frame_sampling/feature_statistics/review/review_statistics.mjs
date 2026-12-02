import recordedPaths from '../../../../tools/dataset/path_support.cjs';
const {rebase} = recordedPaths;
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {ranks, percentile, spearman, candidates, frames} from './independent_baseline.mjs';

const dir=path.dirname(fileURLToPath(import.meta.url));
const root=path.resolve(dir, '../../../..'),out=path.dirname(dir),pilot=path.join(root,'experiments/frame_sampling/fixed_camera_pilot');
const features=['gray_diff','hsv_hist','center_roi_hist'];
const read=async file=>rebase(JSON.parse(await fs.readFile(file,'utf8')));
const exact=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const near=(a,b)=>Math.abs(a-b)<=1e-10;
const checks=[];
function check(name,condition){checks.push({name,passed:!!condition});if(!condition)throw new Error(name);}

// This sweep independently establishes continuous-window coverage, not GT recall.
function wholeBracket(chosen,[start,end]){
  let covered=start;
  for(const row of chosen.toSorted((a,b)=>a.time_s-b.time_s)){
    const lo=row.time_s-2,hi=row.time_s+2;
    if(hi<covered)continue;
    if(lo>covered)return false;
    covered=Math.max(covered,hi);
    if(covered>=end)return true;
  }
  return false;
}
check('Coverage: one near point is not whole bracket',!wholeBracket([{time_s:25}],[22,23]));
check('Coverage: gap between windows remains uncovered',!wholeBracket([{time_s:20},{time_s:26}],[21,25]));
check('Coverage: overlapping windows can cover bracket',wholeBracket([{time_s:21},{time_s:24}],[20,25]));
check('Coverage: radius endpoint is inclusive',wholeBracket([{time_s:22}],[20,24]));
check('NMS: exactly six seconds apart is allowed',candidates([{time_s:1,s:1},{time_s:7,s:1}],'s',2).length===2);
check('NMS: higher score can suppress two lower peaks',candidates([{time_s:1,s:1},{time_s:7,s:1},{time_s:6.5,s:2}],'s',3).length===1);
check('NMS: tied scores break by earliest time',exact(candidates([{time_s:7,s:1},{time_s:1,s:1}],'s',2).map(r=>r.time_s),[1,7]));

const summary=await read(path.join(out,'summary.json'));
const drafts=(await read(path.join(pilot,'visual_drafts.json'))).examples;
check('No fabricated quality probability',summary.human_ground_truth_available===false&&summary.probability_important_given_features===null&&summary.probability_missed_given_unselected===null);
const digests={};
for(const [relative,expected] of Object.entries(summary.input_hashes)){
  const digest=crypto.createHash('sha256').update(await fs.readFile(path.join(root,relative))).digest('hex');
  check(`Input hash ${relative}`,digest===expected);
  digests[relative]=digest;
}
const allPlans=[],correlationMatrices=[],orCounts={1:0,3:0,6:0};
let totalUniform=0,totalRows=0;
for(const clip of summary.clips){
  const id=clip.clip_id,raw=await read(path.join(pilot,id,'signals.json'));
  totalRows+=raw.length;
  totalUniform+=Array.from({length:Math.ceil(clip.duration_s*2-1e-8)}).length;
  const columns=features.map(f=>raw.map(r=>r[f]));
  const normalized=columns.map(column=>ranks(column).map(rank=>(rank-1)/(raw.length-1)));
  const thresholds=columns.map(column=>percentile(column,.95));
  const high=raw.map((_,i)=>columns.map((col,j)=>col[i]>=thresholds[j]));
  const votes=high.map(row=>row.filter(Boolean).length);
  const matrix=columns.map(left=>columns.map(right=>spearman(left,right)));
  check(`${id} all correlations`,matrix.every((row,i)=>row.every((value,j)=>near(value,clip.spearman_matrix[i][j]))));
  correlationMatrices.push(matrix);
  check(`${id} q95 thresholds and high counts`,features.every((f,i)=>near(thresholds[i],clip.q95_thresholds[f])&&high.filter(row=>row[i]).length===clip.high_sample_counts[f]));
  check(`${id} vote eligibility`,votes.filter(n=>n>=2).length===clip.at_least_2_high_samples&&votes.filter(n=>n===3).length===clip.all_3_high_samples);
  for(const overlap of clip.cooccurrence){
    const [a,b]=overlap.features.map(f=>features.indexOf(f));
    const both=high.filter(row=>row[a]&&row[b]).length;
    check(`${id} overlap ${a}-${b}`,both===overlap.both_high_samples&&near(both/high.filter(row=>row[a]).length,overlap.fraction_of_first_high_also_second)&&near(both/high.filter(row=>row[b]).length,overlap.fraction_of_second_high_also_first));
  }
  const scores=Object.fromEntries(features.map((f,i)=>[f,columns[i]]));
  scores.gray_roi_meanrank=raw.map((_,i)=>(normalized[0][i]+normalized[2][i])/2);
  scores.full_roi_meanrank=raw.map((_,i)=>(normalized[1][i]+normalized[2][i])/2);
  scores.all_meanrank=raw.map((_,i)=>(normalized[0][i]+normalized[1][i]+normalized[2][i])/3);
  scores.vote2_q95=scores.all_meanrank;scores.vote3_q95=scores.all_meanrank;
  scores.uniform=[];
  for(const density of [1,3,6]){
    const singlePlans=[];
    for(const [method,score] of Object.entries(scores)){
      const expected=await read(path.join(out,'plans',id,`${method}_${density}pm.json`));
      const k=Math.ceil(clip.duration_s/60*density);
      const prepared=raw.map((row,i)=>({...row,score:score[i],votes:votes[i]})).filter(row=>method==='vote2_q95'?row.votes>=2:method==='vote3_q95'?row.votes===3:true);
      const chosen=method==='uniform'?Array.from({length:k},(_,i)=>({time_s:(clip.duration_s/(k+1))*(i+1),score:null})):candidates(prepared,'score',k);
      const plan=frames(chosen,clip.duration_s);
      check(`${id} ${method} ${density}: selection`,expected.requested_k===k&&expected.candidate_count===chosen.length&&chosen.every((r,i)=>near(r.time_s,expected.candidates[i].time_s)&&(method==='uniform'?expected.candidates[i].score===null:near(r.score,expected.candidates[i].score)&&exact([r.left_s,r.right_s],expected.candidates[i].scan_bracket_s))));
      if(method==='uniform'){
        const original=await read(path.join(pilot,id,`uniform_${density}pm_candidates.json`));
        const originalFrames=await read(path.join(pilot,id,`uniform_${density}pm_frames.json`));
        check(`${id} uniform ${density}: original plans`,chosen.every((r,i)=>near(r.time_s,original[i].time_s))&&exact(plan,originalFrames));
      }
      check(`${id} ${method} ${density}: frame grid`,expected.planned_frames===plan.length&&exact(plan,expected.frame_plan_s));
      check(`${id} ${method} ${density}: budget label`,expected.fair_topk_budget===!method.startsWith('vote')&&(method.startsWith('vote')?chosen.length<=k:chosen.length===k));
      const diagnostics=drafts.filter(d=>d.clip_id===id).map(d=>({start:wholeBracket(chosen,d.start_interval_s),end:wholeBracket(chosen,d.end_interval_s)}));
      check(`${id} ${method} ${density}: draft coverage`,diagnostics.length===expected.diagnostic_examples.length&&diagnostics.every((d,i)=>d.start===expected.diagnostic_examples[i].start_dense_covered&&d.end===expected.diagnostic_examples[i].end_dense_covered&&(d.start&&d.end)===expected.diagnostic_examples[i].both_dense_covered));
      allPlans.push(expected);
      if(features.includes(method))singlePlans.push(plan);
    }
    const union=[...new Set(singlePlans.flat())].sort((a,b)=>a-b);
    check(`${id} ${density}: OR frame union monotonic`,singlePlans.every(plan=>plan.every(t=>union.includes(t))));
    const storedUnion=summary.or_union_plans.find(p=>p.density_pm===density).clips.find(c=>c.clip_id===id);
    check(`${id} ${density}: stored OR union`,storedUnion.planned_frames===union.length&&exact(storedUnion.frame_plan_s,union));
    orCounts[density]+=union.length;
  }
}
check('Baseline totals derived from clips',summary.uniform_2fps_frames===totalUniform&&summary.clip_count===summary.clips.length);
for(const union of summary.or_union_plans)check(`OR aggregate ${union.density_pm}`,union.fair_frame_budget===false&&union.planned_frames===orCounts[union.density_pm]);
for(const pair of summary.correlation_pairs){
  const [a,b]=pair.features.map(f=>features.indexOf(f));
  const vals=correlationMatrices.map(m=>m[a][b]);
  check(`Macro ${a}-${b}`,pair.n_clips===vals.length&&near(pair.macro_mean,vals.reduce((s,v)=>s+v,0)/vals.length)&&near(pair.median,percentile(vals,.5))&&near(pair.min,Math.min(...vals))&&near(pair.max,Math.max(...vals)));
}
check('Macro correlation matrix',summary.macro_correlation_matrix.every((row,i)=>row.every((value,j)=>near(value,correlationMatrices.reduce((s,m)=>s+m[i][j],0)/correlationMatrices.length))));
for(const aggregate of summary.aggregate){
  const plans=allPlans.filter(p=>p.method===aggregate.method&&p.density_pm===aggregate.density_pm);
  const count=plans.reduce((s,p)=>s+p.planned_frames,0),diag=plans.flatMap(p=>p.diagnostic_examples);
  check(`Aggregate ${aggregate.method} ${aggregate.density_pm}`,plans.length===10&&count===aggregate.planned_frames&&plans.reduce((s,p)=>s+p.requested_k,0)===aggregate.requested_k&&plans.reduce((s,p)=>s+p.candidate_count,0)===aggregate.candidate_count&&near(100*(1-count/totalUniform),aggregate.reduction_vs_2fps_pct)&&diag.filter(d=>d.both_dense_covered).length===aggregate.diagnostic_examples_both_dense_covered&&diag.reduce((s,d)=>s+Number(d.start_dense_covered)+Number(d.end_dense_covered),0)===aggregate.diagnostic_brackets_dense_covered);
}
const artifacts=['summary.json','report.html','research.html'];
const artifactHashes={};
for(const name of artifacts)artifactHashes[name]=crypto.createHash('sha256').update(await fs.readFile(path.join(out,name))).digest('hex');
const result={created_at_utc:new Date().toISOString(),status:'passed',implementation:'Independent Node rank/Pearson/linear-quantile/greedy-NMS/grid algorithms; no SciPy or author selection helper',checked_plans:allPlans.length,checked_aggregate_rows:summary.aggregate.length,signal_rows:totalRows,uniform_grid_frames:totalUniform,checks_passed:checks.length,checks_failed:0,checks,
  or_single_frame_union_counts:orCounts,or_note:'Union of the three independently selected single-feature S2 plans, not a capped OR proposal policy. Includes their shared sparse grid.',
  artifact_hashes:artifactHashes,input_hashes_checked:Object.keys(digests).length,
  does_not_validate:['Label quality or importance probability','Precision/recall or unknown missed events','Actual VLM calls, tokens, money, latency or review time','Unseen camera/recipe generalization','Schema test results: the earlier 56 database checks do not validate these statistics']};
await fs.writeFile(path.join(dir,'statistics_review_results.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify({...result,checks:undefined},null,2));
