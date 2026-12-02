"""371 fetch_windows.py와 같은 방식으로 잠금 세트 11구간(3분)만 받는다. ffprobe가 없어 moov를 직접 읽어 구간 바이트 범위를 구한다.
희소 파일에 앞 16MB·moov·[시작-5초 앞 키프레임, 끝+8초] 바이트만 채운 뒤 ffmpeg로 371과 같은 인자(-ss s0 -t dur, 높이 720, crf18 veryfast, 음성 제거)로 자른다."""
import hashlib, json, os, struct, subprocess, sys, time, urllib.request, pathlib, bisect
from concurrent.futures import ThreadPoolExecutor
FF = r"C:/Users/SSAFY/.venvs/robotable-ml/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
rows = [r for r in json.loads(pathlib.Path(sys.argv[1]).read_text()) if r['kind'] == 'clip']
OUT = pathlib.Path(sys.argv[2]); CH, CONNS = 4 << 20, int(sys.argv[3]) if len(sys.argv) > 3 else 32
DUR = 180

def get(url, a, b):
    err = None
    for k in range(10):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'Range': f'bytes={a}-{b}'}), timeout=120) as r: d = r.read()
            if len(d) != b - a + 1: raise IOError('short')
            return d
        except Exception as e: err = e; time.sleep(min(30, 2 ** k))
    raise RuntimeError(f'{url} {a}-{b} {err}')

def fill(url, path, a, b):
    def one(s):
        e = min(s + CH, b + 1) - 1; d = get(url, s, e)
        with open(path, 'r+b') as f: f.seek(s); f.write(d)
    with ThreadPoolExecutor(CONNS) as ex: list(ex.map(one, range(a, b + 1, CH)))

def boxes(buf, off, end):
    while off + 8 <= end:
        n, t = struct.unpack('>I4s', buf[off:off + 8]); h = 8
        if n == 1: n = struct.unpack('>Q', buf[off + 8:off + 16])[0]; h = 16
        if n == 0: n = end - off
        yield t.decode('latin1'), off + h, off + n
        off += n

def find(buf, a, b, path):
    for t, s, e in boxes(buf, a, b):
        if t == path[0]:
            return (s, e) if len(path) == 1 else find(buf, s, e, path[1:])

def video_samples(moov):
    for t, s, e in boxes(moov, 0, len(moov)):
        if t != 'trak': continue
        hd = find(moov, s, e, ['mdia', 'hdlr'])
        if moov[hd[0] + 8:hd[0] + 12] != b'vide': continue
        md = find(moov, s, e, ['mdia', 'mdhd']); v = moov[md[0]]
        ts = struct.unpack('>I', moov[md[0] + (20 if v == 1 else 12):][:4])[0]
        st = find(moov, s, e, ['mdia', 'minf', 'stbl'])
        def tbl(name):
            r = find(moov, st[0], st[1], [name]); return r
        a, _ = tbl('stts'); n = struct.unpack('>I', moov[a + 4:a + 8])[0]
        durs = []
        for i in range(n):
            c, d = struct.unpack('>II', moov[a + 8 + 8 * i:a + 16 + 8 * i]); durs += [d] * c
        a, _ = tbl('stsz'); fixed, n = struct.unpack('>II', moov[a + 4:a + 12])
        sizes = [fixed] * n if fixed else list(struct.unpack(f'>{n}I', moov[a + 12:a + 12 + 4 * n]))
        r = tbl('stco')
        if r: a = r[0]; n = struct.unpack('>I', moov[a + 4:a + 8])[0]; co = list(struct.unpack(f'>{n}I', moov[a + 8:a + 8 + 4 * n]))
        else: a = tbl('co64')[0]; n = struct.unpack('>I', moov[a + 4:a + 8])[0]; co = list(struct.unpack(f'>{n}Q', moov[a + 8:a + 8 + 8 * n]))
        a, _ = tbl('stsc'); n = struct.unpack('>I', moov[a + 4:a + 8])[0]
        sc = [struct.unpack('>III', moov[a + 8 + 12 * i:a + 20 + 12 * i]) for i in range(n)]
        r = tbl('stss')
        keys = None
        if r: a = r[0]; n = struct.unpack('>I', moov[a + 4:a + 8])[0]; keys = [k - 1 for k in struct.unpack(f'>{n}I', moov[a + 8:a + 8 + 4 * n])]
        offs, si = [], 0
        for ci in range(len(co)):
            spc = [x for x in sc if x[0] <= ci + 1][-1][1]
            o = co[ci]
            for _ in range(spc):
                if si >= len(sizes): break
                offs.append(o); o += sizes[si]; si += 1
        times, t0 = [], 0
        for d in durs: times.append(t0 / ts); t0 += d
        return times, offs, sizes, keys
    raise ValueError('no video track')

