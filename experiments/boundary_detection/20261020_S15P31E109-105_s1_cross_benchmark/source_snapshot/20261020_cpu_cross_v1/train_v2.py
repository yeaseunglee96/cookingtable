"""Grouped development comparison: dense supervised S1 and label-blind fixed S2."""
import argparse
import copy
import json
import platform
import random
import time
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from run import ROOT,HERE,sha,dump

BUDGETS=[.05,.1,.15,.2,.25,.35,.5,.75,1.,1.5,2.]


def uniform_pair_indices(n,count):
    """Uniformly placed 1s pairs; exact unique observation count, no labels."""
    pairs=count//2
    centers=np.clip(np.rint((np.arange(pairs)+.5)*(n-1)/pairs).astype(int),1,n-2)
    selected=set(int(i) for c in centers for i in [c-1,c+1])
    # High budgets can overlap pairs. Fill largest uncovered gaps without labels.
    if not selected:selected={0}
    grid=np.arange(n)
    distances=np.full(n,n,dtype=int)
    for point in selected:distances=np.minimum(distances,np.abs(grid-point))
    while len(selected)<count:
        point=int(np.argmax(distances));selected.add(point)
        distances=np.minimum(distances,np.abs(grid-point))
    assert len(selected)==count
    return np.array(sorted(selected))


def order_frames(scores):
    """One nested S2 ordering; only dense scores, no annotations or counts."""
    scores=np.asarray(scores)
    n=len(scores)
    centers=np.arange(1,n-1)
    # Prefer peaks first, then fill with other dense candidates; no label-based threshold.
    peaks=centers[(scores[centers]>=scores[centers-1]) & (scores[centers]>scores[centers+1])]
    ranked=lambda a:sorted(a,key=lambda i:(-float(scores[i]),int(i)))
    all_centers=ranked(peaks)+ranked(centers)
    seen=set();order=[]
    for i in all_centers:
        for frame in [int(i-1),int(i+1)]:
            if frame not in seen:
                seen.add(frame);order.append(frame)
    for i in range(n):
        if i not in seen:order.append(i)
    assert len(order)==n and len(set(order))==n
    return np.asarray(order,dtype=int)


def boundary_hits(selected_times,boundaries):
    times=np.sort(np.asarray(selected_times))
    b=np.asarray(boundaries)
    hit=np.zeros(len(b),dtype=bool)
    if len(times)<2:return hit
    j=np.searchsorted(times,b,side='left')
    valid=(j>0)&(j<len(times))
    k=j[valid]
    hit[valid]=(times[k]-times[k-1]<=1.+1e-9)&(times[k-1]<b[valid])&(b[valid]<=times[k])
    return hit


def evaluate(items,predictions,uniform=False,details=False,uniform_pairs=False):
    rows=[]
    for item in items:
        times=item['times']
        ordered=None if uniform or uniform_pairs else order_frames(predictions[item['id']])
        for budget in BUDGETS:
            count=min(len(times),max(2,int(np.floor(item['duration_s']*budget))))
            if uniform_pairs:indices=uniform_pair_indices(len(times),count)
            elif uniform:indices=np.unique(np.rint(np.linspace(0,len(times)-1,count)).astype(int))
            else:indices=np.sort(ordered[:count])
            assert len(indices)==count
            ref_rows=[]
            for ref in item['references']:
                hits=boundary_hits(times[indices],ref['boundaries'])
                one=dict(path=ref['review_path'],hit=int(hits.sum()),total=len(hits),rate=float(hits.mean()) if len(hits) else None)
                if details:one.update(boundaries=ref['boundaries'].tolist(),hits=hits.tolist())
                ref_rows.append(one)
            valid=[r['rate'] for r in ref_rows if r['rate'] is not None]
            row=dict(id=item['id'],budget_fps=budget,selected_frames=count,macro_reference_rate=float(np.mean(valid)) if valid else None,
                     hits=sum(r['hit'] for r in ref_rows),total=sum(r['total'] for r in ref_rows))
            if details:row.update(selected_times=times[indices].tolist(),references=ref_rows)
            rows.append(row)
    curve=[]
    for b in BUDGETS:
        subset=[r for r in rows if r['budget_fps']==b]
        valid=[r['macro_reference_rate'] for r in subset if r['macro_reference_rate'] is not None]
        hit=sum(r['hits'] for r in subset);total=sum(r['total'] for r in subset)
        curve.append(dict(budget_fps=b,macro_video_rate=float(np.mean(valid)) if valid else 0.,hits=hit,total=total,pooled_rate=hit/total if total else 0.,selected_frames=sum(r['selected_frames'] for r in subset)))
    return dict(curve=curve,selection_score=float(np.mean([r['macro_video_rate'] for r in curve])),per_video=rows if details else [])


