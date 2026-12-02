
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Check measurement accounting, reference gating, and local report playback."""
from pathlib import Path

from playwright.sync_api import sync_playwright

from fixed_camera_pilot import OUT, METHODS, evaluate, match_boundaries, read, save


def check():
    # A nearest-first greedy match would lose one of these valid matches.
    score=match_boundaries([1,4],[3,6],2)
    assert score['matched']==2 and score['matched_mae_s']==2
    assert match_boundaries([2,2.1],[2],.5)['false_proposals']==1
    assert match_boundaries([1,2.8],[3],3)['pairs']==((2.8,3),)
    assert match_boundaries([],[3],5)['recall']==0
    assert match_boundaries([3],[],5)['recall'] is None
    assert match_boundaries([],[],5)['f1'] is None
    try:
        evaluate('FC01',OUT/'FC01/human_A.json')
    except ValueError:
        pass
    else:
        raise AssertionError('Incomplete reference was accepted')
    summary=read(OUT/'summary.json')
    assert len(summary['clips'])==10
    assert sum(c['scanned_frames'] for c in summary['clips'])==3870
    for clip in summary['clips']:
        for variant in clip['variants']:
            name=variant['variant']
            candidates=read(OUT/clip['clip_id']/f'{name}_candidates.json')
            frames=read(OUT/clip['clip_id']/f'{name}_frames.json')
            assert len(candidates)==variant['candidate_count']
            assert len(frames)==variant['selected_frame_count']
            assert frames==sorted(set(frames))
            assert all(0<=t<clip['duration_s'] for t in frames)
            assert all(abs(c['source_time_s']-c['time_s']-clip['source_offset_s'])<1e-5 for c in candidates)
    for aggregate in summary['aggregate']:
        variants=[next(v for v in c['variants'] if v['variant']==aggregate['variant']) for c in summary['clips']]
        assert sum(v['selected_frame_count'] for v in variants)==aggregate['selected_s3_frames']
    visuals=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto((OUT/'report.html').as_uri())
            page.wait_for_function('document.querySelector("video").readyState >= 1')
            page.locator('#clip').select_option(index=5)
            page.wait_for_function('document.querySelector("video").duration > 215 && document.querySelector("video").duration < 217')
            page.locator('video').evaluate('(v)=>{v.currentTime=23}')
            page.wait_for_function('document.querySelector("video").readyState >= 2')
            page.screenshot(path=str(OUT/f'report_{width}.png'),full_page=True)
            assert page.evaluate('Array.from(document.images).every(i=>i.complete && i.naturalWidth>0)')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors
            visuals.append(dict(viewport=[width,height],images_loaded=True,
                                video_switch_loaded=True,page_overflow=False,javascript_errors=errors))
            page.close()
        browser.close()
    save(OUT/'validation.json',dict(boundary_matching_passed=True,measurement_accounting_passed=True,
                                  incomplete_reference_rejected=True,report_checks=visuals))
    print('All measurement, matching and desktop/mobile report checks passed')


if __name__=='__main__':
    check()
