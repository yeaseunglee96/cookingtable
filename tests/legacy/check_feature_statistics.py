
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Check descriptive statistics, exact frame plans, artifacts and browser layouts."""
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote

import numpy as np
from scipy.stats import spearmanr
from playwright.sync_api import sync_playwright
from analyze_feature_statistics import OUT, ROOT, INPUT, FEATURES, bracket_covered
from fixed_camera_pilot import frame_plan

def read(path): return rebase(json.loads(path.read_text(encoding='utf-8')))

def check():
    summary=read(OUT/'summary.json')
    assert summary['clip_count']==10 and summary['vlm_calls']==0
    assert not summary['human_ground_truth_available']
    assert summary['probability_important_given_features'] is None
    assert summary['probability_missed_given_unselected'] is None
    for path,digest in summary['input_hashes'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
    matrices=[]
    plans=list((OUT/'plans').glob('*/*.json'))
    assert len(plans)==10*9*3
    for clip in summary['clips']:
        values=np.array([[r[f] for f in FEATURES] for r in read(INPUT/clip['clip_id']/'signals.json')])
        matrix=spearmanr(values,axis=0).statistic
        assert np.allclose(matrix,clip['spearman_matrix'])
        matrices.append(matrix)
    assert np.allclose(np.mean(matrices,axis=0),summary['macro_correlation_matrix'])
    for path in plans:
        plan=read(path)
        clip=next(c for c in summary['clips'] if c['clip_id']==plan['clip_id'])
        assert plan['candidate_count']<=plan['requested_k']
        if plan['fair_topk_budget']: assert plan['candidate_count']==plan['requested_k']
        times=[c['time_s'] for c in plan['candidates']]
        assert all(b-a>=6-1e-9 for a,b in zip(times,times[1:]))
        assert plan['frame_plan_s']==frame_plan(plan['candidates'],clip['duration_s'])
        assert plan['planned_frames']==len(set(plan['frame_plan_s']))
    for aggregate in summary['aggregate']:
        selected=[read(p) for p in plans if p.name==f'{aggregate["method"]}_{aggregate["density_pm"]}pm.json']
        assert aggregate['planned_frames']==sum(p['planned_frames'] for p in selected)
        assert aggregate['candidate_count']==sum(p['candidate_count'] for p in selected)
    singles={r['method']:r['planned_frames'] for r in summary['aggregate'] if r['density_pm']==3 and r['method'] in FEATURES}
    assert singles=={'gray_diff':977,'hsv_hist':962,'center_roi_hist':971}
    assert [r['planned_frames'] for r in summary['or_union_plans']]==[759,1554,2472]
    assert bracket_covered([{'time_s':22.5}],[22,23])
    assert not bracket_covered([{'time_s':25}],[22,23])
    assert not bracket_covered([{'time_s':20},{'time_s':26}],[21,25])
    assert bracket_covered([{'time_s':21},{'time_s':24}],[20,25])
    browsers=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height})
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto((OUT/'report.html').as_uri())
            page.screenshot(path=str(OUT/f'qa_{width}.png'),full_page=True)
            page.screenshot(path=str(OUT/f'qa_top_{width}.png'))
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            assert page.locator('img').evaluate_all('(images)=>images.every(i=>i.complete && i.naturalWidth>0)')
            links=page.locator('a').evaluate_all('(as)=>as.map(a=>a.getAttribute("href"))')
            for link in links:
                if not link.startswith(('https://','#')):assert (OUT/unquote(link)).exists(),link
            assert not errors
            browsers.append({'width':width,'height':height,'horizontal_overflow':False,'images_loaded':True,'page_errors':[]})
            page.close()
        browser.close()
    result={'status':'passed','checked_plans':len(plans),'original_single_plans_exact':True,
            'input_hashes_current':True,'correlations_independently_recomputed':True,'bracket_edge_cases':4,
            'browser_checks':browsers,'does_not_validate':'label quality, importance probability, actual API costs or independent human ground truth'}
    (OUT/'check_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':check()
