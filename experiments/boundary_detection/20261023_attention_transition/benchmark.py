"""Cross-fitted S1 benchmark: numeric attention vs embeddings, then curve stacking.

Historical routines are imported read-only. All choices across all arms freeze
before any new development-test head forwards. AI50 labels remain unreviewed.
"""
import argparse
import copy
import importlib.util
import json
import pathlib
import platform
import random
import subprocess
import sys
import time
import numpy as np
import torch
import scipy

H=pathlib.Path(__file__).resolve().parent;R=H.parents[2]
OLD=R/'experiments/boundary_detection/20261022_S15P31E109-134_ai50_best_embedding_signals'
DATA=R/'experiments/boundary_detection/20261022_S15P31E109-128_modular_ai50'
sys.path.insert(0,str(OLD))
import temporal as c
import ai50_model as am
import ai50_evaluate as ev
from signals import kts_signals
from pipeline import fit_gemma, score, select

ARMS=['tcn_context','kts_context','fusion6_point','fusion6_context','fusion7_point','fusion7_context']
REPRESENTATIONS=['embedding','attention_graph','attention_structure','embedding_attention']

def preserve_incomplete(directory,run_root):
    if directory.exists() and not (directory/'validation_complete.json').exists():
        destination=directory.with_name(directory.name+'.interrupted_'+str(time.time_ns()))
        assert directory.resolve().is_relative_to(run_root.resolve()) and destination.resolve().is_relative_to(run_root.resolve())
        assert not destination.exists()
        directory.rename(destination)

def unit(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-8)

def load_items(encoder,representation):
    manifest=c.read(H/'features'/encoder/'manifest.json');assert manifest['status']=='READY' and manifest['clips']==65
    ds=c.read(DATA/'data/dataset.json');assert c.sha(DATA/'data/dataset.json')==manifest['dataset_sha256']
    splits={s:[] for s in ['train','validation','test']};receipts=[]
    for meta in ds['videos']:
        assert not meta['human_reviewed'] and all(s['reviewed'] is False for s in meta['segments'])
        feature=H/'features'/encoder/(meta['id']+'.npz');receipt=c.read(feature.with_suffix('.json'))
        assert c.sha(feature)==receipt['sha256'] and c.sha(DATA/meta['feature_path'])==meta['feature_sha256']
        a=am.load_features(DATA,meta)
        with np.load(feature) as z:
            np.testing.assert_array_equal(z['timestamps'],a['timestamps_s'])
            if representation=='embedding':e=z['embedding'].copy()
            elif representation=='attention_graph':e=z['attention_graph'].copy()
            elif representation=='attention_structure':e=z['attention_structure'].copy()
            else:e=np.column_stack([unit(z['embedding']),unit(z['attention_graph'])])/np.sqrt(2.)
        assert np.isfinite(e).all()
        x=np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(e[1:]-e[:-1])]]).astype(np.float32)
        i=dict(id=meta['id'],group=meta['original_sha256'],collection=meta['source_group'],times=a['timestamps_s'],duration_s=meta['duration_s'],
               y=a['targets'],mask=am.mode_mask(a,'fusion'),bounds=am.eligible_boundaries(meta),x={'gemma':x},kts_features=unit(e),meta=meta,arrays=a)
        splits[meta['split']].append(i);receipts.append(dict(id=i['id'],sha256=receipt['sha256'],original=i['group'],split=meta['split']))
    groups={s:{i['group'] for i in items} for s,items in splits.items()};collections={s:{i['collection'] for i in items} for s,items in splits.items()}
    assert [len(groups[s]) for s in splits]==[30,16,4]
    for a,b in [('train','validation'),('train','test'),('validation','test')]:assert not groups[a]&groups[b] and not collections[a]&collections[b]
    return splits,receipts

def curves(p,k,d,arm):
    if arm=='tcn_context':return p[:,None].astype(np.float32)
    if arm=='kts_context':return k
    if arm.startswith('fusion6'):return np.column_stack([p,k]).astype(np.float32)
    return np.column_stack([p,k,d]).astype(np.float32)

