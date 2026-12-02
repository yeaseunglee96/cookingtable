"""Audited dataset-version migration; preserve numerical continuation state."""
import argparse
import copy
import hashlib
import json
import os
import time
from pathlib import Path
import numpy as np
import torch

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def atomic_torch(path,payload):
    temp=path.with_suffix('.tmp')
    with temp.open('wb') as stream:torch.save(payload,stream);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)


def main():
    p=argparse.ArgumentParser();p.add_argument('--source-run',required=True);p.add_argument('--dataset',required=True);p.add_argument('--run',required=True)
    p.add_argument('--source-checkpoint',choices=['best','last'],default='last');args=p.parse_args()
    source=HERE/'runs'/args.source_run;sourcecfg=read(source/'config.json');old=HERE/'datasets'/sourcecfg['dataset'];new=HERE/'datasets'/args.dataset
    a,b=read(old/'metadata.json'),read(new/'metadata.json')
    assert a['config_sha256']==b['config_sha256'] and a['code_sha256']==b['code_sha256']
    assert a['root_cohort_sha256']==b['root_cohort_sha256'] and a['root_config_sha256']==b['root_config_sha256']
    assert sha(old/'data.npz')==a['data_sha256'] and sha(new/'data.npz')==b['data_sha256']
    oldjobs={t['job_id'] for t in a['teacher_inputs']};newjobs={t['job_id'] for t in b['teacher_inputs']}
    assert oldjobs<=newjobs and len(newjobs-oldjobs)>=3,'Require at least3 newly validated teacher jobs'
    with np.load(old/'data.npz',allow_pickle=False) as x,np.load(new/'data.npz',allow_pickle=False) as y:
        assert set(x.files)==set(y.files)
        unchanged=[k for k in x.files if not k.startswith(('teacher__','teacher_mask__'))]
        assert all(np.array_equal(x[k],y[k]) for k in unchanged)
        for v in b['videos']:
            if v['split']!='train':assert not y['teacher_mask__'+v['id']].any()
    final=HERE/'runs'/args.run;runs_root=(HERE/'runs').resolve()
    assert final.resolve().parent==runs_root,'Migration must stay inside student/runs'
    if final.exists():
        assert (final/'MIGRATION_COMPLETE').exists(),'Incomplete prior run preserved; choose a new unique version'
        intent=read(final/'initialization.json')
        assert intent['source_run']==args.source_run and intent['target_dataset']==args.dataset
        print(json.dumps(dict(status='already_published_same_intent',run=args.run)),flush=True);return
    run=HERE/'runs'/('.'+args.run+'.migration_'+str(time.time_ns()))
    assert run.resolve().parent==runs_root
    run.mkdir(exist_ok=False);(run/'checkpoints').mkdir()
    pointers=read(source/'pointers.json');selected=pointers[args.source_checkpoint]
    parent=torch.load(source/selected['path'],map_location='cpu',weights_only=False)
    assert sha(source/selected['path'])==selected['sha256']
    lineage=dict(source_run=args.source_run,source_checkpoint=selected,source_dataset=sourcecfg['dataset'],
                 parent_dataset_sha256=a['data_sha256'],target_dataset=args.dataset,target_dataset_sha256=b['data_sha256'],
                 added_teacher_jobs=sorted(newjobs-oldjobs),all_target_teacher_jobs=sorted(newjobs),
                 unchanged_human_arrays=len(unchanged),source_step=parent['state']['step'],
                 source_best_val_loss=parent['state']['best_val_loss'],weights_optimizer_scheduler_rng_cursor_preserved=True,
                 code_sha256=sha(Path(__file__)),teacher_aux_only_migration=True,
                 old_teacher_edge_policy=a.get('teacher_edge_policy','core_start_included_v1'),
                 new_teacher_edge_policy=b.get('teacher_edge_policy','core_start_included_v1'))
    outptr={}
    for key,point in [('last',selected),('best',pointers['best'])]:
        raw=source/point['path'];assert sha(raw)==point['sha256']
        ck=torch.load(raw,map_location='cpu',weights_only=False)
        assert ck['dataset_hash']==a['data_sha256'] and ck['config_hash']==a['config_sha256'] and ck['code_hash']==a['code_sha256']
        ck=copy.deepcopy(ck);ck['dataset_hash']=b['data_sha256'];ck['dataset_migration']=dict(lineage,parent_checkpoint_sha256=point['sha256'])
        target=run/'checkpoints'/f'migrated_{key}_step{point["step"]:06d}.pt';atomic_torch(target,ck)
        outptr[key]=dict(path=target.relative_to(run).as_posix(),sha256=sha(target),step=point['step'])
    # Exact parent bytes are retained as migration evidence, not used as active state.
    (run/'parent_checkpoint.sha256').write_text(selected['sha256']+'\n',encoding='utf-8')
    for filename,obj in [('config.json',dict(dataset=args.dataset,**b['config'])),('pointers.json',outptr),('initialization.json',lineage)]:
        (run/filename).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    (run/'fork_dataset_source.py').write_bytes(Path(__file__).read_bytes())
    (run/'MIGRATION_COMPLETE').write_text(json.dumps(dict(source_run=args.source_run,target_dataset=args.dataset,published_intent='complete')),encoding='utf-8')
    assert run.resolve().parent==runs_root and final.resolve().parent==runs_root
    os.replace(run,final)
    print(json.dumps(dict(run=args.run,source_step=parent['state']['step'],next_step=parent['state']['step']+1,
                          new_teacher_jobs=len(newjobs-oldjobs),target_steps=parent['state']['step']+40)),flush=True)


if __name__=='__main__':main()
