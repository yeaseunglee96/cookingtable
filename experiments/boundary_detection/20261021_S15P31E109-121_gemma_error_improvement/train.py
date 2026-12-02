"""Finite feature/regularization experiment with validation-only model and decoder selection."""
import copy,itertools,json,pathlib
import numpy as np
import torch
from torch import nn
from cache_scores import HERE,OLD,core,fixed
from decode import decode,evaluate

BaseHead=core.Head
class RegularHead(BaseHead):
    def __init__(self,dim,cfg):
        super().__init__(dim,cfg);self.dropout=nn.Dropout(cfg['dropout'])
    def forward(self,x):
        h=self.dropout(torch.nn.functional.gelu(self.input(x)))
        for layer in self.layers:h=h+self.dropout(torch.nn.functional.gelu(layer(h)))
        return self.output(h).squeeze(1)

def transform(split,variant):
    result=copy.deepcopy(split)
    for items in result.values():
        for i in items:
            x=i['x']['gemma'];e=x[:,:768];d=x[:,768:]
            prev=np.concatenate([e[:1],e[:-1]])
            if variant['features']=='diff':x=d
            elif variant['features']=='signed':x=np.concatenate([e-prev,d],axis=1)
            elif variant['features']=='context':
                # Compare symmetric temporal neighborhoods, without accessing labels.
                pad=np.pad(e,((4,4),(0,0)),mode='edge')
                left=np.mean([pad[4-k:4-k+len(e)] for k in [1,2,3,4]],axis=0)
                right=np.mean([pad[4+k:4+k+len(e)] for k in [1,2,3,4]],axis=0)
                x=np.concatenate([np.abs(right-left),d],axis=1)
            i['x']['gemma']=x.astype(np.float32)
    return result

def main():
    out=HERE/'runs/train_v1';out.mkdir(parents=True,exist_ok=False)
    training,split,receipts,audit=fixed.inputs(core.read(OLD/'config.yaml'))
    variants=[dict(name=n,features=f,width=w,dropout=d,weight_decay=wd) for n,f,w,d,wd in [
        ('early','both',32,0,.005),('diff','diff',16,.2,.05),('signed','signed',16,.2,.05),
        ('context','context',16,.2,.05),('diff_wide','diff',32,.3,.05),('appearance_regular','both',16,.3,.05)]]
    grid=[dict(mode=m,floor=f,sigma=s,spacing=d,shift=0) for m,f,s,d in itertools.product(
        ['peaks','episode_edges'],[.025,.05,.1,.15,.2,.3,.4,.5,.6,.7,.8,.9],[0,.5],[1,2,3,4])]
    seeds=[104,205,306,407,508]
    protocol=dict(at=core.now(),variants=variants,seeds=seeds,steps=200,validation_every=5,decoder_grid=grid,
        checkpoint='minimum validation weighted BCE per seed',selection='across variants and decoder: validation FP<46, maximum TP then minimum FP then stable id',
        source_sha256=core.sha(__file__),core_sha256=core.sha(OLD/'core_snapshot.py'),decoder_sha256=core.sha(HERE/'decode.py'),
        input_receipts=receipts,input_audit=audit,training_base=training,test_exposed=True,test_used_for_selection=False)
    core.dump(out/'protocol.json',protocol);(out/'source_snapshot.py').write_bytes(pathlib.Path(__file__).read_bytes())
    torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;core.Head=RegularHead
    allrows=[];allcurves={}
    for v in variants:
        sp=transform(split,v);cfg=dict(training,**{k:v[k] for k in ['width','dropout','weight_decay']},steps=200,validation_every=5)
        scores=[]
        for seed in seeds:
            model,mean,std,rec=core.fit(sp['train'],sp['validation'],'gemma',seed,cfg,out/v['name']/f'seed{seed}','cuda')
            scores.append(core.predict(model,sp['validation'],'gemma',mean,std,'cuda'))
            print(json.dumps(dict(variant=v['name'],seed=seed,best_step=rec['best_step'])),flush=True)
        curves={'mean__'+i['id']:np.mean([s[i['id']] for s in scores],axis=0) for i in sp['validation']}
        allcurves.update({v['name']+'__'+k:val for k,val in curves.items()})
        for dec in grid:
            met,_=evaluate(sp['validation'],curves,dec)
            allrows.append(dict(id=len(allrows),variant=v['name'],config=dec,**met))
    core.dump(out/'validation_grid.json',allrows);np.savez_compressed(out/'validation_scores.npz',**allcurves)
    selected=min([r for r in allrows if r['fp']<46],key=lambda r:(-r['tp'],r['fp'],r['id']))
    core.dump(out/'selection_freeze.json',dict(at=core.now(),selected=selected,protocol_sha256=core.sha(out/'protocol.json'),
        validation_grid_sha256=core.sha(out/'validation_grid.json'),test_forward_count=0))
    v=next(v for v in variants if v['name']==selected['variant']);sp=transform(split,v)
    cfg=dict(training,**{k:v[k] for k in ['width','dropout','weight_decay']},steps=200,validation_every=5)
    curves={};seedcurves=[]
    for seed in seeds:
        folder=out/v['name']/f'seed{seed}';rec=core.read(folder/'receipt.json');assert core.sha(folder/'best.pt')==rec['checkpoint_sha256']
        ck=torch.load(folder/'best.pt',map_location='cpu',weights_only=False);model=RegularHead(len(ck['mean']),cfg).cuda();model.load_state_dict(ck['state_dict'])
        seedcurves.append(core.predict(model,[i for items in sp.values() for i in items],'gemma',ck['mean'],ck['std'],'cuda'))
    for i in [i for items in sp.values() for i in items]:
        curves['mean__'+i['id']]=np.mean([s[i['id']] for s in seedcurves],axis=0)
        for seed,s in zip(seeds,seedcurves):curves[f'seed{seed}__'+i['id']]=s[i['id']]
    np.savez_compressed(out/'selected_scores.npz',**curves)
    result={}
    for name,items in sp.items():
        result[name]={}
        for tol in [1,3,5]:
            met,rows=evaluate(items,curves,selected['config'],tol);result[name][str(tol)]=met
            if tol==1:core.dump(out/f'{name}_predictions.json',rows)
    core.dump(out/'results.json',result)
    print(json.dumps(dict(selected=selected,results=result)),flush=True)

if __name__=='__main__':main()