def eligible(items):return [i for i in items if i['mask'].any()]

def fixed_report(items,predictions):
    total={str(t):[0,0,0] for t in [1,3]};rows=[]
    for i in items:
        pred=np.asarray(predictions[i['id']],np.float64)
        # Apply the same label-support mask used by the historical evaluator.
        if len(pred):
            nearest=np.abs(i['times'][:,None]-pred[None,:]).argmin(0)
            pred=pred[i['mask'][nearest]]
        ref=am.eligible_boundaries(i['meta']);metrics={}
        for tolerance in [1,3]:
            pairs=ev.match_boundaries(pred,ref,tolerance);tp=len(pairs)
            numbers=[tp,len(pred)-tp,len(ref)-tp]
            metrics[str(tolerance)]=ev.counts_metric(*numbers)
            total[str(tolerance)]=[a+b for a,b in zip(total[str(tolerance)],numbers)]
        rows.append(dict(id=i['id'],predictions_s=pred.tolist(),references_s=ref.tolist(),metrics=metrics))
    return dict(reference_status='unreviewed_ai_only',policy='fixed4_per_minute',micro={t:ev.counts_metric(*n) for t,n in total.items()},per_clip=rows)

def fixed_candidates(items,scores):
    result={}
    for i in items:
        s=scores[i['id']];t=i['times'];valid=np.flatnonzero(i['mask']&(t>0)&(t<i['duration_s']))
        valid=valid[(valid>0)&(valid<len(t)-1)]
        peaks=valid[(s[valid]>s[valid-1])&(s[valid]>=s[valid+1])]
        rank=lambda idx:sorted(idx,key=lambda j:(-float(s[j]),float(t[j])))
        ordered=list(dict.fromkeys(rank(peaks)+rank(valid)))
        result[i['id']]=np.sort(t[ordered[:round(4*i['duration_s']/60)]]).tolist()
    return result

def mean_scores(all_scores,items):return {i['id']:np.mean([s[i['id']] for s in all_scores],axis=0) for i in items}

def difference_control(splits):
    # Reuse the SAME frozen difference branch across representations. These
    # historical TRAIN scores are OOF; audit the exclusions rather than using
    # an in-sample model to generate stacked training probabilities.
    source=OLD/'runs/ai50_signals_v1';audit=c.read(source/'oof_audit.json')
    with np.load(source/'base_curves.npz') as z:
        scores={i['id']:z['difference__'+i['id']].copy() for s in splits.values() for i in s}
    byid={i['id']:i for s in splits.values() for i in s}
    for fold in audit['folds']:
        train={byid[x]['group'] for x in fold['train_ids']};held={byid[x]['group'] for x in fold['held_ids']}
        assert not train&held
        for seed in [104,205]:
            rec=c.read(source/'oof'/f"fold{fold['fold']}"/'difference'/f'seed{seed}'/'receipt.json')
            assert set(rec['held_ids'])==set(fold['held_ids']) and set(rec['train_ids'])==set(fold['train_ids'])
    return scores,audit['foldmap'],dict(curves_sha256=c.sha(source/'base_curves.npz'),audit_sha256=c.sha(source/'oof_audit.json'),source_run=str(source))

def add_meta(items,base,ks,difference):
    for i in items:
        for arm in ARMS:i['x'][arm]=curves(base[i['id']],ks[i['id']],difference[i['id']],arm)

def meta_config(cfg,arm):return dict(cfg,steps=cfg['meta_steps'],dilations=[] if arm.endswith('_point') else cfg['dilations'])

