"""Download only pinned public encoder files; validate LFS SHA256 and size."""
import concurrent.futures
import hashlib
import json
import pathlib
import time
import requests

H = pathlib.Path(__file__).resolve().parent
P = json.loads((H / 'protocol.json').read_text(encoding='utf-8'))

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''):
            h.update(b)
    return h.hexdigest()

def model(name, spec):
    root = H / 'runtime' / name
    root.mkdir(parents=True, exist_ok=True)
    api = requests.get(f"https://huggingface.co/api/models/{spec['id']}/revision/{spec['revision']}?blobs=true", timeout=45)
    api.raise_for_status()
    meta = api.json()
    assert meta['sha'] == spec['revision']
    receipt = dict(id=spec['id'], revision=spec['revision'], files=[])
    for info in meta['siblings']:
        rel = info['rfilename']
        if not rel.endswith(('.json', '.safetensors', '.model', '.txt', '.jinja', '.py')):
            continue
        dest = root / rel
        assert root.resolve() in dest.resolve().parents
        expected = info.get('lfs', {}).get('sha256')
        size = info.get('size')
        if not (dest.exists() and (size is None or dest.stat().st_size == size) and (not expected or sha(dest) == expected)):
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp = dest.with_suffix(dest.suffix + '.partial')
            r = requests.get(f"https://huggingface.co/{spec['id']}/resolve/{spec['revision']}/{rel}", stream=True, timeout=(30, 90))
            r.raise_for_status()
            with temp.open('wb') as f:
                for chunk in r.iter_content(4 << 20):
                    f.write(chunk)
            if size is not None:
                assert temp.stat().st_size == size, (name, rel, temp.stat().st_size, size)
            if expected:
                assert sha(temp) == expected, (name, rel, 'hash mismatch')
            temp.replace(dest)
        receipt['files'].append(dict(path=rel, bytes=dest.stat().st_size, sha256=sha(dest)))
        print(name, rel, dest.stat().st_size, flush=True)
    (H / f'{name}-download.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    return receipt

if __name__ == '__main__':
    began = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(model, name, spec) for name, spec in P['user_requested_encoders'].items()]
        for f in futures:
            f.result()
    print('DOWNLOAD_COMPLETE', round(time.perf_counter() - began, 2), flush=True)
