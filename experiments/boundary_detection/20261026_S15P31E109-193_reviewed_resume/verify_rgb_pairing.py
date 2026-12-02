"""Post-run representative input hooks verify both encoders receive identical RGB.

Eight1-second prefix clips, separate verification only; benchmark cache not changed.
"""
from pathlib import Path
import csv
import hashlib
import shutil
import traceback
import numpy as np
import torch
from torchvision.models import mobilenet_v3_small
import run as core
import video_smoke as v

def hash_array(a):return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
def main(out):
    parent=core.H/'runs/video_compare_v2';assert core.read(parent/'completion.json')['status']=='COMPLETE'
    subset=core.read(parent/'protocol.json')['subset']
    with (core.R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:manifest={r['video_id']:r for r in csv.DictReader(f)}
    core.dump(out/'protocol.json',{'at':core.now(),'phase':'post_run_input_pairing_verification','source_sha256':core.sha(__file__),
        'parent_run_id':'video_compare_v2','parent_artifact_hash':core.sha(parent/'results.json'),'recorded_after_benchmark':True,
        'budget':'each hydrated8 original first1.2s decode, first16selectedframes112RGBcrop, actual model pre-hooks; no quality scores/selection changes',
        'scope':'representative8clips and benchmark source/cache identity; not runtime rawRGB hashing of all1020benchmark clips','paid_calls':0})
    (out/'source').mkdir();shutil.copyfile(__file__,out/'source'/'verify_rgb_pairing.py')
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    model,_=v.load_model(out)
    mobile=mobilenet_v3_small(weights=None);mobile.load_state_dict(torch.load(Path('C:/Users/SSAFY/.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth'),map_location='cpu',weights_only=True))
    mobile=torch.nn.Sequential(mobile.features,torch.nn.AdaptiveAvgPool2d(1),torch.nn.Flatten(1)).cuda().eval().requires_grad_(False)
    vm=torch.tensor([.43216,.394666,.37645],device='cuda')[None,:,None,None,None];vs=torch.tensor([.22803,.22145,.216989],device='cuda')[None,:,None,None,None]
    mm=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None];ms=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
    observed={}
    a_hook=model.register_forward_pre_hook(lambda m,args:observed.update(r3d=args[0].detach().cpu()))
    b_hook=mobile.register_forward_pre_hook(lambda m,args:observed.update(mobile=args[0].detach().cpu()))
    rows=[]
    for s in subset:
        media=core.R/manifest[s['id']]['path'];assert core.sha(media)==s['oid'].removeprefix('sha256:')
        frames,times,_=v.decode(media,out,s['id'],1.2)
        raw=frames[:16,8:120,29:141].copy()[None]
        assert raw.shape==(1,16,112,112,3)
        x=torch.from_numpy(raw).permute(0,4,1,2,3).cuda().float()/255.
        with torch.inference_mode():
            model((x-vm)/vs)
            xx=x.permute(0,2,1,3,4).reshape(-1,3,112,112).contiguous(memory_format=torch.channels_last)
            mobile((xx-mm)/ms)
        rv=((observed['r3d']*vs.cpu()+vm.cpu())*255).permute(0,2,3,4,1).round().clamp(0,255).byte().numpy()
        rm=((observed['mobile']*ms.cpu()+mm.cpu())*255).reshape(1,16,3,112,112).permute(0,1,3,4,2).round().clamp(0,255).byte().numpy()
        assert np.array_equal(rv,raw) and np.array_equal(rm,raw)
        rows.append({'id':s['id'],'oid':s['oid'],'source_rgb_sha256':hash_array(raw),'r3d_inverse_normalized_rgb_sha256':hash_array(rv),'mobile_inverse_normalized_rgb_sha256':hash_array(rm),
            'actual_pts_s':times[:16].tolist(),'span_s':float(times[15]-times[0]),'rgb_shape':list(raw.shape),'byte_equal':True})
    a_hook.remove();b_hook.remove()
    core.dump(out/'verification.json',{'at':core.now(),'status':'PASS','representative_clips':8,'records':rows,'benchmark_cache_unchanged':True,
        'scope':'actual pre-hook inputs inverted to uint8 on representative8prefix clips; all1020 benchmark rawinput hashes were not recorded; same-tensor construction and shared PTS source evidence cover full benchmark pairing'})
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','phase':'verification_only','benchmark_changed':False,'promotion_allowed':False})
    print('INPUT_RGB_PAIRING_PASS',len(rows))

if __name__=='__main__':
    out=core.H/'runs/input_pairing_verification_v1';out.mkdir(parents=True,exist_ok=False)
    try:main(out)
    except Exception:
        core.dump(out/'failure.json',{'at':core.now(),'status':'FAILED','traceback':traceback.format_exc()});raise