def train_validation(encoder,rep,out,cfg):
    out.mkdir(parents=True,exist_ok=False)
    splits,receipts=load_items(encoder,rep);difference,foldmap,control=difference_control(splits)
    c.dump(out/'inputs.json',dict(encoder=encoder,representation=rep,features=receipts,difference_control=control,input_dim=splits['train'][0]['x']['gemma'].shape[1]))
    oof={};fits=[];audit=[]
    for fold in range(4):
        tr=[i for i in splits['train'] if foldmap[i['group']]!=fold];held=[i for i in splits['train'] if foldmap[i['group']]==fold]
        assert not {i['group'] for i in tr}&{i['group'] for i in held}
        seeds=[]
        for seed in cfg['seeds']:
            ss,receipt=fit_gemma(tr,held,seed,cfg,out/'oof'/f'fold{fold}'/f'seed{seed}');seeds.append(ss);fits.append(receipt)
        oof.update(mean_scores(seeds,held));audit.append(dict(fold=fold,train_ids=[i['id'] for i in tr],held_ids=[i['id'] for i in held]))
        print(encoder,rep,'OOF',fold,flush=True)
    val=[]
    for seed in cfg['seeds']:
        ss,receipt=fit_gemma(splits['train'],splits['validation'],seed,cfg,out/'base_full'/f'seed{seed}');val.append(ss);fits.append(receipt)
    baseval=mean_scores(val,splits['validation']);base={**oof,**baseval};ks={};kb={};cuts={}
    for i in splits['train']+splits['validation']:
        ks[i['id']],kb[i['id']],cuts[i['id']]=kts_signals(i['kts_features'],i['times'],i['duration_s'],cfg)
    add_meta(splits['train']+splits['validation'],base,ks,difference)
    vals={'tcn_base':baseval,'kts_curve':{i['id']:kb[i['id']] for i in splits['validation']},'difference_control':{i['id']:difference[i['id']] for i in splits['validation']}}
    for arm in ARMS:
        ss=[];tc=meta_config(cfg,arm)
        for seed in cfg['seeds']:
            model,mean,std,receipt=c.fit(eligible(splits['train']),eligible(splits['validation']),arm,seed,tc,out/'meta'/arm/f'seed{seed}','cuda');fits.append(receipt)
            ss.append(c.predict(model,splits['validation'],arm,mean,std,'cuda'));del model
        vals[arm]=mean_scores(ss,splits['validation'])
        print(encoder,rep,arm,'VALIDATION_READY',flush=True)
    selected={};grid={}
    for name,ss in vals.items():selected[name],grid[name]=select(splits['validation'],ss,cfg)
    fixed={name:fixed_report(splits['validation'],fixed_candidates(splits['validation'],ss)) for name,ss in vals.items()}
    fixed['kts_dp']=fixed_report(splits['validation'],{i['id']:cuts[i['id']]['4'] for i in splits['validation']})
    c.dump(out/'validation_fixed4_results.json',fixed)
    c.dump(out/'validation_results.json',selected);c.dump(out/'validation_grid.json',grid);c.dump(out/'oof_audit.json',dict(foldmap=foldmap,folds=audit))
    c.dump(out/'fit_receipts.json',fits)
    np.savez_compressed(out/'validation_curves.npz',**{name+'__'+cid:x for name,s in vals.items() for cid,x in s.items()})
    np.savez_compressed(out/'oof_base.npz',**oof)
    c.dump(out/'validation_complete.json',dict(status='validation_complete_test_not_forwarded',models=len(fits),updates=sum(r['steps'] for r in fits),fit_s=sum(r['elapsed_seconds'] for r in fits)))
    del splits
    torch.cuda.empty_cache()
    return {m:dict(threshold=r['threshold'],micro=r['micro']) for m,r in selected.items()}

