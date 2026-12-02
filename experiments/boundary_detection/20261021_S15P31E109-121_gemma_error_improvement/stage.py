"""Variable-count Gemma boundary detector with within-stage hard negatives and stage-pair supervision."""
import csv,itertools,json,pathlib,time,hashlib
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from scipy.ndimage import gaussian_filter1d
from cache_scores import HERE,ROOT,OLD,core,fixed

RADII=[1,4,8]
class StageNet(nn.Module):
    def __init__(self,dim):
        super().__init__();self.input=nn.Conv1d(dim,32,1)
        self.layers=nn.ModuleList([nn.Conv1d(32,32,3,padding=d,dilation=d) for d in [1,2,4]])
        self.project=nn.Conv1d(768,16,1);self.pair=nn.Sequential(nn.Conv1d(32,16,1),nn.GELU(),nn.Conv1d(16,1,1))
        self.output=nn.Sequential(nn.Conv1d(32+16*3,32,1),nn.GELU(),nn.Dropout(.2),nn.Conv1d(32,1,1))
    def forward(self,x):
        h=F.gelu(self.input(x))
        for layer in self.layers:h=h+F.dropout(F.gelu(layer(h)),.2,self.training)
        z=F.normalize(self.project(x[:,:768]),dim=1);features=[];pairs=[];dist=[]
        for r in RADII:
            p=F.pad(z,(r,r),mode='replicate');left=p[:,:,:z.shape[2]];right=p[:,:,2*r:2*r+z.shape[2]]
            delta=abs(left-right);features.append(delta);pairs.append(self.pair(torch.cat([delta,left*right],dim=1))[:,0]);dist.append(1-(left*right).sum(1))
        return self.output(torch.cat([h,*features],dim=1))[:,0],torch.stack(pairs,1),torch.stack(dist,1)

def labels(items,receipts):
    refs={r['id']:r for r in receipts};result={}
    for i in items:
        rows=list(csv.DictReader((ROOT/refs[i['id']]['csv_path']).open(encoding='utf-8-sig',newline='')));sid=np.full(len(i['times']),-1,dtype=np.int64)
        for n,row in enumerate(rows):sid[(i['times']>=float(row['start_s']))&(i['times']<float(row['end_s']))]=n
        assert np.all(sid[i['mask']]>=0)
        motion=np.linalg.norm(i['x']['gemma'][:,768:],axis=1);cut=float(np.quantile(motion[i['mask']],.75))
        far=np.min(abs(i['times'][:,None]-i['bounds'][None,:]),axis=1)>2
        hard=(motion>=cut)&far&i['mask']
        pairs=[];valid=[]
        for r in RADII:
            left=np.clip(np.arange(len(sid))-r,0,len(sid)-1);right=np.clip(np.arange(len(sid))+r,0,len(sid)-1)
            pairs.append((sid[left]!=sid[right]).astype(np.float32))
            valid.append((sid[left]>=0)&(sid[right]>=0)&(np.arange(len(sid))>=r)&(np.arange(len(sid))<len(sid)-r))
        result[i['id']]=dict(stage=sid,hard=hard,pair=np.asarray(pairs),pairmask=np.asarray(valid))
    return result

def prepared(items,lab,mean,std):
    return [tuple(torch.from_numpy(a.copy()).cuda() for a in [core.normalize(i,'gemma',mean,std).T,i['y'],i['mask'],lab[i['id']]['hard'],lab[i['id']]['pair'],lab[i['id']]['pairmask']]) for i in items]

def lossfn(output,target,weight,spec):
    logits,pair,dist=output;y,mask,hard,py,pm=target
    importance=1+spec['hard_weight']*hard.float()
    boundary=(F.binary_cross_entropy_with_logits(logits,y,pos_weight=weight,reduction='none')*mask*importance).sum()/(mask*importance).sum().clamp_min(1)
    # Balance same/different stage pairs within each scale; no class-name prediction.
    pairloss=0;contrast=0
    for k in range(3):
        valid=pm[:,k];yy=py[:,k];n=valid.sum();p=(yy*valid).sum();w=((n-p)/p.clamp_min(1)).clamp(1,10)
        pairloss+=(F.binary_cross_entropy_with_logits(pair[:,k],yy,pos_weight=w,reduction='none')*valid).sum()/n.clamp_min(1)/3
        contrast+=(((1-yy)*dist[:,k].square()+yy*F.relu(.5-dist[:,k]).square())*valid).sum()/n.clamp_min(1)/3
    return boundary+spec['aux_weight']*pairloss+spec['contrast_weight']*contrast

