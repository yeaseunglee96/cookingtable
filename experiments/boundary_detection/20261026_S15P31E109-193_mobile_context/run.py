"""Cheaper cached MobileNet encoder vs Gemma context, no new model downloads."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
import numpy as np
import torch

H=Path(__file__).resolve().parent;R=H.parents[2]
CONTEXT=H.with_name('20261026_S15P31E109-193_context_confirm')
spec=importlib.util.spec_from_file_location('context_round',CONTEXT/'run.py')
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
p=c.p
original_descriptor=c.descriptors
CURRENT_WINDOW='all'

def compact_descriptor(item,scores,family):
    x=original_descriptor(item,scores,family)
    if CURRENT_WINDOW=='short':
        # Common4 + difference2s8 + embedding2s8, no 4/8s context.
        assert family=='embedding' and x.shape[1]==52
        return x[:,list(range(4))+list(range(4,12))+list(range(28,36))]
    return x

def main():
    global CURRENT_WINDOW
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);args=ap.parse_args()
    out=H/'runs'/args.run;out.mkdir(parents=True,exist_ok=False)
    attempt=out/'attempts/attempt001';attempt.mkdir(parents=True)
    cfg=c.read(CONTEXT/'config.yaml');cfg['hypotheses']=['Cached MobileNet576 may retain temporal state-change signal at far lower encoder cost than Gemma','2second-only contrast may preserve short ingredient additions']
    deadline=time.time()+cfg['per_attempt_max_seconds'];rows=[]
    c.H=H;c.descriptors=compact_descriptor
    p.dump(out/'research_state.json',{'research_state':'active','round_state':'running','stop_condition':'explicit_user_stop'})
    try:
        torch.set_num_threads(4);torch.cuda.set_per_process_memory_fraction(.7)
        train,tune,exposed,inputs,groups=p.load_data()
        # Replace only the embedding branch with the historical frozen MobileNet cache.
        for i in train+tune+exposed:
            raw=p.am.load_features(p.DATA,i['meta']);e=raw['embedding'].astype(np.float32)
            e/=np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
            i['features']['embedding']=np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]]).astype(np.float32)
        src=out/'source';src.mkdir()
        sources=[H/'run.py',CONTEXT/'run.py',CONTEXT/'config.yaml',p.H/'run.py',p.OLD/'ai50_model.py',p.OLD/'ai50_evaluate.py']
        for f in sources:
            dest=src/f'{sources.index(f):02d}_{f.name}';dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dest)
        patch=subprocess.check_output(['git','diff','--binary','HEAD','--',*[str(f.relative_to(R)) for f in sources]],cwd=R)
        (out/'dirty-dependencies.patch').write_bytes(patch)
        encoder=p.read(p.DATA/'features/extractor.json')
        p.dump(out/'protocol.json',{'at':p.now(),'jira':'S15P31E109-193','config':cfg,'inputs':inputs,'dataset_sha256':p.sha(p.DATA/'data/dataset.json'),
            'source_sha256':{str(f.relative_to(R)):p.sha(f) for f in sources},'dependency_patch_sha256':p.sha(out/'dirty-dependencies.patch'),
            'source_snapshot_map':{str(f.relative_to(R)):f'source/{sources.index(f):02d}_{f.name}' for f in sources},
            'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),
            'actual_encoder':encoder['encoder'],'encoder_weights_sha256':encoder['weights_sha256'],'dimension':576,
            'cache_manifest_sha256':p.sha(p.DATA/'features/manifest.json'),'cache_preprocessing':encoder,
            'oof_source':str(CONTEXT/'runs/contrast_v1/oof_proposal_scores.npz'),
            'oof_sha256':p.sha(CONTEXT/'runs/contrast_v1/oof_proposal_scores.npz'),
            'exposure':{'tune8':'previously_exposed_search','validation16':'previously_exposed_development','test4':'sealed','final':'sealed'},
            'new_encoder_forwards_this_search':0,'new_labels':0,'direct_api_calls':0,'runpod_calls':0,
            'runtime':{'gpu':torch.cuda.get_device_name(0),'torch':torch.__version__}})
        # Parent round provenance must agree exactly with this round's data.
        assert p.read(CONTEXT/'runs/contrast_v1/protocol.json')['inputs']==inputs
        with np.load(CONTEXT/'runs/contrast_v1/oof_proposal_scores.npz') as z:oof={i['id']:z[i['id']].copy() for i in train}
        previous=p.read(p.H/'runs/night_v1/results.json')['rows'][0]
        ckpath=p.H/'runs/night_v1/trials/trial001/checkpoint.pt';ck=torch.load(ckpath,map_location='cpu',weights_only=False)
        base=p.Head(len(ck['mean']),previous['spec']).cuda();base.load_state_dict(ck['state_dict'])
        stage1_tune,_=p.predict(base,tune,p.matrices(tune,'difference'),ck['mean'],ck['std'],repeats=1)
        baseline=p.metric(tune,stage1_tune,previous['selection']['threshold'],previous['selection']['nms_s'])
        p.dump(out/'baseline.json',baseline)
        c.save_report(out,rows,cfg,'MobileNet 문맥 비교 중')
        for window in ['short','all']:
            CURRENT_WINDOW=window
            for cap in [1,4]:
                modeldir=attempt/'models'/f'mobilenet_{window}_cap{cap}'
                model,mean,std,rec=c.verifier_fit(train,oof,'embedding',cap,104,modeldir,cfg,deadline)
                for combine in ['verifier','product']:
                    trial=f'm{len(rows)+1:03d}'
                    if (H/'STOP').exists():raise InterruptedError('User stop')
                    scores,speed=c.verifier_predict(model,tune,stage1_tune,'embedding',mean,std,cfg,combine)
                    selection=p.choose(tune,scores,p.read(p.H/'config.yaml'))
                    row={'id':trial,'family':f'mobilenet_{window}','window':window,'cap':cap,'combine':combine,'selection':selection,'speed':speed,
                         'receipt':rec,'model_dir':str(modeldir.relative_to(out)),'parent_trial':'contrast_v1/c014',
                         'hypothesis':'low-cost encoder plus explicit temporal contrast','falsification':'P/R loss or unacceptable cold encoder time'}
                    rows.append(row);trialdir=attempt/'trials'/trial;trialdir.mkdir(parents=True);p.dump(trialdir/'result.json',row);np.savez_compressed(trialdir/'scores.npz',**scores)
                    p.dump(out/'results.json',{'rows':rows});p.dump(out/'progress.json',{'research_state':'active','stage':'mobilenet_search','trial':trial,'at':p.now()})
                    c.save_report(out,rows,cfg,'MobileNet 문맥 비교 중')
                    print(trial,window,cap,combine,selection['micro']['3'],speed,flush=True)
                del model;torch.cuda.empty_cache()
        def rank(row):
            m=row['selection']['micro']['3'];return (m['precision']>=.6 and m['recall']>=.4,m['f1'],m['precision'])
        best=max(rows,key=rank);p.dump(out/'selection_freeze.json',{'at':p.now(),'best':best['id'],'promotion_allowed':False,'scope':'TRAIN tune8 only'})
        CURRENT_WINDOW=best['window'];vck=torch.load(out/best['model_dir']/f"step{cfg['verifier_steps']:04d}.pt",map_location='cpu',weights_only=False)
        model=c.Verifier(len(vck['mean']),32).cuda();model.load_state_dict(vck['state_dict'])
        stage1_exp,_=p.predict(base,exposed,p.matrices(exposed,'difference'),ck['mean'],ck['std'],repeats=1)
        scores,speed=c.verifier_predict(model,exposed,stage1_exp,'embedding',vck['mean'],vck['std'],cfg,best['combine'])
        report=p.metric(exposed,scores,best['selection']['threshold'],best['selection']['nms_s'])
        check=p.verify(exposed,scores,best['selection'])
        p.dump(out/'exposed_development.json',{'candidate':report,'baseline':p.metric(exposed,stage1_exp,previous['selection']['threshold'],previous['selection']['nms_s']),
             'speed':speed,'verification':check,'exposure':'previously_exposed_development_not_independent_test'})
        complete={'at':p.now(),'research_state':'active','round_status':'COMPLETE','end_reason':'method_round_complete_next_decision',
                  'best':best['id'],'trials':len(rows),'promotion_allowed':False,'test4_evaluated':False}
        c.save_report(out,rows,cfg,'MobileNet 회차 완료·연구 지속',complete)
        p.dump(out/'round_completion.json',complete);p.dump(attempt/'end.json',complete)
        p.dump(out/'research_state.json',{'research_state':'active','round_state':'complete','stop_condition':'explicit_user_stop'})
        p.dump(out/'progress.json',complete)
    except Exception:
        failure={'at':p.now(),'research_state':'active','attempt_status':'FAILED','traceback':traceback.format_exc()}
        p.dump(attempt/'failure.json',failure);p.dump(out/'progress.json',failure);raise

if __name__=='__main__':main()
