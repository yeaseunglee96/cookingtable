
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Copy research receipts and lossless assets into the team repository."""
import argparse
import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

WORK=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
REPO=WORK if (WORK/'db/compose.yaml').exists() else WORK/'S15P31E109'
SKIP={'node_modules','__pycache__','.venv','venv','runtime','codex_runtime','database','native','.git'}
MEDIA={'.png','.jpg','.jpeg','.npz','.woff2','.pdf'}

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as source:
        for b in iter(lambda:source.read(8*1024*1024),b''):h.update(b)
    return h.hexdigest()

def eligible(path):
    rel=path.relative_to(WORK)
    return not any(p in SKIP or p.startswith('.env') for p in rel.parts) and path.suffix not in {'.pyc','.sqlite','.sqlite-shm','.sqlite-wal','.lock','.tmp','.exe','.pyd','.pem'}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--assets',action='store_true');parser.add_argument('--verify-source',action='store_true');parser.add_argument('--metadata-only',action='store_true');args=parser.parse_args()
    assets_dir=REPO/'research/assets';assets_dir.mkdir(parents=True,exist_ok=True)
    indexpath=REPO/'research/asset_index.json'
    old=json.loads(indexpath.read_text(encoding='utf8')) if indexpath.exists() else {'files':{},'blobs':{},'archives':[]}
    excluded_extensions={extension.lower() for extension in old.get('excluded_extensions',[])}
    files=old['files'];blobs=old['blobs'];archives=old['archives'];pending=[];sheets=[]
    old_sheets_path=REPO/'research/contact_sheets.json'
    old_sheets={r['path']:r for r in json.loads(old_sheets_path.read_text(encoding='utf8'))} if old_sheets_path.exists() else {}
    if excluded_extensions:sheets=list(old_sheets.values())
    from PIL import Image
    for name in ['scripts','experiments','data','presentations']:
        print('Collecting '+name,flush=True)
        sources=[]
        for folder,dirs,names in os.walk(WORK/name):
            dirs[:]=[d for d in dirs if d not in SKIP]
            sources.extend(Path(folder)/n for n in names)
        for src in sorted(sources):
            if not src.is_file() or not eligible(src):continue
            if src.suffix.lower() in excluded_extensions:continue
            if src.name=='db_asset_inventory.json':continue
            if src.suffix=='.png' and src.parent.name=='frames' and not (src.parent/'frames.json').exists():continue
            rel=src.relative_to(WORK).as_posix()
            if args.metadata_only and src.suffix in MEDIA:continue
            if name=='experiments' and src.name.startswith('sheet_') and src.suffix=='.png' and 'lfs_' in rel and ('lfs_transition_windows_' in rel or 'lfs_cooking_only_' in rel):
                previous=old_sheets.get(rel);stat=src.stat()
                if previous and previous.get('source_mtime_ns')==stat.st_mtime_ns and previous.get('source_bytes')==stat.st_size:
                    sheets.append(previous);continue
                prompt=src.parent/'prompt.txt'
                if not prompt.exists():continue
                seconds=[int(s) for s in re.findall(r': second (\d+)',prompt.read_text(encoding='utf8'))]
                own=src.parent/'frames/frames.json'
                if own.exists():frames=json.loads(own.read_text(encoding='utf8'))
                else:
                    video=src.parent.parent.name
                    scan=WORK/'experiments/archive/reference_labels/lfs_cooking_only_20261012'/video/'scan_exact_frames/manifest.json'
                    if src.parent.name.startswith('scan') and scan.exists():frames=json.loads(scan.read_text(encoding='utf8'))
                    else:
                        frames=[]
                        for m in sorted(src.parent.parent.glob('dense_*/frames/frames.json')):
                            owned=set(json.loads((m.parent.parent/'owned_seconds.json').read_text(encoding='utf8')))
                            frames.extend(f for f in json.loads(m.read_text(encoding='utf8')) if f['second'] in owned)
                lookup={f['second']:f['path'] for f in frames};number=int(src.stem.split('_')[-1])
                group=seconds[number*8:number*8+8]
                if not group or any(s not in lookup for s in group):raise ValueError('Sheet mapping missing: '+rel)
                with Image.open(src) as im:dimensions=im.size
                paths=[Path(lookup[s]).relative_to(WORK).as_posix() for s in group]
                sheets.append(dict(path=rel,sha256=sha(src),size=list(dimensions),frames=paths,source_mtime_ns=stat.st_mtime_ns,source_bytes=stat.st_size))
                continue
            if src.suffix in MEDIA and args.assets:
                if rel in files and not args.verify_source:continue
                key=sha(src);files[rel]=key
                if key not in blobs:pending.append((src,key));blobs[key]=None
            elif src.suffix not in MEDIA:
                target=REPO/rel;target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists() or src.stat().st_mtime_ns!=target.stat().st_mtime_ns or src.stat().st_size!=target.stat().st_size:shutil.copy2(src,target)
                if src.suffix=='.html':
                    relative_root=os.path.relpath(REPO,target.parent).replace(chr(92),'/')
                    prefixes=[REPO.as_uri(),WORK.as_uri()]
                    pattern=re.compile('|'.join(map(re.escape,prefixes)))
                    text=src.read_text(encoding='utf8')
                    target.write_text(pattern.sub(lambda match:relative_root,text),encoding='utf8')
    archive=None;written=0
    try:
        for source,key in pending:
            if archive is None or written+source.stat().st_size>512*1024*1024:
                if archive:archive.close()
                filename=f'assets_{len(archives):03}.zip';archives.append(filename)
                archive=zipfile.ZipFile(assets_dir/filename,'w',compression=zipfile.ZIP_STORED,allowZip64=True);written=0
                print('Writing '+filename,flush=True)
            archive.write(source,key);written+=source.stat().st_size;blobs[key]=filename
    finally:
        if archive:archive.close()
    if args.assets:
        write(indexpath,dict(old,format_version=1,original_workspace=str(WORK),original_repository=str(REPO),files=files,blobs=blobs,archives=archives))
    if not args.metadata_only:write(REPO/'research/contact_sheets.json',sheets)
    # Keep historical receipts byte-for-byte; resolve their old paths only at load time.
    (REPO/'tools/dataset/path_support.py').write_text('''"""Resolve historical workstation paths without rewriting evidence receipts."""
import json
from pathlib import Path
from functools import lru_cache
ROOT=next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
@lru_cache(maxsize=1)
def prefixes():
    index=ROOT/'research/asset_index.json'
    if not index.exists():return []
    metadata=json.loads(index.read_text(encoding='utf8'))
    return [metadata['original_repository'],metadata['original_workspace']]
def rebase(value):
    def visit(item):
        if isinstance(item,dict):return {key:visit(val) for key,val in item.items()}
        if isinstance(item,list):return [visit(val) for val in item]
        if isinstance(item,str):
            current=str(ROOT)
            if item==current or item.startswith(current+chr(92)) or item.startswith(current+'/'):return item
            for prefix in prefixes():
                for version in [prefix,prefix.replace(chr(92),'/')]:
                    if item==version or item.startswith(version+chr(92)) or item.startswith(version+'/'):
                        relative=item[len(version):].lstrip('/'+chr(92)).replace(chr(92),'/')
                        return str(ROOT/relative)
        return item
    return visit(value)
''',encoding='utf8')
    base=REPO/'experiments/archive/legacy/scripts/lfs_1fps_luna.py'
    text=base.read_text(encoding='utf8').replace("return json.loads(Path(path).read_text(encoding='utf-8'))", "from path_support import rebase\n    return rebase(json.loads(Path(path).read_text(encoding='utf-8')))")
    text=text.replace("ROOT / 'S15P31E109/video", "ROOT / 'video")
    base.write_text(text,encoding='utf8')
    core=REPO/'experiments/archive/legacy/scripts/label_lfs_cooking.py'
    text=core.read_text(encoding='utf8').replace("ROOT/'S15P31E109/video", "ROOT/'video")
    text=text.replace("DB = 'robotable_fc06'", "DB = __import__('os').environ.get('ROBOTABLE_DB', 'robotable_research')")
    text=text.replace("environ.get('ROBOTABLE_DB', 'robotable_fc06')", "environ.get('ROBOTABLE_DB', 'robotable_research')")
    core.write_text(text,encoding='utf8')
    print(json.dumps(dict(asset_files=len(files),unique_blobs=len(blobs),archives=len(archives),regenerable_sheets=len(sheets)),ensure_ascii=False),flush=True)

if __name__=='__main__':main()