def predict(model,items,mean,std):
    model.eval();result={}
    with torch.inference_mode():
        for i in items:
            logits,pair,dist=model(torch.from_numpy(core.normalize(i,'gemma',mean,std).T.copy()).unsqueeze(0).cuda())
            result['score__'+i['id']]=torch.sigmoid(logits)[0].cpu().numpy()
            result['pair__'+i['id']]=torch.sigmoid(pair)[0,0].cpu().numpy()
    return result

def fit(train,val,lab,spec,seed,out):
    torch.manual_seed(seed);torch.cuda.manual_seed_all(seed);rng=np.random.default_rng(seed)
    joined=np.concatenate([i['x']['gemma'][i['mask']] for i in train]);mean=joined.mean(0);std=np.maximum(joined.std(0),.01)
    tr=prepared(train,lab,mean,std);va=prepared(val,lab,mean,std)
    positives=sum(float(i['y'][i['mask']].sum()) for i in train);n=sum(int(i['mask'].sum()) for i in train)
    weight=torch.tensor(min(30,(n-positives)/positives),device='cuda');model=StageNet(len(mean)).cuda();opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.05)
    best=float('inf');hist=[];order=hashlib.sha256();start=time.perf_counter()
    for step in range(1,401):
        model.train();batch=[[] for _ in range(6)]
        for _ in range(8):
            number=int(rng.integers(len(tr)));row=tr[number];begin=int(rng.integers(max(1,row[0].shape[-1]-128+1)));end=begin+128;pad=max(0,end-row[0].shape[-1]);order.update(f'{number}:{begin};'.encode())
            for dest,value in zip(batch,row):dest.append(F.pad(value[...,begin:end],(0,pad)))
        x,*target=[torch.stack(b) for b in batch]
        # Pair contexts near crop edges are replicated; exclude these auxiliary targets.
        target[-1]=target[-1].clone();target[-1][...,:8]=False;target[-1][...,-8:]=False
        loss=lossfn(model(x),target,weight,spec);assert torch.isfinite(loss)
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        if step%10==0:
            model.eval()
            with torch.inference_mode():values=[float(lossfn(model(row[0].unsqueeze(0)),[a.unsqueeze(0) for a in row[1:]],weight,spec)) for row in va]
            value=float(np.mean(values));hist.append(dict(step=step,validation_loss=value,train_loss=float(loss.detach())))
            if value<best:best=value;beststep=step;state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
    model.load_state_dict(state);out.mkdir(parents=True);torch.save(dict(state_dict=state,mean=mean,std=std),out/'best.pt')
    core.dump(out/'receipt.json',dict(seed=seed,spec=spec,steps=400,best_step=beststep,history=hist,checkpoint_sha256=core.sha(out/'best.pt'),
        train_ids=[i['id'] for i in train],validation_ids=[i['id'] for i in val],positive_weight=float(weight),sample_order_sha256=order.hexdigest(),elapsed_seconds=time.perf_counter()-start))
    return model,mean,std

def decode(i,z,c):
    y=(1-c['pair_fusion'])*z['score__'+i['id']]+c['pair_fusion']*z['pair__'+i['id']]
    if c['sigma']:y=gaussian_filter1d(y,c['sigma'])
    active=np.arange(1,len(y)-1);active=active[(y[active]>=c['threshold'])&(y[active]>=y[active-1])&(y[active]>y[active+1])]
    chosen=[]
    for j in sorted(active,key=lambda j:(-float(y[j]),int(j))):
        t=float(i['times'][j])
        if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    return np.sort(chosen)

def evaluate(items,z,c,tol=1):
    total=np.zeros(3,dtype=int);rows=[]
    for i in items:
        pred=decode(i,z,c);m=core.counts(pred,i['bounds'],tol);total+=m;rows.append(dict(video_id=i['id'],times=pred.tolist(),**core.metric(*m)))
    return core.metric(*map(int,total)),rows

