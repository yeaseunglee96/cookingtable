"""Resumable, CPU-only, causal S1/S2 student. No encoder or provider calls."""
from __future__ import annotations
import argparse
import ast
import csv
import hashlib
import json
import os
import random
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = BASE.parents[2]
S91 = ROOT / 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
S105 = ROOT / 'experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def atomic_torch(path, value):
    tmp = path.with_suffix('.tmp')
    with tmp.open('wb') as f:
        torch.save(value, f)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


class CausalHead(nn.Module):
    def __init__(self, dim, width=32):
        super().__init__()
        self.input = nn.Conv1d(dim, width, 1)
        self.layers = nn.ModuleList([nn.Conv1d(width, width, 3, dilation=d) for d in [1, 2]])
        self.output = nn.Conv1d(width, 1, 1)

    def forward(self, x):
        h = F.gelu(self.input(x))
        for layer, dilation in zip(self.layers, [1, 2]):
            h = h + F.gelu(layer(F.pad(h, (2 * dilation, 0))))
        return self.output(h).squeeze(1)


def fixed_config():
    return dict(seed=20261020, threads=4, steps=160, width=32, lr=.001, weight_decay=.005,
                scheduler='StepLR(80,0.5)', checkpoint_every=10, validate_every=10,
                teacher_weight=.25, sample_fps=1., feature='L2 raw MobileNet vector + abs(current-previous); no future',
                target='Checked interior start in (t-1,t]; first interval start excluded; unchecked/unlabelled ignored',
                threshold=.5, refractory_s=2., base_interval_s=10., burst_s=2., tolerances_s=[1., 3., 5.],
                device='cpu', stop_at_local='2026-10-20T17:39:00+09:00')


