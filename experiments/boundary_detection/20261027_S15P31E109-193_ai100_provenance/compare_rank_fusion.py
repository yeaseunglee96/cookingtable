"""One predeclared equal-rank fusion of saved HSV/cached-embedding scores.

No decode, encoder inference, API call, fitting or parameter sweep. Existing
historical model outputs retain their identity and original acquisition cost.
"""
from datetime import datetime,timezone
from pathlib import Path
import time
import numpy as np
from audit_candidate_support import HERE,VIDEOS,counts,digest,dump,read
from compare_cached_embedding import FROZEN


def ranks(values):
    values=np.asarray(values,dtype=np.float64)
    assert values.ndim==1 and len(values)>0 and np.isfinite(values).all()
    if len(values)==1:return np.full(1,.5)
    _,inverse,n=np.unique(values,return_inverse=True,return_counts=True)
    start=np.r_[0,np.cumsum(n[:-1])]
    return ((start+(n-1)/2)/(len(values)-1))[inverse]


def select(hsv,cosine,times,mask,cap):
    """Inputs intentionally exclude reference boundaries and old quality values."""
    fused=(ranks(hsv)+ranks(cosine))/2
    chosen=[]
    for i in sorted(range(1,len(fused)-1),key=lambda i:(-fused[i],times[i])):
        if mask[i] and fused[i]>fused[i-1] and fused[i]>=fused[i+1] and all(abs(times[i]-times[j])>=2 for j in chosen):
            chosen.append(i)
        if len(chosen)>=cap:break
    return fused,sorted(chosen)


def metric(c):
    tp,fp,fn=(c[k] for k in ('tp','fp','fn'))
    return {**c,'precision':tp/(tp+fp) if tp+fp else 0.,'recall':tp/(tp+fn) if tp+fn else 0.,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.}


