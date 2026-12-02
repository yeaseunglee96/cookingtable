
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Recompute histogram distances, ranks and sampling diagnostics; exercise HTML."""
import bisect
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import unquote

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from compare_hs_v import ROOT, OUT, METHODS, PROTOCOL, budget_plan, histograms, feature_scores


def read(path):
    return rebase(json.loads(path.read_text(encoding='utf-8')))


def rank_independent(values):
    ordered = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.]*len(values)
    lo = 0
    while lo < len(ordered):
        hi = lo+1
        while hi < len(ordered) and values[ordered[hi]] == values[ordered[lo]]:
            hi += 1
        average = (lo+hi-1)/2/(len(values)-1)
        for i in ordered[lo:hi]:
            ranks[i] = average
        lo = hi
    return ranks


def allocate_independent(signals, scores, duration, budget):
    count = math.ceil((duration-1e-8)*2)
    selected = set(range(0,count,20))
    centers=[]
    ordering = sorted(range(len(signals)),key=lambda i:(-scores[i],signals[i]['time_s']))
    for i in ordering:
        t=signals[i]['time_s']
        if any(abs(t-c)<6 for c in centers):
            continue
        start=max(0, math.ceil((t-2)*2-1e-10))
        end=min(count-1, math.floor((t+2)*2+1e-10))
        missing=set(range(start,end+1))-selected
        if missing and len(selected)+len(missing)<=budget:
            selected.update(missing); centers.append(t)
    for i in ordering:
        for t in [signals[i]['left_s'],signals[i]['right_s']]:
            index=min(count-1,round(t*2))
            if len(selected)<budget:
                selected.add(index)
    return [i/2 for i in sorted(selected)],sorted(centers)


def synthetic_checks():
    checks=0
    base=np.full((16,16,3),(0,255,80),np.uint8)
    value=base.copy(); value[:,:,2]=160
    hue=base.copy(); hue[:,:,0]=60
    saturation=base.copy(); saturation[:,:,1]=50
    hs,v=histograms(base)
    for other,hs_changes,v_changes in [(base,False,False),(value,False,True),(hue,True,False),(saturation,True,False)]:
        oh,ov=histograms(other)
        assert (cv2.compareHist(hs,oh,cv2.HISTCMP_BHATTACHARYYA)>.5)==hs_changes
        assert (cv2.compareHist(v,ov,cv2.HISTCMP_BHATTACHARYYA)>.5)==v_changes
        checks+=2
    split=base.copy(); split[:8]=hue[:8]
    h1,v1=histograms(split);h2,v2=histograms(split[::-1].copy())
    assert np.array_equal(h1,h2) and np.array_equal(v1,v2); checks+=1
    rng=np.random.default_rng(413)
    hsv=np.dstack([rng.integers(0,180,(24,32)),rng.integers(0,256,(24,32)),rng.integers(0,256,(24,32))]).astype('uint8')
    h,v=histograms(hsv)
    nh=np.histogram2d(hsv[:,:,0].ravel(),hsv[:,:,1].ravel(),bins=[24,16],range=[[0,180],[0,256]])[0].ravel()
    nv=np.histogram(hsv[:,:,2],bins=16,range=(0,256))[0]
    assert np.allclose(h,nh/nh.sum()) and np.allclose(v,nv/nv.sum());checks+=1
    assert rank_independent([0,0,1,3])==[1/6,1/6,2/3,1];checks+=1
    signals=[dict(time_s=i/2+.25,left_s=i/2,right_s=i/2+.5) for i in range(119)]
    score=np.linspace(0,1,len(signals))
    for budget in [6,7,16,40,120]:
        result,cs,fill=budget_plan(signals,score,60,budget)
        independently,ics=allocate_independent(signals,score,60,budget)
        assert result==independently and [c['time_s'] for c in cs]==ics
        assert len(result)==budget and set(range(0,60,10))<=set(result);checks+=1
    for invalid in [5,121]:
        try:
            budget_plan(signals,score,60,invalid)
        except ValueError:
            checks+=1
        else:
            raise AssertionError('Invalid budget accepted')
    return checks


def check():
    synthetic=synthetic_checks()
    summary=read(OUT/'summary.json')
    assert summary['new_vlm_calls']==0 and summary['clip_count']==11
    assert summary['full_important_transition_miss_rate'] is None and summary['final_label_accuracy'] is None
    assert not summary['independent_human_ground_truth']
    for path,digest in summary['input_hashes'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    assert read(OUT/'protocol.json')['frozen_reference']==summary['frozen_references']
    recomputed={}
    max_distance_error=0.
    for clip in summary['clips']:
        cid=clip['clip_id'];scan=read(OUT/cid/'scan.json')
        signals=scan['signals']
        with np.load(OUT/cid/'histograms.npz') as arrays:
            assert arrays['times'].tolist()==scan['sample_times_s']
            for roi in PROTOCOL['rois']:
                for feature in ['hs','v']:
                    hist=arrays[f'{roi}_{feature}'].astype(np.float64)
                    assert np.all(hist>=0) and np.allclose(hist.sum(axis=1),1,atol=1e-6)
                    coefficient=np.sqrt(hist[:-1]*hist[1:]).sum(axis=1)/np.sqrt(hist[:-1].sum(axis=1)*hist[1:].sum(axis=1))
                    expected=np.sqrt(np.maximum(0,1-coefficient))
                    observed=np.array([s[f'{roi}_{feature}'] for s in signals])
                    error=float(np.max(np.abs(expected-observed)))
                    max_distance_error=max(error,max_distance_error)
                    assert error<5e-8,(cid,roi,feature,error)
                hs=rank_independent([s[f'{roi}_hs'] for s in signals])
                v=rank_independent([s[f'{roi}_v'] for s in signals])
                recomputed[cid,roi]={'hs':hs,'v':v,'hs_v':[(h+b)/2 for h,b in zip(hs,v)],'uniform':[0.]*len(hs)}
                for method,rank in feature_scores(signals,roi).items():
                    assert np.allclose(rank,recomputed[cid,roi][method],atol=1e-15)
        assert len(scan['sampled_small_bgr_hashes'])==clip['sampled_frames']
        if cid!='BG':
            assert scan['old_hs_max_abs_error']<1e-7
    paths=list((OUT/'plans').glob('*/*.json'))
    assert len(paths)==11*2*3*4*2
    plans=[]; diagnostics=0
    for path in paths:
        p=read(path); plans.append(p)
        scan=read(OUT/p['clip_id']/'scan.json');duration=scan['duration_s']; ts=p['frame_plan_s']
        assert ts==sorted(set(ts)) and p['frame_count']==len(ts)
        assert all(0<=t<duration and (t*2).is_integer() for t in ts)
        assert set(np.arange(0,duration-1e-8,10).tolist())<=set(ts)
        centers=[c['time_s'] for c in p['candidates']]
        if p['method']!='uniform':
            assert all(b-a>=6-1e-8 for a,b in zip(centers,centers[1:]))
        if p['policy']=='equal_frames':
            assert len(ts)==p['common_frame_budget']
            if p['method']!='uniform':
                independent,ic=allocate_independent(scan['signals'],recomputed[p['clip_id'],p['roi']][p['method']],duration,len(ts))
                assert ts==independent and centers==ic
        else:
            assert len(centers)==p['requested_k']
            if p['method']=='hs' and p['clip_id']!='BG':
                method='center_roi_hist' if p['roi']=='center' else 'hsv_hist'
                old=read(ROOT/'experiments/frame_sampling/fixed_camera_pilot'/p['clip_id']/f'{method}_{p["density_pm"]}pm_frames.json')
                assert ts==old
        for d in p['diagnostics']:
            lo,hi=d['interval_s'];left=bisect.bisect_right(ts,lo)-1;right=bisect.bisect_left(ts,hi)
            bracket=[ts[left],ts[right]] if left>=0 and right<len(ts) else None
            assert bracket==d['observation_bracket_s']
            width=bracket[1]-bracket[0] if bracket else None
            assert width==d['observation_width_s']
            assert (width is not None and width<=1+1e-8)==d['fine_observation']
            for limit in [3,5]:
                assert (width is not None and width<=limit+1e-8)==d[f'within_{limit}s']
            ref=next(r for r in summary['frozen_references'] if r['id']==d['reference_id'])
            if 'action_start_s' in ref:
                assert d['possible_action_frame_count']==sum(ref['action_start_s'][0]<=t<=ref['action_end_s'][1] for t in ts)
                assert d['certain_action_interior_frame_count']==sum(ref['action_start_s'][1]<t<ref['action_end_s'][0] for t in ts)
            diagnostics+=1
    for a in summary['aggregate']:
        rows=[p for p in plans if (p['clip_id']=='BG')==(a['cohort']=='bulgogi1') and all(p[k]==a[k] for k in ['roi','method','density_pm','policy'])]
        ds=[d for p in rows for d in p['diagnostics']]
        assert sum(p['frame_count'] for p in rows)==a['frames']
        assert len(ds)==a['references']
        assert sum(d['fine_observation'] for d in ds)==a['fine_count']
        assert sum(not d['fine_observation'] for d in ds)==a['nonfine_count']
        assert sum(d['within_3s'] for d in ds)==a['within_3s_count']
    # Place a preliminary result so the report's validation link exists during browser checks.
    result={'status':'checking','checked_plans':len(plans),'diagnostics':diagnostics}
    (OUT/'check_result.json').write_text(json.dumps(result),encoding='utf-8')
    browsers=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height});errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto((OUT/'report.html').as_uri())
            page.wait_for_function('document.getElementById("video").readyState>=1')
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            assert page.locator('img').evaluate_all('(a)=>a.every(i=>i.complete&&i.naturalWidth>0)')
            for link in page.locator('a').evaluate_all('(a)=>a.map(i=>i.getAttribute("href"))'):
                if not link.startswith(('https:','#')):
                    assert (OUT/unquote(link)).exists(),link
            page.screenshot(path=str(OUT/f'qa_top_{width}.png'))
            page.screenshot(path=str(OUT/f'qa_full_{width}.png'),full_page=True)
            for event in ['1','6','11']:
                page.select_option('#event',event)
                page.wait_for_function('document.getElementById("video").readyState>=1')
                page.wait_for_function('document.getElementById("video").currentTime>0')
                assert page.locator('#evidence').inner_text()
            assert not errors
            browsers.append(dict(width=width,height=height,overflow=False,images_loaded=True,video_event_selection=True,errors=[]))
            page.close()
        browser.close()
    result=dict(status='passed',checked_plans=len(plans),checked_diagnostics=diagnostics,
                synthetic_checks=synthetic,source_hashes_current=True,common_frame_counts_exact=True,
                old_hs_same_k_plans_exact=True,histogram_distance_max_error=max_distance_error,
                independent_rank_and_allocator_replay=True,browser_checks=browsers,new_vlm_calls=0,
                not_validated='independent human recall, semantic model accuracy, API costs, production generalization')
    (OUT/'check_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    check()