def prepare(args):
    out = HERE / 'datasets' / args.dataset
    out.mkdir(parents=True, exist_ok=False)
    refs = read(S105 / 'contract/cohort.json')['videos']
    root_cohort = read(BASE / 'cohort.json')
    root_videos = root_cohort['videos']
    splits = {(v.get('id') or v['video_id'].removeprefix('sha256-')):
              ('val' if v['split']=='validation' else v['split']) for v in root_videos}
    assert set(splits) == {v['id'] for v in refs} and set(splits.values()) == {'train', 'val', 'test'}
    # Sources cannot cross the coordinator's immutable split.
    for group in {v['source_group'] for v in refs}:
        assert len({splits[v['id']] for v in refs if v['source_group'] == group}) == 1
    feature_receipts = {}
    p91 = read(S91 / 'runs/20261020_full41_mobile_v2/protocol.json')
    for receipt in p91['feature_receipts']:
        raw = (S91 / receipt['path']).read_bytes()
        assert sha(raw) == receipt['sha256']
        feature_receipts.update(json.loads(raw))
    cfg = fixed_config()
    root_cfg = read(BASE / 'config.yaml')['student']
    assert cfg['seed'] == root_cfg['seed'] and cfg['steps'] == root_cfg['steps_per_cycle']
    assert cfg['lr'] == root_cfg['learning_rate'] and cfg['teacher_weight'] == root_cfg['teacher_aux_weight']
    assert cfg['threshold'] == root_cfg['s1_threshold'] and cfg['refractory_s'] == root_cfg['refractory_seconds']
    assert cfg['base_interval_s'] == root_cfg['s2_base_seconds'] and cfg['burst_s'] == root_cfg['s2_burst_seconds']
    payload, videos, inputs = {}, [], []
    for v in refs:
        vid = v['id']; rec = feature_receipts[vid]
        assert rec['oid'].removeprefix('sha256:') == v['oid']
        feature_path = ROOT / rec['source']
        assert sha(feature_path.read_bytes()) == rec['sha256']
        csv_raw = (ROOT / v['csv_path']).read_bytes(); review_raw = (ROOT / v['review_path']).read_bytes()
        assert sha(csv_raw) == v['csv_sha256'] and sha(review_raw) == v['review_sha256']
        review = json.loads(review_raw.decode('utf-8-sig'))
        segments = [s for item in review['videos'] if item['sha256'].removeprefix('sha256:') == v['oid']
                    for s in item['annotation']['segments']]
        assert len(segments) == v['segments_count'] and all(s.get('reviewed') is True for s in segments)
        with np.load(feature_path, allow_pickle=False) as z:
            raw = z['vector'][::2].copy(); ts = z['times'][::2].copy()
        assert np.allclose(np.diff(ts), 1.) and ts[0] == 0
        e = raw / np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-6)
        past_difference = np.concatenate([np.zeros_like(e[:1]), np.abs(e[1:] - e[:-1])])
        x = np.concatenate([e, past_difference], axis=1).astype(np.float32)
        mask = np.zeros(len(ts), dtype=bool)
        for s in segments:
            mask |= (ts >= s['start_s']) & (ts < s['end_s'])
        mask[0] = False
        boundaries = np.asarray(v['boundaries'])
        y = np.asarray([np.any((boundaries > t - 1.) & (boundaries <= t)) for t in ts], dtype=np.float32)
        for name, array in [('x', x), ('times', ts), ('y', y), ('mask', mask),
                            ('teacher', np.zeros_like(y)), ('teacher_mask', np.zeros_like(mask))]:
            payload[name + '__' + vid] = array
        videos.append(dict(v, split=splits[vid]))
        inputs.append(dict(id=vid, feature_path=rec['source'], feature_sha256=rec['sha256'],
                           csv_sha256=v['csv_sha256'], review_sha256=v['review_sha256'],
                           samples=len(ts), raw_vector_dim=raw.shape[1], vector_dtype=str(raw.dtype)))
    teacher_inputs = []
    if args.teacher_dir:
        # Filter using job metadata first. Never read val/test teacher responses into training.
        response_root = Path(args.teacher_dir).resolve()
        state_bytes=(BASE/'state.json').read_bytes()
        registry=json.loads(state_bytes)['jobs']
        teacher_sources=out/'teacher_sources';teacher_sources.mkdir()
        (teacher_sources/'registry_snapshot.json').write_bytes(state_bytes)
        for jobfile in sorted((BASE / 'jobs').glob('*/request.json')):
            job = read(jobfile); vid = job['video_id'].removeprefix('sha256-')
            if vid not in splits or splits[vid] != 'train' or job['split'] != 'train':
                continue
            record=registry.get(job['job_id'],{})
            if record.get('status')!='teacher_validated':
                continue
            response=(BASE/record['response_path']).resolve()
            assert response.parent==response_root
            assert sha(jobfile.read_bytes())==record['request_sha256']
            assert sha(response.read_bytes())==record['response_sha256']
            data = read(response)
            assert data['job_id'] == job['job_id'] and data.get('segments')
            assert all(s.get('reviewed') is False for s in data['segments'])
            ts = payload['times__' + vid]
            mask = payload['mask__' + vid] & (ts >= job['window_start_s']) & (ts < job['window_end_s'])
            target = np.zeros(len(ts), dtype=np.float32)
            for boundary in data.get('boundaries', []):
                when = boundary['time_s']; point = (ts - 1. < when) & (when <= ts)
                if boundary.get('uncertain') or boundary.get('kind') in ['uncertain','shot_change']:
                    mask &= ~(np.abs(ts-when)<=1.)
                elif boundary['kind'] in ['cooking_event','both']:
                    target[point] = 1.
                else:
                    raise ValueError('Unsupported teacher boundary type')
            for s in data['segments']:
                if s.get('uncertain'):
                    mask &= ~((ts >= s['start_s']) & (ts < s['end_s']))
            oldmask = payload['teacher_mask__' + vid]
            assert not np.any(oldmask & mask), 'Overlapping teacher windows require explicit reconciliation'
            payload['teacher__' + vid][mask] = target[mask]
            payload['teacher_mask__' + vid] |= mask
            (teacher_sources/(job['job_id']+'.request.json')).write_bytes(jobfile.read_bytes())
            (teacher_sources/(job['job_id']+'.response.json')).write_bytes(response.read_bytes())
            teacher_inputs.append(dict(job_id=job['job_id'], id=vid, split='train', response_path=str(response),
                                       response_sha256=sha(response.read_bytes()), used_samples=int(mask.sum()),
                                       reference_type='AI auxiliary; never human GT', actual_model=data.get('actual_model'),
                                       registry_status='teacher_validated',request_sha256=record['request_sha256'],
                                       policy='cooking_event/both positive; shot_change-only/uncertain +/-1s masked',
                                       positive_samples=int(target[mask].sum())))
        assert teacher_inputs, 'No eligible train teacher response; keep baseline separate'
    joined = np.concatenate([payload['x__' + v['id']][payload['mask__' + v['id']]] for v in videos if v['split'] == 'train'])
    payload['mean'] = joined.mean(axis=0); payload['std'] = np.maximum(joined.std(axis=0), .01)
    np.savez_compressed(out / 'data.npz', **payload)
    meta = dict(jira='S15P31E109-108', dataset=args.dataset, videos=videos, inputs=inputs, teacher_inputs=teacher_inputs,
                config=cfg, config_sha256=sha(json.dumps(cfg, sort_keys=True).encode()),
                root_cohort_sha256=sha((BASE / 'cohort.json').read_bytes()),
                root_config_sha256=sha((BASE / 'config.yaml').read_bytes()), data_sha256=sha((out / 'data.npz').read_bytes()),
                code_sha256=sha(Path(__file__).read_bytes()), normalization='Train-only checked samples',
                teacher_samples=sum(t['used_samples'] for t in teacher_inputs),
                encoder_input='Original cached91 MobileNet encoder input; not Teacher720p, no new encoder execution',
                artifact_state='local uncommitted', future_features=False)
    atomic_json(out / 'metadata.json', meta)
    (out / 'student_source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(dataset=args.dataset, splits={s: sum(v['split'] == s for v in videos) for s in ['train', 'val', 'test']},
                          teacher_samples=meta['teacher_samples'], data_sha256=meta['data_sha256']), ensure_ascii=False), flush=True)


