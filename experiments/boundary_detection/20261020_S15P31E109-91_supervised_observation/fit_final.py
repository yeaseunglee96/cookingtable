"""Train usable S1 heads on all 41 checked videos using validation-only recipe choices."""
import json
import random
import time
import numpy as np
import torch
from torch.nn import functional as F
from run import HERE,ROOT,sha,dump
from train_v2 import Head,load


def fit_all(items,key,temporal,steps,seed):
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
    x=np.concatenate([i['x'][key][i['mask']] for i in items]);mean=x.mean(0);std=np.maximum(x.std(0),.01)
    model=Head(len(mean),temporal).cuda();optimizer=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.005)
    positives=sum(float(i['y'][i['mask']].sum()) for i in items);negatives=sum(int(i['mask'].sum()) for i in items)-positives
    weight=torch.tensor(min(30.,negatives/max(positives,1)),device='cuda')
    prepared=[(torch.from_numpy(np.clip((i['x'][key]-mean)/std,-10,10).T.copy()).cuda(),torch.from_numpy(i['y']).cuda(),torch.from_numpy(i['mask'].astype(np.float32)).cuda()) for i in items]
    rng=np.random.default_rng(seed)
    for step in range(steps):
        xs=[];ys=[];ms=[]
        for _ in range(8):
            xx,yy,mm=prepared[int(rng.integers(len(prepared)))];start=int(rng.integers(max(1,len(yy)-127)))
            xx=xx[:,start:start+128];yy=yy[start:start+128];mm=mm[start:start+128];pad=128-len(yy)
            xs.append(F.pad(xx,(0,pad)));ys.append(F.pad(yy,(0,pad)));ms.append(F.pad(mm,(0,pad)))
        prediction=model(torch.stack(xs));target=torch.stack(ys);mask=torch.stack(ms)
        loss=(F.binary_cross_entropy_with_logits(prediction,target,reduction='none',pos_weight=weight)*mask).sum()/mask.sum().clamp_min(1)
        optimizer.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optimizer.step()
    model.eval()
    return model,mean,std,float(loss.detach().cpu())


