import csv
import json
from pathlib import Path

root = Path(r'C:\Users\SSAFY\SSAFY\S15P31E109\video')
data = json.loads((Path(__file__).parent/'labeled_s1_benchmark.json').read_text(encoding='utf-8'))
methods = list(data['videos'][0]['by_budget']['4']['methods'])

for rate in ('2','4','8'):
    print('RATE', rate, 'CANDIDATES', sum(v['by_budget'][rate]['candidate_count'] for v in data['videos']))
    for method in methods:
        print(method, *((tol, sum(v['by_budget'][rate]['methods'][method]['metrics'][tol]['found'] for v in data['videos'])) for tol in ('1','3')))

short = []
for video in data['videos']:
    label_path = root/video['video'].removesuffix('.mp4')/video['label_file']
    rows = list(csv.DictReader(label_path.open(encoding='utf-8-sig', newline='')))
    short += [(video, float(row['start_s'])) for row in rows[1:]
              if float(row['end_s']) - float(row['start_s']) < 5]
print('SHORT_BOUNDARIES', len(short))
for rate in ('2','4','8'):
    for method in methods:
        found = sum(t in {p['label_boundary_s'] for p in v['by_budget'][rate]['methods'][method]['metrics']['1']['matches']}
                    for v,t in short)
        print('SHORT',rate,method,found)