def load_dataset(name):
    path = HERE / 'datasets' / name; meta = read(path / 'metadata.json')
    assert sha((path / 'data.npz').read_bytes()) == meta['data_sha256']
    assert meta['code_sha256'] == sha(Path(__file__).read_bytes()), 'Code changed; new data/run version required'
    assert sha((BASE / 'cohort.json').read_bytes()) == meta['root_cohort_sha256']
    assert sha((BASE / 'config.yaml').read_bytes()) == meta['root_config_sha256']
    z = np.load(path / 'data.npz', allow_pickle=False)
    items = {}
    for v in meta['videos']:
        vid = v['id']; x = np.clip((z['x__' + vid] - z['mean']) / z['std'], -10, 10)
        items[vid] = dict(meta=v, x=torch.from_numpy(x.T.copy()).unsqueeze(0),
                          y=torch.from_numpy(z['y__' + vid]), mask=torch.from_numpy(z['mask__' + vid]),
                          teacher=torch.from_numpy(z['teacher__' + vid]), teacher_mask=torch.from_numpy(z['teacher_mask__' + vid]),
                          times=z['times__' + vid].copy())
    dim=len(z['mean']); z.close()
    return meta, items, dim


def save_checkpoint(run, model, optimizer, scheduler, state, meta, rng, best):
    file = run / 'checkpoints' / f"step{state['step']:06d}_{time.time_ns()}.pt"
    file.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(weights=model.state_dict(), optimizer=optimizer.state_dict(), scheduler=scheduler.state_dict(),
                   state=state, python_rng=random.getstate(), numpy_rng=np.random.get_state(), torch_rng=torch.get_rng_state(),
                   cursor_rng=rng.bit_generator.state, dataset_hash=meta['data_sha256'], config_hash=meta['config_sha256'],
                   code_hash=meta['code_sha256'])
    atomic_torch(file, payload)
    pointers = read(run / 'pointers.json') if (run / 'pointers.json').exists() else {}
    pointers['last'] = dict(path=file.relative_to(run).as_posix(), sha256=sha(file.read_bytes()), step=state['step'])
    if best:
        pointers['best'] = pointers['last']
    atomic_json(run / 'pointers.json', pointers)
    command=f'python {Path(__file__).relative_to(ROOT).as_posix()} train --dataset {meta["dataset"]} --run {run.name} --resume'
    atomic_json(run/'status.json',dict(status='running',step=state['step'],epoch=state['epoch'],cursor=state['cursor'],
                dataset=meta['dataset'],last_checkpoint=pointers['last'],resume_command=command,
                note='If the process is absent, resume from this committed checkpoint; at most checkpoint interval steps need replay'))


