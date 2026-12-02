"""Predeclared precision/recall tradeoffs and original-cluster bootstrap guard."""
import importlib.util
from pathlib import Path
import time
import numpy as np
import torch

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('mobile_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=m.p;c=m.c

def main():
    out=H/'runs/precision_frontier_v1';out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(4);m.CURRENT_WINDOW='short';c.descriptors=m.compact_descriptor
    train,tune,exposed,inputs,groups=p.load_data()
    for i in tune+exposed:
        a=p.am.load_features(p.DATA,i['meta']);e=a['embedding'].astype(np.float32);e/=np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
        i['features']['embedding']=np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])
    parent=H/'runs/mobile_v1';bestid=p.read(parent/'selection_freeze.json')['best'];row=next(r for r in p.read(parent/'results.json')['rows'] if r['id']==bestid)
    m.CURRENT_WINDOW=row['window'];verifier_ck=parent/row['model_dir']/'step0800.pt';vck=torch.load(verifier_ck,map_location='cpu',weights_only=False)
    model=c.Verifier(len(vck['mean']),32).cuda();model.load_state_dict(vck['state_dict'])
    bckpath=p.H/'runs/night_v1/trials/trial001/checkpoint.pt';bck=torch.load(bckpath,map_location='cpu',weights_only=False)
    bspec=p.read(p.H/'runs/night_v1/results.json')['rows'][0]['spec'];base=p.Head(len(bck['mean']),bspec).cuda();base.load_state_dict(bck['state_dict'])
    cfg=p.read(m.CONTEXT/'config.yaml');byid={i['id']:i for i in tune}
    policies=[{'id':'point60','precision':.6,'recall':.4,'guard':'point'},
              {'id':'point70','precision':.7,'recall':.4,'guard':'point'},
              {'id':'point80','precision':.8,'recall':.4,'guard':'point'},
              {'id':'cluster_lower60','precision':.6,'recall':.4,'guard':'bootstrap_p10'}]
    p.dump(out/'protocol.json',{'at':p.now(),'source_sha256':p.sha(__file__),'inputs':inputs,'dataset_sha256':p.sha(p.DATA/'data/dataset.json'),
       'verifier_checkpoint_sha256':p.sha(verifier_ck),'stage1_checkpoint_sha256':p.sha(bckpath),'parent_fixed_model':bestid,
       'policies_predeclared':policies,'primary_tolerance_s':3,'bootstrap':{'unit':'original video','replicates':1000,'seed':193,'lower_quantile':.1},
       'selection_data':'TRAIN-internal search8 previously exposed','report_data':'validation16 previously exposed development',
       'test4':'sealed','final':'sealed','new_model_fits':0,'new_encoder_forwards':0,'direct_api_calls':0,'runpod_calls':0})
    first,_=p.predict(base,tune,p.matrices(tune,'difference'),bck['mean'],bck['std'],repeats=1)
    scores,_=c.verifier_predict(model,tune,first,'embedding',vck['mean'],vck['std'],cfg,row['combine'])
    originals=sorted({i['original'] for i in tune});draws=np.random.default_rng(193).integers(0,len(originals),size=(1000,len(originals)))
    table=[]
    for threshold in np.linspace(.05,.95,19):
        for nms in [1.,2.,3.]:
            report=p.metric(tune,scores,float(threshold),nms);counts=np.zeros((len(originals),3))
            for r in report['per_clip']:
                metric=r['metrics']['3'];counts[originals.index(byid[r['id']]['original'])]+=[metric[k] for k in ['tp','fp','fn']]
            resampled=counts[draws].sum(1);tp,fp,fn=resampled.T
            bp=np.divide(tp,tp+fp,out=np.zeros_like(tp),where=tp+fp>0);br=np.divide(tp,tp+fn,out=np.zeros_like(tp),where=tp+fn>0)
            table.append({'threshold':float(threshold),'nms_s':nms,'point':report['micro']['3'],
                          'bootstrap_p10':{'precision':float(np.quantile(bp,.1)),'recall':float(np.quantile(br,.1))},'metrics':report})
    p.dump(out/'search_frontier.json',{'rows':table,'bootstrap_note':'descriptive original-cluster resampling on 8 repeatedly exposed search originals; not calibrated cross-source confidence'})
    selected=[]
    for policy in policies:
        pool=[r for r in table if r[policy['guard']]['precision']>=policy['precision'] and r[policy['guard']]['recall']>=policy['recall']]
        if not pool:selected.append({'policy':policy,'status':'NO_FEASIBLE_SEARCH_CANDIDATE'});continue
        chosen=max(pool,key=lambda r:(r['point']['f1'],r['point']['precision']))
        selected.append({'policy':policy,'status':'FROZEN','threshold':chosen['threshold'],'nms_s':chosen['nms_s'],
                         'search':chosen['point'],'search_bootstrap_p10':chosen['bootstrap_p10']})
    p.dump(out/'selection_freeze.json',{'at':p.now(),'selected':selected,'exposed_development_not_yet_scored':True})
    exp_first,_=p.predict(base,exposed,p.matrices(exposed,'difference'),bck['mean'],bck['std'],repeats=1)
    exp_scores,speed=c.verifier_predict(model,exposed,exp_first,'embedding',vck['mean'],vck['std'],cfg,row['combine'])
    np.savez_compressed(out/'exposed_scores.npz',**exp_scores)
    for policy in selected:
        if policy['status']!='FROZEN':continue
        report=p.metric(exposed,exp_scores,policy['threshold'],policy['nms_s']);policy['exposed_development']=report
        print(policy['policy']['id'],'search',policy['search'],'development',report['micro']['3'],flush=True)
    p.dump(out/'results.json',{'research_state':'active','round_status':'COMPLETE','policies':selected,'cached_verifier_speed':speed,
       'conclusion_scope':'tradeoff diagnosis on a fixed model; no independent test or operational promotion','promotion_allowed':False})

if __name__=='__main__':main()
