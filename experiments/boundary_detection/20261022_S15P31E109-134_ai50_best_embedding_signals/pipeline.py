"""AI50-only original-excluded crossfit and curve stacking, no old32 inputs."""
import argparse,copy,pathlib,random,subprocess,time,traceback
import numpy as np,torch
from torch.nn import functional as F
import temporal as c
import ai50_model as am
import ai50_evaluate as ev
from signals import kts_signals
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2]


def load_data(cfg):
 old=R/cfg['dataset_root'];ds=c.read(old/'data/dataset.json');manifest=c.read(H/'features/manifest.json')
 assert c.read(old/'data/READY.json')['dataset_sha256']==c.sha(old/'data/dataset.json')
 assert ds['dataset_commit']=='c19dd00720751f2aae3b950cce6f8ad67b04e1dd'
 assert manifest['status']=='READY' and len(ds['videos'])==65 and ds['reference_status']=='unreviewed_ai_only'
 assert c.sha(old/'data/dataset.json')==manifest['dataset_sha256']
 items=[];receipts=[];split={s:[] for s in ['train','validation','test']}
 for m in ds['videos']:
  assert not m['human_reviewed'] and all(s['reviewed'] is False for s in m['segments'])
  assert c.sha(old/m['feature_path'])==m['feature_sha256']
  a=am.load_features(old,m);path=H/'features'/(m['id']+'.npz');rec=c.read(path.with_suffix('.json'))
  assert c.sha(path)==rec['sha256']
  with np.load(path) as z:
   e=z['frames'].copy();times=z['timestamps'].copy()
  np.testing.assert_array_equal(times,a['timestamps_s'])
  e=e/np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-6)
  x=np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(e[1:]-e[:-1])]])
  i=dict(id=m['id'],group=m['original_sha256'],collection=m['source_group'],duration_s=m['duration_s'],times=times,
    bounds=am.eligible_boundaries(m),y=a['targets'],mask=am.mode_mask(a,'fusion'),x={'gemma':x},meta=m,arrays=a)
  split[m['split']].append(i);items.append(i)
  receipts.append(dict(id=m['id'],original=m['original_sha256'],split=m['split'],source_group=m['source_group'],
    old_feature_sha256=c.sha(old/m['feature_path']),gemma_sha256=rec['sha256']))
 groups={s:{i['group'] for i in v} for s,v in split.items()};collections={s:{i['collection'] for i in v} for s,v in split.items()}
 assert [len(groups[s]) for s in split]==[30,16,4]
 assert not any(groups[a]&groups[b] or collections[a]&collections[b] for a,b in [('train','validation'),('train','test'),('validation','test')])
 return split,receipts,ds


def eligible(items):return [i for i in items if i['mask'].any()]


def fit_gemma(train,held,seed,cfg,out):
 tc=dict(cfg,steps=cfg['base_steps'],validation_every=cfg['base_steps'])
 pool=eligible(train);model,mean,std,rec=c.fit(pool,pool,'gemma',seed,tc,out,'cuda')
 ss=c.predict(model,held,'gemma',mean,std,'cuda');del model
 return ss,rec