def train(args):
    torch.set_num_threads(4); torch.use_deterministic_algorithms(True)
    meta, items, dim = load_dataset(args.dataset); cfg = meta['config']
    random.seed(cfg['seed']); np.random.seed(cfg['seed']); torch.manual_seed(cfg['seed'])
    rng = np.random.default_rng(cfg['seed'])
    run = HERE / 'runs' / args.run
    if not args.resume:
        run.mkdir(parents=True, exist_ok=False)
        atomic_json(run / 'config.json', dict(dataset=args.dataset, **cfg))
    else:
        assert run.exists()
    model = CausalHead(dim, cfg['width']).cpu()
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg['lr'], weight_decay=cfg['weight_decay'])
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=80, gamma=.5)
    train_ids = sorted(k for k, v in items.items() if v['meta']['split'] == 'train')
    state = dict(epoch=0, step=0, cursor=0, order=list(rng.permutation(train_ids)), best_val_loss=float('inf'))
    if args.resume:
        pointer = read(run / 'pointers.json')['last']; path=run / pointer['path']
        assert sha(path.read_bytes()) == pointer['sha256']
        ck = torch.load(path, map_location='cpu', weights_only=False)
        assert ck['dataset_hash'] == meta['data_sha256'] and ck['config_hash'] == meta['config_sha256'] and ck['code_hash'] == meta['code_sha256']
        model.load_state_dict(ck['weights']); optimizer.load_state_dict(ck['optimizer']); scheduler.load_state_dict(ck['scheduler'])
        state=ck['state']; random.setstate(ck['python_rng']); np.random.set_state(ck['numpy_rng']); torch.set_rng_state(ck['torch_rng'])
        rng.bit_generator.state=ck['cursor_rng']
    else:
        save_checkpoint(run,model,optimizer,scheduler,state,meta,rng,False)
    positives=sum(float(v['y'][v['mask']].sum()) for v in items.values() if v['meta']['split']=='train')
    total=sum(int(v['mask'].sum()) for v in items.values() if v['meta']['split']=='train')
    pos_weight=torch.tensor(min(30., (total-positives)/max(positives,1)))
    limit=args.max_steps if args.max_steps is not None else cfg['steps']
    start=time.perf_counter(); reason='max_steps'; last_saved=-1
    while state['step'] < limit:
        if args.stop_file and Path(args.stop_file).exists(): reason='stop_file'; break
        now=datetime.now().astimezone(); cutoff=datetime.fromisoformat(cfg['stop_at_local'])
        if now.date()==cutoff.date() and now>=cutoff: reason='predeclared_time_cutoff'; break
        if state['cursor'] == len(state['order']):
            state['epoch']+=1;state['cursor']=0;state['order']=list(rng.permutation(train_ids))
        vid=state['order'][state['cursor']]; item=items[vid]
        model.train(); optimizer.zero_grad()
        logits=model(item['x'])[0]
        loss=F.binary_cross_entropy_with_logits(logits[item['mask']], item['y'][item['mask']], pos_weight=pos_weight)
        tm=item['teacher_mask']
        if tm.any():
            loss=loss+cfg['teacher_weight']*F.binary_cross_entropy_with_logits(logits[tm],item['teacher'][tm])
        loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optimizer.step();scheduler.step()
        state['step']+=1;state['cursor']+=1
        best=False
        if state['step']%cfg['validate_every']==0:
            model.eval(); values=[]
            with torch.inference_mode():
                for v in items.values():
                    if v['meta']['split']=='val':
                        pred=model(v['x'])[0]; values.append(float(F.binary_cross_entropy_with_logits(pred[v['mask']],v['y'][v['mask']],pos_weight=pos_weight)))
            val_loss=float(np.mean(values));best=val_loss<state['best_val_loss']
            if best:state['best_val_loss']=val_loss
            with (run/'history.jsonl').open('a',encoding='utf-8') as f:
                f.write(json.dumps(dict(step=state['step'],train_loss=float(loss.detach()),val_loss=val_loss))+'\n')
            print(json.dumps(dict(run=args.run,step=state['step'],val_loss=val_loss)),flush=True)
        if state['step']%cfg['checkpoint_every']==0:
            save_checkpoint(run,model,optimizer,scheduler,state,meta,rng,best);last_saved=state['step']
    if last_saved!=state['step']:save_checkpoint(run,model,optimizer,scheduler,state,meta,rng,False)
    status='completed' if state['step']>=cfg['steps'] and state['step']==limit else 'paused'
    command=f'python {Path(__file__).relative_to(ROOT).as_posix()} train --dataset {args.dataset} --run {args.run} --resume'
    atomic_json(run/'status.json',dict(status=status,reason=reason,step=state['step'],epoch=state['epoch'],cursor=state['cursor'],
                seconds_this_invocation=time.perf_counter()-start,resume_command=command,dataset=args.dataset,device='cpu',
                dataset_sha256=meta['data_sha256'],config_sha256=meta['config_sha256'],cycle_steps=cfg['steps'],
                next_cycle_command=command+f" --max-steps {((state['step']//cfg['steps'])+1)*cfg['steps']}"))
    print(json.dumps(read(run/'status.json')),flush=True)


