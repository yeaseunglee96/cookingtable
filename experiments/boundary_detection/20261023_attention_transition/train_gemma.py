"""Fit Gemma TRAIN/validation heads while the independent IVN encoder runs.

Freeze all methods/config/source before the first head fit; no new test forwards.
"""
import argparse
import os
import time
import torch
import benchmark as b

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',default='attention_v1');a=parser.parse_args()
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    out=b.H/'runs'/a.run;out.mkdir(parents=True,exist_ok=True)
    lock=b.H/'execution/gemma-training.lock'
    with lock.open('x',encoding='utf-8') as f:f.write(str(os.getpid()))
    state=b.H/'execution/gemma-training.json';began=time.perf_counter()
    try:
        cfg=b.c.read(b.H/'config.yaml');cfg['arms']=b.ARMS;cfg['task']='user-attention-transition-20261023'
        hashes={p.name:b.c.sha(p) for p in b.H.glob('*.py')}
        freeze=dict(utc=b.c.now(),source_hashes=hashes,config_sha256=b.c.sha(b.H/'config.yaml'),dataset_sha256=b.c.sha(b.DATA/'data/dataset.json'),
            gemma_manifest_sha256=b.c.sha(b.H/'features/gemma/manifest.json'),encoders={n:b.c.read(b.H/(n+'-encoder-validation.json')) for n in ['gemma','internvideo']},
            scope={'encoders':['gemma','internvideo'],'representations':b.REPRESENTATIONS,'meta_arms':b.ARMS},new_test_forwards=0)
        path=out/'pretraining_freeze.json'
        if path.exists():
            prior=b.c.read(path);assert all(prior[k]==v for k,v in freeze.items() if k!='utc')
        else:
            b.c.dump(path,freeze);source=out/'pretraining_source';source.mkdir()
            for p in b.H.glob('*.py'):(source/p.name).write_bytes(p.read_bytes())
            (source/'config.yaml').write_bytes((b.H/'config.yaml').read_bytes())
        for index,rep in enumerate(b.REPRESENTATIONS):
            directory=out/'gemma'/rep
            b.c.dump(state,dict(status='training_validation',representation=rep,completed=index,total=4,elapsed_s=time.perf_counter()-began))
            if not (directory/'validation_complete.json').exists():
                b.preserve_incomplete(directory,out)
                b.train_validation('gemma',rep,directory,cfg)
            print('GEMMA_VALIDATION_COMPLETE',rep,flush=True)
        b.c.dump(state,dict(status='validation_complete_test_not_evaluated',completed=4,total=4,elapsed_s=time.perf_counter()-began))
    except BaseException as error:
        b.c.dump(state,dict(status='failed',error=str(error),elapsed_s=time.perf_counter()-began));raise
    finally:lock.unlink(missing_ok=True)

if __name__=='__main__':main()
