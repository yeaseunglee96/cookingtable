"""Fresh five-seed Gemma noncausal TCN on the exact historical108 split."""
import argparse
import pathlib
import subprocess
import math
import time
import numpy as np
import torch
import core_snapshot as c

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def inputs(cfg):
    old=c.read(ROOT/cfg['base_run']/'protocol.json')
    assert c.sha(HERE/'core_snapshot.py')==old['source_sha256']
    items,receipts,_,audit=c.load_inputs(old['config']);byid={i['id']:i for i in items}
    source=c.read(ROOT/cfg['split_source']);split={name:[] for name in cfg['expected_videos']};refs={v['id']:v for v in source['videos']}
    assert set(refs)==set(byid)
    for v in source['videos']:
        i=byid[v['id']];receipt=next(r for r in receipts if r['id']==v['id'])
        assert i['group']==v['source_group'] and receipt['oid']==v['oid']
        assert receipt['review_sha256']==v['review_sha256'] and receipt['csv_sha256']==v['csv_sha256']
        np.testing.assert_array_equal(i['bounds'],v['boundaries'])
        split[v['split']].append(i)
    for name,subset in split.items():
        assert len(subset)==cfg['expected_videos'][name]
        assert sum(len(i['bounds']) for i in subset)==cfg['expected_boundaries'][name]
    groups={s:{i['group'] for i in v} for s,v in split.items()}
    assert not any(groups[a]&groups[b] for a,b in [('train','validation'),('train','test'),('validation','test')])
    return old['config'],split,receipts,audit


def policy(item,score,spec):
    events=[];selected=[];last=-999.;burst=-1.;nextbase=0
    for t,s in zip(item['times'],score):
        if s>=spec['threshold'] and t-last>=spec['refractory_s']:
            events.append(float(t));last=t;burst=t+spec['burst_s']
        due=t>=nextbase
        if due:nextbase=t+spec['base_interval_s']
        if due or t<=burst:selected.append(float(t))
    chosen=set(selected)
    hits=sum(math.ceil(float(b)) in chosen and math.ceil(float(b))-1 in chosen for b in item['bounds'])
    return events,selected,hits


def secondary(test,scores,cfg,out):
    spec=cfg['secondary_teacher_student_policy'];rows=[];predictions=[];summary=[]
    for method,ss in scores.items():
        totals={t:[0,0,0,0,0,0] for t in spec['tolerances_s']}
        for item in test:
            events,selected,hits=policy(item,ss[item['id']],spec)
            predictions.append(dict(method=method,video_id=item['id'],events=events,selected_times=selected,s2_hits=hits))
            for tol in totals:
                m=c.counts(np.asarray(events),item['bounds'],tol)
                row=dict(method=method,video_id=item['id'],tolerance=tol,**c.metric(*m),s2_hits=hits,selected_frames=len(selected),available_frames=len(item['times']))
                rows.append(row);totals[tol]=[a+b for a,b in zip(totals[tol],[*m,hits,len(selected),len(item['times'])])]
        for tol,(tp,fp,fn,hits,n,full) in totals.items():
            summary.append(dict(method=method,tolerance=tol,**c.metric(tp,fp,fn),s2_hits=hits,selected_frames=n,available_frames=full))
    c.dump(out/'fixed_threshold_predictions.json',predictions);c.dump(out/'fixed_threshold_per_video.json',rows);c.dump(out/'fixed_threshold_summary.json',summary)


