"""Independently reconstruct serialized exemplar indices and reference counts."""
import argparse
import csv
import itertools
import json
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump


def verify(run_name,banks_only=False):
    source=HERE/'runs'/run_name
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    cfg=protocol['config'];items={i['id']:i for i in protocol['inputs']};assert len(items)==32
    banks=json.loads((source/'exemplar_banks.json').read_text(encoding='utf-8'))
    found={(r['video_id'],r['window_s'],r['reference_balance']):r for r in banks}
    assert len(found)==len(banks)==128
    expected=set(itertools.product(items,cfg['windows_s'],cfg['reference_balances']))
    assert set(found)==expected
    for vid,item in items.items():
        assert sha(ROOT/item['label'])==item['label_sha256']
        r=protocol['feature_receipts'][vid];assert sha(ROOT/r['source'])==r['sha256']
        with np.load(ROOT/r['source']) as loaded:times=loaded['times']
        truth=np.asarray([b['time_s'] for b in item['boundaries']])
        for window in cfg['windows_s']:
            pos=sorted({int(np.argmin(abs(times-t))) for t in truth})
            pos=[j for j in pos if window<=times[j]<=times[-1]-window]
            neg=[j for j in range(0,len(times),2) if window<=times[j]<=times[-1]-window and min(abs(truth-times[j]))>2]
            assert pos and neg
            for balance in cfg['reference_balances']:
                row=found[vid,window,balance]
                assert row['raw_positive']==len(pos) and row['raw_background']==len(neg)
                if balance=='all':p,n=pos,neg
                else:
                    assert balance=='balanced'
                    count=min(len(pos),len(neg))
                    p=[pos[int((j+.5)*len(pos)/count)] for j in range(count)]
                    n=[neg[int((j+.5)*len(neg)/count)] for j in range(count)]
                    assert len(p)==len(n)
                assert row['positive_indices']==p and row['background_indices']==n
                assert row['positive_used']==len(p) and row['background_used']==len(n)
    checks=0;score_rows=0
    if not banks_only:
        valid=json.loads((source/'validation.json').read_text(encoding='utf-8'))
        assert valid['status']=='passed' and valid['videos']==32
        pools=json.loads((source/'reference_pools.json').read_text(encoding='utf-8'));assert len(pools)==128
        counts=json.loads((source/'reference_bank_pool_counts.json').read_text(encoding='utf-8'))
        actual={(r['outer_fold'],r['query_video'],r['window_s'],r['reference_balance']):r for r in counts}
        expected=set()
        for pool in pools:
            fold=pool['outer_fold'];vid=pool['query_video']
            assert pool['query_role']==('validation' if protocol['fold_by_video'][vid]==fold else 'selection')
            refs=pool['reference_videos'];assert refs
            assert all(protocol['fold_by_video'][v]!=fold and items[v]['source_group']!=items[vid]['source_group'] for v in refs)
            for window,balance in itertools.product(cfg['windows_s'],cfg['reference_balances']):
                key=fold,vid,window,balance;expected.add(key);row=actual[key]
                p=sum(found[v,window,balance]['positive_used'] for v in refs)
                n=sum(found[v,window,balance]['background_used'] for v in refs)
                assert row['positive']==p and row['background']==n
                assert abs(row['background_per_positive']-n/p)<1e-12
                if balance=='balanced':assert p==n
                checks+=1
        assert set(actual)==expected and len(counts)==checks==512
        with (source/'raw_score_distributions.csv').open(encoding='utf-8-sig',newline='') as f:scores=list(csv.DictReader(f))
        keys=set()
        for r in scores:
            values=[float(r[k]) for k in ['minimum','q05','median','q95','maximum']]
            assert np.isfinite(values).all() and 0<=values[0]<=values[-1]<=1+1e-7
            assert values==sorted(values)
            key=(int(r['outer_fold']),r['query_video'],r['encoder'],float(r['window_s']),int(r['neighbors']),r['reference_balance'])
            assert key not in keys;keys.add(key)
        expected=set(itertools.product(range(4),items,cfg['encoders'],cfg['windows_s'],cfg['neighbors'],cfg['reference_balances']))
        assert keys==expected and len(scores)==4608;score_rows=len(scores)
    target=source/('initial_bank_index_validation.json' if banks_only else 'balanced_bank_validation.json')
    assert not target.exists(),'Preserve previous verification receipt'
    result=dict(status='passed',scope='Independently reconstructed serialized bank indices; reference pools/counts and score-summary ranges only when final checks requested. Not an independent validation of new balanced-score values or semantic correctness.',
        banks_only=banks_only,videos=32,bank_records_checked=128,reference_bank_pools_checked=checks,raw_score_summary_rows_checked=score_rows,
        protocol_sha256=sha(source/'protocol.json'),banks_sha256=sha(source/'exemplar_banks.json'),verification_source_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0)
    dump(target,result);print(json.dumps(result))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_name');p.add_argument('--banks-only',action='store_true');a=p.parse_args();verify(a.run_name,a.banks_only)
