"""Motion union semantic-contrast proposals, with native and equal-count controls."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import shutil
import sys
import numpy as np

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('mobile_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
c=m.c;p=m.p
original_proposals=c.proposal_indices;original_descriptor=m.compact_descriptor

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--gate',choices=['native','samecap'],required=True)
    ap.add_argument('--features',choices=['base','lineage'],default='base');args=ap.parse_args()
    cache={};observations={}
    def data(item,scores,cfg):
        key=(item['id'],hashlib.sha256(np.asarray(scores).tobytes()).hexdigest())
        if key in cache:return cache[key]
        t=item['times'];full=m.original_descriptor(item,scores,'embedding')
        novelty=full[:,28].copy()
        feature_valid=(full[:,32]>1e-8)&(full[:,33]>1e-8)&(full[:,34]>0)&(full[:,35]>0)&(t>0)&(t<t[-1])
        threshold=float(np.quantile(novelty[feature_valid],.9)) if feature_valid.any() else 2.
        semantic_times=p.ev.peaks(t,novelty,feature_valid&item['mask'],threshold,1.)
        semantic=np.searchsorted(t,semantic_times);motion=original_proposals(item,scores,cfg)
        raw=np.union1d(motion,semantic).astype(np.int64)
        # Percentile rank is video-local, label-free, offline and deterministic.
        sorted_values=np.sort(novelty[feature_valid])
        rank=np.searchsorted(sorted_values,novelty,side='right')/max(1,len(sorted_values))
        rank=np.clip(rank,0,1);combined=.5*np.asarray(scores)+.5*rank
        indices=raw
        if args.gate=='samecap':
            ordered=sorted(raw.tolist(),key=lambda j:(-float(combined[j]),int(j)))
            indices=np.sort(np.asarray(ordered[:len(motion)],np.int64))
        motion_flag=np.zeros(len(t),np.float32);motion_flag[motion]=1
        semantic_flag=np.zeros(len(t),np.float32);semantic_flag[semantic]=1
        extra=np.column_stack([motion_flag,semantic_flag,novelty]).astype(np.float32)
        all_sets={'motion':motion,'semantic':semantic,'native_union':raw,'effective':indices}
        metrics={}
        for label,idx in all_sets.items():
            pred=t[idx].tolist();counts={}
            for tol in [1,3,5]:
                tp=len(p.ev.match_boundaries(pred,item['bounds'],tol));counts[str(tol)]=p.ev.counts_metric(tp,len(pred)-tp,len(item['bounds'])-tp)
            metrics[label]=counts
        assert set(motion).issubset(set(raw))
        assert metrics['native_union']['3']['recall']>=metrics['motion']['3']['recall']
        if args.gate=='samecap':assert len(indices)<=len(motion)
        row={'id':item['id'],'original':item['original'],'score_origin':item.get('stage1_score_origin','unspecified'),
             'index_identity':'original sampled integer index; original PTS retained, no rounded-time dedup',
             'semantic_quantile':.9,'quantile_threshold':threshold,'quantile_fit':'all feature-valid clip samples, no GT mask/labels',
             'offline':True,'motion_count':len(motion),'semantic_count':len(semantic),'overlap':len(np.intersect1d(motion,semantic)),
             'native_count':len(raw),'effective_count':len(indices),'samecap_policy':args.gate,
             'tie_break':'decreasing .5*stage1_probability+.5*novelty_rank, then increasing sample index',
             'candidates':[{'index':int(j),'time_s':float(t[j]),'source':'both' if motion_flag[j] and semantic_flag[j] else ('motion' if motion_flag[j] else 'semantic')} for j in raw],
             'pre_verifier_full_reference_metrics':metrics,
             'oracle_scope':'proposal matchability with all references; not verifier quality or independent evaluation'}
        observations[key]=row;cache[key]=(indices,extra);return indices,extra
    def proposals(item,scores,cfg):return data(item,scores,cfg)[0]
    def descriptor(item,scores,family):
        x=original_descriptor(item,scores,family)
        if args.features=='lineage':return np.column_stack([x,data(item,scores,p.read(m.CONTEXT/'config.yaml'))[1]])
        return x
    c.proposal_indices=proposals;m.compact_descriptor=descriptor
    old_load=p.load_data
    def load():
        result=old_load()
        for items,origin in zip(result[:3],['original_excluded_oof_train','full_model_search8','full_model_exposed_development16']):
            for i in items:i['stage1_score_origin']=origin
        return result
    p.load_data=load
    old_dump=p.dump
    def dump(path,obj):
        path=Path(path)
        if path.name=='protocol.json' and path.parent.name==args.run:
            obj=dict(obj);obj['proposal_policy']={'gate':args.gate,'features':args.features,'semantic_quantile':.9,
                 'dedup':'sample index, not rounded timestamp','cap':'none additional' if args.gate=='native' else 'same per-clip count as original motion proposals',
                 'ranking':'.5 stage1 + .5 label-free novelty percentile rank','offline':True,'raw_motion_superset':True,
                 'effective_motion_superset':'not guaranteed after samecap and later classifier/NMS'}
            obj['source_sha256'][str(Path(__file__).relative_to(m.R))]=p.sha(__file__)
            target=path.parent/'source'/Path(__file__).relative_to(m.R);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(__file__,target)
        old_dump(path,obj)
    p.dump=dump
    sys.argv=[sys.argv[0],'--run',args.run];m.main()
    out=H/'runs'/args.run
    old_dump(out/'proposal_lineage.json',{'rows':list(observations.values()),'stage':'before verifier and final NMS',
         'all_reference_fn_included':True,'source_features':args.features,'cache_reuse_encoder_calls':0,
         'cold_encoder_cost':'not zero; MobileNet forward required for new videos',
         'research_state':'active'})

if __name__=='__main__':main()
