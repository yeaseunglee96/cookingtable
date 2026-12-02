"""Preregister additional AI-selected methods before seeing human frozen results."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import time
import numpy as np
import torch

H=Path(__file__).resolve().parent;R=H.parents[2]
s=importlib.util.spec_from_file_location('followup_human',H/'evaluate.py')
h=importlib.util.module_from_spec(s);s.loader.exec_module(h)
p,c,m=h.p,h.c,h.m
V=H.with_name('20261026_S15P31E109-193_video_context')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['prepare','run']);args=ap.parse_args()
    out=H/'runs/frozen_followup_v1';parent=H/'runs/frozen_v3'
    paths={'original_balance':m.H/'runs/obal_v2','soft150':m.H/'runs/soft150_v1','global_segments':V/'runs/global_segments_fine_v1'}
    sources=[Path(__file__),H/'evaluate.py',m.H/'run.py',m.CONTEXT/'run.py',V/'global_segments.py',p.H/'run.py',p.OLD/'ai50_model.py',p.OLD/'ai50_evaluate.py']
    if args.mode=='prepare':
        assert not (parent/'results.json').exists(),'Must preregister before opening parent human result'
        out.mkdir(exist_ok=False);(out/'source').mkdir()
        frozen={}
        for name,d in paths.items():
            best_id=p.read(d/'selection_freeze.json')['best']
            best=next(x for x in p.read(d/'results.json')['rows'] if x['id']==best_id)
            blob=d/'train_pca.npz' if name=='global_segments' else d/best['model_dir']/'step0800.pt'
            frozen[name]={'source_run':str(d.relative_to(R)),'selected_id':best_id,'selection':best,
                          'blob_path':str(blob.relative_to(R)),'blob_sha256':p.sha(blob),
                          'protocol_sha256':p.sha(d/'protocol.json')}
        protocol={'at':p.now(),'scope':'same human development16; additional methods preregistered before parent metrics exist',
                  'selection':'all model/penalty/threshold/NMS decisions fixed on AI-only tune8; no new human fit or selection',
                  'methods':frozen,'parent_protocol_sha256':p.sha(parent/'protocol.json'),
                  'source_sha256':{str(f.relative_to(R)):p.sha(f) for f in sources},
                  'new_encoder_forwards':0,'direct_api_calls':0,'runpod_calls':0,'final_test':False}
        for k,f in enumerate(sources):shutil.copyfile(f,out/'source'/f'{k:02d}_{f.name}')
        p.dump(out/'protocol.json',protocol)
        print('HUMAN_FOLLOWUP_PREREGISTERED',list(frozen),flush=True);return
    assert (parent/'completion.json').exists(),'Wait for main frozen evaluation to finish; no compute contention'
    assert not (out/'completion.json').exists(),'Immutable followup already completed'
    protocol=p.read(out/'protocol.json')
    assert p.sha(parent/'protocol.json')==protocol['parent_protocol_sha256']
    for path,digest in protocol['source_sha256'].items():assert p.sha(R/path)==digest,'Source changed since preregistration'
    for method in protocol['methods'].values():assert p.sha(R/method['blob_path'])==method['blob_sha256']
    torch.set_num_threads(4)
    manifest=p.read(parent/'protocol.json')['manifest_rows']
    receipts={r['id']:r for r in p.read(parent/'extraction_receipts.json')}
    items=[];stage1={}
    for row in manifest:
        id=row['video_id'];meta,changed=h.annotations(row)
        file=parent/'features'/f'{id}.npz';assert p.sha(file)==receipts[id]['feature_sha256']
        with np.load(file) as z:
            e=z['embedding'].copy();e/=np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
            d=np.column_stack([z['difference'],z['difference_valid']]).astype(np.float32)
            dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
            item={'id':id,'original':row['oid'],'collection':row['source_group'],'meta':meta,'times':z['timestamps_s'].copy(),
                  'duration':float(row['duration_s']),'bounds':p.am.eligible_boundaries(meta).tolist(),'mask':z['evaluation_mask'].copy(),
                  'features':{'difference':dx,'embedding':np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])}}
            stage1[id]=z['baseline_scores'].copy()
        items.append(item)
    results={};cfg=p.read(m.CONTEXT/'config.yaml');c.descriptors=m.compact_descriptor
    for name in ['original_balance','soft150']:
        if (H/'STOP').exists():raise InterruptedError('User stop between methods')
        method=protocol['methods'][name];best=method['selection'];m.CURRENT_WINDOW=best['window']
        ck=torch.load(R/method['blob_path'],map_location='cpu',weights_only=False)
        model=c.Verifier(len(ck['mean']),32).cuda();model.load_state_dict(ck['state_dict'])
        scores,speed=c.verifier_predict(model,items,stage1,'embedding',ck['mean'],ck['std'],cfg,best['combine'])
        metrics=p.metric(items,scores,best['selection']['threshold'],best['selection']['nms_s'])
        results[name]={'candidate':metrics,'speed':speed}
        np.savez_compressed(out/f'{name}_scores.npz',**scores)
        p.dump(out/'results.json',results)
        print('HUMAN_FOLLOWUP',name,metrics['micro']['3'],flush=True)
        del model;torch.cuda.empty_cache()
    if (H/'STOP').exists():raise InterruptedError('User stop before global method')
    s=importlib.util.spec_from_file_location('followup_dp',V/'global_segments.py')
    dp=importlib.util.module_from_spec(s);s.loader.exec_module(dp)
    method=protocol['methods']['global_segments'];best=method['selection']
    with np.load(R/method['blob_path']) as z:mean=z['mean'].copy();projection=z['projection'].copy();scale=float(z['scale'])
    predictions={};elapsed=[]
    for i in items:
        start=time.perf_counter()
        e=i['features']['embedding'][:,:576].astype(np.float64)
        # Original PCA fit used float64 normalization; reconstruct directly from
        # saved raw embedding to avoid normalization-rounding drift.
        with np.load(parent/'features'/f"{i['id']}.npz") as z:
            e=z['embedding'].astype(np.float64);e/=np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
        x=(e-mean)@projection/scale
        valid=np.flatnonzero(i['mask']);blocks=np.split(valid,np.where((np.diff(valid)>1)|(np.diff(i['times'][valid])>1.5))[0]+1)
        cuts=[]
        for block in blocks:
            if not len(block):continue
            if len(block)>6000:raise RuntimeError('DP_SAMPLE_SAFETY_LIMIT_EXCEEDED')
            local,_=dp.optimal_segments(x[block],best['penalty'],best['min_length_samples'])
            cuts.extend(int(block[k]) for k in local)
        predictions[i['id']]=cuts;elapsed.append(time.perf_counter()-start)
    metrics=dp.evaluate(items,predictions)
    results['global_segments']={'candidate':metrics,'speed':{'wall_s':sum(elapsed),'rtf':sum(elapsed)/sum(i['duration'] for i in items),
                                  'scope':'cached raw embedding read + normalization/PCA + CPU DP; no decode/encoder'}}
    p.dump(out/'raw_global_cuts.json',{i['id']:[float(i['times'][k]) for k in predictions[i['id']]] for i in items})
    p.dump(out/'results.json',results)
    p.dump(out/'completion.json',{'at':p.now(),'research_state':'active','round_status':'COMPLETE','methods':list(results),'promotion_allowed':False})
    print('HUMAN_FOLLOWUP','global_segments',metrics['micro']['3'],flush=True)


if __name__=='__main__':main()
