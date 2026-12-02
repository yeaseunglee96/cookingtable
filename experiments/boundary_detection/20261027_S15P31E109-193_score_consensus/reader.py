"""Serve this round's walkthrough without replacing another session's lesson."""
import argparse
import importlib.util
from pathlib import Path
from http.server import ThreadingHTTPServer

H=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('consensus_reader',H.parents[2]/'tools/code_reader/server.py')
reader=importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
original=reader.load_lesson
def scoped(key,root=reader.ROOT,lessons=None):
    return original(key,root,H/'lessons' if key=='S15P31E109-193' else lessons)
reader.load_lesson=scoped
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8873);args=parser.parse_args()
    print(f'http://127.0.0.1:{args.port}/read/S15P31E109-193',flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),reader.Handler).serve_forever()
