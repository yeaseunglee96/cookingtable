"""Independent proposal membership,exemplar indexing and exclusion checks."""
import argparse
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import networkx as nx
import numpy as np
from search import HERE,ROOT,sha,dump


def verify(run_name,initial_only=False,receipt_name=None):
    folder=HERE/'runs'/run_name
    protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));cfg=protocol['config']
    descriptor_modes=cfg.get('descriptor_modes',['transition'])
    items={i['id']:i for i in protocol['inputs']};assert len(items)==32
    pools=json.loads((folder/'proposal_pools.json').read_text(encoding='utf-8'))
    by_pool={(r['outer_fold'],r['video_id']):r for r in pools}
    assert len(by_pool)==len(pools)==128
    assert set(by_pool)==set(itertools.product(range(4),items))
    for (fold,vid),p in by_pool.items():
        anchors=p['union_times_s'];combined=sorted({t for s in p['sources'] for t in s['times_s']})
        assert anchors==combined and anchors==sorted(set(anchors))
        assert all(np.isfinite(t) and 0<t<items[vid]['duration_s'] for t in anchors)
        names=[name for s in p['sources'] for name in s['source'].split('+')]
        assert len(names)==len(set(names))==9
        assert set(names)==set(protocol['proposal_inputs']['input_prediction_hashes'])
        assert p['is_validation']==(protocol['fold_by_video'][vid]==fold)
    assert sum(len(p['union_times_s']) for p in pools if p['is_validation'])==6807
    banks=json.loads((folder/'exemplar_banks.json').read_text(encoding='utf-8'))
    by_bank={(r['outer_fold'],r['video_id'],r['window_s'],r['negative_mode']):r for r in banks}
    assert len(by_bank)==len(banks)==512
    assert set(by_bank)==set(itertools.product(range(4),items,cfg['windows_s'],cfg['negative_modes']))
    for vid,item in items.items():
        assert sha(ROOT/item['label'])==item['label_sha256']
        receipt=protocol['feature_receipts'][vid];assert sha(ROOT/receipt['source'])==receipt['sha256']
        with np.load(ROOT/receipt['source']) as cache:times=cache['times']
        truth=[b['time_s'] for b in item['boundaries']]
        for window in cfg['windows_s']:
            positive=sorted({int(np.argmin(abs(times-t))) for t in truth})
            positive=[j for j in positive if window<=times[j]<=times[-1]-window]
            uniform=[j for j in range(0,len(times),2) if window<=times[j]<=times[-1]-window and min(abs(times[j]-t) for t in truth)>2]
            for fold,mode in itertools.product(range(4),cfg['negative_modes']):
                row=by_bank[fold,vid,window,mode];fallback=False
                if mode=='uniform':negative=uniform
                else:
                    anchors=by_pool[fold,vid]['union_times_s']
                    snapped=sorted({int(np.argmin(abs(times-t))) for t in anchors})
                    negative=[j for j in snapped if window<=times[j]<=times[-1]-window and min(abs(times[j]-t) for t in truth)>2]
                    if not negative:negative=uniform;fallback=True
                assert row['positive_indices']==positive and row['background_indices']==negative
                assert row['uniform_fallback']==fallback
    predictions_checked=0;conditional_checked=0;reference_checks=0;score_rows_checked=0
    if not initial_only:
        valid=json.loads((folder/'validation.json').read_text(encoding='utf-8'));assert valid['status']=='passed' and valid['videos']==32
        expected_configs=math.prod(len(cfg[key]) for key in ['encoders','windows_s','negative_modes','mixtures','floors','spacing_s','cap_per_min'])*len(descriptor_modes)
        configs=json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs'];assert len(configs)==expected_configs
        config_keys=['encoder','window_s','negative_mode','mixture','score_floor','spacing_s','cap_per_min']
        actual_grid={tuple(s[k] for k in config_keys)+(s.get('descriptor_mode','transition'),) for s in configs.values()}
        assert actual_grid==set(itertools.product(cfg['encoders'],cfg['windows_s'],cfg['negative_modes'],cfg['mixtures'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min'],descriptor_modes))
        references=json.loads((folder/'reference_pools.json').read_text(encoding='utf-8'));assert len(references)==128
        for r in references:
            fold=r['outer_fold'];vid=r['query_video'];assert r['reference_videos']
            assert r['query_role']==('validation' if protocol['fold_by_video'][vid]==fold else 'selection')
            assert all(protocol['fold_by_video'][v]!=fold and items[v]['source_group']!=items[vid]['source_group'] for v in r['reference_videos'])
            reference_checks+=1
        seen=set()
        with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
            for line in f:
                r=json.loads(line);vid=r['video_id'];key=r['config_id'],vid;assert key not in seen;seen.add(key)
                spec=configs[r['config_id']];times=r['times_s'];anchors=set(by_pool[protocol['fold_by_video'][vid],vid]['union_times_s'])
                assert times==sorted(set(times)) and set(times)<=anchors
                assert all(np.isfinite(t) and 0<t<items[vid]['duration_s'] for t in times)
                assert all(b-a>=spec['spacing_s']-1e-9 for a,b in zip(times,times[1:]))
                if spec['cap_per_min'] is not None:assert len(times)<=math.ceil(items[vid]['duration_s']/60*spec['cap_per_min'])
                predictions_checked+=1
        assert seen==set(itertools.product(configs,items)) and predictions_checked==len(configs)*32
        with (folder/'score_distributions.csv').open(encoding='utf-8-sig',newline='') as f:score_rows=list(csv.DictReader(f))
        keys=set()
        for r in score_rows:
            key=int(r['outer_fold']),r['query_video'],r['encoder'],float(r['window_s']),r['negative_mode'],r.get('descriptor_mode','transition')
            assert key not in keys;keys.add(key)
            values=[float(r[k]) for k in ['frame_score_minimum','frame_score_median','frame_score_maximum']]
            assert np.isfinite(values).all() and values==sorted(values) and 0<=values[0]<=values[-1]<=1+1e-7
            assert int(r['proposal_count'])==len(by_pool[key[0],key[1]]['union_times_s'])
        assert keys==set(itertools.product(range(4),items,cfg['encoders'],cfg['windows_s'],cfg['negative_modes'],descriptor_modes))
        score_rows_checked=len(score_rows);assert score_rows_checked==4*len(items)*len(cfg['encoders'])*len(cfg['windows_s'])*len(cfg['negative_modes'])*len(descriptor_modes)
        groups=[('negative_pool_conditions','negative_mode',cfg['negative_modes'])]
        if len(descriptor_modes)>1:groups.append(('descriptor_conditions','descriptor_mode',descriptor_modes))
        if cfg.get('encoder_restrictions'):groups.append(('encoder_conditions','encoder',cfg['encoders']))
        for name,field,variants in groups:
            condition=folder/name
            with (condition/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:raw=list(csv.DictReader(f))
            rows={(r['policy'],r['video_id']):r for r in raw};assert len(rows)==len(raw)==64*len(variants)
            assert set(rows)=={(mode+'/'+objective,vid) for mode,objective,vid in itertools.product(variants,['boundary_f1','interval_iou'],items)}
            conditional_keys=set()
            with gzip.open(condition/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
                for line in f:
                    r=json.loads(line);key=r['policy'],r['video_id'];assert key not in conditional_keys;conditional_keys.add(key)
                    row=rows[key];item=items[r['video_id']];graph=nx.Graph()
                    spec=configs[r['config_id']];assert spec.get(field,'transition')==row['variant']
                    assert row['config_id']==r['config_id'] and row['policy']==row['variant']+'/'+row['objective']
                    for a,boundary in enumerate(item['boundaries']):
                        for b,t in enumerate(r['times_s']):
                            if abs(t-boundary['time_s'])<=1+1e-9:graph.add_edge(('gt',a),('pred',b))
                    tp=len(nx.max_weight_matching(graph,maxcardinality=True))
                    assert tp==int(float(row['tp'])) and len(r['times_s'])-tp==int(float(row['fp']))
                    assert len(item['boundaries'])-tp==int(float(row['fn'])) and len(item['boundaries'])==int(float(row['n_ref']))
                    conditional_checked+=1
            assert conditional_keys==set(rows)
        assert conditional_checked==sum(64*len(variants) for _,_,variants in groups)
    if receipt_name is not None:assert Path(receipt_name).name==receipt_name and receipt_name.endswith('.json')
    target=folder/(receipt_name or ('initial_proposal_bank_validation.json' if initial_only else 'proposal_membership_validation.json'))
    assert not target.exists(),'Preserve existing receipt'
    result=dict(status='passed',initial_only=initial_only,proposal_pools_checked=128,validation_proposals=6807,exemplar_banks_checked=512,
        reference_pools_checked=reference_checks,prediction_records_checked=predictions_checked,conditional_boundary_rows_checked=conditional_checked,score_distribution_rows_checked=score_rows_checked,
        protocol_sha256=sha(folder/'protocol.json'),pools_sha256=sha(folder/'proposal_pools.json'),banks_sha256=sha(folder/'exemplar_banks.json'),
        verification_source_sha256=sha(Path(__file__)),model_calls=0,paid_calls=0,
        scope='Independently reconstructed proposal unions and training indices. Final mode additionally checks all predicted positions,spacing/caps,reference exclusions and conditional boundary counts. Does not independently recompute neural descriptors,template scores or their semantic validity.')
    dump(target,result);print(json.dumps(result))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_name');p.add_argument('--initial-only',action='store_true');p.add_argument('--receipt-name');a=p.parse_args();verify(a.run_name,a.initial_only,a.receipt_name)
