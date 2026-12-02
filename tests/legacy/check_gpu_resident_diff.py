
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Check exact sampling, output equivalence, transfer accounting and report."""
import statistics

import numpy as np
from playwright.sync_api import sync_playwright

from benchmark_preprocessing import read, save, MANIFEST

ROOT=_WORKSPACE_ROOT
OUT=ROOT/'experiments/preprocessing/gpu_resident_diff'


def check():
    summary=read(OUT/'summary.json');runs=read(OUT/'runs.json')
    modes=['cpu_full','nvdec_cpu_diff','nvdec_gpu_diff']
    repeats=summary['protocol']['repeats']
    expected={(cid,mode,r) for cid in summary['clips'] for mode in modes for r in range(1,repeats+1)}
    assert len(runs)==len(expected)
    assert {(r['clip_id'],r['mode'],r['repeat']) for r in runs}==expected
    for cid in summary['clips']:
        ref=read(OUT/'scores'/f'{cid}_cpu_full.json')
        for mode in modes:
            result=read(OUT/'scores'/f'{cid}_{mode}.json')
            assert ref['sample_indices']==result['sample_indices']
            assert np.allclose(ref['scores'],result['scores'],atol=1e-7,rtol=0)
    for mode in modes:
        values=[r for r in runs if r['mode']==mode]
        totals=[sum(r['elapsed_s'] for r in values if r['repeat']==i) for i in range(1,repeats+1)]
        a=next(a for a in summary['aggregate'] if a['mode']==mode)
        assert abs(statistics.median(totals)-a['median_elapsed_s'])<1e-9
        for r in values:
            assert r['elapsed_s']>0 and r['max_abs_delta']<=1e-7
            if mode=='nvdec_gpu_diff':
                assert r['dlpack_device']==[2,0]
                assert r['downloaded_image_bytes']==0
                assert r['downloaded_score_bytes']==(r['sampled_frames']-1)*4
    assert summary['sampled_frames']==3870 and summary['score_count']==3860
    assert len(summary['microbenchmark']['runs'])==20
    assert all(r['max_abs_delta']<=1e-7 for r in summary['microbenchmark']['runs'])
    checks=[]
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
            checks.append(dict(viewport=[width,height],images_loaded=True,no_horizontal_page_overflow=True))
            page.close()
        browser.close()
    save(OUT/'validation.json',dict(run_count=len(runs),frame_counts_and_sampling_passed=True,
                                    scores_match_within_1e_7=True,gpu_device_verified=True,
                                    no_gpu_frame_download_in_resident_path=True,report_checks=checks))
    print(f'{len(runs)} end-to-end and 20 microbenchmark timing records verified')


if __name__=='__main__':check()
