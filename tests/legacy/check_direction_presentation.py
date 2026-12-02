
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Validate the 16:9 presentation and its frozen development evidence."""
import csv
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT = ROOT / 'presentations' / 'robotable_direction'
COUNT = 15


def read(path):
    return rebase(json.loads(path.read_text(encoding='utf-8')))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_sources():
    with (ROOT / 'experiments/frame_sampling/fixed_camera_pilot/sampling_comparison.csv').open(encoding='utf-8-sig') as stream:
        sampling = {row['variant']: row for row in csv.DictReader(stream)}
    first = sampling['gray_diff_3pm']
    assert int(first['selected_s3_frames']) == 977 and int(first['uniform_2fps_frames']) == 3870
    assert float(first['reduction_vs_2fps_pct']) == 74.75
    gpu = read(ROOT / 'experiments/preprocessing/gpu_resident_diff/summary.json')
    rows = {row['mode']: row for row in gpu['aggregate']}
    assert round(rows['cpu_full']['median_elapsed_s'], 3) == 18.541
    assert round(rows['nvdec_gpu_diff']['median_elapsed_s'], 3) == 11.750
    tracked = read(ROOT / 'experiments/review_loop/bulgogi_tracked/comparison.json')
    assert tracked['methods']['baseline']['calls'] == 19
    assert tracked['methods']['adaptive']['calls'] == 8
    assert tracked['methods']['baseline']['frame_count'] == 986
    assert tracked['methods']['adaptive']['frame_count'] == 422
    assert round(tracked['token_reduction_pct']['total_tokens'], 1) == 57.3
    budget = read(ROOT / 'experiments/frame_sampling/fc06_budget_diagnosis/summary.json')
    mean = next(row for row in budget['fc06_diagnosis'] if row['method'] == 'full_tracked_mean')
    event = next(row for row in mean['local'] if row['time_s'] == 22.75)
    assert event['priority'] == 194 and event['reason'] == 'budget' and event['used_before'] == 114
    recovered = next(row for row in budget['fc06_comparison'] if row['variant'] == 'persist_quota20')
    assert recovered['selected_action_times_s'] == [22, 22.5, 23, 23.5]
    binary = read(ROOT / 'db/prototypes/recipe_schema_v1/tests/binary_review_results.json')
    assert binary['passed'] == 11 and binary['failed'] == 0
    audit = read(ROOT / 'docs/audits/label_review_db_audit/result.json')
    assert len(audit['tables']) == 29 and audit['new_model_calls'] == 0
    frames = read(OUT / 'assets/frames.json')
    for frame in frames['frames']:
        assert digest(OUT / 'assets' / frame['file']) == frame['sha256']
    reel = read(OUT / 'assets/reel_frames.json')
    assert len(reel['frames']) == 9
    assert len({frame['clip_id'] for frame in reel['frames']}) == 4
    for frame in reel['frames']:
        assert digest(OUT / 'assets' / frame['file']) == frame['sha256']
    signal = json.loads((OUT / 'assets/change_signal.js').read_text(encoding='utf-8').split('=', 1)[1].strip().removesuffix(';'))
    original = read(ROOT / signal['source'])
    assert signal['samples'] == [[row['time_s'], row['gray_diff']] for row in original if row['time_s'] < 60]
    assert signal['candidates'] == [row['time_s'] for row in read(ROOT / 'experiments/frame_sampling/fixed_camera_pilot/FC06/gray_diff_3pm_candidates.json') if row['time_s'] < 60]
    assert max(row[1] for row in signal['samples']) <= 0.16
    priority = json.loads((OUT / 'assets/priority_signal.js').read_text(encoding='utf-8').split('=', 1)[1].strip().removesuffix(';'))
    rank_source = read(ROOT / priority['source'])
    assert priority['candidates'] == [{'rank': row['priority'], 'time_s': row['time_s'], 'score': row['score'], 'selected': row['reason'] == 'accepted', 'reason': row['reason']} for row in rank_source]
    assert len(rank_source) == 431
    assert [row['rank'] for row in priority['candidates'] if 22 <= row['time_s'] <= 24] == [194, 259, 284, 378]
    assert len([row for row in rank_source if row['reason'] == 'accepted']) == 12
    loop = read(ROOT / 'experiments/review_loop/single_video_review_loop_fc06_session_luna/summary.json')
    assert loop['status'] == 'model_loop_and_database_complete_without_human_adoption'
    assert (loop['scan_frames'], loop['initial_frames'], loop['reobserve_new_frames'], loop['reobserve_input_frames']) == (432, 114, 36, 40)
    assert (loop['vlm_calls'], loop['llm_calls'], loop['raw_event_count'], loop['matched_events'], loop['unmatched_events']) == (4, 2, 16, 11, 5)
    assert len(loop['initial_issues']) == 4 and len(loop['final_issues']) == 3
    assert loop['database']['status'] == 'passed' and loop['human_decisions'] == loop['training_exports'] == 0
    missed_plan = read(ROOT / 'experiments/frame_sampling/pan_full_hsv/plans/FC06/full_tracked_mean_3pm.json')['frame_plan_s']
    assert [time for time in missed_plan if 20 <= time <= 30] == [20, 30]
    paths = [
        'experiments/frame_sampling/fixed_camera_pilot/report.html',
        'experiments/preprocessing/gpu_resident_diff/summary.json',
        'experiments/review_loop/bulgogi_tracked/comparison.json',
        'experiments/review_loop/bulgogi_tracked/candidates.json',
        'experiments/frame_sampling/fc06_budget_diagnosis/FC06/baseline_full_tracked_mean_trace.json',
        'experiments/frame_sampling/hs_v_ablation/summary.json',
        'experiments/frame_sampling/pan_full_hsv/summary.json',
        'experiments/frame_sampling/fc06_budget_diagnosis/summary.json',
        'research/decisions/methodology_review/report.html',
        'db/prototypes/recipe_schema_v1/schema.sql',
        'db/prototypes/recipe_schema_v1/tests/binary_review_results.json',
        'docs/audits/label_review_db_audit/result.json',
        'experiments/review_loop/single_video_review_loop_fc06_session_luna/summary.json',
        'experiments/review_loop/single_video_review_loop_fc06_session_luna/database_result.json',
        'experiments/frame_sampling/pan_full_hsv/plans/FC06/full_tracked_mean_3pm.json',
    ]
    save(OUT / 'source_receipt.json', {
        'version': '0.4', 'date': '2026-10-12',
        'sources': [{'path': path, 'sha256': digest(ROOT / path)} for path in paths],
        'logical_canvas': [1600, 900], 'cover_scenes': 9, 'cover_clips': 4,
        'signal_source': signal['source'], 'signal_samples': len(signal['samples']),
        'loop_video': {'file': 'assets/fc06_20-23.mp4', 'sha256': digest(OUT / 'assets/fc06_20-23.mp4'), 'clip': 'FC06', 'start_s': 20, 'duration_s': 3},
        'missed_example_video': {'file': 'assets/fc06_20-30.mp4', 'sha256': digest(OUT / 'assets/fc06_20-30.mp4'), 'clip': 'FC06', 'start_s': 20, 'duration_s': 10, 'selected_times_s': [20, 30], 'action_window_s': [22, 24]},
        'new_experiment_runs': 0,
        'new_model_calls': 0, 'integrated_vlm_llm_result': 'verified_existing_fc06_model_loop_and_db_not_label_accuracy',
    })


def check():
    check_sources()
    save(OUT / 'validation.json', {'status': 'checking'})
    qa = OUT / 'qa'
    qa.mkdir(exist_ok=True)
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        # The first viewport renders an unscaled 1600 x 900 slide below the toolbar.
        for width, height in [(1600, 964), (1920, 1080), (1280, 720), (820, 900), (390, 844)]:
            page = browser.new_page(viewport={'width': width, 'height': height})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((OUT / 'index.html').as_uri())
            page.evaluate('async () => await document.fonts.ready')
            assert page.evaluate('document.fonts.check("26px Pretendard", "조리 영상")')
            assert page.evaluate('Array.from(document.fonts).some(f => f.family === "Pretendard" && f.status === "loaded")')
            assert page.locator('#t1, .scene-card h3, .toolbar button').evaluate_all(
                'els => els.every(el => getComputedStyle(el).fontFamily.startsWith("Pretendard"))')
            assert page.locator('#s1 .eyebrow, #s1 .support, #s1 .foot, #s1 .reel-controls, #reelToggle').count() == 0
            assert page.locator('#slideSelect option').count() == COUNT
            assert page.locator('#s9,#s11,#s12limits,#s13,#s15').count() == 0
            assert page.locator('#priorityAll>.rank-bar').count() == 431
            assert page.locator('#priorityAll>.is-selected').count() == 12
            assert page.locator('#priorityAll>.is-addition').count() == 4
            assert page.locator('#s12 .current-state').count() == 0
            assert page.locator('#t1').inner_text() == '로보터블 기업연계'
            assert page.locator('.slide footer').count() == 0
            assert page.locator('.slide .eyebrow, .slide .takeaway, .slide .caution, .slide .signal-summary, .slide .source-context, .slide .chart-caption').count() == 0
            assert page.locator('.slide-content').evaluate_all('els => els.every(el => !/FC0[0-9]|\\bVLM\\b|\\bLLM\\b|\\bROI\\b/.test(el.textContent))')
            assert page.locator('#prev').is_disabled()
            for index in range(COUNT):
                page.locator('#slideSelect').select_option(str(index))
                page.wait_for_function('(i) => !document.querySelectorAll(".slide")[i].hidden', arg=index)
                page.evaluate('''async () => {
                    await Promise.all(document.getAnimations().filter(a => a.effect.getTiming().iterations !== Infinity)
                        .map(a => a.finished.catch(() => {})));
                    await Promise.all(Array.from(document.querySelectorAll('.slide:not([hidden]) img')).map(i => i.decode()));
                }''')
                assert page.locator('.slide:visible').count() == 1
                assert page.locator('#counter').inner_text() == f'{index+1} / {COUNT}'
                assert page.locator('.toolbar button svg').count() == 5
                assert page.evaluate('document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight')
                geometry = page.locator('.slide:visible').evaluate('''slide => {
                    const s = slide.getBoundingClientRect();
                    const elements = Array.from(slide.querySelectorAll('h1,h2,h3,p,figure,figcaption,.foot,.large-number,.metrics,.comparison,.journey,.review-flow'))
                        .filter(el => !el.closest('.scene-track'));
                    const content = slide.querySelector('.slide-content').getBoundingClientRect();
                    const footerTop = slide.querySelector('.foot')?.getBoundingClientRect().top ?? s.bottom;
                    const overflow = elements.filter(el => el.getClientRects().length).filter(el => {
                        const b = el.getBoundingClientRect();
                        return b.left < s.left-1 || b.right > s.right+1 || b.top < s.top-1 || b.bottom > s.bottom+1
                            || el.scrollWidth > el.clientWidth+1
                            || (el.closest('.slide-content') && b.bottom > footerTop+1);
                    }).map(el => el.textContent.trim().slice(0,100));
                    return {width:slide.clientWidth,height:slide.clientHeight,ratio:s.width/s.height,
                        overflow,footerOverlap:content.bottom > footerTop+1};
                }''')
                assert geometry['width'] == 1600 and geometry['height'] == 900
                assert abs(geometry['ratio'] - 16/9) < 1e-6
                assert not geometry['overflow'], (width, index+1, geometry)
                assert not geometry['footerOverlap'], (width, index+1, 'footer overlap')
                if index == 2:
                    page.wait_for_function('document.getElementById("samplingPercent").textContent === "75"')
                    page.wait_for_function('document.getElementById("samplingVideo").readyState >= 2')
                    assert page.locator('#samplingVideo').evaluate('v => Math.abs(v.duration-3) < 0.05 && v.loop && v.muted && !v.paused')
                    first_time = page.locator('#samplingVideo').evaluate('v => v.currentTime')
                    page.wait_for_timeout(250)
                    assert page.locator('#samplingVideo').evaluate('v => v.currentTime') != first_time
                if index == 3:
                    assert page.locator('#signalBars .signal-bar').count() == 120
                    assert page.locator('#signalBars .is-selected').count() == 2
                    assert page.locator('#samplingVideo').evaluate('v => v.paused')
                if index == 7:
                    page.wait_for_function('document.getElementById("missedVideo").readyState >= 2')
                    assert page.locator('#missedVideo').evaluate('v => Math.abs(v.duration-10) < 0.05 && v.loop && !v.paused')
                    assert page.locator('#s7 .timeline-action').inner_text() == '22~24초 투입\n선택 표본 없음'
                if index == 1:
                    assert page.locator('#s2 .journey li').count() == 6
                    assert page.locator('#s2 .slide-content p, #s2 .foot, #s2 .experiment-tile').count() == 0
                if width == 1600:
                    page.locator('.stage').screenshot(path=str(qa / f'slide_{index+1:02}_16x9.png'))
                else:
                    page.screenshot(path=str(qa / f'preview_{index+1:02}_{width}.png'))
            assert page.locator('#next').is_disabled()
            page.locator('#slideSelect').select_option('0')
            page.wait_for_function('!document.getElementById("s1").hidden')
            assert page.locator('#sceneGroup .scene-card').count() == 9
            assert page.locator('.scene-group[aria-hidden="true"] .scene-card').count() == 9
            assert page.locator('.scene-card img').evaluate_all(
                '(images) => images.every(img => img.complete && img.naturalWidth >= 854)')
            assert page.locator('.scene-card').evaluate_all('''cards => cards.every(card => {
                const box = card.getBoundingClientRect();
                return Array.from(card.querySelectorAll('h3,p')).every(el => {
                    const text = el.getBoundingClientRect();
                    return text.right <= box.right+1 && text.bottom <= box.bottom+1
                        && el.scrollWidth <= el.clientWidth+1;
                });
            })''')
            page.mouse.move(0, 0)
            position = lambda: page.locator('#sceneTrack').evaluate(
                'el => new DOMMatrixReadOnly(getComputedStyle(el).transform).m41')
            before = position()
            page.wait_for_timeout(400)
            assert position() < before - 5, 'cover reel did not move'
            page.locator('#sceneWindow').focus()
            stopped = position()
            page.wait_for_timeout(300)
            assert abs(position() - stopped) < 0.1, 'pause did not stop reel'
            page.locator('#sceneWindow').blur()
            widths = page.locator('.scene-group').evaluate_all('(groups) => groups.map(g => g.offsetWidth)')
            assert widths[0] == widths[1], 'seamless loop groups differ'
            page.locator('#sceneWindow').hover()
            stopped = position()
            page.wait_for_timeout(300)
            assert abs(position() - stopped) < 0.1, 'hover did not stop reel'
            page.mouse.move(0, 0)
            page.locator('#slideSelect').select_option(str(COUNT - 1))
            page.locator('#prev').click()
            assert page.locator('#counter').inner_text() == f'{COUNT-1} / {COUNT}'
            page.locator('#slideSelect').select_option('1')
            page.locator('a[href="#s12"]').click()
            assert page.locator('#s12').is_visible()
            page.locator('#slideSelect').select_option('0')
            page.wait_for_function('!document.getElementById("s1").hidden')
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('ArrowRight')
            page.wait_for_function('!document.getElementById("s2").hidden')
            assert page.locator('#s2').is_visible()
            page.reload()
            assert page.locator('#s2').is_visible()
            if width > 750:
                page.locator('#notesToggle').click()
                assert page.locator('#speakerNotes').is_visible()
                assert page.locator('#speakerNotesText').inner_text() == page.locator('#s2 .notes').inner_text()
                page.locator('#notesToggle').click()
                assert page.locator('#speakerNotes').is_hidden()
            page.emulate_media(reduced_motion='reduce')
            assert page.locator('#sceneTrack').evaluate('el => getComputedStyle(el).animationName === "none"')
            page.locator('#slideSelect').select_option('11')
            assert page.locator('#s12 .reveal').evaluate_all('(els) => els.every(el => getComputedStyle(el).animationName === "none")')
            for href in page.locator('a').evaluate_all('(els) => els.map(a => a.getAttribute("href"))'):
                if not href.startswith(('https:', '#')):
                    assert (OUT / unquote(urlsplit(href).path)).exists(), href
            if width == 1920:
                page.locator('#fullscreen').click()
                page.wait_for_function('document.fullscreenElement !== null')
                assert page.locator('.toolbar').is_hidden()
                assert page.locator('.canvas-viewport').evaluate(
                    'el => Math.abs(el.getBoundingClientRect().width / el.getBoundingClientRect().height - 16/9) < 1e-6')
                page.evaluate('async () => await document.exitFullscreen()')
                page.wait_for_function('document.fullscreenElement === null')
                assert page.locator('.toolbar').is_visible()
            page.emulate_media(media='print')
            assert page.locator('.slide:visible').count() == COUNT
            assert page.locator('.toolbar').is_hidden()
            assert not errors, errors
            results.append({'viewport': [width, height], 'slides': COUNT,
                            'logical_canvas': [1600, 900], 'reflow': False,
                            'text_fit': True, 'navigation': True, 'notes': True,
                            'reduced_motion': True, 'local_links_exist': True})
            page.close()
        browser.close()
    save(OUT / 'validation.json', {'status': 'passed', 'version': '0.4',
        'primary_design': '1600 x 900 fixed composition (16:9)', 'browser': 'Chrome', 'results': results,
        'cover_reel_motion_pause_hover_loop': True, 'new_model_calls': 0, 'new_experiment_runs': 0,
        'not_validated': 'independent label accuracy, model efficacy or company acceptance'})
    print(json.dumps({'status': 'passed', 'slides': COUNT, 'canvas': [1600, 900], 'viewports': len(results)}, indent=2))


if __name__ == '__main__':
    check()
