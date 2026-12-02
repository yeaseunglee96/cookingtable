
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Validate complete timing records, signal accounting, and rendered report."""
import hashlib
import math
import statistics

import numpy as np
from playwright.sync_api import sync_playwright

from benchmark_preprocessing import OUT, MANIFEST, SIGNALS, VARIANTS, read, save


def check():
    summary=read(OUT/'summary.json')
    runs=read(OUT/'runs.json')
    repeats=summary['protocol']['repeats']
    ids=[c['clip_id'] for c in summary['clips']]
    expected={(cid,variant,r) for cid in ids for variant in VARIANTS for r in range(1,repeats+1)}
    assert len(runs)==len(expected)
    assert {(r['clip_id'],r['variant'],r['run']) for r in runs}==expected
    assert all(r['elapsed_s']>0 and r['features_s']>=0 and r['read_wait_s']>=0 for r in runs)
    for a in summary['aggregate']:
        totals=[sum(r['elapsed_s'] for r in runs if r['variant']==a['variant'] and r['run']==i)
                for i in range(1,repeats+1)]
        assert totals==a['repeats_elapsed_s']
        assert abs(statistics.median(totals)-a['median_elapsed_s'])<1e-9
    manifest={v['collection_id']:v for v in read(MANIFEST)['videos']}
    for cid in ids:
        row=manifest[cid]
        h=hashlib.sha256()
        with open(row['clip_path'],'rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
        assert h.hexdigest()==row['clip_sha256']
        original=read(OUT/'signals'/f'{cid}_opencv_cpu_original.json')
        old=read(OUT.parent/'fixed_camera_pilot'/cid/'signals.json')
        shared=read(OUT/'signals'/f'{cid}_opencv_cpu_shared_hsv.json')
        assert len(original)==math.ceil(row['clip_duration_s']*2-1e-8)-1
        for signal in SIGNALS:
            assert np.allclose([x[signal] for x in original],[x[signal] for x in old],atol=1e-10,rtol=0)
            assert [x[signal] for x in original]==[x[signal] for x in shared]
        for variant in VARIANTS:
            signals=read(OUT/'signals'/f'{cid}_{variant}.json')
            assert len(signals)==len(original)
            assert [x['time_s'] for x in signals]==[x['time_s'] for x in original]
    visuals=[]
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height})
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto((OUT/'report.html').as_uri())
            page.wait_for_function('Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors
            page.screenshot(path=str(OUT/f'report_{width}.png'),full_page=True)
            page.screenshot(path=str(OUT/f'report_{width}_viewport.png'))
            visuals.append(dict(viewport=[width,height],images_loaded=True,page_overflow=False,javascript_errors=errors))
            page.close()
        browser.close()
    save(OUT/'validation.json',dict(complete_runs=True,run_count=len(runs),input_hashes_verified=True,
                                   cpu_baseline_matches_previous_pilot=True,cpu_hsv_reuse_exact=True,
                                   all_backend_sample_timestamps_equal=True,report_checks=visuals))
    print(f'{len(runs)} runs, original/shared-HSV parity, input hashes and report checks passed')


if __name__=='__main__':check()
