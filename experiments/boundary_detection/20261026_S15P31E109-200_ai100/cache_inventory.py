"""Bounded metadata/header inventory for the coordinator's feature-storage question."""
import collections,hashlib,json,subprocess,zipfile
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
H=Path(__file__).resolve().parent;R=H.parents[2];B=H.parent
complete=(H/'runs/feature_extract_v1/completion.json').exists()
specs=[('AI50 MobileNet576 + spatial difference45','20261022_S15P31E109-128_modular_ai50/features','65 clips from50 originals; exact payload SHA verified by current input audit'),
 ('AI50 prior Gemma/signal features','20261022_S15P31E109-134_ai50_best_embedding_signals/features','65 legacy AI50 clips; header inventory only here, no AI100-wide claim'),
 ('Human development16 MobileNet/difference/scores','20261026_S15P31E109-193_human_dev/runs/frozen_v3/features','16 personal human-development videos; separate from AI100'),
 ('InternVideo legacy large','20261021_nokey_internvideo_next_features/runs/20261021_ivn_large_v1/features','15 legacy feature files, not AI100129 clips'),
 ('InternVideo legacy sheets13','20261021_nokey_internvideo_next_features/runs/20261021_ivn_sheets13_v1/features','13 legacy feature files; may overlap other InternVideo runs, never sum as unique videos'),
 ('InternVideo legacy variants','20261021_nokey_internvideo_next_features/runs/20261022_ivn_variants_v1/features','13 legacy feature files; distinct extraction variant, not extra independent videos'),
 ('R3D18 + matched112 MobileNet candidate clips','20261026_S15P31E109-193_reviewed_resume/runs/video_compare_v2/features','8 accessible human-development originals,1020 valid candidate-context clips; not full-video AI100 features'),
 ('AI100 new MobileNet576 + difference45','20261026_S15P31E109-200_ai100/features','New64 clips COMPLETE; local uncommitted/unshared' if complete else'New64 clips in progress; local uncommitted/unshared')]
tracked=set(subprocess.run(['git','ls-files','-z'],cwd=R,capture_output=True,check=True).stdout.decode('utf-8').split('\0'))
rows=[]
for kind,relative,scope in specs:
 p=B/relative;files=list(p.glob('*.npz'));states=collections.Counter();details=[]
 for f in files:
  with f.open('rb') as stream:prefix=stream.read(180)
  state='lfs_pointer' if prefix.startswith(b'version https://git-lfs.github.com/spec/v1') else'zip_npz' if prefix.startswith(b'PK') else'other'
  states[state]+=1;details.append({'path':f.relative_to(R).as_posix(),'bytes':f.stat().st_size,'state':state,'git_tracked':f.relative_to(R).as_posix() in tracked})
 sample=next((f for f in files if zipfile.is_zipfile(f)),None);headers={}
 if sample:
  with zipfile.ZipFile(sample) as z:
   for name in z.namelist():
    if name.endswith('.npy'):
     with z.open(name) as stream:
      version=np.lib.format.read_magic(stream)
      if version==(1,0):shape,order,dtype=np.lib.format.read_array_header_1_0(stream)
      elif version==(2,0):shape,order,dtype=np.lib.format.read_array_header_2_0(stream)
      else:raise ValueError('Unsupported NPY header version '+str(version))
     headers[name.removesuffix('.npy')]={'shape':list(shape),'dtype':str(dtype)}
 head_evidence=None
 firsttracked=next((d for d in details if d['git_tracked']),None)
 if firsttracked:
  raw=subprocess.run(['git','show','HEAD:'+firsttracked['path']],cwd=R,capture_output=True,check=True).stdout
  head_evidence={'path':firsttracked['path'],'git_blob_bytes':len(raw),'is_lfs_pointer':raw.startswith(b'version https://git-lfs.github.com/spec/v1'),'pointer_text':raw.decode('utf-8') if raw.startswith(b'version https://git-lfs.github.com/spec/v1') else None}
 rows.append({'kind':kind,'directory':p.relative_to(R).as_posix(),'scope':scope,'file_count':len(files),'local_states':dict(states),'local_bytes':sum(d['bytes'] for d in details),'git_tracked_files':sum(d['git_tracked'] for d in details),'sample_header_file':sample.relative_to(R).as_posix() if sample else None,'sample_array_headers':headers,'head_sample':head_evidence,'files':details})
result={'at':datetime.now(timezone.utc).isoformat(),'jira':'S15P31E109-200','question':'Which previously computed features are available locally/in Git before a server exists?',
 'answer':('AI100 MobileNet576/difference45 features COMPLETE:65 unchanged existing +64 new =129 clips/100 originals. New64 remain local uncommitted/unshared. Other model caches cover different cohorts/variants; do not infer every method on AI100.' if complete else'Selected feature caches exist across multiple datasets and representations. They do not establish every method on every AI100 video. AI100 MobileNet/difference extraction still in progress.'),
 'inventory':rows,'limits':['Directory/file/header existence inventory for listed scopes only; no new model inference, media decode, feature arrays or sealed reference values read.','Only current AI10065 and completed new features have the separately cited full SHA verification; other caches not fully integrity/semantic audited by this inventory.','Git tracked files and sampled HEAD LFS pointers do not verify all remote LFS object availability. No Git fetch/push/upload/download performed.','No sum across variants as unique videos; scores/checkpoints are not counted as general full-video features.','Not a full repository model inventory; DINO/other legacy representations outside these bounded directories are not claimed complete.'],
 'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(H/'cache_storage_inventory.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps([{k:x[k] for k in ['kind','file_count','local_states','git_tracked_files','sample_array_headers']} for x in rows],indent=2))
