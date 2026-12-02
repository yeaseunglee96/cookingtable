"""Paired fixed-prediction diagnostic: old AI vs context pilot AI references.

No inference, training, threshold selection or original-label modification.
"""
import argparse
import ast
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import numpy as np

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
PILOT=HERE/'runs/pilot20-v4'
OUT=HERE/'runs/benchmark20-v1'
AI100=HERE.with_name('20261026_S15P31E109-200_ai100')
ORIGINAL=HERE.with_name('20261022_S15P31E109-134_ai50_best_embedding_signals')
INPUTS={
 'selection':PILOT/'selection.json','pilot_summary':PILOT/'summary.json',
 'predictions':AI100/'runs/frozen_compare_v2/predictions.json',
 'old_results':AI100/'runs/frozen_compare_v2/results.json',
 'prediction_protocol':AI100/'runs/frozen_compare_v2/protocol.json',
 'native_predictions':AI100/'runs/native_extension_union_v1/predictions.json',
 'native_protocol':AI100/'runs/native_extension_union_v1/protocol.json',
 'guard':REPO/'data/ai_training_100_20261021/boundary-supervision.json',
 'model_helpers':ORIGINAL/'ai50_model.py','metric_helpers':ORIGINAL/'ai50_evaluate.py'}

def read(path):return json.loads(Path(path).read_text('utf-8-sig'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
def now():return datetime.now(timezone.utc).isoformat()

def helpers():
    scope={'np':np}
    for key,names in [('model_helpers',{'merged_coverage','interval_mask','eligible_boundaries'}),
                      ('metric_helpers',{'match_boundaries','counts_metric','short_boundaries'})]:
        tree=ast.parse(INPUTS[key].read_text('utf-8-sig'))
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        assert {n.name for n in nodes}==names
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(INPUTS[key]),'exec'),scope)
    return scope

def clips():return [c for o in read(INPUTS['selection'])['originals'] for c in o['clips']]

def freeze():
    path=OUT/'protocol.json'
    assert not path.exists(),'Frozen protocol exists: use run; never overwrite a protocol'
    inputs={k:{'path':p.relative_to(REPO).as_posix(),'sha256':sha(p)} for k,p in INPUTS.items()}
    selected={}
    for c in clips():
        root=PILOT/'clips'/c['clip_sha256']
        paths=[root/'descriptive-summary.json',root/'frames.json',REPO/c['project_path'],REPO/c['labels_path']]
        selected[c['clip_sha256']]={p.relative_to(REPO).as_posix():sha(p) for p in paths}
    write(path,{'at':now(),'jira':'S15P31E109-193','code_sha256':sha(Path(__file__)),
      'inputs':inputs,'selected_input_hashes':selected,
      'cohorts':{'primary':'Exclude the entire original if any of its clips violates input scope:17 originals.',
                 'all20_quarantine_sensitivity':'All20 originals, explicitly includes3 protocol-deviation originals. Never pooled into the primary.'},
      'methods':'Frozen baseline/mobile/fixed_rescue under strict common support, same three under historical point-support sensitivity. Separate native support union and its cached common parent. Reuse exact predictions; no new fits/thresholds/NMS/selection.',
      'old_reference':'Reproduce original eligible_boundaries/project/closed unknown policy and cached references exactly. Existing AI100 pseudo-reference exception; reviewed flags unchanged.',
      'new_primary_reference':'Adjacent observation signature change with both visibility=observed; exclude idle-to-idle metadata-only changes. Signature is occurrence_id/phase/object_appearance/source/target/visibility. Use right nominal1fps sample time as representative boundary; no synonym or recipe merging. Same old coverage/closed unknown/clip-edge eligibility, independent of model context mask. Unsupported context remains FN.',
      'new_reference_sensitivity':'All raw transition candidates, including uncertainty and idle metadata changes, with same point eligibility. Count separately, not a human accuracy claim.',
      'short_reference':'Old: original helper segments<=3s. New: boundaries touching an observed active occurrence span of<=3 sampled seconds, only fully internal spans with both neighbors observed. Proxy for brief sampled runs, not exact physical durations; no comparison as identical target definitions.',
      'matching':'Original deterministic maximum-cardinality one-to-one point matching; primary±3s, secondary±1/5s. Independent augmenting-path cardinality check every match. Additional interval sensitivity permits each new reference bracket [left,right] expanded±3s; no exact onset claim.',
      'coordinates':'Nominal1fps clip grid, matching cached prediction coordinates. Keep actual decoded PTS brackets separately. Never match across clips or censored source gaps.',
      'burden':'Predictions per retained-video minute and unmatched predictions per retained-video minute. Actual API calls/computing/billing/latency not measured. FP is disagreement with that AI reference only.',
      'ceilings':'Per-clip min(prediction count,reference count) summed / all references: count-capacity ceiling independent of location, not an oracle model score.',
      'exposure':'Selected TRAIN originals and prior model-fitting/development exposure. Label outputs inspected before this diagnostic design. Not blind, heldout, controlled context ablation, retraining gain or human GT.',
      'new_model_calls':0,'training':False,'threshold_fits':0,'promotion_allowed':False})
    print('FROZEN',sha(path))