def main():
    out=HERE/'runs/20261020_final41_s1_v1'
    if out.exists():raise RuntimeError('Final model run exists')
    out.mkdir(parents=True)
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False
    receipts=['runs/20261020_features_mobile_diff_cached_v1/receipts.json','runs/20261020_features_mobile_diff_remaining_v1/receipts.json','runs/20261020_features_added41_v1/receipts.json']
    cohort=HERE/'runs/20261020_cohort_audit_v2/cohort.json'
    mobile_items,_=load([HERE/p for p in receipts],False,cohort_path=cohort)
    dino_items,_=load([HERE/p for p in receipts],False,HERE/'runs/20261020_dino41_extension_v1/receipts.json',cohort)
    assert len(mobile_items)==len(dino_items)==41
    recipe_groups=[('difference','20261020_full41_mobile_v2',['diff_mlp','diff_tcn'],mobile_items),
                   ('small','20261020_full41_mobile_v2',['vector_mlp','vector_tcn','fusion_mlp','fusion_tcn'],mobile_items),
                   ('larger','20261020_full41_dino_v2',['vector_mlp','vector_tcn','fusion_mlp','fusion_tcn'],dino_items)]
    protocol=dict(jira='S15P31E109-91',status='running',source_sha256=sha(__file__),training_code_sha256=sha(HERE/'train_v2.py'),
                  cohort_sha256=sha(cohort),videos=41,references=42,checked_segments=525,seeds=[1701,2701],
                  selection='Architecture highest mean validation A across CV receipts; steps median best-validation step for that architecture. OOF test A is not used to select the final recipe.',
                  claim='All-data final heads are usable training artifacts. Their own generalization is not independently evaluated; CV results describe held-out instances of the recipe, not these final weights.',
                  prediction='Dense S1 score, no action names or final segmentation; fixed frozen encoder and noncausal/offline temporal inputs.',paid_calls=0,models={})
    dump(out/'protocol.json',protocol)
    for size,cv_run,names,items in recipe_groups:
        cv=HERE/'runs'/cv_run
        scores={};all_receipts={}
        for name in names:
            records=[json.loads(p.read_text(encoding='utf-8')) for p in (cv/name).glob('fold*_seed*/receipt.json')]
            assert len(records)==8
            scores[name]=float(np.mean([r['best_validation_A'] for r in records]));all_receipts[name]=records
        chosen=max(names,key=lambda n:(scores[n],-len(n)))
        steps=int(np.median([r['best_step'] for r in all_receipts[chosen]]));key,head=chosen.split('_');temporal=head=='tcn'
        states=[];losses=[];elapsed=[]
        for seed in [1701,2701]:
            started=time.perf_counter();model,mean,std,loss=fit_all(items,key,temporal,steps,seed);elapsed.append(time.perf_counter()-started)
            states.append({k:v.detach().cpu() for k,v in model.state_dict().items()});losses.append(loss)
        payload=dict(states=states,mean=torch.from_numpy(mean),std=torch.from_numpy(std),feature_key=key,temporal=temporal,
                     input_dim=len(mean),channels=32,ensemble_size=2,encoder='none' if size=='difference' else ('mobilenet_v3_small' if size=='small' else 'facebook/dinov2-base'),
                     frozen_cohort_sha256=sha(cohort),seeds=[1701,2701],steps=steps)
        target=out/(size+'_s1.pt');torch.save(payload,target)
        reloaded=torch.load(target,map_location='cpu',weights_only=True)
        assert len(reloaded['states'])==2 and torch.equal(reloaded['mean'],payload['mean'])
        # Feature-resident head timing is not upload/decode/encoder/service latency.
        tensor=torch.from_numpy(np.clip((items[0]['x'][key]-mean)/std,-10,10).T.copy()).unsqueeze(0).cuda()
        models=[]
        for state in states:
            m=Head(len(mean),temporal).cuda().eval();m.load_state_dict(state);models.append(m)
        timings=[]
        with torch.inference_mode():
            for _ in range(10):torch.stack([torch.sigmoid(m(tensor)) for m in models]).mean(0)
            torch.cuda.synchronize()
            for _ in range(100):
                start=torch.cuda.Event(enable_timing=True);end=torch.cuda.Event(enable_timing=True);start.record()
                torch.stack([torch.sigmoid(m(tensor)) for m in models]).mean(0);end.record();end.synchronize();timings.append(start.elapsed_time(end))
        encoder_parameters=0 if size=='difference' else (927008 if size=='small' else json.loads((HERE/'runs/20261020_dino41_extension_v1/protocol.json').read_text(encoding='utf-8'))['encoder_parameters'])
        info=dict(recipe=chosen,validation_recipe_scores=scores,steps=steps,model_sha256=sha(target),file_bytes=target.stat().st_size,
                  head_parameters_per_seed=sum(p.numel() for p in model.parameters()),frozen_encoder_parameters=encoder_parameters,
                  final_training_seconds=elapsed,final_training_loss=losses,
                  gpu_resident_head_ensemble_timing=dict(frames=tensor.shape[-1],p50_ms=float(np.median(timings)),p95_ms=float(np.quantile(timings,.95)),
                                                       excludes='Video decode, image encoder, upload, disk I/O, CPU normalization, host/device transfer and S2 selection. Not product P95.'))
        protocol['models'][size]=info;dump(out/'protocol.json',protocol)
        print(json.dumps(dict(size=size,recipe=chosen,steps=steps,head_parameters=info['head_parameters_per_seed'])),flush=True)
    assert sha(__file__)==protocol['source_sha256'];protocol['status']='completed';dump(out/'protocol.json',protocol)


if __name__=='__main__':main()
