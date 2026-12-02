"""Preregistered RTP-inspired parser vs identical-novelty local peaks.

Not UBoCo reproduction: fixed MobileNet features, no BoCo encoder training,
deterministic argmax, full-context margins, and internal LOGO calibration.
"""
import argparse
import json
from pathlib import Path
import shutil
import time
import traceback
import numpy as np
import torch
import run as core

def novelty_gpu(e,width):
    e=torch.from_numpy(e.astype(np.float32)).cuda()
    e=e/torch.linalg.vector_norm(e,dim=1,keepdim=True).clamp_min(1e-8)
    tsm=e@e.T
    sign=torch.tensor([1.]*width+[0.]+[-1.]*width,device='cuda')
    kernel=sign[:,None]*sign[None,:]/(4*width*width)
    # Two-dimensional diagonal convolution, with explicit zero padding.
    result=torch.nn.functional.conv2d(tsm[None,None],kernel[None,None],padding=width)[0,0].diagonal().cpu().numpy()
    return result

def recursive(scores,valid,width,delta):
    chosen=[]; stack=[(0,len(scores))]; nodes=[]
    while stack:
        lo,hi=stack.pop()
        possible=np.arange(lo+width,hi-width)
        possible=possible[valid[possible]]
        if len(possible)<3: continue
        values=scores[possible]; best=int(possible[np.argmax(values)])
        contrast=float(scores[best]-values.mean())
        nodes.append({'lo':lo,'hi':hi,'argmax':best,'max_minus_mean':contrast,'accepted':contrast>=delta})
        if contrast<delta: continue
        chosen.append(best); stack.extend([(best+1,hi),(lo,best)])
    return sorted(chosen),nodes

