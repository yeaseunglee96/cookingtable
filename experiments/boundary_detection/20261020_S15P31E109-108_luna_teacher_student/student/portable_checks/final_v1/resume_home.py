"""Explicit operational-cutoff override in a new run; actual wall clock is unchanged.

Frozen model/data/config source is identified separately from this training-loop
version. This tool never changes original baseline or auxiliary run files.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import random
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--student-root',default=str(Path(__file__).resolve().parent))
    p.add_argument('--context-root');p.add_argument('--from-run');p.add_argument('--run',required=True)
    p.add_argument('--resume',action='store_true');p.add_argument('--max-steps',type=int,required=True)
    p.add_argument('--until',required=True,help='Explicit real-clock operational deadline, ISO8601 with timezone')
    p.add_argument('--stop-file')
    args=p.parse_args();root=Path(args.student_root).resolve();context=Path(args.context_root).resolve() if args.context_root else root.parent
    until=datetime.fromisoformat(args.until);assert until.tzinfo is not None
    run=root/'runs'/args.run
    if not args.resume:
        assert args.from_run and args.from_run!=args.run
        source=root/'runs'/args.from_run;source_cfg=read(source/'config.json');ptrs=read(source/'pointers.json')
        run.mkdir(exist_ok=False);(run/'checkpoints').mkdir()
        for fn in ['config.json','pointers.json']:shutil.copyfile(source/fn,run/fn)
        for relative in {v['path'] for v in ptrs.values()}:
            assert sha(source/relative)==next(v['sha256'] for v in ptrs.values() if v['path']==relative)
            shutil.copyfile(source/relative,run/relative)
        lineage=dict(source_run=args.from_run,source_last=ptrs['last'],source_best=ptrs.get('best'),
                     original_run_mutated=False,operation='Explicit new-fork home continuation; only cutoff control is overridden',
                     frozen_source='datasets/'+source_cfg['dataset']+'/student_source.py')
    else:
        assert not args.from_run;lineage=read(run/'home_lineage.json')
    cfg=read(run/'config.json');dataset=cfg['dataset'];source_file=root/'datasets'/dataset/'student_source.py'
    spec=importlib.util.spec_from_file_location('frozen_home_student',source_file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.HERE=root;module.BASE=context;module.S91=root/'UNAVAILABLE_ORIGINAL91'
    meta,items,dim=module.load_dataset(dataset)
    assert hashlib.sha256(json.dumps(meta['config'],sort_keys=True).encode()).hexdigest()==meta['config_sha256'], 'Metadata config/hash mismatch'
    assert cfg==dict(dataset=dataset,**meta['config']), 'Run config differs from frozen dataset config'
    torch.set_num_threads(cfg['threads']);torch.use_deterministic_algorithms(True)
    model=module.CausalHead(dim,cfg['width']).cpu()
    optimizer=torch.optim.AdamW(model.parameters(),lr=cfg['lr'],weight_decay=cfg['weight_decay'])
    scheduler=torch.optim.lr_scheduler.StepLR(optimizer,step_size=80,gamma=.5)
    pointer=read(run/'pointers.json')['last'];file=run/pointer['path'];assert sha(file)==pointer['sha256']
    ck=torch.load(file,map_location='cpu',weights_only=False)
    assert ck['dataset_hash']==meta['data_sha256'] and ck['config_hash']==meta['config_sha256'] and ck['code_hash']==meta['code_sha256']
    model.load_state_dict(ck['weights']);optimizer.load_state_dict(ck['optimizer']);scheduler.load_state_dict(ck['scheduler'])
    state=ck['state'];random.setstate(ck['python_rng']);np.random.set_state(ck['numpy_rng']);torch.set_rng_state(ck['torch_rng'])
    rng=np.random.default_rng();rng.bit_generator.state=ck['cursor_rng']
    policy=dict(until=args.until,real_started_at=datetime.now().astimezone().isoformat(),stop_file=args.stop_file,
                requested_max_steps=args.max_steps,frozen_config_cutoff=cfg['stop_at_local'],
                override_scope='Operational deadline only; real datetime, no clock substitution',execution_code_sha256=sha(Path(__file__)))
    policy_hash=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
    lineage.update(frozen_model_source_sha256=sha(source_file),frozen_training_config_sha256=meta['config_sha256'],
                   execution_code_sha256=sha(Path(__file__)))
    module.atomic_json(run/'home_lineage.json',lineage)
    module.atomic_json(run/('invocation_'+datetime.now().strftime('%Y%m%dT%H%M%S')+'.json'),policy)
    positives=sum(float(v['y'][v['mask']].sum()) for v in items.values() if v['meta']['split']=='train')
    total=sum(int(v['mask'].sum()) for v in items.values() if v['meta']['split']=='train')
    weight=torch.tensor(min(30.,(total-positives)/max(positives,1)))
    train_ids=sorted(k for k,v in items.items() if v['meta']['split']=='train')
    def relative_or_absolute(path):
        try:return path.relative_to(Path.cwd()).as_posix() or '.'
        except ValueError:return str(path)
    def save(best=False):
        payload=dict(weights=model.state_dict(),optimizer=optimizer.state_dict(),scheduler=scheduler.state_dict(),state=state,
                     python_rng=random.getstate(),numpy_rng=np.random.get_state(),torch_rng=torch.get_rng_state(),cursor_rng=rng.bit_generator.state,
                     dataset_hash=meta['data_sha256'],config_hash=meta['config_sha256'],code_hash=meta['code_sha256'],
                     frozen_model_source_hash=sha(source_file),execution_code_hash=sha(Path(__file__)),runtime_policy=policy,
                     runtime_policy_hash=policy_hash,home_lineage=lineage)
        path=run/'checkpoints'/f"step{state['step']:06d}_home_{time.time_ns()}.pt"
        module.atomic_torch(path,payload)
        pointers=read(run/'pointers.json');pointers['last']=dict(path=path.relative_to(run).as_posix(),sha256=sha(path),step=state['step'])
        if best:pointers['best']=pointers['last']
        module.atomic_json(run/'pointers.json',pointers)
        module.atomic_json(run/'status.json',dict(status='running',step=state['step'],epoch=state['epoch'],cursor=state['cursor'],
                  dataset=dataset,real_time=datetime.now().astimezone().isoformat(),effective_until=args.until,
                  resume_command=f'python "{relative_or_absolute(Path(__file__).resolve())}" --student-root "{relative_or_absolute(root)}" --context-root "{relative_or_absolute(context)}" --run {args.run} --resume --max-steps {args.max_steps} --until "{args.until}"'))
    reason='max_steps';last_saved=-1
    while state['step']<args.max_steps:
        if datetime.now().astimezone()>=until:reason='explicit_until';break
        if args.stop_file and Path(args.stop_file).exists():reason='stop_file';break
        if state['cursor']==len(state['order']):
            state['epoch']+=1;state['cursor']=0;state['order']=list(rng.permutation(train_ids))
        item=items[state['order'][state['cursor']]]
        model.train();optimizer.zero_grad();logits=model(item['x'])[0]
        loss=F.binary_cross_entropy_with_logits(logits[item['mask']],item['y'][item['mask']],pos_weight=weight)
        tm=item['teacher_mask']
        if tm.any():loss=loss+cfg['teacher_weight']*F.binary_cross_entropy_with_logits(logits[tm],item['teacher'][tm])
        loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optimizer.step();scheduler.step()
        state['step']+=1;state['cursor']+=1;best=False
        if state['step']%cfg['validate_every']==0:
            model.eval();values=[]
            with torch.inference_mode():
                for v in items.values():
                    if v['meta']['split']=='val':
                        pred=model(v['x'])[0];values.append(float(F.binary_cross_entropy_with_logits(pred[v['mask']],v['y'][v['mask']],pos_weight=weight)))
            vl=float(np.mean(values));best=vl<state['best_val_loss']
            if best:state['best_val_loss']=vl
            with (run/'history.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(dict(step=state['step'],val_loss=vl))+'\n')
        if state['step']%cfg['checkpoint_every']==0:save(best);last_saved=state['step']
    if last_saved!=state['step']:save()
    result=read(run/'status.json');result.update(status='completed' if state['step']==args.max_steps else 'paused',reason=reason,
              execution_code_sha256=sha(Path(__file__)),runtime_policy_hash=policy_hash,real_finished_at=datetime.now().astimezone().isoformat())
    module.atomic_json(run/'status.json',result);print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
