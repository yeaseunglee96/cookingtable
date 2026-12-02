"""Extract a SHA-pinned reader snapshot into a NEW directory only."""
import argparse,hashlib,io,pathlib,tarfile
p=argparse.ArgumentParser();p.add_argument('--bundle',type=pathlib.Path,required=True);p.add_argument('--sha256',required=True);p.add_argument('--new-root',type=pathlib.Path,required=True);a=p.parse_args()
raw=a.bundle.read_bytes()
if hashlib.sha256(raw).hexdigest()!=a.sha256:raise ValueError('Snapshot SHA mismatch')
if a.new_root.exists():raise ValueError('Refuse existing extraction root')
entries={}
with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as t:
    for m in t:
        path=pathlib.PurePosixPath(m.name)
        if not m.isfile() or path.is_absolute() or '..' in path.parts or '\\' in m.name or m.name in entries or m.size>16777216:raise ValueError('Unsafe entry')
        entries[m.name]=t.extractfile(m).read()
base=a.new_root/'reader-snapshots';base.mkdir(parents=True,exist_ok=False)
for name,content in entries.items():
    dest=base/pathlib.PurePosixPath(name);dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as f:f.write(content)
print('Extracted',len(entries),'explicit pinned files; no other worktree modified')
