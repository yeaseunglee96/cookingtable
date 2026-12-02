"""Launch existing Task215 reader using explicit relative frozen roots; no HTTP-supplied paths."""
import argparse,json,pathlib,subprocess,sys
p=argparse.ArgumentParser();p.add_argument('--reader-checkout',type=pathlib.Path,required=True);p.add_argument('--state-root',type=pathlib.Path,required=True);p.add_argument('--port',type=int,default=8766);a=p.parse_args()
registry=json.loads((pathlib.Path(__file__).parent/'reader-roots.relative.json').read_text())
base=a.state_root.resolve(strict=True);cmd=[sys.executable,str(a.reader_checkout.resolve(strict=True)/'tools/code_reader/server.py'),'--port',str(a.port)]
for key,rel in sorted(registry.items()):
    path=pathlib.PurePosixPath(rel)
    if path.is_absolute() or '..' in path.parts:raise ValueError('Relative roots only')
    root=(base/path).resolve(strict=True)
    if not root.is_relative_to(base):raise ValueError('Root escapes state directory')
    cmd+=['--lesson-worktree',key+'='+str(root)]
raise SystemExit(subprocess.call(cmd))
