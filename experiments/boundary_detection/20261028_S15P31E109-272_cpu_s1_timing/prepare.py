"""Make upload-like 720p30 2.5Mbps H.264 inputs from local human-reviewed originals.

Preparation only; its time is not part of any measurement. Outputs stay outside Git.
"""
import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load((HERE / 'config.yaml').read_text(encoding='utf-8'))
    repo, out = Path(a.repo), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = {r['video_id']: r for r in csv.DictReader((repo / 'Dataset/manifest.csv').open(encoding='utf-8-sig'))}
    enc = cfg['upload_encoding']
    records = []
    for vid in cfg['videos']:
        row = rows[vid]
        src = repo / row['path']
        dst = out / f'{vid}.720p30.mp4'
        if not dst.exists():
            subprocess.run([cfg['ffmpeg'], '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src), '-an',
                            '-vf', f"scale=-2:{enc['height']},fps={enc['fps']}", '-c:v', 'libx264', '-preset', enc['preset'],
                            '-b:v', enc['bitrate'], '-maxrate', enc['bitrate'], '-bufsize', enc['bufsize'],
                            '-pix_fmt', 'yuv420p', '-g', str(enc['gop']), str(dst)], check=True)
        records.append({'video_id': vid, 'source_oid': row['oid'], 'source_duration_s': float(row['duration_s']),
                        'path': dst.name, 'sha256': sha(dst), 'bytes': dst.stat().st_size})
    concat = out / 'concat.txt'
    concat.write_text(''.join(f"file '{r['path']}'\n" for r in records), encoding='utf-8')
    joined = out / cfg['joined_name']
    if not joined.exists():
        subprocess.run([cfg['ffmpeg'], '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0',
                        '-i', str(concat), '-c', 'copy', str(joined)], check=True, cwd=out)
    records.append({'video_id': 'joined', 'parts': cfg['videos'], 'path': joined.name, 'sha256': sha(joined), 'bytes': joined.stat().st_size})
    (out / 'inputs.json').write_text(json.dumps(records, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(records, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
