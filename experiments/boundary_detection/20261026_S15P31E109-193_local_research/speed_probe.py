"""Fresh local-file decode -> exact difference extraction -> GPU head -> peaks.

Only the difference-only baseline is measured here. No new labels or test data.
"""
import argparse
import importlib.util
import sys
import time
from pathlib import Path
import numpy as np
import torch
import run as r

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);args=p.parse_args()
    out=r.H/'runs'/args.run
    assert (out/'completion.json').exists(),'Avoid overlapping training and speed measurements'
    target=out/'speed_probe.json';assert not target.exists(),'Preserve historical measurements'
    sys.path.insert(0,str(r.DATA))
    spec=importlib.util.spec_from_file_location('r193_exact_extractor',r.DATA/'extract_features.py')
    extractor=importlib.util.module_from_spec(spec);spec.loader.exec_module(extractor)
    rows=r.read(out/'results.json')['rows'];base=rows[0];assert base['spec']['features']=='difference'
    ck=torch.load(out/'trials'/base['id']/'checkpoint.pt',map_location='cpu',weights_only=False)
    model=r.Head(len(ck['mean']),base['spec']).cuda().eval();torch.set_num_threads(4)
    ds=r.read(r.DATA/'data/dataset.json');pool=sorted([m for m in ds['videos'] if m['split']=='train'],key=lambda m:m['duration_s'])
    selected=[pool[0],pool[len(pool)//2],pool[-1]];records=[]
    for m in selected:
        media=r.DATA/m['media_path'];torch.cuda.synchronize();start=time.perf_counter()
        frames,times,decode_s,cmd=extractor.decode(media)
        t=time.perf_counter();features,valid=extractor.spatial_difference(frames);feature_s=time.perf_counter()-t
        d=np.column_stack([features,valid]).astype(np.float32)
        x=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]]).astype(np.float32)
        t=time.perf_counter()
        with torch.inference_mode():
            normalized=np.clip((x-ck['mean'])/ck['std'],-10,10).T.copy()
            scores=torch.sigmoid(model(torch.from_numpy(normalized)[None].cuda()))[0].cpu().numpy()
        torch.cuda.synchronize();head_s=time.perf_counter()-t
        # In production there is no GT support mask. Score every valid interior sample.
        t=time.perf_counter();pred=r.ev.peaks(times,scores,valid,base['selection']['threshold'],base['selection']['nms_s']);post_s=time.perf_counter()-t
        total_s=time.perf_counter()-start
        with np.load(r.DATA/m['feature_path'],allow_pickle=False) as old:
            same_times=bool(np.array_equal(times,old['timestamps_s']))
            max_delta=float(np.max(np.abs(features-old['difference']))) if features.shape==old['difference'].shape else None
            compatible=bool(same_times and max_delta is not None and max_delta<=1e-5)
        row={'id':m['id'],'duration_s':m['duration_s'],'media_sha256':r.sha(media),
             'decode_s':decode_s,'difference_extraction_s':feature_s,'head_s':head_s,'postprocess_s':post_s,
             'total_s':total_s,'rtf':total_s/m['duration_s'],'samples':len(times),'predictions_s':pred,
             'cache_compatibility':{'timestamp_exact':same_times,'max_abs_difference':max_delta,'pass':compatible},
             'decoder_command':cmd}
        records.append(row);print('FRESH_SPEED',m['id'][:12],'RTF',row['rtf'],'cache_compatible',compatible,flush=True)
        del frames,features,x
    result={'scope':'3 TRAIN clips length-stratified; local SSD read/decode/1fps exact45D difference/GPUhead/NMS; excludes model startup, network/upload, semantic inference and other feature families',
            'trial':base['id'],'rows':records,'weighted_rtf':sum(x['total_s'] for x in records)/sum(x['duration_s'] for x in records),
            'all_cache_compatible':all(x['cache_compatibility']['pass'] for x in records),
            'source_sha256':{'speed_probe.py':r.sha(__file__),'extract_features.py':r.sha(r.DATA/'extract_features.py')},
            'gpu':torch.cuda.get_device_name(0),'status':'PASS' if all(x['cache_compatibility']['pass'] for x in records) else 'INCOMPATIBLE_NEW_DECODE_DO_NOT_EQUATE'}
    r.dump(target,result)

if __name__=='__main__':main()
