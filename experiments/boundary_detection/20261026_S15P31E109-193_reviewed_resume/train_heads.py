"""Two preregistered small heads; no held-group labels in fitting or selection."""
import hashlib
from pathlib import Path
import random
import time
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
import run as core

def train_fold(out,fit,held,sigma):
    random.seed(193); np.random.seed(193); torch.manual_seed(193); torch.cuda.manual_seed_all(193)
    xs={}
    for i in fit+held:
        d=np.column_stack([i['difference'],i['valid']]).astype(np.float32)
        xs[i['id']]=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
    cat=np.concatenate([xs[i['id']][i['mask']] for i in fit])
    mean=cat.mean(0); std=np.maximum(cat.std(0),1e-4)
    spec={'features':'difference','width':16,'dilations':[1,2,4]}
    model=core.NS['Head'](len(mean),spec).cuda()
    opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.001)
    arrays=[]
    for i in fit:
        x=torch.from_numpy(np.clip((xs[i['id']]-mean)/std,-10,10).T.copy())[None].cuda()
        y=np.zeros(len(i['times']),np.float32)
        for t in i['bounds']: y=np.maximum(y,np.exp(-.5*((i['times']-t)/sigma)**2).astype(np.float32))
        arrays.append((x,torch.from_numpy(y).cuda(),torch.from_numpy(i['mask']).cuda()))
    positives=sum(float(y[m].sum().item()) for x,y,m in arrays); n=sum(int(m.sum().item()) for x,y,m in arrays)
    pw=min(8.,max(1.,(n-positives)/max(positives,1)))
    torch.cuda.reset_peak_memory_stats(); torch.cuda.synchronize(); start=time.perf_counter(); history=[]
    for step in range(300):
        x,y,mask=arrays[step%len(arrays)]
        opt.zero_grad(set_to_none=True)
        loss=F.binary_cross_entropy_with_logits(model(x)[0][mask],y[mask],pos_weight=torch.tensor(pw,device='cuda'))
        loss.backward(); nn.utils.clip_grad_norm_(model.parameters(),5.); opt.step()
        if (step+1)%100==0: history.append({'step':step+1,'loss':float(loss.item())})
    torch.cuda.synchronize(); elapsed=time.perf_counter()-start
    model.eval(); scored=[]
    with torch.inference_mode():
        for i in fit+held:
            x=torch.from_numpy(np.clip((xs[i['id']]-mean)/std,-10,10).T.copy())[None].cuda()
            score=torch.sigmoid(model(x))[0].cpu().numpy()
            scored.append({**i,'candidate':score})
    out.mkdir(parents=True,exist_ok=False)
    torch.save({'state_dict':model.cpu().state_dict(),'optimizer':opt.state_dict(),'mean':mean,'std':std,'spec':spec,'sigma':sigma,'step':300,'seed':193},out/'checkpoint.pt')
    np.savez_compressed(out/'scores.npz',**{i['id']:i['candidate'] for i in scored})
    config=[]
    for threshold in (.15,.25,.35,.45,.55,.65,.75):
        for gap in (2.,3.):
            m=core.metric(scored[:len(fit)],'candidate',threshold,gap)
            config.append(m)
    def rank(m):
        v=m['micro']['3']; feasible=v['precision']>=.6 and v['recall']>=.4
        # Inherited exploratory P/R constraints, never an approved deployment gate.
        return (feasible,v['f1'] if feasible else v['precision']*min(1.,v['recall']/.4),v['recall'],-m['nms_s'],m['threshold'])
    selected=max(config,key=rank)
    result=core.metric(scored[len(fit):],'candidate',selected['threshold'],selected['nms_s'])
    core.dump(out/'receipt.json',{'sigma':sigma,'seed':193,'steps':300,'fit_ids':[i['id'] for i in fit],'held_ids':[i['id'] for i in held],
        'normalization_fit_only':True,'positive_weight':pw,'train_s':elapsed,'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'history':history,
        'checkpoint_sha256':core.sha(out/'checkpoint.pt'),'scores_sha256':core.sha(out/'scores.npz'),
        'selected':{k:selected[k] for k in ('threshold','nms_s')},'fit_micro':selected['micro'],
        'fit_candidate_table':[{'threshold':m['threshold'],'nms_s':m['nms_s'],'micro':m['micro']} for m in config],
        'held_result':result,'checkpoint_resume_validated':False,'checkpoint_purpose':'completed-fold evidence; no RNG/dataloader resume contract claimed'})
    return result

