"""Video-local label-free normalization to test camera/domain scale shift."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import sys
import numpy as np

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('mobile_round',H/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
original=m.compact_descriptor

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);parser.add_argument('--policy',choices=['robust_only','hybrid'],required=True);args=parser.parse_args()
    def descriptor(item,scores,family):
        x=original(item,scores,family)
        # All timestamps, no reference labels or GT support mask in statistics.
        center=np.median(x,axis=0);q1,q3=np.percentile(x,[25,75],axis=0)
        scale=np.maximum(q3-q1,.001);z=np.clip((x-center)/scale,-10,10).astype(np.float32)
        if args.policy=='hybrid':return np.column_stack([x,z])
        return np.column_stack([x[:,:1],z]) # retain raw stage1 probability.
    m.compact_descriptor=descriptor
    original_dump=m.p.dump
    def audited_dump(path,obj):
        path=Path(path)
        if path.name=='protocol.json' and path.parent.name==args.run:
            obj=dict(obj);obj['adaptation']={'policy':args.policy,'scope':'entire individual clip, label-free offline statistics',
                'normalization_inputs':'all timestamps, not GT support mask or candidate-only subset',
                'hypothesis':'camera/domain magnitude shift contributes false positives',
                'future_access':True,'falsification':'no precision gain or larger short-event misses'}
            obj['source_sha256'][str(Path(__file__).relative_to(m.R))]=m.p.sha(__file__)
            target=path.parent/'source'/Path(__file__).relative_to(m.R);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(__file__,target)
        original_dump(path,obj)
    m.p.dump=audited_dump
    sys.argv=[sys.argv[0],'--run',args.run];m.main()

if __name__=='__main__':main()