def match_function():
    src=(S105/'source_snapshot/20261020_cpu_cross_v1/baseline_evaluate.py').read_bytes()
    tree=ast.parse(src);node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='match')
    namespace={'np':np};exec(compile(ast.Module(body=[node],type_ignores=[]),'<fixed-matcher>','exec'),namespace)
    return namespace['match'],sha(src)


def evaluate(args):
    torch.set_num_threads(4)
    run=HERE/'runs'/args.run; cfg=read(run/'config.json');meta,items,dim=load_dataset(cfg['dataset'])
    pointer=read(run/'pointers.json')[args.checkpoint]
    path=run/pointer['path'];assert sha(path.read_bytes())==pointer['sha256']
    ck=torch.load(path,map_location='cpu',weights_only=False)
    model=CausalHead(dim,cfg['width']).eval();model.load_state_dict(ck['weights'])
    requested=args.splits.split(',')
    assert set(requested)<= {'train','val','test'}
    if 'test' in requested:
        assert datetime.now().astimezone()>=datetime.fromisoformat('2026-10-20T17:40:00+09:00'), 'Final test frozen until17:40 KST'
    out=run/(f"eval_{args.checkpoint}_step{ck['state']['step']:06d}_"+'_'.join(requested));out.mkdir(exist_ok=False)
    match,matcher_hash=match_function();rows=[];predictions={};selections={};causal_checks=[]
    with torch.inference_mode():
        for vid,item in items.items():
            if item['meta']['split'] not in requested:continue
            p=torch.sigmoid(model(item['x']))[0].numpy();predictions[vid]=p
            n=item['x'].shape[2];cut=n//2
            altered=item['x'].clone();altered[:,:,cut+1:]=123.
            original_prefix=model(item['x'])[:,:cut+1];changed_prefix=model(altered)[:,:cut+1]
            causal=bool(torch.equal(original_prefix,changed_prefix));assert causal
            causal_checks.append(dict(id=vid,future_perturbation_prefix_bitwise_equal=causal))
            times=item['times'];events=[];selected=[];last=-float('inf');nextbase=0.;burst=-1.
            for t,score in zip(times,p):
                if score>=cfg['threshold'] and t-last>=cfg['refractory_s']:
                    events.append(float(t));last=t;burst=t+cfg['burst_s']
                due=t>=nextbase
                if due:nextbase=t+cfg['base_interval_s']
                if due or t<=burst:selected.append(float(t))
            selections[vid]=dict(events=events,selected_times=selected)
            boundaries=item['meta']['boundaries'];hit=0
            for b in boundaries:
                j=np.searchsorted(selected,b,side='left')
                if 0<j<len(selected) and selected[j]-selected[j-1]<=1.+1e-9 and selected[j-1]<b<=selected[j]:hit+=1
            for tol in cfg['tolerances_s']:
                m=match(boundaries,events,tol);found=m['found'];nl=len(boundaries);nc=len(events)
                precision=found/nc if nc else 0.;recall=found/nl if nl else 0.
                rows.append(dict(id=vid,split=item['meta']['split'],tolerance_s=tol,found=found,labels=nl,candidates=nc,
                         precision=precision,recall=recall,f1=2*precision*recall/(precision+recall) if precision+recall else 0.,
                         A_hits=hit,A_total=nl,selected_frames=len(selected),available_frames=len(times),duration_s=item['meta']['duration_s']))
    summary=[]
    for split in requested:
        for tol in cfg['tolerances_s']:
            one=[r for r in rows if r['split']==split and r['tolerance_s']==tol]
            tp=sum(r['found'] for r in one);nl=sum(r['labels'] for r in one);nc=sum(r['candidates'] for r in one)
            p=tp/nc if nc else 0.;r=tp/nl if nl else 0.
            summary.append(dict(split=split,tolerance_s=tol,videos=len(one),found=tp,labels=nl,candidates=nc,
                         precision=p,recall=r,f1=2*p*r/(p+r) if p+r else 0.,macro_f1=float(np.mean([r['f1'] for r in one])),
                         A_hits=sum(r['A_hits'] for r in one),A_total=nl,
                         selected_frames=sum(r['selected_frames'] for r in one),available_frames=sum(r['available_frames'] for r in one)))
    np.savez_compressed(out/'scores.npz',**predictions)
    atomic_json(out/'candidates_and_s2.json',selections);atomic_json(out/'per_video.json',rows)
    atomic_json(out/'summary.json',summary);atomic_json(out/'causality.json',causal_checks)
    atomic_json(out/'receipt.json',dict(status='completed',step=ck['state']['step'],checkpoint_sha256=pointer['sha256'],
                dataset_sha256=meta['data_sha256'],teacher_samples=meta['teacher_samples'],causal_videos=len(causal_checks),
                matcher_sha256=matcher_hash,code_sha256=meta['code_sha256'],torch=torch.__version__,numpy=np.__version__,
                note='One fixed exposed-development source split; cached encoder, no end-to-end latency or independent final generalization claim'))
    print(json.dumps(summary,ensure_ascii=False),flush=True)


