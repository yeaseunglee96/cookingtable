import concurrent.futures, datetime, hashlib, json, os, pathlib, re, subprocess, tempfile, threading, time
import imageio_ffmpeg

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parents[2]
SOURCE = REPO / 'experiments/boundary_detection/20261029_S15P31E109-193_r3_review_assign'
GIT = 'git'
BRANCH = 'origin/exp/S15P31E109-193-s1-eval-v2'
RULEDIR = 'experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot'
CODEX = pathlib.Path(os.environ['APPDATA']) / 'npm/node_modules/@openai/codex/bin/codex.js'
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
STOP = threading.Event()
def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def write(p, x): p.write_text(json.dumps(x, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
def gitshow(path): return subprocess.check_output([GIT,'show',f'{BRANCH}:{RULEDIR}/{path}'],cwd=REPO)
def one(item, rules):
    n=item['n']; folder=ROOT/'runs'/f'{n:02d}'; folder.mkdir(parents=True,exist_ok=True)
    if STOP.is_set(): return None
    pointer=(SOURCE/item['video']).read_text(encoding='utf8'); oid=re.search(r'oid sha256:([0-9a-f]{64})',pointer).group(1)
    obj=pathlib.Path(subprocess.check_output(['git','rev-parse','--git-common-dir'],cwd=REPO,text=True).strip()).resolve()/'lfs/objects'/oid[:2]/oid[2:4]/oid
    if sha(obj.read_bytes())!=oid: raise ValueError('LFS hash mismatch')
    targets=[x['t'] for x in item['seconds']]; start=item['snippet_start_s']; offsets=[t-start for t in targets]
    prompt=('Read attached frames in order, corresponding to timestamps '+json.dumps(targets)+'. '
      'Label only visual evidence and preserve each visible phase, repetition and one-frame event. '
      'Do not infer ingredients or unseen actions. Return exactly JSON {"seconds":[{"t":number,"action":string,"object":string or null,"target":string or null,"cls":"cook|manip|aux|idle|other","visible":boolean}]}, one row per timestamp. '
      'Do not use tools or access other files. The following historical rules apply to observable content; batch overlap and tool instructions are inapplicable to this single clip.\n'+rules)
    (folder/'prompt.txt').write_text(prompt,encoding='utf8')
    began=now(); starttime=time.monotonic(); frames=[]; extraction=[]
    with tempfile.TemporaryDirectory(prefix='r3frames-') as temp:
      for i, offset in enumerate(offsets):
        p=pathlib.Path(temp)/f'{i:02d}.jpg'; cmd=[FFMPEG,'-hide_banner','-ss',str(offset),'-i',str(obj),'-frames:v','1','-vf','showinfo','-y',str(p)]
        z=subprocess.run(cmd,capture_output=True); log=z.stderr.decode('utf8','replace');
        if z.returncode or not p.exists(): raise RuntimeError('Frame extraction failed: '+log[-1000:])
        extraction.append({'t':targets[i],'requested_offset_s':offset,'frame_sha256':sha(p.read_bytes()),'showinfo':next((l for l in log.splitlines() if ' n:' in l and 'pts_time:' in l),None)})
        frames.append(str(p))
      write(folder/'frames.json',{'snippet_lfs_sha256':oid,'clip_sha256':item['clip_sha256'],'method':'ffmpeg accurate input seek; first decoded frame at or after requested offset; showinfo timestamps are seek-relative','frames':extraction})
      args=['node',str(CODEX),'exec','-', '--skip-git-repo-check','--ephemeral','--ignore-user-config','-m','gpt-6-luna','--json','-i',','.join(frames)]
      result=subprocess.run(args,input=prompt,text=True,encoding='utf8',capture_output=True,cwd=temp)
    elapsed=time.monotonic()-starttime
    (folder/'events.jsonl').write_text(result.stdout,encoding='utf8'); (folder/'stderr.txt').write_text(result.stderr,encoding='utf8')
    events=[]
    for line in result.stdout.splitlines():
      try: events.append(json.loads(line))
      except json.JSONDecodeError: pass
    errors=' '.join(str(x) for x in events if x.get('type') in ('error','turn.failed') or x.get('item',{}).get('type')=='error')+' '+result.stderr
    quota=bool(re.search(r'rate.limit|usage.limit|quota|insufficient.quota|unauthorized|authentication|401|429',errors,re.I))
    if quota: STOP.set()
    msgs=[e['item']['text'] for e in events if e.get('item',{}).get('type')=='agent_message']; usage=next((e.get('usage') for e in events if e.get('type')=='turn.completed'),None)
    try:
      value=json.loads(msgs[-1]); seconds=value['seconds']; assert [s['t'] for s in seconds]==targets
      assert all(set(s)=={'t','action','object','target','cls','visible'} and s['cls'] in ('cook','manip','aux','idle','other') and isinstance(s['visible'],bool) for s in seconds)
      assert result.returncode==0 and usage is not None
      status='success'
    except (ValueError,KeyError,IndexError,AssertionError,TypeError): value=None; status='failed'
    write(folder/'receipt.json',{'n':n,'started_at':began,'finished_at':now(),'elapsed_s':elapsed,'returncode':result.returncode,'status':status,'quota_or_auth_error':quota,'usage':usage,'requested_model':'gpt-6-luna','actual_runtime_model':'unknown'})
    if value is not None: write(folder/'label.json',{'n':n,'clip_sha256':item['clip_sha256'],'snippet_sha256':oid,'human_reviewed':False,'seconds':value['seconds']})
    return status

def main():
    ROOT.mkdir(exist_ok=True); (ROOT/'runs').mkdir(exist_ok=True)
    rules=gitshow('rules.md'); config=gitshow('config.yaml'); (ROOT/'rules.md').write_bytes(rules); (ROOT/'config.yaml').write_bytes(config)
    data=json.loads((SOURCE/'review_data.json').read_text(encoding='utf8')); items=data['items']; assert len(items)==50
    # The preliminary first-clip call is kept separately; its sole permitted retry is this run.
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
      pending={}; it=iter(items)
      while True:
        while len(pending)<4 and not STOP.is_set():
          try: item=next(it)
          except StopIteration: break
          pending[pool.submit(one,item,rules.decode('utf8'))]=item['n']
        if not pending: break
        done,_=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
        for f in done:
          n=pending.pop(f)
          try: print(n,f.result(),flush=True)
          except Exception as e:
            folder=ROOT/'runs'/f'{n:02d}'; folder.mkdir(parents=True,exist_ok=True); write(folder/'exception.json',{'error':str(e),'at':now()}); print(n,'exception',str(e),flush=True)
    labels=[]; receipts=[]
    for item in items:
      folder=ROOT/'runs'/f"{item['n']:02d}"
      if (folder/'label.json').exists(): labels.append(json.loads((folder/'label.json').read_text(encoding='utf8')))
      if (folder/'receipt.json').exists(): receipts.append(json.loads((folder/'receipt.json').read_text(encoding='utf8')))
    write(ROOT/'labels.json',{'version':'luna-r3-v1','human_reviewed':False,'items':labels})
    write(ROOT/'manifest.json',{'requested_model':'gpt-6-luna','actual_runtime_model':'unknown','rules_sha256':sha(rules),'config_sha256':sha(config),'input_sha256':sha((SOURCE/'review_data.json').read_bytes()),'sampling':'ffmpeg accurate seek at t - snippet_start_s; per-frame evidence in runs','success':len(labels),'failed_or_unattempted':50-len(labels),'receipts':receipts,'stopped_for_quota_or_auth':STOP.is_set(),'human_reviewed':False})
if __name__=='__main__': main()
