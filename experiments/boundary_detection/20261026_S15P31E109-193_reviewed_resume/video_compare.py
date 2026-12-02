"""Bounded8-original frozen video-representation vs matched-frame2D control.

One extraction,12gate configurations total, no training. Never mixed with16clip scores.
"""
import argparse
import csv
from pathlib import Path
import shutil
import time
import traceback
import numpy as np
import torch
import torchvision
from torchvision.models import mobilenet_v3_small
import run as core
import video_smoke as v

def raw_clip(frames,times,center,meta):
    targets=np.linspace(center-.5,center+.5,16)
    if targets[0]<times[0] or targets[-1]>times[-1]:return None,None,'clip_edge'
    first=int(np.argmin(abs(times-targets[0])))
    indices=np.arange(first,first+16)
    if indices[-1]>=len(times):return None,None,'clip_edge'
    pts=times[indices]
    if not core.NS['interval_mask'](np.array([[pts[0],pts[-1]]]),meta)[0]:return None,None,'outside_reviewed_coverage'
    assert len(set(indices))==16 and np.max(abs(pts-targets))<.04
    # Exact same RGB center crop112 goes to both backbones; normalizers differ.
    y=(128-112)//2;x=(171-112)//2
    return frames[indices,y:y+112,x:x+112].copy(),pts,None

