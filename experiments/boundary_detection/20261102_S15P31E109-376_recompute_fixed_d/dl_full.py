"""잠금 세트 전체 영상(369 heldout·heldout2 24편)을 Range 조각으로 받아 md5 확인. 영상은 프레임 추출 뒤 지운다."""
import hashlib, json, os, sys, time, threading, urllib.request, pathlib
from concurrent.futures import ThreadPoolExecutor
rows=[r for r in json.loads(pathlib.Path(sys.argv[1]).read_text()) if r['kind']=='full']
OUT=pathlib.Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
CH=4<<20; CONNS=int(sys.argv[3]) if len(sys.argv)>3 else 32
def get(url,a,b):
    err=None
    for k in range(10):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'Range':f'bytes={a}-{b}'}),timeout=120) as r: d=r.read()
            if len(d)!=b-a+1: raise IOError('short')
            return d
        except Exception as e: err=e; time.sleep(min(30,2**k))
    raise RuntimeError(f'{url} {a}-{b} {err}')
for r in rows:
    dest=OUT/f"{r['video_id']}.MP4"; part=dest.with_suffix('.part')
    if dest.exists(): continue
    t0=time.time(); size=r['bytes']
    with open(part,'wb') as f: f.truncate(size)
    def one(s):
        e=min(s+CH,size)-1; d=get(r['url'],s,e)
        with open(part,'r+b') as f: f.seek(s); f.write(d)
    with ThreadPoolExecutor(CONNS) as ex: list(ex.map(one,range(0,size,CH)))
    h=hashlib.md5()
    with open(part,'rb') as f:
        for b in iter(lambda:f.read(1<<24),b''): h.update(b)
    ok = r['md5'] is None or h.hexdigest()==r['md5']
    print(time.strftime('%H:%M:%S'),r['video_id'],'md5',('ok' if ok else 'BAD'),round(size/1e6),'MB',round(time.time()-t0),'s',round(size/1e6/(time.time()-t0),1),'MB/s',flush=True)
    if ok: part.rename(dest)
    else: part.rename(dest.with_suffix('.bad'))
print('done',flush=True)
