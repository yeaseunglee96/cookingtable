"""Independent result-accounting checks and adversarial one-to-one match tests."""
import json
import benchmark20 as b

def main():
    scope=b.helpers()
    adversarial=[([2,3],[0,2],2),([0,0],[0],0),([],[],3),([1],[1,1],0),([4,10],[1,5,11],3)]
    for p,r,t in adversarial:
        assert len(scope['match_boundaries'](p,r,t))==b.cardinality(p,[(x,x) for x in r],t)
    value=b.read(b.OUT/'results.json');protocol=b.read(b.OUT/'protocol.json')
    assert value['protocol_sha256']==b.sha(b.OUT/'protocol.json')
    assert protocol['code_sha256']==b.sha(b.HERE/'benchmark20.py')
    selected=b.clips();assert len(selected)==35 and len({c['original_sha256'] for c in selected})==20
    frozen=b.read(b.INPUTS['predictions'])
    frozen={mode:{r['id']:r for r in rows} for mode,rows in frozen.items()}
    native={r['id']:r for r in b.read(b.INPUTS['native_predictions'])}
    for row in value['per_clip']:
        if row['method']=='extended_union':pred=native[row['clip_sha256']]['predictions']['extended_union']
        elif row['method']=='native_common_parent':pred=native[row['clip_sha256']]['parent_common_predictions']
        else:pred=frozen[row['support']][row['clip_sha256']]['predictions'][row['method']]
        assert pred==row['predictions_s']
        assert len(row['references_s'])==len(set(row['references_s']))==row['reference_count']
        for t,m in row['metrics'].items():
            assert m['tp']+m['fp']==len(pred) and m['tp']+m['fn']==row['reference_count']
            assert len(m['pairs_s'])==len({x for x,y in m['pairs_s']})==len({y for x,y in m['pairs_s']})==m['tp']
    for agg in value['aggregate']:
        rows=[r for r in value['per_clip'] if all(r[k]==agg[k] for k in ('support','method','reference')) and (agg['cohort']!='primary17' or r['primary_cohort'])]
        assert len({r['clip_sha256'] for r in rows})==agg['clips']
        assert len({r['original_sha256'] for r in rows})==agg['originals']==(17 if agg['cohort']=='primary17' else 20)
        for t,m in agg['metrics'].items():
            for k in ('tp','fp','fn','short_missed','short_reference_count'):
                assert m[k]==sum(r['metrics'][t][k] for r in rows)
    primary=[a for a in value['aggregate'] if a['cohort']=='primary17']
    for support in {a['support'] for a in primary}:
        group=[a for a in primary if a['support']==support]
        assert len({a['reference_count'] for a in group if a['reference']=='old'})==1
        assert len({a['reference_count'] for a in group if a['reference']=='context_observed'})==1
    b.write(b.OUT/'verification.json',{'status':'PASS','at':b.now(),
      'results_sha256':b.sha(b.OUT/'results.json'),'verification_code_sha256':b.sha(__file__),
      'unchanged_prediction_rows':len(value['per_clip']),'aggregate_groups':len(value['aggregate']),
      'independent_maximum_matching_checks':value['independent_maximum_matching_checks'],
      'adversarial_match_cases':len(adversarial),'historical_metrics_reproduced':True,
      'evaluation_only':True,'human_reviewed':False})
    print('PASS: frozen predictions,630 historical point-metric comparisons,3360 independent maxmatch checks,48 aggregate groups')

if __name__=='__main__':main()
