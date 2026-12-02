"""Pre-test selection by fixed validation weighted BCE, never by test metrics."""
import datetime
import json
import re
from pathlib import Path
import torch
HERE=Path(__file__).resolve().parent


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    rows=[]
    for folder in sorted((HERE/'runs').iterdir()):
        if not folder.is_dir() or not (folder.name=='human_baseline_v1' or re.fullmatch(r'(teacher|stream)_aux_v\d+',folder.name)):
            continue
        if not (folder/'status.json').exists() or read(folder/'status.json')['status']!='completed':continue
        pointers=read(folder/'pointers.json');cfg=read(folder/'config.json')
        if 'best' not in pointers:continue
        meta=read(HERE/'datasets'/cfg['dataset']/'metadata.json')
        history=[json.loads(line) for line in (folder/'history.jsonl').read_text(encoding='utf-8').splitlines() if line]
        checkpoint=torch.load(folder/pointers['best']['path'],map_location='cpu',weights_only=False)
        latest_checkpoint=torch.load(folder/pointers['last']['path'],map_location='cpu',weights_only=False)
        lineage=read(folder/'initialization.json') if (folder/'initialization.json').exists() else None
        best=dict(step=pointers['best']['step'],val_loss=checkpoint['state']['best_val_loss'])
        evaluation=folder/f"eval_best_step{best['step']:06d}_train_val"/'summary.json'
        metrics=[r for r in read(evaluation) if r['split']=='val'] if evaluation.exists() else []
        rows.append(dict(run=folder.name,dataset=cfg['dataset'],category='continuation' if folder.name.startswith('stream_') else 'controlled160',last_step=pointers['last']['step'],best_step=best['step'],
                         val_weighted_bce=best['val_loss'],best_checkpoint=pointers['best'],dataset_sha256=meta['data_sha256'],
                         last_checkpoint=pointers['last'],cumulative_optimizer_steps=pointers['last']['step'],
                         last_learning_rate=latest_checkpoint['optimizer']['param_groups'][0]['lr'],
                         parent_lineage=lineage,best_inherited=bool(lineage and best['step']<=lineage['source_step']),
                         teacher_edge_policy=meta.get('teacher_edge_policy','core_start_included_v1'),
                         excluded_core_start_samples=meta.get('excluded_core_start_samples',0),
                         teacher_jobs=[r['job_id'] for r in meta['teacher_inputs']],teacher_samples=meta['teacher_samples'],
                         teacher_actual_models=[r.get('actual_model') for r in meta['teacher_inputs']],
                         val_metrics=metrics))
    aux=[r for r in rows if r['teacher_jobs'] and r['category']=='controlled160' and r['last_step']==160]
    streams=[r for r in rows if r['category']=='continuation']
    selected=min(aux,key=lambda r:(r['val_weighted_bce'],r['run'])) if aux else None
    result=dict(jira='S15P31E109-108',updated_local=datetime.datetime.now().astimezone().isoformat(),
                fixed_selection_rule='Minimum validation human weighted BCE among completed controlled160 teacher-aux runs; tie lexical run name. Test not consulted.',
                baseline='human_baseline_v1',selected_auxiliary=selected['run'] if selected else None,
                selected_checkpoint=selected['best_checkpoint'] if selected else None,
                selected_continuation=min(streams,key=lambda r:(r['val_weighted_bce'],r['run']))['run'] if streams else None,
                continuation_note='Different cumulative training budget; separate lineage/candidate, not mixed with controlled160 comparisons',rows=rows,test_evaluations=0)
    result['latest_continuation']=max(streams,key=lambda r:r['last_step'])['run'] if streams else None
    (HERE/'model_selection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    with (HERE/'model_selection_history.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(result,ensure_ascii=False)+'\n')
    print(json.dumps(dict(selected=result['selected_auxiliary'],val_losses={r['run']:r['val_weighted_bce'] for r in rows})),flush=True)


if __name__=='__main__':main()
