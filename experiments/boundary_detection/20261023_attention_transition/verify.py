"""Read-only numeric and provenance audit; no encoder or boundary-head calls."""
import argparse
import json
import pathlib
import sys
import numpy as np
from scipy.optimize import linear_sum_assignment
from extract import H,DATA,sha,dump

def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))

def independent_counts(pred,ref,tolerance):
    pred=np.asarray(pred);ref=np.asarray(ref)
    if not len(pred) or not len(ref):return [0,len(pred),len(ref)]
    distance=np.abs(pred[:,None]-ref[None,:]);n=max(distance.shape)
    feasible=(pred[:,None]>=ref[None,:]-tolerance)&(pred[:,None]<=ref[None,:]+tolerance)
    cost=np.where(feasible,distance/(tolerance+1)/(n+1),1.)
    a,b=linear_sum_assignment(cost);tp=int(feasible[a,b].sum())
    return [tp,len(pred)-tp,len(ref)-tp]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();out=H/'runs'/args.run
    dataset=read(DATA/'data/dataset.json');byid={v['id']:v for v in dataset['videos']}
    checks=dict(feature_files=0,feature_samples=0,attention_probability_rows=0,independent_metric_rows=0,oof_receipts=0,checkpoint_hashes=0)
    protocol=read(out/'protocol.json');assert protocol['dataset_sha256']==sha(DATA/'data/dataset.json')
    for name,digest in protocol['source_hashes'].items():assert sha(H/name)==sha(out/'source'/name)==digest
    for name,digest in protocol['historical_source_hashes'].items():assert sha(out/'source'/('historical_'+name))==digest
    source_hashes={sha(H/n) for n in ['attention.py','extract.py']}
    source_hashes.update(sha(p) for p in (H/'source_single_v1').glob('*.py'))
    for encoder in ['gemma','internvideo']:
        directory=H/'features'/encoder;manifest=read(directory/'manifest.json')
        assert sha(directory/'manifest.json')==protocol['feature_manifest_hashes'][encoder]
        assert manifest['status']=='READY' and manifest['clips']==65 and manifest['dataset_sha256']==sha(DATA/'data/dataset.json')
        for receipt in manifest['receipts']:
            path=directory/(receipt['id']+'.npz');assert sha(path)==receipt['sha256']
            assert receipt['attention_source_sha256'] in source_hashes and receipt['source_sha256'] in source_hashes
            with np.load(path) as z:
                with np.load(DATA/byid[receipt['id']]['feature_path']) as original:np.testing.assert_array_equal(z['timestamps'],original['timestamps_s'])
                n=len(z['timestamps']);assert all(np.isfinite(z[key]).all() and z[key].shape[0]==n for key in ['embedding','attention_graph','attention_structure'])
                layout=receipt['layout'];g=z['attention_graph'].reshape(n,3,16,layout['key_time_bins']*16+1)
                assert g.min()>=0
                np.testing.assert_allclose(g.sum(-1),1.,rtol=0,atol=2e-6)
                if encoder=='gemma':assert np.max(g[:,:,:,-1])<1e-6
                checks['attention_probability_rows']+=n*3*16
                checks['feature_samples']+=n
            checks['feature_files']+=1
    freeze=read(out/'selection_freeze.json');assert freeze['new_test_forwards_before_freeze']==0 and freeze['protocol_sha256']==sha(out/'protocol.json')
    for path,digest in freeze['checkpoint_hashes'].items():assert sha(out/path)==digest;checks['checkpoint_hashes']+=1
    for encoder in ['gemma','internvideo']:
        for rep in ['embedding','attention_graph','attention_structure','embedding_attention']:
            directory=out/encoder/rep;audit=read(directory/'oof_audit.json')
            for fold in audit['folds']:
                train=set(fold['train_ids']);held=set(fold['held_ids'])
                assert not {byid[x]['original_sha256'] for x in train}&{byid[x]['original_sha256'] for x in held}
                for seed in [104,205]:
                    receipt=read(directory/'oof'/f"fold{fold['fold']}"/f'seed{seed}'/'receipt.json')
                    assert set(receipt['train_ids'])==set(receipt['validation_ids'])=={x for x in train if x in receipt['train_ids']}
                    assert set(receipt['train_ids'])<=train and not set(receipt['train_ids'])&held
                    checks['oof_receipts']+=1
            for file in ['validation_results.json','test_results.json','validation_fixed4_results.json','test_fixed4_results.json']:
                reports=read(directory/file)
                for name,report in reports.items():
                    total={'1':[0,0,0],'3':[0,0,0]}
                    for row in report['per_clip']:
                        for tolerance in [1,3]:
                            count=independent_counts(row['predictions_s'],row['references_s'],tolerance)
                            expected=row['metrics'][str(tolerance)]
                            assert count==[expected[k] for k in ['tp','fp','fn']],(file,name,row['id'],tolerance)
                            total[str(tolerance)]=[a+b for a,b in zip(total[str(tolerance)],count)];checks['independent_metric_rows']+=1
                    for tol,count in total.items():
                        metric=report['micro'][tol];assert count==[metric[k] for k in ['tp','fp','fn']]
                        expected=2*count[0]/max(1,2*count[0]+count[1]+count[2]);assert abs(metric['f1']-expected)<1e-12
            cpu=read(directory/'inference_verification.json');assert cpu['status']=='PASS'
    assert all(not v['human_reviewed'] and all(not s['reviewed'] for s in v['segments']) for v in dataset['videos'])
    assert read(out/'completion.json')['selection_freeze_sha256']==sha(out/'selection_freeze.json')
    dump(out/'verification.json',dict(status='PASS',checks=checks,reference_status='unreviewed_ai_only',paid_calls=0))
    completion=read(out/'completion.json');completion['status']='verified_complete';completion['verification_sha256']=sha(out/'verification.json');dump(out/'completion.json',completion)
    print('VERIFIED',checks,flush=True)

if __name__=='__main__':main()
