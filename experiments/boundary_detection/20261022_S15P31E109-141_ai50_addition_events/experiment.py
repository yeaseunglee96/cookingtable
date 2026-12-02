"""Train short-context event TCNs; freeze selection excluding the named case."""
import argparse,copy,random,shutil,time
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from scipy.optimize import linear_sum_assignment
from common import *

class EventTCN(nn.Module):
 def __init__(self,dim,dilations,width=32):
  super().__init__();self.input=nn.Conv1d(dim,width,1);self.layers=nn.ModuleList([nn.Conv1d(width,width,3,padding=d,dilation=d) for d in dilations]);self.output=nn.Conv1d(width,4,1)
 def forward(self,x):
  h=F.gelu(self.input(x))
  for layer in self.layers:h=h+F.gelu(layer(h))
  return self.output(h)

def target(t,v):
 y=np.zeros((len(t),4),np.float32);valid=mask(t,v);cm=valid.copy();rm=np.zeros(len(t),np.float32)
 for e in events(v):
  a,b=e['start_s'],e['end_s'];inside=(t>=a)&(t<b);y[inside,0]=1
  if not e['eligible']:cm[inside]=False;continue
  center=(a+b)/2;sigma=max(.25,min(1,(b-a)/4));g=np.exp(-.5*((t-center)/sigma)**2).astype(np.float32)
  closer=g>y[:,1];y[closer,1]=g[closer]
  reg=closer&(np.abs(t-center)<=sigma)&inside
  y[reg,2]=np.log1p(t[reg]-a);y[reg,3]=np.log1p(b-t[reg]);rm[reg]=g[reg]
 return y,np.column_stack([valid,cm]).astype(np.float32),rm

def load_items(arm):
 dense=arm.startswith('spatial5');items=[]
 for v in videos():
  cid=v['id']
  with np.load(GEMMA/'features'/(cid+'.npz'),allow_pickle=False) as z:
   g=z['frames'].astype(np.float32);gt=z['timestamps'].astype(np.float64)
  g/=np.maximum(np.linalg.norm(g,axis=1,keepdims=True),1e-6);gd=np.r_[np.zeros_like(g[:1]),abs(g[1:]-g[:-1])]
  if dense:
   with np.load(H/'features5'/(cid+'.npz'),allow_pickle=False) as z:
    t=z['timestamps_s'].copy();sp=z['spatial'].astype(np.float32);motion=z['motion'].astype(np.float32)
   ix=np.clip(np.searchsorted(gt,t,side='right')-1,0,len(gt)-1)
   assert np.all(gt[ix]<=t+1e-5),'future Gemma samples'
   x=np.column_stack([g[ix],gd[ix],sp,motion])
  else:t=gt;x=np.column_stack([g,gd])
  y,m,rm=target(t,v);items.append(dict(id=cid,meta=v,t=t,x=x,y=y,m=m,rm=rm))
 return items

def loss_values(out,y,m,rm,w):
 # B,C,T inputs. Mask all loss at unknown times; center loss additionally ignores ineligible events.
 b=F.binary_cross_entropy_with_logits(out[:,:2],y[:,:2],reduction='none',pos_weight=w[None,:,None]);cls=(b*m).sum((0,2))/m.sum((0,2)).clamp_min(1)
 reg=(F.smooth_l1_loss(out[:,2:],y[:,2:],reduction='none')*rm[:,None]).sum()/ (2*rm.sum()).clamp_min(1)
 return cls.sum()+.5*reg

