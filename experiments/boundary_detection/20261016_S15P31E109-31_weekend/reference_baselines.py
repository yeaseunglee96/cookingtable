"""Audit pre-existing HS/HS+V rank score definitions on the common feature cache.

This reuses the exact old score function, not the old decode/allocator pipeline.
It is a fixed reference addition, not tuning or a change to the S2 shortlist.
"""
import ast,json,math,time
import numpy as np
from scipy.stats import rankdata
import run
def main():
    out=run.HERE/'runs/20261016_initial';dest=out/'reference_baselines';dest.mkdir(exist_ok=False)
    source=run.ROOT/'experiments/archive/legacy/scripts/compare_hs_v.py'
    tree=ast.parse(source.read_text(encoding='utf-8'));node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='feature_scores')
    context={'np':np,'rankdata':rankdata};exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),context)
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'));rows=[];candidates=[];timing=[]
    run.dump(dest/'protocol.json',{'source_commit':run.git('rev-parse','HEAD'),'script_sha256':run.sha(__import__('pathlib').Path(__file__)),'existing_score_source':source.relative_to(run.ROOT).as_posix(),'existing_score_sha256':run.sha(source),'function':'feature_scores','scope':'exact old score function on common current cached histograms, 4s NMS and current allocator; not full old pipeline reproduction','selection_timing':'post-hoc fixed reference-definition audit; no change to detector hyperparameters or S2 main candidate pool'})
    for v in protocol['inputs']:
        f=dict(np.load(out/'features'/f"{v['id']}.npz"));n=len(f['times']);records=[];start=time.perf_counter()
        for i in range(1,n):
            records.append({'full_hs':float(run.cv2.compareHist(f['full_hs'][i-1],f['full_hs'][i],run.cv2.HISTCMP_BHATTACHARYYA)),'full_v':float(run.cv2.compareHist(f['full_v'][i-1],f['full_v'][i],run.cv2.HISTCMP_BHATTACHARYYA))})
        s=context['feature_scores'](records,'full');signals={'hs_rank_reference':np.r_[0,s['hs']],'hs_v_rank_reference':np.r_[0,s['hs_v']]}
        np.savez_compressed(dest/f"{v['id']}_signals.npz",**signals)
        for method,score in signals.items():
            order=run.ranked_indices(score);k=math.ceil(v['duration_s']/60*3);ct=np.array(order[:k])/2
            for tol in [1,2,5]:
                pairs,err=run.match(ct,[r['time_s'] for r in v['boundaries']],tol);tp=len(pairs);nr=len(v['boundaries']);nc=len(ct)
                candidates.append({'video_id':v['id'],'split':v['split'],'reference_type':v['reference_type'],'method':method,'tol_s':tol,'requested_k':k,'actual_k':nc,'tp':tp,'n_ref':nr,'recall':tp/max(nr,1),'precision':tp/max(nc,1),'f1':2*tp/max(nr+nc,1),'matched_mae_s':float(np.mean(err)) if err else None})
            for rate in run.RATES:
                budget=math.ceil(v['duration_s']*rate);sel=run.select_frames(order,n,budget);ev=run.evaluate_selected(f['times'][sel],v['segments'],v['boundaries'])
                rows.append({'video_id':v['id'],'split':v['split'],'reference_type':v['reference_type'],'method':method,'frames_per_second_budget':rate,'selected_frames':budget,'dense_2fps_frames':n,**ev})
                run.dump(out/'selections'/v['id']/f'{method}_{rate}.json',{'sample_indices':sel.tolist(),'times_s':f['times'][sel].tolist(),'ranked_candidates':order,'evaluation':ev})
        timing.append({'video_id':v['id'],'score_and_evaluation_s':time.perf_counter()-start})
    run.dump(dest/'results.json',{'rows':rows,'candidate_rows':candidates,'timing':timing,'status':'completed'});print('Two existing HS/HS+V rank references completed on 13 videos')
if __name__=='__main__':main()