def run(out):
    assert core.read(core.H/'runs/trained_v1/completion.json')['status']=='COMPLETE'
    torch.set_num_threads(4); torch.backends.cudnn.benchmark=False; torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False; torch.backends.cudnn.allow_tf32=False
    assert torch.cuda.is_available()
    configs=[{'parser':p,'width':w,'delta':d} for p in ('local_peak','recursive') for w in (2,4,8) for d in (.005,.02)]
    prior=core.H/'runs/trained_v1/trained_comparison.json'
    protocol={'at':core.now(),'jira':'S15P31E109-193','phase':'paper_inspired_parser','schema_version':'1.0','method_version':'rtp_inspired_mobile_v1',
        'parent_path':str(prior.relative_to(core.R)),'parent_sha256':core.sha(prior),'source_sha256':core.sha(__file__),
        'hypothesis':'a training-free structural parser may avoid tiny fit-set weight overfit; recurrence may suppress duplicated motion peaks',
        'sources':[{'title':'UBoCo: Unsupervised Boundary Contrastive Learning for Generic Event Boundary Detection','authors':['Hyolim Kang','Jinwoo Kim','Taehyun Kim','Seon Joo Kim'],'year':2022,'venue':'CVPR',
            'url':'https://arxiv.org/html/2111.14799v2','read_scope':'abstract, sections3.1,3.2.1,3.2.2,4.2,4.4.2; no full supplementary or official code verification',
            'paper_claim':'RTP mines local TSM diagonal structure recursively; BoCo trains an encoder. This implementation is an adaptation, not reproduction.'}],
        'differences_from_paper':['fixed MobileNet576 cache instead of ResNet50/TSN plus trained encoder','no BoCo or pseudolabel encoder fitting','deterministic argmax instead of top-k sampling','full-window margins and explicit reviewed-support validity exclude padding-contaminated and annotation-gap positions','our finite window/delta family is development calibrated; paper hyperparameters not reproduced'],
        'configs':configs,'budget':'12 parser configs x16 cached clips;6 leave-group-out selections per parser family; no training or model download',
        'selection':'outer-excluded fit scores only: P>=.6/R>=.4 then F1; fallback precision*min(1,R/.4),recall,smaller width,larger delta',
        'support':'same base evaluation mask, plus parser must have its entire ±width observed PTS window covered by reviewed annotation; refs286 remain in FN denominator',
        'same_signal_ablation':'local_peak and recursive use exactly same per-width novelty; local mean+delta and NMS3 vs recursive node mean+delta splitting',
        'exposure':'already exposed human development16; LOGO internal robustness, not an independent final test','final_test_opened':False,'promotion_allowed':False,
        'direct_api_calls':0,'agy_calls':0,'runpod_calls':0,'precision':'FP32 CUDA TSM; TF32 disabled','environment_parent':'runs/diagnostic_v3/environment.json',
        'stop':'one complete finite sweep; stop on input/CUDA failure or local STOP between clips; no extra thresholds after observing held outputs'}
    core.dump(out/'protocol.json',protocol)
    (out/'source').mkdir(); shutil.copyfile(__file__,out/'source'/'paper_phase.py'); shutil.copyfile(core.__file__,out/'source'/'run.py')
    items,frozen=core.load(out,True)
    core.dump(out/'environment.json',{'torch':torch.__version__,'cuda':torch.version.cuda,'device':torch.cuda.get_device_name(0),'TF32':False,'new_packages':0})
    core.event(out,'paper_method_started',out/'protocol.json',{'method_version':protocol['method_version'],'configs':12})
    scores={}; support={}; compute=[]
    for i in items:
        if (core.H/'STOP').exists(): raise InterruptedError('local STOP before clip')
        with np.load(core.FROZEN/'features'/(i['id']+'.npz')) as z: embedding=z['embedding'].copy()
        for w in (2,4,8):
            torch.cuda.synchronize(); start=time.perf_counter(); score=novelty_gpu(embedding,w); torch.cuda.synchronize()
            elapsed=time.perf_counter()-start
            spans=np.column_stack([i['times'][np.maximum(0,np.arange(len(score))-w)],i['times'][np.minimum(len(score)-1,np.arange(len(score))+w)]])
            valid=i['mask']&core.NS['interval_mask'](spans,i['meta'])
            valid[:w]=False;valid[-w:]=False
            scores[(i['id'],w)]=score; support[(i['id'],w)]=valid
            compute.append({'id':i['id'],'width':w,'novelty_cuda_s':elapsed,'valid_context_samples':int(valid.sum())})
    predictions={}; trees={}
    for n,cfg in enumerate(configs):
        current=[]
        for i in items:
            raw=scores[(i['id'],cfg['width'])]; valid=support[(i['id'],cfg['width'])]
            if cfg['parser']=='recursive':
                indices,nodes=recursive(raw,valid,cfg['width'],cfg['delta']); trees[f'{n}_{i["id"]}']=nodes
                selected=np.full(len(raw),-1.,np.float32);selected[indices]=1.
            else:
                threshold=float(raw[valid].mean()+cfg['delta']) if valid.any() else float('inf')
                times=core.NS['peaks'](i['times'],raw,valid,threshold,3.)
                selected=np.full(len(raw),-1.,np.float32)
                for t in times: selected[np.argmin(abs(i['times']-t))]=1.
            current.append({**i,'method_score':selected,'method_config':cfg})
        predictions[n]=current
    core.dump(out/'compute_receipts.json',compute)
    core.dump(out/'recursion_trace.json',trees)
    core.dump(out/'all_candidate_predictions.json',[{'config':cfg,'result':core.metric(predictions[n],'method_score',.5,1.)} for n,cfg in enumerate(configs)])
    result={};groups=sorted({i['group'] for i in items})
    for family in ('local_peak','recursive'):
        combined=[];folds=[]
        for group in groups:
            ids=[n for n,cfg in enumerate(configs) if cfg['parser']==family]; choices=[]
            for n in ids:
                fit=[i for i in predictions[n] if i['group']!=group]
                m=core.metric(fit,'method_score',.5,1.)['micro']['3'];cfg=configs[n]
                feasible=m['precision']>=.6 and m['recall']>=.4
                key=(feasible,m['f1'] if feasible else m['precision']*min(1.,m['recall']/.4),m['recall'],-cfg['width'],cfg['delta'])
                choices.append((key,n,m))
            key,n,m=max(choices,key=lambda x:x[0]); held=[i for i in predictions[n] if i['group']==group]
            r=core.metric(held,'method_score',.5,1.);combined.extend(r['per_clip'])
            folds.append({'held_group':group,'fit_ids':[i['id'] for i in items if i['group']!=group],'held_ids':[i['id'] for i in held],
                          'selected':configs[n],'fit_metric':m,'held_result':r,'fit_candidate_table':[{'config':configs[x],'metric':v} for k,x,v in choices]})
        totals={str(t):core.NS['counts_metric'](*(sum(r['metrics'][str(t)][k] for r in combined) for k in ('tp','fp','fn'))) for t in (1,3,5)}
        short=sum(len(core.NS['short_boundaries'](i['meta'])) for i in items)
        missed=sum(sum(t in r['missed_s'] for t in core.NS['short_boundaries'](i['meta'])) for i in items for r in combined if i['id']==r['id'])
        result[family]={'micro':totals,'folds':folds,'per_clip':combined,'short_reference_count':short,'short_missed':missed,'short_omission_rate':missed/short,
            'fp_per_eligible_minute':totals['3']['fp']/(sum(int(i['mask'].sum()) for i in items)/60)}
    core.dump(out/'results.json',result)
    core.event(out,'paper_method_complete',out/'results.json',{'metrics':{k:v['micro']['3'] for k,v in result.items()},'promotion_allowed':False},validation_scope='paper-inspired adaptation on fixed cached MobileNet features; not UBoCo reproduction; development16 LOGO only')
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','phase':'paper_inspired_parser','research_complete':False,'promotion_allowed':False})
    print(json.dumps({k:v['micro']['3'] for k,v in result.items()}))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args(); assert Path(a.run).name==a.run
    out=core.H/'runs'/a.run;out.mkdir(parents=True,exist_ok=False)
    try: run(out)
    except Exception:
        core.dump(out/'failure.json',{'at':core.now(),'status':'FAILED','traceback':traceback.format_exc()});raise
