"""Suppression-only pilot: frozen scores, thresholds, masks, frames and labels."""
import argparse
import ast
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
import time
import numpy as np
import benchmark20 as b

OUT=b.HERE/'runs/suppression20-v1'
PRIMARY=b.REPO.parent/'S15P31E109'

def functions():
    ns=b.helpers()
    requests=[(b.INPUTS['metric_helpers'],['peaks']),
              (b.AI100/'compare.py',['mask_for']),
              (b.AI100/'short_linear.py',['native_mask'])]
    ns['NS']=ns;ns['c']=SimpleNamespace(NS=ns)
    for path,names in requests:
        tree=ast.parse(path.read_text('utf-8-sig'))
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        assert {n.name for n in nodes}==set(names)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
    return ns

def frozen_binary(path,digest):
    """Resolve a pre-existing binary without modifying another worktree/cache."""
    for candidate in [b.REPO/path,PRIMARY/path]:
        if candidate.exists() and candidate.stat().st_size>150 and b.sha(candidate)==digest:return candidate
    raise FileNotFoundError(f'Expected existing binary {path} SHA{digest}; no download/inference fallback')

def prepare():
    assert not (OUT/'protocol.json').exists(),'Versioned frozen run; never overwrite'
    oldprotocol=b.read(b.OUT/'protocol.json')
    for x in oldprotocol['inputs'].values():assert b.sha(b.REPO/x['path'])==x['sha256']
    for paths in oldprotocol['selected_input_hashes'].values():
        for path,digest in paths.items():assert b.sha(b.REPO/path)==digest
    ns=functions();scores={};source_receipts=[]
    original=b.read(b.AI100/'runs/native_extension_union_v1/protocol.json')
    for reg in ('0.001','0.01'):
        entry=original['score_files'][reg];rel=(b.AI100/entry['path']).relative_to(b.REPO)
        path=frozen_binary(rel,entry['sha256']);scores[reg]=np.load(path,allow_pickle=False)
        source_receipts.append({'kind':'frozen18Dscore','lambda':reg,'path':str(rel),'sha256':entry['sha256'],'resolved_binary':str(path)})
    fm={x['id']:x for x in b.read(b.AI100/'runs/feature_verification_v1/feature_manifest.json')}
    cached={x['id']:x for x in b.read(b.INPUTS['predictions'])['strict']}
    parent={x['id']:x for x in b.read(b.AI100/'runs/linear_union_v1/predictions.json')}
    native={x['id']:x for x in b.read(b.INPUTS['native_predictions'])}
    guards={x['clip_sha256']:x for x in b.read(b.INPUTS['guard'])['clips']}
    arrays={};items=[]
    for c in b.clips():
        cid=c['clip_sha256'];entry=fm[cid];path=frozen_binary(Path(entry['path']),entry['sha256'])
        with np.load(path,allow_pickle=False) as z:
            times=z['timestamps_s'].copy();support=z['support_intervals_s'].copy();valid=z['difference_valid'].copy()
        project=b.read(b.REPO/c['project_path']);g=guards[cid]
        meta={'duration_s':c['duration_s'],'segments':project['segments'],
          'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s'],
          'boundary_times_s':[v['at_s'] for v in g['boundary_candidates']]}
        common=ns['mask_for'](times,support,valid,meta,True)
        full=ns['native_mask'](times,support,valid,meta)
        assert int(common.sum())==cached[cid]['eligible_samples']
        assert int(full.sum())==native[cid]['eligible_samples'] and np.all(~common|full)
        for key,value in [('times',times),('common',common),('native',full),('score_common',scores['0.01'][cid]),('score_native',scores['0.001'][cid])]:
            assert len(value)==len(times)
            arrays[cid+'__'+key]=value
        ref=b.read(b.OUT/'reference_audit'/f'{cid}.json')
        items.append({'id':cid,'original':c['original_sha256'],'duration_s':c['duration_s'],
          'references':ref,'base_mobile':cached[cid]['predictions']['mobile'],
          'original_parent':parent[cid]['predictions']['union'],
          'original_extended':native[cid]['predictions']['extended_union']})
        source_receipts.append({'kind':'feature_times_support_validity','id':cid,'path':entry['path'],
          'sha256':entry['sha256'],'resolved_binary':str(path),'embedding_recomputed':False})
    for score in scores.values():score.close()
    OUT.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(OUT/'score_inputs.npz',**arrays)
    b.write(OUT/'items.json',items);b.write(OUT/'input_receipts.json',source_receipts)
    paths=[Path(__file__),b.HERE/'benchmark20.py',b.OUT/'protocol.json',b.OUT/'results.json',
      b.INPUTS['metric_helpers'],b.INPUTS['model_helpers'],b.AI100/'compare.py',b.AI100/'short_linear.py',
      b.AI100/'linear_union.py',b.AI100/'native_extension_union.py',
      b.AI100/'runs/linear_union_v1/selection_freeze.json',
      b.AI100/'runs/native_extension_union_v1/selection_freeze.json',
      OUT/'score_inputs.npz',OUT/'items.json',OUT/'input_receipts.json']
    b.write(OUT/'protocol.json',{'at':b.now(),'jira':'S15P31E109-193',
      'input_sha256':{p.relative_to(b.REPO).as_posix():b.sha(p) for p in paths},
      'families':{'distance_only':'Keep original peak NMS3; vary only common-vs-Mobile and native-vs-parent union exclusion distance.',
                  'nms_and_distance':'Vary both18D peak NMS and both union exclusion distances. Mobile base predictions remain fixed.'},
      'distances_s':[3,2,1,0],'score_threshold':.65,'common_score_lambda':.01,'native_score_lambda':.001,
      'fixed':'Original35clips;same 1fps/timestamps,18D scores,model weights,Mobile base,common/native masks,old/new reference eligibility and±1/3/5s matching. No new frame/encoder/training/threshold-fit.',
      'zero_meaning':'0 removes minimum distance but retains score>=.65, original local-maximum test, native/common/unknown masks, no duplicate union times. Does not emit every frame.',
      'baseline_gate':'Both3s families must exactly reproduce original parent and extended predictions on all35clips before evaluating relaxed settings.',
      'non_nested':'Original score-ranked greedy NMS is recomputed; smaller distance can replace some old candidates. Preserve and report added/removed vs3s, no forced baseline union or unreported algorithm change.',
      'cohorts':'primary17 excludes entire3scope-deviation originals;all20 quarantined sensitivity separate. TRAIN/exposed development, not holdout or operational selection.',
      'reference':'Reuse previous fixed benchmark reference_audit, including observed-vs-all sensitivity and brief sampled-run definitions; AI100 unreviewed exception, no reviewed changes.',
      'cost':'Candidate counts/retained-minute and unmatched-per-minute are burden proxies; API bill/S3S4/B2C latency not measured. All computation is NumPy on saved scores.',
      'new_inferences':0,'new_training':0,'threshold_fits':0,'numpy_version':np.__version__,'promotion_allowed':False})
    print('PREPARED frozen selected score cache',b.sha(OUT/'protocol.json'))

