"""Publish a byte-preserving snapshot into a separate latest-origin checkout."""
from pathlib import Path
import argparse,csv,hashlib,io,json,os,re,shutil,subprocess,zipfile
P=argparse.ArgumentParser();P.add_argument('--source',required=True);P.add_argument('--target',required=True);args=P.parse_args()
S=Path(args.source).resolve();T=Path(args.target).resolve()
assert S!=T and (S/'.git').exists() and (T/'.git').is_file()
DOC=T/'docs/handoff/20261020_S15P31E109-102_publication';DOC.mkdir(parents=True,exist_ok=True)
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
 return h.hexdigest()
def dump(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
E='experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'
TOP='experiments/boundary_detection/20261020_S15P31E109-90_paper_top10'
ARCH=T/'research/assets/S15P31E109-91-full-evidence.zip';ARCH.parent.mkdir(parents=True,exist_ok=True)
tracked=[];excluded=[];included={};copies=[]
def copy_file(source,dest):
 dest.parent.mkdir(parents=True,exist_ok=True)
 if dest.exists() and source.read_bytes()!=dest.read_bytes():
  # Only own untracked publications may be copied. Existing tracked differing paths are handled separately.
  q=subprocess.run(['git','ls-files','--error-unmatch','--',str(dest.relative_to(T)).replace('\\','/')],cwd=T,capture_output=True)
  if q.returncode==0:raise RuntimeError('Existing remote file differs: '+str(dest.relative_to(T)))
 shutil.copy2(source,dest);copies.append(dest.relative_to(T).as_posix())
def skip(p):
 return any(x in p.parts for x in ['__pycache__','.venv','unpacked_validation'])
def add_evidence(p):
 rel=p.relative_to(S).as_posix()
 if rel in included:return
 included[rel]={'sha256':sha(p),'bytes':p.stat().st_size}
for root in [S/E,S/TOP]:
 for p in root.rglob('*'):
  if not p.is_file():continue
  if skip(p):excluded.append({'path':p.relative_to(S).as_posix(),'bytes':p.stat().st_size,'reason':'Python cache or extracted duplicate of retained release ZIP'});continue
  add_evidence(p)
  direct=p.suffix in ['.py','.md','.yaml','.txt','.svg','.html','.csv','.png','.jsonl'] or (p.suffix=='.json' and p.stat().st_size<=1024*1024)
  if p.suffix=='.pt' and '20261020_final41_s1_v1' in p.parts:direct=True
  if direct:copy_file(p,T/p.relative_to(S))
# Include existing frozen NPZ dependencies referenced from small feature receipts, never raw videos/private configs.
for rel in list(included):
 p=S/rel
 if p.suffix!='.json' or p.stat().st_size>1024*1024:continue
 try:data=json.loads(p.read_text(encoding='utf-8-sig'))
 except (ValueError,UnicodeError):continue
 def visit(x):
  if isinstance(x,dict):
   for key in ['path','source']:
    val=x.get(key)
    if isinstance(val,str) and val.endswith(('.npz','.npy')):
     q=(S/val).resolve()
     if q.is_relative_to(S) and q.is_file():add_evidence(q)
   for v in x.values():visit(v)
  elif isinstance(x,list):
   for v in x:visit(v)
 visit(data)
# Secret checks print only filenames, never candidate token text.
patterns=[re.compile(rb'AIza[0-9A-Za-z_-]{35}'),re.compile(rb'glpat-[0-9A-Za-z_-]{20,}'),re.compile(rb'gh[pousr]_[0-9A-Za-z]{30,}'),re.compile(rb'AKIA[0-9A-Z]{16}'),re.compile(rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----')]
hits=[]
for rel in included:
 p=S/rel
 if p.suffix not in ['.json','.jsonl','.py','.md','.yaml','.txt','.html','.csv']:continue
 raw=p.read_bytes()
 if any(pattern.search(raw) for pattern in patterns):hits.append(rel)
assert not hits,{'possible_secrets_paths':hits}
objects={}
with zipfile.ZipFile(ARCH,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
 for rel,meta in included.items():
  p=S/rel;digest=meta['sha256']
  if digest not in objects:z.write(p,'objects/'+digest);objects[digest]=meta['bytes']
 z.writestr('MANIFEST.json',json.dumps({'jira':'S15P31E109-102','schema':1,'files':included,'excluded':excluded},ensure_ascii=False,indent=2))
dump(DOC/'evidence_manifest.json',{'jira':'S15P31E109-102','archive':ARCH.relative_to(T).as_posix(),'archive_sha256':sha(ARCH),'files':included,'excluded':excluded})
# Own research and explainer files stay directly readable.
own=['experiments/boundary_detection/20261020_s1_model_explainer','research/decisions/20261020_s1_improvement_audit','research/papers/efficient_gebd_compressed','research/papers/gebd_annotation_uncertainty','research/papers/gebd_diffusion_2025','research/papers/rethinking_video_summary_evaluation']
for rel in own:
 for p in (S/rel).rglob('*'):
  if p.is_file() and not skip(p):copy_file(p,T/p.relative_to(S))
copy_file(S/'research/decisions/20261020_cooking_model_scaling.md',T/'research/decisions/20261020_cooking_model_scaling.md')
# Snapshot completed human exports and working ledgers; preserve exact original bytes.
video=next(p for p in (S/'video').rglob('*dbb916187486') if p.is_dir())
label_files=[]
for p in video.iterdir():
 if p.is_file() and p.suffix not in ['.mp4','.mov','.webm','.tmp','.log']:
  rel=p.relative_to(S);dest=T/rel
  if dest.exists():
   dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest);copies.append(rel.as_posix())
  else:copy_file(p,dest)
  label_files.append(rel.as_posix())
# Desktop deliverables and workspace rules become tracked handoff material.
slides=S.parent/'review-output/s1-pipeline-onepager-20261020'
for name in ['s1-pipeline-v3.png','s1-pipeline-v3.svg']:
 copy_file(slides/name,T/'docs/handoff/20261020_S15P31E109-92_s1_pipeline'/name)
desktop=S.parent.parent
copy_file(desktop/'라벨_검수_확인목록_20261020.md',DOC/'label_review_checklist.md')
copy_file(S.parent/'AGENTS.md',DOC/'workspace_rules.md')
copy_file(S/E/'runs/20261020_release_v1/s1_small_41_reviewed_v1.zip',T/'research/assets/S15P31E109-91-small-model.zip')
# Three-way CSV merge by id and field; no unrelated remote row is removed.
def parse(raw):return list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
base=parse(subprocess.check_output(['git','show','HEAD:experiments/index.csv'],cwd=S))
local=parse((S/'experiments/index.csv').read_bytes());remote=parse((T/'experiments/index.csv').read_bytes())
assert base[0]==local[0]==remote[0]
bm={r[0]:r for r in base[1:]};lm={r[0]:r for r in local[1:]};rm={r[0]:r for r in remote[1:]}
changed=[];added=[]
for key,l in lm.items():
 b=bm.get(key)
 if l==b:continue
 r=rm.get(key)
 if r is None:rm[key]=l;added.append(key);continue
 if b is None:
  if r!=l:raise RuntimeError('Different new index id: '+key)
  continue
 out=r.copy()
 for i,(bv,lv,rv) in enumerate(zip(b,l,r)):
  if lv==bv:continue
  if rv==bv or rv==lv:out[i]=lv
  elif i==len(r)-1 and (lv.startswith(rv) or rv.startswith(lv)):out[i]=max([lv,rv],key=len)
  else:raise RuntimeError('Index conflict: '+key+' field '+str(i))
 rm[key]=out;changed.append(key)
ordered=[remote[0]]+[rm[r[0]] for r in remote[1:]]+[rm[k] for k in added]
buffer=io.StringIO(newline='');csv.writer(buffer,lineterminator='\n').writerows(ordered)
(T/'experiments/index.csv').write_bytes(buffer.getvalue().encode('utf-8'))
# Scoped byte preservation protects experiment/label hashes across Windows checkouts.
attrs=(T/'.gitattributes').read_text(encoding='utf-8')
extra=['# S15P31E109-102: published model weights and frozen research bytes.',E+'/**/*.pt filter=lfs diff=lfs merge=lfs -text']
for rel in own+['research/decisions/20261020_cooking_model_scaling.md']:
 extra.append(rel+('/**' if (S/rel).is_dir() else '')+' -text')
extra.append(json.dumps(video.relative_to(S).as_posix()+'/**',ensure_ascii=False)+' -text !eol')
(T/'.gitattributes').write_text(attrs.rstrip()+'\n\n'+'\n'.join(extra)+'\n',encoding='utf-8')
ignore=(T/'.gitignore').read_text(encoding='utf-8')
pngs=[x for x in copies if x.startswith('experiments/') and x.endswith('.png')]
(T/'.gitignore').write_text(ignore.rstrip()+'\n\n# Published scientific figures and requested pipeline image.\n'+'\n'.join('!/'+x for x in sorted(set(pngs)))+'\n',encoding='utf-8')
assert all(sha(S/rel)==meta['sha256'] for rel,meta in included.items())
dump(DOC/'preparation_receipt.json',{'jira':'S15P31E109-102','status':'prepared','source_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=S,text=True).strip(),'target_base':subprocess.check_output(['git','rev-parse','HEAD'],cwd=T,text=True).strip(),'archive_bytes':ARCH.stat().st_size,'archive_sha256':sha(ARCH),'archive_files':len(included),'unique_objects':len(objects),'source_bytes':sum(m['bytes'] for m in included.values()),'excluded_files':len(excluded),'direct_files':len(set(copies)),'label_files':label_files,'index_changed_ids':changed,'index_added_ids':added,'secret_scan_passed':True,'source_unchanged':True})
print(json.dumps({'status':'prepared','archive_MB':round(ARCH.stat().st_size/1e6,2),'files':len(included),'direct':len(set(copies)),'index_added':added}))