def cohort_reports(items,predictions,**kwargs):
    result=evaluate(items,predictions,**kwargs)
    common=[dict(item,references=[r for r in item['references'] if r['in_dataset']]) for item in items if any(r['in_dataset'] for r in item['references'])]
    result['actual_videos']=len(items)
    result['common_32_original_references']=evaluate(common,predictions,**kwargs)
    result['common_32_original_references']['actual_videos']=len(common)
    result['minimum_observed_budget_for_A']={}
    for target in [.5,.75,.9]:
        feasible=[r for r in result['curve'] if r['macro_video_rate']>=target]
        result['minimum_observed_budget_for_A'][str(target)]=min(feasible,key=lambda r:r['selected_frames']) if feasible else None
    return result


def feature_inputs(vector,diff):
    e=vector/np.maximum(np.linalg.norm(vector,axis=1,keepdims=True),1e-6)
    idx=np.arange(len(e))
    local=np.abs(e[np.minimum(idx+1,len(e)-1)]-e[np.maximum(idx-1,0)])
    novelty=np.stack([1-np.sum(e*e[np.maximum(idx-lag,0)],axis=1) for lag in [1,2,4,8,16]],axis=1)
    vector=np.concatenate([e,local,novelty],axis=1).astype(np.float32)
    return dict(diff=diff.astype(np.float32),vector=vector,fusion=np.concatenate([diff,vector],axis=1)),novelty[:,0]


def load(receipts_paths,partial,vector_receipts_path=None,cohort_path=None):
    cohort_path=cohort_path or HERE/'runs/20261020_cohort_audit_v1/cohort.json'
    cohort=json.loads(cohort_path.read_text(encoding='utf-8'))
    receipts={}
    for p in receipts_paths:
        for k,v in json.loads(p.read_text(encoding='utf-8')).items():
            if k in receipts:raise ValueError('Overlapping input feature receipts')
            receipts[k]=v
    items=[]
    vector_receipts=json.loads(vector_receipts_path.read_text(encoding='utf-8')) if vector_receipts_path else None
    for video in cohort['videos']:
        if video['id'] not in receipts:
            if partial:continue
            raise ValueError('Full cohort is required; missing '+video['id'])
        rec=receipts[video['id']];path=ROOT/rec['source'];assert sha(path)==rec['sha256']
        assert rec['oid']==video['oid']
        with np.load(path) as data:
            times=data['times'].copy()
            if vector_receipts is not None:
                vr=vector_receipts[video['id']];vp=ROOT/vr['path'];assert sha(vp)==vr['sha256']
                with np.load(vp) as vd:
                    assert np.allclose(times,vd['times'])
                    embedding=vd['dino_mean'].copy()
            else:embedding=data['vector'].copy()
            x,raw_vector=feature_inputs(embedding,data['diff'])
        assert np.allclose(np.diff(times),.5)
        refs=[]
        mask=np.zeros(len(times),dtype=bool)
        for ref in video['references']:
            assert sha(ROOT/ref['review_path'])==ref['review_sha256']
            assert sha(ROOT/ref['csv_path'])==ref['csv_sha256']
            # Existing exported review flags are authoritative; never synthesize approvals.
            source=json.loads((ROOT/ref['review_path']).read_text(encoding='utf-8-sig'))
            actual=[s for v in source['videos'] if v['sha256'].removeprefix('sha256:')==video['oid'] for s in v['annotation']['segments'] if s.get('reviewed') is True]
            assert len(actual)==ref['checked_count']
            bounds=sorted({v for s in ref['reviewed_segments'] for v in [s['start_s'],s['end_s']] if .001<v<video['duration_s']-.001})
            refs.append(dict(boundaries=np.asarray(bounds,dtype=float),review_path=ref['review_path'],in_dataset=ref['in_dataset']))
            for s in ref['reviewed_segments']:mask|=(times>=s['start_s'])&(times<s['end_s'])
        union=np.unique(np.concatenate([r['boundaries'] for r in refs]))
        y=np.zeros(len(times),dtype=np.float32)
        for i in range(1,len(times)-1):
            y[i]=float(np.any((union>times[i-1])&(union<=times[i+1])))
        # End samples have no symmetric S2 pair and do not train the head.
        mask[0]=mask[-1]=False
        items.append(dict(id=video['id'],group=video['source_group'],duration_s=video['duration_s'],times=times,x=x,y=y,mask=mask,references=refs,
                          raw_diff=x['diff'][:,:16].mean(axis=1),raw_hsv=x['diff'][:,64],raw_vector=raw_vector))
    return items,cohort_path


