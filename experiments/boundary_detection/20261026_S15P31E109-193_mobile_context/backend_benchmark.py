"""Separate startup, first-pass and warm steady throughput; exact sample counts."""
import copy
import importlib.util
from pathlib import Path
import sys
import time
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('mobile_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=m.p

def main():
    out=H/'runs/backend_v1';out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    selected=sorted([v for v in p.read(p.DATA/'data/dataset.json')['videos'] if v['split']=='train'],key=lambda v:v['duration_s'])
    v=selected[len(selected)//2]
    sys.path.insert(0,str(p.DATA));s=importlib.util.spec_from_file_location('exact_extractor',p.DATA/'extract_features.py');ex=importlib.util.module_from_spec(s);s.loader.exec_module(ex)
    frames,times,decode_s,_=ex.decode(p.DATA/v['media_path'])
    weights=H/'runtime/mobilenet_v3_small-047dcff4.pth';assert p.sha(weights)==p.read(p.DATA/'features/extractor.json')['weights_sha256']
    start=time.perf_counter();base=mobilenet_v3_small(weights=None);base.load_state_dict(torch.load(weights,map_location='cpu',weights_only=True))
    cpu=nn.Sequential(base.features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).eval().requires_grad_(False)
    gpu=copy.deepcopy(cpu).cuda().eval();torch.cuda.synchronize();startup_s=time.perf_counter()-start
    results=[];outputs={}
    for policy in ['variable_fp32','fixed32_fp32','fixed32_bfloat16','cpu_fixed32_fp32']:
        device='cpu' if policy.startswith('cpu') else 'cuda';model=cpu if device=='cpu' else gpu
        fixed=not policy.startswith('variable');dtype=torch.bfloat16 if 'bfloat16' in policy else None
        mean=torch.tensor([.485,.456,.406],device=device)[None,:,None,None];std=torch.tensor([.229,.224,.225],device=device)[None,:,None,None]
        def sync():
            if device=='cuda':torch.cuda.synchronize()
        def forward(x):
            if dtype:
                with torch.autocast(device_type='cuda',dtype=dtype):return model(x).float()
            return model(x)
        sync();start=time.perf_counter()
        with torch.inference_mode():forward(torch.zeros(32 if fixed else 1,3,224,224,device=device))
        sync();warmup_s=time.perf_counter()-start
        measurements=[];shapes=[]
        for repeat in range(4):
            sync();start=time.perf_counter();parts=[];processed=0;padded=0
            with torch.inference_mode():
                for a in range(0,len(frames),32):
                    real=min(32,len(frames)-a);arr=frames[a:a+32].copy()
                    if fixed and real<32:
                        arr=np.concatenate([arr,np.zeros((32-real,224,224,3),np.uint8)]);padded+=32-real
                    x=torch.from_numpy(arr).permute(0,3,1,2).to(device).float()/255.
                    y=forward((x-mean)/std)[:real].cpu().numpy();parts.append(y);processed+=real
                    if repeat==0:shapes.append(len(arr))
            sync();elapsed=time.perf_counter()-start;embedding=np.concatenate(parts)
            assert processed==len(times)==len(embedding)
            measurements.append({'repeat':repeat,'wall_s':elapsed,'valid_frames':processed,'padded_rows':padded,'ms_per_real_frame':elapsed*1000/processed})
        outputs[policy]=embedding
        if 'variable_fp32' in outputs:
            ref=outputs['variable_fp32'];u=embedding/np.maximum(np.linalg.norm(embedding,axis=1,keepdims=True),1e-8);z=ref/np.maximum(np.linalg.norm(ref,axis=1,keepdims=True),1e-8)
            error={'max_abs':float(np.max(np.abs(embedding-ref))),'mean_abs':float(np.mean(np.abs(embedding-ref))),
                   'max_cosine_distance':float(np.maximum(0,1-np.sum(u*z,axis=1)).max())}
        else:error=None
        result={'policy':policy,'device':device,'dtype':'bfloat16 autocast' if dtype else 'float32','fixed_batch':fixed,
                'batch_shapes':shapes,'model_eval':not model.training,'warmup_s':warmup_s,'measurements':measurements,
                'steady_p50_s':float(np.median([q['wall_s'] for q in measurements[1:]])),
                'steady_p95_s':float(np.percentile([q['wall_s'] for q in measurements[1:]],95)),
                'difference_vs_variable_fp32':error,'full_boundary_equivalence':'not established by this encoder microbenchmark'}
        results.append(result);print('BACKEND',policy,'warmup',warmup_s,'first',measurements[0]['wall_s'],'steady',result['steady_p50_s'],'error',error,flush=True)
        p.dump(out/'progress.json',{'research_state':'active','completed_policies':len(results),'latest':result})
    np.savez_compressed(out/'embedding_outputs.npz',**outputs)
    p.dump(out/'results.json',{'research_state':'active','round_status':'COMPLETE','source_sha256':p.sha(__file__),
        'video_id':v['id'],'original_sha256':v['original_sha256'],'split':'train','media_sha256':p.sha(p.DATA/v['media_path']),
        'weights_sha256':p.sha(weights),'decode_s_excluded':decode_s,'model_load_transfer_s_excluded':startup_s,
        'frames':len(times),'duration_s':v['duration_s'],'policies':results,'runtime':{'torch':torch.__version__,'gpu':torch.cuda.get_device_name(0)},
        'scope':'same TRAIN clip; transfer/normalization/encoder/return included; decode/model load outside policy timers; first and warm separate',
        'promotion_allowed':False,'BF16_requires_boundary_metrics':True})

if __name__=='__main__':main()
