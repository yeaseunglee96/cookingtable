"""Explicitly user-approved free local CLIP/DINO extraction, no API calls."""
import argparse
from datetime import datetime,timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump


def main(cache_id):
    # Both snapshots are already cached. Never substitute another model/revision.
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch,open_clip,transformers
    from transformers import AutoImageProcessor,AutoModel
    torch.set_num_threads(8);torch.manual_seed(0)
    out=HERE/'feature_sets'/cache_id;out.mkdir(parents=True,exist_ok=False)
    old=base.HERE/'runs/20261016_initial/embedding'
    fingerprints=json.loads((old/'weight_fingerprints.json').read_text(encoding='utf-8'))
    hub=Path.home()/'.cache/huggingface/hub'
    weights=[]
    for entry in fingerprints:
        path=hub/entry['repository_cache_name']/'snapshots'/entry['snapshot_revision']/entry['filename']
        assert path.exists() and sha(path)==entry['sha256'], 'Required pinned local model unavailable'
        weights.append(dict(**entry,local_path=str(path)))
    items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs']
    old_inputs={i['id']:i for i in json.loads((base.HERE/'runs/20261016_initial/protocol.json').read_text(encoding='utf-8'))['inputs']}
    old_timing={i['video_id']:i for i in json.loads((old/'timing.json').read_text(encoding='utf-8'))}
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),authorization='User explicitly permitted free local CLIP/DINO feature extraction on 2026-10-20; paid calls remain prohibited.',
                  execution_source_sha256=sha(Path(__file__)),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  clip=dict(architecture='ViT-B-16',pretrained='laion2b_s34b_b88k',pooling='L2-normalized encode_image',thinking_level=None),
                  dino=dict(repository='facebook/dinov2-base',pooling='L2-normalized mean patch tokens',thinking_level=None),
                  weights=weights,device='cpu',sample_fps=2,threads=8,dtype='float32',torch=torch.__version__,open_clip=open_clip.__version__,transformers=transformers.__version__,
                  inputs=[{k:i[k] for k in ['id','video','video_sha256','duration_s']} for i in items],paid_api_calls=0,
                  notes=['13 historical feature caches may be reused only with matching video hash, model weight hashes and cache SHA.',
                         'CPU extraction can take substantial time; this is not an online inference latency benchmark.',
                         'Generative model .env setting is not changed; no generative API is called.'])
    dump(out/'protocol.json',protocol)
    receipts={};pending=[]
    for item in items:
        cached=old/(item['id']+'.npz');record=old_timing.get(item['id']);prior=old_inputs.get(item['id'])
        if cached.exists() and record and prior and prior['video_sha256']==item['video_sha256'] and sha(cached)==record['cache_sha256']:
            receipts[item['id']]=dict(source=cached.relative_to(ROOT).as_posix(),sha256=record['cache_sha256'],reused=True,samples=record['samples'],device='cpu')
        else:pending.append(item)
    dump(out/'receipts.json',receipts)
    print(json.dumps(dict(event='embedding_setup',reused=len(receipts),new_videos=len(pending),device='cpu')),flush=True)
    clip,_,preprocess=open_clip.create_model_and_transforms('ViT-B-16',pretrained='laion2b_s34b_b88k',device='cpu');clip.eval()
    dino_dir=hub/'models--facebook--dinov2-base/snapshots/f9e44c814b77203eaa57a6bdbbd535f21ede1415'
    processor=AutoImageProcessor.from_pretrained(str(dino_dir),local_files_only=True)
    dino=AutoModel.from_pretrained(str(dino_dir),local_files_only=True).eval()
    spec=importlib.util.spec_from_file_location('historical_embedding_runner',base.HERE/'embed.py')
    old_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(old_module);old_module.run=base
    protocol['historical_extractor_sha256']=sha(base.HERE/'embed.py')
    protocol['clip_preprocessing']=str(preprocess);protocol['dino_preprocessing']=processor.to_dict()
    dump(out/'protocol.json',protocol)
    (out/'features').mkdir();started=time.perf_counter();new_frames=0
    for item in pending:
        assert sha(ROOT/item['video'])==item['video_sha256']
        path=out/'features'/(item['id']+'.npz')
        result=old_module.extract_models(item,clip,preprocess,dino,processor,torch,path)
        arrays=dict(np.load(path));assert len(arrays['times'])==result['samples']
        assert abs(len(arrays['times'])/2-item['duration_s'])<1
        receipts[item['id']]=dict(source=path.relative_to(ROOT).as_posix(),sha256=result['cache_sha256'],reused=False,samples=result['samples'],seconds=result['seconds'],device='cpu')
        new_frames+=result['samples'];dump(out/'receipts.json',receipts)
        print(json.dumps(dict(event='embedding_video_done',video_id=item['id'],completed=len(receipts),total=len(items),new_frames=new_frames,elapsed_seconds=time.perf_counter()-started)),flush=True)
    assert sha(Path(__file__))==protocol['execution_source_sha256']
    dump(out/'validation.json',dict(status='passed',videos=len(receipts),reused=sum(r['reused'] for r in receipts.values()),new_videos=len(pending),
                                    new_frames=new_frames,new_clip_image_forwards=new_frames,new_dino_image_forwards=new_frames,paid_api_calls=0,
                                    elapsed_seconds=time.perf_counter()-started,source_unchanged=True))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache-id',required=True);main(p.parse_args().cache_id)