def main():
    out=HERE/'runs/stage_v1';out.mkdir(parents=True,exist_ok=False)
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'));allitems=[i for items in split.values() for i in items];lab=labels(allitems,receipts)
    specs=[dict(name='boundary_only',hard_weight=0,aux_weight=0,contrast_weight=0),
        dict(name='stage_pairs',hard_weight=2,aux_weight=.25,contrast_weight=.1),dict(name='stage_strong',hard_weight=4,aux_weight=.5,contrast_weight=.25)]
    grid=[dict(threshold=t,sigma=s,spacing=d,pair_fusion=a) for t,s,d,a in itertools.product([.05,.1,.15,.2,.3,.4,.5,.6,.7,.8,.9],[0,.5],[1,2,3],[0,.25,.5])]
    seeds=[104,205,306,407,508]
    protocol=dict(at=core.now(),specs=specs,grid=grid,seeds=seeds,steps=400,validation_every=10,pair_radii=RADII,
        target_radius_s=.5,checkpoint='mean per-video validation loss within each spec',
        selection='stage variants only: validation FP<46 maximize TP then minimize FP then stable id; ablation separately, never test-select',
        source_sha256=core.sha(__file__),core_sha256=core.sha(OLD/'core_snapshot.py'),input_receipts=receipts,input_audit=audit,
        no_fixed_rate=True,no_minimum_count=True,no_maximum_count=True,test_development_exposed=True,test_used_for_selection=False,
        hard_negative='same reviewed segment interior, >2s from any boundary, top quartile Gemma frame difference per video; training only',paid_calls=0)
    core.dump(out/'protocol.json',protocol);(out/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    core.dump(out/'supervision_audit.json',dict(videos=[dict(id=i['id'],split=next(s for s,v in split.items() if any(j['id']==i['id'] for j in v)),hard_negatives=int(lab[i['id']]['hard'].sum()),segments=int(lab[i['id']]['stage'].max()+1)) for i in allitems],labels_for_inference=False))
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    curves={};rows=[]
    for spec in specs:
        scores=[]
        for seed in seeds:
            model,mean,std=fit(split['train'],split['validation'],lab,spec,seed,out/spec['name']/f'seed{seed}');scores.append(predict(model,split['validation'],mean,std))
            print(json.dumps(dict(spec=spec['name'],seed=seed,best_step=core.read(out/spec['name']/f'seed{seed}'/'receipt.json')['best_step'])),flush=True)
        z={k:np.mean([s[k] for s in scores],axis=0) for k in scores[0]};curves.update({spec['name']+'__'+k:a for k,a in z.items()})
        for c in grid:
            if spec['name']=='boundary_only' and c['pair_fusion']!=0:continue
            met,_=evaluate(split['validation'],z,c);rows.append(dict(id=len(rows),spec=spec['name'],config=c,**met))
    core.dump(out/'validation_grid.json',rows);np.savez_compressed(out/'validation_scores.npz',**curves)
    choose=lambda rr:min([r for r in rr if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    selected=choose([r for r in rows if r['spec']!='boundary_only']);ablation=choose([r for r in rows if r['spec']=='boundary_only'])
    core.dump(out/'selection_freeze.json',dict(at=core.now(),selected=selected,ablation=ablation,protocol_sha256=core.sha(out/'protocol.json'),validation_grid_sha256=core.sha(out/'validation_grid.json'),test_forward_count=0))
    results={}
    for method,sel in [('stage',selected),('ablation',ablation)]:
        scores=[]
        for seed in seeds:
            folder=out/sel['spec']/f'seed{seed}';ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False);model=StageNet(len(ck['mean'])).cuda();model.load_state_dict(ck['state_dict']);scores.append(predict(model,allitems,ck['mean'],ck['std']))
        z={k:np.mean([s[k] for s in scores],axis=0) for k in scores[0]};np.savez_compressed(out/f'{method}_scores.npz',**z,**{f'seed{s}__'+k:a for s,ss in zip(seeds,scores) for k,a in ss.items()})
        results[method]={}
        for name,items in split.items():
            results[method][name]={}
            for tol in [1,3,5]:
                met,pred=evaluate(items,z,sel['config'],tol);results[method][name][str(tol)]=met
                if tol==1:core.dump(out/f'{method}_{name}_predictions.json',pred)
    core.dump(out/'results.json',results);print(json.dumps(dict(selected=selected,ablation=ablation,results=results)),flush=True)

if __name__=='__main__':main()
