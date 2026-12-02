"""Standalone prepared-data entry point; no original91/105 checkout required."""
import importlib.util,json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if len(sys.argv)<2 or sys.argv[1] not in ['train','eval','status']:
    raise SystemExit('Supported: train --run NAME --dataset DATA --resume; eval/status --run NAME')
run=sys.argv[sys.argv.index('--run')+1]
cfg=json.loads((ROOT/'student/runs'/run/'config.json').read_text(encoding='utf-8'))
dataset=cfg['dataset']
meta=json.loads((ROOT/'student/datasets'/dataset/'metadata.json').read_text(encoding='utf-8'))
assert hashlib.sha256(json.dumps(meta['config'],sort_keys=True).encode()).hexdigest()==meta['config_sha256'],'Metadata config/hash mismatch'
assert cfg==dict(dataset=dataset,**meta['config']),'Run config differs from frozen dataset config'
source=ROOT/'versions'/dataset/'student.py'
spec=importlib.util.spec_from_file_location('portable_student',source)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
module.HERE=ROOT/'student';module.BASE=ROOT;module.ROOT=ROOT;module.S105=ROOT/'reference'
original_atomic_json=module.atomic_json
def atomic_json(path,value):
    if path.name=='status.json':
        for key in ['resume_command','next_cycle_command']:
            if key in value:
                value[key]=value[key].replace('python '+source.relative_to(ROOT).as_posix(),'python launch.py')
    return original_atomic_json(path,value)
module.atomic_json=atomic_json
module.main()