def cardinality(pred,intervals,tol):
    """Independent general bipartite augmenting paths; no sorted-greedy logic."""
    owners={}
    def visit(i,seen):
        for j,(a,b) in enumerate(intervals):
            if j in seen or not a-tol<=pred[i]<=b+tol:continue
            seen.add(j)
            if j not in owners or visit(owners[j],seen):owners[j]=i;return True
        return False
    for i in range(len(pred)):visit(i,set())
    return len(owners)

def interval_pairs(pred,intervals,tol):
    pairs=[];i=j=0;pred=sorted(pred)
    while i<len(pred) and j<len(intervals):
        a,b=intervals[j]
        if pred[i]<a-tol:i+=1
        elif pred[i]>b+tol:j+=1
        else:pairs.append((pred[i],j));i+=1;j+=1
    assert len(pairs)==cardinality(pred,intervals,tol)
    return pairs

def references(c,guard,scope):
    root=PILOT/'clips'/c['clip_sha256'];v=read(root/'descriptive-summary.json')
    assert v['complete'] and not v['human_reviewed']
    assert sha(REPO/c['labels_path'])==c['labels_sha256']
    assert sha(REPO/c['project_path'])==c['project_sha256']
    project=read(REPO/c['project_path']);assert all(s['reviewed'] is False for s in project['segments'])
    meta={'duration_s':c['duration_s'],'segments':project['segments'],
      'boundary_times_s':[x['at_s'] for x in guard['boundary_candidates']],
      'unknown_intervals_closed_s':guard['unknown_boundary_intervals_closed_s']}
    def eligible(t):
        return 0<t<c['duration_s'] and bool(scope['interval_mask'](np.array([[t,t]]),meta)[0])
    old=scope['eligible_boundaries'](meta).tolist()
    frames=read(root/'frames.json')['jobs'];obs=v['observations']
    assert len(frames)==len(obs) and [o['sample_index'] for o in obs]==list(range(len(obs)))
    raw=[];definite=[];brackets={};exclusions=[]
    for x in v['transition_candidates']:
        a,b=x['left_sample'],x['right_sample'];t=float(frames[b]['target_time_s'])
        observed=not x['uncertainty_involved']
        activity=not(obs[a]['phase']==obs[b]['phase']=='idle')
        if eligible(t):
            raw.append(t)
            if observed and activity:definite.append(t)
        else:exclusions.append({'sample_index':b,'nominal_time_s':t,'reason':'old coverage/closed-unknown/clip-edge policy'})
        brackets[t]={'nominal':[float(frames[a]['target_time_s']),t],
                     'actual_pts':x['observed_bracket_s']}
    short=set()
    for span in v['occurrence_spans']:
        first,last=span['first_sample'],span['last_sample']
        if first==0 or last==len(obs)-1 or last-first+1>3:continue
        if obs[first-1]['visibility']!='observed' or obs[last+1]['visibility']!='observed':continue
        short.update((float(frames[first]['target_time_s']),float(frames[last+1]['target_time_s'])))
    return {'old':old,'context_observed':definite,'context_all_sensitivity':raw,
      'short':{'old':scope['short_boundaries'](meta),'context_observed':sorted(short.intersection(definite)),
               'context_all_sensitivity':sorted(short.intersection(raw))},
      'brackets':brackets,'excluded_new_transitions':exclusions,'raw_transition_count':len(v['transition_candidates']),
      'protocol_compliant':v['protocol_compliant']}

