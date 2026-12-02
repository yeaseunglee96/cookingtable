"""Select EK100 validation videos (seeded, one per participant, 3-10 min) and download with md5 check."""
import csv, hashlib, json, random, sys, threading, time, urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
DATA = Path(r'C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_share_v1/data')
OUT = Path(r'C:/Users/rlead/Desktop/git/robotable_hj_workspace/local-data/ek100_work')
SEL = Path(__file__).resolve().parent
URL_55 = 'https://data.bris.ac.uk/datasets/3h91syskeag572hl6tvuovwv4d'
URL_100 = 'https://data.bris.ac.uk/datasets/2g1n6qdydwa9u22shpxqzp0t8m'
CHUNK = 4 << 20

def table():
    sizes = {r['video_id']: int(r['bytes']) for r in csv.DictReader((DATA/'video_sizes.csv').open())}
    info = {r['video_id']: r for r in csv.DictReader((DATA/'EPIC_100_video_info.csv').open())}
    split55 = {r['video_id']: r['split'] for r in csv.DictReader((DATA/'epic_55_splits.csv').open())}
    md5 = {r['file_remote_path']: r['md5'] for r in csv.DictReader((DATA/'md5.csv').open())}
    rows = {}
    for vid, size in sizes.items():
        p = vid.split('_')[0]
        if len(vid.split('_')[1]) == 3: remote = f'{p}/videos/{vid}.MP4'; url = f'{URL_100}/{remote}'
        else: remote = f'videos/{split55[vid]}/{p}/{vid}.MP4'; url = f'{URL_55}/{remote}'
        rows[vid] = dict(video_id=vid, bytes=size, url=url, md5=md5.get(remote), duration=float(info[vid]['duration']), fps=float(info[vid]['fps']))
    return rows

def select(seed, n, exclude=()):
    val = defaultdict(int)
    for r in csv.DictReader((DATA/'EPIC_100_validation.csv').open()): val[r['video_id']] += 1
    t = table(); byp = defaultdict(list)
    for v in sorted(val):
        if v in exclude: continue
        d = t[v]['duration']/60
        if 3 <= d <= 10 and abs(t[v]['fps']-59.94) < 0.1: byp[v.split('_')[0]].append(v)
    rng = random.Random(seed); parts = sorted(byp); rng.shuffle(parts)
    return [rng.choice(byp[p]) for p in parts[:n]]

def download(row, dest, conns=24):
    size = row['bytes']; tmp = dest.with_suffix('.part'); lock = threading.Lock()
    have = set()
    if tmp.exists() and tmp.stat().st_size == size:  # 이어 받기: 앞·뒤 4KB가 모두 0이 아닌 덩어리는 받은 것으로 본다(끝에 md5로 확인)
        with tmp.open('rb') as f:
            for s0 in range(0, size, CHUNK):
                e0 = min(s0 + CHUNK, size)
                f.seek(s0); a = f.read(4096); f.seek(max(s0, e0 - 4096)); b = f.read(4096)
                if a.count(0) != len(a) and b.count(0) != len(b): have.add(s0)
    else:
        with tmp.open('wb') as f: f.truncate(size)
    def get(start):
        if start in have: return
        end = min(start+CHUNK, size)-1
        for a in range(10):
            try:
                req = urllib.request.Request(row['url'], headers={'Range': f'bytes={start}-{end}'})
                with urllib.request.urlopen(req, timeout=120) as r: data = r.read()
                if len(data) != end-start+1: raise IOError('short')
                with lock:
                    with tmp.open('r+b') as f: f.seek(start); f.write(data)
                return
            except Exception as e: time.sleep(min(60, 2**a)); err = e
        raise RuntimeError(f'{row["video_id"]} {start} {err}')
    with ThreadPoolExecutor(conns) as ex: list(ex.map(get, range(0, size, CHUNK)))
    h = hashlib.md5()
    with tmp.open('rb') as f:
        for b in iter(lambda: f.read(8<<20), b''): h.update(b)
    if row['md5'] and h.hexdigest() != row['md5']: tmp.unlink(); raise RuntimeError(f'{row["video_id"]} md5 mismatch')
    tmp.rename(dest)

if __name__ == '__main__':
    name, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    excl = set()
    for p in SEL.glob('selection_*.json'): excl |= set(json.loads(p.read_text())['videos'])
    sel_path = SEL/f'selection_{name}.json'
    if sel_path.exists(): vids = json.loads(sel_path.read_text())['videos']
    else:
        vids = select(seed, n, excl)
        sel_path.write_text(json.dumps(dict(name=name, seed=seed, rule='EK100 validation, 3-10 min, 59.94fps, one per participant, excluding earlier selections', videos=vids), indent=1))
    t = table(); print(name, vids, sum(t[v]['duration'] for v in vids)/60, 'min', sum(t[v]['bytes'] for v in vids)/1e9, 'GB', flush=True)
    def one(v):
        dest = OUT/'videos'/f'{v}.MP4'
        if dest.exists(): return
        t0 = time.time(); download(t[v], dest); print(time.strftime('%H:%M:%S'), v, 'ok', round(time.time()-t0), 's', flush=True)
    with ThreadPoolExecutor(6) as ex:
        for f in [ex.submit(one, v) for v in vids]:
            try: f.result()
            except Exception as e: print('FAIL', e, flush=True)
    print('done', flush=True)