def fit(items,arm,seed,cfg,outdir):
 train=[i for i in items if i['meta']['split']=='train'];val=[i for i in items if i['id'] in cfg['selection_validation']]
 assert not any(i['id'].startswith(CASE) for i in train+val)
 random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
 # float64 streaming moments of TRAIN-only observations, never validation/test.
 count=0;s=np.zeros(train[0]['x'].shape[1],np.float64);ss=s.copy()
 for i in train:
  x=i['x'][i['m'][:,0].astype(bool)].astype(np.float64);count+=len(x);s+=x.sum(0);ss+=(x*x).sum(0)
 mean=(s/count).astype(np.float32);std=np.maximum(np.sqrt(np.maximum(ss/count-(s/count)**2,0)),.01).astype(np.float32)
 norm=lambda i:np.clip((i['x']-mean)/std,-10,10).astype(np.float32)
 data=[dict(x=norm(i),y=i['y'],m=i['m'],rm=i['rm']) for i in train]
 positives=[(j,e) for j,i in enumerate(train) for e in events(i['meta']) if e['eligible']]
 ps=sum((i['y'][:,:2]*i['m']).sum(0) for i in train);tot=sum(i['m'].sum(0) for i in train);weights=np.minimum(20,(tot-ps)/np.maximum(ps,1)).astype(np.float32)
 w=torch.from_numpy(weights).cuda();model=EventTCN(len(mean),cfg['arms'][arm],cfg['width']).cuda();opt=torch.optim.AdamW(model.parameters(),lr=cfg['lr'],weight_decay=cfg['weight_decay']);rng=np.random.default_rng(seed)
 history=[];best=float('inf');state=None;began=time.perf_counter();L=cfg['crop'];batch=cfg['batch']
 for step in range(1,cfg['steps']+1):
  xs=[];ys=[];ms=[];rs=[]
  for j in range(batch):
   if j<batch//2:
    k,e=positives[int(rng.integers(len(positives)))];center=int(np.searchsorted(train[k]['t'],(e['start_s']+e['end_s'])/2));start=center-L//2+int(rng.integers(-L//4,L//4+1))
   else:k=int(rng.integers(len(data)));start=int(rng.integers(max(1,len(data[k]['x'])-L+1)))
   d=data[k];start=max(0,min(start,max(0,len(d['x'])-L)));stop=min(len(d['x']),start+L);n=stop-start
   xs.append(np.pad(d['x'][start:stop],((0,L-n),(0,0))));ys.append(np.pad(d['y'][start:stop],((0,L-n),(0,0))));ms.append(np.pad(d['m'][start:stop],((0,L-n),(0,0))));rs.append(np.pad(d['rm'][start:stop],(0,L-n)))
  x=torch.from_numpy(np.stack(xs).transpose(0,2,1).copy()).cuda();y=torch.from_numpy(np.stack(ys).transpose(0,2,1).copy()).cuda();m=torch.from_numpy(np.stack(ms).transpose(0,2,1).copy()).cuda();rm=torch.from_numpy(np.stack(rs)).cuda()
  model.train();opt.zero_grad();loss=loss_values(model(x),y,m,rm,w);loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
  if step%100==0:
   model.eval();sums=[]
   with torch.inference_mode():
    for i in val:
     o=model(torch.from_numpy(norm(i).T.copy())[None].cuda());vl=loss_values(o,torch.from_numpy(i['y'].T.copy())[None].cuda(),torch.from_numpy(i['m'].T.copy())[None].cuda(),torch.from_numpy(i['rm'])[None].cuda(),w);sums.append((float(vl),float(i['m'][:,0].sum())))
   score=sum(a*b for a,b in sums)/sum(b for a,b in sums);history.append(dict(step=step,train_loss=float(loss),validation_loss=score))
   if score<best:best=score;state=copy.deepcopy(model.cpu().state_dict());model.cuda();beststep=step
 model.load_state_dict(state);model.eval();pred={}
 with torch.inference_mode():
  # TEST not forwarded until selection freeze; do only train/validation here.
  for i in items:
   if i['meta']['split']=='test':continue
   pred[i['id']]=model(torch.from_numpy(norm(i).T.copy())[None].cuda())[0].T.cpu().numpy()
 outdir.mkdir(parents=True,exist_ok=False);torch.save(dict(state_dict=state,mean=mean,std=std,arm=arm,seed=seed,step=beststep,protocol_sha256=sha(H/'protocol.json'),train_ids=[i['id'] for i in train],validation_selection_ids=[i['id'] for i in val]),outdir/'best.pt')
 np.savez_compressed(outdir/'validation_outputs.npz',**{k:v for k,v in pred.items() if k in {i['id'] for i in items if i['meta']['split']=='validation'}})
 dump(outdir/'training.json',dict(history=history,best_step=beststep,best_validation_loss=best,wall_s=time.perf_counter()-began,weights=weights.tolist(),normalizer_count=count,train_ids=[i['id'] for i in train],validation_selection_ids=[i['id'] for i in val],checkpoint_sha256=sha(outdir/'best.pt')))
 print(arm,seed,'best',beststep,'val loss',round(best,4),'seconds',round(time.perf_counter()-began,1),flush=True)
 return pred

