"""Encode generic action text with the same approved frozen local CLIP checkpoint."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,sha,dump


def main():
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch,open_clip
    torch.set_num_threads(2);torch.manual_seed(0)
    cfg=json.loads((HERE/'config_clip_states.json').read_text(encoding='utf-8'));source=HERE/'feature_sets'/cfg['feature_set']/'protocol.json'
    prior=json.loads(source.read_text(encoding='utf-8'));weight=next(w for w in prior['weights'] if 'CLIP-' in w['repository_cache_name'])
    path=Path(weight['local_path']);assert sha(path)==weight['sha256']
    out=HERE/'feature_sets'/cfg['text_feature_set'];out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
    prompts=[template.format(action) for action in cfg['actions'] for template in cfg['templates']]
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  input_config_sha256=sha(HERE/'config_clip_states.json'),image_feature_protocol_sha256=sha(source),model='CLIP ViT-B-16 laion2b_s34b_b88k',thinking_level=None,
                  weights=weight,device='cpu',threads=2,dtype='float32',torch=torch.__version__,open_clip=open_clip.__version__,prompts=prompts,actions=cfg['actions'],templates=cfg['templates'],
                  new_image_forwards=0,paid_api_calls=0,note=cfg['note'])
    dump(out/'protocol.json',protocol)
    model=open_clip.create_model('ViT-B-16',pretrained=str(path),device='cpu').eval();tokenizer=open_clip.get_tokenizer('ViT-B-16');tokens=tokenizer(prompts);vectors=[]
    with torch.inference_mode():
        for lo in range(0,len(tokens),16):vectors.append(model.encode_text(tokens[lo:lo+16],normalize=True).cpu().numpy())
    x=np.concatenate(vectors).reshape(len(cfg['actions']),len(cfg['templates']),-1).mean(axis=1);x/=np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
    feature=out/'text_features.npz';np.savez_compressed(feature,features=x)
    assert np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-5) and sha(Path(__file__))==protocol['execution_source_sha256']
    validation=dict(status='passed',actions=len(cfg['actions']),prompts=len(prompts),new_clip_text_forwards=len(prompts),batches=(len(prompts)+15)//16,tokenizer_nonzero_tokens=int(tokens.ne(0).sum()),
                    context_length=int(tokens.shape[1]),feature_source=feature.relative_to(ROOT).as_posix(),feature_sha256=sha(feature),new_image_forwards=0,paid_api_calls=0,elapsed_seconds=time.perf_counter()-start,source_unchanged=True)
    dump(out/'validation.json',validation);print(json.dumps(validation),flush=True)


if __name__=='__main__':main()
