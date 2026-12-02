import recordedPaths from '../../../../tools/dataset/path_support.cjs';
const {rebase} = recordedPaths;
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';

const output=path.dirname(fileURLToPath(import.meta.url));
const pilot=path.resolve(output,'../../fixed_camera_pilot');
const features=['gray_diff','hsv_hist','center_roi_hist'];
const read=async file=>rebase(JSON.parse(await fs.readFile(file,'utf8')));
const assert=(condition,message)=>{if(!condition)throw new Error(message);};
export function ranks(values){
  const ordered=values.map((value,index)=>({value,index})).sort((a,b)=>a.value-b.value);
  const result=Array(values.length);
  for(let first=0;first<ordered.length;){
    let last=first+1;
    while(last<ordered.length&&ordered[last].value===ordered[first].value)last++;
    const rank=(first+1+last)/2;
    for(let j=first;j<last;j++)result[ordered[j].index]=rank;
    first=last;
  }
  return result;
}
export function percentile(values,p){
  const ordered=values.toSorted((a,b)=>a-b);
  const position=(ordered.length-1)*p,low=Math.floor(position),high=Math.ceil(position);
  return ordered[low]+(ordered[high]-ordered[low])*(position-low);
}
export function spearman(left,right){
  const a=ranks(left),b=ranks(right);
  const mean=values=>values.reduce((sum,value)=>sum+value,0)/values.length;
  const ma=mean(a),mb=mean(b);
  let numerator=0,va=0,vb=0;
  for(let i=0;i<a.length;i++) {const da=a[i]-ma,db=b[i]-mb;numerator+=da*db;va+=da*da;vb+=db*db;}
  return va&&vb?numerator/Math.sqrt(va*vb):null;
}
export function candidates(rows,feature,k){
  const chosen=[];
  for(const row of rows.toSorted((a,b)=>b[feature]-a[feature]||a.time_s-b.time_s)){
    if(chosen.every(other=>Math.abs(other.time_s-row.time_s)>=6)){
      chosen.push(row);
      if(chosen.length===k)break;
    }
  }
  return chosen.toSorted((a,b)=>a.time_s-b.time_s);
}
export function frames(chosen,duration){
  const result=[];
  for(let index=0;index*.5<duration-1e-8;index++){
    const t=index*.5;
    if(index%20===0||chosen.some(row=>Math.abs(t-row.time_s)<=2))result.push(t);
  }
  return result;
}

// Counterexamples use synthetic signals, never video annotations.
assert(JSON.stringify(ranks([1,1,3,2]))==='[1.5,1.5,4,3]','Tie rank definition');
assert(percentile([0,10],.95)===9.5,'Linear quantile definition');
assert(spearman([1,2,3],[3,2,1])===-1,'Anti-correlated rank signals');
assert(spearman([1,1,1],[1,2,3])===null,'Undefined constant-signal correlation');
assert([0,0,0].filter(value=>value>=percentile([0,0,0],.95)).length===3,'Tied q95 is not exactly top five percent');
assert(JSON.stringify(frames([{time_s:5.25}],15))==='[0,3.5,4,4.5,5,5.5,6,6.5,7,10]','Absolute half-second frame grid');

const result={created_at_utc:new Date().toISOString(),scope:'Independent CPU recalculation from saved signals only; no human GT metrics',
  clips:[],single_aggregates:{},macro_spearman:{},counterexamples_passed:6};
for(let index=1;index<=10;index++){
  const id=`FC${String(index).padStart(2,'0')}`,folder=path.join(pilot,id);
  const raw=await fs.readFile(path.join(folder,'signals.json'),'utf8');
  const rows=JSON.parse(raw),summary=await read(path.join(folder,'summary.json'));
  assert(rows.every(row=>features.every(feature=>Number.isFinite(row[feature]))),`${id} nonfinite input`);
  assert(rows.every((row,i)=>i===0||row.time_s>rows[i-1].time_s),`${id} unsorted time`);
  const correlations={};
  for(const [a,b] of [[features[0],features[1]],[features[0],features[2]],[features[1],features[2]]])correlations[`${a}__${b}`]=spearman(rows.map(r=>r[a]),rows.map(r=>r[b]));
  const thresholds=Object.fromEntries(features.map(feature=>[feature,percentile(rows.map(r=>r[feature]),.95)]));
  const highCounts=Object.fromEntries(features.map(feature=>[feature,rows.filter(r=>r[feature]>=thresholds[feature]).length]));
  const twoVote=rows.filter(row=>features.filter(feature=>row[feature]>=thresholds[feature]).length>=2);
  const threeVote=rows.filter(row=>features.every(feature=>row[feature]>=thresholds[feature]));
  const variants=[];
  for(const density of [1,3,6]){
    const k=Math.ceil(summary.duration_s*density/60),plans={};
    for(const feature of features){
      const chosen=candidates(rows,feature,k),plan=frames(chosen,summary.duration_s);
      const original=await read(path.join(folder,`${feature}_${density}pm_candidates.json`));
      const originalFrames=await read(path.join(folder,`${feature}_${density}pm_frames.json`));
      assert(JSON.stringify(chosen.map(r=>r.time_s))===JSON.stringify(original.map(r=>r.time_s)),`${id} ${feature} ${density}pm candidates differ`);
      assert(JSON.stringify(plan)===JSON.stringify(originalFrames),`${id} ${feature} ${density}pm frame plan differs`);
      plans[feature]=plan;
      const key=`${feature}_${density}pm`;
      result.single_aggregates[key]??={candidates:0,selected_frames:0};
      result.single_aggregates[key].candidates+=chosen.length;
      result.single_aggregates[key].selected_frames+=plan.length;
    }
    const union=[...new Set(Object.values(plans).flat())].sort((a,b)=>a-b);
    assert(features.every(feature=>plans[feature].every(t=>union.includes(t))),`${id} OR union loses a single frame`);
    variants.push({density,k,single_frames:Object.fromEntries(features.map(f=>[f,plans[f].length])),or_frame_union_count:union.length});
  }
  result.clips.push({id,signal_rows:rows.length,duration_s:summary.duration_s,signals_sha256:crypto.createHash('sha256').update(raw).digest('hex'),correlations,thresholds,highCounts,
    two_vote_eligible_rows:twoVote.length,three_vote_eligible_rows:threeVote.length,variants});
}
for(const pair of Object.keys(result.clips[0].correlations)){
  const values=result.clips.map(clip=>clip.correlations[pair]).filter(value=>value!==null);
  result.macro_spearman[pair]={mean:values.reduce((a,b)=>a+b,0)/values.length,min:Math.min(...values),max:Math.max(...values),clips:values.length};
}
await fs.writeFile(path.join(output,'independent_baseline.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify({clips:result.clips.length,signal_rows:result.clips.reduce((sum,clip)=>sum+clip.signal_rows,0),single_aggregates:result.single_aggregates,macro_spearman:result.macro_spearman,counterexamples_passed:result.counterexamples_passed},null,2));