def ensemble(raw):
 # Ensemble probabilities, and positive distances in seconds, not raw logits.
 p=np.mean([1/(1+np.exp(-np.clip(x[:,:2],-50,50))) for x in raw],0)
 d=np.mean([np.expm1(np.clip(x[:,2:],0,np.log1p(120))) for x in raw],0)
 return np.column_stack([p,d]).astype(np.float32)

def iou_matrix(a,b):
 a=np.asarray(a,np.float64).reshape(-1,2);b=np.asarray(b,np.float64).reshape(-1,2)
 overlap=np.maximum(0,np.minimum(a[:,None,1],b[None,:,1])-np.maximum(a[:,None,0],b[None,:,0]));union=np.maximum(a[:,None,1],b[None,:,1])-np.minimum(a[:,None,0],b[None,:,0])
 return overlap/np.maximum(union,1e-8)

def decode(t,p,duration,threshold):
 score=np.sqrt(p[:,0]*p[:,1]);local=(score>=np.r_[-1,score[:-1]])&(score>np.r_[score[1:],-1]);ids=np.flatnonzero(local&(score>=threshold));chosen=[]
 for j in sorted(ids,key=lambda j:(-float(score[j]),float(t[j]))):
  a=max(0,float(t[j]-p[j,2]));b=min(duration,float(t[j]+p[j,3]));candidate=[a,b]
  if b-a<.08:continue
  if chosen and (iou_matrix([candidate],[[x['start_s'],x['end_s']] for x in chosen])>.3).any():continue
  chosen.append(dict(start_s=a,end_s=b,center_s=float(t[j]),score=float(score[j])))
 return sorted(chosen,key=lambda x:x['start_s'])