class Head(nn.Module):
    def __init__(self,dim,temporal):
        super().__init__()
        self.input=nn.Conv1d(dim,32,1)
        self.layers=nn.ModuleList([nn.Conv1d(32,32,3 if temporal else 1,padding=d if temporal else 0,dilation=d if temporal else 1) for d in [1,2,4]])
        self.output=nn.Conv1d(32,1,1)
    def forward(self,x):
        h=F.gelu(self.input(x))
        for layer in self.layers:h=h+F.gelu(layer(h))
        return self.output(h).squeeze(1)


def scores(model,items,key,mean,std):
    result={}
    with torch.inference_mode():
        for item in items:
            x=np.clip((item['x'][key]-mean)/std,-10,10)
            logits=model(torch.from_numpy(x.T.copy()).unsqueeze(0).cuda())
            result[item['id']]=torch.sigmoid(logits)[0].cpu().numpy()
    return result


def fit(train,val,key,temporal,seed,steps):
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
    joined=np.concatenate([i['x'][key][i['mask']] for i in train])
    mean=joined.mean(axis=0);std=np.maximum(joined.std(axis=0),.01)
    model=Head(len(mean),temporal).cuda()
    optimizer=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.005)
    positive=sum(float(i['y'][i['mask']].sum()) for i in train)
    negatives=sum(int(i['mask'].sum()) for i in train)-positive
    weight=torch.tensor(min(30.,negatives/max(positive,1)),device='cuda')
    prepared=[]
    for item in train:
        a=torch.from_numpy(np.clip((item['x'][key]-mean)/std,-10,10).T.copy()).cuda()
        prepared.append((a,torch.from_numpy(item['y']).cuda(),torch.from_numpy(item['mask'].astype(np.float32)).cuda()))
    rng=np.random.default_rng(seed);best=-1.;state=None;history=[]
    for step in range(1,steps+1):
        model.train();xs=[];ys=[];ms=[]
        for _ in range(8):
            x,y,m=prepared[int(rng.integers(len(prepared)))];length=128
            begin=int(rng.integers(max(1,x.shape[1]-length+1)))
            xx=x[:,begin:begin+length];yy=y[begin:begin+length];mm=m[begin:begin+length]
            pad=length-len(yy)
            xs.append(F.pad(xx,(0,pad)));ys.append(F.pad(yy,(0,pad)));ms.append(F.pad(mm,(0,pad)))
        logits=model(torch.stack(xs));target=torch.stack(ys);mask=torch.stack(ms)
        loss=(F.binary_cross_entropy_with_logits(logits,target,reduction='none',pos_weight=weight)*mask).sum()/mask.sum().clamp_min(1)
        optimizer.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);optimizer.step()
        if step%60==0 or step==steps:
            model.eval();value=evaluate(val,scores(model,val,key,mean,std))['selection_score']
            history.append(dict(step=step,loss=float(loss.detach().cpu()),validation_A=value))
            if value>best:
                best=value;state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()};best_step=step
    model.load_state_dict(state);model.eval()
    return model,mean,std,dict(best_validation_A=best,best_step=best_step,history=history,parameters=sum(p.numel() for p in model.parameters()),positive_weight=float(weight.cpu()))


