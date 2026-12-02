import json
from functools import lru_cache
from pathlib import Path

source = json.loads(Path('outputs/labeled_s1_benchmark.json').read_text(encoding='utf-8'))

def match(gt, pred, tol):
    gt, pred = tuple(sorted(gt)), tuple(sorted(pred))
    @lru_cache(None)
    def dp(i, j):
        if i == len(gt) or j == len(pred):
            return 0, 0.
        a = dp(i + 1, j)
        b = dp(i, j + 1)
        best = max([a, b], key=lambda x: (x[0], -x[1]))
        e = abs(gt[i] - pred[j])
        if e <= tol:
            n, s = dp(i + 1, j + 1)
            best = max([best, (n + 1, s + e)], key=lambda x: (x[0], -x[1]))
        return best
    return dp(0, 0)

for rate in (2, 4, 8):
    names = source['videos'][0]['by_budget'][str(rate)]['methods'].keys()
    for name in names:
        row = {'budget': rate, 'method': name, 'candidates': 0}
        for tol in (.5, 1, 3):
            row[str(tol)] = [0, 0.]
        for v in source['videos']:
            c = v['by_budget'][str(rate)]['methods'][name]['candidates_s']
            row['candidates'] += len(c)
            for tol in (.5, 1, 3):
                n, err = match(v['label_boundary_s'], c, tol)
                row[str(tol)][0] += n
                row[str(tol)][1] += err
        row['mae3'] = round(row['3'][1]/row['3'][0], 3)
        print(row)

local = json.loads(Path('outputs/local_similarity_boundary_results.json').read_text(encoding='utf-8'))
for rate in (2, 4, 8):
    n05 = n1 = n3 = 0
    for v, orig in zip(local['videos'], source['videos']):
        c = v['by_budget'][str(rate)]['candidates_s']
        n05 += match(orig['label_boundary_s'], c, .5)[0]
        n1 += match(orig['label_boundary_s'], c, 1)[0]
        n3 += match(orig['label_boundary_s'], c, 3)[0]
    print('local_similarity', rate, n05, n1, n3)
