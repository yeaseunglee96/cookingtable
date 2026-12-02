"""Verify the public handoff archive without extracting, executing or calling a model."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

HERE = Path(__file__).resolve().parent

def verify():
    manifest = json.loads((HERE / 'archive-manifest.json').read_text(encoding='utf-8'))
    file = HERE / manifest['archive']
    data = file.read_bytes()
    if data.startswith(b'version https://git-lfs.github.com/spec/v1'):
        raise SystemExit('LFS pointer only. Pull the specific handoff ZIP with git lfs pull first.')
    if len(data) != manifest['bytes'] or hashlib.sha256(data).hexdigest() != manifest['sha256']:
        raise SystemExit('Archive size/SHA mismatch; do not use it.')
    expected = {item['path']: item for item in manifest['members']}
    with zipfile.ZipFile(file) as bundle:
        if len(bundle.namelist()) != len(expected) or set(bundle.namelist()) != set(expected):
            raise SystemExit('Archive member set or duplicate mismatch.')
        for name in bundle.namelist():
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name:
                raise SystemExit('Unsafe member path.')
            raw = bundle.read(name)
            item = expected[name]
            if len(raw) != item['bytes'] or hashlib.sha256(raw).hexdigest() != item['sha256']:
                raise SystemExit('Member hash mismatch: ' + name)
            if path.suffix == '.json':
                json.loads(raw.decode('utf-8-sig'))
            elif path.suffix == '.jsonl':
                for line in raw.decode('utf-8-sig').splitlines():
                    if line.strip():
                        json.loads(line)
    print(json.dumps({'archive_sha256': manifest['sha256'], 'verified_members': len(expected),
                      'executes_or_replays': False, 'status': 'PASS'}, ensure_ascii=False))

if __name__ == '__main__':
    verify()