def run(out,items,protocol,parent):
    assert torch.cuda.is_available()
    assert core.read(parent/'completion.json')['status']=='COMPLETE'
    torch.set_num_threads(4); torch.backends.cudnn.benchmark=False; torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False; torch.backends.cudnn.allow_tf32=False
    groups=sorted({i['group'] for i in items})
    core.dump(out/'training_protocol.json',{'declared_at':core.now(),'source_sha256':core.sha(__file__),'parent':str(parent.relative_to(core.R)),
        'parent_sha256':core.sha(parent/'group_cv.json'),'candidates':[{'sigma_s':x,'seed':193,'steps_per_fold':300} for x in (1.,1.5)],
        'hypothesis':'fixed AI-trained scores fail reviewed boundaries; limited human-supervised TCN with two soft target widths may reduce mismatch',
        'architecture':{'features':'92-dimensional spatial difference plus temporal first difference','width':16,'dilations':[1,2,4],'parameters':3857},
        'optimizer':'AdamW lr.001 weight_decay.001; gradclip5; weighted BCE positive weight fit-only cap8',
        'split':'leave-one-observed-source-group-out, unknown11 clips grouped together; fit-only normalization/targets/threshold selection',
        'selection':'fit-only thresholds .15/.25/.35/.45/.55/.65/.75 x NMS2/3; feasible P>=.6 R>=.4 then F1; fallback precision*min(1,R/.4), recall, smaller NMS,higher threshold; do not select model by held scores',
        'evaluation':'report both complete OOF predictions, ±1/3/5s, FP/min and short omissions, not independent final evaluation',
        'direct_api_calls':0,'runpod_calls':0,'promotion_allowed':False})
    shutil=__import__('shutil'); shutil.copyfile(__file__,out/'source'/'train_heads.py')
    results={}
    for sigma in (1.,1.5):
        combined=[]; folds=[]
        for n,group in enumerate(groups):
            if (core.H/'STOP').exists(): raise InterruptedError('local STOP before fold; previous folds preserved')
            fit=[i for i in items if i['group']!=group]; held=[i for i in items if i['group']==group]
            result=train_fold(out/f'sigma{sigma}'/f'fold{n:02}',fit,held,sigma)
            combined.extend(result['per_clip']); folds.append({'group':group,'result':result})
            core.dump(out/'progress.json',{'at':core.now(),'sigma':sigma,'fold_completed':n+1,'total_folds':len(groups),'status':'RUNNING'})
            print('TRAIN_FOLD',sigma,n+1,result['micro']['3'],flush=True)
        totals={str(t):core.NS['counts_metric'](*(sum(r['metrics'][str(t)][k] for r in combined) for k in ('tp','fp','fn'))) for t in (1,3,5)}
        short=sum(len(core.NS['short_boundaries'](i['meta'])) for i in items)
        missed=sum(sum(t in r['missed_s'] for t in core.NS['short_boundaries'](i['meta'])) for i in items for r in combined if i['id']==r['id'])
        results[str(sigma)]={'micro':totals,'folds':folds,'per_clip':combined,'short_reference_count':short,'short_missed':missed,'short_omission_rate':missed/short,
            'fp_per_eligible_minute':totals['3']['fp']/(sum(int(i['mask'].sum()) for i in items)/60)}
        core.dump(out/'trained_comparison.json',results)
    core.event(out,'training_comparison_complete',out/'trained_comparison.json',{'candidates':{k:v['micro']['3'] for k,v in results.items()},'promotion_allowed':False},validation_scope='reviewed-only development group-CV, one seed per candidate; local CUDA fit on cached difference features; no independent final evaluation/full decode/resume validation')