def main():
    out=HERE/'runs/rank-fusion1';assert not out.exists(),'Preserve run; no implicit rerun/overwrite.'
    sources={}
    for v in VIDEOS:
        sources[v]={'hsv':HERE/'runs/hsv3-fixed-v1'/(v+'.json'),
                    'cosine':HERE/'runs/cached-embedding1'/(v+'.json'),
                    'mask_cache':FROZEN/'features'/(v+'.npz')}
    hashes={v:{k:digest(p) for k,p in paths.items()} for v,paths in sources.items()}
    previous=read(HERE/'runs/cached-embedding1/protocol.json')
    assert all(hashes[v]['mask_cache']==previous['cache_sha256'][v] for v in VIDEOS)
    out.mkdir()
    dump(out/'protocol.json',{'created_at':datetime.now(timezone.utc).isoformat(),'task':'S15P31E109-193',
       'question':'Can one parameter-free equal-rank fusion use the complementary saved HSV and embedding scores without the union pool oversegmentation?',
       'selection':'Same already-selected/exposed dev3;107/120/205s, no reselection or sealed final.',
       'hypothesis_basis':'Earlier mobile+HSV union recovered28/32 but used99candidates; single HSV/cosine conditions lost quality. Fixed rankfusion is one alternative, not a new weight/NMS/budget search.',
       'code_sha256':digest(Path(__file__)),'matching_code_sha256':digest(HERE/'audit_candidate_support.py'),
       'inputs':hashes,'historical_embedding_protocol_sha256':digest(HERE/'runs/cached-embedding1/protocol.json'),
       'rule':'Each whole-video saved score vector -> empirical percentile ranks with average ties; arithmetic mean with equalweights. Interior local peaks >previous and >=next, score descending/earlier-sourcePTS ties, NMS>=2source seconds. Existing per-video mobile output caps13/10/29.',
       'mask':'Unchanged cached evaluation_mask AND difference_valid, same as prior cached-cosine condition. Source/PTS match oldHSV. Prediction eligibility/preprocessing differ from oldrawHSV; these are treatment differences, not new truth filtering.',
       'evaluation':'Save all predictions before scoring; no references passed into select. Existing personal-human refs32, per-video maximum-cardinality one-to-one then microaggregate,3sprimary/1and5secondary. No best-tolerance selection.',
       'exposure':'Prior control/quality outcomes already exposed; no blind/causal/generalization claim.',
       'historical_model_identity':previous['historical_encoder'],'historical_encoder_sha256':previous['historical_encoder_sha256'],
       'timing_scope':'Saved JSON/hash read, mask-cache load, rank/selection, scoring only; excludes original decode/histogram/encoder and model/serviceE2E. No equal-clock cross-method gain.',
       'new_decodes':0,'new_model_inferences':0,'new_provider_calls':0,'new_fits':0,'one_configuration_only':True})
    assert np.array_equal(ranks([1,1,1]),[.5,.5,.5])
    assert np.array_equal(ranks([1,1,2]),[.25,.25,1.])
    rows=[]
    for v in VIDEOS:
        start=time.perf_counter();h=read(sources[v]['hsv']);e=read(sources[v]['cosine'])
        load_json=time.perf_counter()-start
        assert e['parent_sha256']==hashes[v]['hsv'] and e['cache_sha256']==hashes[v]['mask_cache']
        start=time.perf_counter()
        with np.load(sources[v]['mask_cache'],allow_pickle=False) as z:
            times=z['timestamps_s'].copy();mask=z['evaluation_mask'].astype(bool)&z['difference_valid'].astype(bool)
        load_mask=time.perf_counter()-start
        expected=np.array([f['normalized_pts_time_s'] for f in h['timestamps_and_frame_hashes']])
        assert np.allclose(times,expected,atol=1e-6,rtol=0) and np.allclose(times,e['timestamps_s'],atol=1e-6,rtol=0)
        assert len(times)==len(h['scores'])==len(e['scores'])==h['sample_count']
        assert np.isfinite(times).all() and np.all(np.diff(times)>0)
        start=time.perf_counter();fused,chosen=select(h['scores'],e['scores'],times,mask,h['budget']);selection_s=time.perf_counter()-start
        rows.append({'video_id':v,'source_sha256':h['source_sha256'],'samples':len(times),'candidate_cap':h['budget'],
                     'actual_candidates':len(chosen),'predictions_s':[float(times[i]) for i in chosen],
                     'selected_sample_indices':chosen,'fused_rank_scores':fused.tolist(),'timestamps_s':times.tolist(),
                     'mask_count':int(mask.sum()),'PTS_consistency':True,
                     'timings_s':{'saved_JSON_read':load_json,'mask_cache_load':load_mask,'rank_fusion_and_selection':selection_s}})
    dump(out/'predictions-before-scoring.json',{'created_at':datetime.now(timezone.utc).isoformat(),'rows':rows,
        'scope':'No reference values or quality metric used by select; inputs/human outcomes were previously exposed, not a blind experiment.'})
    totals={str(t):{'tp':0,'fp':0,'fn':0} for t in (1,3,5)};checks=0
    for row in rows:
        v=row['video_id'];h=read(sources[v]['hsv']);e=read(sources[v]['cosine']);refs=h['references_s']
        assert refs==e['references_s']
        start=time.perf_counter();row['metrics']={}
        for t in (1,3,5):
            tol=str(t);c=counts(row['predictions_s'],refs,t);checks+=1;row['metrics'][tol]=metric(c)
            for k,value in c.items():totals[tol][k]+=value
            controls=[(h['methods'][m]['predictions_s'],h['methods'][m]['metrics'][tol]) for m in ('mobile','hsv_topK')]+[(e['predictions_s'],e['metrics'][tol])]
            for pred,saved in controls:
                actual=counts(pred,refs,t);checks+=1
                assert all(actual[k]==saved[k] for k in actual)
        row['timings_s']['scoring_and_control_checks']=time.perf_counter()-start
        row['references_s']=refs;dump(out/(v+'.json'),row)
    micro={t:metric(c) for t,c in totals.items()}
    assert all(digest(paths[k])==hashes[v][k] for v,paths in sources.items() for k in paths)
    prior=read(HERE/'runs/hsv3-fixed-v1/result.json')['micro']['mobile']['3']
    result={'created_at':datetime.now(timezone.utc).isoformat(),'protocol_sha256':digest(out/'protocol.json'),
       'micro':micro,'sources':3,'samples':sum(r['samples'] for r in rows),'reference_count':micro['3']['tp']+micro['3']['fn'],
       'actual_candidates':sum(r['actual_candidates'] for r in rows),'candidate_cap':sum(r['candidate_cap'] for r in rows),
       'controls_reproduced':True,'independent_graph_vs_sorted_checks':checks,'PTS_sources_matched':3,'source_hashes_unchanged':True,
       'descriptive_F1_difference_vs_saved_mobile_primary3s':micro['3']['f1']-prior['f1'],
       'total_timings_s':{k:sum(r['timings_s'][k] for r in rows) for k in rows[0]['timings_s']},
       'adopted':False,'new_decodes':0,'new_model_calls':0,'new_fits':0,'billed_cost':None,
       'limitations':'One fixed retrospective exposed-dev3 operating point; equalrank fusion/preprocessing/mask differ by treatment. Not semantic truth, independent final, causal effect or runtime/provider advantage. Historicalencoder/caches keep provenance; no newGemini claim.',
       'next_attempt':'No source-specific weight/threshold/NMS sweep. Inspect complementary missed/reference-policy cases from saved evidence before any new modeling or semantic claim.'}
    assert result['samples']==432 and result['reference_count']==32 and checks==36
    dump(out/'result.json',result)
    print({k:result[k] for k in ['micro','actual_candidates','candidate_cap','independent_graph_vs_sorted_checks','descriptive_F1_difference_vs_saved_mobile_primary3s','total_timings_s','adopted','new_model_calls']})


if __name__=='__main__':main()
