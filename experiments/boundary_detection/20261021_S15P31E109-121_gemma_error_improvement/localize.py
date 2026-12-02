"""Boundary vicinity classification plus supervised continuous time correction."""
import copy,itertools,json,pathlib,time,hashlib
import numpy as np
import torch
from torch.nn import functional as F
from cache_scores import HERE,OLD,core,fixed
from train import RegularHead,transform
from scipy.ndimage import gaussian_filter1d

class Localizer(RegularHead):
    def __init__(self,dim,cfg):
        super().__init__(dim,cfg);self.output=torch.nn.Conv1d(cfg['width'],2,1)
    def forward(self,x):
        h=self.dropout(F.gelu(self.input(x)))
        for layer in self.layers:h=h+self.dropout(F.gelu(layer(h)))
        y=self.output(h);return y[:,0],3*torch.tanh(y[:,1])

def prepare(items,mean,std):
    result=[]
    for i in items:
        distance=i['bounds'][None,:]-i['times'][:,None]
        nearest=distance[np.arange(len(distance)),np.argmin(abs(distance),axis=1)]
        target=(abs(nearest)<=2).astype(np.float32)
        result.append((torch.from_numpy(core.normalize(i,'gemma',mean,std).T.copy()).cuda(),
            torch.from_numpy(target).cuda(),torch.from_numpy(i['mask']).cuda(),torch.from_numpy(nearest.astype(np.float32)).cuda()))
    return result

def lossfn(logits,offset,y,m,delta,weight):
    cls=(F.binary_cross_entropy_with_logits(logits,y,pos_weight=weight,reduction='none')*m).sum()/m.sum().clamp_min(1)
    positive=m&(y>0);reg=(F.smooth_l1_loss(offset,delta.clamp(-3,3),reduction='none')*positive).sum()/positive.sum().clamp_min(1)
    return cls+.5*reg

def predict(model,items,mean,std):
    model.eval();result={}
    with torch.inference_mode():
        for i in items:
            logit,offset=model(torch.from_numpy(core.normalize(i,'gemma',mean,std).T.copy()).unsqueeze(0).cuda())
            result['score__'+i['id']]=torch.sigmoid(logit)[0].cpu().numpy();result['offset__'+i['id']]=offset[0].cpu().numpy()
    return result

def fit(train,val,cfg,seed,out):
    torch.manual_seed(seed);torch.cuda.manual_seed_all(seed);rng=np.random.default_rng(seed)
    joined=np.concatenate([i['x']['gemma'][i['mask']] for i in train]);mean=joined.mean(0);std=np.maximum(joined.std(0),.01)
    tr=prepare(train,mean,std);va=prepare(val,mean,std)
    n=sum(int(m.sum()) for _,y,m,d in tr);p=sum(float(y[m].sum()) for _,y,m,d in tr);weight=torch.tensor(min(30,(n-p)/max(p,1)),device='cuda')
    model=Localizer(len(mean),cfg).cuda();opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.05)
    best=float('inf');hist=[];order=hashlib.sha256();start=time.perf_counter()
    for step in range(1,301):
        model.train();batch=[[],[],[],[]]
        for _ in range(8):
            number=int(rng.integers(len(tr)));x,y,m,d=tr[number];begin=int(rng.integers(max(1,len(y)-128+1)));end=begin+128;pad=max(0,end-len(y));order.update(f'{number}:{begin};'.encode())
            for dest,value in zip(batch,[x[:,begin:end],y[begin:end],m[begin:end],d[begin:end]]):dest.append(F.pad(value,(0,pad)))
        x,y,m,d=[torch.stack(b) for b in batch];logit,offset=model(x);loss=lossfn(logit,offset,y,m,d,weight)
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
        if step%10==0:
            model.eval()
            with torch.inference_mode():
                values=[float(lossfn(*model(x.unsqueeze(0)),y.unsqueeze(0),m.unsqueeze(0),d.unsqueeze(0),weight)) for x,y,m,d in va]
            value=float(np.mean(values));hist.append(dict(step=step,validation_loss=value,train_loss=float(loss.detach())))
            if value<best:best=value;beststep=step;state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
    model.load_state_dict(state);out.mkdir(parents=True);torch.save(dict(state_dict=state,mean=mean,std=std),out/'best.pt')
    core.dump(out/'receipt.json',dict(seed=seed,best_step=beststep,history=hist,steps=300,checkpoint_sha256=core.sha(out/'best.pt'),
        positive_weight=float(weight),train_ids=[i['id'] for i in train],validation_ids=[i['id'] for i in val],sample_order_sha256=order.hexdigest(),elapsed_seconds=time.perf_counter()-start))
    return model,mean,std

