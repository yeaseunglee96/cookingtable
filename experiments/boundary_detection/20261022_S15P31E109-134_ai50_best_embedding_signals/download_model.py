"""Pinned public weights, requests fallback for stalled native Xet transport."""
import hashlib,json,pathlib,requests,time,concurrent.futures
H=pathlib.Path(__file__).resolve().parent;cfg=json.loads((H/'config.yaml').read_text())
revision=cfg['encoder_revision'];root=H/'runtime/model';root.mkdir(parents=True,exist_ok=True)
base='https://huggingface.co/'+cfg['encoder']+'/resolve/'+revision+'/'
meta=requests.get('https://huggingface.co/api/models/'+cfg['encoder']+'/revision/'+revision,timeout=30);meta.raise_for_status()
files=[x['rfilename'] for x in meta.json()['siblings'] if x['rfilename'].endswith(('.json','.safetensors','.model','.txt','.jinja'))]
receipts=[];start=time.perf_counter()
for name in files:
 p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():
  receipts.append(dict(name=name,size=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),reused=True));continue
 if name=='model.safetensors':
  total=1488915288;stride=8*1024*1024;parts=root/'weight-parts';parts.mkdir(exist_ok=True)
  def fetch(start):
   end=min(total-1,start+stride-1);part=parts/str(start)
   if part.exists() and part.stat().st_size==end-start+1:return part
   for attempt in range(3):
    try:
     response=requests.get(base+name,headers={'Range':f'bytes={start}-{end}'},timeout=60)
     assert response.status_code==206 and len(response.content)==end-start+1
     part.write_bytes(response.content);return part
    except Exception:
     if attempt==2:raise
  starts=list(range(0,total,stride))
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   for j,part in enumerate(pool.map(fetch,starts)):
    if j%16==0:print('weight ranges',j+1,'/',len(starts),round(time.perf_counter()-start,1),flush=True)
  h=hashlib.sha256()
  with p.with_suffix('.partial').open('wb') as f:
   for offset in starts:
    data=(parts/str(offset)).read_bytes();h.update(data);f.write(data)
  assert h.hexdigest()=='197a32965d4b1105faf060417baa899e193fb73cd401f42ec9295234d5553d79'
  p.with_suffix('.partial').replace(p);receipts.append(dict(name=name,size=total,sha256=h.hexdigest()));continue
 response=requests.get(base+name,stream=True,timeout=60);response.raise_for_status()
 tmp=p.with_suffix(p.suffix+'.partial');h=hashlib.sha256();n=0
 with tmp.open('wb') as f:
  for chunk in response.iter_content(4*1024*1024):
   f.write(chunk);h.update(chunk);n+=len(chunk)
 if response.headers.get('Content-Length'):assert n==int(response.headers['Content-Length'])
 if name=='model.safetensors':assert h.hexdigest()=='197a32965d4b1105faf060417baa899e193fb73cd401f42ec9295234d5553d79'
 tmp.replace(p);receipts.append(dict(name=name,size=n,sha256=h.hexdigest()))
 print(name,n,round(time.perf_counter()-start,1),flush=True)
(H/'model-download-receipt.json').write_text(json.dumps(dict(encoder=cfg['encoder'],revision=revision,files=receipts,elapsed_s=time.perf_counter()-start,
 initial_attempt='HF Xet stalled with0byte incomplete; stopped only task134 downloader; requests public pinned-revision fallback',paid_calls=0),indent=2),encoding='utf-8')
