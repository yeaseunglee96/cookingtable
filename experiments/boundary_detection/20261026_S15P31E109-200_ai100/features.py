"""Use unchanged AI50 extractor functions against exact local media; no labels read."""
import argparse, ast, hashlib, json, re, subprocess, time, traceback
from pathlib import Path
from datetime import datetime, timezone
from types import SimpleNamespace
import cv2, numpy as np, torch
from torch import nn
from torchvision.models import mobilenet_v3_small
H=Path(__file__).resolve().parent;R=H.parents[2]
OLD=H.with_name('20261022_S15P31E109-128_modular_ai50')
FFMPEG=Path('C:/Users/SSAFY/miniforge3/envs/generative_ai/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe')
WEIGHTS=Path('C:/Users/SSAFY/.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth')
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for c in iter(lambda:f.read(1048576),b''):h.update(c)
 return h.hexdigest()
def dump(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf-8');t.replace(p)
def setup():
 cfg=read(OLD/'features/extractor.json')
 assert sha(OLD/'extract_features.py')==cfg['code_sha256']
 assert sha(FFMPEG)==cfg['ffmpeg_sha256'] and sha(WEIGHTS)==cfg['weights_sha256']
 assert torch.__version__==cfg['torch_version'] and cv2.__version__==cfg['cv2_version']
 ns={'np':np,'cv2':cv2,'time':time,'subprocess':subprocess,'re':re,'FILTER':cfg['ffmpeg_filter'],
     'imageio_ffmpeg':SimpleNamespace(get_ffmpeg_exe=lambda:str(FFMPEG)),
     'digest':lambda b:hashlib.sha256(b).hexdigest(),'json':json}
 names={'spatial_difference','decode','fingerprint','validate_npz'}
 tree=ast.parse((OLD/'extract_features.py').read_text('utf-8-sig'))
 nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
 assert {n.name for n in nodes}==names
 exec(compile(ast.Module(body=nodes,type_ignores=[]),str(OLD/'extract_features.py'),'exec'),ns)
 torch.set_num_threads(4);torch.manual_seed(0)
 torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
 assert torch.cuda.is_available()
 model=mobilenet_v3_small(weights=None);model.load_state_dict(torch.load(WEIGHTS,map_location='cpu',weights_only=True))
 model=nn.Sequential(model.features,nn.AdaptiveAvgPool2d(1),nn.Flatten(1)).cuda().eval().requires_grad_(False)
 mean=torch.tensor([.485,.456,.406],device='cuda')[None,:,None,None]
 std=torch.tensor([.229,.224,.225],device='cuda')[None,:,None,None]
 return cfg,ns,model,mean,std
def encode(frames,model,mean,std):
 torch.cuda.synchronize();t=time.perf_counter();values=[]
 with torch.inference_mode():
  for off in range(0,len(frames),64):
   b=torch.from_numpy(frames[off:off+64].copy()).permute(0,3,1,2).cuda().float()/255
   values.append(model((b-mean)/std).cpu().numpy().astype(np.float32))
 torch.cuda.synchronize()
 return np.concatenate(values),time.perf_counter()-t
def status(state,action,run,done,total,latest,next_action):
 dump(H/'live_status.json',{'schema_version':'1.0','updated_at':now(),'role':'model_research','phase':'ai100_feature_extraction','state':state,
  'current_action':action,'run_id':run,'progress':{'completed':done,'total':total,'unit':'신규 특성 클립'},'latest_result':latest,
  'evidence_paths':[f'runs/{run}/protocol.json',f'runs/{run}/progress.json','runs/allocation_v2/protocol.json','exposure_ledger_addendum.json'],
  'next_action':next_action,'limitations':['미검수 AI 참조 개발 실험','과거 평가4개는 학습·선택 제외','공식 최종6 비중복 미확인','다운로드·유료호출·새 모델 학습 없음']})
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--phase',choices=['smoke','extract'],required=True);ap.add_argument('--run',required=True);a=ap.parse_args()
 out=H/'runs'/a.run;out.mkdir(exist_ok=False)
 rows=read(H/'runs/allocation_v2/allocation.json');oldmap={x['id']:x for x in read(OLD/'data/dataset.json')['videos']}
 fresh=[x for x in rows if x['clip_sha256'] not in oldmap];assert len(fresh)==64
 protocol={'at':now(),'jira':'S15P31E109-200','phase':a.phase,'source_sha256':sha(Path(__file__)),
  'allocation_sha256':sha(H/'runs/allocation_v2/allocation.json'),'canonical_source_sha256':sha(OLD/'extract_features.py'),
  'compute':'unchanged canonical software FFmpeg decoder with2 threads; unchanged spatial_difference/fingerprint/validate_npz AST functions; CUDA FP32 batch64 embedding; TF32false',
  'no_cuda_decode':'Exact existing decoding path retained to avoid cross-decoder pixel changes; no claim of GPU decode speedup',
  'training':False,'labels_read':False,'test4_decoded':False,'prior65_immutable':True,'fresh_clips':64,'fresh_duration_s':sum(x['duration_s'] for x in fresh),
  'stop':'STOP between clips; any mismatch fails; no overwrites/retries of failed runs'}
 dump(out/'protocol.json',protocol)
 start=time.perf_counter()
 try:
  cfg,ns,model,mean,std=setup();setup_s=time.perf_counter()-start
  dump(out/'environment.json',{'at':now(),'torch':torch.__version__,'cuda':torch.version.cuda,'gpu':torch.cuda.get_device_name(0),'cv2':cv2.__version__,'setup_s':setup_s,'canonical_config':cfg,'wrapper_sha256':sha(Path(__file__))})
  if a.phase=='smoke':
   existing=min((x for x in rows if x['allocation']!='test' and x['clip_sha256'] in oldmap and x['duration_s']>=30),key=lambda x:abs(x['duration_s']-45))
   newcomer=min((x for x in fresh if x['duration_s']>=30),key=lambda x:abs(x['duration_s']-60))
   selected=[existing,newcomer]
  else:
   assert read(H/'runs/feature_smoke_v1/completion.json')['status']=='COMPLETE'
   selected=fresh
  receipts=[]
  for k,x in enumerate(selected):
   if (H/'STOP').exists():raise InterruptedError('STOP between clips')
   id=x['clip_sha256'];media=Path(x['usable_media']['path']);assert media.is_file() and media.stat().st_size==x['usable_media']['bytes']
   # Identity was fully hashed in input audit. Rehash current bytes before decoding.
   assert sha(media)==id
   status('SMOKE_RUNNING' if a.phase=='smoke' else'EXTRACTING',f'기존과 동일한 디코더·576차원 임베딩으로 {k+1}/{len(selected)} 클립 처리 중',a.run,k,len(selected),{'completed_new_clips':k,'training_started':False},'현재 클립 완료 후 실제 PTS·특성 형상·해시 검증')
   t=time.perf_counter();frames,times,decode_s,command=ns['decode'](media)
   assert times[-1]<x['duration_s']+.1 and times[0]>=0
   diff,valid=ns['spatial_difference'](frames)
   torch.cuda.reset_peak_memory_stats();emb,encode_s=encode(frames,model,mean,std)
   support=np.column_stack([np.r_[times[0],times[:-1]],times]).astype(np.float64)
   video={**x,'id':id};fp,fp_obj=ns['fingerprint'](video,cfg)
   rec={'id':id,'duration_s':x['duration_s'],'samples':len(times),'media_sha256':id,'decode_s':decode_s,'embedding_s':encode_s,'total_s':time.perf_counter()-t,
    'peak_torch_allocated_bytes':torch.cuda.max_memory_allocated(),'fingerprint':fp,'fingerprint_inputs':fp_obj,
    'raw_sample_rgb_sha256':hashlib.sha256(frames.tobytes()).hexdigest(),'timestamps_sha256':hashlib.sha256(times.tobytes()).hexdigest(),
    'first_timestamp_s':float(times[0]),'last_timestamp_s':float(times[-1]),'decode_command':command,'canonical_code_sha256':cfg['code_sha256'],'wrapper_sha256':protocol['source_sha256']}
   if a.phase=='smoke':
    if id in oldmap:
     v=oldmap[id]
     with np.load(OLD/v['feature_path'],allow_pickle=False) as z:
      np.testing.assert_array_equal(z['timestamps_s'],times);np.testing.assert_array_equal(z['difference'],diff)
      np.testing.assert_array_equal(z['support_intervals_s'],support)
      err=float(np.max(np.abs(z['embedding']-emb)));assert err<=1e-5,err
      assert str(z['fingerprint'].item())==fp
     rec.update({'cached_pts_difference_support_equal':True,'cached_embedding_max_abs_error':err,'canonical_fingerprint_equal':True})
    else:
     repeated,rt,_,_=ns['decode'](media);np.testing.assert_array_equal(frames,repeated);np.testing.assert_array_equal(times,rt)
     rec['repeat_rgb_pts_equal']=True
   else:
    target=H/'features'/f'{id}.npz';target.parent.mkdir(exist_ok=True);assert not target.exists()
    temp=target.with_suffix('.npz.tmp')
    with temp.open('wb') as f:np.savez_compressed(f,timestamps_s=times,embedding=emb,difference=diff,embedding_valid=np.ones(len(times),dtype=bool),difference_valid=valid,support_intervals_s=support,fingerprint=np.array(fp))
    ns['validate_npz'](temp,fp);temp.replace(target)
    rec.update({'npz_sha256':sha(target),'feature_path':str(target.relative_to(R)).replace('\\','/')})
    dump(target.with_suffix('.json'),rec)
   receipts.append(rec);dump(out/'receipts.json',receipts)
   progress={'at':now(),'completed':k+1,'total':len(selected),'latest':rec,'elapsed_s':time.perf_counter()-start}
   dump(out/'progress.json',progress)
   status('SMOKE_RUNNING' if a.phase=='smoke' else'EXTRACTING',f'{k+1}/{len(selected)} 클립 특성·PTS 검증 완료',a.run,k+1,len(selected),{'decode_s':decode_s,'embedding_s':encode_s,'samples':len(times),'training_started':False},'스모크 검증 후 신규64개1회 추출' if a.phase=='smoke' else'나머지 신규 클립 추출 후125클립 고정 모델 비교')
   print(json.dumps({'id':id,'completed':k+1,'total':len(selected),'decode_s':decode_s,'embedding_s':encode_s,'samples':len(times)}),flush=True)
   del frames,emb,diff
  done={'at':now(),'status':'COMPLETE','phase':a.phase,'clips':len(receipts),'samples':sum(x['samples'] for x in receipts),'wall_s':time.perf_counter()-start,'decode_s':sum(x['decode_s'] for x in receipts),'embedding_s':sum(x['embedding_s'] for x in receipts),'setup_s':setup_s,'max_torch_allocated_bytes':max(x['peak_torch_allocated_bytes'] for x in receipts),'training':False,'quality_evaluation':False}
  dump(out/'completion.json',done)
  status('SMOKE_PASSED' if a.phase=='smoke' else'FEATURES_READY','동일 경로 특성 스모크 통과' if a.phase=='smoke' else'신규64개 특성 추출과 파일 검증 완료',a.run,len(receipts),len(receipts),done,'신규64개1회 추출' if a.phase=='smoke' else'기존65개 포함 특성manifest 작성 후 고정 비교')
 except BaseException as e:
  dump(out/'failure.json',{'at':now(),'type':type(e).__name__,'message':str(e),'traceback':traceback.format_exc()});status('FAILED','특성 처리 실패를 보존했습니다. 원인 확인 전 후속 추출을 멈춥니다.',a.run,0,len(fresh),{'error':str(e)},'failure.json 원인 진단');raise
if __name__=='__main__':main()