def fit_difference(train,held,seed,cfg,out):
 random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
 norm=am.fit_normalization([(i['meta'],i['arrays']) for i in train]);pool=eligible(train)
 model=am.TemporalBoundaryModel({'difference':45,'embedding':576},'difference').cuda()
 optimizer=torch.optim.Adam(model.parameters(),lr=.001)
 prepared=[(am.tensor_inputs(i['arrays'],norm,'cuda'),torch.tensor(i['y'],device='cuda'),torch.tensor(i['mask'],device='cuda')) for i in pool]
 schedule=np.random.default_rng(seed).integers(0,len(pool),size=cfg['base_steps']);losses=[];start=time.perf_counter()
 for j in schedule:
  x,y,m=prepared[int(j)];optimizer.zero_grad(set_to_none=True);loss=F.binary_cross_entropy_with_logits(model(x)[m],y[m]);assert torch.isfinite(loss)
  loss.backward();optimizer.step();losses.append(float(loss.detach().cpu()))
 out.mkdir(parents=True,exist_ok=False)
 torch.save(dict(config={'dimensions':{'difference':45,'embedding':576},'mode':'difference','width':32,'kernel':3,'dilations':[1,2,4]},normalization=norm,weights=model.cpu().state_dict(),seed=seed,updates=cfg['base_steps']),out/'checkpoint.pt')
 model.cuda().eval();ss={}
 with torch.inference_mode():
  for i in held:ss[i['id']]=torch.sigmoid(model(am.tensor_inputs(i['arrays'],norm,'cuda'))).cpu().numpy()
 rec=dict(seed=seed,steps=cfg['base_steps'],best_step=cfg['base_steps'],train_ids=[i['id'] for i in train],sgd_ids=[i['id'] for i in pool],
  held_ids=[i['id'] for i in held],normalization='all TRAIN valid observed features as original128',losses=losses,elapsed_seconds=time.perf_counter()-start,
  checkpoint_sha256=c.sha(out/'checkpoint.pt'))
 c.dump(out/'receipt.json',rec);del model
 return ss,rec


def difference_predict(path,items,device='cuda'):
 model,ck=am.restore_checkpoint(path,device);ss={}
 with torch.inference_mode():
  for i in items:ss[i['id']]=torch.sigmoid(model(am.tensor_inputs(i['arrays'],ck['normalization'],device))).cpu().numpy()
 return ss


def channels(p,k,d,arm):
 if arm=='gemma_context':return p[:,None]
 if arm=='fusion6_context':return np.column_stack([p,k])
 return np.column_stack([p,k,d]).astype(np.float32)


def score(items,ss,threshold):
 # Same closed-unknown/support masks and matching as frozen128.
 videos=[(i['meta'],dict(i['arrays'])) for i in items]
 return ev.score_split(videos,ss,threshold,'fusion')


def select(items,ss,cfg):
 grid=[score(items,ss,t) for t in cfg['thresholds']]
 best=sorted(grid,key=lambda r:(-r['micro']['1']['f1'],r['micro']['1']['fp'],-r['threshold']))[0]
 return best,[dict(threshold=r['threshold'],micro=r['micro']) for r in grid]


