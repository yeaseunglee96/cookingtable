
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Independent replay of fixed-budget selectors and median histogram scores."""
import bisect
import hashlib
import inspect
import json
import math
from urllib.parse import unquote

import numpy as np
from playwright.sync_api import sync_playwright

import fc06_budget_diagnosis as exp
import compare_hs_v as base
import compare_pan_full as pan
from check_hs_v import rank_independent


def independent_global(signals,score,duration,budget,gap):
    grid=[i/2 for i in range(math.ceil((duration-1e-8)*2))]
    selected={i for i in range(len(grid)) if i%20==0};centers=[];trace=[]
    order=sorted(range(len(signals)),key=lambda i:(-score[i],signals[i]['time_s']))
    for priority,i in enumerate(order,1):
        t=signals[i]['time_s'];lo=bisect.bisect_left(grid,t-2);hi=bisect.bisect_right(grid,t+2)
        window=set(range(lo,hi));missing=window-selected;blockers=[c for c in centers if abs(t-c)<gap]
        reason='gap' if blockers else 'covered' if not missing else 'budget' if len(selected)+len(missing)>budget else 'accepted'
        trace.append(dict(priority=priority,time_s=t,score=float(score[i]),reason=reason,used_before=len(selected),
                          marginal_frames=len(missing),blocking_centers_s=blockers))
        if reason=='accepted':selected.update(window);centers.append(t)
    for i in order:
        for t in [signals[i]['left_s'],signals[i]['right_s']]:
            j=min(len(grid)-1,round(t*2))
            if len(selected)<budget:selected.add(j)
    assert len(selected)==budget
    return [grid[i] for i in sorted(selected)],sorted(centers),trace


def independent_balanced(signals,score,duration,budget,size):
    grid=[i/2 for i in range(math.ceil((duration-1e-8)*2))]
    selected={i for i in range(len(grid)) if i%20==0};n=math.ceil(duration/size)
    pools=[[i for i,t in enumerate(grid) if b*size<=t<min(duration,(b+1)*size) and i not in selected] for b in range(n)]
    quotas=[0]*n;remaining=budget-len(selected);level=0
    while remaining:
        for b in range(n):
            if remaining and len(pools[b])>level:quotas[b]+=1;remaining-=1
        level+=1
    centers=[]
    for b in range(n):
        low,high=b*size,min(duration,(b+1)*size);spent=0
        order=sorted((i for i,r in enumerate(signals) if low<=r['time_s']<high),key=lambda i:(-score[i],signals[i]['time_s']))
        for i in order:
            t=signals[i]['time_s']
            if any(abs(t-c)<6 for c in centers):continue
            indices=set(range(bisect.bisect_left(grid,max(t-2,low)),min(bisect.bisect_right(grid,t+2),bisect.bisect_left(grid,high))))
            missing=indices-selected
            if missing and spent+len(missing)<=quotas[b]:
                selected.update(missing);spent+=len(missing);centers.append(t)
        for i in order:
            for t in [signals[i]['left_s'],signals[i]['right_s']]:
                index=min(len(grid)-1,round(t*2))
                if low<=grid[index]<high and spent<quotas[b] and index not in selected:
                    selected.add(index);spent+=1
        for index,t in enumerate(grid):
            if low<=t<high and spent<quotas[b] and index not in selected:
                selected.add(index);spent+=1
        assert spent==quotas[b]
    return [grid[i] for i in sorted(selected)],sorted(centers),quotas


def independent_even(duration,budget):
    grid=[i/2 for i in range(math.ceil((duration-1e-8)*2))];chosen={i for i in range(len(grid)) if i%20==0}
    spare=[i for i in range(len(grid)) if i not in chosen];need=budget-len(chosen)
    if need==1:chosen.add(spare[0])
    elif need>1:
        for j in range(need):chosen.add(spare[round(j*(len(spare)-1)/(need-1))])
    return [grid[i] for i in sorted(chosen)]


def independent_partial(signals,score,duration,budget):
    grid=[i/2 for i in range(math.ceil((duration-1e-8)*2))]
    selected={i for i in range(len(grid)) if i%20==0};centers=[]
    order=sorted(range(len(signals)),key=lambda i:(-score[i],signals[i]['time_s']))
    for i in order:
        if len(selected)==budget:break
        t=signals[i]['time_s']
        if any(abs(t-c)<6 for c in centers):continue
        missing=set(range(bisect.bisect_left(grid,t-2),bisect.bisect_right(grid,t+2)))-selected
        if not missing:continue
        take=sorted(missing,key=lambda j:(abs(grid[j]-t),-grid[j]))[:budget-len(selected)]
        selected.update(take);centers.append(t)
    for i in order:
        for t in [signals[i]['left_s'],signals[i]['right_s']]:
            j=min(len(grid)-1,round(t*2))
            if len(selected)<budget:selected.add(j)
    return [grid[i] for i in sorted(selected)],sorted(centers)


def independent_persistent(cid):
    old=base.read(base.OUT/cid/'scan.json');tracked=base.read(pan.OUT/cid/'scan.json')
    n=len(old['signals']);raw={};valid=[]
    for i in range(n):valid.append(i>=3 and i+5<=n+1 and all(s['tracking_valid'] for s in tracked['states'][i-3:i+5]))
    with np.load(base.OUT/cid/'histograms.npz') as full,np.load(pan.OUT/cid/'histograms.npz') as roi:
        for name,arrays in [('full',full),('tracked',roi)]:
            for f in ['hs','v']:
                hist=arrays[f'{name}_{f}'];values=[]
                for i in range(n):
                    if not (i>=3 and i+5<=len(hist)):
                        values.append(old['signals'][i][f'full_{f}']);continue
                    pair=[]
                    for start,end in [(i-3,i+1),(i+1,i+5)]:
                        reference=np.median(hist[start:end],axis=0)
                        if float(reference.sum())<=1e-12:reference=np.mean(hist[start:end],axis=0)
                        reference=(reference/max(float(reference.sum()),1e-12)).astype(np.float64)
                        pair.append(reference)
                    a,b=pair;bc=np.sqrt(a*b).sum()/math.sqrt(a.sum()*b.sum())
                    values.append(math.sqrt(max(0,1-bc)))
                raw[f'{name}_{f}']=np.array(values)
    full_rank=(np.array(rank_independent(raw['full_hs']))+np.array(rank_independent(raw['full_v'])))/2
    roi_rank=full_rank.copy();indices=[i for i,ok in enumerate(valid) if ok]
    if len(indices)>1:
        h=rank_independent([raw['tracked_hs'][i] for i in indices]);v=rank_independent([raw['tracked_v'][i] for i in indices])
        for i,a,b in zip(indices,h,v):roi_rank[i]=(a+b)/2
    elif len(indices)==1:roi_rank[indices[0]]=0
    return dict(persistent_mean=(full_rank+roi_rank)/2,persistent_max=np.maximum(full_rank,roi_rank)),raw,valid


def synthetic():
    checks=0
    for duration in [2.2,19.9,20,21.1,61]:
        grid=np.arange(0,duration-1e-8,.5)
        signals=[dict(time_s=(a+b)/2,left_s=float(a),right_s=float(b)) for a,b in zip(grid[:-1],grid[1:])]
        scores=np.array([i%7 for i in range(len(signals))],float)
        guards=math.ceil(duration/10)
        for budget in sorted(set([guards,min(len(grid),guards+5),len(grid)])):
            for gap in [0,6]:
                p=exp.trace_allocator(signals,scores,duration,budget,gap)
                independent,centers,trace=independent_global(signals,scores,duration,budget,gap)
                assert p['times_s']==independent and [c['time_s'] for c in p['candidates']]==centers;checks+=1
            for bins in [10,20,30]:
                p=exp.balanced_allocator(signals,scores,duration,budget,bins)
                times,centers,quota=independent_balanced(signals,scores,duration,budget,bins)
                assert p['times_s']==times and [c['time_s'] for c in p['candidates']]==centers
                assert [b['spent'] for b in p['bins']]==quota;checks+=1
            assert exp.even_allocator(duration,budget)['times_s']==independent_even(duration,budget);checks+=1
            independent,centers=independent_partial(signals,scores,duration,budget)
            p=exp.partial_allocator(signals,scores,duration,budget)
            assert p['times_s']==independent and [c['time_s'] for c in p['candidates']]==centers;checks+=1
    sparse=np.eye(4,dtype=np.float32);r=exp.median_reference(sparse)
    assert np.array_equal(r,np.full(4,.25,np.float32));checks+=1
    constant=np.tile([.5,.5,0,0],(4,1)).astype('float32')
    assert np.array_equal(exp.median_reference(constant),constant[0]);checks+=1
    for fn in [exp.trace_allocator,exp.balanced_allocator,exp.even_allocator,exp.partial_allocator]:
        assert 'FC06' not in inspect.getsource(fn)
        assert not {'reference','event','label'}&set(inspect.signature(fn).parameters);checks+=1
    return checks


def check():
    synthetic_count=synthetic();summary=base.read(exp.OUT/'summary.json')
    assert summary['new_vlm_calls']==0 and summary['final_label_accuracy'] is None
    assert summary['full_important_transition_miss_rate'] is None
    assert 'known_failure' in summary['status'] and summary['frozen_references']==base.references()
    for path,digest in summary['input_hashes'].items():assert base.digest(exp.ROOT/path)==digest,path
    scores={};error=0.
    for v in base.videos():
        cid=v['clip_id'];scores[cid]=pan.scores_for(cid)
        expected,raw,valid=independent_persistent(cid);observed,derived=exp.persistent_scores(cid)
        saved=base.read(exp.OUT/cid/'persistent_signals.json');assert saved==derived
        assert saved['tracked_window_valid']==valid
        for feature in raw:
            e=float(np.max(np.abs(raw[feature]-saved['raw_distances'][feature])));error=max(error,e);assert e<5e-8
        for key in expected:
            # Independent arithmetic may reorder numerically indistinguishable zero-distance ties.
            assert np.allclose(expected[key],observed[key],atol=1/(len(valid)-1)+1e-8)
            scores[cid][key]=observed[key]
    paths=list((exp.OUT/'plans').glob('*/*.json'));assert len(paths)==11*len(exp.VARIANTS)
    plans=[];checked_traces=0;boundary_checks=0
    for path in paths:
        p=base.read(path);plans.append(p);cid=p['clip_id'];variant=p['variant']
        feature,policy,_=exp.VARIANTS[variant];old=base.read(base.OUT/cid/'scan.json');ts=p['frame_plan_s']
        budget=base.read(pan.OUT/'plans'/cid/'full_tracked_mean_3pm.json')['frame_count']
        assert len(ts)==len(set(ts))==budget==p['common_budget']==p['frame_count']
        assert ts==sorted(ts) and all(0<=t<old['duration_s'] and (t*2).is_integer() for t in ts)
        assert set(np.arange(0,old['duration_s']-1e-8,10).tolist())<=set(ts)
        if policy=='old':assert ts==base.read(pan.OUT/'plans'/cid/f'{feature}_3pm.json')['frame_plan_s']
        elif policy.startswith('quota'):
            independent,centers,quotas=independent_balanced(old['signals'],scores[cid][feature],old['duration_s'],budget,int(policy[5:]))
            assert independent==ts and centers==[c['time_s'] for c in p['candidates']]
            assert quotas==[b['spent'] for b in p['bins']]
        elif policy=='even':assert ts==independent_even(old['duration_s'],budget)
        elif policy=='partial':
            independent,centers=independent_partial(old['signals'],scores[cid][feature],old['duration_s'],budget)
            assert independent==ts and centers==[c['time_s'] for c in p['candidates']]
        else:
            independent,centers,traces=independent_global(old['signals'],scores[cid][feature],old['duration_s'],budget,0 if policy=='gap0' else 6)
            assert independent==ts and centers==[c['time_s'] for c in p['candidates']]
            if cid=='FC06':
                observed=base.read(exp.OUT/cid/f'{variant}_trace.json')
                for a,b in zip(observed,traces):
                    assert all(a[k]==b[k] for k in b);checked_traces+=1
        baseline=base.read(pan.OUT/'plans'/cid/'full_tracked_mean_3pm.json')['frame_plan_s']
        assert sorted(set(ts)-set(baseline))==p['gained_frame_times_s']
        assert sorted(set(baseline)-set(ts))==p['lost_frame_times_s']
        assert len(p['gained_frame_times_s'])==len(p['lost_frame_times_s'])
        for d in p['diagnostics']:
            lo,hi=d['interval_s'];i=bisect.bisect_right(ts,lo)-1;j=bisect.bisect_left(ts,hi)
            bracket=[ts[i],ts[j]] if i>=0 and j<len(ts) else None
            assert bracket==d['observation_bracket_s']
            width=bracket[1]-bracket[0] if bracket else None
            assert width==d['observation_width_s'] and (width is not None and width<=1+1e-8)==d['fine_observation']
            boundary_checks+=1
    for a in summary['aggregate']:
        rows=[p for p in plans if (p['clip_id']=='BG')==(a['cohort']=='bulgogi1') and p['variant']==a['variant']]
        ds=[d for p in rows for d in p['diagnostics']];events=[d for d in ds if d['reference_id'].endswith('_start')]
        assert a['frames']==sum(p['frame_count'] for p in rows)
        assert a['fine_boundaries']==sum(d['fine_observation'] for d in ds)
        assert a['no_action_sample_events']==sum(d['possible_action_frame_count']==0 for d in events)
    for audit in summary['fc06_diagnosis']:
        score=pan.scores_for('FC06')[audit['method']];old=base.read(base.OUT/'FC06/scan.json')
        independent,centers,traces=independent_global(old['signals'],score,old['duration_s'],114,6)
        observed=base.read(exp.OUT/'FC06'/f'baseline_{audit["method"]}_trace.json')
        for a,b in zip(observed,traces):assert all(a[k]==b[k] for k in b);checked_traces+=1
    mean=next(a for a in summary['fc06_diagnosis'] if a['method']=='full_tracked_mean')
    event=next(r for r in mean['local'] if r['time_s']==22.75)
    assert event['priority']==194 and event['reason']=='budget' and event['used_before']==114
    assert not event['blocking_centers_s']
    recovered=next(a for a in summary['fc06_comparison'] if a['variant']=='persist_quota20')
    assert recovered['selected_action_times_s']==[22,22.5,23,23.5]
    assert recovered['boundary_widths_s']==[1,7] and recovered['gained_frames']==recovered['lost_frames']==68
    audit=base.read(exp.OUT/'audit_frames.json');assert audit['new_vlm_calls']==0 and len(audit['frames'])==21
    for f in audit['frames']:
        p=next(p for p in plans if p['clip_id']=='FC06' and p['variant']==f['variant'])
        assert f['target_s'] in p['frame_plan_s']
        assert abs(f['decoded_frame_index']/30-f['target_s'])<=1/30+.01
    base.save(exp.OUT/'check_result.json',dict(status='checking'))
    browser_checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height});errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto((exp.OUT/'report.html').as_uri())
            page.wait_for_function('document.getElementById("video").readyState>=1 && document.getElementById("video").currentTime>0')
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            assert page.locator('img').evaluate_all('(imgs)=>imgs.every(i=>i.complete&&i.naturalWidth>0)')
            assert '__' not in page.locator('body').inner_text()
            for link in page.locator('a').evaluate_all('(a)=>a.map(i=>i.getAttribute("href"))'):
                if not link.startswith(('https:','#')):assert (exp.OUT/unquote(link)).exists(),link
            page.screenshot(path=str(exp.OUT/f'qa_top_{width}.png'))
            page.screenshot(path=str(exp.OUT/f'qa_full_{width}.png'),full_page=True)
            assert not errors
            browser_checks.append(dict(width=width,height=height,overflow=False,images_loaded=True,video_seek=True,errors=[]))
            page.close()
        browser.close()
    result=dict(status='passed',checked_plans=len(plans),trace_decisions_replayed=checked_traces,
                boundary_checks=boundary_checks,synthetic_checks=synthetic_count,source_hashes_current=True,
                same_frame_budgets=True,persistent_distance_max_abs_error=error,decoded_audit_frames=21,
                browsers=browser_checks,new_vlm_calls=0,
                not_validated='blind event recall, semantic recognition, complete missed events or safe-skip probability')
    base.save(exp.OUT/'check_result.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':check()
