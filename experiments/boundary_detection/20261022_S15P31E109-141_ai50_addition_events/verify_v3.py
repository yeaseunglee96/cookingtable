"""Independent arithmetic audit, feature integrity, masks and CPU replay."""
import argparse,itertools,time
import numpy as np,torch
from common import *
from experiment import EventTCN,load_items,ensemble,decode,evaluate,iou_matrix,target

def independent_count(pred,ref,metric):
 # Augmenting-path maximum bipartite matching, independent of Hungarian scorer.
 edges=[]
 for p in pred:
  row=[]
  for j,r in enumerate(ref):
   overlap=max(0,min(p['end_s'],r['end_s'])-max(p['start_s'],r['start_s']));union=max(p['end_s'],r['end_s'])-min(p['start_s'],r['start_s']);iou=overlap/max(union,1e-8)
   ok=iou>=metric if isinstance(metric,float) else max(abs(p['start_s']-r['start_s']),abs(p['end_s']-r['end_s']))<=1+1e-8
   if ok:row.append(j)
  edges.append(row)
 matched={}
 def augment(i,seen):
  for j in edges[i]:
   if j in seen:continue
   seen.add(j)
   if j not in matched or augment(matched[j],seen):matched[j]=i;return True
  return False
 return sum(augment(i,set()) for i in range(len(pred)))

