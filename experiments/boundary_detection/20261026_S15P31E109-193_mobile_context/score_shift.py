"""Measure frozen Stage1 score shift; not a new model selection benchmark."""
import importlib.util
from pathlib import Path
import shutil
import numpy as np
import torch

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('shift_parent',H/'run.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p,c=m.p,m.c


def main():
    out=H/'runs/score_shift_v1';out.mkdir(exist_ok=False);shutil.copyfile(__file__,out/'source.py')
    torch.set_num_threads(4)
    train,tune,dev,inputs,groups=p.load_data()
    ckpath=p.H/'runs/night_v1/trials/trial001/checkpoint.pt'
    ck=torch.load(ckpath,map_location='cpu',weights_only=False)
    spec=p.read(p.H/'runs/night_v1/results.json')['rows'][0]['spec']
    model=p.Head(len(ck['mean']),spec).cuda();model.load_state_dict(ck['state_dict'])
    full,_=p.predict(model,train+tune+dev,p.matrices(train+tune+dev,'difference'),ck['mean'],ck['std'],repeats=1)
    with np.load(m.CONTEXT/'runs/contrast_v1/oof_proposal_scores.npz') as z:oof={i['id']:z[i['id']].copy() for i in train}
    cfg=p.read(m.CONTEXT/'config.yaml')
    def describe(items,scores):
        candidates=[];allvalues=[];positives=[]
        for i in items:
            idx=c.proposal_indices(i,scores[i['id']],cfg)
            candidate=scores[i['id']][idx]
            distance=np.abs(i['times'][idx,None]-np.asarray(i['bounds'])[None,:]).min(1) if len(i['bounds']) else np.full(len(idx),np.inf)
            candidates.extend(candidate.tolist());allvalues.extend(scores[i['id']][i['mask']].tolist());positives.extend((distance<=1).tolist())
        candidates=np.asarray(candidates);positive=np.asarray(positives,dtype=bool)
        quant=lambda a:np.quantile(a,[.1,.25,.5,.75,.9]).tolist() if len(a) else []
        return {'candidate_count':len(candidates),'quantile_probabilities':[.1,.25,.5,.75,.9],
                'all_valid_score_quantiles':quant(allvalues),'candidate_score_quantiles':quant(candidates),
                'within1s_reference_score_quantiles':quant(candidates[positive]),'farther1s_score_quantiles':quant(candidates[~positive]),
                'reference_status':'unreviewed_ai_only'}
    result={'at':p.now(),'train22_oof':describe(train,oof),'train22_full_in_sample':describe(train,full),
            'tune8_full_out_of_sample':describe(tune,full),'development16_full_out_of_sample':describe(dev,full),
            'scope':'Score distribution diagnostic; in-sample scores are NOT quality estimates or verifier training data',
            'oof_sha256':p.sha(m.CONTEXT/'runs/contrast_v1/oof_proposal_scores.npz'),'stage1_sha256':p.sha(ckpath),'source_sha256':p.sha(__file__)}
    p.dump(out/'summary.json',result);np.savez_compressed(out/'full_stage1_scores.npz',**full)
    for k,v in result.items():
        if isinstance(v,dict):print(k,v,flush=True)


if __name__=='__main__':main()
