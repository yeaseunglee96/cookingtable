"""One bounded complementarity test; keep frozen MobileNet predictions intact."""
import argparse
from pathlib import Path
import shutil
import numpy as np
import run as core

def main(out):
    parent=core.H/'runs/paper_rtp_v1'; assert core.read(parent/'completion.json')['status']=='COMPLETE'
    source=parent/'all_candidate_predictions.json'; candidates=core.read(source)
    baseline=core.read(core.H/'runs/diagnostic_v3/baseline_replay.json')['mobile']
    bp={r['id']:r['predictions_s'] for r in baseline['per_clip']}
    core.dump(out/'protocol.json',{'at':core.now(),'jira':'S15P31E109-193','phase':'paper_novelty_rescue','method_version':'mobile_keep_tsm_rescue_v1',
        'parent':'runs/paper_rtp_v1','parent_predictions_sha256':core.sha(source),'source_sha256':core.sha(__file__),
        'hypothesis':'TSM standalone recall is low, but some high-precision novel candidates may complement frozen MobileNet missed events',
        'budget':'12 fixed parent configurations plus baseline fallback, 6 LOGO folds, no new score extraction or fitting',
        'candidate_rule':'retain every frozen MobileNet prediction; add parent TSM predictions only if farther than3s from all baseline predictions; no new threshold changes',
        'selection':'outer-excluded fit only; candidate must not reduce fit micro precision or recall vs frozen MobileNet, choose highest F1 then precision/recall,stable family order; fallback baseline if none feasible',
        'evaluation':'held predictions aggregated; same original reviewed support/matching/ref286; internal development16 only, full FN denominator; final test sealed',
        'attribution':'our complementarity adaptation motivated by UBoCo TSM/RTP reading; not an algorithm/number reproduction',
        'api_calls':0,'runpod_calls':0,'promotion_allowed':False,'stop':'one finite sweep, no additional family/threshold extension after held metrics'})
    (out/'source').mkdir();shutil.copyfile(__file__,out/'source'/'rescue_phase.py');shutil.copyfile(core.__file__,out/'source'/'run.py')
    items,frozen=core.load(out,True);groups=sorted({i['group'] for i in items})
    options=[{'config':{'parser':'baseline_fallback'},'items':[{**i,'combined':np.where(np.isin(i['times'],bp[i['id']]),1.,-1.)} for i in items]}]
    for row in candidates:
        rp={r['id']:r['predictions_s'] for r in row['result']['per_clip']}; current=[]
        for i in items:
            pred=bp[i['id']]+[t for t in rp[i['id']] if all(abs(t-b)>3 for b in bp[i['id']])]
            score=np.full(len(i['times']),-1.,np.float32)
            for t in pred: score[np.argmin(abs(i['times']-t))]=1.
            current.append({**i,'combined':score})
        options.append({'config':row['config'],'items':current})
    combined=[];folds=[]
    for g in groups:
        metrics=[core.metric([i for i in o['items'] if i['group']!=g],'combined',.5,1.) for o in options]
        base=metrics[0]['micro']['3']; feasible=[]
        for n,m in enumerate(metrics):
            v=m['micro']['3']
            if v['precision']>=base['precision'] and v['recall']>=base['recall']:
                feasible.append((v['f1'],v['precision'],v['recall'],-n,n))
        n=max(feasible)[-1]
        result=core.metric([i for i in options[n]['items'] if i['group']==g],'combined',.5,1.)
        combined.extend(result['per_clip'])
        folds.append({'held_group':g,'selected':options[n]['config'],'baseline_fit_metric':base,'selected_fit_metric':metrics[n]['micro']['3'],
            'fit_ids':[i['id'] for i in items if i['group']!=g],'held_ids':[i['id'] for i in items if i['group']==g],
            'fit_candidates':[{'config':o['config'],'metric':m['micro']['3']} for o,m in zip(options,metrics)],'held_result':result})
    totals={str(t):core.NS['counts_metric'](*(sum(r['metrics'][str(t)][k] for r in combined) for k in ('tp','fp','fn'))) for t in (1,3,5)}
    short=sum(len(core.NS['short_boundaries'](i['meta'])) for i in items)
    missed=sum(sum(t in r['missed_s'] for t in core.NS['short_boundaries'](i['meta'])) for i in items for r in combined if i['id']==r['id'])
    result={'micro':totals,'folds':folds,'per_clip':combined,'short_reference_count':short,'short_missed':missed,'short_omission_rate':missed/short,
            'fp_per_eligible_minute':totals['3']['fp']/(sum(int(i['mask'].sum()) for i in items)/60)}
    core.dump(out/'results.json',result)
    core.event(out,'rescue_complete',out/'results.json',{'metric':totals['3'],'promotion_allowed':False},validation_scope='fixed-cache development16 LOGO novelty rescue with fit-only baseline fallback; no independent final evaluation')
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','research_complete':False,'promotion_allowed':False})
    print(totals['3'])

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args();assert Path(a.run).name==a.run
    out=core.H/'runs'/a.run;out.mkdir(parents=True,exist_ok=False); main(out)
