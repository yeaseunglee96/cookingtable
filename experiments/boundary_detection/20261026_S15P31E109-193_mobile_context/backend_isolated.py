"""Fresh process per policy, representative channels-last warmup, startup retained."""
import argparse
import copy
import importlib.util
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('mobile_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);p=m.p

def child(policy,out):
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    cpu=policy.startswith('cpu');device='cpu' if cpu else 'cuda';fixed=not policy.startswith('variable')
    ds=p.read(p.DATA/'data/dataset.json');vs=sorted([v for v in ds['videos'] if v['split']=='train'],key=lambda v:v['duration_s']);v=vs[len(vs)//2]
    sys.path.insert(0,str(p.DATA));s=importlib.util.spec_from_file_location('ex',p.DATA/'extract_features.py');ex=importlib.util.module_from_spec(s);s.loader.exec_module(ex)
    frames,times,decode_s,_=ex.decode(p.DATA/v['media_path'])
    def sync():
        if not cpu:torch.cuda.synchronize()
    start=time.perf_counter();model=mobilenet_v3_small(weights=None);model.load_state_dict(torch.load(H/'runtime/mobilenet_v3_small-047dcff4.pth',map_location='cpu',weights_only=True))
    model=nn.Sequential(model.features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).to(device).eval().requires_grad_(False);sync();load_s=time.perf_counter()-start
    mean=torch.tensor([.485,.456,.406],device=device)[None,:,None,None];std=torch.tensor([.229,.224,.225],device=device)[None,:,None,None]
    def forward(arr):
        x=torch.from_numpy(arr).permute(0,3,1,2).to(device).float()/255.
        assert x.is_contiguous(memory_format=torch.channels_last)
        return model((x-mean)/std).cpu().numpy()
    dummy=np.zeros((32 if fixed else 1,224,224,3),np.uint8)
    sync();start=time.perf_counter()
    with torch.inference_mode():forward(dummy)
    sync();warm_s=time.perf_counter()-start
    rows=[];embedding=None
    for rep in range(4):
        sync();start=time.perf_counter();parts=[];padding=0
        with torch.inference_mode():
            for a in range(0,len(frames),32):
                arr=frames[a:a+32].copy();real=len(arr)
                if fixed and real<32:arr=np.concatenate([arr,np.zeros((32-real,224,224,3),np.uint8)]);padding+=32-real
                parts.append(forward(arr)[:real])
        sync();wall=time.perf_counter()-start;embedding=np.concatenate(parts);assert len(embedding)==len(times)
        rows.append({'repeat':rep,'wall_s':wall,'valid_frames':len(times),'padded_rows':padding})
    with np.load(p.DATA/v['feature_path']) as z:reference=z['embedding'].copy()
    result={'policy':policy,'fresh_process':True,'driver_disk_cache':'not flushed, may be warm','video_id':v['id'],'split':'train',
            'media_sha256':p.sha(p.DATA/v['media_path']),'model_load_transfer_s':load_s,'decode_s':decode_s,
            'warmup_shape':list(dummy.shape),'layout':'channels_last matches real inputs','warmup_s':warm_s,
            'measurements':rows,'steady_p50_s':float(np.median([x['wall_s'] for x in rows[1:]])),
            'steady_p95_s':float(np.percentile([x['wall_s'] for x in rows[1:]],95)),
            'first_job_model_warmup_encode_s':load_s+warm_s+rows[0]['wall_s'],
            'output_max_abs_vs_historical':float(np.max(np.abs(embedding-reference))),
            'padded_rows_excluded_from_outputs':True,'model_eval':not model.training,'gpu':torch.cuda.get_device_name(0)}
    p.dump(out/(policy+'.json'),result);print(policy,'startup+warmup+first',result['first_job_model_warmup_encode_s'],'steady',result['steady_p50_s'],flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--child');ap.add_argument('--out');a=ap.parse_args()
    if a.child:child(a.child,Path(a.out));return
    out=H/'runs/backend_isolated_v1';out.mkdir(parents=True,exist_ok=False)
    results=[]
    for policy in ['variable_fp32','fixed32_fp32','cpu_fixed32_fp32']:
        start=time.perf_counter();result=subprocess.run([sys.executable,__file__,'--child',policy,'--out',str(out)],capture_output=True,text=True,encoding='utf-8',errors='replace',creationflags=subprocess.CREATE_NO_WINDOW)
        (out/(policy+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8');assert result.returncode==0,result.stderr
        row=p.read(out/(policy+'.json'));row['whole_subprocess_wall_s']=time.perf_counter()-start;results.append(row)
        print(result.stdout,flush=True)
    p.dump(out/'results.json',{'research_state':'active','round_status':'COMPLETE','source_sha256':p.sha(__file__),'results':results,
           'scope':'isolated fresh process by policy; fixed batch padding vs variable; no claim of fully cold machine/driver cache',
           'no_new_labels':True,'no_new_api':True,'promotion_allowed':False})

if __name__=='__main__':main()