def decode(i,z,c):
    s=z['score__'+i['id']];offset=z['offset__'+i['id']];y=gaussian_filter1d(s,c['sigma']) if c['sigma'] else s
    active=np.flatnonzero((y>=c['floor'])&(i['times']>0)&(i['times']<i['duration_s']))
    if c['mode']=='peaks':
        active=active[(active>0)&(active<len(y)-1)];active=active[(y[active]>=y[active-1])&(y[active]>y[active+1])]
    else:
        groups=np.split(active,np.flatnonzero(np.diff(active)>1)+1)
        active=np.unique([j for g in groups if len(g) for j in [g[0],g[-1]]]).astype(int)
    chosen=[]
    for j in sorted(active,key=lambda j:(-float(y[j]),int(j))):
        t=float(i['times'][j]+c['correction']*offset[j])
        if 0<t<i['duration_s'] and all(abs(t-v)>=c['spacing'] for v in chosen):chosen.append(t)
    return np.sort(chosen)

def evaluate(items,z,c,tol=1):
    total=np.zeros(3,dtype=int);rows=[]
    for i in items:
        pred=decode(i,z,c);m=core.counts(pred,i['bounds'],tol);total+=m
        rows.append(dict(video_id=i['id'],times=pred.tolist(),**core.metric(*m)))
    return core.metric(*map(int,total)),rows

def main():
    out=HERE/'runs/localize_v1';out.mkdir(parents=True,exist_ok=False)
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'))
    variants=[dict(name=f,features=f,width=16,dropout=.2,weight_decay=.05) for f in ['diff','context','both']]
    grid=[dict(mode=m,floor=f,sigma=s,spacing=d,correction=c) for m,f,s,d,c in itertools.product(
        ['peaks','edges'],[.05,.1,.2,.3,.4,.5,.6,.7,.8,.9],[0,.5],[1,2,3],[0,1])]
    seeds=[104,205,306,407,508]
    protocol=dict(at=core.now(),variants=variants,seeds=seeds,steps=300,validation_every=10,grid=grid,
        target_radius_s=2,offset_radius_s=3,regression_loss_weight=.5,classification='weighted BCE',regression='smooth L1 on positive vicinity samples',
        checkpoint='mean per-video validation total loss',selection='validation FP<46 max TP then min FP then stable id',
        source_sha256=core.sha(__file__),features_source_sha256=core.sha(HERE/'train.py'),input_receipts=receipts,test_exposed=True,test_selection=False)
    core.dump(out/'protocol.json',protocol);(out/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    rows=[];curves={}
    for v in variants:
        sp=transform(split,v);scores=[];cfg=dict(training,width=16,dropout=.2)
        for seed in seeds:
            model,mean,std=fit(sp['train'],sp['validation'],cfg,seed,out/v['name']/f'seed{seed}');scores.append(predict(model,sp['validation'],mean,std))
            print(json.dumps(dict(variant=v['name'],seed=seed)),flush=True)
        z={k:np.mean([s[k] for s in scores],axis=0) for k in scores[0]}
        curves.update({v['name']+'__'+k:a for k,a in z.items()})
        for c in grid:
            met,_=evaluate(sp['validation'],z,c);rows.append(dict(id=len(rows),variant=v['name'],config=c,**met))
    core.dump(out/'validation_grid.json',rows);np.savez_compressed(out/'validation_scores.npz',**curves)
    selected=min([r for r in rows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    core.dump(out/'selection_freeze.json',dict(at=core.now(),selected=selected,protocol_sha256=core.sha(out/'protocol.json'),validation_grid_sha256=core.sha(out/'validation_grid.json'),test_forward_count=0))
    v=next(v for v in variants if v['name']==selected['variant']);sp=transform(split,v);scores=[];allitems=[i for items in sp.values() for i in items]
    for seed in seeds:
        folder=out/v['name']/f'seed{seed}';ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False);model=Localizer(len(ck['mean']),dict(training,width=16,dropout=.2)).cuda();model.load_state_dict(ck['state_dict'])
        scores.append(predict(model,allitems,ck['mean'],ck['std']))
    z={k:np.mean([s[k] for s in scores],axis=0) for k in scores[0]};np.savez_compressed(out/'selected_scores.npz',**z,**{f'seed{s}__'+k:a for s,ss in zip(seeds,scores) for k,a in ss.items()})
    result={}
    for name,items in sp.items():
        result[name]={}
        for tol in [1,3,5]:
            met,pred=evaluate(items,z,selected['config'],tol);result[name][str(tol)]=met
            if tol==1:core.dump(out/f'{name}_predictions.json',pred)
    core.dump(out/'results.json',result);print(json.dumps(dict(selected=selected,result=result)),flush=True)

if __name__=='__main__':main()
