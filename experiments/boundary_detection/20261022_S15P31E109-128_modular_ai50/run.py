"""Safe entry point for the fixed AI50 experiment; no provider or AWS calls."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def call(script, *args):
    subprocess.run([sys.executable, str(HERE/script), *map(str,args)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare','extract','finalize-data','train','evaluate','verify'])
    parser.add_argument('--run', type=Path, help='Run directory; existing runs are never overwritten by train')
    parser.add_argument('--device', default='cuda')
    parser.add_argument('--fetch', action='store_true', help='Download selected missing Git LFS objects during first preparation')
    args = parser.parse_args()
    cfg = json.loads((HERE/'config.yaml').read_text(encoding='utf-8'))
    if cfg['seeds'] != [104,205] or cfg['updates'] != 400 or cfg['comparison_modes'] != ['difference','embedding','fusion']:
        raise ValueError('Fixed initial experiment config changed; create an explicitly versioned follow-up protocol')
    run = args.run.resolve() if args.run else HERE/'runs'/cfg['run_id']
    if args.stage=='prepare':
        if (HERE/'data/dataset.json').exists():
            raise FileExistsError('Prepared dataset already exists; preserve frozen input and use verify')
        call('prepare_data.py', *(['--fetch'] if args.fetch else []))
    elif args.stage=='extract':
        if (HERE/'features/manifest.json').exists():
            raise FileExistsError('Complete feature manifest already exists; use verify without rewriting evidence')
        call('extract_features.py','--device',args.device)
    elif args.stage=='finalize-data':
        if (HERE/'data/READY.json').exists():
            raise FileExistsError('READY already exists; use verify, do not rewrite a consumed handshake')
        call('data/finish_data.py')
    elif args.stage=='train':
        call('train.py','--dataset',HERE/cfg['dataset'],'--run',run,'--device',args.device)
    elif args.stage=='evaluate':
        call('evaluate.py','--run',run)
    else:
        call('coordination/verify_features.py')
        call('coordination/verify_evaluation.py','--run',run)


if __name__=='__main__':
    main()
