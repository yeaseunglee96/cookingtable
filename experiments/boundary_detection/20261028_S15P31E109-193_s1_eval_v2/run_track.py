"""Retrain / re-run Task193 bench.py methods on another reference rule, unchanged (same folds, features, decoder).

bench.py writes runs/<tag>.json next to itself; this driver moves the file into this experiment's runs/.
Usage: python run_track.py --labels data/context_labels_R4.json --tag R4_core --methods B0_frozen_native_union,...
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '20261028_S15P31E109-193_s1_context_f1'
sys.path.insert(0, str(PREV))

import bench  # noqa: E402

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--labels', required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--methods', required=True)
    a = ap.parse_args()
    bench.LABELS = str((HERE / a.labels).resolve())  # bench reads HERE/'data'/LABELS; an absolute path replaces the prefix
    bench.run('primary', a.methods.split(','), a.tag)
    (HERE / 'runs').mkdir(exist_ok=True)
    shutil.move(str(PREV / 'runs' / f'{a.tag}.json'), str(HERE / 'runs' / f'{a.tag}.json'))
    print('moved to', HERE / 'runs' / f'{a.tag}.json', os.getpid())