def main():
 p=argparse.ArgumentParser();p.add_argument('--run',required=True);args=p.parse_args();cfg=c.read(H/'config.yaml')
 out=H/'runs'/args.run;out.mkdir(parents=True,exist_ok=False);start=time.perf_counter()
 try:
  torch.set_num_threads(4);torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
  torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
  split,receipts,ds=load_data(cfg);allitems=[i for s in split for i in split[s]]
  sources=['pipeline.py','temporal.py','signals.py','ai50_model.py','ai50_evaluate.py','config.yaml','extract.py','predict.py','tests.py','verify.py','report.py']
  (out/'source').mkdir();hashes={}
  for n in sources:(out/'source'/n).write_bytes((H/n).read_bytes());hashes[n]=c.sha(H/n)
  protocol=dict(task=cfg['task'],utc=c.now(),config=cfg,input_receipts=receipts,dataset_sha256=c.sha(R/cfg['dataset_root']/'data/dataset.json'),
   feature_manifest_sha256=c.sha(H/'features/manifest.json'),source_hashes=hashes,encoder_selection_sha256=c.sha(H/'encoder-selection.json'),
   git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),source_state='local uncommitted snapshots',
   torch=torch.__version__,gpu=torch.cuda.get_device_name(0),old32_input_reads=0,paid_calls=0,
   limitation='Inner crossfit excludes original and all its clips but NOT collection group; one TRAIN collection group. Outer group split unchanged. Test4 previously exposed.')
  c.dump(out/'protocol.json',protocol)
  c.dump(out/'split_manifest.json',{s:[dict(id=i['id'],original=i['group'],collection=i['collection'],valid_samples=int(i['mask'].sum()),boundary_count=len(i['bounds']),duration_s=i['duration_s']) for i in v] for s,v in split.items()})
  originals=sorted({i['group'] for i in split['train']});np.random.default_rng(cfg['oof_seed']).shuffle(originals);foldmap={v:j%4 for j,v in enumerate(originals)}
  oof={'gemma':{},'difference':{}};audit=[];fits=[]
  for fold in range(4):
   train=[i for i in split['train'] if foldmap[i['group']]!=fold];held=[i for i in split['train'] if foldmap[i['group']]==fold]
   assert not {i['group'] for i in train}&{i['group'] for i in held}
   for branch,fn in [('gemma',fit_gemma),('difference',fit_difference)]:
    seeds=[]
    for seed in cfg['seeds']:
     ss,r=fn(train,held,seed,cfg,out/'oof'/f'fold{fold}'/branch/f'seed{seed}');seeds.append(ss);fits.append(r)
     print(f'OOF {fold} {branch} {seed} {r["elapsed_seconds"]:.2f}s',flush=True)
    for i in held:oof[branch][i['id']]=np.mean([ss[i['id']] for ss in seeds],axis=0)
   audit.append(dict(fold=fold,train_ids=[i['id'] for i in train],held_ids=[i['id'] for i in held],train_originals=sorted({i['group'] for i in train}),held_originals=sorted({i['group'] for i in held}),same_collection=True))
  c.dump(out/'oof_audit.json',dict(foldmap=foldmap,folds=audit,strict_collection_group_oof=False))
  baseval={};baseall={branch:dict(ss) for branch,ss in oof.items()}
  for branch,fn in [('gemma',fit_gemma),('difference',fit_difference)]:
   seeds=[]
   for seed in cfg['seeds']:
    ss,r=fn(split['train'],split['validation'],seed,cfg,out/'base_full'/branch/f'seed{seed}');seeds.append(ss);fits.append(r)
   baseval[branch]={i['id']:np.mean([ss[i['id']] for ss in seeds],axis=0) for i in split['validation']};baseall[branch].update(baseval[branch])
  ks={};kb={};cuts={}
  for i in split['train']+split['validation']:
   ks[i['id']],kb[i['id']],cuts[i['id']]=kts_signals(i['x']['gemma'][:,:768],i['times'],i['duration_s'],cfg)
   for arm in cfg['arms']:i['x'][arm]=channels(baseall['gemma'][i['id']],ks[i['id']],baseall['difference'][i['id']],arm)
  valscores={'gemma_tcn':baseval['gemma'],'ai50_difference':baseval['difference'],'kts_curve':{i['id']:kb[i['id']] for i in split['validation']}}
  for arm in cfg['arms']:
   predictions=[];tc=dict(cfg,steps=cfg['meta_steps'],dilations=[] if arm=='fusion7_point' else cfg['dilations'])
   for seed in cfg['seeds']:
    model,mean,std,r=c.fit(eligible(split['train']),eligible(split['validation']),arm,seed,tc,out/'meta'/arm/f'seed{seed}','cuda');fits.append(r)
    predictions.append(c.predict(model,split['validation'],arm,mean,std,'cuda'));del model
    print(f'Meta {arm} {seed} best{r["best_step"]}',flush=True)
   valscores[arm]={i['id']:np.mean([ss[i['id']] for ss in predictions],axis=0) for i in split['validation']}
  selected={};grids={}
  for m,ss in valscores.items():selected[m],grids[m]=select(split['validation'],ss,cfg)
  c.dump(out/'validation_results.json',selected);c.dump(out/'validation_grid.json',grids)
  checkpoints={p.relative_to(out).as_posix():c.sha(p) for pattern in ['best.pt','checkpoint.pt'] for p in out.rglob(pattern)}
  chosen=sorted(selected,key=lambda m:(-selected[m]['micro']['1']['f1'],selected[m]['micro']['1']['fp'],m))[0]
  freeze=dict(utc=c.now(),selected_method=chosen,thresholds={m:r['threshold'] for m,r in selected.items()},source_hashes=hashes,
    checkpoint_hashes=checkpoints,test_forwards_before_freeze=0,
    test_forward_definition='Trainable boundary heads only. Frozen label-blind Gemma feature extraction on all65 is permitted before selection.',
    protocol_sha256=c.sha(out/'protocol.json'))
  c.dump(out/'selection_freeze.json',freeze);freeze_sha=c.sha(out/'selection_freeze.json')
  # First test forwards after all selection choices frozen.
  testbase={}
  for branch in ['gemma','difference']:
   seeds=[]
   for seed in cfg['seeds']:
    directory=out/'base_full'/branch/f'seed{seed}'
    if branch=='difference':ss=difference_predict(directory/'checkpoint.pt',split['test'])
    else:
     ck=torch.load(directory/'best.pt',map_location='cpu',weights_only=False);model=c.Head(len(ck['mean']),cfg).cuda();model.load_state_dict(ck['state_dict'])
     ss=c.predict(model,split['test'],'gemma',ck['mean'],ck['std'],'cuda');del model
    seeds.append(ss)
   testbase[branch]={i['id']:np.mean([ss[i['id']] for ss in seeds],axis=0) for i in split['test']};baseall[branch].update(testbase[branch])
  for i in split['test']:
   ks[i['id']],kb[i['id']],cuts[i['id']]=kts_signals(i['x']['gemma'][:,:768],i['times'],i['duration_s'],cfg)
   for arm in cfg['arms']:i['x'][arm]=channels(testbase['gemma'][i['id']],ks[i['id']],testbase['difference'][i['id']],arm)
  testscores={'gemma_tcn':testbase['gemma'],'ai50_difference':testbase['difference'],'kts_curve':{i['id']:kb[i['id']] for i in split['test']}}
  for arm in cfg['arms']:
   seeds=[];tc=dict(cfg,dilations=[] if arm=='fusion7_point' else cfg['dilations'])
   for seed in cfg['seeds']:
    ck=torch.load(out/'meta'/arm/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False);model=c.Head(len(ck['mean']),tc).cuda();model.load_state_dict(ck['state_dict'])
    seeds.append(c.predict(model,split['test'],arm,ck['mean'],ck['std'],'cuda'));del model
   testscores[arm]={i['id']:np.mean([ss[i['id']] for ss in seeds],axis=0) for i in split['test']}
  testreports={m:score(split['test'],ss,freeze['thresholds'][m]) for m,ss in testscores.items()}
  c.dump(out/'test_results.json',testreports);c.dump(out/'kts_cuts.json',cuts)
  for name,ss in [('validation_scores',valscores),('test_scores',testscores),('base_curves',baseall)]:
   np.savez_compressed(out/(name+'.npz'),**{m+'__'+vid:v for m,scores in ss.items() for vid,v in scores.items()})
  np.savez_compressed(out/'kts_curves.npz',**ks)
  assert c.sha(out/'selection_freeze.json')==freeze_sha and all(c.sha(H/n)==v for n,v in hashes.items())
  c.dump(out/'completion.json',dict(status='evaluation_complete_verification_pending',new_models=len(fits),updates=sum(r['steps'] for r in fits),fit_seconds=sum(r['elapsed_seconds'] for r in fits),elapsed_s=time.perf_counter()-start,
    selection_freeze_sha256=freeze_sha,old32_inputs_used=0,paid_calls=0));print('COMPLETE',flush=True)
 except Exception as e:c.dump(out/'failure.json',dict(error=str(e),traceback=traceback.format_exc()));raise


if __name__=='__main__':main()
