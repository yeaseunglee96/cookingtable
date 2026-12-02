"""Guarded prepared-data entry point; frozen v1/v2 source bytes stay unchanged."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE.parents[2]


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    assert len(sys.argv)>1 and sys.argv[1] in ['train','eval','status']
    run=sys.argv[sys.argv.index('--run')+1]
    existing=HERE/'runs'/run/'config.json'
    dataset=sys.argv[sys.argv.index('--dataset')+1] if '--dataset' in sys.argv else read(existing)['dataset']
    meta=read(HERE/'datasets'/dataset/'metadata.json')
    assert hashlib.sha256(json.dumps(meta['config'],sort_keys=True).encode()).hexdigest()==meta['config_sha256'],'Metadata config body/hash mismatch'
    if existing.exists():assert read(existing)==dict(dataset=dataset,**meta['config']),'Run config differs from frozen dataset config'
    source=HERE/'datasets'/dataset/'student_source.py'
    spec=importlib.util.spec_from_file_location('guarded_frozen_student',source)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.HERE=HERE;module.BASE=BASE;module.ROOT=ROOT
    module.S105=ROOT/'experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark'
    module.S91=HERE/'UNAVAILABLE_ORIGINAL91'
    old=module.atomic_json
    def atomic_json(path,value):
        if path.name=='status.json':
            for key in ['resume_command','next_cycle_command']:
                if key in value:value[key]=value[key].replace('python '+source.relative_to(ROOT).as_posix(),'python '+Path(__file__).relative_to(ROOT).as_posix())
        return old(path,value)
    module.atomic_json=atomic_json;module.main()


if __name__=='__main__':main()