def main(args):
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False
    items,cohort_path=load([HERE/p for p in args.receipts],args.allow_partial,HERE/args.vector_receipts if args.vector_receipts else None,HERE/args.cohort)
    assert torch.cuda.is_available() and len(items)>=8
    out=HERE/'runs'/args.run
    if out.exists():raise RuntimeError('Output exists')
    out.mkdir(parents=True)
    # Stable source-only assignment, independent of labels and outcomes.
    groups=sorted({i['group'] for i in items});rng=np.random.default_rng(917);rng.shuffle(groups)
    folds={g:k%4 for k,g in enumerate(groups)}
    methods=[(k,t) for k in ['diff','vector','fusion'] for t in [False,True]]
    protocol=dict(jira='S15P31E109-91',status='running',cohort_sha256=sha(cohort_path),endpoint_exclusion_epsilon_s=.001,code_sha256=sha(__file__),selector_and_evaluation_code_sha256=sha(__file__),
                  feature_receipts=[dict(path=p,sha256=sha(HERE/p)) for p in args.receipts],actual_video_ids=[i['id'] for i in items],
                  vector_receipts=dict(path=args.vector_receipts,sha256=sha(HERE/args.vector_receipts)) if args.vector_receipts else None,
                  partial_cohort=args.allow_partial,torch=torch.__version__,python=platform.python_version(),device=torch.cuda.get_device_name(),
                  folds=folds,fold_policy='test fold k, validation fold (k+1)%4, train other two; whole source groups stay together',
                  budgets=BUDGETS,steps=args.steps,seeds=args.seeds,models='32-channel MLP or noncausal TCN, 3 residual layers, dilation 1/2/4',
                  target='Does this grid-centered 1s symmetric pair bracket ANY checked training-reference boundary? Union is a training target, not consensus. Unannotated interior points are weak negatives.',
                  selector='Peak-prioritized score ranking; add frames at center +/-0.5s, deduplicate, then prefix exact frame budget. One fixed nested order, no labels or boundary counts.',
                  metric='Macro per video, average separate author references within video; nearest selected left < reference <= nearest selected right, total gap <=1s. Also pooled reference counts.',
                  preprocessing='Train-only per-feature mean/std, std floor .01, clip normalized to +/-10. Offline VOD permits future context. Vector uses normalized frozen embedding, abs neighboring difference and past cosine changes.',
                  evaluation_status='Grouped cross-validation on already used development collection, NOT untouched final evaluation.',paid_calls=0)
    dump(out/'protocol.json',protocol)
    summary={};pooled={};selections=[]
    for baseline in ['uniform','uniform_pairs','raw_diff','raw_hsv','raw_vector']:
        pred={} if baseline in ['uniform','uniform_pairs'] else {i['id']:i[baseline] for i in items}
        result=cohort_reports(items,pred,uniform=baseline=='uniform',uniform_pairs=baseline=='uniform_pairs',details=True)
        summary[baseline]=result;dump(out/(baseline+'.json'),result)
    for key,temporal in methods:
        name=key+('_tcn' if temporal else '_mlp');ensemble={i['id']:[] for i in items}
        for fold in range(4):
            train=[i for i in items if folds[i['group']] not in [fold,(fold+1)%4]]
            val=[i for i in items if folds[i['group']]==(fold+1)%4]
            test=[i for i in items if folds[i['group']]==fold]
            assert {i['group'] for i in train}.isdisjoint({i['group'] for i in val+test})
            for seed in args.seeds:
                start=time.perf_counter();model,mean,std,receipt=fit(train,val,key,temporal,seed,args.steps)
                prediction=scores(model,test,key,mean,std)
                for vid,value in prediction.items():ensemble[vid].append(value)
                directory=out/name/f'fold{fold}_seed{seed}';directory.mkdir(parents=True)
                torch.save(dict(state_dict={k:v.cpu() for k,v in model.state_dict().items()},mean=mean,std=std),directory/'checkpoint.pt')
                np.savez_compressed(directory/'test_scores.npz',**prediction)
                receipt.update(train_ids=[i['id'] for i in train],validation_ids=[i['id'] for i in val],test_ids=[i['id'] for i in test],seconds=time.perf_counter()-start)
                dump(directory/'receipt.json',receipt)
                print(json.dumps(dict(method=name,fold=fold,seed=seed,validation=receipt['best_validation_A'],seconds=receipt['seconds'])),flush=True)
                del model
        prediction={k:np.mean(v,axis=0) for k,v in ensemble.items()}
        assert all(len(v)==len(args.seeds) for v in ensemble.values())
        result=cohort_reports(items,prediction,details=True);summary[name]=result
        np.savez_compressed(out/(name+'_oof_scores.npz'),**prediction)
        dump(out/(name+'.json'),result)
        dump(out/'summary.json',summary)
    assert sha(__file__)==protocol['code_sha256']
    protocol.update(status='completed',video_count=len(items),source_groups=len(groups))
    dump(out/'protocol.json',protocol)
    print(json.dumps(dict(status='completed',curves={k:[r['macro_video_rate'] for r in v['curve']] for k,v in summary.items()})),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--receipts',nargs='+',required=True)
    p.add_argument('--steps',type=int,default=480);p.add_argument('--seeds',nargs='+',type=int,default=[104,205]);p.add_argument('--allow-partial',action='store_true')
    p.add_argument('--vector-receipts',help='Optional pinned DINO receipts for a shared learned/nonlearned vector representation')
    p.add_argument('--cohort',default='runs/20261020_cohort_audit_v1/cohort.json')
    main(p.parse_args())