def fetch(r):
    clip_id, url, size = r['id'], r['url'], r['bytes']; s0 = int(clip_id.rsplit('_s', 1)[1])
    dest = OUT / 'clips' / f'{clip_id}.mp4'
    if dest.exists(): return
    t0 = time.time(); off, moov = 0, None
    while off < size:
        h = get(url, off, min(off + 15, size - 1)); n, typ = struct.unpack('>I4s', h[:8])
        if n == 1: n = struct.unpack('>Q', h[8:16])[0]
        if typ == b'moov': moov = (off, off + n - 1)
        off += n
    sparse = OUT / 'tmp' / f'{clip_id}.mp4'; sparse.parent.mkdir(parents=True, exist_ok=True)
    open(sparse, 'wb').close()
    subprocess.run(['fsutil', 'sparse', 'setflag', os.path.normpath(sparse)], check=True, capture_output=True)
    fill(url, sparse, *moov)
    fill(url, sparse, 0, min(size, 16 << 20) - 1)
    with open(sparse, 'rb') as f: f.seek(moov[0]); mb = f.read(moov[1] - moov[0] + 1)
    s, e = find(mb, 0, len(mb), ['moov'])
    times, offs, sizes, keys = video_samples(mb[s:e])
    lo_t, hi_t = max(0, s0 - 5), s0 + DUR + 8
    i0 = max(0, bisect.bisect_left(times, lo_t) - 1)
    if keys: i0 = keys[max(0, bisect.bisect_right(keys, i0) - 1)]
    i1 = min(len(times) - 1, bisect.bisect_right(times, hi_t))
    a, b = min(offs[i0:i1 + 1]), max(o + z for o, z in zip(offs[i0:i1 + 1], sizes[i0:i1 + 1])) - 1
    b = min(size - 1, b + (8 << 20))  # 끼어 있는 음성 조각 여유
    fill(url, sparse, a, b)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ff = subprocess.run([FF, '-v', 'error', '-y', '-ss', str(s0), '-t', str(DUR), '-i', str(sparse), '-an', '-vf', 'scale=-2:720',
                         '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', str(dest)], capture_output=True, text=True)
    sparse.unlink()
    dec = subprocess.run([FF, '-v', 'error', '-i', str(dest), '-f', 'null', '-'], capture_output=True, text=True)
    sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    ok = ff.returncode == 0 and not ff.stderr.strip() and not dec.stderr.strip()
    row = dict(clip_id=clip_id, source_url=url, fetched_bytes=b - a + 1, sha256=sha, ok=ok, ffmpeg_stderr=ff.stderr[:300], decode_stderr=dec.stderr[:300], wall_s=round(time.time() - t0))
    with open(OUT / 'fetch_manifest.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(row) + '\n')
    print(time.strftime('%H:%M:%S'), clip_id, 'ok' if ok else 'BAD', round((b - a) / 1e6), 'MB', row['wall_s'], 's', flush=True)

only = sys.argv[4].split(',') if len(sys.argv) > 4 else None
for r in rows:
    if only and r['id'] not in only: continue
    try: fetch(r)
    except Exception as e: print('FAIL', r['id'], e, flush=True)
print('done', flush=True)
