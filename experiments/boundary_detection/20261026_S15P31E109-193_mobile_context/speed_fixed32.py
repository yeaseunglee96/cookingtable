"""Fixed32 channels-last MobileNet; new immutable file-input timing receipt."""
import importlib.util
from pathlib import Path
import sys
import shutil
import time
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('mobile_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=m.p;c=m.c

def main():
    out=H/'runs/mobile_v1';probe=H/'runs/speed_fixed32_v1';probe.mkdir(exist_ok=False)
    target=probe/'speed_probe.json';startup_begin=time.perf_counter()
    shutil.copyfile(__file__,probe/'source.py')
    shutil.copyfile(H/'speed_probe.py',probe/'parent_source.py')
    result=p.read(out/'round_completion.json');rows=p.read(out/'results.json')['rows'];best=next(x for x in rows if x['id']==result['best'])
    m.CURRENT_WINDOW=best['window'];c.descriptors=m.compact_descriptor
    sys.path.insert(0,str(p.DATA));s=importlib.util.spec_from_file_location('exact_extractor',p.DATA/'extract_features.py')
    ex=importlib.util.module_from_spec(s);s.loader.exec_module(ex)
    weights=H/'runtime/mobilenet_v3_small-047dcff4.pth';assert p.sha(weights)==p.read(p.DATA/'features/extractor.json')['weights_sha256']
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    model=mobilenet_v3_small(weights=None);model.load_state_dict(torch.load(weights,map_location='cpu',weights_only=True))
    model=nn.Sequential(model.features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).cuda().to(memory_format=torch.channels_last).eval().requires_grad_(False)
    mean=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None];std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
    bck=torch.load(p.H/'runs/night_v1/trials/trial001/checkpoint.pt',map_location='cpu',weights_only=False)
    baseline_spec=p.read(p.H/'runs/night_v1/results.json')['rows'][0]['spec'];base=p.Head(len(bck['mean']),baseline_spec).cuda();base.load_state_dict(bck['state_dict']);base.eval()
    vck=torch.load(out/best['model_dir']/'step0800.pt',map_location='cpu',weights_only=False)
    verifier=c.Verifier(len(vck['mean']),32).cuda();verifier.load_state_dict(vck['state_dict']);verifier.eval()
    videos=sorted([v for v in p.read(p.DATA/'data/dataset.json')['videos'] if v['split']=='train'],key=lambda v:v['duration_s'])
    selected=[videos[0],videos[len(videos)//2],videos[-1]];records=[]
    # Initialize kernels before measured file-input pass; model loading excluded explicitly.
    with torch.inference_mode():model(torch.zeros(32,3,224,224,device='cuda').contiguous(memory_format=torch.channels_last))
    torch.cuda.synchronize();startup_s=time.perf_counter()-startup_begin
    for v in selected:
        torch.cuda.reset_peak_memory_stats();torch.cuda.synchronize();begin=time.perf_counter()
        frames,times,decode_s,command=ex.decode(p.DATA/v['media_path'])
        start=time.perf_counter();diff,valid=ex.spatial_difference(frames);diff_s=time.perf_counter()-start
        d=np.column_stack([diff,valid]).astype(np.float32);dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
        torch.cuda.synchronize();start=time.perf_counter()
        with torch.inference_mode():
            x=torch.from_numpy(np.clip((dx-bck['mean'])/bck['std'],-10,10).T.copy())[None].cuda()
            stage1=torch.sigmoid(base(x))[0].cpu().numpy()
        torch.cuda.synchronize();stage1_s=time.perf_counter()-start
        torch.cuda.synchronize();start=time.perf_counter();embeddings=[]
        with torch.inference_mode():
            for a in range(0,len(frames),32):
                x=torch.from_numpy(frames[a:a+32].copy()).permute(0,3,1,2).cuda().float()/255.
                count=len(x);x=((x-mean)/std).contiguous(memory_format=torch.channels_last)
                if count<32:
                    padded=torch.zeros((32,3,224,224),device='cuda').contiguous(memory_format=torch.channels_last)
                    padded[:count]=x;x=padded
                embeddings.append(model(x)[:count].cpu().numpy())
        torch.cuda.synchronize();embedding_s=time.perf_counter()-start;e=np.concatenate(embeddings)
        # End-to-end measured scope includes all sampled embeddings, no selective-cost claim.
        en=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
        item={'id':v['id'],'times':times,'mask':valid,'duration':v['duration_s'],'features':{'difference':dx,'embedding':np.column_stack([en,np.r_[np.zeros_like(en[:1]),np.abs(np.diff(en,axis=0))]])}}
        torch.cuda.synchronize();start=time.perf_counter()
        scores,subtime=c.verifier_predict(verifier,[item],{v['id']:stage1},'embedding',vck['mean'],vck['std'],p.read(c.CONTEXT/'config.yaml') if hasattr(c,'CONTEXT') else p.read(m.CONTEXT/'config.yaml'),best['combine'])
        pred=p.ev.peaks(times,scores[v['id']],valid,best['selection']['threshold'],best['selection']['nms_s'])
        torch.cuda.synchronize();confirm_s=time.perf_counter()-start;wall=time.perf_counter()-begin
        with np.load(p.DATA/v['feature_path']) as z:
            timestamp_exact=bool(np.array_equal(times,z['timestamps_s']))
            max_abs=float(np.max(np.abs(e-z['embedding'])));diff_abs=float(np.max(np.abs(diff-z['difference'])))
        rec={'id':v['id'],'duration_s':v['duration_s'],'sampled_frames':len(times),'decode_s':decode_s,'difference_s':diff_s,
             'stage1_s':stage1_s,'mobilenet_s':embedding_s,'confirm_and_nms_s':confirm_s,'total_s':wall,'rtf':wall/v['duration_s'],
             'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'predictions_s':pred,
             'cache_equivalence':{'timestamps_exact':timestamp_exact,'embedding_max_abs':max_abs,'difference_max_abs':diff_abs,
                                  'pass':timestamp_exact and max_abs<=.001 and diff_abs<=1e-5},'decode_command':command}
        records.append(rec);print('MOBILE_FRESH_SPEED',v['id'][:12],rec['rtf'],rec['cache_equivalence'],flush=True)
        del frames,e,embeddings
    summary={'scope':'local file read/decode/1fps difference/stage1/MobileNet all sampled frames/context verifier/NMS; warmed models, excludes model startup/network/upload/semantic VLM',
             'rows':records,'weighted_rtf':sum(r['total_s'] for r in records)/sum(r['duration_s'] for r in records),
             'cache_equivalence_all':all(r['cache_equivalence']['pass'] for r in records),
             'weights_sha256':p.sha(weights),'source_sha256':p.sha(__file__),'runtime':{'torch':torch.__version__,'gpu':torch.cuda.get_device_name(0)},
             'reference_labels_used_for_speed':False,'new_labels':0,'direct_api_calls':0,'runpod_calls':0}
    old=p.read(out/'speed_probe.json')
    previous={r['id']:r for r in old['rows']}
    summary.update(startup_model_load_and_warmup_s=startup_s,batch_policy='fixed32 pad-zero-normalized tail; discard padded outputs',
                   memory_format='channels_last',precision='float32',driver_cache_flushed=False,
                   parent_source_sha256=p.sha(H/'speed_probe.py'),
                   predictions_exact_vs_variable_all=all(r['predictions_s']==previous[r['id']]['predictions_s'] for r in records))
    for r in records:r['predictions_exact_vs_variable']=r['predictions_s']==previous[r['id']]['predictions_s']
    p.dump(target,summary)

if __name__=='__main__':main()