def make_report(out,cfg,split,fit_seconds):
    summary=c.read(out/'summary.json');secondary=c.read(out/'fixed_threshold_summary.json')
    lines=['# Gemma 비인과 TCN: 고정훈련22/검증4/테스트6','',
           'Teacher–Student108의정확한영상/OID/source-group분할을사용했다. train289/validation84/test46경계. 기존OOF모델재사용없음.','',
           '## 고정후보예산: 테스트6편,분당4개','',
           '| 모델 | F1 ±1초 | F1 ±3초 | F1 ±5초 |','|---|---:|---:|---:|']
    for name in [*[f'gemma_seed{s}' for s in cfg['seeds']],'gemma_2seed','gemma_5seed']:
        values=[next(r['f1'] for r in summary if r['method']==name and r['rate']==4 and r['tolerance']==t) for t in [1,3,5]]
        lines.append('| '+name+' | '+' | '.join(f'{v*100:.2f}%' for v in values)+' |')
    lines+=['','## Teacher–Student형 고정임계값 정책: 테스트6편','',
            'threshold0.5/refractory2초,S2base10초/burst2초. 위분당고정후보정책과별도다.','',
            '| 모델 | F1 ±1초 | F1 ±3초 | F1 ±5초 | S2 포착/46 | 선택/전체 프레임 |',
            '|---|---:|---:|---:|---:|---:|']
    for name in ['gemma_2seed','gemma_5seed']:
        rows=[next(r for r in secondary if r['method']==name and r['tolerance']==t) for t in [1,3,5]];r=rows[0]
        lines.append('| '+name+' | '+' | '.join(f"{100*v['f1']:.2f}%" for v in rows)+f" | {r['s2_hits']}/46 | {r['selected_frames']}/{r['available_frames']} |")
    lines+=['','## 条件差ではなく条件と限界','',
            '같은32편중고정train22로만학습/정규화/positiveweight를만들고validation4의weighted BCE로checkpoint를선택했다. 선택된5개checkpoint SHA를selection_freeze.json에고정한뒤test6을추론했다.',
            '비인과32chTCN/1fps/seed104,205,306,407,508/400updates/학습구간순서규칙등은이전109와동일. 기존2seed/5seedOOF의32편합산F1과이번6편고정평가를직접순위비교하지않는다.',
            '원래TeacherStudent는causal TCN,다른target시간정의와Teacher보조손실조건을사용했다. 분할/고정정책이같아도임베딩만의효과로해석할수없다.',
            '32편전체는이전개발OOF에서노출됐다. 새모델학습과선택에서는test6을제외했으나완전히새로운미관측최종일반화자료는아니다. 결과후threshold/seed/가중치재선택없음.',
            f'실제5개모델/총2000updates,fit/validation경과합계{fit_seconds:.3f}초. 인코더추론/종단간지연/전체작업시간은아니다. 새인코더/API/다운로드0.',
            '분할영상목록과전체OID는split_manifest.json,검증은verification.json,전체예산/오차와영상별결과는summary/per_video/fixed_threshold_*를확인한다.',
            '로컬미커밋·원격미공유. 원본108/109/115·캐시·라벨·검수플래그불변.']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);args=p.parse_args();assert pathlib.Path(args.run).name==args.run
    out=HERE/'runs'/args.run;out.mkdir(parents=True,exist_ok=False);cfg=c.read(HERE/'config.yaml')
    try:
        training,split,receipts,audit=inputs(cfg)
        assert torch.cuda.is_available()
        torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
        source=c.read(ROOT/cfg['split_source']);byref={v['id']:v for v in source['videos']}
        manifest={s:[dict(id=i['id'],oid=byref[i['id']]['oid'],source_group=i['group'],duration_s=i['duration_s'],boundaries=len(i['bounds']),video_path=byref[i['id']].get('video_path'),csv_path=byref[i['id']]['csv_path'],review_path=byref[i['id']]['review_path']) for i in v] for s,v in split.items()}
        c.dump(out/'split_manifest.json',manifest)
        protocol=dict(task=cfg['task'],started_utc=c.now(),status='frozen_before_training',config=cfg,training_config=training,
                      split_source_sha256=c.sha(ROOT/cfg['split_source']),split_manifest_sha256=c.sha(out/'split_manifest.json'),
                      input_receipts=receipts,input_audit=audit,source_sha256=c.sha(__file__),core_sha256=c.sha(HERE/'core_snapshot.py'),config_sha256=c.sha(HERE/'config.yaml'),
                      torch=torch.__version__,numpy=np.__version__,device='cuda',gpu=torch.cuda.get_device_name(0),
                      git_sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source_state='local uncommitted source snapshots, not contained in stated git SHA',paid_calls=0,new_encoder_forwards=0)
        c.dump(out/'protocol.json',protocol);(out/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes());(out/'core_snapshot.py').write_bytes((HERE/'core_snapshot.py').read_bytes())
        selections=[];fit_seconds=0.
        for seed in cfg['seeds']:
            directory=out/'models'/f'seed{seed}'
            model,mean,std,receipt=c.fit(split['train'],split['validation'],'gemma',seed,training,directory,'cuda')
            fit_seconds+=receipt['elapsed_seconds'];selections.append(dict(seed=seed,best_step=receipt['best_step'],best_validation_bce=receipt['best_validation_bce'],checkpoint_sha256=receipt['checkpoint_sha256'],receipt_sha256=c.sha(directory/'receipt.json')))
            c.dump(out/'progress.json',dict(status='training',trained_models=len(selections),total_models=5));print(dict(seed=seed,best_step=receipt['best_step'],seconds=receipt['elapsed_seconds']),flush=True);del model
        c.dump(out/'selection_freeze.json',dict(status='all_five_selected_before_any_test_forward',at_utc=c.now(),selections=selections,split_manifest_sha256=c.sha(out/'split_manifest.json'),protocol_sha256=c.sha(out/'protocol.json'),test_forward_count_before_freeze=0))
        scores={}
        for seed in cfg['seeds']:
            directory=out/'models'/f'seed{seed}';ck=torch.load(directory/'best.pt',map_location='cpu',weights_only=False)
            model=c.Head(len(ck['mean']),training).cuda();model.load_state_dict(ck['state_dict'])
            pred=c.predict(model,split['test'],'gemma',ck['mean'],ck['std'],'cuda');scores[f'gemma_seed{seed}']=pred
            np.savez_compressed(directory/'test_scores.npz',**pred);del model
        for n,seeds in [(2,cfg['seeds'][:2]),(5,cfg['seeds'])]:scores[f'gemma_{n}seed']={i['id']:np.mean([scores[f'gemma_seed{s}'][i['id']] for s in seeds],axis=0) for i in split['test']}
        np.savez_compressed(out/'test_scores.npz',**{name+'__'+vid:v for name,ss in scores.items() for vid,v in ss.items()})
        c.evaluate(split['test'],scores,training,out);secondary(split['test'],scores,cfg,out);make_report(out,cfg,split,fit_seconds)
        assert c.sha(__file__)==protocol['source_sha256'] and c.sha(HERE/'config.yaml')==protocol['config_sha256']
        c.dump(out/'completion.json',dict(status='evaluation_complete_verification_pending',at_utc=c.now(),new_models=5,updates=2000,fit_validation_seconds=fit_seconds,selection_freeze_sha256=c.sha(out/'selection_freeze.json')))
        c.dump(out/'progress.json',dict(status='evaluation_complete_verification_pending',trained_models=5))
    except Exception as e:
        import traceback
        c.dump(out/'failure.json',dict(at=c.now(),error_type=type(e).__name__,message=str(e),traceback=traceback.format_exc()));raise


if __name__=='__main__':main()