def run():
    started=time.perf_counter();protocol=read(OUT/'protocol.json')
    assert protocol['code_sha256']==sha(Path(__file__)), 'Changed code requires new version, not silent rerun'
    for x in protocol['inputs'].values():assert sha(REPO/x['path'])==x['sha256']
    for files in protocol['selected_input_hashes'].values():
        for path,digest in files.items():assert sha(REPO/path)==digest
    scope=helpers();cached=read(INPUTS['predictions']);historical=read(INPUTS['old_results'])
    maps={mode:{x['id']:x for x in rows} for mode,rows in cached.items()}
    native={x['id']:x for x in read(INPUTS['native_predictions'])}
    guards={x['clip_sha256']:x for x in read(INPUTS['guard'])['clips']}
    bad={o['original_sha256'] for o in read(INPUTS['pilot_summary'])['originals'] if o['protocol_deviation_clips']}
    assert len(bad)==3
    rows=[];checks=0
    for c in clips():
        cid=c['clip_sha256'];refs=references(c,guards[cid],scope)
        for mode,items in maps.items():
            item=items[cid];assert item['original']==c['original_sha256'] and item['split']=='train'
            assert item['references']==refs['old']
            methods=item['predictions']
            for method,pred in methods.items():
                for target in ('old','context_observed','context_all_sensitivity'):
                    ref=refs[target];metrics={}
                    for tol in (1,3,5):
                        pairs=scope['match_boundaries'](pred,ref,tol)
                        assert len(pairs)==cardinality(pred,[(r,r) for r in ref],tol);checks+=1
                        met=scope['counts_metric'](len(pairs),len(pred)-len(pairs),len(ref)-len(pairs))
                        matched={b for a,b in pairs};short=refs['short'][target]
                        metrics[str(tol)]={**met,'pairs_s':pairs,'missed_s':[r for r in ref if r not in matched],
                          'short_reference_count':len(short),'short_missed':sum(r not in matched for r in short)}
                        if target=='old':
                            original=next(x for x in historical[mode]['all_development'][method]['per_clip'] if x['id']==cid)
                            assert all(met[k]==original['metrics'][str(tol)][k] for k in met)
                    intervals=[refs['brackets'][r]['nominal'] if target!='old' else [r,r] for r in ref]
                    interval_tp=len(interval_pairs(pred,intervals,3));checks+=1
                    rows.append({'clip_sha256':cid,'original_sha256':c['original_sha256'],'duration_s':c['duration_s'],
                      'primary_cohort':c['original_sha256'] not in bad,'clip_protocol_compliant':refs['protocol_compliant'],
                      'support':mode,'method':method,'reference':target,'prediction_count':len(pred),'predictions_s':pred,
                      'reference_count':len(ref),'references_s':ref,'metrics':metrics,'eligible_samples':item['eligible_samples'],
                      'count_capacity':min(len(pred),len(ref)),'interval_sensitivity_tp_at3':interval_tp})
        item=native[cid];assert item['references']==refs['old']
        for method,pred in [('extended_union',item['predictions']['extended_union']),('native_common_parent',item['parent_common_predictions'])]:
            for target in ('old','context_observed','context_all_sensitivity'):
                ref=refs[target];metrics={}
                for tol in (1,3,5):
                    pairs=scope['match_boundaries'](pred,ref,tol)
                    assert len(pairs)==cardinality(pred,[(r,r) for r in ref],tol);checks+=1
                    matched={b for a,b in pairs};short=refs['short'][target]
                    metrics[str(tol)]={**scope['counts_metric'](len(pairs),len(pred)-len(pairs),len(ref)-len(pairs)),
                      'pairs_s':pairs,'missed_s':[r for r in ref if r not in matched],
                      'short_reference_count':len(short),'short_missed':sum(r not in matched for r in short)}
                intervals=[refs['brackets'][r]['nominal'] if target!='old' else [r,r] for r in ref]
                interval_tp=len(interval_pairs(pred,intervals,3));checks+=1
                rows.append({'clip_sha256':cid,'original_sha256':c['original_sha256'],'duration_s':c['duration_s'],
                  'primary_cohort':c['original_sha256'] not in bad,'clip_protocol_compliant':refs['protocol_compliant'],
                  'support':'native_expansion' if method=='extended_union' else 'strict_common_parent18D',
                  'method':method,'reference':target,'prediction_count':len(pred),'predictions_s':pred,
                  'reference_count':len(ref),'references_s':ref,'metrics':metrics,'eligible_samples':item['eligible_samples'] if method=='extended_union' else None,
                  'count_capacity':min(len(pred),len(ref)),'interval_sensitivity_tp_at3':interval_tp})
        write(OUT/'reference_audit'/f'{cid}.json',refs)
    aggregate=[]
    for cohort in ('primary17','all20_quarantine_sensitivity'):
        groups=defaultdict(list)
        for row in rows:
            if cohort=='primary17' and not row['primary_cohort']:continue
            groups[(row['support'],row['method'],row['reference'])].append(row)
        for (support,method,target),rs in groups.items():
            duration=sum(x['duration_s'] for x in rs);n=sum(x['prediction_count'] for x in rs);ref=sum(x['reference_count'] for x in rs)
            metrics={}
            for tol in ('1','3','5'):
                tp,fp,fn=[sum(x['metrics'][tol][k] for x in rs) for k in ('tp','fp','fn')]
                short=sum(x['metrics'][tol]['short_reference_count'] for x in rs);miss=sum(x['metrics'][tol]['short_missed'] for x in rs)
                metrics[tol]={**scope['counts_metric'](tp,fp,fn),'short_reference_count':short,'short_missed':miss,
                  'short_omission_rate':miss/short if short else None,'unmatched_predictions_per_retained_minute':fp/(duration/60)}
            aggregate.append({'cohort':cohort,'support':support,'method':method,'reference':target,
              'originals':len({r['original_sha256'] for r in rs}),'clips':len(rs),'duration_s':duration,
              'prediction_count':n,'reference_count':ref,'predictions_per_retained_minute':n/(duration/60),
              'count_capacity_recall_ceiling':sum(x['count_capacity'] for x in rs)/ref if ref else None,
              'interval_sensitivity_recall_at3':sum(x['interval_sensitivity_tp_at3'] for x in rs)/ref if ref else None,
              'metrics':metrics})
    write(OUT/'results.json',{'at':now(),'protocol_sha256':sha(OUT/'protocol.json'),'aggregate':aggregate,'per_clip':rows,
      'independent_maximum_matching_checks':checks,'historical_old_point_metrics_reproduced':True,
      'new_model_calls':0,'training':False,'threshold_fits':0,'human_reviewed':False,'promotion_allowed':False,
      'metric_wall_s':time.perf_counter()-started})
    print(json.dumps({'groups':len(aggregate),'clip_rows':len(rows),'checks':checks,'wall_s':time.perf_counter()-started}))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['freeze','run'])
    args=parser.parse_args();freeze() if args.action=='freeze' else run()
