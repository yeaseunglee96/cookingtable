// Extra graph/time checks for the partial exchange packet; external catalogs remain external.
export function exportErrors(packet) {
  const errors=[];
  const mapFor=(items,kind)=>{
    const map=new Map();
    for(const item of items) {
      if(map.has(item.id)) errors.push(`${kind}: duplicate id ${item.id}`);
      map.set(item.id,item);
    }
    return map;
  };
  const sets=mapFor(packet.annotation_sets,'set');
  const samples=mapFor(packet.samples,'sample');
  const observations=mapFor(packet.observations,'observation');
  const annotations=mapFor(packet.annotations,'annotation');
  const reviews=mapFor(packet.review_decisions,'review');
  const within=(low,high)=>Number.isFinite(low)&&Number.isFinite(high)&&low>=0&&low<=high&&high<=packet.video.duration_s;
  for(const sample of samples.values()) if(!within(sample.clip_time_s,sample.clip_time_s)||sample.clip_time_s===packet.video.duration_s) errors.push(`sample ${sample.id}: outside clip`);
  for(const observation of observations.values()) {
    if(!within(observation.from_s,observation.to_s)) errors.push(`observation ${observation.id}: invalid time`);
    for(const id of observation.sample_ids) if(!samples.has(id)) errors.push(`observation ${observation.id}: missing sample ${id}`);
  }
  for(const set of sets.values()) {
    if(set.kind==='independent_human' && (set.parent_set_id!==null||!set.reviewed_full_video)) errors.push(`set ${set.id}: ineligible independent GT`);
    if(set.kind==='review_correction' && !sets.has(set.parent_set_id)) errors.push(`set ${set.id}: missing correction parent`);
  }
  const signatures=new Set();
  for(const annotation of annotations.values()) {
    const set=sets.get(annotation.set_id);
    if(!set) {errors.push(`annotation ${annotation.id}: missing set`);continue;}
    for(const side of ['start','end']) {
      const edge=annotation[side];
      if(!within(edge.lo_s,edge.hi_s)||edge.estimate_s<edge.lo_s||edge.estimate_s>edge.hi_s) errors.push(`annotation ${annotation.id}: invalid ${side} boundary`);
      if(edge.truncated && (side==='start'?edge.lo_s!==0||edge.estimate_s!==0:edge.hi_s!==packet.video.duration_s||edge.estimate_s!==packet.video.duration_s)) errors.push(`annotation ${annotation.id}: internal truncation`);
    }
    if(annotation.start.estimate_s>annotation.end.estimate_s||annotation.start.lo_s>annotation.end.lo_s||annotation.start.hi_s>annotation.end.hi_s) errors.push(`annotation ${annotation.id}: reversed segment`);
    for(const id of annotation.evidence_observation_ids) if(!observations.has(id)) errors.push(`annotation ${annotation.id}: missing observation ${id}`);
    const evidence=annotation.evidence_observation_ids.map(id=>observations.get(id)).filter(Boolean);
    if(annotation.observation_status==='observed'&&!evidence.some(item=>item.evidence_kind!=='cv_signal'&&item.sample_ids.length)) errors.push(`annotation ${annotation.id}: no visual support`);
    if(set.kind==='independent_human'&&(annotation.run_id!==null||annotation.supersedes_annotation_id!==null||evidence.some(item=>item.source_kind!=='human'))) errors.push(`annotation ${annotation.id}: machine-derived independent GT`);
    if(annotation.supersedes_annotation_id!==null&&annotations.get(annotation.supersedes_annotation_id)?.set_id!==set.parent_set_id) errors.push(`annotation ${annotation.id}: wrong correction lineage`);
    const signature=JSON.stringify([annotation.set_id,annotation.track,annotation.subject_id,annotation.term_code,annotation.observation_status,annotation.start,annotation.end]);
    if(signatures.has(signature)) errors.push(`annotation ${annotation.id}: exact duplicate fact`);
    signatures.add(signature);
  }
  const occurrences=new Map();
  for(const alignment of packet.alignments) {
    const annotation=annotations.get(alignment.annotation_id);
    if(!annotation||annotation.set_id!==alignment.set_id) {errors.push(`alignment ${alignment.id}: wrong annotation set`);continue;}
    if(alignment.match_status==='rejected')continue;
    const key=JSON.stringify([alignment.set_id,alignment.recipe_version_id,alignment.step_id,annotation.fact_id]);
    if(occurrences.has(key)&&occurrences.get(key)!==alignment.occurrence_no) errors.push(`alignment ${alignment.id}: same fact counted as another occurrence`);
    occurrences.set(key,alignment.occurrence_no);
  }
  for(const review of reviews.values()) {
    const target=annotations.get(review.annotation_id);
    if(!target||target.set_id!==review.set_id) errors.push(`review ${review.id}: missing target or wrong set`);
    if(!Number.isFinite(Date.parse(review.created_at))) errors.push(`review ${review.id}: invalid decision timestamp`);
  }
  for(const example of packet.training_examples) {
    const target=annotations.get(example.target_annotation_id);
    if(!target||target.set_id!==example.set_id) errors.push(`training ${example.id}: missing target or wrong set`);
    const decisions=[...reviews.values()].filter(r=>r.annotation_id===example.target_annotation_id&&r.set_id===example.set_id)
      .sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at)||(a.id<b.id?1:a.id>b.id?-1:0));
    if(decisions[0]?.decision!=='accept') errors.push(`training ${example.id}: explicit acceptance of this annotation version required`);
    if(example.label_target==='next_action'&&target) {
      if(example.input_cutoff_s>=target.start.lo_s) errors.push(`training ${example.id}: cutoff is not before target start`);
      if(target.observation_status!=='observed'||target.track==='state'||target.start.truncated) errors.push(`training ${example.id}: target is not an observed upcoming action`);
    }
    for(const id of example.input_sample_ids) if(!samples.has(id)||samples.get(id).clip_time_s>example.input_cutoff_s) errors.push(`training ${example.id}: missing sample or future leakage`);
  }
  return errors;
}
