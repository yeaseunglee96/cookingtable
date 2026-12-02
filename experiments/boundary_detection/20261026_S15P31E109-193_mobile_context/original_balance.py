"""Original-uniform training to reduce long-video domination; same BCE targets."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import sys

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('balanced_parent',H/'run.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
c,p=m.c,m.p


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);args=ap.parse_args()
    original=c.verifier_fit
    def fit(*a,**kw):return original(*a,**kw,sampling='original_uniform')
    c.verifier_fit=fit
    dump=p.dump
    def record(path,obj):
        path=Path(path)
        if path.name=='protocol.json':
            obj=dict(obj)
            hypothesis='Uniform candidate sampling overweights long originals; sampling original first may reduce source-specific false positives'
            obj.update(sampling={'policy':'uniform original then uniform candidate within original','batch_size':'min512,candidates',
                                 'loss':'unchanged BCE and global cap weight','steps':800},hypothesis=hypothesis)
            obj['config']=dict(obj['config'],hypotheses=[hypothesis])
            obj['source_sha256'][str(Path(__file__).relative_to(m.R))]=p.sha(__file__)
            # Flat snapshot avoids Windows long-path failures.
            shutil.copyfile(__file__,path.parent/'original_balance_source.py')
        dump(path,obj)
    p.dump=record
    sys.argv=[sys.argv[0],'--run',args.run];m.main()


if __name__=='__main__':main()
