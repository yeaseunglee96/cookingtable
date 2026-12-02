"""Independently verify saved budgets, temporal observations and input hashes."""
import json,math
from pathlib import Path
import numpy as np
import run

def main():
    out=run.HERE/'runs/20261016_initial';p=json.loads((out/'protocol.json').read_text(encoding='utf-8'));items={v['id']:v for v in p['inputs']}
    results=json.loads((out/'results.json').read_text(encoding='utf-8'));emb=out/'embedding/results.json'
    extra=out/'reference_baselines/results.json'
    if extra.exists():
        ref=json.loads(extra.read_text(encoding='utf-8'));results['rows']+=ref['rows'];results['candidate_rows']+=ref['candidate_rows']
    if emb.exists():
        e=json.loads(emb.read_text(encoding='utf-8'));results['rows']+=e['rows'];results['candidate_rows']+=e['candidate_rows']
    counts={'input_label_hashes':0,'selection_conditions':0,'candidate_metric_rows':0,'feature_caches':0,'embedding_caches':0}
    for v in items.values():
        assert run.sha(run.ROOT/v['label'])==v['label_sha256'];counts['input_label_hashes']+=1
        f=dict(np.load(out/'features'/f"{v['id']}.npz"));assert all(np.isfinite(a).all() for a in f.values());counts['feature_caches']+=1
        modelcache=out/'embedding'/f"{v['id']}.npz"
        if modelcache.exists():
            ef=dict(np.load(modelcache));assert all(np.isfinite(a).all() for a in ef.values());assert len(ef['times'])==len(f['times']);assert ef['clip'].shape[1]==512 and ef['dino_mean'].shape[1]==768;counts['embedding_caches']+=1
    budgets={}
    for r in results['rows']:
        v=items[r['video_id']];b=math.ceil(v['duration_s']*r['frames_per_second_budget']);assert b==r['selected_frames']
        obj=json.loads((out/'selections'/v['id']/f"{r['method']}_{r['frames_per_second_budget']}.json").read_text(encoding='utf-8'));tt=obj['times_s'];ii=obj['sample_indices']
        if r['method'] not in ('pelt_lab_fixed_grid','half_gray_dino','uniform'):
            ranked=sorted(obj['ranked_candidates']);assert all(b-a>=8 for a,b in zip(ranked,ranked[1:]))
        assert len(tt)==b==len(set(ii));assert tt==sorted(tt)
        assert set(range(0,r['dense_2fps_frames'],20))<=set(ii)
        observed=[]
        for ref in v['boundaries']:
            t=ref['time_s'];left=[x for x in tt if x<t];right=[x for x in tt if x>=t]
            observed.append(bool(left and right and min(right)-max(left)<=1.00001))
        assert observed==r['boundary_observed_flags'];assert sum(observed)==r['boundary_observed']
        stages=[any(s['start_s']<=t<s['end_s'] for t in tt) for s in v['segments']]
        assert stages==r['stage_hit_flags']
        budgets.setdefault((v['id'],r['frames_per_second_budget']),set()).add(len(tt));counts['selection_conditions']+=1
    assert all(len(x)==1 for x in budgets.values())
    grouped={}
    for r in results['candidate_rows']:
        assert r['tp']<=min(r['n_ref'],r['actual_k']);grouped.setdefault((r['video_id'],r['method']),[]).append(r);counts['candidate_metric_rows']+=1
    for group in grouped.values():
        g=sorted(group,key=lambda r:r['tol_s']);assert all(a['tp']<=b['tp'] for a,b in zip(g,g[1:]))
    receipt_checks=[]
    paths=list((out/'s2').rglob('receipt.json'))+list((out/'s2_finalists').rglob('receipt.json'))
    for path in paths:
        receipt=json.loads(path.read_text(encoding='utf-8'));assert receipt['thinking_level']=='medium'
        if receipt['validated']:assert receipt['actual_model'].startswith('gemini-3.8-flash')
        receipt_checks.append({'path':path.relative_to(out).as_posix(),'validated':receipt['validated'],'usage_available':receipt.get('usage') is not None})
    report={'passed':True,'checks':counts,'equal_budgets_for_all_methods':True,'independent_observation_recalculation':True,'candidate_tolerance_monotonicity':True,'receipts':receipt_checks,'embedding_complete':json.loads(emb.read_text(encoding='utf-8')).get('status')=='completed' if emb.exists() else False}
    run.dump(out/'validation.json',report);print(json.dumps({k:v for k,v in report.items() if k!='receipts'},ensure_ascii=False))
if __name__=='__main__':main()
