"""Export saved PostgreSQL drafts into each video's author CSV, preserving DB history."""
import argparse
import csv
import json
import re
import urllib.request
from pathlib import Path
ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
def get(base, path):
    with urllib.request.urlopen(base + path, timeout=35) as response: return json.load(response)
def export(base):
    health = get(base, '/api/health')
    if not health.get('connected') or Path(health.get('repository', '')).resolve() != ROOT:
        raise ValueError('The server is not connected to this repository DB')
    with (ROOT / 'video/manifest.csv').open(encoding='utf-8-sig', newline='') as stream:
        assets = {row['legacy_id']: row for row in csv.DictReader(stream)}
    server_assets = {row['id']: row for row in get(base, '/api/manifest')['videos']}
    saved = get(base, '/api/labels')
    jobs = []
    for video_id, annotation in saved.items():
        if not annotation['segments']: continue
        asset = assets[video_id]
        if asset['oid'] != 'sha256:' + server_assets[video_id]['sha256']: raise ValueError('Video hash mismatch')
        author = re.sub(r'[<>:"/\\|?*\s]', '_', annotation['author'].strip() or '작성자미입력')
        destination = ROOT / Path(asset['path']).parent / ('labels_' + author + '.csv')
        jobs.append((destination, annotation['segments']))
    for destination, segments in jobs:
        temporary = destination.with_suffix('.csv.tmp')
        with temporary.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(['start_s', 'end_s', 'label'])
            for row in segments: writer.writerow([f"{row['start_s']:.3f}", f"{row['end_s']:.3f}", row['label']])
        temporary.replace(destination)
        print(destination.relative_to(ROOT).as_posix())
    print(f'Exported {len(jobs)} author CSV files; DB history preserved.')
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:18766')
    export(parser.parse_args().url.rstrip('/'))
