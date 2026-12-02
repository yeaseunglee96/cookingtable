"""Encode approved frozen CLIP label-text prototypes;never call a paid service."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,sha,dump
from label_vocabulary import manifest


def main():
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch,open_clip
    torch.set_num_threads(2);torch.manual_seed(0)
    start=time.perf_counter();config_path=HERE/'config_label_text_states.json';cfg=json.loads(config_path.read_text())
    source=HERE/'runs'/cfg['cohort_source_run'];cohort=json.loads((source/'protocol.json').read_text())
    assert json.loads((source/'publication_validation.json').read_text())['status']=='passed'
    for item in cohort['inputs']:assert sha(ROOT/item['label'])==item['label_sha256']
    pools=manifest(cohort['inputs'],cohort['fold_by_video'])
    old=HERE/'feature_sets'/cfg['generic_text_feature_set'];generic_protocol=json.loads((old/'protocol.json').read_text())
    oldvalid=json.loads((old/'validation.json').read_text());assert oldvalid['status']=='passed'
    assert sha(ROOT/oldvalid['feature_source'])==oldvalid['feature_sha256']
    generic=generic_protocol['actions'];assert len(generic)==22 and cfg['templates']==generic_protocol['templates']
    weight=generic_protocol['weights'];path=Path(weight['local_path']);assert sha(path)==weight['sha256']
    texts=pools['labels']+generic;prompts=[template.format(label) for label in texts for template in cfg['templates']]
    out=HERE/'feature_sets'/cfg['text_feature_set'];out.mkdir(exist_ok=False)
    dependencies={name:sha(HERE/name) for name in ['label_vocabulary.py','search.py']}
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  execution_source_sha256=sha(Path(__file__)),dependencies=dependencies,config=cfg,config_sha256=sha(config_path),
                  authorization='User explicitly allowed free local CLIP/DINO feature extraction;same pinned text encoder as previous approved CLIP text cache. No new trainable head.',
                  source_protocol_sha256=sha(source/'protocol.json'),source_publication_sha256=sha(source/'publication_validation.json'),
                  inputs=cohort['inputs'],fold_by_video=cohort['fold_by_video'],model='CLIP ViT-B-16 laion2b_s34b_b88k',thinking_level=None,
                  weights=weight,device='cpu',threads=2,dtype='float32',torch=torch.__version__,open_clip=open_clip.__version__,batch_size=16,
                  labels=pools['labels'],generic_actions=generic,templates=cfg['templates'],prompts=prompts,new_image_forwards=0,new_trainable_head=False,paid_api_calls=0,
                  scope='Global cache union for reuse only;each query may access only its128 explicitly recorded eligible vocabulary pools. No semantic-label accuracy or completed segmentation score.')
    dump(out/'protocol.json',protocol);dump(out/'vocabulary_pools.json',pools)
    completed=0;calls=0
    try:
        model=open_clip.create_model('ViT-B-16',pretrained=str(path),device='cpu').eval()
        tokenizer=open_clip.get_tokenizer('ViT-B-16');lengths=[len(tokenizer.encode(text)) for text in prompts]
        assert max(lengths)<=75,'Text truncation would change the protocol'
        tokens=tokenizer(prompts);vectors=[]
        with torch.inference_mode():
            for lo in range(0,len(tokens),16):
                vectors.append(model.encode_text(tokens[lo:lo+16],normalize=True).cpu().numpy());completed+=len(vectors[-1]);calls+=1
                if calls%8==0:print(json.dumps(dict(event='label_text_progress',prompts_completed=completed,batches=calls)),flush=True)
        vectors=np.concatenate(vectors);x=vectors.reshape(len(texts),3,-1).mean(axis=1);x/=np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
        original=np.load(ROOT/oldvalid['feature_source'])['features'];error=float(np.max(abs(x[len(pools['labels']):]-original)));assert error<=1e-6,error
        feature=out/'text_features.npz';np.savez_compressed(feature,labels=x[:len(pools['labels'])],generic=x[len(pools['labels']):],prompt_vectors=vectors,tokens=tokens.numpy())
        assert np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-5)
        assert sha(Path(__file__))==protocol['execution_source_sha256'] and sha(path)==weight['sha256']
        assert all(sha(HERE/name)==digest for name,digest in dependencies.items()) and sha(config_path)==protocol['config_sha256']
        assert all(sha(ROOT/item['label'])==item['label_sha256'] for item in cohort['inputs'])
        validation=dict(status='passed',labels=len(pools['labels']),generic_actions=22,eligible_query_pools=len(pools['pools']),prompts=len(prompts),
                        new_clip_text_forwards=completed,batch_forward_calls=calls,maximum_prompt_bpe_tokens=max(lengths),prompt_bpe_lengths=lengths,
                        generic_maximum_absolute_error=error,feature_source=feature.relative_to(ROOT).as_posix(),feature_sha256=sha(feature),
                        new_image_forwards=0,new_trainable_head=False,paid_api_calls=0,source_unchanged=True,weight_unchanged=True,labels_unchanged=True,
                        elapsed_seconds=time.perf_counter()-start,scope='Feature extraction only;independent vocabulary/aggregation verification and segmentation benchmark remain separate.')
        dump(out/'validation.json',validation);print(json.dumps({k:v for k,v in validation.items() if k!='prompt_bpe_lengths'}),flush=True)
    except Exception as error:
        dump(out/'failure.json',dict(status='failed',exception_type=type(error).__name__,message=str(error),prompts_completed=completed,batch_forward_calls=calls,paid_api_calls=0));raise


if __name__=='__main__':main()
