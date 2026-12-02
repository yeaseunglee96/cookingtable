"""Frozen AI-trained models on user-authorized personal human-review development16.

No fitting or threshold search on this cohort. CSV/review files remain untouched.
"""
import csv
import argparse
import importlib.util
from pathlib import Path
import shutil
import sys
import time
import traceback
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small

H=Path(__file__).resolve().parent;R=H.parents[2]
M=H.with_name('20261026_S15P31E109-193_mobile_context')
s=importlib.util.spec_from_file_location('human_parent',M/'run.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p,c=m.p,m.c


def annotations(row):
    for field,hashfield in [('annotation_path','annotation_sha256'),('review_path','review_sha256'),('audit_path','audit_sha256')]:
        assert p.sha(R/row[field])==row[hashfield],f'Input hash mismatch: {row["video_id"]}/{field}'
    with (R/row['annotation_path']).open(encoding='utf-8-sig',newline='') as f:
        segments=[{'start_s':float(x['start_s']),'end_s':float(x['end_s']),'label':x['label']} for x in csv.DictReader(f)]
    review=p.read(R/row['review_path'])
    record=next(x for x in review['videos'] if x['sha256']==row['oid'].removeprefix('sha256:'))
    a=record['annotation'];assert a['completed'] is True and a['author']==row['annotator']
    assert len(a['segments'])==len(segments)==int(row['segment_count'])
    for left,right in zip(a['segments'],segments):
        assert left['reviewed'] is True
        assert left['label']==right['label']
        assert all(abs(left[k]-right[k])<=.0011 for k in ['start_s','end_s']), 'CSV export precision differs beyond repository validator tolerance'
    assert all(x['start_s']>=0 and x['end_s']>x['start_s'] for x in segments)
    assert all(left['end_s']<=right['start_s']+1e-7 for left,right in zip(segments,segments[1:]))
    # Human annotations designate intervals; retain all explicitly shared internal
    # interval edges, including repeated identical text. Report text-change-only
    # sensitivity separately, never select whichever score is higher.
    shared=[right['start_s'] for left,right in zip(segments,segments[1:]) if abs(left['end_s']-right['start_s'])<1e-7]
    changed=[right['start_s'] for left,right in zip(segments,segments[1:]) if abs(left['end_s']-right['start_s'])<1e-7 and left['label']!=right['label']]
    meta={'duration_s':float(row['duration_s']),'segments':segments,'boundary_times_s':shared,'unknown_intervals_closed_s':[]}
    return meta,changed


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);args=ap.parse_args()
    out=H/'runs'/args.run;out.mkdir(parents=True,exist_ok=False)
    (out/'features').mkdir();(out/'source').mkdir()
    try:
        with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest=list(csv.DictReader(f))
        assert len(manifest)==16 and len({x['oid'] for x in manifest})==16
        metas={row['video_id']:annotations(row) for row in manifest}
        parent=M/'runs/mobile_v1'
        best=next(x for x in p.read(parent/'results.json')['rows'] if x['id']==p.read(parent/'selection_freeze.json')['best'])
        old=p.read(p.H/'runs/night_v1/results.json')['rows'][0]
        baseline_checkpoint=p.H/'runs/night_v1/trials/trial001/checkpoint.pt'
        verifier_checkpoint=parent/best['model_dir']/'step0800.pt'
        weights=M/'runtime/mobilenet_v3_small-047dcff4.pth'
        extractor_path=p.DATA/'extract_features.py'
        sys.path.insert(0,str(p.DATA))
        s=importlib.util.spec_from_file_location('human_exact_extractor',extractor_path)
        ex=importlib.util.module_from_spec(s);s.loader.exec_module(ex)
        source=[Path(__file__),M/'run.py',m.CONTEXT/'run.py',p.H/'run.py',p.OLD/'ai50_model.py',p.OLD/'ai50_evaluate.py',extractor_path]
        for k,f in enumerate(source):shutil.copyfile(f,out/'source'/f'{k:02d}_{f.name}')
        shutil.copyfile(R/'Dataset/manifest.csv',out/'manifest_snapshot.csv')
        protocol={'at':p.now(),'jira':'S15P31E109-193','cohort':'personal human-reviewed development16, selected from initial32 for label consistency per user',
                  'user_authorization':'2026-10-26: initial consistent labels should be used for early human review',
                  'exposure':'historically used development cohort; this frozen-model diagnostic adds exposure; not an independent final test',
                  'selection_bias':'consistency-selected16/32; source identity unknown for11; independent captures not assumed',
                  'training':'none on this cohort','threshold_selection':'frozen from AI-only tune8 before this evaluation',
                  'manifest_sha256':p.sha(R/'Dataset/manifest.csv'),'manifest_rows':manifest,
                  'reference_policy':'shared internal CSV interval edges; first/last clip edges excluded; gaps unlabeled and never negative; all CSV text/float times preserved',
                  'same_text_policy':'primary retains explicitly annotated interval edge; secondary removes identical-text adjacent joins',
                  'csv_review_time_tolerance_s':.0011,'reference_time_source':'original CSV floats, no resampling; existing tools/dataset/validate.py tolerance for CSV export rounding',
                  'feature_support':'previous/current decoded sample PTS hull; full support must be covered by union of human intervals',
                  'matching':'same deterministic maximum-cardinality one-to-one ±1/3/5s; primary ±3s',
                  'model_freeze':{'baseline_checkpoint_sha256':p.sha(baseline_checkpoint),'baseline_selection':old['selection'],
                                  'mobile_checkpoint_sha256':p.sha(verifier_checkpoint),'mobile_selection':best['selection'],
                                  'mobile_window':best['window'],'combine':best['combine'],'encoder_sha256':p.sha(weights)},
                  'source_sha256':{str(f.relative_to(R)):p.sha(f) for f in source},
                  'direct_api_calls':0,'runpod_calls':0,'new_label_changes':0,'declared_at_before_video_predictions':True}
        assert protocol['model_freeze']['encoder_sha256']==p.read(p.DATA/'features/extractor.json')['weights_sha256']
        p.dump(out/'protocol.json',protocol)
        p.dump(out/'progress.json',{'at':p.now(),'stage':'preflight_complete','research_state':'active'})
        torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
        startup=time.perf_counter()
        encoder=mobilenet_v3_small(weights=None)
        encoder.load_state_dict(torch.load(weights,map_location='cpu',weights_only=True))
        encoder=nn.Sequential(encoder.features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).cuda().to(memory_format=torch.channels_last).eval().requires_grad_(False)
        mean=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None]
        std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
        ck=torch.load(baseline_checkpoint,map_location='cpu',weights_only=False)
        base=p.Head(len(ck['mean']),old['spec']).cuda();base.load_state_dict(ck['state_dict']);base.eval()
        vck=torch.load(verifier_checkpoint,map_location='cpu',weights_only=False)
        verifier=c.Verifier(len(vck['mean']),32).cuda();verifier.load_state_dict(vck['state_dict']);verifier.eval()
        m.CURRENT_WINDOW=best['window'];c.descriptors=m.compact_descriptor
        cfg=p.read(m.CONTEXT/'config.yaml')
        with torch.inference_mode():encoder(torch.zeros(32,3,224,224,device='cuda').contiguous(memory_format=torch.channels_last))
        torch.cuda.synchronize();startup_s=time.perf_counter()-startup
        items=[];baseline_scores={};mobile_scores={};records=[]
        for row in manifest:
            if (H/'STOP').exists():raise InterruptedError('User stop between videos; caches retained')
            media=R/row['path'];id=row['video_id'];hashstart=time.perf_counter()
            assert media.stat().st_size==int(row['file_size'])
            assert p.sha(media)==row['oid'].removeprefix('sha256:'),f'Video OID mismatch: {id}'
            hash_s=time.perf_counter()-hashstart
            torch.cuda.reset_peak_memory_stats();torch.cuda.synchronize();begin=time.perf_counter()
            frames,times,decode_s,command=ex.decode(media)
            assert times[-1]<=float(row['duration_s'])+.1
            start=time.perf_counter();diff,valid=ex.spatial_difference(frames)
            d=np.column_stack([diff,valid]).astype(np.float32)
            dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
            difference_s=time.perf_counter()-start
            support=np.column_stack([np.r_[times[0],times[:-1]],times])
            meta,changed=metas[id]
            mask=p.am.interval_mask(support,meta)&valid
            bounds=p.am.eligible_boundaries(meta).tolist()
            torch.cuda.synchronize();start=time.perf_counter()
            with torch.inference_mode():
                xx=torch.from_numpy(np.clip((dx-ck['mean'])/ck['std'],-10,10).T.copy())[None].cuda()
                bscore=torch.sigmoid(base(xx))[0].cpu().numpy()
            torch.cuda.synchronize();stage1_s=time.perf_counter()-start
            torch.cuda.synchronize();start=time.perf_counter();chunks=[]
            with torch.inference_mode():
                for k in range(0,len(frames),32):
                    xx=torch.from_numpy(frames[k:k+32].copy()).permute(0,3,1,2).cuda().float()/255.
                    count=len(xx);xx=((xx-mean)/std).contiguous(memory_format=torch.channels_last)
                    if count<32:
                        padded=torch.zeros((32,3,224,224),device='cuda').contiguous(memory_format=torch.channels_last)
                        padded[:count]=xx;xx=padded
                    chunks.append(encoder(xx)[:count].cpu().numpy())
            torch.cuda.synchronize();encoder_s=time.perf_counter()-start
            raw_embedding=np.concatenate(chunks)
            e=raw_embedding/np.maximum(np.linalg.norm(raw_embedding,axis=1,keepdims=True),1e-8)
            item={'id':id,'original':row['oid'],'collection':row['source_group'],'meta':meta,'times':times,'duration':float(row['duration_s']),
                  'bounds':bounds,'mask':mask,'features':{'difference':dx,'embedding':np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])}}
            torch.cuda.synchronize();start=time.perf_counter()
            scores,_=c.verifier_predict(verifier,[item],{id:bscore},'embedding',vck['mean'],vck['std'],cfg,best['combine'])
            # Include output extraction in the measured compute scope.
            p.ev.peaks(times,bscore,mask,old['selection']['threshold'],old['selection']['nms_s'])
            p.ev.peaks(times,scores[id],mask,best['selection']['threshold'],best['selection']['nms_s'])
            torch.cuda.synchronize();confirm_s=time.perf_counter()-start;wall=time.perf_counter()-begin
            feature=out/'features'/f'{id}.npz'
            np.savez_compressed(feature,timestamps_s=times,embedding=raw_embedding,difference=diff,difference_valid=valid,support_intervals_s=support,
                                evaluation_mask=mask,baseline_scores=bscore,mobile_scores=scores[id])
            items.append(item);baseline_scores[id]=bscore;mobile_scores[id]=scores[id]
            record={'id':id,'media_sha256_verified':row['oid'],'hash_s_excluded':hash_s,'frames':len(times),'duration_s':item['duration'],
                    'eligible_samples':int(mask.sum()),'references':len(bounds),'feature_sha256':p.sha(feature),
                    'decode_s':decode_s,'difference_s':difference_s,'stage1_s':stage1_s,'encoder_s':encoder_s,'confirm_s':confirm_s,
                    'total_pipeline_s':wall,'rtf':wall/item['duration'],'peak_allocated_bytes':torch.cuda.max_memory_allocated(),
                    'decode_command':command,'actual_pts_first_last_s':[float(times[0]),float(times[-1])]}
            records.append(record);p.dump(out/'extraction_receipts.json',records)
            p.dump(out/'progress.json',{'at':p.now(),'stage':'extracting','completed':len(records),'total':len(manifest),'research_state':'active'})
            print('HUMAN_FROZEN',len(records),id,'refs',len(bounds),'rtf',round(record['rtf'],4),flush=True)
            del frames,chunks,raw_embedding,e
        def metrics(which):
            if which=='baseline':return p.metric(items,baseline_scores,old['selection']['threshold'],old['selection']['nms_s'])
            return p.metric(items,mobile_scores,best['selection']['threshold'],best['selection']['nms_s'])
        result={name:metrics(name) for name in ['baseline','mobile']}
        p.dump(out/'results.json',result)
        for i in items:i['bounds']=[t for t in metas[i['id']][1] if t in i['bounds']];i['meta']=dict(i['meta'],boundary_times_s=i['bounds'])
        p.dump(out/'label_change_only_sensitivity.json',{name:metrics(name) for name in ['baseline','mobile']})
        speed={'startup_model_load_and_warmup_s':startup_s,'weighted_rtf':sum(x['total_pipeline_s'] for x in records)/sum(x['duration_s'] for x in records),
               'scope':'full local file decode + difference + baseline TCN + fixed32 FP32 MobileNet + verifier + both NMS; hash/cache writes/model startup excluded',
               'driver_cache_flushed':False,'records':records}
        p.dump(out/'speed.json',speed)
        p.dump(out/'completion.json',{'at':p.now(),'round_status':'COMPLETE','research_state':'active','videos':len(records),'promotion_allowed':False,'final_test':False})
        print('HUMAN_RESULT',{name:result[name]['micro']['3'] for name in result},flush=True)
    except Exception:
        p.dump(out/'failure.json',{'at':p.now(),'research_state':'active','traceback':traceback.format_exc()})
        raise


if __name__=='__main__':main()
