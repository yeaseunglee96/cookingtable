"""Original exclusion, unchanged AI labels/PTS, independent matching, CPU replay."""
import argparse,pathlib,subprocess,json
import numpy as np,torch
import temporal as c,ai50_model as am
import pipeline as p
H=pathlib.Path(__file__).resolve().parent


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();out=H/'runs'/a.run
 torch.set_num_threads(4);cfg=c.read(H/'config.yaml');protocol=c.read(out/'protocol.json');freeze=c.read(out/'selection_freeze.json')
 split,receipts,ds=p.load_data(cfg);assert receipts==protocol['input_receipts']
 assert c.sha(H/'features/manifest.json')==protocol['feature_manifest_sha256']
 assert c.sha(out/'protocol.json')==freeze['protocol_sha256']
 for name,h in protocol['source_hashes'].items():assert c.sha(H/name)==c.sha(out/'source'/name)==h
 for name,h in freeze['checkpoint_hashes'].items():assert c.sha(out/name)==h
 byid={i['id']:i for s in split for i in split[s]};trainids={i['id'] for i in split['train']};validids={i['id'] for i in split['validation']};testids={i['id'] for i in split['test']}
 bases=np.load(out/'base_curves.npz');ks=np.load(out/'kts_curves.npz')
 for i in byid.values():
  for arm in cfg['arms']:i['x'][arm]=p.channels(bases['gemma__'+i['id']],ks[i['id']],bases['difference__'+i['id']],arm)
 audit=c.read(out/'oof_audit.json');assert audit['strict_collection_group_oof'] is False
 for fold in audit['folds']:
  assert not set(fold['train_originals'])&set(fold['held_originals'])
  assert set(fold['train_ids'])|set(fold['held_ids'])==trainids
  assert not set(fold['train_ids'])&set(fold['held_ids'])
  for orig in {i['group'] for i in split['train']}:
   ids={i['id'] for i in split['train'] if i['group']==orig}
   assert ids<=set(fold['train_ids']) or ids<=set(fold['held_ids'])
 normalizers=0
 for path in out.rglob('receipt.json'):
  r=c.read(path);ids=r['train_ids'];assert set(ids)<=trainids
  if 'oof' in path.parts:
   fold_index=int(path.parents[2].name.removeprefix('fold'));fold=audit['folds'][fold_index]
   expected=set(fold['train_ids'])
   if (path.parent/'best.pt').exists():expected={v for v in expected if byid[v]['mask'].any()}
   assert set(ids)==expected and not set(ids)&set(fold['held_ids'])
  if path.parent.parent.name in ['gemma','difference']:
   assert r['best_step']==400
  if (path.parent/'best.pt').exists():
   ck=torch.load(path.parent/'best.pt',map_location='cpu',weights_only=False)
   arm=r['arm'];joined=np.concatenate([byid[v]['x'][arm][byid[v]['mask']] for v in ids])
   np.testing.assert_array_equal(joined.mean(0),ck['mean']);np.testing.assert_array_equal(np.maximum(joined.std(0),.01),ck['std'])
   if 'meta' in path.parts:
    assert set(r['validation_ids'])<=validids and not set(r['validation_ids'])&testids
    assert min(r['history'],key=lambda v:v['validation_bce'])['step']==r['best_step']
  else:
   ck=torch.load(path.parent/'checkpoint.pt',map_location='cpu',weights_only=False)
   expected=am.fit_normalization([(byid[v]['meta'],byid[v]['arrays']) for v in ids]);assert expected==ck['normalization']
  normalizers+=1
 assert normalizers==28
 matching=0
 for s in ['validation','test']:
  reports=c.read(out/(s+'_results.json'));npzs=np.load(out/(s+'_scores.npz'))
  for method,r in reports.items():
   if s=='validation':
    ss={i['id']:npzs[method+'__'+i['id']] for i in split[s]};best,grid=p.select(split[s],ss,cfg)
    assert json.loads(json.dumps(best))==r and grid==c.read(out/'validation_grid.json')[method]
   for row in r['per_clip']:
    for tol in [1,3]:
     expected=c.counts(np.array(row['predictions_s']),np.array(row['references_s']),tol)
     m=row['metrics'][str(tol)];assert expected==(m['tp'],m['fp'],m['fn']);matching+=1
   for tol in [1,3]:
    total=[sum(row['metrics'][str(tol)][k] for row in r['per_clip']) for k in ['tp','fp','fn']]
    assert c.metric(*total)==r['micro'][str(tol)]
  if s=='validation':
   selected=sorted(reports,key=lambda m:(-reports[m]['micro']['1']['f1'],reports[m]['micro']['1']['fp'],m))[0]
   assert selected==freeze['selected_method']
 original128_weight_errors={}
 for seed in cfg['seeds']:
  oldpath=p.R/cfg['dataset_root']/'runs/ai50_fixed400_v1/difference'/f'seed{seed}'/'checkpoint.pt'
  original=torch.load(oldpath,map_location='cpu',weights_only=False)
  fresh=torch.load(out/'base_full/difference'/f'seed{seed}'/'checkpoint.pt',map_location='cpu',weights_only=False)
  original128_weight_errors[str(seed)]=max(float(torch.max(torch.abs(original['weights'][name]-value))) for name,value in fresh['weights'].items())
 maximum=0.;replayed=0;cpu_scores={}
 for branch in ['gemma','difference']:
  seeds=[]
  for seed in cfg['seeds']:
   path=out/'base_full'/branch/f'seed{seed}'
   if branch=='difference':ss=p.difference_predict(path/'checkpoint.pt',split['test'],'cpu')
   else:
    ck=torch.load(path/'best.pt',map_location='cpu',weights_only=False);model=c.Head(len(ck['mean']),cfg);model.load_state_dict(ck['state_dict'])
    ss=c.predict(model,split['test'],'gemma',ck['mean'],ck['std'],'cpu')
   seeds.append(ss)
  cpu_scores[branch]={i['id']:np.mean([ss[i['id']] for ss in seeds],axis=0) for i in split['test']}
  for i in split['test']:
   err=float(np.max(np.abs(cpu_scores[branch][i['id']]-bases[branch+'__'+i['id']])));maximum=max(maximum,err);assert err<1e-5
 for i in split['test']:
  for arm in cfg['arms']:i['x'][arm]=p.channels(cpu_scores['gemma'][i['id']],ks[i['id']],cpu_scores['difference'][i['id']],arm)
 testscores=np.load(out/'test_scores.npz')
 for arm in cfg['arms']:
  seeds=[]
  for seed in cfg['seeds']:
   ck=torch.load(out/'meta'/arm/f'seed{seed}'/'best.pt',map_location='cpu',weights_only=False)
   tc=dict(cfg,dilations=[] if arm=='fusion7_point' else cfg['dilations']);model=c.Head(len(ck['mean']),tc);model.load_state_dict(ck['state_dict'])
   seeds.append(c.predict(model,split['test'],arm,ck['mean'],ck['std'],'cpu'))
  averaged={i['id']:np.mean([ss[i['id']] for ss in seeds],axis=0) for i in split['test']}
  cpu_report=p.score(split['test'],averaged,freeze['thresholds'][arm]);gpu_report=c.read(out/'test_results.json')[arm]
  for i in split['test']:
   err=float(np.max(np.abs(averaged[i['id']]-testscores[arm+'__'+i['id']])));maximum=max(maximum,err);assert err<1e-5;replayed+=1
  assert [x['predictions_s'] for x in cpu_report['per_clip']]==[x['predictions_s'] for x in gpu_report['per_clip']]
 from predict import infer
 label_free_arrays=0
 for i in split['test']:
  gf=H/'features'/(i['id']+'.npz');df=p.R/cfg['dataset_root']/i['meta']['feature_path']
  for feature_file in [gf,df]:
   with np.load(feature_file,allow_pickle=False) as z:assert not set(z.files)&{'y','targets','boundaries','segments','reviewed'}
  times,scores,events,cuts=infer(out,gf,df,i['duration_s'])
  np.testing.assert_array_equal(times,i['times'])
  for name,values in scores.items():
   err=float(np.max(np.abs(values-testscores[name+'__'+i['id']])));maximum=max(maximum,err);assert err<1e-5
   label_free_arrays+=1
 checks=subprocess.run([__import__('sys').executable,str(H/'tests.py')],capture_output=True,text=True)
 (out/'tests.log').write_text(checks.stdout+checks.stderr,encoding='utf-8');assert checks.returncode==0
 c.dump(out/'verification.json',dict(status='PASS',utc=c.now(),normalizers_recomputed=normalizers,individual_ai_segments_unreviewed=sum(len(m['segments']) for m in ds['videos']),
  old32_inputs_used=0,outer_collection_groups_disjoint=True,inner_original_exclusion=True,strict_inner_collection_oof=False,
  numeric_kts_tests=6,independent_hungarian_rows=matching,validation_selection_reproduced=True,cpu_meta_arrays_replayed=replayed,
  maximum_cpu_gpu_score_error=maximum,all_original_pts_exact=True,source_input_checkpoint_hashes=True,original128_difference_weight_max_errors=original128_weight_errors,
  actual_label_free_cli_arrays_replayed=label_free_arrays,label_free_inputs_contain_no_targets=True,
  caveat='Same-agent separate calculations; no independent human/agent review or human GT accuracy claim',verification_source_sha256=c.sha(__file__)))
 print(c.read(out/'verification.json'))


if __name__=='__main__':main()
