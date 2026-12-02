"""Freeze the 32-video cohort and acquire only missing originals into LFS storage.

Original working-tree video pointers and historical experiment receipts are not changed.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dump(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def git(*args, **kwargs):
    return subprocess.check_output(['git', '-c', 'safe.directory=' + ROOT.as_posix(), *args], cwd=ROOT, **kwargs)


def main(run_id):
    out = HERE / 'runs' / run_id
    out.mkdir(parents=True, exist_ok=False)
    cfg = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
    prior = ROOT / cfg['reference_run']
    protocol = json.loads((prior / 'protocol.json').read_text(encoding='utf-8'))
    manifest = list(csv.DictReader((ROOT / 'Dataset/manifest.csv').open(encoding='utf-8-sig')))
    current = {r['oid'].split(':')[-1]: r for r in manifest}
    old = ROOT / 'experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial'
    old_inputs = {i['id']: i for i in json.loads((old / 'protocol.json').read_text(encoding='utf-8'))['inputs']}
    times = {i['video_id']: i for i in json.loads((old / 'embedding/timing.json').read_text(encoding='utf-8'))}
    inputs, receipts, missing = [], {}, []
    for source in protocol['inputs']:
        item = dict(source)
        row = current[item['video_sha256']]
        item['current_video_path'] = row['path']
        for field, expected in [('annotation_path', item['label_sha256']), ('review_path', item['review_sha256']), ('audit_path', item['audit_sha256'])]:
            assert sha(ROOT / row[field]) == expected, (item['id'], field)
        oid = item['video_sha256']
        obj = ROOT / '.git/lfs/objects' / oid[:2] / oid[2:4] / oid
        item['lfs_object_path'] = obj.relative_to(ROOT).as_posix()
        cache = old / 'embedding' / (item['id'] + '.npz')
        record = times.get(item['id'])
        if cache.exists() and record and old_inputs[item['id']]['video_sha256'] == oid and sha(cache) == record['cache_sha256']:
            receipts[item['id']] = {'path': cache.relative_to(ROOT).as_posix(), 'sha256': record['cache_sha256'], 'reused': True, 'samples': record['samples']}
        elif not obj.exists():
            missing.append(row['path'])
        inputs.append(item)
    assert len(inputs) == 32 and sum(len(i['boundaries']) for i in inputs) == 419
    frozen = dict(created_utc=datetime.now(timezone.utc).isoformat(), git_base_commit=git('rev-parse', 'HEAD').decode().strip(),
                  code_sha256={p.name: sha(p) for p in HERE.glob('*.py')}, config_sha256=sha(HERE / 'config.json'), config=cfg,
                  manifest_sha256=sha(ROOT / 'Dataset/manifest.csv'), inputs=inputs,
                  historical_protocol_sha256=sha(prior / 'protocol.json'), historical_predictions_sha256=sha(prior / 'predictions.json'),
                  cohort_status='Development-exposed personal reviewed labels; not independent final evaluation',
                  source_state='Local uncommitted implementation identified by file hashes; base commit is not implementation commit',
                  missing_originals_to_fetch=len(missing), reference_receipts_unchanged=True)
    dump(out / 'protocol.json', frozen)
    dump(out / 'feature_receipts.json', receipts)
    print(json.dumps({'event': 'frozen', 'videos': 32, 'boundaries': 419, 'dino_reused': len(receipts), 'fetch_originals': len(missing)}), flush=True)
    if missing:
        with (out / 'media_fetch.log').open('w', encoding='utf-8') as stream:
            proc = subprocess.run(['git', '-c', 'safe.directory=' + ROOT.as_posix(), 'lfs', 'fetch', 'origin', '--include=' + ','.join(missing), '--exclude='], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
        dump(out / 'media_fetch.json', {'exit_code': proc.returncode, 'paths': missing, 'working_tree_videos_modified': False})
        if proc.returncode:
            raise RuntimeError('LFS acquisition failed; see media_fetch.log')
    print(json.dumps({'event': 'media_ready', 'reused_embeddings': len(receipts)}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    main(parser.parse_args().run_id)