def combine(item,arrays,ns,distance,family):
    cid=item['id'];times=arrays[cid+'__times'];common=arrays[cid+'__common'];native=arrays[cid+'__native']
    nms=3 if family=='distance_only' else distance
    common_peaks=ns['peaks'](times,arrays[cid+'__score_common'],common,.65,nms)
    base=item['base_mobile']
    add_common=[p for p in common_peaks if all(abs(p-v)>distance for v in base)]
    parent=sorted(base+add_common)
    peaks=ns['peaks'](times,arrays[cid+'__score_native'],native,.65,nms)
    add_native=[p for p in peaks if native[np.searchsorted(times,p)] and not common[np.searchsorted(times,p)]
                and all(abs(p-v)>distance for v in parent)]
    pred=sorted(parent+add_native)
    assert len(pred)==len(set(pred)) and set(base)<=set(pred)
    if distance==3:assert parent==item['original_parent'] and pred==item['original_extended']
    return pred,{'parent':parent,'added_common':add_common,'added_native':add_native,
      'added_vs3':sorted(set(pred)-set(item['original_extended'])),
      'removed_vs3':sorted(set(item['original_extended'])-set(pred))}

def evaluate():
    start=time.perf_counter();protocol=b.read(OUT/'protocol.json')
    for path,digest in protocol['input_sha256'].items():assert b.sha(b.REPO/path)==digest
    ns=functions();items=b.read(OUT/'items.json')
    bad={x['original_sha256'] for x in b.read(b.INPUTS['pilot_summary'])['originals'] if x['protocol_deviation_clips']}
    assert len(bad)==3 and len(items)==35
    rows=[];checks=0
    with np.load(OUT/'score_inputs.npz',allow_pickle=False) as arrays:
        for family in protocol['families']:
            # Reproduction gate precedes the relaxed evaluations, not just reporting.
            for item in items:combine(item,arrays,ns,3,family)
        for family in protocol['families']:
            for gap in protocol['distances_s']:
                for item in items:
                    pred,provenance=combine(item,arrays,ns,gap,family)
                    for target in ('old','context_observed','context_all_sensitivity'):
                        refs=item['references'][target];metrics={}
                        for tol in (1,3,5):
                            pairs=ns['match_boundaries'](pred,refs,tol)
                            assert len(pairs)==b.cardinality(pred,[(r,r) for r in refs],tol);checks+=1
                            matched={r for p,r in pairs};short=item['references']['short'][target]
                            metrics[str(tol)]={**ns['counts_metric'](len(pairs),len(pred)-len(pairs),len(refs)-len(pairs)),
                              'pairs_s':pairs,'missed_s':[r for r in refs if r not in matched],
                              'short_reference_count':len(short),'short_missed':sum(r not in matched for r in short)}
                        rows.append({'family':family,'distance_s':gap,'id':item['id'],'original':item['original'],
                          'primary':item['original'] not in bad,'duration_s':item['duration_s'],'reference':target,
                          'predictions_s':pred,'prediction_count':len(pred),'reference_count':len(refs),
                          'count_capacity':min(len(pred),len(refs)),'candidate_provenance':provenance,'metrics':metrics})
    aggregates=[]
    for cohort in ('primary17','all20_quarantine_sensitivity'):
        groups=defaultdict(list)
        for row in rows:
            if cohort=='primary17' and not row['primary']:continue
            groups[(row['family'],row['distance_s'],row['reference'])].append(row)
        for (family,gap,target),rs in groups.items():
            duration=sum(r['duration_s'] for r in rs);pred=sum(r['prediction_count'] for r in rs);refs=sum(r['reference_count'] for r in rs)
            metrics={}
            for tol in ('1','3','5'):
                counts=[sum(r['metrics'][tol][k] for r in rs) for k in ('tp','fp','fn')]
                short=sum(r['metrics'][tol]['short_reference_count'] for r in rs);miss=sum(r['metrics'][tol]['short_missed'] for r in rs)
                metrics[tol]={**ns['counts_metric'](*counts),'short_reference_count':short,'short_missed':miss,
                  'short_omission_rate':miss/short if short else None,'unmatched_per_retained_minute':counts[1]/(duration/60)}
            aggregates.append({'cohort':cohort,'family':family,'distance_s':gap,'reference':target,
              'originals':len({r['original'] for r in rs}),'clips':len(rs),'duration_s':duration,
              'prediction_count':pred,'reference_count':refs,'outputs_per_retained_minute':pred/(duration/60),
              'added_vs3':sum(len(r['candidate_provenance']['added_vs3']) for r in rs),
              'removed_vs3':sum(len(r['candidate_provenance']['removed_vs3']) for r in rs),
              'count_capacity_recall_ceiling':sum(r['count_capacity'] for r in rs)/refs if refs else None,'metrics':metrics})
    b.write(OUT/'results.json',{'at':b.now(),'protocol_sha256':b.sha(OUT/'protocol.json'),
      'aggregate':aggregates,'per_clip':rows,'independent_maximum_matching_checks':checks,
      'original3s_reproduced_clips':35,'baseline_reproduction_families':2,
      'new_inferences':0,'new_training':0,'threshold_fits':0,'promotion_allowed':False,
      'score_processing_wall_s':time.perf_counter()-start})
    print('COMPLETED',len(aggregates),'groups;',checks,'independent matching checks')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','run']);a=p.parse_args()
    prepare() if a.action=='prepare' else evaluate()