def evaluate(items,scores,threshold,metric=.3):
 rows=[];tp=fp=fn=0
 for i in items:
  allpred=decode(i['t'],scores[i['id']],i['meta']['duration_s'],threshold);ref=[e for e in events(i['meta']) if e['eligible']];ignored=[e for e in events(i['meta']) if not e['eligible']]
  pred=[];ignore=[]
  for p in allpred:
   center=p['center_s'];bad=not bool(mask(np.array([center]),i['meta'])[0]) or any(e['start_s']<=center<e['end_s'] for e in ignored)
   (ignore if bad else pred).append(p)
  aa=[[p['start_s'],p['end_s']] for p in pred];bb=[[e['start_s'],e['end_s']] for e in ref];iou=iou_matrix(aa,bb)
  ok=(iou>=metric) if isinstance(metric,float) else (np.max(np.abs(np.asarray(aa).reshape(-1,1,2)-np.asarray(bb).reshape(1,-1,2)),axis=2)<=1+1e-8)
  pairs=[]
  if len(pred) and len(ref):
   a,b=linear_sum_assignment(np.where(ok,-1-iou/(max(iou.shape)+1),0));pairs=[dict(prediction_index=int(x),reference_index=int(y),tiou=float(iou[x,y])) for x,y in zip(a,b) if ok[x,y]]
  n=len(pairs);tp+=n;fp+=len(pred)-n;fn+=len(ref)-n;rows.append(dict(id=i['id'],predictions=pred,ignored_predictions=ignore,references=ref,matches=pairs,tp=n,fp=len(pred)-n,fn=len(ref)-n))
 return dict(threshold=threshold,metric=metric,tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn),per_clip=rows)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='events_v1');ap.add_argument('--arms',nargs='*');a=ap.parse_args();cfg=freeze_protocol();out=H/'runs'/a.run;out.mkdir(parents=True,exist_ok=True);torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;began=time.perf_counter()
 arms=a.arms or list(cfg['arms']);summaries={};all_scores={};all_items={}
 for arm in arms:
  items=load_items(arm);all_items[arm]=items;preds=[]
  for seed in cfg['seeds']:
   loc=out/'models'/arm/f'seed{seed}'
   if loc.exists():
    z=np.load(loc/'validation_outputs.npz');preds.append({k:z[k] for k in z.files})
   else:preds.append(fit(items,arm,seed,cfg,loc,'cuda') if False else fit(items,arm,seed,cfg,loc))
  val=[i for i in items if i['meta']['split']=='validation'];scores={i['id']:ensemble([p[i['id']] for p in preds]) for i in val};all_scores[arm]=scores
  selection=[i for i in val if i['id'] in cfg['selection_validation']];grid=[evaluate(selection,scores,t) for t in cfg['threshold_grid']]
  best=max(grid,key=lambda r:(r['f1'],r['recall'],r['threshold']));summaries[arm]={k:v for k,v in best.items() if k!='per_clip'}
  np.savez_compressed(out/(arm+'_validation_scores.npz'),**scores);dump(out/(arm+'_threshold_grid.json'),[{k:v for k,v in z.items() if k!='per_clip'} for z in grid]);dump(out/'selection_progress.json',summaries)
 if set(arms)!=set(cfg['arms']):return
 selected=max(summaries,key=lambda arm:(summaries[arm]['f1'],summaries[arm]['recall'],summaries[arm]['threshold']));threshold=summaries[selected]['threshold']
 freeze=dict(selected=selected,threshold=threshold,validation_selection=summaries,case_excluded=True,protocol_sha256=sha(H/'protocol.json'),checkpoint_hashes={str(p.relative_to(out)):sha(p) for p in sorted((out/'models').glob('*/*/best.pt'))},source_hashes={p.name:sha(p) for p in H.glob('*.py')},frozen_before_test_forward=True)
 dump(out/'selection_freeze.json',freeze);results={}
 for arm in arms:
  items=all_items[arm];threshold=summaries[arm]['threshold'];scores=all_scores[arm];test=[i for i in items if i['meta']['split']=='test'];pr=[]
  for seed in cfg['seeds']:
   ck=torch.load(out/'models'/arm/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False);model=EventTCN(len(ck['mean']),cfg['arms'][arm]).cuda().eval();model.load_state_dict(ck['state_dict']);raw={}
   with torch.inference_mode():
    for i in test:
     x=np.clip((i['x']-ck['mean'])/ck['std'],-10,10).astype(np.float32);raw[i['id']]=model(torch.from_numpy(x.T.copy())[None].cuda())[0].T.cpu().numpy()
   pr.append(raw)
  for i in test:scores[i['id']]=ensemble([x[i['id']] for x in pr])
  np.savez_compressed(out/(arm+'_all_eval_scores.npz'),**scores)
  result={}
  for split,subset in [('selection_validation',[i for i in items if i['id'] in cfg['selection_validation']]),('validation',[i for i in items if i['meta']['split']=='validation']),('case',[i for i in items if i['id'].startswith(CASE)]),('development_test',test)]:
   result[split]={str(metric):evaluate(subset,scores,threshold,metric) for metric in [.3,.5,'edges1s']}
  dump(out/(arm+'_results.json'),result);results[arm]={s:{metric:{k:v for k,v in r.items() if k!='per_clip'} for metric,r in ms.items()} for s,ms in result.items()}
 dump(out/'results_summary.json',results);dump(out/'completion.json',dict(wall_s=time.perf_counter()-began,selected=selected,models=len(arms)*len(cfg['seeds']),updates=len(arms)*len(cfg['seeds'])*cfg['steps'],selection_freeze_sha256=sha(out/'selection_freeze.json')))
 print(json.dumps(dict(selected=selected,threshold=freeze['threshold'],results=results),ensure_ascii=False),flush=True)
if __name__=='__main__':main()
