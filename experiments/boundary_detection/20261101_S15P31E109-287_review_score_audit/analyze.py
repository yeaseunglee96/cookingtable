"""검수 경계와 기존 OOF 점수 연결. 새 추론·학습·정답 수정 없음."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
BASE = HERE.parent
REVIEW = BASE / '20261029_S15P31E109-193_r3_review_assign'
OLD = BASE / '20261028_S15P31E109-193_s1_context_f1'
V2 = BASE / '20261028_S15P31E109-193_s1_eval_v2'
SPECS = [
    ('S5_R0', OLD / 'runs/v4_motion.json', 'S5_hgb_pca_motion', OLD / 'data/context_labels.json'),
    ('S5_R3', OLD / 'runs/v13_rule_R3.json', 'S5_hgb_pca_motion', OLD / 'data/context_labels_R3.json'),
    ('change_R3', OLD / 'runs/v13_rule_R3.json', 'U1_step_change', OLD / 'data/context_labels_R3.json'),
    ('CLIP_R4', V2 / 'runs/R4_clip.json', 'S14_clip', V2 / 'data/context_labels_R4.json'),
    ('TCN_R4', V2 / 'runs/R4_v2.json', 'S12_tcn', V2 / 'data/context_labels_R4.json'),
    ('stack_R4', V2 / 'runs/R4_v2.json', 'S11_state_stack', V2 / 'data/context_labels_R4.json'),
]


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def join_reviews(items, exports):
    """번호와 클립·시각을 함께 대조하며 원래 답안은 수정하지 않는다."""
    expected = {r['n']: r for r in items}
    if len(expected) != len(items):
        raise ValueError('duplicate sample IDs')
    result, seen = [], set()
    for export in exports:
        for answer in export['answers']:
            n = answer['n']
            if n in seen or n not in expected:
                raise ValueError('duplicate or unknown answer ID')
            item = expected[n]
            if any(item[k] != answer[k] for k in ('clip_sha256', 'boundary_s', 'source_key')):
                raise ValueError('answer identity mismatch')
            if answer.get('complete') is not True:
                raise ValueError('incomplete review')
            seen.add(n)
            row = dict(n=n, clip_sha256=item['clip_sha256'], boundary_s=item['boundary_s'],
                       source_key=item['source_key'], reviewer=export['reviewer']['id'])
            for k in ('meaning', 'position', 'repeat', 'change', 'cls'):
                row[k] = answer[k]
            row['meaningful'] = {'의미 있음': 1, '손 이동·대기 등 의미 없음': 0}.get(answer['meaning'])
            result.append(row)
    if seen != set(expected):
        raise ValueError('missing reviews')
    return sorted(result, key=lambda r: r['n'])


def auc(y, x):
    """동점은 0.5로 계산하며 두 분류가 없으면 정의하지 않는다."""
    y, x = np.asarray(y), np.asarray(x, dtype=float)
    pos, neg = x[y == 1], x[y == 0]
    if not len(pos) or not len(neg):
        return None
    return float(((pos[:, None] > neg).sum() + .5 * (pos[:, None] == neg).sum()) / (len(pos) * len(neg)))


def percentile(value, population):
    p = np.asarray(population, dtype=float)
    return float(((p < value).sum() + .5 * (p == value).sum()) / len(p))


def select_points(scores, candidates, per_minute, min_distance=2):
    # 경계 후보 수의 예산이며 LLM 프레임 수나 토큰 비용으로 환산하지 않는다.
    count = min(len(candidates), math.ceil(len(candidates) * per_minute / 60))
    ordered = sorted(candidates, key=lambda t: (-scores[t], t))
    kept = []
    for t in ordered:
        if all(abs(t - other) >= min_distance for other in kept):
            kept.append(t)
            if len(kept) == count:
                break
    return sorted(kept)


def covered(pred, t, tolerance=1):
    return any(abs(float(p) - t) <= tolerance for p in pred)


def write_csv(path, rows):
    if not rows:
        raise ValueError('empty CSV output')
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', default='offline_v2', choices=['offline_v2'])
    args = parser.parse_args()
    out = HERE / 'runs' / args.run
    if out.exists():
        raise SystemExit('기존 Run을 덮어쓰지 않습니다. 새 Run 이름을 사용하세요.')
    answer_files = sorted((REVIEW / 'answers').glob('*.json'))
    items = read(REVIEW / 'review_data.json')['items']
    rows = join_reviews(items, [read(p) for p in answer_files])
    input_files = {REVIEW / 'review_data.json', *answer_files, HERE / 'analyze.py', V2 / 'runs/R4_core.json'}
    raw_manifest = REPO / 'data/ai_training_100_20261021/manifest.json'
    input_files.add(raw_manifest)
    identities = {c['clip_sha256']: c for c in read(raw_manifest)['clips']}
    for r in rows:
        r['original_sha256'] = identities[r['clip_sha256']]['original_sha256']
    loaded = {}
    for name, path, key, label_path in SPECS:
        run, labels = read(path), read(label_path)
        assert run['labels_sha256'] == sha(label_path), (name, 'reference hash mismatch')
        bad_orig = {c['original_sha256'] for c in labels['clips'] if not c['protocol_compliant']}
        clips = {c['clip_sha256']: c for c in labels['clips']}
        method = run['methods'][key]
        entry = dict(run=run, clips=clips, method=method, candidates={})
        for r in rows:
            cid, t = r['clip_sha256'], r['boundary_s']
            c = clips.get(cid)
            scores = method.get('scores', {}).get(cid)
            reason = None
            if not c or scores is None:
                reason = 'missing_score_or_reference'
            elif c['original_sha256'] != r['original_sha256']:
                raise ValueError('original identity mismatch')
            elif c['original_sha256'] in bad_orig:
                reason = 'noncompliant_original'
            else:
                labeled = set(c['labeled_samples'])
                cand = [i for i in sorted(labeled) if i > 0 and i - 1 in labeled and i < len(scores) and math.isfinite(scores[i])]
                entry['candidates'][cid] = cand
                if t not in cand:
                    reason = 'outside_valid_support'
            r[name + '_status'] = reason or 'ok'
            r[name + '_percentile'] = None
            r[name + '_near_prediction'] = None
            if reason:
                continue
            assert r['original_sha256'] in run['fold_of_original']
            r[name + '_fold'] = run['fold_of_original'][r['original_sha256']]
            r[name + '_percentile'] = percentile(scores[t], [scores[i] for i in cand])
            r[name + '_near_prediction'] = covered(method['predictions'][cid], t)
        loaded[name] = entry
        input_files.update((path, label_path))
    common = [r for r in rows if r['meaningful'] is not None and all(r[n + '_status'] == 'ok' for n, *_ in SPECS)]
    if not common:
        raise ValueError('no common supported binary reviews')
    groups = sorted({r['original_sha256'] for r in common})
    grouped = {g: [r for r in common if r['original_sha256'] == g] for g in groups}
    grid = loaded[SPECS[0][0]]['candidates']
    assert all(entry['candidates'] == grid for entry in loaded.values()), 'unequal candidate supports'
    summaries, budgets = [], []
    for budget in (4,8,12):
        picked = {}
        for cid,cand in grid.items():
            count = min(len(cand),math.ceil(len(cand)*budget/60))
            picked[cid] = [cand[i] for i in np.linspace(0,len(cand)-1,count,dtype=int)]
        budgets.append(dict(method='uniform',boundaries_per_valid_minute=budget,min_distance_s=2,tolerance_s=1,
                            reviewed_positive_kept=sum(covered(picked[r['clip_sha256']],r['boundary_s']) for r in common if r['meaningful']==1),
                            reviewed_negative_kept=sum(covered(picked[r['clip_sha256']],r['boundary_s']) for r in common if r['meaningful']==0),
                            reviewed_positive_total=sum(r['meaningful'] for r in common),reviewed_negative_total=sum(1-r['meaningful'] for r in common),
                            selected_on_reviewed_clips=sum(map(len,picked.values())),valid_minutes=sum(map(len,grid.values()))/60))
    for name, *_ in SPECS:
        x = [r[name + '_percentile'] for r in common]
        y = [r['meaningful'] for r in common]
        rng = np.random.default_rng(20261101)
        boot = []
        for _ in range(2000):
            sample = [r for g in rng.choice(groups, size=len(groups), replace=True) for r in grouped[g]]
            value = auc([r['meaningful'] for r in sample], [r[name + '_percentile'] for r in sample])
            if value is not None:
                boot.append(value)
        first = [next(r for r in common if r['original_sha256'] == g) for g in groups]
        aligned = [r for r in common if r['position']=='맞음']
        summaries.append(dict(method=name, n=len(common), meaningful=sum(y), nonmeaningful=len(y)-sum(y),
                              auc=auc(y, x), auc_ci95=np.quantile(boot,[.025,.975]).tolist(), bootstrap_valid=len(boot),
                              one_per_original_auc=auc([r['meaningful'] for r in first],[r[name+'_percentile'] for r in first]),
                              positive_mean_percentile=float(np.mean([r[name+'_percentile'] for r in common if r['meaningful']==1])),
                              negative_mean_percentile=float(np.mean([r[name+'_percentile'] for r in common if r['meaningful']==0])),
                              aligned_position_n=len(aligned), aligned_position_auc=auc([r['meaningful'] for r in aligned],[r[name+'_percentile'] for r in aligned]),
                              existing_prediction_positive=sum(r[name+'_near_prediction'] for r in common if r['meaningful']==1),
                              existing_prediction_negative=sum(r[name+'_near_prediction'] for r in common if r['meaningful']==0)))
        entry = loaded[name]
        for budget in (4,8,12):
            selected = {cid: select_points(entry['method']['scores'][cid], cand, budget) for cid,cand in entry['candidates'].items()}
            budgets.append(dict(method=name, boundaries_per_valid_minute=budget, min_distance_s=2, tolerance_s=1,
                                reviewed_positive_kept=sum(covered(selected[r['clip_sha256']],r['boundary_s']) for r in common if r['meaningful']==1),
                                reviewed_negative_kept=sum(covered(selected[r['clip_sha256']],r['boundary_s']) for r in common if r['meaningful']==0),
                                reviewed_positive_total=sum(y),reviewed_negative_total=len(y)-sum(y),
                                selected_on_reviewed_clips=sum(map(len, selected.values())),
                                valid_minutes=sum(map(len,entry['candidates'].values()))/60))
    summary=dict(sample_count=len(rows),clip_count=len({r['clip_sha256'] for r in rows}),
                 original_count=len({r['original_sha256'] for r in rows}),reviewer_count=len(answer_files),
                 common_binary_count=len(common),common_original_count=len(groups),
                 answers={k: {v:sum(r[k]==v for r in rows) for v in sorted({r[k] for r in rows})}
                         for k in ('meaning','position','repeat','change','cls')},
                 join_status={n: {v:sum(r[n+'_status']==v for r in rows) for v in sorted({r[n+'_status'] for r in rows})} for n,*_ in SPECS},
                 excluded_runs=[dict(path=str((V2 / 'runs/R4_core.json').relative_to(REPO)), reason='reference hash mismatch', expected=read(V2 / 'runs/R4_core.json')['labels_sha256'], actual=sha(V2 / 'data/context_labels_R4.json'))],
                 methods=summaries,model_calls=0,new_training_runs=0,video_downloads=0,
                 limitations=['AI가 고른 경계의 개별 사람 검수이며 전체 정확도·미검출률은 추정할 수 없다.',
                              '의미 있는 경계 구분은 탐색 분석이며 규칙·방법 선택용 독립 시험이 아니다.',
                              'OOF 저장값이어도 원래 실험은 개발 노출됐고 검수자와 원본의 영향이 섞여 있다.',
                              '예측 근처의 후보 유무는 일대일 매칭 점수가 아닌 관찰값이다. S1 후보 수를 LLM 비용으로 환산하지 않는다.'])
    out.mkdir(parents=True)
    protocol=dict(base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
                  git_dirty_paths=subprocess.check_output(['git','status','--porcelain'],cwd=REPO,text=True).splitlines(),
                  inputs={str(p.relative_to(REPO)):sha(p) for p in sorted(input_files)},
                  analysis='exploratory after review counts exposed; no threshold fitting; point percentile within valid clip support',
                  seed=20261101,bootstrap_original_repetitions=2000,tolerance_s=1,models=[s[0] for s in SPECS])
    (out/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2)+'\n')
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    write_csv(out/'joined_reviews.csv',rows)
    write_csv(out/'budget_retention.csv',budgets)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
