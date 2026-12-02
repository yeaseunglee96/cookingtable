
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Independent scores, budgets, reference diagnostics and tracker synthetic checks."""
import bisect
import hashlib
import json
import math
from urllib.parse import unquote

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

import compare_pan_full as exp
import compare_hs_v as base
from check_hs_v import rank_independent, allocate_independent


def independent_scores(old,rows):
    result={}
    for roi in ['center','full']:
        h=np.array(rank_independent([r[f'{roi}_hs'] for r in old]))
        v=np.array(rank_independent([r[f'{roi}_v'] for r in old]))
        result[f'{roi}_hs']=h;result[f'{roi}_v']=v;result[f'{roi}_hsv']=(h+v)/2
    valid=[i for i,r in enumerate(rows) if r['tracked_pair_valid']]
    fixed=(np.array(rank_independent([r['fixed_hs'] for r in rows]))+np.array(rank_independent([r['fixed_v'] for r in rows])))/2
    tracked=result['full_hsv'].copy()
    if len(valid)>1:
        hs=rank_independent([rows[i]['tracked_hs'] for i in valid]);v=rank_independent([rows[i]['tracked_v'] for i in valid])
        for i,h,s in zip(valid,hs,v):tracked[i]=(h+s)/2
    elif len(valid)==1:tracked[valid[0]]=0
    result.update(fixed_hsv=fixed,tracked_hsv=tracked)
    for name,score in [('fixed',fixed),('tracked',tracked)]:
        result[f'full_{name}_mean']=(score+result['full_hsv'])/2
        result[f'full_{name}_max']=np.maximum(score,result['full_hsv'])
    result['uniform']=np.zeros(len(old));return result


def synthetic():
    count=0
    center=np.array([145,90]);axes=np.array([64,40]);angle=-10
    mask=exp.ellipse_mask((180,320),center,axes,angle)
    expected=math.pi*64*40*.78**2
    assert abs((mask>0).sum()-expected)/expected<.02;count+=1
    # A textured rim translates, while unrelated content changes inside the pan.
    seed=(center.tolist(),axes.tolist(),angle);tracker=exp.PanTracker(seed)
    states=[]
    for j in range(12):
        dx=j*.7;dy=j*.2
        image=np.full((180,320,3),30,np.uint8)
        c=(int(center[0]+dx),int(center[1]+dy))
        cv2.ellipse(image,c,tuple(axes),angle,0,360,(210,210,210),2)
        for theta in np.linspace(0,2*np.pi,24,endpoint=False):
            a=math.radians(angle)
            x=c[0]+axes[0]*math.cos(theta)*math.cos(a)-axes[1]*math.sin(theta)*math.sin(a)
            y=c[1]+axes[0]*math.cos(theta)*math.sin(a)+axes[1]*math.sin(theta)*math.cos(a)
            cv2.rectangle(image,(round(x)-1,round(y)-1),(round(x)+1,round(y)+1),(80,130,240),-1)
        cv2.circle(image,c,12,(j*17,200-j*10,100),-1)
        state=tracker.update(image,j*.1,realign=j%5==0);states.append(state)
        assert np.linalg.norm(np.array(state['center'])-np.array(c))<9;count+=1
    assert states[-1]['tracking_valid'];count+=1
    black=np.zeros((180,320,3),np.uint8)
    for j in range(12,36):state=tracker.update(black,j*.1,realign=True)
    assert not state['tracking_valid'];count+=1
    # Invalid tracking must preserve whole-frame scores, including both pooling modes.
    old=[dict(center_hs=float(i%3),center_v=float(i),full_hs=float(i),full_v=float(i%4)) for i in range(8)]
    rows=[dict(fixed_hs=float(i),fixed_v=float(i%2),tracked_hs=float(7-i),tracked_v=float(i%3),tracked_pair_valid=False) for i in range(8)]
    scores=exp.compose_scores(old,rows)
    for key in ['tracked_hsv','full_tracked_mean','full_tracked_max']:
        assert np.array_equal(scores[key],scores['full_hsv']);count+=1
    for r in rows:r['tracked_pair_valid']=True
    scores=exp.compose_scores(old,rows);independent=independent_scores(old,rows)
    for key in scores:assert np.allclose(scores[key],independent[key],atol=1e-15);count+=1
    hsv=np.full((180,320,3),(0,255,128),np.uint8)
    h=exp.masked_histograms(hsv,mask)
    assert h['hs'].sum()==1 and h['v'].sum()==1;count+=1
    assert np.count_nonzero(h['hs'])==1 and np.count_nonzero(h['v'])==1;count+=1
    return count


def check():
    count=synthetic();summary=base.read(exp.OUT/'summary.json')
    assert summary['clip_count']==11 and summary['new_vlm_calls']==0
    assert not summary['independent_human_ground_truth']
    assert summary['full_important_event_miss_rate'] is None and summary['final_autolabel_accuracy'] is None
    assert summary['frozen_references']==base.references()
    assert base.read(exp.OUT/'protocol.json')['frozen_references']==summary['frozen_references']
    for path,digest in summary['input_hashes'].items():
        assert hashlib.sha256((exp.ROOT/path).read_bytes()).hexdigest()==digest,path
    replay={};max_error=0.;mask_checks=0
    for clip in summary['clips']:
        cid=clip['clip_id'];scan=base.read(exp.OUT/cid/'scan.json');old=base.read(exp.OLD/cid/'scan.json')
        rows=scan['signals'];states=scan['states']
        assert scan['source_sha256']==old['source_sha256'] and scan['source_small_frames_exact']
        assert len(rows)==len(old['signals']) and len(states)==old['sampled_frames']
        assert np.allclose([s['time_s'] for s in states],old['sample_times_s'])
        seed=exp.SEEDS[cid]
        for i,s in enumerate(states):
            assert np.all(np.isfinite(s['center']+s['axes']+[s['angle']]))
            assert np.linalg.norm(np.array(s['center'])-np.array(seed[0]))<=40+1e-5
            assert abs(s['angle']-seed[2])<=15+1e-5
            assert np.all(np.array(s['axes'])>=np.array(seed[1])*.8-1e-5)
            assert np.all(np.array(s['axes'])<=np.array(seed[1])*1.2+1e-5)
            if i%20==0:
                mask=exp.ellipse_mask((180,320),s['center'],s['axes'],s['angle'])
                assert np.count_nonzero(mask)==s['mask_area'];mask_checks+=1
        for i,r in enumerate(rows):
            assert all(r[k]==old['signals'][i][k] for k in ['time_s','left_s','right_s'])
            assert r['tracked_pair_valid']==(states[i]['tracking_valid'] and states[i+1]['tracking_valid'])
        with np.load(exp.OUT/cid/'histograms.npz') as arrays:
            for roi in ['fixed','tracked']:
                for f in ['hs','v']:
                    hist=arrays[f'{roi}_{f}'].astype(np.float64)
                    assert len(hist)==len(states) and np.all(hist>=0) and np.allclose(hist.sum(axis=1),1,atol=1e-6)
                    bc=np.sqrt(hist[:-1]*hist[1:]).sum(axis=1)/np.sqrt(hist[:-1].sum(axis=1)*hist[1:].sum(axis=1))
                    distances=np.sqrt(np.maximum(0,1-bc))
                    error=float(np.max(np.abs(distances-[r[f'{roi}_{f}'] for r in rows])))
                    max_error=max(max_error,error);assert error<5e-8
        score=exp.compose_scores(old['signals'],rows);independent=independent_scores(old['signals'],rows)
        for key in score:assert np.allclose(score[key],independent[key],atol=1e-15)
        replay[cid]=independent
    paths=list((exp.OUT/'plans').glob('*/*.json'));assert len(paths)==11*13*3
    plans=[];old_exact=0;allocations=0;diagnostics=0;event_count=0
    for path in paths:
        p=base.read(path);plans.append(p);cid=p['clip_id'];method=p['method'];ts=p['frame_plan_s']
        old=base.read(exp.OLD/cid/'scan.json')
        assert ts==sorted(set(ts)) and len(ts)==p['common_budget']==p['frame_count']
        assert set(np.arange(0,old['duration_s']-1e-8,10).tolist())<=set(ts)
        assert all(0<=t<old['duration_s'] and (t*2).is_integer() for t in ts)
        if method in exp.NEW_METHODS:
            independent,centers=allocate_independent(old['signals'],replay[cid][method],old['duration_s'],len(ts))
            assert independent==ts and centers==[c['time_s'] for c in p['candidates']];allocations+=1
        else:
            roi,name=('center','uniform') if method=='uniform' else method.split('_',1)
            name='hs_v' if name=='hsv' else name
            assert ts==base.read(exp.OLD/'plans'/cid/f'{roi}_{name}_{p["density_pm"]}pm_equal_frames.json')['frame_plan_s'];old_exact+=1
        for d in p['diagnostics']:
            lo,hi=d['interval_s'];i=bisect.bisect_right(ts,lo)-1;j=bisect.bisect_left(ts,hi)
            bracket=[ts[i],ts[j]] if i>=0 and j<len(ts) else None
            assert bracket==d['observation_bracket_s']
            width=bracket[1]-bracket[0] if bracket else None
            assert width==d['observation_width_s'] and (width is not None and width<=1+1e-8)==d['fine_observation']
            diagnostics+=1
        for e in p['events']:
            r=next(r for r in summary['frozen_references'] if r['id']==e['reference_id']+'_start')
            actual=sum(r['action_start_s'][0]<=t<=r['action_end_s'][1] for t in ts)
            assert actual==e['possible_action_frame_count'] and (actual==0)==e['no_action_sample'];event_count+=1
    for a in summary['aggregate']:
        rows=[p for p in plans if (p['clip_id']=='BG')==(a['cohort']=='bulgogi1') and all(p[k]==a[k] for k in ['density_pm','method'])]
        es=[e for p in rows for e in p['events']];ds=[d for p in rows for d in p['diagnostics']]
        assert a['frames']==sum(p['frame_count'] for p in rows)
        assert a['reference_boundaries']==len(ds) and a['fine_boundaries']==sum(d['fine_observation'] for d in ds)
        assert a['within_3s_boundaries']==sum(d['within_3s'] for d in ds)
        assert a['events']==len(es) and a['no_action_sample_events']==sum(e['no_action_sample'] for e in es)
    audit=base.read(exp.OUT/'selected_frame_audit.json');assert audit['new_vlm_calls']==0
    assert len(audit['frames'])==24
    for frame in audit['frames']:
        old=base.read(exp.OLD/frame['clip_id']/'scan.json')
        p=next(p for p in plans if p['clip_id']==frame['clip_id'] and p['method']==frame['method'] and p['density_pm']==3)
        assert frame['target_s'] in p['frame_plan_s']
        assert abs(frame['decoded_frame_time_s']-frame['target_s'])<=1/old['fps']+.01
        assert abs(frame['decoded_frame_time_s']-frame['decoded_frame_index']/old['fps'])<1e-8
    (exp.OUT/'check_result.json').write_text('{"status":"checking"}',encoding='utf-8')
    browser_checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height});errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto((exp.OUT/'report.html').as_uri())
            page.wait_for_function('document.getElementById("video").readyState>=1')
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            assert page.locator('img').evaluate_all('(imgs)=>imgs.every(i=>i.complete&&i.naturalWidth>0)')
            for href in page.locator('a').evaluate_all('(a)=>a.map(i=>i.getAttribute("href"))'):
                if not href.startswith(('https:','#')):assert (exp.OUT/unquote(href)).exists(),href
            page.screenshot(path=str(exp.OUT/f'qa_top_{width}.png'))
            page.screenshot(path=str(exp.OUT/f'qa_full_{width}.png'),full_page=True)
            for value in ['1','2']:
                page.select_option('#event',value)
                page.wait_for_function('document.getElementById("video").readyState>=1 && document.getElementById("video").currentTime>0')
                page.wait_for_function('document.getElementById("overlay").complete && document.getElementById("overlay").naturalWidth>0')
                assert 'FC0' in page.locator('#evidence').inner_text()
            assert not errors
            browser_checks.append(dict(width=width,height=height,overflow=False,images_loaded=True,event_playback=True,errors=[]))
            page.close()
        browser.close()
    result=dict(status='passed',checked_plans=len(plans),new_allocator_replays=allocations,old_plans_exact=old_exact,
                checked_diagnostics=diagnostics,checked_event_samples=event_count,synthetic_checks=count,
                decoded_audit_frames=24,
                geometry_mask_checks=mask_checks,histogram_distance_max_error=max_error,
                input_hashes_current=True,same_frame_budgets=True,source_small_frames_exact=True,
                browser_checks=browser_checks,new_vlm_calls=0,
                not_validated='human tracker IoU, complete independent event recall, final autolabel accuracy, production generalization')
    base.save(exp.OUT/'check_result.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':check()
