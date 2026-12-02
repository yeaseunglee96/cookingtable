"""Aggregate only comparable cohorts; report source and actual runtime evidence."""
import json,collections
from pathlib import Path
import run
def main():
    out=run.HERE/'runs/20261016_initial';p=json.loads((out/'protocol.json').read_text(encoding='utf-8'));base=json.loads((out/'results.json').read_text(encoding='utf-8'));rows=base['rows'];candidates=base['candidate_rows'];ep=out/'embedding/results.json'
    if ep.exists():
        em=json.loads(ep.read_text(encoding='utf-8'));rows+=em['rows'];candidates+=em['candidate_rows']
    refpath=out/'reference_baselines/results.json'
    if refpath.exists():
        ref=json.loads(refpath.read_text(encoding='utf-8'));rows+=ref['rows'];candidates+=ref['candidate_rows']
    run.write_csv(out/'all_conditions.csv',[{k:v for k,v in r.items() if not k.endswith('_flags')} for r in rows]);run.write_csv(out/'all_candidate_scores.csv',candidates)
    groups=collections.defaultdict(list)
    for r in rows:groups[(r['split'],r['method'],r['frames_per_second_budget'],r['reference_type'])].append(r)
    result=[]
    for (split,method,rate,ref),rr in groups.items():
        sums={k:sum(r[k] for r in rr) for k in ['boundary_observed','n_boundaries','addition_stage_hit','n_addition_stages','short_addition_hit','n_short_additions','selected_frames']}
        result.append({'split':split,'method':method,'budget_fps':rate,'reference_type':ref,'video_ids':[r['video_id'] for r in rr],**sums,'observation_recall':sums['boundary_observed']/sums['n_boundaries']})
    comparison=[]
    for r in rows:
        if r['split']!='evaluation' or r['method']=='uniform':continue
        u=next(a for a in rows if a['method']=='uniform' and a['video_id']==r['video_id'] and a['frames_per_second_budget']==r['frames_per_second_budget'])
        comparison.append({'video_id':r['video_id'],'method':r['method'],'budget_fps':r['frames_per_second_budget'],'difference_in_observed_boundaries':r['boundary_observed']-u['boundary_observed'],'difference_in_recall':r['boundary_observation_recall']-u['boundary_observation_recall']})
    events=[json.loads(l) for l in (out/'events.jsonl').read_text(encoding='utf-8').splitlines()]
    runtime={'shared_classical_extraction_task_elapsed_s':[e for e in events if e['event']=='features_completed'],'scoring_and_pelt_timing':base['timing'],'interpretation':'Task elapsed includes decode and concurrently running jobs; not isolated deployment latency. Shared classical extraction computes all feature groups, not a minimal per-method pipeline. Separate CLIP vs DINO model time is unmeasured; embedding timing combines both.'}
    if ep.exists():runtime['combined_clip_dino_extraction']=em['timing']
    run.dump(out/'source_stratified_scores.json',result);run.dump(out/'paired_vs_uniform.json',comparison);run.dump(out/'runtime_evidence.json',runtime)
    # Weight identities are public, not credentials. Never copy model weights into Git.
    fingerprints=[]
    for repo in ['models--laion--CLIP-ViT-B-16-laion2B-s34B-b88K','models--facebook--dinov2-base']:
        for path in (Path.home()/'.cache/huggingface/hub'/repo/'snapshots').glob('*/*.safetensors'):
            fingerprints.append({'repository_cache_name':repo,'snapshot_revision':path.parent.name,'filename':path.name,'bytes':path.stat().st_size,'sha256':run.sha(path)})
    run.dump(out/'embedding/weight_fingerprints.json',fingerprints)
    print('Comparable-cohort summaries and weight fingerprints saved')
if __name__=='__main__':main()