def encode(out,items,bp,model,mobile,batch):
    receipts=[];all_desc={};means=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None];std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
    vm=torch.tensor([.43216,.394666,.37645],device='cuda')[None,:,None,None,None];vs=torch.tensor([.22803,.22145,.216989],device='cuda')[None,:,None,None,None]
    for count,i in enumerate(items):
        if (core.H/'STOP').exists():raise InterruptedError('STOP before video')
        begin=time.perf_counter();frames,times,decode_s=v.decode(i['media'],out,i['id']);n=len(bp[i['id']])
        valid=np.zeros((n,2,2),bool);pts=np.zeros((n,2,2,16),np.float64);r3=np.zeros((n,2,2,512),np.float32);m2=np.zeros((n,2,2,576),np.float32)
        tasks=[];invalid=[]
        for k,t in enumerate(bp[i['id']]):
            for j,offset in enumerate((1.5,3.)):
                for side,center in enumerate((t-offset,t+offset)):
                    clip,span,reason=raw_clip(frames,times,center,i['meta'])
                    if clip is None:invalid.append({'candidate_s':t,'offset_s':offset,'side':side,'reason':reason});continue
                    tasks.append((k,j,side,clip));valid[k,j,side]=True;pts[k,j,side]=span
        # tasks hold only112crops, not repeated full-resolution frames.
        rtime=mtime=0.;torch.cuda.reset_peak_memory_stats()
        for start in range(0,len(tasks),batch):
            if start%50==0 and (core.H/'STOP').exists():raise InterruptedError('STOP at feature batch boundary')
            part=tasks[start:start+batch];a=np.stack([x[3] for x in part])
            torch.cuda.synchronize();clock=time.perf_counter()
            x=torch.from_numpy(a).permute(0,4,1,2,3).cuda().float()/255.
            with torch.inference_mode():y=model((x-vm)/vs).cpu().numpy()
            torch.cuda.synchronize();rtime+=time.perf_counter()-clock
            torch.cuda.synchronize();clock=time.perf_counter()
            xx=x.permute(0,2,1,3,4).reshape(-1,3,112,112).contiguous(memory_format=torch.channels_last)
            with torch.inference_mode():z=mobile((xx-means)/std).reshape(len(part),16,576).mean(1).cpu().numpy()
            torch.cuda.synchronize();mtime+=time.perf_counter()-clock
            for entry,yr,zm in zip(part,y,z):k,j,side,_=entry;r3[k,j,side]=yr;m2[k,j,side]=zm
        target=out/'features'/(i['id']+'.npz');target.parent.mkdir(exist_ok=True)
        np.savez_compressed(target,candidates_s=bp[i['id']],r3d_embedding=r3,matched112_mobile_embedding=m2,clip_valid=valid,clip_actual_pts_s=pts,decode_actual_pts_s=times)
        desc={}
        for name,features in [('r3d',r3),('matched112_mobile',m2)]:
            norm=features/np.maximum(np.linalg.norm(features,axis=-1,keepdims=True),1e-8)
            desc[name]=1-(norm[:,:,0]*norm[:,:,1]).sum(-1)
        desc['valid']=valid.all(-1);all_desc[i['id']]=desc
        rec={'id':i['id'],'oid':i['oid'],'candidate_count':n,'clips_encoded':len(tasks),'decoded_frames':len(times),'decode_s':decode_s,
            'r3d_forward_and_input_output_s':rtime,'matched2d_forward_and_input_output_s':mtime,'wall_decode_both_encoders_cache_s':time.perf_counter()-begin,
            'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'feature_sha256':core.sha(target),'invalid_contexts':invalid,'decode_pts_first_last_s':times[[0,-1]].tolist()}
        receipts.append(rec);core.dump(out/'extraction_receipts.json',receipts)
        core.dump(out/'progress.json',{'at':core.now(),'state':'RUNNING','completed':count+1,'total':len(items),'unit':'hydrated_originals','last_completed_id':i['id']})
        # live status is a mutable current observation, not an immutable run metric.
        core.dump(core.H/'live_status.json',{'schema_version':'1.0','updated_at':core.now(),'role':'model_research','phase':'video_compare_v1_extraction','state':'RUNNING',
            'current_action':'가용 원본8편에서 고정 R3D18과 동일 RGB창2D 대조 특징을 한 번씩 추출 중','run_id':out.name,
            'progress':{'completed':count+1,'total':len(items),'unit':'원본 영상'},'latest_result':None,
            'evidence_paths':[str((out/'protocol.json').relative_to(core.H)),str((out/'extraction_receipts.json').relative_to(core.H))],
            'next_action':'동일8편 baseline/rescue 및12개 제한 gate를 source그룹 제외 비교','limitations':['16편 전체 결과와 분리한 가용8편 pilot','오프라인 미래 문맥·기존보다 높은 프레임 예산','원논문 모델 재현 아님·최종평가 봉인']})
        print('VIDEO_EXTRACTED',count+1,i['id'],'clips',len(tasks),'wall',round(rec['wall_decode_both_encoders_cache_s'],2),flush=True)
        del frames,tasks
    return all_desc,receipts

def main(out,supersedes=None):
    smoke=core.H/'runs/video_encoder_smoke_v1';assert core.read(smoke/'completion.json')['status']=='COMPLETE'
    batch=core.read(smoke/'smoke.json')['chosen_batch'];assert batch in (1,2)
    items,frozen=core.load(out,True)
    checks=core.read(out/'input_checks.json');available={x['id'] for x in checks if x['media_sha256'] is not None};items=[i for i in items if i['id'] in available];assert len(items)==8
    with (core.R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest={r['video_id']:r for r in csv.DictReader(f)}
    for i in items:i['media']=core.R/manifest[i['id']]['path']
    parent_path=core.H/'runs/paper_rescue_v1/results.json';parent=core.read(parent_path)
    bp={i['id']:i['predictions_s'] for i in parent['per_clip'] if i['id'] in available}
    gates=[{'representation':name,'offset_s':offset,'q':q} for name in ('matched112_mobile','r3d') for offset in (1.5,3.) for q in (.05,.1,.2)]
    protocol={'at':core.now(),'schema_version':'1.0','method_metadata_version':'1.0','jira':'S15P31E109-193','method_version':'frozen_video_representation_filter_v1',
        'source_sha256':core.sha(__file__),'helper_source_sha256':core.sha(v.__file__),'parent_run_id':'paper_rescue_v1','parent_artifact_hash':core.sha(parent_path),
        'supersedes_failed_run_id':supersedes,'failed_attempt_hash':core.sha(core.H/'runs'/supersedes/'failure.json') if supersedes else None,
        'fallback_parent_id':'paper_rescue_v1','selection_reason':'case-driven delayed proxy gate failed; test pretrained spatial-temporal representation with matched-RGB frame2D control',
        'literature':'EfficientGEBD arxiv2407.12622v1 sections2.2.2/2.2.3/2.3 motivate temporal+spatial encoding; R3D18 is a different frozen architecture, not EfficientGEBD reproduction',
        'subset':[{'id':i['id'],'oid':i['oid'],'group':i['group'],'review_path':i['review_path']} for i in items],
        'subset_reason':'only8 already hydrated originals;8pointer clips excluded before extraction; do not compare these8metrics with16clip pooled scores',
        'reference_policy':'explicit reviewed:true only; original286cohort subset refs, gaps and full context covered; first/last excluded',
        'gates':gates,'budget':'one NVDEC extraction per8originals; all parent rescue candidate positions x2offsets x2sides x16frames;12fixed gates x3observedsource folds; batch1 smoke passed then batch2; no new training',
        'sampling':'nearest start to center-.5s, then16consecutive selected actual-PTS frames; max desired-grid error<.04s and all distinct; requested15fps approx14.985/15actual; no clamped clips, invalid context keeps parent prediction',
        'preprocessing':'same FFmpeg bilinear171x128 then center112 RGB crop for2D/3D; official R3D mean/std; ImageNet MobileNet mean/std with frame-feature mean',
        'control_limitations':'matched112 MobileNet is nonstandard112input (usual224) used only as matched-pixel control; backbone capacity/pretraining/normalization differ, cannot isolate temporal convolution causally',
        'selection':'each representation separately: fit-only quantile .05/.10/.20 of valid candidate pre/post cosine distance; fitprecision >= parentfitP+.02 and recall>=fixedMobilefitR; choose precision thenF1 thenrecall stableorder; else parentfallback',
        'invalid_policy':'clipedge/gap unavailable context retains parent prediction, not treated as a measured score or removed reference',
        'matching':'same maximum-cardinality one-to-one±1/3/5s, full subset FN denominator; FP/min base eligible1fps mask',
        'offline_latency':'needs future up to3.5s plus nearest-frame jitter, additional dense decoding/encoder compute not equal to cached1fps cost',
        'exposure':'already exposed development subset; fitpolicy in-sample; source unknown grouped; not independent final evaluation','promotion_allowed':False,'final_test_opened':False,'paid_calls':0}
    core.dump(out/'protocol.json',protocol);(out/'source').mkdir();shutil.copyfile(__file__,out/'source'/'video_compare.py');shutil.copyfile(v.__file__,out/'source'/'video_smoke.py')
    selection=frozen['model_freeze']['mobile_selection']
    fixed=core.metric(items,'mobile',selection['threshold'],selection['nms_s'])
    parent_items=[]
    for i in items:
        ys=np.full(len(i['times']),-1.,np.float32)
        for t in bp[i['id']]:ys[np.argmin(abs(i['times']-t))]=1.
        parent_items.append({**i,'combined':ys})
    parent_subset=core.metric(parent_items,'combined',.5,1.)
    core.dump(out/'frozen_subset_baselines.json',{'fixed_mobile':fixed,'ungated_rescue':parent_subset})
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    start=time.perf_counter();model,transform=v.load_model(out)
    mobile_path=Path('C:/Users/SSAFY/.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth')
    assert core.sha(mobile_path)==frozen['model_freeze']['encoder_sha256']
    mobile=mobilenet_v3_small(weights=None);mobile.load_state_dict(torch.load(mobile_path,map_location='cpu',weights_only=True));mobile=torch.nn.Sequential(mobile.features,torch.nn.AdaptiveAvgPool2d(1),torch.nn.Flatten(1)).cuda().eval().requires_grad_(False)
    with torch.inference_mode():model(torch.zeros(batch,3,16,112,112,device='cuda'));mobile(torch.zeros(batch*16,3,112,112,device='cuda'))
    torch.cuda.synchronize();startup=time.perf_counter()-start
    core.dump(out/'environment.json',{'device':torch.cuda.get_device_name(0),'torch':torch.__version__,'torchvision':torchvision.__version__,'cuda':torch.version.cuda,
        'batch':batch,'dtype':'FP32','tf32':False,'model_load_and_warmup_s':startup,'ffmpeg_path':str(v.FF),'ffmpeg_sha256':core.sha(v.FF),'mobile_sha256':core.sha(mobile_path)})
    core.event(out,'video_representation_started',out/'protocol.json',{'subset_count':8,'batch':batch,'gate_count':12})
    desc,receipts=encode(out,items,bp,model,mobile,batch)
    groups=sorted({i['group'] for i in items});results={}
    for representation in ('matched112_mobile','r3d'):
        folds=[];combined=[]
        for group in groups:
            fit=[i for i in items if i['group']!=group];held=[i for i in items if i['group']==group]
            parentfit=core.metric([i for i in parent_items if i['group']!=group],'combined',.5,1.)['micro']['3']
            basefit=core.metric(fit,'mobile',selection['threshold'],selection['nms_s'])['micro']['3'];options=[]
            for cfg in [None]+[g for g in gates if g['representation']==representation]:
                threshold=None
                if cfg:
                    j=0 if cfg['offset_s']==1.5 else 1
                    values=np.concatenate([desc[i['id']][representation][:,j][desc[i['id']]['valid'][:,j]] for i in fit])
                    threshold=float(np.quantile(values,cfg['q'])) if len(values) else None
                scored=[]
                for i in items:
                    y=np.full(len(i['times']),-1.,np.float32)
                    for k,t in enumerate(bp[i['id']]):
                        keep=cfg is None or threshold is None or not desc[i['id']]['valid'][k,j] or desc[i['id']][representation][k,j]>=threshold
                        if keep:y[np.argmin(abs(i['times']-t))]=1.
                    scored.append({**i,'combined':y})
                fitresult=core.metric([i for i in scored if i['group']!=group],'combined',.5,1.)
                heldresult=core.metric([i for i in scored if i['group']==group],'combined',.5,1.)
                options.append({'config':cfg,'threshold':threshold,'fit_result':fitresult,'held_result':heldresult})
            feasible=[(o['fit_result']['micro']['3']['precision'],o['fit_result']['micro']['3']['f1'],o['fit_result']['micro']['3']['recall'],-n,n) for n,o in enumerate(options[1:],1)
                if o['fit_result']['micro']['3']['precision']>=parentfit['precision']+.02 and o['fit_result']['micro']['3']['recall']>=basefit['recall']]
            selected=max(feasible)[-1] if feasible else 0;o=options[selected];combined.extend(o['held_result']['per_clip'])
            folds.append({'held_group':group,'fit_ids':[i['id'] for i in fit],'held_ids':[i['id'] for i in held],'selected':o['config'],'selected_threshold':o['threshold'],
                          'selection_reason':'fitconstraints_satisfied' if feasible else'no_feasible_gate_parent_fallback','fallback_parent_id':'paper_rescue_v1','parent_artifact_hash':core.sha(parent_path),
                          'parentfit':parentfit,'fixedfit':basefit,'all_options':options})
        totals={str(t):core.NS['counts_metric'](*(sum(r['metrics'][str(t)][k] for r in combined) for k in ('tp','fp','fn'))) for t in (1,3,5)}
        short=sum(len(core.NS['short_boundaries'](i['meta'])) for i in items);missed=sum(sum(t in r['missed_s'] for t in core.NS['short_boundaries'](i['meta'])) for i in items for r in combined if i['id']==r['id'])
        results[representation]={'micro':totals,'folds':folds,'per_clip':combined,'short_reference_count':short,'short_missed':missed,'short_omission_rate':missed/short,
            'fp_per_eligible_minute':totals['3']['fp']/(sum(int(i['mask'].sum()) for i in items)/60)}
    core.dump(out/'results.json',results)
    core.dump(out/'progress.json',{'at':core.now(),'state':'COMPLETE','completed':8,'total':8,'unit':'hydrated_originals'})
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','phase':'video8_frozen_representations','research_complete':False,'promotion_allowed':False})
    core.event(out,'video_representation_complete',out/'results.json',{'metrics':{k:v['micro']['3'] for k,v in results.items()},'subset_count':8,'promotion_allowed':False},validation_scope='fresh NVDEC and paired clips on8hydrated originals, pretrained video vs matched1122D features with fitpolicy LOGO; not16clip result or independent final evaluation')
    print('VIDEO_RESULT',{k:v['micro']['3'] for k,v in results.items()})

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--supersedes');a=ap.parse_args();assert Path(a.run).name==a.run
    out=core.H/'runs'/a.run;out.mkdir(parents=True,exist_ok=False)
    try:main(out,a.supersedes)
    except Exception:
        core.dump(out/'failure.json',{'at':core.now(),'status':'FAILED','traceback':traceback.format_exc()});raise
