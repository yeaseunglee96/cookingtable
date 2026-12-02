"""Verify suppression-only scope, unchanged baseline, masks and accounting."""
import numpy as np
import hashlib
import benchmark20 as b
import suppression20 as s

def main():
    result=b.read(s.OUT/'results.json');protocol=b.read(s.OUT/'protocol.json');ns=s.functions()
    for path,digest in protocol['input_sha256'].items():assert b.sha(b.REPO/path)==digest
    previous=b.read(b.OUT/'results.json')
    old={(r['clip_sha256'],r['reference']):r for r in previous['per_clip'] if r['method']=='extended_union'}
    items={i['id']:i for i in b.read(s.OUT/'items.json')};reproduced=0
    original_masks={r['id']:r for r in b.read(b.AI100/'runs/native_extension_union_v1/support_receipts.json')}
    with np.load(s.OUT/'score_inputs.npz',allow_pickle=False) as arrays:
        for cid in items:
            for kind in ('common','native'):
                assert hashlib.sha256(arrays[cid+'__'+kind].tobytes()).hexdigest()==original_masks[cid][kind+'_mask_sha256']
        for row in result['per_clip']:
            pred,proof=s.combine(items[row['id']],arrays,ns,row['distance_s'],row['family'])
            assert pred==row['predictions_s'] and proof==row['candidate_provenance']
            if row['distance_s']==3:
                prior=old[(row['id'],row['reference'])]
                assert pred==prior['predictions_s']
                for tol in ('1','3','5'):
                    assert all(row['metrics'][tol][k]==prior['metrics'][tol][k] for k in ('tp','fp','fn','short_missed','short_reference_count'))
                    reproduced+=1
            assert len(pred)==len(set(pred))
            for tol,m in row['metrics'].items():
                assert m['tp']+m['fp']==len(pred) and m['tp']+m['fn']==row['reference_count']
                assert len(m['pairs_s'])==len({p for p,r in m['pairs_s']})==len({r for p,r in m['pairs_s']})
            for label in ('added_common','added_native'):
                mask=arrays[row['id']+('__common' if label=='added_common' else '__native')]
                score=arrays[row['id']+('__score_common' if label=='added_common' else '__score_native')]
                times=arrays[row['id']+'__times']
                for at in proof[label]:
                    j=int(np.searchsorted(times,at));assert times[j]==at and mask[j] and score[j]>=.65
                    if label=='added_native':assert not arrays[row['id']+'__common'][j]
    for a in result['aggregate']:
        rows=[r for r in result['per_clip'] if r['family']==a['family'] and r['distance_s']==a['distance_s'] and r['reference']==a['reference'] and (a['cohort']!='primary17' or r['primary'])]
        assert len(rows)==len({r['id'] for r in rows})==a['clips']
        assert len({r['original'] for r in rows})==a['originals']==(17 if a['cohort']=='primary17' else 20)
        assert sum(r['prediction_count'] for r in rows)==a['prediction_count']
        for tol in ('1','3','5'):
            for k in ('tp','fp','fn','short_reference_count','short_missed'):
                assert sum(r['metrics'][tol][k] for r in rows)==a['metrics'][tol][k]
    b.write(s.OUT/'verification.json',{'at':b.now(),'status':'PASS','result_sha256':b.sha(s.OUT/'results.json'),
      'verification_code_sha256':b.sha(__file__),'baseline_metric_reproductions':reproduced,
      'mask_threshold_and_provenance_rows':len(result['per_clip']),
      'bit_identical_original_support_masks':len(items)*2,
      'independent_maximum_matching_checks':result['independent_maximum_matching_checks'],
      'aggregate_groups':len(result['aggregate']),'new_inferences':0,'training':False,'human_reviewed':False})
    print('PASS:',reproduced,'baseline metrics;',len(result['per_clip']),'mask/score/provenance rows')

if __name__=='__main__':main()