def restore_predict(directory,items,arm,cfg,device='cuda'):
    seeds=[]
    for seed in cfg['seeds']:
        ck=torch.load(directory/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
        model=c.Head(len(ck['mean']),cfg).to(device);model.load_state_dict(ck['state_dict'])
        seeds.append(c.predict(model,items,arm,ck['mean'],ck['std'],device));del model
    return mean_scores(seeds,items)

def evaluate(encoder,rep,out,cfg,thresholds):
    splits,_=load_items(encoder,rep);items=splits['test'];difference,_,_=difference_control(splits)
    base=restore_predict(out/'base_full',items,'gemma',cfg)
    ks={};kb={};cuts={}
    for i in items:ks[i['id']],kb[i['id']],cuts[i['id']]=kts_signals(i['kts_features'],i['times'],i['duration_s'],cfg)
    add_meta(items,base,ks,difference)
    ss={'tcn_base':base,'kts_curve':{i['id']:kb[i['id']] for i in items},'difference_control':{i['id']:difference[i['id']] for i in items}}
    for arm in ARMS:ss[arm]=restore_predict(out/'meta'/arm,items,arm,meta_config(cfg,arm))
    reports={name:score(items,scores,thresholds[name]['threshold']) for name,scores in ss.items()}
    fixed={name:fixed_report(items,fixed_candidates(items,scores)) for name,scores in ss.items()}
    fixed['kts_dp']=fixed_report(items,{i['id']:cuts[i['id']]['4'] for i in items})
    c.dump(out/'test_fixed4_results.json',fixed)
    c.dump(out/'test_results.json',reports);c.dump(out/'test_kts_cuts.json',cuts)
    np.savez_compressed(out/'test_curves.npz',**{name+'__'+cid:x for name,s in ss.items() for cid,x in s.items()})
    # Independent CPU replay verifies trainable inference without using labels.
    checks=[]
    for arm in ['tcn_base','fusion7_context']:
        replay=restore_predict(out/('base_full' if arm=='tcn_base' else 'meta/'+arm),items,'gemma' if arm=='tcn_base' else arm,cfg if arm=='tcn_base' else meta_config(cfg,arm),'cpu')
        for i in items:
            error=float(np.max(np.abs(replay[i['id']]-ss[arm][i['id']])));assert error<1e-4
            checks.append(dict(method=arm,id=i['id'],cpu_gpu_max_abs=error))
    c.dump(out/'inference_verification.json',dict(status='PASS',checks=checks))
    return reports

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args()
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    out=H/'runs'/a.run;out.mkdir(parents=True,exist_ok=True)
    cfg=c.read(H/'config.yaml');cfg['arms']=ARMS;cfg['task']='user-attention-transition-20261023'
    for obsolete in ['encoder','encoder_revision','encoder_dtype','image_tokens','extract_batch']:cfg.pop(obsolete,None)
    began=time.perf_counter();hashes={p.name:c.sha(p) for p in H.glob('*.py')}
    preliminary=out/'pretraining_freeze.json'
    if preliminary.exists():
        prior=c.read(preliminary)
        assert prior['source_hashes']==hashes and prior['config_sha256']==c.sha(H/'config.yaml') and prior['dataset_sha256']==c.sha(DATA/'data/dataset.json'),'Pretraining source/config/input changed; use a new run'
    sources=out/'source';sources.mkdir(exist_ok=True)
    for p in H.glob('*.py'):(sources/p.name).write_bytes(p.read_bytes())
    for name in ['temporal.py','signals.py','ai50_model.py','ai50_evaluate.py','pipeline.py']:(sources/('historical_'+name)).write_bytes((OLD/name).read_bytes())
    actual_encoders={name:c.read(H/(name+'-encoder-validation.json')) for name in ['gemma','internvideo']}
    assert all(m['status']=='PASS' for m in actual_encoders.values())
    protocol=dict(config=cfg,utc=c.now(),representations=REPRESENTATIONS,encoders=actual_encoders,source_hashes=hashes,
        git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),source_state='new experiment files uncommitted; exact source snapshots retained',
        config_sha256=c.sha(H/'config.yaml'),dataset_sha256=c.sha(DATA/'data/dataset.json'),feature_manifest_hashes={name:c.sha(H/'features'/name/'manifest.json') for name in actual_encoders},
        input_policy={'gemma':{'input':'one full native RGB image per historical observation; batched by clip','explicit_prompt':None,'default_prompt_name':None,'max_soft_tokens':280},'internvideo':{'input':'16 RGB frames at 4fps, centered on nearest 4fps timestamp; 224 center crop; ImageNet normalization','prompt':None}},
        usage_policy={'paid_provider_calls':0,'provider_tokens':None,'provider_tokens_status':'not applicable to local encoder and head inference','financial_cost':'not metered','full_extraction_peak_memory':'not measured; smoke peaks recorded separately','extraction_wall_sum':'successful clip receipt wall_s; excludes setup, validation and interrupted partial work'},
        encoder_smoke_validation={name:c.read(H/(name+'-smoke.json')) for name in actual_encoders},
        historical_source_hashes={name:c.sha(OLD/name) for name in ['temporal.py','signals.py','ai50_model.py','ai50_evaluate.py','pipeline.py']},
        python=platform.python_version(),platform=platform.platform(),torch=torch.__version__,cuda=torch.version.cuda,numpy=np.__version__,scipy=scipy.__version__,gpu=torch.cuda.get_device_name(0),reference_status='unreviewed_ai_only',paid_calls=0,
        limitation='Development-test originals previously exposed. Inner OOF separates originals, not the single TRAIN collection. Offline future context. Sampled-query graph, not full attention or causal attribution.')
    if (out/'protocol.json').exists():
        prior=c.read(out/'protocol.json');assert all(prior[k]==protocol[k] for k in ['source_hashes','config','dataset_sha256','feature_manifest_hashes','historical_source_hashes']),'Resume source/config/inputs changed; use a new run'
    else:c.dump(out/'protocol.json',protocol)
    validations={}
    for encoder in ['gemma','internvideo']:
        for rep in REPRESENTATIONS:
            directory=out/encoder/rep;key=encoder+'/'+rep
            if (directory/'validation_complete.json').exists():
                vals=c.read(directory/'validation_results.json');validations[key]={m:dict(threshold=r['threshold'],micro=r['micro']) for m,r in vals.items()}
            else:
                preserve_incomplete(directory,out)
                validations[key]=train_validation(encoder,rep,directory,cfg)
            c.dump(out/'progress.json',dict(status='training_validation',completed=len(validations),total=8,last=key,elapsed_s=time.perf_counter()-began))
    allrows=[(key,m,r) for key,vals in validations.items() for m,r in vals.items() if m!='difference_control']
    chosen=sorted(allrows,key=lambda x:(-x[2]['micro']['1']['f1'],x[2]['micro']['1']['fp'],x[0],x[1]))[0]
    checkpoints={p.relative_to(out).as_posix():c.sha(p) for p in out.rglob('best.pt')}
    freeze=dict(utc=c.now(),chosen_representation=chosen[0],chosen_method=chosen[1],validation=validations,checkpoint_hashes=checkpoints,
        protocol_sha256=c.sha(out/'protocol.json'),new_test_forwards_before_freeze=0)
    if (out/'selection_freeze.json').exists():
        prior=c.read(out/'selection_freeze.json')
        assert all(prior[k]==v for k,v in freeze.items() if k!='utc'),'Frozen choices changed'
    else:c.dump(out/'selection_freeze.json',freeze)
    frozen=c.sha(out/'selection_freeze.json');rows=[]
    for encoder in ['gemma','internvideo']:
        for rep in REPRESENTATIONS:
            directory=out/encoder/rep;key=encoder+'/'+rep
            reports=evaluate(encoder,rep,directory,cfg,validations[key])
            for method,r in reports.items():rows.append(dict(encoder=encoder,representation=rep,method=method,validation=validations[key][method]['micro'],development_test=r['micro']))
            print(key,'EVALUATED',flush=True)
    assert c.sha(out/'selection_freeze.json')==frozen
    c.dump(out/'results.json',dict(rows=rows,selected=dict(representation=chosen[0],method=chosen[1]),reference_status='unreviewed_ai_only'))
    fit_totals=[c.read(out/e/r/'validation_complete.json') for e in ['gemma','internvideo'] for r in REPRESENTATIONS]
    c.dump(out/'completion.json',dict(status='benchmark_complete_verification_pending',elapsed_s=time.perf_counter()-began,
        new_models=sum(x['models'] for x in fit_totals),updates=sum(x['updates'] for x in fit_totals),fit_seconds=sum(x['fit_s'] for x in fit_totals),selection_freeze_sha256=frozen))
    print('BENCHMARK_COMPLETE',flush=True)

if __name__=='__main__':main()