def unit_checks():
 # Convolution RF verified by dependency propagation, not just the formula text.
 got={}
 for ds in [[1,2],[1,2,4],[1,2,4,8]]:
  deps={0}
  for d in ds:deps={x+k*d for x in deps for k in [-1,0,1]}
  assert deps==set(range(-sum(ds),sum(ds)+1));got[str(ds)]=len(deps)
 np.testing.assert_allclose(iou_matrix([[0,1],[2,3]],[[0,1],[.5,1.5]]),[[1,1/3],[0,0]])
 # Closely spaced paired intervals must survive; no2second NMS.
 t=np.arange(0,4,.2);p=np.zeros((len(t),4),np.float32);p[:,2:]=.4
 for center in [.6,1.6]:j=np.argmin(abs(t-center));p[j,:2]=.95
 pred=decode(t,p,4,.5);assert len(pred)==2 and pred[1]['start_s']-pred[0]['start_s']<2
 # Closed mask and half-open occupancy, known1second event contains exactly5 samples.
 v=dict(unknown_intervals_closed_s=[[0,.2]],segments=[dict(start_s=1,end_s=2,label='Adding liquid',reviewed=False)])
 y,m,rm=target(t,v);assert y[:,0].sum()==5 and not m[0].any() and not m[1].any();assert y[t==2,0].sum()==0
 # maximum-cardinality fixture, where greedy closest pairing can fail.
 pp=[dict(start_s=0,end_s=2),dict(start_s=0,end_s=1)];rr=[dict(start_s=0,end_s=1),dict(start_s=1,end_s=2)]
 assert independent_count(pp,rr,.3)==2
 return got

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',default='events_v1');a=ap.parse_args();run=H/'runs'/a.run;cfg=read(H/'protocol.json');fr=read(run/'selection_freeze.json');began=time.perf_counter();torch.set_num_threads(4)
 assert sha(H/'protocol.json')==fr['protocol_sha256'];assert sha(OLD/'data/dataset.json')==cfg['dataset_sha256'];vs=videos();assert all(not s['reviewed'] for v in vs for s in v['segments'])
 rf=unit_checks();originals={s:{v['original_sha256'] for v in vs if v['split']==s} for s in ['train','validation','test']};groups={s:{v['source_group'] for v in vs if v['split']==s} for s in originals}
 for x,y in itertools.combinations(originals,2):assert not originals[x]&originals[y];assert not groups[x]&groups[y]
 nobs=0;feature_hashes={};maxerr=0;maxprob=0;maxstrict=0;maxgpu=0;replay_arrays=0;metric_rows=0;normalizers=0;cpu_decoded_count_differences=[]
 for v in vs:
  p=H/'features5'/(v['id']+'.npz');assert sha(p)==read(p.with_suffix('.json'))['sha256'];feature_hashes[v['id']]=sha(p)
  with np.load(p,allow_pickle=False) as z:
   t=z['timestamps_s'];n=len(t);assert t[0]==0 and np.all(np.diff(t)>0);assert len(np.unique(np.floor(t*5+1e-4)))==n;assert t[-1]<=v['duration_s'] and np.max(np.diff(t))<.3
   assert z['spatial'].shape==(n,2304) and z['motion'].shape==(n,72);assert np.isfinite(z['spatial']).all() and np.isfinite(z['motion']).all();np.testing.assert_array_equal(z['support_intervals_s'][:,1],t);np.testing.assert_array_equal(z['support_intervals_s'][:,0],np.r_[0,t[:-1]]);nobs+=n
 for arm in cfg['arms']:
  items=load_items(arm);train=[i for i in items if i['meta']['split']=='train'];sel=[i for i in items if i['id'] in cfg['selection_validation']];case=next(i for i in items if i['id'].startswith(CASE));scores=np.load(run/(arm+'_all_eval_scores.npz'));moms=np.concatenate([i['x'][i['m'][:,0].astype(bool)] for i in train]).astype(np.float64);mean=moms.mean(0).astype(np.float32);std=np.maximum(moms.std(0),.01).astype(np.float32);del moms
  raw=[];gpu_raw=[];cpu_scores={}
  for seed in cfg['seeds']:
   p=run/'models'/arm/f'seed{seed}'/'best.pt';assert sha(p)==fr['checkpoint_hashes'][str(p.relative_to(run))];ck=torch.load(p,map_location='cpu',weights_only=False)
   assert set(ck['train_ids'])=={i['id'] for i in train};assert set(ck['validation_selection_ids'])==set(cfg['selection_validation']);assert case['id'] not in ck['train_ids']+ck['validation_selection_ids'];np.testing.assert_allclose(ck['mean'],mean,rtol=1e-5,atol=1e-6);np.testing.assert_allclose(ck['std'],std,rtol=1e-5,atol=1e-6);normalizers+=1
   model=EventTCN(len(mean),cfg['arms'][arm]).eval();model.load_state_dict(ck['state_dict']);one={}
   with torch.inference_mode():
    for i in items:
     if i['meta']['split']=='train':continue
     x=np.clip((i['x']-ck['mean'])/ck['std'],-10,10).astype(np.float32);one[i['id']]=model(torch.from_numpy(x.T.copy())[None])[0].T.numpy()
   gm=EventTCN(len(mean),cfg['arms'][arm]).cuda().eval();gm.load_state_dict(ck['state_dict']);gpu_one={}
   with torch.inference_mode():
    for i in items:
     if i['meta']['split']=='train':continue
     x=np.clip((i['x']-ck['mean'])/ck['std'],-10,10).astype(np.float32);xx=torch.from_numpy(x.T.copy())[None].cuda()
     torch.backends.cudnn.allow_tf32=False;torch.backends.cuda.matmul.allow_tf32=False
     strict=gm(xx)[0].T.cpu().numpy();maxstrict=max(maxstrict,float(abs(strict-one[i['id']]).max()));np.testing.assert_allclose(strict,one[i['id']],rtol=.00001,atol=.0001)
     torch.backends.cudnn.allow_tf32=True
     gpu_one[i['id']]=gm(xx)[0].T.cpu().numpy()
   raw.append(one);gpu_raw.append(gpu_one)
  for cid in scores.files:
   rep=ensemble([x[cid] for x in raw]);err=float(abs(rep-scores[cid]).max());maxerr=max(maxerr,err);prob_error=float(abs(rep[:,:2]-scores[cid][:,:2]).max());maxprob=max(maxprob,prob_error);np.testing.assert_allclose(rep[:,:2],scores[cid][:,:2],rtol=0,atol=.0005);reproduced_gpu=ensemble([x[cid] for x in gpu_raw]);maxgpu=max(maxgpu,float(abs(reproduced_gpu-scores[cid]).max()));np.testing.assert_allclose(reproduced_gpu,scores[cid],rtol=.000001,atol=.00001);cpu_scores[cid]=rep;replay_arrays+=1
  if arm==fr['selected']:selected_cpu_case=cpu_scores[cfg['case']]
  result=read(run/(arm+'_results.json'))
  for split,metrics in result.items():
   for metric,r in metrics.items():
    mt=metric if metric=='edges1s' else float(metric);tp=fp=fn=0
    for row in r['per_clip']:
     n=independent_count(row['predictions'],row['references'],mt);assert n==row['tp'];assert len(row['predictions'])-n==row['fp'];assert len(row['references'])-n==row['fn'];tp+=n;fp+=len(row['predictions'])-n;fn+=len(row['references'])-n;metric_rows+=1
    assert (tp,fp,fn)==(r['tp'],r['fp'],r['fn']);assert abs(2*tp/max(1,2*tp+fp+fn)-r['f1'])<1e-12
  for split,subset in [('selection_validation',sel),('validation',[i for i in items if i['meta']['split']=='validation']),('case',[case]),('development_test',[i for i in items if i['meta']['split']=='test'])]:
   replay=evaluate(subset,cpu_scores,fr['validation_selection'][arm]['threshold']);original=result[split]['0.3']
   if (replay['tp'],replay['fp'],replay['fn'])!=(original['tp'],original['fp'],original['fn']):cpu_decoded_count_differences.append(dict(arm=arm,split=split,cpu=[replay[k] for k in ['tp','fp','fn']],gpu=[original[k] for k in ['tp','fp','fn']]))
  grid=[evaluate(sel,scores,t) for t in cfg['threshold_grid']];best=max(grid,key=lambda r:(r['f1'],r['recall'],r['threshold']));frozen=fr['validation_selection'][arm]
  assert all(best[k]==frozen[k] for k in ['threshold','tp','fp','fn','f1'])
 winner=max(cfg['arms'],key=lambda arm:(fr['validation_selection'][arm]['f1'],fr['validation_selection'][arm]['recall'],fr['validation_selection'][arm]['threshold']));assert winner==fr['selected'];assert sha(OLD/'data/dataset.json')==cfg['dataset_sha256']
 from predict import infer
 import common,experiment
 def forbidden():raise AssertionError('Inference tried to read labels')
 common.videos=forbidden;experiment.videos=forbidden
 cid=cfg['case'];v=next(v for v in vs if v['id']==cid)
 info,t,replayed=infer(run,GEMMA/'features'/(cid+'.npz'),H/'features5'/(cid+'.npz'),v['duration_s'])
 expected=np.load(run/(winner+'_all_eval_scores.npz'))[cid];label_free_err=float(abs(replayed-expected).max());np.testing.assert_allclose(replayed[:,:2],expected[:,:2],rtol=0,atol=.0005);np.testing.assert_array_equal(replayed,selected_cpu_case);assert info['predictions']==decode(t,selected_cpu_case,v['duration_s'],fr['threshold'])
 dump(run/'case_label_free_inference.json',info);np.savez_compressed(run/'case_label_free_inference.npz',timestamps_s=t,scores=replayed)
 dump(run/'feature-hashes.json',feature_hashes)
 dump(run/'verification.json',dict(status='PASS',unit_dependency_sets=rf,dense_clips=len(vs),dense_observations=nobs,normalizers_recomputed=normalizers,cpu_replay_arrays=replay_arrays,max_cpu_gpu_output_error=maxerr,max_probability_error=maxprob,probability_atol=.0005,strict_cpu_cuda_raw_max_error=maxstrict,strict_raw_atol=.0001,strict_raw_rtol=.00001,gpu_saved_replay_max_error=maxgpu,gpu_saved_replay_atol=.00001,gpu_saved_replay_rtol=.000001,cpu_decoded_count_differences=cpu_decoded_count_differences,repair='Preserve failed verify.py and verify_v2.py logs. Verify original TF32 CUDA replay against saved scores, verify CPU raw logits against strict FP32 CUDA before nonlinear distance expansion, measure CPU/TF32 drift and decoder count differences explicitly. No score/checkpoint/selection changes.',independent_augmenting_path_metric_rows=metric_rows,source_dataset_unchanged=True,all_source_segments_still_reviewed_false=True,original_and_source_group_split_disjoint=True,case_excluded_from_all_selection=True,selection_recomputed=True,label_free_case_replay=True,label_free_error=label_free_err,paid_provider_calls=0,wall_s=time.perf_counter()-began,review='Same-agent independent arithmetic and CPU replay, not human review'))
 print(read(run/'verification.json'))
if __name__=='__main__':main()