def resume_test(args):
    script=str(Path(__file__).resolve());import subprocess
    commands=[['train','--dataset',args.dataset,'--run',args.prefix+'_continuous','--max-steps','24'],
              ['train','--dataset',args.dataset,'--run',args.prefix+'_interrupted','--max-steps','12'],
              ['train','--dataset',args.dataset,'--run',args.prefix+'_interrupted','--max-steps','24','--resume']]
    for cmd in commands:subprocess.run([sys.executable,script,*cmd],check=True)
    loaded=[]
    for suffix in ['continuous','interrupted']:
        run=HERE/'runs'/(args.prefix+'_'+suffix);ptr=read(run/'pointers.json')['last']
        loaded.append(torch.load(run/ptr['path'],map_location='cpu',weights_only=False))
    a,b=loaded
    def equal(x,y):
        if isinstance(x,torch.Tensor):return bool(torch.equal(x,y))
        if isinstance(x,np.ndarray):return bool(np.array_equal(x,y))
        if isinstance(x,dict):return x.keys()==y.keys() and all(equal(x[k],y[k]) for k in x)
        if isinstance(x,(list,tuple)):return len(x)==len(y) and all(equal(i,j) for i,j in zip(x,y))
        return x==y
    assert equal(a,b),'Interrupted trajectory differs from continuous'
    meta,items,dim=load_dataset(args.dataset);m1=CausalHead(dim);m2=CausalHead(dim)
    m1.load_state_dict(a['weights']);m2.load_state_dict(b['weights']);m1.eval();m2.eval()
    with torch.inference_mode():
        checked=[i for i in items.values() if i['meta']['split']!='test']
        prediction_equal=all(torch.equal(m1(i['x']),m2(i['x'])) for i in checked)
    assert prediction_equal
    result=dict(status='passed',steps=24,interruption_step=12,weights_optimizer_scheduler_rng_epoch_cursor_equal=True,
                prediction_equal_videos=len(checked),test_labels_not_evaluated=True,dataset=args.dataset,code_sha256=meta['code_sha256'])
    atomic_json(HERE/'runs'/(args.prefix+'_resume_validation.json'),result);print(json.dumps(result),flush=True)


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('prepare');q.add_argument('--dataset',required=True);q.add_argument('--teacher-dir')
    q=sub.add_parser('train');q.add_argument('--dataset',required=True);q.add_argument('--run',required=True)
    q.add_argument('--resume',action='store_true');q.add_argument('--max-steps',type=int);q.add_argument('--stop-file')
    q=sub.add_parser('eval');q.add_argument('--run',required=True);q.add_argument('--checkpoint',choices=['best','last'],default='best')
    q.add_argument('--splits',default='train,val')
    q=sub.add_parser('status');q.add_argument('--run',required=True)
    q=sub.add_parser('resume-test');q.add_argument('--dataset',required=True);q.add_argument('--prefix',required=True)
    args=p.parse_args()
    try:
        if args.command=='status':print(json.dumps(read(HERE/'runs'/args.run/'status.json'),ensure_ascii=False))
        else:globals()[{'eval':'evaluate','resume-test':'resume_test'}.get(args.command,args.command)](args)
    except Exception:
        if getattr(args,'run',None):
            d=HERE/'runs'/args.run;d.mkdir(parents=True,exist_ok=True)
            atomic_json(d/('failure_'+datetime.now().strftime('%Y%m%dT%H%M%S')+'.json'),dict(traceback=traceback.format_exc(),command=sys.argv))
        raise


if __name__=='__main__':main()
