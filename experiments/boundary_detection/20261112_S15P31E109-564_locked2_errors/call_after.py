"""마디 1-사-2의 결과를 본 뒤 Opus 호출(판정에 안 씀). 상한 200회.
A: 후보(nc) 판단 불가 125구간 + 맞다 30구간(무작위, seed 20261112)을 '1인칭' 말만 뺀 교차 확인 지시문으로 다시 묻는다.
B: 클립 24개마다 구간 대표 사진 최대 8장을 보고 재료 목록(기준 목록 대용)을 만든다."""
import base64,json,pathlib,random,subprocess,sys,concurrent.futures as CF,threading
import os
W=pathlib.Path(os.environ.get("WORK","C:/Users/SSAFY/Desktop/robotable_hj_workspace/local-data/lock2errors_work"))  # 저장소 밖 작업 폴더(볼륨 s15p31e109-564-lock2errors/와 같음)
FJ=pathlib.Path(__file__).resolve().parent.parent/'20261111_S15P31E109-564_fixed_judges/prompts'
SYS=(FJ/'system.txt').read_text(encoding='utf-8').strip()
VER=(FJ/'verify.txt').read_text(encoding='utf-8').strip()
assert VER.startswith('This is one frame from a first-person cooking video.')
VER3=VER.replace('from a first-person cooking video.','from a cooking video.',1)
LISTP=('These are {n} frames, in time order, from one cooking video clip. List the food ingredients that appear in this clip '
       '(raw foods, sauces, seasonings, prepared foods). Do not list tools, containers, appliances or utensils. '
       'Use short common English names. Return JSON only, no other text: {{"ingredients": ["...", "..."]}}')
LOG=W/'judge/calls.log'; OUT=W/'judge/opus_after.jsonl'; LOCK=threading.Lock(); CAP=200
def used(): return sum(1 for _ in open(LOG,encoding='utf-8')) if LOG.exists() else 0
def opus(paths,prompt):
    content=[{"type":"image","source":{"type":"base64","media_type":"image/jpeg","data":base64.b64encode(pathlib.Path(p).read_bytes()).decode()}} for p in paths]
    msg={"type":"user","message":{"role":"user","content":content+[{"type":"text","text":prompt}]}}
    r=subprocess.run(["claude","-p","--model","claude-opus-5-5","--effort","medium","--input-format","stream-json","--output-format","stream-json","--verbose",
        "--system-prompt",SYS,"--tools","","--setting-sources","","--no-session-persistence"],input=json.dumps(msg)+"\n",text=True,encoding="utf-8",errors="replace",capture_output=True,cwd=str(W),shell=True)
    res=None
    for line in (r.stdout or "").splitlines():
        try: e=json.loads(line)
        except json.JSONDecodeError: continue
        if e.get("type")=="result": res=e
    ok=bool(res and not res.get("is_error"))
    meta=dict(ok=ok,rc=r.returncode,cost_usd=(res or {}).get("total_cost_usd"),model=list(((res or {}).get("modelUsage") or {}).keys()))
    return ((res or {}).get("result") or "") if ok else "", meta
rows=json.load(open(W/'rows.json',encoding='utf-8'))
nc=[r for r in rows if r['arm']=='nc']
U=[r for r in nc if r['v']=='unsure']; Y=[r for r in nc if r['v']=='yes']
random.seed(20261112); Yc=random.sample(Y,30)
fr=lambda c,a,b: W/f"frames/frames/1280/{c}/{(a+b-1)//2:05d}.jpg"
jobs=[]
for r in U+Yc:
    shown="nothing (the hands are not handling anything)" if r['name']=='none' else r['name']
    jobs.append((("v3",r['clip'],r['i'],r['name'],r['v']),[fr(r['clip'],r['a'],r['b'])],VER3.format(name=shown)))
clips=sorted({r['clip'] for r in nc})
for c in clips:
    s=[r for r in nc if r['clip']==c]; k=min(8,len(s)); idx=[round(j*(len(s)-1)/max(1,k-1)) for j in range(k)]
    jobs.append((("list",c),[fr(c,s[j]['a'],s[j]['b']) for j in idx],LISTP.format(n=k)))
done=set()
if OUT.exists():
    for l in open(OUT,encoding='utf-8'):
        d=json.loads(l)
        if d['ok']: done.add(tuple(d['key']))
todo=[j for j in jobs if j[0] not in done]
print('jobs',len(jobs),'todo',len(todo),'used',used()); sys.stdout.flush()
if sys.argv[1:]==['dry']: sys.exit()
def run(j):
    with LOCK:
        if used()>=CAP: return
        open(LOG,'a',encoding='utf-8').write(json.dumps({"key":list(j[0])})+"\n")
    text,meta=opus(j[1],j[2])
    with LOCK: open(OUT,'a',encoding='utf-8').write(json.dumps(dict(key=list(j[0]),text=text,**meta),ensure_ascii=False)+"\n")
with CF.ThreadPoolExecutor(6) as ex: list(ex.map(run,todo))
print('done used',used())
